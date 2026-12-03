"""Protect immutable prompt versions and require a version bump for changed rubrics."""

import argparse
import re
import subprocess
from pathlib import Path

import yaml

PROMPT = re.compile(r"prompts/stream-[ab]/[^/]+/[^/]+@v\d+\.md")
RUBRIC = re.compile(r"rubrics/[^/]+\.yaml")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args]).decode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="origin/main")
    args = parser.parse_args()
    modified = git("diff", "--name-only", "--diff-filter=M", args.base, "HEAD", "--", "prompts", "rubrics").splitlines()
    errors = []
    for name in modified:
        if not (PROMPT.fullmatch(name) or RUBRIC.fullmatch(name)):
            continue
        old = git("show", f"{args.base}:{name}").replace("\r\n", "\n")
        new = Path(name).read_text(encoding="utf-8")
        if old == new:
            continue
        if PROMPT.fullmatch(name):
            errors.append(f"{name}: put revised prompt content in a new versioned file")
        elif yaml.safe_load(old)["version"] == yaml.safe_load(new)["version"]:
            errors.append(f"{name}: bump the rubric version")
    print("\n".join(errors) if errors else "Registry version policy OK")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
