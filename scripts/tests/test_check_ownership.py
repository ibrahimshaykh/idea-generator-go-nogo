"""Tests for the ownership guard. Runs the real script as a subprocess against a copy of OWNERSHIP.yml with both logins set."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_ownership.py"


@pytest.fixture()
def own(tmp_path: Path) -> Path:
    d = yaml.safe_load((ROOT / "OWNERSHIP.yml").read_text(encoding="utf-8"))
    d["logins"] = {"ibrahim": "ibrahimshaykh", "salman": "salman-test"}
    p = tmp_path / "OWNERSHIP.yml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    return p


def run(
    own: Path,
    files: str,
    author: str = "ibrahimshaykh",
    branch: str = "feat/x",
    title: str = "feat: x",
    reviews: list | None = None,
    tmp: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(SCRIPT), "--ownership", str(own), "--files", files, "--author", author, "--branch", branch, "--title", title]
    if reviews is not None:
        rf = own.parent / "reviews.json"
        rf.write_text(json.dumps(reviews))
        cmd += ["--reviews-json", str(rf)]
    else:
        rf = own.parent / "none.json"
        rf.write_text("[]")
        cmd += ["--reviews-json", str(rf)]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)


def test_own_paths_pass(own: Path) -> None:
    r = run(own, "services/verdict/src/engine.py,rubrics/demand_pain.yaml,eval/retrieval/queries.jsonl")
    assert r.returncode == 0, r.stdout


def test_other_members_path_fails(own: Path) -> None:
    r = run(own, "services/gateway/src/main.py")
    assert r.returncode == 1 and "belongs to salman" in r.stdout


def test_salman_cannot_touch_ibrahims_paths(own: Path) -> None:
    r = run(own, "services/kb/src/x.py", author="salman-test")
    assert r.returncode == 1 and "belongs to ibrahim" in r.stdout


@pytest.mark.parametrize("bad", ["services/knowledge_base/x.py", "src/app.py", "app/main.py", "requirements.txt"])
def test_rogue_paths_are_rejected_with_nearest_glob(own: Path, bad: str) -> None:
    r = run(own, bad)
    assert r.returncode == 1
    assert "UNMATCHED PATH" in r.stdout and "Nearest legal glob" in r.stdout and bad in r.stdout


def test_joint_needs_branch_title_and_other_approval(own: Path) -> None:
    f = "schemas/models.py"
    assert run(own, f).returncode == 1
    r = run(own, f, branch="joint/contracts", title="joint: tweak", reviews=[])
    assert r.returncode == 1 and "no current APPROVED review from salman" in r.stdout
    ok = run(own, f, branch="joint/contracts", title="joint: tweak", reviews=[{"author": {"login": "salman-test"}, "state": "APPROVED"}])
    assert ok.returncode == 0, ok.stdout


def test_stale_approval_superseded_by_changes_requested(own: Path) -> None:
    r = run(
        own,
        "README.md",
        branch="joint/readme",
        title="joint: readme",
        reviews=[
            {"author": {"login": "salman-test"}, "state": "APPROVED"},
            {"author": {"login": "salman-test"}, "state": "CHANGES_REQUESTED"},
        ],
    )
    assert r.returncode == 1


def test_frozen_file_off_joint_branch_fails(own: Path) -> None:
    r = run(own, "docs/PORT_MAP.md", branch="feat/ports", title="joint: ports")
    assert r.returncode == 1 and "FROZEN" in r.stdout


def test_unset_login_fails_closed(own: Path) -> None:
    ownership = yaml.safe_load(own.read_text(encoding="utf-8"))
    ownership["logins"]["salman"] = "salman-login-unset"
    own.write_text(yaml.safe_dump(ownership), encoding="utf-8")
    result = run(own, "services/kb/x.py")
    assert result.returncode == 1 and "login map incomplete" in result.stdout


def test_every_skeleton_dir_marker_is_owned(own: Path) -> None:
    """Stage 3: every OWNER.md / .gitkeep in the skeleton must match some glob (no orphan directories)."""
    files = [
        str(p.relative_to(ROOT)).replace("\\", "/")
        for p in ROOT.rglob("*")
        if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts and p.name in ("OWNER.md", ".gitkeep")
    ]
    assert files
    r = run(
        own,
        ",".join(files),
        author="ibrahimshaykh",
        branch="joint/x",
        title="joint: x",
        reviews=[{"author": {"login": "salman-test"}, "state": "APPROVED"}],
    )
    assert "UNMATCHED" not in r.stdout, r.stdout
