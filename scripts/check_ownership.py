#!/usr/bin/env python3
"""Ownership guard -- required PR check (job name: ownership-guard).

Enforces OWNERSHIP.yml:
  1. resolves the PR author to `ibrahim` or `salman` via the login map;
  2. diffs `origin/main...HEAD`;
  3. fails if any changed path belongs to the OTHER member;
  4. fails if any changed path matches NO glob (rogue directory / duplicate-file guard);
  5. for `joint` paths requires branch `joint/*`, PR title prefix `joint:` and an APPROVED review
     from every member login (the PR author cannot approve their own PR on GitHub, so the author
     counts as implicitly approving; the OTHER member must have a current APPROVED review);
  6. fails if a FROZEN file changes outside a `joint/*` branch;
  7. prints a per-file ownership table on pass and on fail.

Environment (CI): PR_AUTHOR, PR_BRANCH, PR_TITLE, PR_NUMBER, GH_TOKEN, BASE_REF (default origin/main).
Offline/test flags: --files a,b --author LOGIN --branch B --title T --reviews-json FILE --ownership FILE
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

UNSET = "salman-login-unset"
MEMBERS = ("ibrahim", "salman")


def glob_to_regex(glob: str) -> re.Pattern[str]:
    out, i = [], 0
    while i < len(glob):
        c = glob[i]
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    return re.compile("^" + "".join(out) + "$")


class Ownership:
    def __init__(self, data: dict):
        self.logins: dict[str, str] = data["logins"]
        self.rules = [(r["glob"], r["owner"], glob_to_regex(r["glob"])) for r in data["rules"]]
        self.frozen = [glob_to_regex(g) for g in data.get("frozen", [])]
        bad = {o for _, o, _ in self.rules} - {"ibrahim", "salman", "joint"}
        if bad:
            raise SystemExit(f"OWNERSHIP.yml has invalid owner values: {sorted(bad)}")

    def owner_of(self, path: str) -> tuple[str, str] | None:
        for glob, owner, rx in self.rules:
            if rx.match(path):
                return owner, glob
        return None

    def is_frozen(self, path: str) -> bool:
        return any(rx.match(path) for rx in self.frozen)

    def nearest_glob(self, path: str) -> str:
        globs = [g for g, _, _ in self.rules]
        # prefer globs that share the longest directory prefix, then fall back to difflib similarity
        parts = path.split("/")
        for n in range(len(parts) - 1, 0, -1):
            prefix = "/".join(parts[:n]) + "/"
            cands = [g for g in globs if g.startswith(prefix)]
            if cands:
                return difflib.get_close_matches(path, cands, n=1, cutoff=0.0)[0]
        return (difflib.get_close_matches(path, globs, n=1, cutoff=0.0) or ["<none>"])[0]


def changed_files(base: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", f"{base}...HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return sorted(p for p in out.splitlines() if p.strip())


def fetch_reviews(pr: str | None) -> list[dict]:
    if not pr:
        return []
    out = subprocess.run(["gh", "pr", "view", pr, "--json", "reviews"], check=True, capture_output=True, text=True).stdout
    return json.loads(out).get("reviews", [])


def approved_logins(reviews: list[dict]) -> set[str]:
    """Latest decisive review per user (APPROVED / CHANGES_REQUESTED / DISMISSED); COMMENTED ignored."""
    latest: dict[str, str] = {}
    for rv in reviews:
        login = (rv.get("author") or {}).get("login") or rv.get("user", {}).get("login")
        state = rv.get("state")
        if login and state in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[login.lower()] = state
    return {u for u, s in latest.items() if s == "APPROVED"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ownership", default="OWNERSHIP.yml")
    ap.add_argument("--files")
    ap.add_argument("--author", default=os.environ.get("PR_AUTHOR", ""))
    ap.add_argument("--branch", default=os.environ.get("PR_BRANCH", ""))
    ap.add_argument("--title", default=os.environ.get("PR_TITLE", ""))
    ap.add_argument("--pr", default=os.environ.get("PR_NUMBER"))
    ap.add_argument("--base", default=os.environ.get("BASE_REF", "origin/main"))
    ap.add_argument("--reviews-json")
    a = ap.parse_args()

    own = Ownership(yaml.safe_load(Path(a.ownership).read_text(encoding="utf-8")))
    errors: list[str] = []

    # 1. author -> member
    login_to_member = {v.lower(): k for k, v in own.logins.items()}
    for m in MEMBERS:
        if own.logins.get(m, UNSET) == UNSET:
            errors.append(
                f"login map incomplete: logins.{m} is unset in OWNERSHIP.yml "
                f"(run scripts/set_login.sh {m} <github-login> on a joint/* branch)"
            )
    member = login_to_member.get(a.author.lower())
    if member is None:
        errors.append(f"PR author '{a.author}' is not in the OWNERSHIP.yml login map")

    files = [f for f in a.files.split(",") if f] if a.files else changed_files(a.base)
    if not files:
        errors.append("diff is empty: nothing to check")

    rows: list[tuple[str, str, str, str]] = []
    joint_touched = False
    for f in files:
        hit = own.owner_of(f)
        if hit is None:
            near = own.nearest_glob(f)
            errors.append(
                f"UNMATCHED PATH '{f}' matches no glob in OWNERSHIP.yml. Nearest legal glob: '{near}'. "
                f"Use an existing directory; do not invent new ones."
            )
            rows.append((f, "-", "-", "FAIL unmatched"))
            continue
        owner, glob = hit
        status = "ok"
        if owner == "joint":
            joint_touched = True
        elif member and owner != member:
            status = f"FAIL belongs to {owner}"
            errors.append(f"'{f}' belongs to {owner} (glob '{glob}') but the PR author is {member}")
        if own.is_frozen(f) and not a.branch.startswith("joint/"):
            status = "FAIL frozen"
            errors.append(f"'{f}' is FROZEN and may only change on a joint/* branch (branch is '{a.branch}')")
        rows.append((f, owner, glob, status))

    # 5. joint rules
    if joint_touched:
        if not a.branch.startswith("joint/"):
            errors.append(f"joint paths changed: branch must match joint/* (got '{a.branch}')")
        if not a.title.startswith("joint:"):
            errors.append(f"joint paths changed: PR title must start with 'joint:' (got '{a.title}')")
        reviews = json.loads(Path(a.reviews_json).read_text()) if a.reviews_json else fetch_reviews(a.pr)
        approved = approved_logins(reviews)
        for m in MEMBERS:
            login = own.logins[m].lower()
            if login == a.author.lower():
                continue  # GitHub forbids self-approval; the author is the implicit first approver
            if login not in approved:
                errors.append(f"joint paths changed: no current APPROVED review from {m} ({own.logins[m]})")

    w = max([len(r[0]) for r in rows] + [4])
    print(f"author={a.author or '?'} member={member or '?'} branch={a.branch or '?'} files={len(files)}")
    print(f"{'PATH':<{w}}  {'OWNER':<8} {'GLOB':<40} STATUS")
    for p, o, g, s in rows:
        print(f"{p:<{w}}  {o:<8} {g:<40} {s}")
    if errors:
        print("\nOWNERSHIP GUARD: FAIL")
        for e in dict.fromkeys(errors):
            print(f"  - {e}")
        return 1
    print("\nOWNERSHIP GUARD: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
