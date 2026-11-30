"""Static audits that can run before the real modules exist (Tier-3 E1, A8, 1.3). JOINT."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _files(globs: list[str]) -> list[Path]:
    out: list[Path] = []
    for g in globs:
        out += [
            p for p in ROOT.glob(g) if p.is_file() and "tests" not in p.parts and p.suffix in (".py", ".yaml", ".yml", ".ts", ".tsx", ".js")
        ]
    return out


def test_no_hardcoded_localhost_in_images_or_manifests() -> None:
    hits = [
        str(p)
        for p in _files(["services/**/*", "k8s/**/*", "jobs/**/*"])
        if re.search(r"localhost|127\.0\.0\.1", p.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert not hits, f"hard-coded localhost in: {hits}"


def test_verdict_is_never_borderline() -> None:
    pat = re.compile(r"""["']verdict["']\s*[:=]\s*["']BORDERLINE["']|verdict\s*==\s*["']BORDERLINE["']""")
    hits = [
        str(p) for p in _files(["services/**/*", "schemas/*.py", "jobs/**/*"]) if pat.search(p.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert not hits, hits


def test_no_root_requirements_or_rogue_dirs() -> None:
    assert not (ROOT / "requirements.txt").exists()
    assert not (ROOT / "src").exists() and not (ROOT / "app").exists()


def test_verdict_service_has_no_llm_imports() -> None:
    r = subprocess.run(
        [sys.executable, str(ROOT / "eval/audits/ast_no_llm.py"), str(ROOT / "services/verdict")], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout
