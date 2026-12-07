"""
苹果式统一系统 API (import agy) 与多维联合熔断门禁验证测试 (先红后绿)
验证:
1. 任何工程可通过极简 `import agy` 即插即用引用底座基础能力 (快照、测试门禁、飞地流转等)；
2. 彻底终结单维用户轮次造成的“虚假健康”，实证多维联合熔断 (工具步数 >= 250 或能耗 >= 500k 强制熔断)。
"""
import os
import sys
import json
import pytest
from pathlib import Path

# 将项目根目录加入模块搜索路径
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def test_01_agy_top_level_package_import():
    """
    【实证 1: 苹果式开箱即用 API】
    验证能够像苹果系统框架一样直接 `import agy`，
    且暴露 snapshot, verify, status, handover, bus 等核心系统级接口。
    在落地 agy 包前，此测试必须物理失败 (Red)。
    """
    try:
        import agy
    except ImportError as e:
        pytest.fail(f"无法导入顶层 agy 系统 API 模块: {e}")

    # 验证核心系统级原语已导出
    assert hasattr(agy, "snapshot"), "agy 缺少 snapshot 顶层 API"
    assert hasattr(agy, "verify"), "agy 缺少 verify 顶层 API"
    assert hasattr(agy, "status"), "agy 缺少 status 顶层 API"
    assert hasattr(agy, "handover"), "agy 缺少 handover 顶层 API"
    assert hasattr(agy, "bus"), "agy 缺少 bus 顶层 API"


def test_02_multidimensional_circuit_breaker(tmp_path):
    """
    【实证 2: 多维联合熔断，终结身体发烧体温计报正常的假象】
    构造真实极端场景:
    用户提问轮次只有 10 轮 (远小于 60 轮)，
    但后台执行了 260 次工具调用，累积上下文达到 520k Tokens。
    旧单维逻辑会误报 HEALTHY(GREEN)；
    新多维联合熔断必须如实判定为 RED_MELTDOWN (CRITICAL_MELTDOWN)！
    """
    brain_dir = tmp_path / "brain"
    conv_dir = brain_dir / "test-heavy-session-001"
    log_dir = conv_dir / ".system_generated" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    t_file = log_dir / "transcript.jsonl"

    # 生成 10 轮用户输入 + 260 次工具调用的高负荷日志
    with open(t_file, "w", encoding="utf-8") as f:
        for i in range(10):
            f.write(json.dumps({"type": "USER_INPUT", "content": f"用户复杂业务重构指令 {i}"}) + "\n")
            # 伴随大量工具调用与超长输出 (模拟超 500k Tokens 真实重构)
            f.write(json.dumps({
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": f"tool_{j}"} for j in range(26)],
                "content": "长篇大论的代码重构结果与测试输出 " * 1000
            }) + "\n")

    from agy_builder.gatekeeper import AGYGatekeeper
    gk = AGYGatekeeper(workspace_dir=tmp_path, brain_dir=brain_dir)
    metrics = gk.get_latest_session_metrics()

    # 验证提取出的多维指标真实无误
    assert metrics["user_turns"] == 10
    assert metrics["tool_steps"] == 260
    assert metrics["est_tokens_k"] >= 500

    # 核心硬门禁断言: 严禁因 user_turns=10 而谎报 HEALTHY！
    # 必须基于工具步数 (260 >= 250) 或能耗 (>= 500k) 判定为 RED_MELTDOWN！
    assert metrics["level"] == "RED_MELTDOWN", (
        f"多维熔断失效！工具深度已达 {metrics['tool_steps']} 步，能耗 {metrics['est_tokens_k']}k，"
        f"但系统却判定为 {metrics['level']} ({metrics['status']})！"
    )
    assert metrics["status"] == "CRITICAL_MELTDOWN"


def test_03_agy_system_api_functional_roundtrip(tmp_path):
    """
    【实证 3: 苹果式 API 功能端到端闭环】
    验证通过 `import agy` 可以一站式完成快照、门禁自检与状态读取。
    """
    import agy

    # 1. 模拟工程测试工作区
    test_proj = tmp_path / "my_writing_app"
    test_proj.mkdir(parents=True, exist_ok=True)
    (test_proj / "main.py").write_text("print('hello world')", encoding="utf-8")

    # 2. 像调用苹果 Foundation API 一样调用 agy.snapshot
    res_snap = agy.snapshot("保存大纲第一版", project_path=str(test_proj))
    assert res_snap["status"] == "success"
    assert "snapshot_id" in res_snap

    # 3. 读取状态
    res_stat = agy.status(workspace_dir=str(test_proj))
    assert "level" in res_stat
    assert "status" in res_stat
