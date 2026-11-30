"""Tier-3 audit A1: prove services/verdict imports no model client / network / nondeterminism source.

Usage: python eval/audits/ast_no_llm.py services/verdict   (exit 1 on violation)
"""

import ast
import sys
from pathlib import Path

FORBIDDEN_ROOTS = {
    "openai",
    "anthropic",
    "httpx",
    "requests",
    "aiohttp",
    "urllib3",
    "socket",
    "transformers",
    "torch",
    "llama_cpp",
    "langchain",
    "langchain_core",
    "litellm",
    "random",
    "secrets",
    "time",
    "uuid",
    "ollama",
    "cohere",
    "google",
}
FORBIDDEN_FROM = {("urllib", "request"), ("datetime", "now"), ("datetime", "utcnow")}
FORBIDDEN_CALLS = {"now", "utcnow", "today", "random", "uuid4", "getenv"}


def violations(root: Path) -> list[str]:
    out: list[str] = []
    for f in sorted((root / "src").rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.split(".")[0] in FORBIDDEN_ROOTS:
                        out.append(f"{f}:{node.lineno} import {a.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in FORBIDDEN_ROOTS or (top, node.module.split(".")[-1]) in FORBIDDEN_FROM:
                    out.append(f"{f}:{node.lineno} from {node.module} import ...")
                for a in node.names:
                    if (node.module, a.name) in FORBIDDEN_FROM:
                        out.append(f"{f}:{node.lineno} from {node.module} import {a.name}")
            elif isinstance(node, ast.Call):
                fn = node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                if name in FORBIDDEN_CALLS and not f.name == "config.py":
                    out.append(f"{f}:{node.lineno} call to {name}() (nondeterministic or environment-dependent)")
    return out


if __name__ == "__main__":
    bad = violations(Path(sys.argv[1] if len(sys.argv) > 1 else "services/verdict"))
    print("\n".join(bad) if bad else "M11 imports are clean: no model client, no network, no nondeterminism")
    sys.exit(1 if bad else 0)
