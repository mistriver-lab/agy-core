"""
Tests for Antigravity & Gemini 3.8 Computer Use Bridge (cua-driver 0.73.3)
"""

from agy_builder.computer_use_bridge import (
    BRIDGE_VERSION,
    DRIVER_SERVER,
    ScreenViewport,
    GeminiAction,
    MCPToolCall,
    ComputerUseBridge,
)

import pytest
pytestmark = pytest.mark.slow


def test_screen_viewport_normalization():
    vp = ScreenViewport(width=1920, height=1080)

    # 原点测试
    px, py = vp.normalize_to_physical(0, 0)
    assert px == 0
    assert py == 0

    # 极值测试 (999, 999 映射到 1919, 1079)
    px, py = vp.normalize_to_physical(999, 999)
    assert px == 1919
    assert py == 1079

    # 中点测试
    px, py = vp.normalize_to_physical(500, 500)
    assert 950 <= px <= 970
    assert 530 <= py <= 550

    # 越界钳位测试
    px, py = vp.normalize_to_physical(-50, 1500)
    assert px == 0
    assert py == 1079

    # 物理反向映射
    nx, ny = vp.physical_to_normalize(1919, 1079)
    assert nx == 999
    assert ny == 999


def test_screen_viewport_multi_monitor_offset():
    vp = ScreenViewport(width=1920, height=1080, offset_x=1920, offset_y=0)
    px, py = vp.normalize_to_physical(0, 0)
    assert px == 1920
    assert py == 0

    px, py = vp.normalize_to_physical(999, 999)
    assert px == 1920 + 1919
    assert py == 1079


def test_action_conversion_clicks_desktop_and_window_scope():
    assert BRIDGE_VERSION == "3.0.0"
    assert DRIVER_SERVER == "cua-driver"
    bridge = ComputerUseBridge(ScreenViewport(width=1000, height=1000))

    # 1. 默认桌面坐标系左键点击
    act = GeminiAction(action_type="click", args={"x": 500, "y": 200}, intent="点击确定按钮")
    call = bridge.convert_gemini_to_mcp(act)
    assert call.tool_name == "click"
    assert call.to_dict()["server"] == "cua-driver"
    assert call.arguments == {"x": 500, "y": 200, "button": "left", "scope": "desktop"}
    assert call.intent == "点击确定按钮"

    # 2. 窗口作用域 (pid + window_id) 双击
    act_double = GeminiAction(action_type="double_click", args={"x": 100, "y": 100})
    call_double = bridge.convert_gemini_to_mcp(act_double, pid=1234, window_id=5678, session="s1")
    assert call_double.tool_name == "click"
    assert call_double.arguments == {
        "x": 100,
        "y": 100,
        "button": "left",
        "count": 2,
        "pid": 1234,
        "window_id": 5678,
        "session": "s1",
    }

    # 3. 三击
    act_triple = GeminiAction(action_type="triple_click", args={"x": 100, "y": 100})
    call_triple = bridge.convert_gemini_to_mcp(act_triple)
    assert call_triple.tool_name == "click"
    assert call_triple.arguments["count"] == 3
    assert call_triple.arguments["button"] == "left"
    assert call_triple.arguments["scope"] == "desktop"

    # 4. 右键与中键
    act_right = GeminiAction(action_type="right_click", args={"x": 300, "y": 400})
    call_right = bridge.convert_gemini_to_mcp(act_right)
    assert call_right.tool_name == "click"
    assert call_right.arguments["button"] == "right"

    act_mid = GeminiAction(action_type="middle_click", args={"x": 300, "y": 400})
    call_mid = bridge.convert_gemini_to_mcp(act_mid)
    assert call_mid.tool_name == "click"
    assert call_mid.arguments["button"] == "middle"


def test_action_conversion_keyboard():
    bridge = ComputerUseBridge()

    # 1. 文本输入
    act_type = GeminiAction(action_type="type", args={"text": "Hello Antigravity"})
    call_type = bridge.convert_gemini_to_mcp(act_type, pid=4321)
    assert call_type.tool_name == "type_text"
    assert call_type.arguments == {"text": "Hello Antigravity", "pid": 4321}

    # 2. 文本输入带回车 -> run_steps 批处理且 enter 归一化为 return
    act_enter = GeminiAction(action_type="type", args={"text": "dir", "press_enter": True})
    call_enter = bridge.convert_gemini_to_mcp(act_enter, session="batch1")
    assert call_enter.tool_name == "run_steps"
    assert call_enter.arguments["session"] == "batch1"
    steps = call_enter.arguments["steps"]
    assert len(steps) == 2
    assert steps[0] == {"tool": "type_text", "args": {"text": "dir", "scope": "desktop"}}
    assert steps[1] == {"tool": "press_key", "args": {"key": "return", "scope": "desktop"}}

    # 3. 单键 (enter -> return, esc -> escape)
    call_enter_key = bridge.convert_gemini_to_mcp(GeminiAction("press_key", {"key": "enter"}))
    assert call_enter_key.tool_name == "press_key"
    assert call_enter_key.arguments["key"] == "return"

    call_esc = bridge.convert_gemini_to_mcp(GeminiAction("press_key", {"key": "esc"}))
    assert call_esc.arguments["key"] == "escape"

    # 4. 快捷键 (列表与字符串形式均转为数组)
    call_hotkey_list = bridge.convert_gemini_to_mcp(GeminiAction("hotkey", {"keys": ["ctrl", "s"]}))
    assert call_hotkey_list.tool_name == "hotkey"
    assert call_hotkey_list.arguments == {"keys": ["ctrl", "s"], "scope": "desktop"}

    call_hotkey_str = bridge.convert_gemini_to_mcp(GeminiAction("hotkey", {"keys": "Ctrl+Shift+Enter"}))
    assert call_hotkey_str.tool_name == "hotkey"
    assert call_hotkey_str.arguments["keys"] == ["ctrl", "shift", "return"]


def test_action_conversion_system_scroll_screenshot_wait():
    bridge = ComputerUseBridge(ScreenViewport(width=1000, height=1000))

    # 拖拽
    act_drag = GeminiAction("drag_and_drop", {"start_x": 10, "start_y": 20, "end_x": 500, "end_y": 600})
    call_drag = bridge.convert_gemini_to_mcp(act_drag)
    assert call_drag.tool_name == "drag"
    assert call_drag.arguments == {
        "from_x": 10,
        "from_y": 20,
        "to_x": 500,
        "to_y": 600,
        "scope": "desktop",
    }

    # 滚动
    act_scroll = GeminiAction("scroll", {"direction": "up", "magnitude_in_pixels": 400})
    call_scroll = bridge.convert_gemini_to_mcp(act_scroll)
    assert call_scroll.tool_name == "scroll"
    assert call_scroll.arguments == {"direction": "up", "amount": 4, "by": "line", "scope": "desktop"}

    # 桌面截图 vs 窗口截图
    call_desktop_shot = bridge.convert_gemini_to_mcp(GeminiAction("take_screenshot"))
    assert call_desktop_shot.tool_name == "get_desktop_state"
    assert call_desktop_shot.arguments == {}

    call_win_shot = bridge.convert_gemini_to_mcp(GeminiAction("screenshot"), pid=100, window_id=200)
    assert call_win_shot.tool_name == "get_window_state"
    assert call_win_shot.arguments == {"pid": 100, "window_id": 200, "include_screenshot": True}

    # 等待 (run_script vs verify_state)
    call_wait = bridge.convert_gemini_to_mcp(GeminiAction("wait", {"seconds": 3}))
    assert call_wait.tool_name == "run_script"
    assert "cua.sleep(3000)" in call_wait.arguments["script"]

    call_verify = bridge.convert_gemini_to_mcp(
        GeminiAction("wait", {"seconds": 4, "expect": [{"window": {"exists": True}}]}),
        pid=100,
        window_id=200,
    )
    assert call_verify.tool_name == "verify_state"
    assert call_verify.arguments["pid"] == 100
    assert call_verify.arguments["window_id"] == 200
    assert call_verify.arguments["timeout_ms"] == 4000


