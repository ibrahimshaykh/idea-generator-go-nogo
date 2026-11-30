#!/usr/bin/env python3
"""Generate .github/CODEOWNERS from OWNERSHIP.yml (CODEOWNERS is last-match-wins, so rules are reversed).
Usage: gen_codeowners.py [--check]   (--check fails if the committed file differs)"""

import sys
from pathlib import Path

import yaml

d = yaml.safe_load(Path("OWNERSHIP.yml").read_text(encoding="utf-8"))
L = d["logins"]
who = {"ibrahim": f"@{L['ibrahim']}", "salman": f"@{L['salman']}", "joint": f"@{L['ibrahim']} @{L['salman']}"}
lines = [
    "# GENERATED from OWNERSHIP.yml by scripts/gen_codeowners.py -- do not edit by hand.",
    "# CODEOWNERS is last-match-wins, so rules appear in REVERSE order of OWNERSHIP.yml.",
    "",
]
for r in reversed(d["rules"]):
    g = r["glob"]
    g = "/" + g.lstrip("/")
    if g.endswith("/**"):
        g = g[:-3] + "/"
    lines.append(f"{g} {who[r['owner']]}")
out = "\n".join(lines) + "\n"
p = Path(".github/CODEOWNERS")
if "--check" in sys.argv:
    sys.exit(0 if p.exists() and p.read_text() == out else (print("CODEOWNERS out of date: run scripts/gen_codeowners.py") or 1))
p.write_text(out)
print("wrote", p)
