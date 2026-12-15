"""底座写权硬隔离 (step 1.6) 四象限回归测试。"""
from __future__ import annotations

from pathlib import Path

from agy_builder.global_hook_engine import (
    handle_pre_tool_use,
    is_mothership_workspace,
    is_protected_substrate_path,
)


def _desktop_path(name: str, *parts: str) -> str:
    return str((Path.home() / "Desktop" / name).joinpath(*parts))


def _gemini_config_path(*parts: str) -> str:
    return str((Path.home() / ".gemini" / "config").joinpath(*parts))


def test_child_workspace_denied_editing_substrate_paths():
    child_ws = _desktop_path("某业务子项目")
    for target in (
        _desktop_path("agy-core", "agy_builder", "gatekeeper.py"),
        _desktop_path("AGY-OS", "agy_os", "bus.py"),
        _desktop_path("项目构建器", "README.md"),
        _gemini_config_path("rules", "AGY_OS.md"),
    ):
        assert is_protected_substrate_path(target)
        res = handle_pre_tool_use(
            {
                "workspacePath": child_ws,
                "toolCall": {"name": "edit_file", "args": {"Path": target}},
            }
        )
        assert res["decision"] == "deny", f"Expected deny for {target}"
        assert "写权硬隔离" in res["reason"]


def test_child_workspace_allowed_editing_own_files():
    child_ws = _desktop_path("某业务子项目")
    own_file = _desktop_path("某业务子项目", "src", "app.py")
    assert not is_protected_substrate_path(own_file)
    res = handle_pre_tool_use(
        {
            "workspacePath": child_ws,
            "toolCall": {"name": "edit_file", "args": {"Path": own_file}},
        }
    )
    assert res["decision"] == "allow"


def test_child_subagent_still_denied_editing_substrate(monkeypatch):
    monkeypatch.setenv("AGY_SUBAGENT", "1")
    child_ws = _desktop_path("某业务子项目")
    res = handle_pre_tool_use(
        {
            "workspacePath": child_ws,
            "toolCall": {
                "name": "write_file",
                "args": {"Path": _desktop_path("agy-core", "agy_builder", "evil.py")},
            },
        }
    )
    assert res["decision"] == "deny"
    assert "写权硬隔离" in res["reason"]


def test_mothership_workspaces_allowed_editing_substrate():
    for mother in ("项目构建器", "agy-core", "AGY-OS"):
        ws = _desktop_path(mother)
        assert is_mothership_workspace({"workspacePath": ws})
        res = handle_pre_tool_use(
            {
                "workspacePath": ws,
                "toolCall": {
                    "name": "edit_file",
                    "args": {"Path": _desktop_path("agy-core", "agy_builder", "gatekeeper.py")},
                },
            }
        )
        assert res["decision"] == "allow", f"Expected allow for mothership {mother}"


def test_child_allowed_controlled_cli_and_bus_bridge():
    child_ws = _desktop_path("某业务子项目")
    bridge = _gemini_config_path("skills", "agy-os", "scripts", "agy_bridge.py")
    allowed_cmds = [
        "python -m agy_builder.gatekeeper hook-status",
        f'python "{_desktop_path("AGY-OS", "main.py")}" emit --sender app --target 项目构建器',
        f'python "{bridge}" feedback app title detail bug_report',
        f'python "{bridge}" feedback "电网工程合规与执业智枢" "更名同步" "原《配网基建》->《电网工程合规与执业智枢》; 已通过preflight" "feature_request"',
        f'python.exe "{bridge}" feedback "电网工程合规与执业智枢" "更名" "A -> B | C"',
        f'py -3 "{bridge}" list-feedback',
        f"python -c \"import sys; sys.path.insert(0, r'{_desktop_path('AGY-OS')}'); from agy_os.bus import AGYBus; print(AGYBus().poll_intents('app'))\"",
    ]
    for cmd in allowed_cmds:
        res = handle_pre_tool_use(
            {
                "workspacePath": child_ws,
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            }
        )
        assert res["decision"] == "allow", f"Unexpected deny for legal cmd: {cmd} -> {res}"


def test_child_denied_mutating_substrate_via_run_command():
    child_ws = _desktop_path("某业务子项目")
    bridge = _gemini_config_path("skills", "agy-os", "scripts", "agy_bridge.py")
    blocked_cmds = [
        f"Set-Content -Path '{_desktop_path('agy-core', 'agy_builder', 'x.py')}' -Value 'hack'",
        f"echo hack > {_gemini_config_path('rules', 'AGY_OS.md')}",
        f"python -c \"import pathlib; pathlib.Path(r'{_desktop_path('AGY-OS', 'main.py')}').write_text('hack')\"",
        f'python "{bridge}" feedback app title detail > "{_gemini_config_path("rules", "AGY_OS.md")}"',
        f'python "{bridge}" feedback app title "$(Set-Content {_gemini_config_path("rules", "AGY_OS.md")} hack)"',
    ]
    for cmd in blocked_cmds:
        res = handle_pre_tool_use(
            {
                "workspacePath": child_ws,
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            }
        )
        assert res["decision"] == "deny", f"Expected deny for mutating cmd: {cmd}"
        assert "写权硬隔离" in res["reason"]
