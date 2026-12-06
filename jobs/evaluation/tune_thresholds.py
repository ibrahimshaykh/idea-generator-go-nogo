"""Threshold tuning on the labelled set by replaying the M11 engine (harness/19 section 2). No model call, deterministic.

Input : eval/results/tuning/scores.json  {idea_id: verdict request body} (dimension scores, confidences, gate inputs from ONE
        system run; produced from the running system) and eval/labelled/labelled.jsonl (human verdicts).
Output: eval/results/tuning/before.json, after.json and the committed summary docs/report/tuning_summary.md.
Run   : python jobs/evaluation/tune_thresholds.py [--scores PATH] [--labelled PATH] [--seed 42]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import random
import sys
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABELS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")


def load_engine():
    """Load services/verdict/src as package `m11` (several services share the name `src`)."""
    if "m11" not in sys.modules:
        src = ROOT / "services" / "verdict" / "src"
        spec = importlib.util.spec_from_file_location("m11", src / "__init__.py", submodule_search_locations=[str(src)])
        module = importlib.util.module_from_spec(spec)
        sys.modules["m11"] = module
        spec.loader.exec_module(module)
    from m11 import config, engine

    return config, engine


def matrix(pairs: list[tuple[str, str]]) -> dict:
    """4x4 confusion matrix, rows = human, columns = system."""
    counts = Counter(pairs)
    return {h: {s: counts[h, s] for s in LABELS} for h in LABELS}


def metrics(pairs: list[tuple[str, str]]) -> dict:
    n = len(pairs)
    counts = Counter(pairs)
    return {
        "n": n,
        "agreement": sum(counts[x, x] for x in LABELS) / n if n else 0.0,
        "dangerous_go": counts["NO-GO", "GO"],  # system GO where the human said NO-GO
        "dangerous_go_rate": counts["NO-GO", "GO"] / n if n else 0.0,
        "missed_go": sum(v for (h, s), v in counts.items() if h == "GO" and s != "GO"),
        "per_class_recall": {x: counts[x, x] / max(1, sum(counts[x, s] for s in LABELS)) for x in LABELS},
        "confusion_matrix": matrix(pairs),
    }


def predict(engine, cfg, bodies: dict[str, dict], ids: list[str]) -> list[str]:
    return [engine.evaluate(bodies[i], cfg)["verdict"] for i in ids]


def candidates():
    yield from product(range(65, 81), range(40, 61), (1.0, 1.25, 1.5, 1.75, 2.0))


def distance(c, start=(70, 50, 1.5)) -> float:
    return abs(c[0] - start[0]) + abs(c[1] - start[1]) + 4 * abs(c[2] - start[2])


def choose(engine, base_cfg, bodies, human: dict[str, str], ids: list[str]):
    """Lexicographic: fewest dangerous GOs, highest agreement, smallest change from the starting values."""
    best = None
    for t_go, t_no, floor in candidates():
        cfg = replace(base_cfg, t_go=Decimal(t_go), t_no=Decimal(t_no), floor=Decimal(str(floor)))
        pairs = list(zip([human[i] for i in ids], predict(engine, cfg, bodies, ids)))
        m = metrics(pairs)
        key = (m["dangerous_go"], -m["agreement"], distance((t_go, t_no, floor)))
        if best is None or key < best[0]:
            best = (key, (t_go, t_no, floor), m)
    return best[1], best[2]


def run(scores_path: Path, labelled_path: Path, seed: int = 42, out_dir: Path | None = None) -> dict:
    config, engine = load_engine()
    base = config.load_config(ROOT / "config")
    bodies = json.loads(scores_path.read_text(encoding="utf-8"))
    labelled = {r["idea_id"]: r["human_verdict"] for r in map(json.loads, labelled_path.read_text(encoding="utf-8").splitlines()) if r}
    ids = sorted(set(bodies) & set(labelled))
    if len(ids) < 10:
        raise SystemExit(f"Only {len(ids)} ideas have both scores and a human verdict: run the system on the labelled set first")
    shuffled = ids[:]
    random.Random(seed).shuffle(shuffled)
    cut = round(len(ids) * 0.7)
    tune_ids, hold_ids = sorted(shuffled[:cut]), sorted(shuffled[cut:])
    start = (int(base.t_go), int(base.t_no), float(base.floor))
    best, tune_metrics = choose(engine, base, bodies, labelled, tune_ids)

    def evaluate(c, subset):
        cfg = replace(base, t_go=Decimal(c[0]), t_no=Decimal(c[1]), floor=Decimal(str(c[2])))
        return metrics(list(zip([labelled[i] for i in subset], predict(engine, cfg, bodies, subset))))

    before_all, before_hold = evaluate(start, ids), evaluate(start, hold_ids)
    after_hold = evaluate(best, hold_ids)
    keep_start = after_hold["agreement"] < before_hold["agreement"] or after_hold["dangerous_go"] > before_hold["dangerous_go"]
    final = start if keep_start else best  # do not overfit: tuned values must not be worse on the held-out 30%
    result = {
        "seed": seed,
        "n": len(ids),
        "tuned_on": len(tune_ids),
        "held_out": len(hold_ids),
        "start": start,
        "tuned": best,
        "final": final,
        "kept_starting_values": keep_start,
        "before_all": before_all,
        "after_all": evaluate(final, ids),
        "before_held_out": before_hold,
        "after_held_out": evaluate(final, hold_ids),
    }
    out = out_dir or ROOT / "eval" / "results" / "tuning"
    out.mkdir(parents=True, exist_ok=True)
    (out / "before.json").write_text(json.dumps({"thresholds": start, **before_all}, indent=2), encoding="utf-8")
    (out / "after.json").write_text(json.dumps({"thresholds": final, **result["after_all"]}, indent=2), encoding="utf-8")
    return result


def summary_md(r: dict) -> str:
    def table(title: str, m: dict) -> list[str]:
        rows = [
            f"**{title}** agreement {m['agreement']:.2f}, dangerous GO (system GO, human NO-GO) {m['dangerous_go']}, "
            f"missed GO {m['missed_go']}",
            "",
            "| human \\ system | " + " | ".join(LABELS) + " |",
            "|---|" + "---|" * len(LABELS),
        ]
        rows += [f"| {h} | " + " | ".join(str(m["confusion_matrix"][h][s]) for s in LABELS) + " |" for h in LABELS]
        return rows + [""]

    lines = [
        "# Threshold tuning summary (generated by `jobs/evaluation/tune_thresholds.py`; do not edit by hand)",
        "",
        f"{r['n']} labelled ideas, tuned on {r['tuned_on']}, held out {r['held_out']} (seed {r['seed']}). "
        f"Starting (T_go, T_no, floor) = {tuple(r['start'])}; "
        f"best on the tuning part = {tuple(r['tuned'])}; **final = {tuple(r['final'])}**"
        + (" (tuned values were not better on the held-out part, so the starting values are kept)." if r["kept_starting_values"] else "."),
        "",
    ]
    return "\n".join(
        lines
        + table("BEFORE (all ideas)", r["before_all"])
        + table("AFTER (all ideas)", r["after_all"])
        + table("BEFORE (held-out)", r["before_held_out"])
        + table("AFTER (held-out)", r["after_held_out"])
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", type=Path, default=ROOT / "eval" / "results" / "tuning" / "scores.json")
    parser.add_argument("--labelled", type=Path, default=ROOT / "eval" / "labelled" / "labelled.jsonl")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    outcome = run(args.scores, args.labelled, args.seed)
    (ROOT / "docs" / "report" / "tuning_summary.md").write_text(summary_md(outcome), encoding="utf-8", newline="\n")
    print(json.dumps({k: outcome[k] for k in ("n", "start", "tuned", "final", "kept_starting_values")}))
