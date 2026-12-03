import hashlib
import json
from pathlib import Path

import yaml


def index(root: Path) -> dict:
    entries = {}
    for path in sorted((root / "prompts").glob("stream-*/*/*@v*.md")):
        raw = path.read_bytes()
        name, version = path.stem.split("@v", 1)
        entries[f"prompt/{path.stem}"] = {
            "name": name, "version": version, "sha256": hashlib.sha256(raw).hexdigest(), "path": path.relative_to(root).as_posix(),
        }
    prompts = sorted(entries.values(), key=lambda row: int(row["version"]))
    for row in prompts:
        entries[f"prompt/{row['name']}"] = row
    for path in sorted((root / "rubrics").glob("*.yaml")):
        raw = path.read_bytes()
        data = yaml.safe_load(raw)
        name = path.stem
        entries[f"rubric/{name}"] = {
            "name": name, "version": str(data["version"]), "sha256": hashlib.sha256(raw).hexdigest(),
            "path": path.relative_to(root).as_posix(),
        }
    return entries


if __name__ == "__main__":
    target = Path("registry/index.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(index(Path(".")), sort_keys=True), encoding="utf-8")
