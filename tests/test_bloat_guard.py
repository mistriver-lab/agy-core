"""bloat_guard 启动体积门禁单测"""
import json
from pathlib import Path

from agy_builder.bloat_guard import BloatGuard
from agy_builder import gatekeeper
from agy_builder.templates_registry import AVAILABLE_MCPS

import pytest
pytestmark = pytest.mark.slow


def _make_project(root: Path, rule_bytes: int, trigger: str = "always_on",
                  state_lines: int = 10, extra_entries: int = 0) -> Path:
    rules = root / ".agents" / "rules"
    rules.mkdir(parents=True)
    body = "x" * rule_bytes
    (rules / "a.md").write_text(f"---\ntrigger: {trigger}\n---\n{body}", encoding="utf-8")
    (root / "STATE.md").write_text("\n".join(f"l{i}" for i in range(state_lines)), encoding="utf-8")
    for i in range(extra_entries):
        (root / f"f{i}.txt").write_text("", encoding="utf-8")
    return root


def test_small_project_passes(tmp_path):
    p = _make_project(tmp_path / "ok", 500)
    assert BloatGuard(workspace_dir=p).check_project(p)["passed"]


def test_oversized_always_on_fails(tmp_path):
    p = _make_project(tmp_path / "big", 9000)
    r = BloatGuard(workspace_dir=p).check_project(p)
    assert not r["passed"]
    assert any("always_on" in v for v in r["violations"])


def test_manual_trigger_not_counted(tmp_path):
    p = _make_project(tmp_path / "man", 9000, trigger="manual")
    assert BloatGuard(workspace_dir=p).check_project(p)["metrics"]["always_on_bytes"] == 0


def test_missing_trigger_fails(tmp_path):
    p = tmp_path / "nt"
    (p / ".agents" / "rules").mkdir(parents=True)
    (p / ".agents" / "rules" / "a.md").write_text("no frontmatter", encoding="utf-8")
    assert not BloatGuard(workspace_dir=p).check_project(p)["passed"]


def test_state_and_root_limits(tmp_path):
    p = _make_project(tmp_path / "lim", 100, state_lines=60, extra_entries=45)
    v = " ".join(BloatGuard(workspace_dir=p).check_project(p)["violations"])
    assert "STATE.md" in v and "根目录" in v


def test_cli_exit_codes(tmp_path):
    bad = _make_project(tmp_path / "bad", 9000)
    good = _make_project(tmp_path / "good", 100)
    assert gatekeeper.main(["bloat-check", str(bad)]) == 1
    assert gatekeeper.main(["bloat-check", str(good)]) == 0


def test_archived_project_exempt(tmp_path):
    p = _make_project(tmp_path / 'arc', 9000, state_lines=90, extra_entries=50)
    (p / '.agents' / 'rules' / 'bloat_budget.json').write_text('{\"archived\": true}', encoding='utf-8')
    r = BloatGuard(workspace_dir=p).check_project(p)
    assert r['passed'] and r['archived']


def test_chrome_devtools_mcp_template_registered():
    assert "chrome-devtools" in AVAILABLE_MCPS
    cfg = AVAILABLE_MCPS["chrome-devtools"]
    assert cfg.command == "npx"
    assert "chrome-devtools-mcp@latest" in cfg.args
    assert "--slim" in cfg.args
    assert "--headless" in cfg.args
    assert "--no-usage-statistics" in cfg.args


def test_mcp_config_slim_chrome_devtools_with_cua_passes(tmp_path):
    p = _make_project(tmp_path / "mcp_ok", 500)
    mcp_cfg = {
        "mcpServers": {
            "filesystem": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "."]},
            "cua-driver": {"command": "cua-driver.exe", "args": ["mcp"]},
            "chrome-devtools": {
                "command": "npx",
                "args": ["-y", "chrome-devtools-mcp@latest", "--slim", "--headless", "--no-usage-statistics"],
            },
        }
    }
    (p / ".agents" / "mcp_config.json").write_text(json.dumps(mcp_cfg), encoding="utf-8")
    r = BloatGuard(workspace_dir=p).check_project(p)
    assert r["passed"] is True
    assert r["metrics"]["mcp_servers_count"] == 3


def test_mcp_config_chrome_devtools_missing_slim_fails(tmp_path):
    p = _make_project(tmp_path / "mcp_noslim", 500)
    mcp_cfg = {
        "mcpServers": {
            "chrome-devtools": {
                "command": "npx",
                "args": ["-y", "chrome-devtools-mcp@latest"],
            }
        }
    }
    (p / ".agents" / "mcp_config.json").write_text(json.dumps(mcp_cfg), encoding="utf-8")
    r = BloatGuard(workspace_dir=p).check_project(p)
    assert r["passed"] is False
    assert any("--slim" in v for v in r["violations"])


def test_mcp_config_redundant_browser_drivers_fails(tmp_path):
    p = _make_project(tmp_path / "mcp_dup", 500)
    mcp_cfg = {
        "mcpServers": {
            "cua-driver": {"command": "cua-driver.exe", "args": ["mcp"]},
            "playwright": {"command": "npx", "args": ["-y", "@playwright/mcp@latest"]},
        }
    }
    (p / ".agents" / "mcp_config.json").write_text(json.dumps(mcp_cfg), encoding="utf-8")
    r = BloatGuard(workspace_dir=p).check_project(p)
    assert r["passed"] is False
    assert any("重复浏览器驱动" in v for v in r["violations"])


def test_mcp_config_exceeds_server_budget_fails(tmp_path):
    p = _make_project(tmp_path / "mcp_over", 500)
    mcp_cfg = {
        "mcpServers": {
            f"svc-{i}": {"command": "npx", "args": ["-y", f"pkg-{i}"]}
            for i in range(6)
        }
    }
    (p / ".agents" / "mcp_config.json").write_text(json.dumps(mcp_cfg), encoding="utf-8")
    r = BloatGuard(workspace_dir=p).check_project(p)
    assert r["passed"] is False
    assert any("MCP 服务数量超标" in v for v in r["violations"])


def test_combined_global_and_project_always_on_budget(tmp_path, monkeypatch):
    fake_home = tmp_path / "home"
    global_rules = fake_home / ".gemini" / "config" / "rules"
    global_rules.mkdir(parents=True)
    (global_rules / "AGY_OS.md").write_bytes(b"g" * 7000)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    p = _make_project(tmp_path / "proj_combo", 6000)
    r = BloatGuard(workspace_dir=p).check_project(p)
    assert r["passed"] is False
    assert r["metrics"]["global_rules_bytes"] == 7000
    assert r["metrics"]["combined_always_on_bytes"] >= 13000
    assert any("联合体积超标" in v for v in r["violations"])
