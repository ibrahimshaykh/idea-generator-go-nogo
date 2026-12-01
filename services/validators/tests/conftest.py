"""Fixtures for the M9 suite. The service package is loaded as `m9` (and the scorer as `m10`) so services can each have a `src/`."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for path in (str(ROOT), str(Path(__file__).parent)):
    if path not in sys.path:
        sys.path.insert(0, path)


def load(name: str, service: str) -> None:
    if name not in sys.modules:
        src = ROOT / "services" / service / "src"
        spec = importlib.util.spec_from_file_location(name, src / "__init__.py", submodule_search_locations=[str(src)])
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)


load("m9", "validators")
load("m10", "scorer")
