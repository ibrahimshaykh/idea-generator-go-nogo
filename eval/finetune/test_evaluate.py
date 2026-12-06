"""The comparison harness: metrics are computed correctly for any backend, a broken backend is counted not crashed on, the rule
baseline reproduces its labels."""

import importlib.util
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("finetune_evaluate", HERE / "evaluate.py")
assert spec and spec.loader
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def example(score: float | None, ids: list[str], abstained: bool = False) -> dict[str, Any]:
    answer: dict[str, Any] = {"score": score, "confidence": 0.7, "evidence_ids": ids, "reason": "r"}
    if abstained:
        answer.update(abstained=True, confidence=0.0)
    user = "IDEA: x EVIDENCE: " + (" ".join(f"[{i}] q" for i in ids) if ids else "(none)")
    return {
        "messages": [
            {"role": "system", "content": "s"},
            {"role": "user", "content": user},
            {"role": "assistant", "content": json.dumps(answer)},
        ]
    }


GOOD = json.dumps({"score": 3.0, "confidence": 0.7, "evidence_ids": ["card_8f21#c2"], "reason": "ok"})


def test_metrics_for_a_scripted_backend() -> None:
    examples = [example(3.0, ["card_8f21#c2"]), example(5.0, ["card_8f21#c2"]), example(None, [], abstained=True)]
    abstain = json.dumps({"score": None, "confidence": 0.0, "evidence_ids": [], "reason": "none", "abstained": True})
    replies = iter([GOOD, GOOD, abstain])
    out = ev.evaluate(lambda messages: next(replies), examples)
    assert out["examples"] == 3 and out["scored"] == 2
    assert out["mae"] == 1.0 and out["within_1"] == 0.5  # errors 0 and 2
    assert out["valid_json_rate"] == 1.0 and out["real_evidence_id_share"] == 1.0 and out["abstention_agreement"] == 1.0
    assert out["latency_ms_p50"] is not None and out["cost_usd_per_score"] == 0.0


def test_invalid_json_fabricated_ids_and_crashes_are_counted_not_fatal() -> None:
    examples = [example(3.0, ["card_8f21#c2"]) for _ in range(4)]
    fabricated = json.dumps({"score": 3, "confidence": 0.5, "evidence_ids": ["card_dead#c9"], "reason": "x"})
    replies = iter(["not json", fabricated, GOOD])

    def flaky(messages: list[dict[str, str]]) -> str:
        try:
            return next(replies)
        except StopIteration as exc:
            raise RuntimeError("backend down") from exc

    out = ev.evaluate(flaky, examples)
    assert out["valid_json_rate"] == 0.25  # only the third answer is valid and cites a supplied id
    assert out["real_evidence_id_share"] == 0.5  # one real id out of two cited ids (the crash cited none)
    assert out["scored"] == 1


def test_the_rule_baseline_reproduces_its_own_draft_labels_on_the_committed_test_split() -> None:
    # Hand-checked rows carry human labels, which the rule baseline does not reproduce; only the draft-labelled rows qualify.
    meta = [json.loads(x) for x in (ev.DATA / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    flags = [m["checked"] for m in meta if m["split"] == "test"]
    examples = [row for row, checked in zip(ev.load_examples(checked_only=False), flags) if not checked]
    out = ev.evaluate(ev.rules_generator(), examples)
    assert len(examples) > 100 and out["valid_json_rate"] == 1.0 and out["real_evidence_id_share"] == 1.0
    assert out["mae"] == 0.0 and out["within_1"] == 1.0  # by construction: it generated these labels


def test_percentile_and_rendering() -> None:
    assert ev.percentile([1, 2, 3, 4], 0.95) > 3.5 and ev.percentile([], 0.5) == 0.0
    table = ev.render(
        {
            "rules@v1": {
                k: 1
                for k in (
                    "mae",
                    "within_1",
                    "valid_json_rate",
                    "real_evidence_id_share",
                    "abstention_agreement",
                    "latency_ms_p50",
                    "latency_ms_p95",
                    "cost_usd_per_score",
                )
            },
            "fine-tuned": None,
        },
        "basis",
        0,
    )
    assert "| not run |" in table.replace("not run", "| not run |") and "did not help" in table and "**0**" in table


def test_checked_only_evaluates_exactly_the_hand_checked_test_examples() -> None:
    meta = [json.loads(x) for x in (ev.DATA / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    checked_in_test = sum(1 for m in meta if m["split"] == "test" and m["checked"])
    assert len(ev.load_examples(checked_only=True)) == checked_in_test  # zero today; exactly the human-checked ones later
