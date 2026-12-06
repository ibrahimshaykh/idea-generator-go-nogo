import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "eval" / "finetune"))

import evaluate_gguf  # noqa: E402


def test_a_second_session_answers_only_what_is_missing(tmp_path):
    answer = json.dumps({"score": 3, "confidence": 0.5, "evidence_ids": [], "reason": "x"})
    example = {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}, {"role": "assistant", "content": answer}]}
    cache, calls = tmp_path / "answers.jsonl", []

    def generate(messages):
        calls.append(1)
        return answer

    evaluate_gguf.run(generate, [example] * 2, cache)
    result = evaluate_gguf.run(generate, [example] * 5, cache)
    assert len(calls) == 5 and result["examples"] == 5
