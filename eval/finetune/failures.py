"""Concrete cases where the fine-tuned model misses (harness/14): run on the GPU session that holds the merged model.

`python eval/finetune/failures.py [out.json]` walks the held-out test split and keeps the first three cases of each kind:
scored although the label abstains, more than one point off, and invalid output."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2])]
import evaluate as ev  # noqa: E402

MODEL = "models/scorer-lora-v1/merged"
tok = AutoTokenizer.from_pretrained(MODEL)
model = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.float16, device_map="cuda").eval()
found: dict[str, list[dict[str, object]]] = {"scored_but_label_abstains": [], "off_by_more_than_1": [], "invalid": []}
for example in ev.load_examples(False):
    messages = example["messages"]
    x = tok.apply_chat_template(messages[:2], add_generation_prompt=True, return_tensors="pt", return_dict=True).to("cuda")
    with torch.no_grad():
        out = model.generate(**x, max_new_tokens=300, do_sample=False)
    raw = tok.decode(out[0][x["input_ids"].shape[1] :], skip_special_tokens=True)
    truth = json.loads(messages[2]["content"])
    try:
        answer = json.loads(raw)
        score, abstained = answer.get("score"), bool(answer.get("abstained"))
    except (ValueError, AttributeError):
        kind = "invalid"
    else:
        if truth.get("abstained"):
            kind = "" if abstained else "scored_but_label_abstains"
        else:
            kind = "off_by_more_than_1" if not abstained and abs(float(score or 0) - float(truth["score"])) > 1 else ""
    if kind and len(found[kind]) < 3:
        found[kind].append({"system": messages[0]["content"], "prompt": messages[1]["content"], "label": truth, "answer": raw})
        print(kind, len(found[kind]), flush=True)
    if all(len(found[k]) == 3 for k in ("scored_but_label_abstains", "off_by_more_than_1")):
        break
Path(sys.argv[1] if len(sys.argv) > 1 else "failures.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