def test_semantic_element_token_and_legacy_lease_conversion():
    bridge = ComputerUseBridge()

    # 1. element_token 点击与 set_value
    call_click = bridge.convert_semantic_entity_to_mcp(
        {"element_token": "s0000002a:11", "role": "button", "name": "确定"}
    )
    assert call_click.tool_name == "click"
    assert call_click.arguments == {"element_token": "s0000002a:11"}

    call_combo = bridge.convert_semantic_entity_to_mcp(
        {"element_token": "s0000002a:12", "role": "combobox", "name": "主题"},
        action="auto",
        text="Dark",
    )
    assert call_combo.tool_name == "set_value"
    assert call_combo.arguments == {"element_token": "s0000002a:12", "value": "Dark"}

    call_type = bridge.convert_semantic_entity_to_mcp(
        {"element_token": "s0000002a:13", "role": "edit", "name": "搜索"},
        action="auto",
        text="cua-driver",
    )
    assert call_type.tool_name == "type_text"
    assert call_type.arguments == {"element_token": "s0000002a:13", "text": "cua-driver"}

    # 2. 向后兼容旧 lease 形态
    call_legacy = bridge.convert_semantic_entity_to_mcp(
        {"lease": {"id": "L1"}, "role": "listitem", "primaryAction": "select"},
        action="auto",
    )
    assert call_legacy.tool_name == "click"
    assert call_legacy.arguments == {"element_token": "L1"}

    # 3. GeminiAction 直接带 element_token 路由至对应 cua-driver 工具
    call_tok_click = bridge.convert_gemini_to_mcp(
        GeminiAction("click", {"element_token": "s0000002a:20", "action": "expand"})
    )
    assert call_tok_click.tool_name == "click"
    assert call_tok_click.arguments == {"element_token": "s0000002a:20", "action": "expand"}

    call_tok_set = bridge.convert_gemini_to_mcp(
        GeminiAction("set_value", {"element_token": "s0000002a:21", "value": "100"})
    )
    assert call_tok_set.tool_name == "set_value"
    assert call_tok_set.arguments == {"element_token": "s0000002a:21", "value": "100"}


def test_route_strategy():
    bridge = ComputerUseBridge()
    available = [
        {"name": "保存", "id": "btn_save"},
        {"name": "取消", "id": "btn_cancel"},
    ]

    assert bridge.route_strategy("点击保存按钮", available) == "semantic"
    assert bridge.route_strategy("点击 btn_cancel", available) == "semantic"
    assert (
        bridge.route_strategy(
            "在 Word 正文输入段落",
            [{"name": "页面 1", "role": "textbox", "id": "page_body"}],
        )
        == "semantic"
    )
    assert bridge.route_strategy("点击屏幕左上角第三个图标", available) == "visual"
    assert bridge.route_strategy("点击画布中心", []) == "visual"


def test_safety_guard_validation():
    bridge = ComputerUseBridge()

    safe_act = GeminiAction(action_type="type", args={"text": "正常的文本"})
    is_safe, msg = bridge.validate_safety_guard(safe_act)
    assert is_safe is True
    assert msg == "PASS"

    blocked_act = GeminiAction(action_type="click", safety_decision="blocked")
    is_safe, msg = bridge.validate_safety_guard(blocked_act)
    assert is_safe is False
    assert "拦截" in msg

    danger_hotkey = GeminiAction(action_type="hotkey", args={"keys": ["win", "l"]})
    is_safe, msg = bridge.validate_safety_guard(danger_hotkey)
    assert is_safe is False
    assert "win+l" in msg

    danger_cmd = GeminiAction(action_type="type", args={"text": "format C: /y"})
    is_safe, msg = bridge.validate_safety_guard(danger_cmd)
    assert is_safe is False
    assert "format" in msg

    ok_own, msg_own = bridge.validate_safety_guard(
        GeminiAction(action_type="type", args={"text": "dir", "is_own_tab": True})
    )
    assert ok_own is False
    assert "WindowsTerminalTargetUnsafe" in msg_own

    ok_split, msg_split = bridge.validate_safety_guard(
        GeminiAction(action_type="type", args={"text": "dir", "is_split_tab": True})
    )
    assert ok_split is False
    assert "WindowsTerminalTargetUnsafe" in msg_split


