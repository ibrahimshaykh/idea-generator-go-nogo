"""Build the fine-tuning dataset (harness/14): `python jobs/finetune/build_dataset.py [--ideas 120]`.

Ideas are KB cards turned into idea statements; evidence is retrieved from the KB (never the idea's own card); features come from
M9's feature code; the DRAFT label comes from the `rules@v1` rubric scorer, because no hosted model key is configured. The draft
is corrected by a human on a review queue (`review.py`); only human-reviewed examples are marked `checked`. The split is by IDEA
(`sha256(idea_id) mod 100 < 80` -> train), never by row; any idea (or idea text) found in `eval/labelled/` is refused, so the
labelled set can never leak into training."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from jobs.finetune import loaders  # noqa: E402
from jobs.finetune.format import DIMENSIONS, to_messages  # noqa: E402

ROOT = loaders.ROOT
DATA = Path(__file__).parent / "data"
SNAPSHOT = ROOT / "data" / "snapshot" / "cards.jsonl"
LABELLED_IDS = ROOT / "eval" / "labelled" / "idea_ids.txt"
LABELLED_TEXT = ROOT / "eval" / "labelled" / "idea_texts.txt"
TODAY = date(2026, 12, 1)
FIXED_NOW = datetime(2026, 12, 1, tzinfo=UTC)
TRAIN_SHARE = 80
ABSTAIN_SHARE = 0.12  # at least 10 % of examples teach the model to abstain on evidence-less input
EVIDENCE_K = 6


def _profile(skills: list[str], hours: int, weeks: int, team: int, compute: str, goal: str, interests: list[str]) -> dict[str, Any]:
    return {
        "skills": skills,
        "hours_per_week": hours,
        "weeks_available": weeks,
        "team_size": team,
        "compute": compute,
        "goal": goal,
        "interests": interests,
    }


PROFILES = (
    _profile(["python", "react", "sql"], 10, 12, 1, "laptop", "portfolio", ["web", "data"]),
    _profile(["python", "pytorch"], 6, 10, 1, "free_gpu", "course_project", ["machine learning", "nlp"]),
    _profile(["java", "spring", "sql"], 15, 16, 2, "laptop", "startup", ["finance", "payments"]),
    _profile(["react", "typescript", "flutter"], 8, 8, 3, "laptop", "startup", ["mobile", "social"]),
    _profile(["docker", "kubernetes", "python"], 12, 14, 1, "paid", "portfolio", ["devops", "monitoring"]),
    _profile(["html", "css"], 4, 6, 1, "laptop", "course_project", ["design", "education"]),
)


class LeakageError(Exception):
    """An idea that belongs to the labelled evaluation set was about to enter the training data."""


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def labelled_sets() -> tuple[set[str], set[str]]:
    ids = (
        {line.strip() for line in LABELLED_IDS.read_text(encoding="utf-8").splitlines() if line.strip()} if LABELLED_IDS.exists() else set()
    )
    texts = (
        {norm(line) for line in LABELLED_TEXT.read_text(encoding="utf-8").splitlines() if line.strip()} if LABELLED_TEXT.exists() else set()
    )
    return ids, texts


def split_of(idea_id: str) -> str:
    return "train" if int(hashlib.sha256(idea_id.encode("utf-8")).hexdigest(), 16) % 100 < TRAIN_SHARE else "test"


def idea_id_of(card_id: str) -> str:
    return "idea_" + card_id.removeprefix("card_")


def h(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest(), 16)


def idea_statement(card: dict[str, Any]) -> str:
    base = f"{card['name']}: {card['summary']}".strip()
    if h(card["id"], "variant") % 2:  # half the ideas are phrased the way a student would write them
        audience = card.get("customer") or "students"
        return f"I want to build {card['summary'].rstrip('.').lower()} for {audience}."[:320]
    return base[:320]


def core_features(card: dict[str, Any]) -> list[str]:
    parts = [p.strip() for p in re.split(r"[,;]| and ", card["summary"]) if 8 < len(p.strip()) < 90]
    return parts[:4]


NEIGHBOURS = 12  # cards retrieved to measure how crowded an idea's space is (the real M9 asks for 20)
BUCKETS = ((0, 1), (2, 2), (3, 4), (5, 7), (8, 99))  # competitor counts that map to competition levels 5, 4, 3, 2, 1


def competitor_count(card: dict[str, Any], cards_by_id: dict[str, dict[str, Any]], index: Any, fx: Any) -> int:
    found = [i for i in index.search(idea_statement(card), k=NEIGHBOURS + 1)["items"] if i["card_id"] != card["id"]][:NEIGHBOURS]
    idea = {"title": card["name"], "text": card["summary"], "core_features": core_features(card), "customer": card.get("customer", "")}
    return int(fx.competition_features(idea, [cards_by_id[i["card_id"]] for i in found])["n_direct_competitors"])


def select_ideas(
    cards: list[dict[str, Any]],
    count: int,
    labelled_ids: set[str],
    labelled_texts: set[str],
    index: Any = None,
    cards_by_id: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Deterministic and stratified: equal numbers of ideas per competitor-count bucket, so competition labels span the scale."""
    pool = []
    for card in sorted((c for c in cards if len(c["text"]) >= 80), key=lambda c: (h(c["id"], "select"), c["id"])):
        if idea_id_of(card["id"]) in labelled_ids or norm(card["name"] + " " + card["summary"]) in labelled_texts:
            continue  # never train on (or even build from) a labelled idea
        pool.append(card)
    if index is None or cards_by_id is None:
        return pool[:count]
    loaders.load("m9")
    from m9.features import compute as fx

    quota = -(-count // len(BUCKETS))
    taken: list[list[dict[str, Any]]] = [[] for _ in BUCKETS]
    for card in pool[:900]:
        n = competitor_count(card, cards_by_id, index, fx)
        b = next(k for k, (lo, hi) in enumerate(BUCKETS) if lo <= n <= hi)
        if len(taken[b]) < quota:
            taken[b].append(card)
        if all(len(t) >= quota for t in taken):
            break
    chosen = [c for t in taken for c in t]
    return (
        sorted(chosen, key=lambda c: c["id"])[:count]
        if len(chosen) >= count
        else sorted(chosen + [c for c in pool if c not in chosen][: count - len(chosen)], key=lambda c: c["id"])
    )


def compute_features(
    fx: Any, dimension: str, idea: dict[str, Any], retrieved: list[dict[str, Any]], evidence: list[dict[str, Any]], profile: dict[str, Any]
) -> dict[str, Any]:
    if dimension == "demand_pain":
        return fx.demand_features(evidence, retrieved if evidence else [], TODAY)  # type: ignore[no-any-return]
    if dimension == "competition":
        return fx.competition_features(idea, retrieved)  # type: ignore[no-any-return]
    if dimension == "differentiation":
        return fx.differentiation_features(idea, retrieved)  # type: ignore[no-any-return]
    if dimension == "feasibility":
        return fx.feasibility_features(idea, profile)  # type: ignore[no-any-return]
    if dimension == "risk":
        return fx.risk_features(idea, evidence)  # type: ignore[no-any-return]
    return fx.learning_features(idea, profile)  # type: ignore[no-any-return]


RISK_CLAUSES = (
    "",
    " It stores users' location and health records.",
    " It scrapes linkedin profiles to find leads.",
    " It gives medical advice to children and stores their data.",
)
NONE_SHARE = 0.7  # share of (idea, dimension) pairs that also get an evidence-less variant, which must be an abstention


def variants(dimension: str, idea_id: str) -> list[dict[str, Any]]:
    """Controlled input variants of one idea for one dimension, so the draft labels span the whole 0-5 scale."""
    if dimension == "learning":
        out: list[dict[str, Any]] = [{"name": f"l-{i}-{k}", "learn": (i, k)} for i in ("full", "half", "none") for k in ("match", "other")]
    elif dimension == "feasibility":
        out = [{"name": f"p{i}", "profile": i} for i in range(len(PROFILES))]
    elif dimension == "risk":
        out = [{"name": f"r{i}", "risk": i} for i in range(len(RISK_CLAUSES))]
    else:
        sizes = {"demand_pain": (6, 4, 3, 2, 1), "competition": (12, 6, 3, 1), "differentiation": (12, 6, 2, 0)}[dimension]
        out = [{"name": f"e{n}", "n": n} for n in sizes]
    if h(idea_id, dimension, "none") % 1000 < NONE_SHARE * 1000:
        out.append({"name": "none"})
    return out


def learning_profile(card: dict[str, Any], interest_mode: str, skill_mode: str) -> dict[str, Any]:
    """A profile whose interests overlap the idea fully, partly or not at all, and whose skills do or do not cover what the idea needs."""
    words = [w for w in norm(card["name"] + " " + card["summary"]).split() if len(w) > 4][:2] or ["software"]
    interests = {"full": words, "half": [words[0], "knitting"], "none": ["knitting", "opera"]}[interest_mode]
    skills = ["python", "react", "sql"] if skill_mode == "match" else ["cobol", "fortran"]
    return {**PROFILES[0], "interests": interests, "skills": skills, "goal": "portfolio"}


def apply_risk_clause(idea: dict[str, Any], statement: str, variant: dict[str, Any]) -> tuple[dict[str, Any], str]:
    clause = RISK_CLAUSES[variant["risk"]] if "risk" in variant else ""
    if not clause:
        return idea, statement
    return {**idea, "text": idea["text"] + clause}, statement.rstrip() + clause


def build_examples(ideas: list[dict[str, Any]], cards_by_id: dict[str, dict[str, Any]], index: Any) -> list[dict[str, Any]]:
    loaders.load("m9")
    loaders.load("m10")
    from m9.features import compute as fx
    from m10 import rules

    examples = []
    for card in ideas:
        idea_id, statement = idea_id_of(card["id"]), idea_statement(card)
        wide = [i for i in index.search(statement, k=NEIGHBOURS + 1)["items"] if i["card_id"] != card["id"]][:NEIGHBOURS]
        found = wide[:EVIDENCE_K]
        neighbours = [cards_by_id[i["card_id"]] for i in wide]
        evidence = [{"evidence_id": i["evidence_id"], "card_id": i["card_id"], "quote": i["quote"]} for i in found]
        retrieved = [cards_by_id[i["card_id"]] for i in found]
        idea = {"title": card["name"], "text": card["summary"], "core_features": core_features(card), "customer": card.get("customer", "")}
        for dimension in DIMENSIONS:
            for variant in variants(dimension, idea_id):
                v_idea, v_statement = apply_risk_clause(idea, statement, variant)
                profile = {**PROFILES[variant.get("profile", h(idea_id, dimension, "profile") % len(PROFILES))], "user_id": "synthetic"}
                if "learn" in variant:
                    profile = {**learning_profile(card, *variant["learn"]), "user_id": "synthetic"}
                if variant["name"] == "none":
                    use_evidence, v_retrieved = [], []
                elif dimension == "demand_pain":
                    use_evidence, v_retrieved = evidence[: variant["n"]], retrieved[: variant["n"]]
                elif dimension in ("competition", "differentiation"):
                    use_evidence, v_retrieved = (
                        evidence,
                        neighbours[: variant["n"]],
                    )  # cite what was retrieved, vary how many competitors exist
                else:
                    use_evidence, v_retrieved = evidence, retrieved
                features = compute_features(fx, dimension, v_idea, v_retrieved, use_evidence, profile)
                shown = {k: v for k, v in features.items() if isinstance(v, int | float | str | bool) and k not in ("required_skills",)}
                answer = rules.score(dimension, shown, [e["evidence_id"] for e in use_evidence])
                if answer["abstained"]:
                    answer = {"score": None, "confidence": 0.0, "evidence_ids": [], "reason": answer["reason"], "abstained": True}
                else:
                    answer = {k: answer[k] for k in ("score", "confidence", "evidence_ids", "reason")}
                rubric = f"{dimension}@v1"
                example = to_messages(dimension, rubric, v_statement, use_evidence, shown, answer)
                example["meta"] = {
                    "example_id": f"{idea_id}:{dimension}:{variant['name']}",
                    "idea_id": idea_id,
                    "dimension": dimension,
                    "variant": variant["name"],
                    "rubric_version": rubric,
                    "level": None if answer.get("abstained") else int(answer["score"]),
                    "abstained": bool(answer.get("abstained")),
                    "label_source": "rules@v1 (draft)",
                    "checked": False,
                    "checked_by": None,
                    "original_label": None,
                }
                examples.append(example)
    return examples


def apply_checked(examples: list[dict[str, Any]], checked_file: Path) -> int:
    """Merge the human review (`checked.jsonl`: example_id, score, confidence?, checked_by) over the drafts; returns the count."""
    if not checked_file.exists():
        return 0
    review = {r["example_id"]: r for r in (json.loads(x) for x in checked_file.read_text(encoding="utf-8").splitlines() if x.strip())}
    applied = 0
    for ex in examples:
        r = review.get(ex["meta"]["example_id"])
        if r is None:
            continue
        answer = json.loads(ex["messages"][2]["content"])
        ex["meta"]["original_label"] = {"score": answer.get("score"), "confidence": answer.get("confidence")}
        if r.get("score") is None:
            answer = {"score": None, "confidence": 0.0, "evidence_ids": [], "reason": answer["reason"], "abstained": True}
        else:
            answer["score"] = float(r["score"])
            answer["confidence"] = float(r.get("confidence", answer["confidence"]))
            answer.pop("abstained", None)
        from jobs.finetune.format import assistant_message

        ex["messages"][2]["content"] = assistant_message(answer)
        ex["meta"].update(
            {
                "checked": True,
                "checked_by": r["checked_by"],
                "label_source": "human",
                "level": None if r.get("score") is None else int(float(r["score"])),
            }
        )
        applied += 1
    return applied


def assert_no_leakage(examples: list[dict[str, Any]], labelled_ids: set[str], labelled_texts: set[str]) -> None:
    for ex in examples:
        idea = ex["messages"][1]["content"].split(" FEATURES: ")[0].split(" EVIDENCE: ")[0].removeprefix("IDEA: ")
        if ex["meta"]["idea_id"] in labelled_ids or norm(idea) in labelled_texts:
            raise LeakageError(f"{ex['meta']['idea_id']} is in eval/labelled and must never be trained or tested on here")


def split(examples: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    train = [e for e in examples if split_of(e["meta"]["idea_id"]) == "train"]
    test = [e for e in examples if split_of(e["meta"]["idea_id"]) == "test"]
    assert not {e["meta"]["idea_id"] for e in train} & {e["meta"]["idea_id"] for e in test}, "an idea is in both splits"
    return train, test


def report(train: list[dict[str, Any]], test: list[dict[str, Any]], leak: dict[str, Any]) -> dict[str, Any]:
    allx = train + test
    per_dim = Counter(e["meta"]["dimension"] for e in allx)
    levels: dict[str, Counter[int]] = defaultdict(Counter)
    for e in allx:
        if e["meta"]["level"] is not None:
            levels[e["meta"]["dimension"]][e["meta"]["level"]] += 1
    gaps = {d: [lv for lv in range(6) if levels[d][lv] < 5] for d in DIMENSIONS}
    return {
        "examples": len(allx),
        "train": len(train),
        "test": len(test),
        "ideas": len({e["meta"]["idea_id"] for e in allx}),
        "train_ideas": len({e["meta"]["idea_id"] for e in train}),
        "test_ideas": len({e["meta"]["idea_id"] for e in test}),
        "idea_overlap_between_splits": 0,
        "per_dimension": dict(sorted(per_dim.items())),
        "per_dimension_level": {d: {str(lv): levels[d][lv] for lv in range(6)} for d in DIMENSIONS},
        "levels_with_fewer_than_5_examples": gaps,
        "abstentions": sum(1 for e in allx if e["meta"]["abstained"]),
        "abstention_share": round(sum(1 for e in allx if e["meta"]["abstained"]) / len(allx), 4),
        "checked": sum(1 for e in allx if e["meta"]["checked"]),
        "checked_in_test": sum(1 for e in test if e["meta"]["checked"]),
        "label_sources": dict(Counter(e["meta"]["label_source"] for e in allx)),
        "leakage": leak,
    }


def write(train: list[dict[str, Any]], test: list[dict[str, Any]], rep: dict[str, Any], directory: Path = DATA) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train), ("test", test)):
        (directory / f"{name}.jsonl").write_text(
            "".join(json.dumps({"messages": r["messages"]}, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n"
        )
    meta = [{**r["meta"], "split": "train" if r in train else "test"} for r in train + test]
    (directory / "meta.jsonl").write_text(
        "".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n" for m in meta), encoding="utf-8", newline="\n"
    )
    checked = sorted(m["example_id"] for m in meta if m["checked"])
    (directory / "checked_ids.json").write_text(json.dumps(checked, indent=2) + "\n", encoding="utf-8", newline="\n")
    (directory / "split_report.json").write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (directory / "DATASET_CARD.md").write_text(card_markdown(rep), encoding="utf-8", newline="\n")


def card_markdown(rep: dict[str, Any]) -> str:
    cell = lambda d, lv: str(rep["per_dimension_level"][d][str(lv)])  # noqa: E731
    table = [f"| {d} | " + " | ".join(cell(d, lv) for lv in range(6)) + f" | {rep['per_dimension'].get(d, 0)} |" for d in DIMENSIONS]
    gaps = "; ".join(f"{d}: levels {lv}" for d, lv in rep["levels_with_fewer_than_5_examples"].items() if lv) or "none"
    lines = [
        "# Fine-tuning dataset card (generated by `jobs/finetune/build_dataset.py`: do not edit by hand)",
        "",
        f"- **Examples:** {rep['examples']} ({rep['train']} train / {rep['test']} test) from {rep['ideas']} ideas "
        f"({rep['train_ideas']} train / {rep['test_ideas']} test). Spec minimum: 300.",
        f"- **Split by IDEA:** `sha256(idea_id) mod 100 < 80` -> train. Ideas in both splits: **{rep['idea_overlap_between_splits']}**.",
        f"- **Hand-checked:** **{rep['checked']}** examples ({rep['checked_in_test']} in the test split). Spec minimum: 60, "
        "evaluated exactly on those. See `review_queue.md`.",
        f"- **Label source:** {json.dumps(rep['label_sources'])}. Draft labels come from the `rules@v1` rubric scorer because no "
        "hosted-model key is configured; a human corrects them on the review queue.",
        f"- **Abstention examples:** {rep['abstentions']} ({rep['abstention_share']:.1%}); the model learns to abstain without evidence.",
        f"- **Leak audit:** {json.dumps(rep['leakage'])}",
        "- **Format:** Guide 6.1.4 chat JSONL (`system`, `user`, `assistant`); the assistant content is JSON only and cited ids always",
        "  appear in the user message. The prompt is byte-identical to `services/scorer/src/prompt.py` (drift-tested).",
        "",
        "## Coverage: examples per dimension and score level",
        "",
        "| dimension | 0 | 1 | 2 | 3 | 4 | 5 | total |",
        "|---|---|---|---|---|---|---|---|",
        *table,
        "",
        f"Levels with fewer than 5 examples (documented gaps, not hidden): {gaps}.",
        "",
    ]
    return chr(10).join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ideas", type=int, default=70)
    parser.add_argument("--out", type=Path, default=DATA)
    args = parser.parse_args()

    cards = [json.loads(line) for line in SNAPSHOT.read_text(encoding="utf-8").splitlines() if line.strip()]
    cards_by_id = {c["id"]: c for c in cards}
    labelled_ids, labelled_texts = labelled_sets()
    loaders.load("m6")
    from m6.index import MemoryIndex

    index = MemoryIndex(clock=lambda: FIXED_NOW)
    for card in cards:
        index.add_card({k: v for k, v in card.items() if k != "dedupe_key"})
    ideas = select_ideas(cards, args.ideas, labelled_ids, labelled_texts, index, cards_by_id)
    examples = build_examples(ideas, cards_by_id, index)
    apply_checked(examples, args.out / "checked.jsonl")
    assert_no_leakage(examples, labelled_ids, labelled_texts)
    train, test = split(examples)
    leak = {"labelled_ideas_known": len(labelled_ids), "labelled_texts_known": len(labelled_texts), "examples_matching_labelled_set": 0}
    rep = report(train, test, leak)
    write(train, test, rep, args.out)
    print(json.dumps({k: rep[k] for k in ("examples", "train", "test", "ideas", "checked", "abstention_share")}))
    print("levels with fewer than 5 examples:", rep["levels_with_fewer_than_5_examples"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
