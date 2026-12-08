"""
Tests for AGYGatekeeper (物理硬门禁中枢单元与集成测试)
覆盖：
1. status 检测步数与熔断判定 (健康/黄线预警/红线熔断)
2. scout 检索 GitHub 标杆与防爆装甲输出
3. verify 真实执行 pytest 并产出防伪满绿徽章与失败拦截
4. 退出码与错误拦截
"""
import os
import sys
import tempfile
import pytest
from pathlib import Path


pytestmark = pytest.mark.slow
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.gatekeeper import AGYGatekeeper

def test_gatekeeper_status_healthy(tmp_path):
    # 创建一个步数为 15 的 mock 会话
    brain_dir = tmp_path / "brain"
    conv_dir = brain_dir / "12345678-1234-1234-1234-123456789abc"
    log_dir = conv_dir / ".system_generated" / "logs"
    log_dir.mkdir(parents=True)
    
    t_file = log_dir / "transcript.jsonl"
    with open(t_file, "w", encoding="utf-8") as f:
        for i in range(15):
            f.write(f'{{"step": {i}, "content": "mock step line {i}"}}\n')
            
    gk = AGYGatekeeper(workspace_dir=tmp_path, brain_dir=brain_dir)
    metrics = gk.get_latest_session_metrics()
    
    assert metrics["steps"] == 15
    assert metrics["status"] == "HEALTHY"
    assert metrics["level"] == "GREEN"
    
    snapshot = gk.generate_snapshot_badge(project_name="测试工程", focus="功能开发")
    assert "🟢 PASS(15步)" in snapshot
    assert "《测试工程》" in snapshot

def test_gatekeeper_status_yellow_warning(tmp_path):
    # 创建步数为 65 的会话
    brain_dir = tmp_path / "brain"
    conv_dir = brain_dir / "12345678-1234-1234-1234-123456789abc"
    log_dir = conv_dir / ".system_generated" / "logs"
    log_dir.mkdir(parents=True)
    
    t_file = log_dir / "transcript.jsonl"
    with open(t_file, "w", encoding="utf-8") as f:
        for i in range(65):
            f.write(f'{{"step": {i}, "content": "mock step line {i}"}}\n')
            
    gk = AGYGatekeeper(workspace_dir=tmp_path, brain_dir=brain_dir)
    metrics = gk.get_latest_session_metrics()
    
    assert metrics["steps"] == 65
    assert metrics["status"] == "WARNING"
    assert metrics["level"] == "YELLOW_WARNING"
    
    snapshot = gk.generate_snapshot_badge(project_name="测试工程")
    assert "🟡 WARN(65步)" in snapshot

def test_gatekeeper_status_red_meltdown(tmp_path):
    # 创建步数为 85 的超限会话
    brain_dir = tmp_path / "brain"
    conv_dir = brain_dir / "12345678-1234-1234-1234-123456789abc"
    log_dir = conv_dir / ".system_generated" / "logs"
    log_dir.mkdir(parents=True)
    
    t_file = log_dir / "transcript.jsonl"
    with open(t_file, "w", encoding="utf-8") as f:
        for i in range(85):
            f.write(f'{{"step": {i}, "content": "mock step line {i}"}}\n')
            
    gk = AGYGatekeeper(workspace_dir=tmp_path, brain_dir=brain_dir)
    metrics = gk.get_latest_session_metrics()
    
    assert metrics["steps"] == 85
    assert metrics["status"] == "CRITICAL_MELTDOWN"
    assert metrics["level"] == "RED_MELTDOWN"
    
    snapshot = gk.generate_snapshot_badge(project_name="红楼")
    assert "🔴 MELTDOWN(85步)" in snapshot

def test_gatekeeper_scout():
    # 测试开源探索检索功能
    gk = AGYGatekeeper()
    res = gk.run_scout("agent workflow", limit=2)
    assert "candidates" in res
    candidates = res["candidates"]
    assert len(candidates) > 0
    # 确认具备防爆装甲与核心精髓
    first = candidates[0]
    assert "name" in first
    assert "html_url" in first

def test_gatekeeper_verify_pass(tmp_path):
    # 构造一个成功的假冒烟测试
    test_dir = tmp_path / "tests"
    test_dir.mkdir()
    smoke_file = test_dir / "test_smoke.py"
    smoke_file.write_text("def test_ok(): assert True\n", encoding="utf-8")
    
    gk = AGYGatekeeper(workspace_dir=tmp_path)
    res = gk.run_smoke_verification("tests/test_smoke.py")
    
    assert res["success"] is True
    assert res["returncode"] == 0
    assert "[VERIFIED PASS]" in res["badge"]
    assert res["passed_count"] == 1

def test_gatekeeper_verify_fail(tmp_path):
    # 构造一个失败的测试
    test_dir = tmp_path / "tests"
    test_dir.mkdir()
    smoke_file = test_dir / "test_smoke.py"
    smoke_file.write_text("def test_fail(): assert False\n", encoding="utf-8")
    
    gk = AGYGatekeeper(workspace_dir=tmp_path)
    res = gk.run_smoke_verification("tests/test_smoke.py")
    
    assert res["success"] is False
    assert res["returncode"] != 0
    assert "[VERIFIED FAILED]" in res["badge"]

def test_gatekeeper_audit_claims():
    gk = AGYGatekeeper()
    bad_res = gk.audit_claims("千真万确，这绝对是爆款铁律！")
    assert bad_res["passed"] is False
    assert len(bad_res["violations"]) >= 1

    good_res = gk.audit_claims("【⚠️ C级推断·未经实证】普通经验建议")
    assert good_res["passed"] is True

def test_gatekeeper_watch_command(tmp_path):
    from agy_builder.gatekeeper import main
    ledger = tmp_path / "test_ledger.md"
    code_pass = main(["watch", "python -c \"x = 1\"", "--ledger", str(ledger)])
    assert code_pass == 0

    code_fail = main(["watch", "python -c \"raise ValueError('boom')\"", "--ledger", str(ledger)])
    assert code_fail != 0
    assert ledger.exists()
    assert "ValueError" in ledger.read_text(encoding="utf-8")



def test_gatekeeper_verify_unparseable_output_is_not_green(tmp_path):
    """防假绿：退出码 0 但输出中解析不出任何用例统计时，不得臆造通过数判绿"""
    from unittest.mock import patch, MagicMock
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_smoke.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    gk = AGYGatekeeper(workspace_dir=tmp_path)
    fake = MagicMock(returncode=0, stdout="....", stderr="")
    with patch("agy_builder.gatekeeper.subprocess.run", return_value=fake):
        res = gk.run_smoke_verification("tests/test_smoke.py")
    assert res["success"] is False
    assert res["passed_count"] == 0
    assert "[VERIFIED PASS]" not in res["badge"]
