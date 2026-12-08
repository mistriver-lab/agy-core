"""
Tests for Hybrid Desktop Driver (Codex级桌面混合控制中枢)
"""

import os
import time
import tempfile
import pytest
from agy_builder.hybrid_desktop_driver import (
    TrackType,
    RefSpec,
    PostActionAssertion,
    AgentDesktopAdapter,
    HybridDesktopDriver,
    HybridAction,
    ExecutionResult
)
from agy_builder.computer_use_bridge import ScreenViewport

pytestmark = pytest.mark.slow

def test_ref_spec_validation_and_powershell_quoting():
    # 合法 Ref 格式
    ref1 = RefSpec("@s8f3k2p9:e1")
    assert ref1.is_valid is True
    assert ref1.snapshot_id == "s8f3k2p9"
    assert ref1.element_id == "e1"
    # PowerShell 单引号包裹防 Splatting 变量吞没
    assert ref1.to_powershell_safe() == "'@s8f3k2p9:e1'"

    # 已经单引号包裹的依然保持正确
    ref_quoted = RefSpec("'@s8f3k2p9:e5'")
    assert ref_quoted.is_valid is True
    assert ref_quoted.to_powershell_safe() == "'@s8f3k2p9:e5'"

    # 非法 Ref 格式 (无 snapshot ID / 裸 @e1)
    invalid1 = RefSpec("@e1")
    assert invalid1.is_valid is False
    assert invalid1.snapshot_id is None

    invalid2 = RefSpec("plain_text")
    assert invalid2.is_valid is False

def test_tri_track_routing_strategy():
    driver = HybridDesktopDriver()

    # 1. Web 浏览器上下文 -> CDP 专线
    track_web = driver.route_strategy(
        intent="在Chrome页面中点击登录按钮",
        target_context={"app": "chrome.exe", "is_web": True}
    )
    assert track_web == TrackType.CDP_BROWSER

    # 2. 具备明确 UIA 语义控件的 Windows 应用 -> UIA 无头快车道
    track_uia = driver.route_strategy(
        intent="点击保存文件按钮",
        target_context={"app": "notepad.exe", "available_elements": [{"name": "Save", "role": "button"}]}
    )
    assert track_uia == TrackType.UIA_SEMANTIC

    # 3. Canvas、游戏或无 UIA 渲染元素 -> 视觉视口兜底
    track_vision = driver.route_strategy(
        intent="点击绘图区中心点",
        target_context={"app": "mspaint.exe", "is_canvas": True, "available_elements": []}
    )
    assert track_vision == TrackType.VISION_GROUNDING

def test_post_action_assertions():
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = os.path.join(tmpdir, "output.txt")
        t_before = time.time() - 1

        # 断言未生成文件失败
        ok, msg = PostActionAssertion.assert_file_written(test_file)
        assert ok is False
        assert "不存在" in msg

        # 写入真实文件
        with open(test_file, "w", encoding="utf-8") as f:
            f.write("Hello Codex Desktop Automation")

        # 断言已生成且大小充足
        ok, msg = PostActionAssertion.assert_file_written(test_file, min_bytes=5, min_mtime=t_before)
        assert ok is True
        assert "合格" in msg

        # 窗口标题断言 (大小写不敏感匹配)
        ok, msg = PostActionAssertion.assert_window_title("Notepad", "Untitled - Notepad")
        assert ok is True

        ok, msg = PostActionAssertion.assert_window_title("Calculator", "Untitled - Notepad")
        assert ok is False
        assert "不匹配" in msg

        # UI 文本断言
        ok, msg = PostActionAssertion.assert_ui_text_contains("保存成功 (Saved successfully)", "保存成功")
        assert ok is True

def test_agent_desktop_adapter_json_envelope_parsing():
    adapter = AgentDesktopAdapter()

    # 1. 成功信封解析
    success_json = '{"version":"2.5","ok":true,"command":"click","data":{"disposition":{"delivery":"delivered_verified","retry":"unsafe"}}}'
    res = adapter.parse_envelope(success_json)
    assert res["ok"] is True
    assert res["delivery"] == "delivered_verified"
    assert res["retry"] == "unsafe"

    # 2. STALE_REF 失败信封解析
    stale_json = '{"version":"2.5","ok":false,"command":"click","error":{"code":"STALE_REF","message":"The element is stale","disposition":{"delivery":"not_delivered","retry":"safe"}}}'
    res_stale = adapter.parse_envelope(stale_json)
    assert res_stale["ok"] is False
    assert res_stale["code"] == "STALE_REF"
    assert res_stale["retry"] == "safe"

    # 3. 畸形 JSON 容错
    res_bad = adapter.parse_envelope("Not JSON")
    assert res_bad["ok"] is False
    assert res_bad["code"] == "INVALID_JSON"

