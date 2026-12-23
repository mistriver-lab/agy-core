"""Regression test for `gatekeeper audit-spec` CLI dispatch (SpecAuditor import)."""
import subprocess
import sys
from pathlib import Path


def test_audit_spec_cli_does_not_raise_name_error(tmp_path: Path):
    """Ensure `python -m agy_builder.gatekeeper audit-spec` runs without NameError."""
    res = subprocess.run(
        [sys.executable, "-m", "agy_builder.gatekeeper", "audit-spec", str(tmp_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    assert "NameError" not in res.stderr, f"CLI crashed with NameError:\n{res.stderr}"
    assert "全生命周期工程规范合规审计报告" in res.stdout
