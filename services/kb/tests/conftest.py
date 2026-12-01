"""Fixtures for the M6 suite. The service package is loaded as `m6` so several services can each have a `src/` package."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "services" / "kb" / "src"
for path in (str(ROOT), str(Path(__file__).parent)):
    if path not in sys.path:
        sys.path.insert(0, path)
if "m6" not in sys.modules:
    spec = importlib.util.spec_from_file_location("m6", SRC / "__init__.py", submodule_search_locations=[str(SRC)])
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["m6"] = module
    spec.loader.exec_module(module)

from kb_helpers import NOW, card  # noqa: E402
from m6.index import MemoryIndex  # noqa: E402


@pytest.fixture()
def corpus() -> list[dict[str, Any]]:
    return [
        card(1, "Remindly", "Invoice reminders for freelancers who chase late payments", niche="fintech", published="2026-10-05"),
        card(
            2,
            "Kubeview",
            "A dashboard to monitor Kubernetes clusters and pods",
            source="github",
            niche="devops-infra",
            published="2025-03-01",
        ),
        card(
            3,
            "Flashly",
            "Flashcards with spaced repetition to learn a language",
            source="devto",
            niche="education",
            published="2026-06-10",
            fetched="2026-10-01",
        ),
        card(
            4,
            "Parkr",
            "Find free parking spots near campus before class",
            niche="travel-lifestyle",
            published="2026-09-01",
            sources=["hackernews", "github"],
        ),
        card(
            5,
            "Budgetly",
            "Personal budget tracker for students with simple expense categories",
            source="github",
            niche="fintech",
            published="2024-01-15",
        ),
        card(6, "Notebase", "Note taking app with markdown and offline sync", niche="productivity", published="2026-11-20"),
    ]


@pytest.fixture()
def index(corpus: list[dict[str, Any]]) -> MemoryIndex:
    idx = MemoryIndex(clock=lambda: NOW)
    idx.add_cards(corpus)
    return idx
