"""
tests/test_verify_if_changed.py
验证 gatekeeper verify --if-changed 核心逻辑 (SPEC-34 / T3)
"""
import subprocess
from unittest.mock import MagicMock, patch
import pytest

from agy_builder.gatekeeper import AGYGatekeeper, main



pytestmark = pytest.mark.slow
class TestVerifyIfChanged:
    def test_has_code_changes_with_py_changes(self, tmp_path):
        gk = AGYGatekeeper(workspace_dir=tmp_path)
        fake_stdout = " M agy_builder/gatekeeper.py\n?? tests/test_new.py\n"
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=fake_stdout, stderr="")
            assert gk.has_code_changes(repo_dir=tmp_path) is True

    def test_has_code_changes_with_ps1_js_ts(self, tmp_path):
        gk = AGYGatekeeper(workspace_dir=tmp_path)
        fake_stdout = " M scripts/deploy.ps1\n?? web/app.ts\n"
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=fake_stdout, stderr="")
            assert gk.has_code_changes(repo_dir=tmp_path) is True

    def test_has_code_changes_with_only_docs(self, tmp_path):
        gk = AGYGatekeeper(workspace_dir=tmp_path)
        fake_stdout = " M README.md\n M docs/ROUTING.md\n?? data/spec.json\n"
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=fake_stdout, stderr="")
            assert gk.has_code_changes(repo_dir=tmp_path) is False

    def test_has_code_changes_clean_working_tree(self, tmp_path):
        gk = AGYGatekeeper(workspace_dir=tmp_path)
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            assert gk.has_code_changes(repo_dir=tmp_path) is False

    def test_has_code_changes_non_git_repo(self, tmp_path):
        gk = AGYGatekeeper(workspace_dir=tmp_path)
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=128, stdout="", stderr="fatal: not a git repository")
            assert gk.has_code_changes(repo_dir=tmp_path) is None

    def test_has_code_changes_git_missing_or_error(self, tmp_path):
        gk = AGYGatekeeper(workspace_dir=tmp_path)
        with patch("subprocess.run", side_effect=FileNotFoundError):
            assert gk.has_code_changes(repo_dir=tmp_path) is None

    def test_cli_verify_if_changed_skip(self, capsys):
        with patch.object(AGYGatekeeper, "should_skip_verification", return_value=True):
            code = main(["verify", "--if-changed"])
            assert code == 0
            captured = capsys.readouterr()
            assert "⏭️ [SKIP] 无代码变更，跳过回归" in captured.out

    def test_cli_verify_if_changed_triggers_when_changes_present(self):
        with patch.object(AGYGatekeeper, "should_skip_verification", return_value=False):
            with patch.object(AGYGatekeeper, "run_smoke_verification") as mock_run:
                mock_run.return_value = {
                    "success": True,
                    "badge": "🟢 [VERIFIED PASS]",
                    "stdout": "1 passed",
                    "stderr": "",
                    "elapsed_ms": 10.0,
                    "passed_count": 1,
                    "failed_count": 0,
                }
                code = main(["verify", "--if-changed", "--quick"])
                assert code == 0
                mock_run.assert_called_once()

    def test_cli_verify_if_changed_triggers_fallback_when_non_git(self):
        with patch.object(AGYGatekeeper, "get_code_fingerprint", return_value=None):
            with patch.object(AGYGatekeeper, "run_smoke_verification") as mock_run:
                mock_run.return_value = {
                    "success": True,
                    "badge": "🟢 [VERIFIED PASS]",
                    "stdout": "1 passed",
                    "stderr": "",
                    "elapsed_ms": 10.0,
                    "passed_count": 1,
                    "failed_count": 0,
                }
                code = main(["verify", "--if-changed", "--quick"])
                assert code == 0
                mock_run.assert_called_once()
