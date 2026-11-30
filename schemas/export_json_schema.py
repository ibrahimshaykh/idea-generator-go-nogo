"""Regenerate schemas/json/*.json from schemas/models.py:  python schemas/export_json_schema.py"""

import json
from pathlib import Path

import models as m

out = Path(__file__).parent / "json"
out.mkdir(exist_ok=True)
for cls in (m.IdeaCard, m.StudentProfile, m.EvidenceItem, m.DimensionScore, m.Verdict, m.TraceRecord, m.ErrorEnvelope):
    (out / f"{cls.__name__}.schema.json").write_text(json.dumps(cls.model_json_schema(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("ok")
