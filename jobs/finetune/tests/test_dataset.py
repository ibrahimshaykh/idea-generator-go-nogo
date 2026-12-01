"""M10t: prompt drift, split by idea, zero leakage, JSONL schema, coverage, the review round-trip (committed data, no network)."""

import csv
import json
import random
import re
from pathlib import Path
from typing import Any

import pytest

from jobs.finetune import audit_leakage, build_dataset, loaders, review
from jobs.finetune.format import DIMENSIONS, assistant_message, to_messages

ROOT = loaders.ROOT
DATA = ROOT / "jobs" / "finetune" / "data"
ID = re.compile(r"card_[0-9a-f]+#c\d+")


def rows(name: str) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (DATA / name).read_text(encoding="utf-8").splitlines() if x.strip()]


# ------------------------------------------------------------------ the training prompt is the serving prompt


def test_training_messages_are_byte_identical_to_the_scorers_prompt() -> None:
    loaders.load("m10")
    from m10 import prompt

    evidence = [
        {"evidence_id": "card_8f21#c2", "quote": "Export is slow"},
        {"evidence_id": "card_77a1#c0", "quote": "Wish it exported to CSV"},
    ]
    answer = {"score": 3.5, "confidence": 0.7, "evidence_ids": ["card_8f21#c2"], "reason": "ok"}
    for features in (None, {"n_sources": 3, "trend_growth": None, "hours_margin_ratio": 1.25}):
        for dimension in DIMENSIONS:
            served = prompt.build_messages(dimension, f"{dimension}@v1", "an idea", evidence, features)
            trained = to_messages(dimension, f"{dimension}@v1", "an idea", evidence, features, answer)["messages"]
            assert served == trained[:2]
            assert trained[2]["content"] == prompt.assistant_message(answer)
    assert to_messages(
        "risk", "risk@v1", "x", [], None, {"score": None, "confidence": 0.0, "evidence_ids": [], "reason": "n", "abstained": True}
    )["messages"][1]["content"].endswith("EVIDENCE: (none)")


# ------------------------------------------------------------------ split by idea


def test_split_is_deterministic_by_idea_and_roughly_80_20() -> None:
    rng = random.Random(1)
    ids = [f"idea_{rng.getrandbits(48):012x}" for _ in range(2000)]
    assert all(build_dataset.split_of(i) == build_dataset.split_of(i) for i in ids)
    share = sum(build_dataset.split_of(i) == "train" for i in ids) / len(ids)
    assert 0.77 < share < 0.83


def test_no_idea_is_in_both_splits_in_the_committed_dataset() -> None:
    meta = rows("meta.jsonl")
    by_split: dict[str, set[str]] = {"train": set(), "test": set()}
    for m in meta:
        by_split[m["split"]].add(m["idea_id"])
        assert build_dataset.split_of(m["idea_id"]) == m["split"]  # the committed split is exactly the hash rule
    assert not by_split["train"] & by_split["test"]


def test_split_function_refuses_an_idea_in_both_splits(monkeypatch: pytest.MonkeyPatch) -> None:
    examples = [{"meta": {"idea_id": "idea_a"}}, {"meta": {"idea_id": "idea_a"}}]
    monkeypatch.setattr(build_dataset, "split_of", lambda idea_id: "train" if len([1]) else "test")
    train, test = build_dataset.split(examples)
    assert test == [] and len(train) == 2  # same idea -> same split, always


# ------------------------------------------------------------------ the labelled set can never leak


def test_a_labelled_idea_is_refused_by_id_and_by_text() -> None:
    example = {"meta": {"idea_id": "idea_x"}, "messages": [{}, {"content": "IDEA: A secret labelled idea FEATURES: n=1 EVIDENCE: (none)"}]}
    with pytest.raises(build_dataset.LeakageError):
        build_dataset.assert_no_leakage([example], {"idea_x"}, set())
    with pytest.raises(build_dataset.LeakageError):
        build_dataset.assert_no_leakage([example], set(), {build_dataset.norm("A secret labelled idea")})
    build_dataset.assert_no_leakage([example], {"idea_other"}, {"something else"})  # unrelated labelled ideas are fine


def test_select_ideas_skips_labelled_ideas() -> None:
    cards = [{"id": f"card_{i:04x}", "name": f"N{i}", "summary": "s" * 30, "text": "t" * 100} for i in range(40)]
    banned = {build_dataset.idea_id_of(c["id"]) for c in cards[:30]}
    chosen = build_dataset.select_ideas(cards, 10, banned, {build_dataset.norm("N35 " + "s" * 30)})
    assert chosen and all(build_dataset.idea_id_of(c["id"]) not in banned and c["name"] != "N35" for c in chosen)