def test_build_run_steps_batch_and_target_by_name():
    bridge = ComputerUseBridge()
    steps = [
        {
            "set_value": {
                "app": "Notepad",
                "role": "textfield",
                "name": "Email",
                "value": "ada@example.com",
            }
        },
        {
            "tool": "click",
            "args": {"role": "button", "name": "Submit"},
            "wait_for": {"role": "button", "name": "Submit", "enabled": True},
            "expect": [{"role": "button", "name": "Confirm"}],
        },
        {
            "click": {"element_token": "s0000002a:21"},
            "expect": [{"name": "Confirm", "gone": True}, {"text": "Thanks"}],
        },
    ]

    call = bridge.build_run_steps_batch(
        steps=steps,
        app="Notepad",
        window="保存",
        foreground_fallback=True,
        delivery_mode="background",
        delay_ms=50,
        session="batch-run-1",
        intent="免预读按名称批量填表并确认",
    )

    assert call.tool_name == "run_steps"
    assert call.to_dict()["server"] == "cua-driver"
    args = call.arguments
    assert args["app"] == "Notepad"
    assert args["window"] == "保存"
    assert args["observe"] == {}
    assert args["foreground_fallback"] is True
    assert args["delivery_mode"] == "background"
    assert args["delay_ms"] == 50
    assert args["session"] == "batch-run-1"
    assert len(args["steps"]) == 3
    assert args["steps"][1]["wait_for"] == {"role": "button", "name": "Submit", "enabled": True}
    assert args["steps"][1]["expect"] == [{"role": "button", "name": "Confirm"}]

    # 支持自定义 observe 与显式禁用 observe=False
    call_custom = bridge.build_run_steps_batch(
        steps=[{"click": {"role": "button", "name": "OK"}}],
        pid=1234,
        window_id=5678,
        observe={"include_screenshot": True, "since": None},
    )
    assert call_custom.arguments["pid"] == 1234
    assert call_custom.arguments["window_id"] == 5678
    assert call_custom.arguments["observe"] == {"include_screenshot": True, "since": None}

    call_no_obs = bridge.build_run_steps_batch(
        steps=[{"click": {"role": "button", "name": "OK"}}],
        observe=False,
    )
    assert "observe" not in call_no_obs.arguments


def test_build_foreground_resident_batch_anti_flicker():
    bridge = ComputerUseBridge()
    steps = [
        {"click": {"x": 200, "y": 300}},
        {"type_text": {"text": "收到，马上处理"}},
        {"press_key": {"key": "return"}},
    ]

    seq = bridge.build_foreground_resident_sequence(
        steps=steps,
        pid=8844,
        window_id=990011,
        delay_ms=80,
        session="fg-wx-1",
        intent="微信常驻前台连续操作防闪屏",
    )

    assert len(seq) == 2
    assert seq[0].tool_name == "bring_to_front"
    assert seq[0].arguments == {"pid": 8844, "window_id": 990011, "session": "fg-wx-1"}

    assert seq[1].tool_name == "run_steps"
    assert seq[1].arguments["pid"] == 8844
    assert seq[1].arguments["window_id"] == 990011
    assert seq[1].arguments["delivery_mode"] == "foreground"
    assert seq[1].arguments["delay_ms"] == 80
    assert seq[1].arguments["session"] == "fg-wx-1"
    assert seq[1].arguments["observe"] == {}
    assert len(seq[1].arguments["steps"]) == 3


def test_invoke_menu_and_narrow_query_helpers():
    bridge = ComputerUseBridge()

    # 1. invoke_menu 原生菜单直达
    act_menu = GeminiAction(
        action_type="invoke_menu",
        args={"path": ["文件", "保存"], "delivery_mode": "background"},
        intent="调用保存菜单",
    )
    call_menu = bridge.convert_gemini_to_mcp(act_menu, pid=6004, window_id=459672, session="menu-1")
    assert call_menu.tool_name == "invoke_menu"
    assert call_menu.arguments == {
        "pid": 6004,
        "window_id": 459672,
        "path": ["文件", "保存"],
        "delivery_mode": "background",
        "session": "menu-1",
    }

    # 2. build_narrow_window_query 窄化读取与增量 Diff
    call_narrow = bridge.build_narrow_window_query(
        pid=6004,
        window_id=459672,
        query="Save",
        since="latest",
        include_screenshot=False,
        max_elements=80,
        session="read-1",
    )
    assert call_narrow.tool_name == "get_window_state"
    assert call_narrow.arguments == {
        "pid": 6004,
        "window_id": 459672,
        "query": "Save",
        "since": "latest",
        "include_screenshot": False,
        "max_elements": 80,
        "session": "read-1",
    }
