"""Guide mistake #3: M11 makes no model calls. AST scan of services/verdict + a negative test proving the scan can fail."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("ast_no_llm", ROOT / "eval/audits/ast_no_llm.py")
assert spec and spec.loader
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_verdict_service_imports_no_model_client_network_or_nondeterminism() -> None:
    assert audit.violations(ROOT / "services/verdict") == []


def test_audit_catches_a_forbidden_import(tmp_path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "bad.py").write_text("import openai\nfrom datetime import datetime\nx = datetime.now()\n", encoding="utf-8")
    found = audit.violations(tmp_path)
    assert any("openai" in v for v in found) and any("now()" in v for v in found)
