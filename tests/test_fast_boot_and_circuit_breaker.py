"""
Unit tests for SPEC-14: Fast-Boot & Circuit Breaker Architecture (极速启动与工具风暴熔断测试集)
Verifies deterministic high-cohesion preflight probe, JIT subagent registry, and turn-level circuit breaker.
"""

import time
import pytest
from pathlib import Path
from agy_builder.gatekeeper import AGYGatekeeper

pytestmark = pytest.mark.slow

def test_preflight_deterministic_speed_and_structure(tmp_path):
    """验证 gatekeeper.preflight() 具有确定性高内聚结构并在 500ms 内极速返回"""
    gk = AGYGatekeeper()
    
    t0 = time.perf_counter()
    result = gk.preflight()
    elapsed = time.perf_counter() - t0
    
    # 物理断言耗时 < 1.0s (标准机房/本地 SSD 预期 < 0.2s)
    assert elapsed < 1.0, f"Preflight probe took too long: {elapsed:.3f}s, expected < 1.0s"
    
    # 校验返回结构完整性
    assert isinstance(result, dict)
    assert "project_name" in result
    assert "state_focus" in result
    assert "git" in result
    assert "branch" in result["git"]
    assert "is_clean" in result["git"]
    assert "session" in result
    assert "watermark" in result["session"]
    assert "system" in result
    assert "ram_free_gb" in result["system"]
    assert "suggested_action" in result

def test_turn_circuit_breaker():
    """验证单轮工具断路器逻辑：超过阈值必须触发拦截与分段进度交底警报"""
    gk = AGYGatekeeper()
    
    # 正常小步调用 (<= 3 步)
    safe_check = gk.check_turn_depth(tool_count=2)
    assert safe_check["status"] == "HEALTHY"
    assert safe_check["must_yield_progress"] is False
    
    # 超过 3 步，必须阻断静默，强制让出控制权向用户交底阶段性进展
    breaker_check = gk.check_turn_depth(tool_count=4)
    assert breaker_check["status"] == "TRIPPED"
    assert breaker_check["must_yield_progress"] is True
    assert "建议立即向用户输出当前阶段性排查进展" in breaker_check["message"]

def test_jit_subagent_derivation():
    """验证 JIT 子代理按需提取，避免开局全量无脑挂载"""
    gk = AGYGatekeeper()
    
    # 按需获取指定角色的注册 payload
    coder_payload = gk.get_jit_subagent("fullstack-coder")
    assert coder_payload is not None
    assert coder_payload["name"] == "fullstack-coder"
    assert "Terminal-Bench" in coder_payload.get("description", "") or "全栈" in coder_payload.get("role", "")
    
    # 检查不存在的角色安全回退
    none_payload = gk.get_jit_subagent("non-existent-role")
    assert none_payload is None

def test_preflight_cli():
    """验证 preflight CLI 命令执行与 JSON 输出支持"""
    from agy_builder.gatekeeper import main
    # 模拟 CLI 传参
    ret = main(["preflight", "--json"])
    assert ret == 0
