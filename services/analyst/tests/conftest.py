"""Fixtures for the M7 suite. The service package is loaded as `m7` so several services can each have a `src/` package."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "services" / "analyst" / "src"
for path in (str(ROOT), str(Path(__file__).parent)):
    if path not in sys.path:
        sys.path.insert(0, path)
if "m7" not in sys.modules:
    spec = importlib.util.spec_from_file_location("m7", SRC / "__init__.py", submodule_search_locations=[str(SRC)])
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["m7"] = module
    spec.loader.exec_module(module)
