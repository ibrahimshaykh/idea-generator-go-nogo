"""Fixtures for the M10 suite. The service package is loaded as `m10` so several services can each have a `src/` package."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "services" / "scorer" / "src"
for path in (str(ROOT), str(Path(__file__).parent)):
    if path not in sys.path:
        sys.path.insert(0, path)
if "m10" not in sys.modules:
    spec = importlib.util.spec_from_file_location("m10", SRC / "__init__.py", submodule_search_locations=[str(SRC)])
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["m10"] = module
    spec.loader.exec_module(module)


from sc_helpers import evidence  # noqa: E402


@pytest.fixture()
def ev() -> list[dict[str, Any]]:
    return evidence("card_8f21#c2", "card_77a1#c0", "card_91bc#c1")
