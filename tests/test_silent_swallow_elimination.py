"""
物理验证与反虚伪整改门禁测试 (先红后绿)
验证代码库中潜伏的静默异常吞噬 (except: pass) 能够被物理感知、正确上报，并不再掩盖真实系统故障。
"""
import os
import sys
import json
import shutil
import tempfile
import pytest
from pathlib import Path

from agy_builder.anti_hypocrisy import AntiHypocrisyLinter
from agy_builder.snapshot_manager import SnapshotManager
from agy_builder.upgrader import ProjectUpgrader

pytestmark = pytest.mark.slow


def test_anti_hypocrisy_zero_tolerance_gate():
    """
    【硬门禁 1】代码库反虚伪 AST 零容忍断言:
    扫描 agy_builder 整个目录，静默异常吞噬 (SILENT_EXCEPTION_SWALLOW) 违规数必须为 0！
    当前代码库存在 31 处违规，在修复前此测试必须物理失败 (Red)，修复后方可满绿 (Green)。
    """
    pkg_dir = Path(__file__).resolve().parent.parent / "agy_builder"
    linter = AntiHypocrisyLinter()
    violations = linter.scan_directory(pkg_dir)
    
    # 提取静默异常吞噬违规
    swallow_violations = [v for v in violations if v.get("violation_type") == "SILENT_EXCEPTION_SWALLOW"]
    
    # 断言违规数为 0
    assert len(swallow_violations) == 0, (
        f"反虚伪硬门禁拦截失败！在 agy_builder 中仍潜伏 {len(swallow_violations)} 处静默异常吞噬！\n"
        + "\n".join([f" - {v['filename']}:{v['line_number']} -> {v['message']}" for v in swallow_violations[:10]])
    )


def test_snapshot_manager_reports_corrupted_meta(tmp_path):
    """
    【实证 2】快照管理器拒绝静默吞噬损坏的 meta.json:
    当历史快照目录中的 meta.json 损坏 (非合法 JSON) 时，
    list_snapshots 不应静默当作无事发生并将其彻底蒸发，
    而应识别出该快照损坏，并提供可观测标识与错误信息。
    """
    snap_dir = tmp_path / ".agents" / ".snapshots" / "snap_corrupted_001"
    snap_dir.mkdir(parents=True, exist_ok=True)
    bad_meta = snap_dir / "meta.json"
    bad_meta.write_text("{invalid json syntax, corrupted!", encoding="utf-8")

    # 同时创建一个正常的快照
    good_dir = tmp_path / ".agents" / ".snapshots" / "snap_good_002"
    good_dir.mkdir(parents=True, exist_ok=True)
    good_meta = good_dir / "meta.json"
    good_meta.write_text(json.dumps({"snapshot_id": "snap_good_002", "description": "正常快照"}), encoding="utf-8")

    snapshots = SnapshotManager.list_snapshots(str(tmp_path))
    
    # 验证正常快照被读出
    good_snaps = [s for s in snapshots if s.get("snapshot_id") == "snap_good_002"]
    assert len(good_snaps) == 1

    # 验证损坏的快照不会被静默吞掉消失无踪，而是带有 corrupted 标记
    corrupted_snaps = [s for s in snapshots if s.get("snapshot_id") == "snap_corrupted_001"]
    assert len(corrupted_snaps) == 1, "损坏的快照被静默丢弃吞噬，未能留存可观测记录！"
    assert corrupted_snaps[0].get("corrupted") is True
    assert "error" in corrupted_snaps[0]


def test_upgrader_protects_corrupted_mcp_config_from_silent_wipe(tmp_path):
    """
    【实证 3】升级器拒绝静默覆盖损坏的 mcp_config.json:
    当工程已有 mcp_config.json 格式破损时，旧逻辑若 except: pass 并继续 dump，
    将把用户带有自定义内容的破损文件直接冲刷覆盖。
    整改后必须显式备份破损文件 (如 .corrupt) 并记录告警，保护用户现场。
    """
    agents_dir = tmp_path / ".agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    mcp_file = agents_dir / "mcp_config.json"
    broken_content = '{\n  "mcpServers": {\n    "custom_db": {\n' # 未闭合的损坏 JSON
    mcp_file.write_text(broken_content, encoding="utf-8")

    upgrader = ProjectUpgrader(str(tmp_path))
    # 触发 MCP 配置处理
    upgrader.upgrade(mcps_to_add=["sqlite"])

    # 验证：损坏的原始文件必须保留备份，且不可被静默重置覆盖丢失
    backup_file = agents_dir / "mcp_config.json.corrupt"
    assert backup_file.exists(), "损坏的 mcp_config.json 未做安全现场保全，存在被静默覆盖风险！"
    assert backup_file.read_text(encoding="utf-8") == broken_content