def test_safety_guard_blocks_dangerous_actions():
    driver = HybridDesktopDriver()

    # 阻断高危按键组合
    action_danger = HybridAction(
        action_type="press",
        track=TrackType.UIA_SEMANTIC,
        args={"keys": "win+l"},
        intent="锁屏测试"
    )
    is_safe, reason = driver.validate_safety(action_danger)
    assert is_safe is False
    assert "高危快捷键" in reason

    # 阻断杀死保护进程
    action_kill = HybridAction(
        action_type="close_app",
        track=TrackType.UIA_SEMANTIC,
        args={"app": "explorer.exe"},
        intent="关闭资源管理器"
    )
    is_safe_kill, reason_kill = driver.validate_safety(action_kill)
    assert is_safe_kill is False
    assert "受保护的系统进程" in reason_kill

def test_hybrid_driver_auto_healing_stale_ref_to_vision():
    # 模拟适配器：首次调用 UIA 返回 STALE_REF
    class MockAdapter:
        def execute(self, cmd, args):
            if cmd == "click" and "@s8f3k2p9:e1" in args:
                return {
                    "ok": False,
                    "code": "STALE_REF",
                    "message": "Ref is stale",
                    "delivery": "not_delivered",
                    "retry": "safe"
                }
            return {"ok": True, "delivery": "delivered_verified", "data": {}}

    driver = HybridDesktopDriver(agent_adapter=MockAdapter())

    # 初始动作走 UIA
    action = HybridAction(
        action_type="click",
        track=TrackType.UIA_SEMANTIC,
        args={"ref": "@s8f3k2p9:e1", "fallback_xy": (500, 200)},
        intent="点击保存"
    )

    # 开启 auto_heal，当 UIA 发生 STALE_REF 时，平滑降级到视觉视口 Grounding
    result = driver.execute_with_assertion(action, auto_heal=True)
    assert result.success is True
    assert result.healed is True
    assert result.final_track == TrackType.VISION_GROUNDING
    assert result.mcp_call is not None
    assert result.mcp_call.tool_name == "click"
    assert result.mcp_call.to_dict()["server"] == "cua-driver"

def test_execute_with_assertion_flow():
    with tempfile.TemporaryDirectory() as tmpdir:
        target_path = os.path.join(tmpdir, "doc.txt")

        class MockAdapter:
            def execute(self, cmd, args):
                # 模拟执行 click 成功并同时落盘文件
                with open(target_path, "w", encoding="utf-8") as f:
                    f.write("Saved Content")
                return {"ok": True, "delivery": "delivered_verified", "data": {}}

        driver = HybridDesktopDriver(agent_adapter=MockAdapter())

        action = HybridAction(
            action_type="click",
            track=TrackType.UIA_SEMANTIC,
            args={"ref": "@s8f3k2p9:e2"},
            intent="点击保存文件"
        )

        assertion = lambda: PostActionAssertion.assert_file_written(target_path, min_bytes=3)

        result = driver.execute_with_assertion(action, assertion=assertion)
        assert result.success is True
        assert result.assertion_passed is True
        assert "合格" in result.assertion_message


def test_cua_element_token_ref_spec_and_native_batch():
    # 1. 原生 cua-driver 0.73.3 element_token 识别 (s0000002a:14)
    cua_ref = RefSpec("s0000002a:14")
    assert cua_ref.is_valid is True
    assert cua_ref.is_cua_token is True
    assert cua_ref.snapshot_id == "s0000002a"
    assert cua_ref.element_id == "14"
    assert cua_ref.to_element_token() == "s0000002a:14"

    # 旧版 agent-desktop RefSpec 保持兼容
    legacy_ref = RefSpec("@s8f3k2p9:e1")
    assert legacy_ref.is_valid is True
    assert legacy_ref.is_cua_token is False
    assert legacy_ref.to_powershell_safe() == "'@s8f3k2p9:e1'"

    # 2. HybridDesktopDriver 原生批处理构建
    driver = HybridDesktopDriver()
    batch_call = driver.build_cua_batch(
        steps=[
            {"set_value": {"role": "textfield", "name": "搜索", "value": "cua-driver"}},
            {"click": {"role": "button", "name": "查询"}},
        ],
        app="Notepad",
        session="hybrid-1",
    )
    assert batch_call.tool_name == "run_steps"
    assert batch_call.to_dict()["server"] == "cua-driver"
    assert batch_call.arguments["app"] == "Notepad"
    assert batch_call.arguments["session"] == "hybrid-1"
    assert batch_call.arguments["observe"] == {}
