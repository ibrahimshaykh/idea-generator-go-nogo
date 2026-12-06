"""Evaluates the published GGUF scorer on the held-out test split and survives a lost session: `evaluate_gguf.py MODEL.gguf`.

Every answer is appended to a cache file at once, and a rerun with that file skips the answered examples. Running metrics are
printed every `every` examples, so a notebook keeps partial results on screen even if the runtime disappears. The file it
writes states how many examples it covers."""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

import evaluate as ev  # noqa: E402


def replay(records: list[dict[str, Any]], examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Metrics over the answered examples; latency comes from the recorded calls, not from the replay."""
    answers = iter(r["raw"] for r in records)
    result = ev.evaluate(lambda messages: next(answers), examples[: len(records)])
    times = [r["ms"] for r in records]
    result["latency_ms_p50"] = round(median(times), 2) if times else None
    result["latency_ms_p95"] = round(ev.percentile(times, 0.95), 2) if times else None
    return result


def run(
    generate: ev.Generate,
    examples: list[dict[str, Any]],
    cache: Path,
    every: int = 25,
    on_save: Callable[[Path], None] = lambda path: None,
) -> dict[str, Any]:
    records = [json.loads(x) for x in cache.read_text(encoding="utf-8").splitlines() if x.strip()] if cache.exists() else []
    for index in range(len(records), len(examples)):
        started = time.perf_counter()
        try:
            raw = generate(examples[index]["messages"][:2])
        except Exception:  # noqa: BLE001 (a failed call is an invalid answer, never a crash)
            raw = ""
        records.append({"raw": raw, "ms": (time.perf_counter() - started) * 1000})
        with cache.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(records[-1]) + "\n")
        if len(records) % every == 0:
            print(len(records), "/", len(examples), json.dumps(replay(records, examples)), flush=True)
            on_save(cache)
    on_save(cache)
    return replay(records, examples)


def main(model_path: str, cache: Path = Path("gguf_answers.jsonl"), on_save: Callable[[Path], None] = lambda path: None) -> int:
    local = ev.local_generator(model_path)
    if local is None:
        print(f"no model at {model_path}", file=sys.stderr)
        return 1
    local([{"role": "system", "content": "ok"}, {"role": "user", "content": "ok"}])  # fail now if the model cannot load
    checked = sum(1 for x in (ev.DATA / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip() and json.loads(x)["checked"])
    only_checked = checked >= 60  # the spec evaluates on the hand-checked rows when there are enough
    examples = ev.load_examples(only_checked)
    result = run(local, examples, cache, on_save=on_save)
    results = {"rules@v1": ev.evaluate(ev.rules_generator(), examples), "fine-tuned (published GGUF)": result}
    basis = f"{result['examples']} held-out test examples, labels = " + (
        "human-checked" if only_checked else "DRAFT labels from `rules@v1` (not human-checked)"
    )
    out = HERE / "RESULTS_gguf.md"
    out.write_text(ev.render(results, basis, checked), encoding="utf-8", newline="\n")
    print(out.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