def test_committed_dataset_has_zero_overlap_with_the_labelled_set() -> None:
    ids, texts = build_dataset.labelled_sets()
    meta_ids = {m["idea_id"] for m in rows("meta.jsonl")}
    assert not meta_ids & ids
    assert audit_leakage.audit(DATA)["passed"]


# ------------------------------------------------------------------ JSONL schema and the spec minimums


def test_every_line_is_guide_6_1_4_jsonl_with_json_only_assistant_content() -> None:
    for name in ("train.jsonl", "test.jsonl"):
        for row in rows(name):
            roles = [m["role"] for m in row["messages"]]
            assert roles == ["system", "user", "assistant"] and set(row) == {"messages"}
            user, answer = row["messages"][1]["content"], json.loads(row["messages"][2]["content"])
            assert set(answer) <= {"score", "confidence", "evidence_ids", "reason", "abstained"}
            assert set(answer.get("evidence_ids", [])) <= set(ID.findall(user))  # cited ids appear in the prompt
            assert row["messages"][2]["content"] == assistant_message(answer)
            if answer.get("abstained"):  # no evidence to cite, or a feature the rubric needs is missing: either way, no score and no ids
                assert answer["score"] is None and answer["evidence_ids"] == []
            else:
                assert 0 <= answer["score"] <= 5 and answer["evidence_ids"]


def test_spec_minimums_that_need_no_human() -> None:
    meta = rows("meta.jsonl")
    assert len(meta) >= 300
    for dimension in DIMENSIONS:
        assert sum(1 for m in meta if m["dimension"] == dimension) >= 40
    assert sum(1 for m in meta if m["abstained"]) / len(meta) >= 0.10
    evidenceless = sum(1 for r in rows("train.jsonl") + rows("test.jsonl") if "EVIDENCE: (none)" in r["messages"][1]["content"])
    assert evidenceless / len(meta) >= 0.08  # a clear share teaches "no evidence -> abstain"; the rest abstain on missing features
    assert len(rows("train.jsonl")) + len(rows("test.jsonl")) == len(meta)


def test_the_dataset_card_and_report_match_the_data() -> None:
    report = json.loads((DATA / "split_report.json").read_text(encoding="utf-8"))
    meta = rows("meta.jsonl")
    assert report["examples"] == len(meta) and report["checked"] == sum(1 for m in meta if m["checked"])
    card = (DATA / "DATASET_CARD.md").read_text(encoding="utf-8")
    assert f"**Examples:** {len(meta)}" in card and f"**Hand-checked:** **{report['checked']}**" in card
    assert json.loads((DATA / "checked_ids.json").read_text(encoding="utf-8")) == sorted(m["example_id"] for m in meta if m["checked"])


def test_the_coverage_gaps_are_documented_not_hidden() -> None:
    report = json.loads((DATA / "split_report.json").read_text(encoding="utf-8"))
    assert set(report["levels_with_fewer_than_5_examples"]) == set(DIMENSIONS)
    card = (DATA / "DATASET_CARD.md").read_text(encoding="utf-8")
    for dimension, levels in report["levels_with_fewer_than_5_examples"].items():
        if levels:
            assert f"{dimension}: levels {levels}" in card


# ------------------------------------------------------------------ hand-checking


def test_the_review_queue_is_drawn_from_the_test_split_only() -> None:
    queue = list(csv.DictReader((DATA / "review_sheet.csv").open(encoding="utf-8", newline="")))
    test_ids = {m["example_id"] for m in rows("meta.jsonl") if m["split"] == "test"}
    assert len(queue) >= 60 and {r["example_id"] for r in queue} <= test_ids  # checked examples are never trained on
    per_dim = {d: sum(1 for r in queue if r["dimension"] == d) for d in DIMENSIONS}
    assert all(n >= 10 for n in per_dim.values()), per_dim


def test_human_review_overrides_the_draft_and_keeps_the_original(tmp_path: Path) -> None:
    sheet = tmp_path / "review_sheet.csv"
    with sheet.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=review.FIELDS)
        writer.writeheader()
        writer.writerow(
            {
                "example_id": "idea_a:risk:r0",
                "dimension": "risk",
                "draft_score": "4",
                "draft_confidence": "0.8",
                "human_score": "2",
                "checked_by": "salman",
            }
        )
        writer.writerow(
            {
                "example_id": "idea_a:risk:r1",
                "dimension": "risk",
                "draft_score": "4",
                "draft_confidence": "0.8",
                "human_score": "",
                "checked_by": "",
            }
        )
    assert review.apply_sheet(tmp_path) == 1
    answer = {"score": 4.0, "confidence": 0.8, "evidence_ids": ["card_8f21#c2"], "reason": "draft"}
    examples = [to_messages("risk", "risk@v1", "idea", [{"evidence_id": "card_8f21#c2", "quote": "q"}], None, answer) for _ in range(2)]
    examples[0]["meta"] = {"example_id": "idea_a:risk:r0", "checked": False}
    examples[1]["meta"] = {"example_id": "idea_a:risk:r1", "checked": False}
    assert build_dataset.apply_checked(examples, tmp_path / "checked.jsonl") == 1
    assert json.loads(examples[0]["messages"][2]["content"])["score"] == 2.0
    assert (
        examples[0]["meta"]["checked"] is True
        and examples[0]["meta"]["checked_by"] == "salman"
        and examples[0]["meta"]["original_label"]["score"] == 4.0
    )
    assert examples[1]["meta"]["checked"] is False


