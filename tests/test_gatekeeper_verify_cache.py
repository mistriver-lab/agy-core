"""
tests/test_gatekeeper_verify_cache.py
验证代码指纹与验证记录门禁机制 (T3: R3 根治)
红灯断言 4 种典型场景：
(a) 门禁通过后，不改代码再运行 --if-changed -> 跳过
(b) 提交了新代码但没验证 -> 不能跳过 (现有逻辑缺陷修复)
(c) 上次结果是失败 -> 不能跳过
(d) 只改了 .md 或 STATE.md -> 跳过
"""
import os
import json
import shutil
import subprocess
import tempfile
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from agy_builder.gatekeeper import AGYGatekeeper, main



pytestmark = pytest.mark.slow
@pytest.fixture
def git_repo_dir(tmp_path):
    """构建一个自包含的真实独立临时 Git 仓库"""
    subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "TestUser"], cwd=str(tmp_path), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(tmp_path), check=True)
    
    # 写入初始代码文件与 .gitignore
    (tmp_path / ".gitignore").write_text(".agents/cache/\n", encoding="utf-8")
    (tmp_path / "hello.py").write_text("print('hello world')\n", encoding="utf-8")
    (tmp_path / "STATE.md").write_text("# STATE\n", encoding="utf-8")
    
    subprocess.run(["git", "add", "."], cwd=str(tmp_path), check=True)
    subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(tmp_path), check=True)
    return tmp_path


def test_scenario_a_verified_then_skip(git_repo_dir):
    """(a) 门禁通过后，不改代码再运行 should_skip_verification -> 跳过"""
    gk = AGYGatekeeper(workspace_dir=git_repo_dir)
    assert not gk.should_skip_verification()
    
    # 模拟一次成功的验证
    gk.save_verify_cache({"success": True, "mode": "quick", "passed_count": 5})
    assert gk.should_skip_verification() is True


def test_scenario_b_new_code_committed_not_skipped(git_repo_dir):
    """(b) 提交了新代码但没验证 -> 不能跳过 (现有逻辑缺陷修复)"""
    gk = AGYGatekeeper(workspace_dir=git_repo_dir)
    # 模拟当前版本已通过
    gk.save_verify_cache({"success": True, "mode": "quick", "passed_count": 5})
    assert gk.should_skip_verification() is True
    
    # 修改并提交新代码：git status 清空，但指纹已变更
    (git_repo_dir / "new_feature.py").write_text("def feat(): pass\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(git_repo_dir), check=True)
    subprocess.run(["git", "commit", "-m", "feat: new feature"], cwd=str(git_repo_dir), check=True)
    
    # 真实 git status 为空，但因为有新代码且未验证，严禁跳过！
    status_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(git_repo_dir), capture_output=True, text=True)
    assert status_res.stdout.strip() == ""
    assert gk.should_skip_verification() is False


def test_scenario_c_last_verify_failed_not_skipped(git_repo_dir):
    """(c) 上次结果是失败 -> 不能跳过"""
    gk = AGYGatekeeper(workspace_dir=git_repo_dir)
    # 模拟上次验证失败
    gk.save_verify_cache({"success": False, "mode": "quick", "passed_count": 0, "failed_count": 1})
    assert gk.should_skip_verification() is False


def test_scenario_d_only_docs_or_state_changed_skipped(git_repo_dir):
    """(d) 只改了 .md 或 STATE.md -> 跳过"""
    gk = AGYGatekeeper(workspace_dir=git_repo_dir)
    # 记录当前代码指纹通过
    gk.save_verify_cache({"success": True, "mode": "quick", "passed_count": 5})
    assert gk.should_skip_verification() is True
    
    # 修改 STATE.md 和 README.md
    (git_repo_dir / "STATE.md").write_text("# STATE UPDATE\n- updated", encoding="utf-8")
    (git_repo_dir / "README.md").write_text("# DOCS\n", encoding="utf-8")
    
    # 代码文件未变，指纹不变，应跳过
    assert gk.should_skip_verification() is True


def test_cli_integration_skip_output(git_repo_dir, capsys):
    """CLI verify --if-changed 集成测试：成功后二次运行输出 [SKIP]"""
    gk = AGYGatekeeper(workspace_dir=git_repo_dir)
    gk.save_verify_cache({"success": True, "mode": "quick", "passed_count": 5})
    
    with patch("agy_builder.gatekeeper.AGYGatekeeper", return_value=gk):
        code = main(["verify", "--if-changed"])
        assert code == 0
        captured = capsys.readouterr()
        assert "⏭️ [SKIP]" in captured.out
