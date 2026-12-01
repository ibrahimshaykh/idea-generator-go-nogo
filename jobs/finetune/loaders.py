"""Load sibling services' source as packages by path (they are separate images, so they are never imported by name).

`m6` = the KB retrieval core, `m9` = M9's feature functions, `m10` = the scorer's rule baseline and prompt. Dev-time only: the
training and evaluation jobs need the same code the services run, never a copy of it."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SERVICES = {"m6": "kb", "m9": "validators", "m10": "scorer"}


def load(name: str) -> Any:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if name not in sys.modules:
        src = ROOT / "services" / SERVICES[name] / "src"
        spec = importlib.util.spec_from_file_location(name, src / "__init__.py", submodule_search_locations=[str(src)])
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]
