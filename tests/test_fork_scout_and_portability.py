import subprocess
from pathlib import Path

from agy_builder.fork_scout import (
    ForkScout,
    detect_hardcoded_user_paths,
    extract_python_symbols,
    scan_portability_leaks,
)
from agy_builder.opensource_sync import PRIVATE_VERTICAL_MODULES
from agy_builder.substrate_paths import default_desktop_dir, default_substrate_root

import pytest
pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return proc.stdout


def test_core_modules_have_no_hardcoded_personal_username():
    core_files = [
        p
        for p in (PROJECT_ROOT / "agy_builder").glob("*.py")
        if p.name not in PRIVATE_VERTICAL_MODULES
    ]
    core_files.append(PROJECT_ROOT / ".env.example")
    local_token = "219" + "20"
    leaks = scan_portability_leaks(core_files, forbidden_tokens=(local_token,))
    assert leaks == [], f"核心公版候选文件仍存在硬编码个人路径/标识: {leaks}"


def test_default_paths_respect_env_overrides(monkeypatch, tmp_path):
    custom_out = tmp_path / "CustomDesktop"
    custom_os = tmp_path / "CustomAGYOS"
    monkeypatch.setenv("AGY_DEFAULT_OUTPUT_DIR", str(custom_out))
    monkeypatch.setenv("AGY_OS_ROOT", str(custom_os))
    assert default_desktop_dir() == custom_out.resolve()
    assert default_substrate_root() == custom_os.resolve()

    monkeypatch.delenv("AGY_DEFAULT_OUTPUT_DIR")
    monkeypatch.delenv("AGY_OS_ROOT")
    fake_home = tmp_path / "HomeUser"
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.setenv("HOME", str(fake_home))
    assert default_desktop_dir() == (fake_home / "Desktop").resolve()
    assert default_substrate_root() == (fake_home / "Desktop" / "AGY-OS").resolve()


def test_fork_scout_inspects_ast_symbols_and_hardcoded_paths(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "dev@example.com")
    _git(repo, "config", "user.name", "Dev")

    rule_file = repo / "agy_builder" / "hook_rules.py"
    rule_file.parent.mkdir(parents=True)
    rule_file.write_text(
        "class BaseRule:\n    def check(self):\n        return True\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init main")

    # 模拟他人 Fork 魔改分支：新增一个规则方法 + 引入一个硬编码路径
    _git(repo, "checkout", "-b", "fork-mod")
    rule_file.write_text(
        "class BaseRule:\n"
        "    def check(self):\n        return True\n"
        "    def fast_guard(self):\n        return False\n\n"
        "def new_helper():\n"
        '    return r"C:\\Users\\' + 'dev_mod' + '\\Desktop\\demo"\n',
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fork mod")

    summary = ForkScout.inspect_fork(repo, base_ref="main", target_ref="fork-mod")
    assert summary["total_changed_files"] == 1
    item = summary["files"][0]
    assert item["category"] == "hook_or_gate"
    assert "BaseRule.fast_guard" in item["added_symbols"]
    assert "new_helper" in item["added_symbols"]
    assert item["hardcoded_users"] == ["dev_mod"]
    assert summary["dirty_hardcoded_files"] == ["agy_builder/hook_rules.py"]

    report = ForkScout.render_fork_report(summary)
    assert "BaseRule.fast_guard" in report
    assert "dev_mod" in report

    # 验证沙箱 worktree 创建与清理
    wt_dir = tmp_path / "sandbox_wt"
    ForkScout.create_sandbox_worktree(repo, "fork-mod", wt_dir)
    assert (wt_dir / "agy_builder" / "hook_rules.py").exists()
    ForkScout.remove_sandbox_worktree(repo, wt_dir)
    assert not wt_dir.exists()


def test_extract_symbols_and_regex_line_filtering():
    local_user = "219" + "20"
    src = (
        "import re\n"
        f"PAT = re.compile(r'C:\\\\Users\\\\{local_user}\\\\Desktop')\n"
        "def clean_fn():\n    return '/Users/<user>/Desktop'\n"
    )
    assert extract_python_symbols(src) == {"clean_fn"}
    assert detect_hardcoded_user_paths(src) == []
