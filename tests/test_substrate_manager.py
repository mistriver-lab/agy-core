"""
Tests for SubstrateManager in 项目构建器
验证项目构建器作为 AGY-OS 底座母港、工单治理中枢与全域 App 制造工厂的闭环能力
"""
import pytest
import sys
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.substrate_manager import SubstrateManager

def test_substrate_overview_and_feedback():
    sm = SubstrateManager()
    assert sm.is_substrate_available() is True
    
    overview = sm.get_overview()
    assert overview.get("kernel_status") == "ONLINE"
    assert overview.get("total_apps") >= 1
    
    feedbacks = sm.list_feedbacks()
    assert isinstance(feedbacks, list)

def test_substrate_verification_gate():
    sm = SubstrateManager()
    res = sm.verify_substrate()
    assert res.get("status") == "pass"
    assert res.get("returncode") == 0


def test_auto_mount_app_blocks_temp_and_pytest_paths(tmp_path):
    sm = SubstrateManager()
    res = sm.auto_mount_app("temp-polluted-app", tmp_path / "temp-polluted-app")
    assert res.get("status") == "skipped"
    assert res.get("reason") == "temp_or_test_path_blocked"
