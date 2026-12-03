#!/usr/bin/env python3
"""Local ownership and push guard. `main` has no branch protection, so these hooks are the only guard.
Usage (called by the hooks): guard.py pre-commit | guard.py pre-push (pushed refs on stdin)."""

from __future__ import annotations

import fnmatch
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_ownership import Ownership  # noqa: E402

ZERO = "0" * 40
MAIN = "refs/heads/main"
ARTEFACTS = ("traces/*", "output/*", "eval/results/*", "*.gguf", "*.safetensors")
KEEP = ("OWNER.md", ".gitkeep")  # skeleton markers inside otherwise ignored directories


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def ok(*args: str) -> bool:
    return subprocess.run(["git", *args], capture_output=True).returncode == 0


def load() -> tuple[Ownership, str]:
    data = yaml.safe_load(Path("OWNERSHIP.yml").read_text(encoding="utf-8"))
    email = subprocess.run(["git", "config", "user.email"], capture_output=True, text=True).stdout.strip().lower()
    for member, known in (data.get("emails") or {}).items():
        if email in [e.lower() for e in known]:
            return Ownership(data), member
    sys.exit(
        f"GUARD: git user.email '{email}' is not in the `emails` map of OWNERSHIP.yml.\n"
        "Set it with `git config user.email <your address>`, or add the address on a joint/* branch."
    )


def check_paths(own: Ownership, member: str, files: list[str], joint_ok: bool, where: str) -> list[str]:
    errors = []
    for path in files:
        hit = own.owner_of(path)
        if hit is None:
            errors.append(f"{where}: '{path}' matches no glob. Nearest legal glob: '{own.nearest_glob(path)}'")
            continue
        owner, glob = hit
        if owner not in (member, "joint"):
            errors.append(f"{where}: '{path}' belongs to {owner} (glob '{glob}'), you are {member}")
        if (owner == "joint" or own.is_frozen(path)) and not joint_ok:
            errors.append(f"{where}: '{path}' is joint or frozen: use a joint/* branch or start the commit message with 'joint:'")
    return errors


def artefacts(files: list[str]) -> list[str]:
    return [f for f in files if not f.endswith(KEEP) and any(fnmatch.fnmatch(f, p) for p in ARTEFACTS)]


def alembic_heads() -> list[str]:
    run = subprocess.run([sys.executable, "-m", "alembic", "heads"], capture_output=True, text=True)
    lines = [x for x in run.stdout.splitlines() if "(head)" in x]
    if run.returncode != 0 or len(lines) != 2 or not all(any(f"({label})" in x for x in lines) for label in ("app", "kb")):
        return [f"`alembic heads` must show exactly the heads app and kb, got: {lines or run.stderr.strip()[-300:]}"]
    return []


def pre_commit() -> list[str]:
    own, member = load()
    files = git("diff", "--cached", "--name-only", "--no-renames").split()
    # the commit message does not exist yet, so the joint rule is enforced at push time
    return check_paths(own, member, files, True, "staged")


def pre_push(lines: list[str]) -> list[str]:
    own, member = load()
    errors: list[str] = []
    for line in lines:
        local_ref, local, remote_ref, remote = line.split()
        if local == ZERO:
            if remote_ref == MAIN:
                errors.append("deleting main is not allowed")
            continue
        if remote_ref == MAIN:
            if remote != ZERO and not ok("merge-base", "--is-ancestor", remote, local):
                errors.append("push to main is not a fast-forward. Never force-push main: git fetch origin && git rebase origin/main")
            if ok("rev-parse", "origin/main") and not ok("merge-base", "--is-ancestor", "origin/main", local):
                errors.append("your branch is behind origin/main: git fetch origin && git rebase origin/main")
        base = [f"^{remote}"] if remote != ZERO and ok("cat-file", "-e", remote) else ["--not", "--remotes=origin"]
        branch = (local_ref if local_ref.startswith("refs/heads/") else remote_ref).removeprefix("refs/heads/")
        for commit in git("rev-list", "--no-merges", local, *base).split():
            email = git("show", "-s", "--format=%ae", commit).strip().lower()
            files = git("diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "--root", commit).split()
            errors += [f"ignored artefact in {commit[:7]}: {f}" for f in artefacts(files)]
            if email != git("config", "user.email").strip().lower():
                continue  # the other member's commits were checked by their own hooks
            subject = git("show", "-s", "--format=%s", commit)
            joint_ok = branch.startswith("joint/") or subject.startswith("joint:")
            errors += check_paths(own, member, files, joint_ok, commit[:7])
    return errors + alembic_heads()


def main() -> int:
    errors = pre_commit() if sys.argv[1] == "pre-commit" else pre_push([x for x in sys.stdin.read().splitlines() if x.strip()])
    for error in dict.fromkeys(errors):
        print(f"GUARD FAIL: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