def test_the_review_sheet_rejects_an_unknown_checker_and_an_out_of_range_score(tmp_path: Path) -> None:
    sheet = tmp_path / "review_sheet.csv"
    for fields, message in (
        ({"human_score": "3", "checked_by": "bot"}, "checked_by"),
        ({"human_score": "9", "checked_by": "ibrahim"}, "0-5"),
    ):
        with sheet.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=review.FIELDS)
            writer.writeheader()
            writer.writerow(
                {
                    "example_id": "e",
                    "dimension": "risk",
                    "draft_score": "1",
                    "draft_confidence": "0.5",
                    "human_confidence": "",
                    "notes": "",
                    **fields,
                }
            )
        with pytest.raises(SystemExit) as raised:
            review.apply_sheet(tmp_path)
        assert message in str(raised.value)


# ------------------------------------------------------------------ training plan (no GPU needed)


def test_dry_run_plans_the_run_and_records_the_settings(capsys: pytest.CaptureFixture[str]) -> None:
    from jobs.finetune import train

    config = train.load_config(ROOT / "jobs" / "finetune" / "config" / "qlora.yaml")
    assert train.main.__module__ == "jobs.finetune.train"
    plan = train.plan(config)
    assert plan["lora"]["r"] == 16 and plan["lora"]["alpha"] == 32 and plan["train_settings"]["learning_rate"] == 2.0e-4
    assert plan["train_examples"] + plan["validation_examples"] == len(rows("train.jsonl")) and plan["validation_examples"] > 0
    assert plan["test_examples_held_out"] == len(rows("test.jsonl")) and plan["total_optimizer_steps"] > 0
    assert len(plan["dataset_sha256"]["train"]) == 64 and plan["audit"]["ideas_in_both_splits"] == 0


def test_validation_is_split_by_idea_out_of_the_training_ideas() -> None:
    from jobs.finetune import train

    meta = [m for m in rows("meta.jsonl") if m["split"] == "train"]
    train_rows, val_rows = train.split_validation(rows("train.jsonl"), meta, 10)
    train_ideas = {m["idea_id"] for m, r in zip(meta, rows("train.jsonl")) if r in train_rows}
    val_ideas = {m["idea_id"] for m, r in zip(meta, rows("train.jsonl")) if r in val_rows}
    assert not train_ideas & val_ideas and val_rows


def test_the_config_must_name_a_test_file_that_is_not_the_training_file(tmp_path: Path) -> None:
    from jobs.finetune import train

    bad = tmp_path / "bad.yaml"
    bad.write_text(
        "base_model: x\nseed: 1\ndata: {train: a.jsonl, test: a.jsonl}\nquantization: {}\nlora: {}\ntrain: {}\noutput: {}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        train.load_config(bad)
    incomplete = tmp_path / "incomplete.yaml"
    incomplete.write_text("base_model: x\n", encoding="utf-8")
    with pytest.raises(ValueError):
        train.load_config(incomplete)


def test_training_refuses_a_dataset_that_fails_the_audit(tmp_path: Path) -> None:
    from jobs.finetune import train

    for name in ("train.jsonl", "test.jsonl", "meta.jsonl"):
        (tmp_path / name).write_text((DATA / name).read_text(encoding="utf-8"), encoding="utf-8")
    meta = [json.loads(x) for x in (tmp_path / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    train_idea = next(m["idea_id"] for m in meta if m["split"] == "train")
    for m in meta:
        if m["idea_id"] == train_idea:
            m["split"] = "test"  # the same idea now appears on both sides of the split
    other = next(m for m in meta if m["split"] == "train")
    other["idea_id"] = train_idea
    (tmp_path / "meta.jsonl").write_text("".join(json.dumps(m) + chr(10) for m in meta), encoding="utf-8")
    config = train.load_config(ROOT / "jobs" / "finetune" / "config" / "qlora.yaml")
    with pytest.raises(SystemExit):
        train.plan(config, tmp_path)
