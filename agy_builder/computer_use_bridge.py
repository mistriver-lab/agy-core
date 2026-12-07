"""
Antigravity & Gemini 3.8 Computer Use Bridge (电脑操控双轨适配中枢)
连接 Gemini 3.8 原生 Computer Use 协议 (0~999 归一化视口) 与 cua-driver (0.73.3) 核心底座。

核心特性：
1. 0~999 归一化视口坐标与物理像素/高分屏 DPI 双向线性映射 (ScreenViewport)
2. Gemini 3.8 Computer Use Function Call 协议转 cua-driver MCP Payload (Action Converter)
3. 语义元素优先 vs 视觉 Grounding 兜底的双轨决策路由 (Dual-Track Router)
4. 前置感知门禁校验与破坏性指令拦截 (Perception Guard & Safety Validator)
"""

import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

BRIDGE_VERSION = "3.0.0"
DRIVER_SERVER = "cua-driver"
DRIVER_VERSION = "0.73.3"


class ScreenViewport:
    """屏幕视口参数与 0~999 归一化坐标转换引擎"""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        offset_x: int = 0,
        offset_y: int = 0,
        scale_factor: float = 1.0,
    ):
        self.width = max(1, width)
        self.height = max(1, height)
        self.offset_x = offset_x
        self.offset_y = offset_y
        self.scale_factor = scale_factor if scale_factor > 0 else 1.0

    def normalize_to_physical(self, norm_x: Union[int, float], norm_y: Union[int, float]) -> Tuple[int, int]:
        """
        将 Gemini 3.8 的 0~999 归一化坐标转换为物理屏幕坐标 (带多显示器偏移与 DPI 适配)
        """
        clamped_x = max(0.0, min(999.0, float(norm_x)))
        clamped_y = max(0.0, min(999.0, float(norm_y)))

        px = self.offset_x + int(round((clamped_x / 999.0) * (self.width - 1)))
        py = self.offset_y + int(round((clamped_y / 999.0) * (self.height - 1)))

        return (px, py)

    def physical_to_normalize(self, phys_x: int, phys_y: int) -> Tuple[int, int]:
        """
        将屏幕物理像素反向映射为 Gemini 3.8 的 0~999 归一化坐标
        """
        rel_x = phys_x - self.offset_x
        rel_y = phys_y - self.offset_y

        norm_x = int(round((rel_x / max(1, self.width - 1)) * 999.0))
        norm_y = int(round((rel_y / max(1, self.height - 1)) * 999.0))

        return (max(0, min(999, norm_x)), max(0, min(999, norm_y)))


class GeminiAction:
    """Gemini 3.8 Computer Use 统一动作实体"""

    def __init__(
        self,
        action_type: str,
        args: Optional[Dict[str, Any]] = None,
        intent: str = "",
        safety_decision: str = "allowed",
    ):
        self.action_type = action_type.strip().lower()
        self.args = args or {}
        self.intent = intent.strip()
        self.safety_decision = safety_decision.strip().lower()

    def __repr__(self) -> str:
        return f"<GeminiAction type='{self.action_type}' intent='{self.intent}' safety='{self.safety_decision}'>"


class MCPToolCall:
    """cua-driver MCP 目标工具调用规格"""

    def __init__(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        intent: str = "",
        server: str = DRIVER_SERVER,
    ):
        self.tool_name = tool_name
        self.arguments = arguments
        self.intent = intent
        self.server = server

    def to_dict(self) -> Dict[str, Any]:
        return {
            "server": self.server,
            "tool": self.tool_name,
            "arguments": self.arguments,
            "intent": self.intent,
        }

    def __repr__(self) -> str:
        return f"<MCPToolCall {self.tool_name}({self.arguments})>"


class ComputerUseBridge:
    """反重力 & Gemini 3.8 电脑操作双轨桥接中枢 (基于 cua-driver 0.73.3)"""

    FORBIDDEN_HOTKEYS = {"win+l", "win+r", "win+x", "win+s"}
    DESTRUCTIVE_KEYWORDS = {"format", "del /f /s /q", "rmdir /s /q", "shutdown", "drop database"}
    KEY_ALIASES = {
        "enter": "return",
        "esc": "escape",
        "del": "delete",
        "pgup": "pageup",
        "pgdn": "pagedown",
    }

    def __init__(self, viewport: Optional[ScreenViewport] = None):
        self.viewport = viewport or ScreenViewport()

    def _normalize_key(self, key: str) -> str:
        cleaned = str(key).strip().lower()
        return self.KEY_ALIASES.get(cleaned, cleaned)

    def _normalize_keys_list(self, keys: Union[str, List[Any], Tuple[Any, ...]]) -> List[str]:
        if isinstance(keys, (list, tuple)):
            raw_parts = [str(k) for k in keys]
        else:
            raw_parts = str(keys).split("+")
        return [self._normalize_key(p) for p in raw_parts if str(p).strip()]

    @staticmethod
    def _extract_element_token(obj: Dict[str, Any]) -> Optional[str]:
        """优先提取 cua-driver element_token，兼容历史 lease 结构"""
        token = obj.get("element_token")
        if isinstance(token, str) and token.strip():
            return token.strip()
        lease = obj.get("lease")
        if isinstance(lease, str) and lease.strip():
            return lease.strip()
        if isinstance(lease, dict):
            candidate = lease.get("element_token") or lease.get("token") or lease.get("id")
            if candidate is not None and str(candidate).strip():
                return str(candidate).strip()
        return None

    @staticmethod
    def _build_scope_args(
        args: Optional[Dict[str, Any]] = None,
        pid: Optional[int] = None,
        window_id: Optional[int] = None,
        session: Optional[str] = None,
        include_desktop_scope: bool = True,
    ) -> Dict[str, Any]:
        """组装严格匹配 cua-driver schema 的窗口/桌面作用域参数"""
        src = args or {}
        resolved_pid = pid if pid is not None else src.get("pid")
        resolved_wid = window_id if window_id is not None else src.get("window_id")
        resolved_sess = session if session is not None else src.get("session")
        resolved_delivery = src.get("delivery_mode")

        scope_args: Dict[str, Any] = {}
        if resolved_pid is not None:
            scope_args["pid"] = int(resolved_pid)
            if resolved_wid is not None:
                scope_args["window_id"] = int(resolved_wid)
        elif include_desktop_scope:
            scope_args["scope"] = "desktop"

        if resolved_sess:
            scope_args["session"] = str(resolved_sess)
        if resolved_delivery:
            scope_args["delivery_mode"] = str(resolved_delivery)
        return scope_args

    def update_viewport_from_state(self, state_dict: Dict[str, Any]) -> None:
        """从 get_screen_size / get_desktop_state 或兼容 display 字段中自适应更新视口参数"""
        try:
            if "display" in state_dict and isinstance(state_dict["display"], dict):
                disp = state_dict["display"]
                self.viewport = ScreenViewport(
                    width=disp.get("width", self.viewport.width),
                    height=disp.get("height", self.viewport.height),
                    offset_x=disp.get("x", self.viewport.offset_x),
                    offset_y=disp.get("y", self.viewport.offset_y),
                    scale_factor=disp.get("scale", self.viewport.scale_factor),
                )
            elif "width" in state_dict and "height" in state_dict:
                self.viewport = ScreenViewport(
                    width=int(state_dict["width"]),
                    height=int(state_dict["height"]),
                    offset_x=int(state_dict.get("x", self.viewport.offset_x)),
                    offset_y=int(state_dict.get("y", self.viewport.offset_y)),
                    scale_factor=float(state_dict.get("scale_factor", state_dict.get("scale", self.viewport.scale_factor))),
                )
        except Exception as e:
            logger.warning("解析视口自适应配置失败: %s", e)

    def route_strategy(
        self,
        intent: str,
        available_elements: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """
        双轨决策路由 (Dual-Track Decision Router):
        - 若目标存在于可用 UIA 控件树中，走 Track A: 语义元素优先 (element_token 后台直达)
        - 若目标为复杂 Canvas、图表或无 UIA 渲染元素，走 Track B: 视觉 Grounding 兜底
        """
        if not available_elements:
            return "visual"

        intent_lower = intent.lower()
        for elem in available_elements:
            name = str(elem.get("name", elem.get("label", ""))).lower()
            elem_id = str(elem.get("id", elem.get("element_token", ""))).lower()
            role = str(elem.get("role", "")).lower()
            if (name and name in intent_lower) or (elem_id and elem_id in intent_lower):
                return "semantic"
            if role in ("textbox", "document", "edit", "textfield") and any(
                k in intent_lower for k in ("正文", "文档", "word", "输入")
            ):
                return "semantic"
            if role == "listitem" and any(k in intent_lower for k in ("选择", "选中", "select", "列表")):
                return "semantic"

        return "visual"

    def validate_safety_guard(
        self,
        action: GeminiAction,
        active_window_title: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """
        感知安全防护门禁 (Perception Guard & Safety Validator):
        - 拦截内部模型安全策略阻断
        - 拦截受限危险热键 (Win+L / Win+R 等)
        - 拦截文本注入中的破坏性 Shell 脚本
        - 拦截 Windows Terminal 危险目标 (own_tab / split_tab)
        """
        if action.safety_decision == "blocked":
            return (False, "Gemini 内置安全策略已拦截该动作 (blocked)")

        if action.action_type in ("press_key", "key_press", "hotkey"):
            keys = action.args.get("keys") or action.args.get("key") or ""
            if isinstance(keys, (list, tuple)):
                keys_str = "+".join(str(k).strip().lower() for k in keys)
            else:
                keys_str = str(keys).lower().replace(" ", "")

            if keys_str in self.FORBIDDEN_HOTKEYS:
                return (False, f"安全阻断: 系统级关键组合键 '{keys_str}' 禁止模拟输入")

        if action.action_type in ("type", "type_text", "terminal"):
            if action.args.get("is_own_tab") or action.args.get("is_split_tab"):
                return (
                    False,
                    "安全阻断 (WindowsTerminalTargetUnsafe): 严禁向宿主自身所在终端标签页 (own_tab) 或分屏面板盲目注入文本",
                )

        if action.action_type in ("type", "type_text"):
            text = str(action.args.get("text", "")).lower()
            for kw in self.DESTRUCTIVE_KEYWORDS:
                if kw in text:
                    return (False, f"安全阻断: 检测到包含高危不可逆操作指令 '{kw}'")

        return (True, "PASS")

    def convert_semantic_entity_to_mcp(
        self,
        entity: Dict[str, Any],
        action: str = "auto",
        text: Optional[str] = None,
        return_capture: Optional[str] = None,
    ) -> MCPToolCall:
        """
        将 get_window_state 返回的语义元素转换为 cua-driver MCP 工具调用 (click / type_text / set_value)
        """
        token = self._extract_element_token(entity) or ""
        role = str(entity.get("role", "")).lower()
        primary_action = str(entity.get("primaryAction", "")).lower()
        intent = str(entity.get("name", entity.get("label", "")))

        base_args: Dict[str, Any] = {"element_token": token}
        base_args.update(
            self._build_scope_args(entity, include_desktop_scope=False)
        )

        resolved_action = action.strip().lower()
        if resolved_action == "auto":
            if text is not None:
                if role in ("combobox", "slider") or primary_action == "set_value":
                    return MCPToolCall("set_value", {**base_args, "value": str(text)}, intent=intent)
                return MCPToolCall("type_text", {**base_args, "text": str(text)}, intent=intent)
            if primary_action == "expand":
                return MCPToolCall("click", {**base_args, "action": "expand"}, intent=intent)
            return MCPToolCall("click", base_args, intent=intent)

        if resolved_action == "set_value":
            val = text if text is not None else entity.get("value", "")
            return MCPToolCall("set_value", {**base_args, "value": str(val)}, intent=intent)

        if resolved_action in ("type", "type_text"):
            val = text if text is not None else entity.get("value", "")
            return MCPToolCall("type_text", {**base_args, "text": str(val)}, intent=intent)

        if resolved_action == "expand":
            return MCPToolCall("click", {**base_args, "action": "expand"}, intent=intent)

        if resolved_action == "double_click":
            return MCPToolCall("double_click", base_args, intent=intent)

        if resolved_action == "right_click":
            return MCPToolCall("right_click", base_args, intent=intent)

        if resolved_action == "select" and text is not None:
            return MCPToolCall("set_value", {**base_args, "value": str(text)}, intent=intent)

        return MCPToolCall("click", base_args, intent=intent)

    def convert_gemini_to_mcp(
        self,
        action: GeminiAction,
        target_window_hint: str = "@active",
        pid: Optional[int] = None,
        window_id: Optional[int] = None,
        session: Optional[str] = None,
    ) -> MCPToolCall:
        """
        将 Gemini 3.8 原生规范动作映射为 cua-driver 0.73.3 MCP 工具调用规格
        """
        act_type = action.action_type
        args = action.args
        intent = action.intent

        # 0. 语义句柄直达 (携带 element_token 或兼容 lease)
        token = self._extract_element_token(args)
        if token is not None:
            token_args: Dict[str, Any] = {"element_token": token}
            token_args.update(
                self._build_scope_args(
                    args,
                    pid=pid,
                    window_id=window_id,
                    session=session,
                    include_desktop_scope=False,
                )
            )
            if act_type in ("type", "type_text"):
                return MCPToolCall(
                    "type_text",
                    {**token_args, "text": str(args.get("text", ""))},
                    intent=intent,
                )
            if act_type == "set_value":
                return MCPToolCall(
                    "set_value",
                    {**token_args, "value": str(args.get("value", args.get("text", "")))},
                    intent=intent,
                )
            if act_type == "double_click":
                return MCPToolCall("double_click", token_args, intent=intent)
            if act_type == "right_click":
                return MCPToolCall("right_click", token_args, intent=intent)
            if act_type in ("click", "left_click", "select"):
                if args.get("action") == "expand":
                    token_args["action"] = "expand"
                return MCPToolCall("click", token_args, intent=intent)

        scope_args = self._build_scope_args(
            args,
            pid=pid,
            window_id=window_id,
            session=session,
            include_desktop_scope=True,
        )

        # 1. 鼠标点击族 (Click / Double / Triple / Right / Middle)
        if act_type in ("click", "left_click", "select"):
            px, py = self.viewport.normalize_to_physical(args.get("x", 500), args.get("y", 500))
            return MCPToolCall(
                tool_name="click",
                arguments={"x": px, "y": py, "button": "left", **scope_args},
                intent=intent,
            )

        if act_type == "double_click":
            px, py = self.viewport.normalize_to_physical(args.get("x", 500), args.get("y", 500))
            return MCPToolCall(
                tool_name="click",
                arguments={"x": px, "y": py, "button": "left", "count": 2, **scope_args},
                intent=intent,
            )

        if act_type == "triple_click":
            px, py = self.viewport.normalize_to_physical(args.get("x", 500), args.get("y", 500))
            return MCPToolCall(
                tool_name="click",
                arguments={"x": px, "y": py, "button": "left", "count": 3, **scope_args},
                intent=intent,
            )

        if act_type == "right_click":
            px, py = self.viewport.normalize_to_physical(args.get("x", 500), args.get("y", 500))
            return MCPToolCall(
                tool_name="click",
                arguments={"x": px, "y": py, "button": "right", **scope_args},
                intent=intent,
            )

        if act_type == "middle_click":
            px, py = self.viewport.normalize_to_physical(args.get("x", 500), args.get("y", 500))
            return MCPToolCall(
                tool_name="click",
                arguments={"x": px, "y": py, "button": "middle", **scope_args},
                intent=intent,
            )

        # 2. 键盘输入 (Type / Press / Hotkey)
        if act_type in ("type", "type_text"):
            text = str(args.get("text", ""))
            press_enter = bool(args.get("press_enter", False))
            if press_enter:
                step_scope = {k: v for k, v in scope_args.items() if k != "session"}
                steps_args: Dict[str, Any] = {
                    "steps": [
                        {"tool": "type_text", "args": {"text": text, **step_scope}},
                        {"tool": "press_key", "args": {"key": "return", **step_scope}},
                    ]
                }
                if "session" in scope_args:
                    steps_args["session"] = scope_args["session"]
                return MCPToolCall(
                    tool_name="run_steps",
                    arguments=steps_args,
                    intent=intent,
                )
            type_args: Dict[str, Any] = {"text": text, **scope_args}
            if "delay_ms" in args:
                type_args["delay_ms"] = int(args["delay_ms"])
            return MCPToolCall(
                tool_name="type_text",
                arguments=type_args,
                intent=intent,
            )

        if act_type in ("press_key", "key_press"):
            key = self._normalize_key(str(args.get("key", "")))
            press_args: Dict[str, Any] = {"key": key, **scope_args}
            if args.get("modifiers"):
                press_args["modifiers"] = [str(m).strip().lower() for m in args["modifiers"]]
            return MCPToolCall(
                tool_name="press_key",
                arguments=press_args,
                intent=intent,
            )

        if act_type == "hotkey":
            key_list = self._normalize_keys_list(args.get("keys", []))
            if len(key_list) >= 2:
                return MCPToolCall(
                    tool_name="hotkey",
                    arguments={"keys": key_list, **scope_args},
                    intent=intent,
                )
            single_key = key_list[0] if key_list else ""
            return MCPToolCall(
                tool_name="press_key",
                arguments={"key": single_key, **scope_args},
                intent=intent,
            )

        # 3. 拖拽 (Drag and drop)
        if act_type == "drag_and_drop":
            sx, sy = self.viewport.normalize_to_physical(args.get("start_x", 0), args.get("start_y", 0))
            ex, ey = self.viewport.normalize_to_physical(args.get("end_x", 0), args.get("end_y", 0))
            return MCPToolCall(
                tool_name="drag",
                arguments={"from_x": sx, "from_y": sy, "to_x": ex, "to_y": ey, **scope_args},
                intent=intent,
            )

        # 4. 滚轮滚动 (Scroll)
        if act_type == "scroll":
            direction = str(args.get("direction", "down")).lower()
            if args.get("amount") is not None:
                ticks = max(1, min(50, int(args["amount"])))
            else:
                mag_px = int(args.get("magnitude_in_pixels", 300))
                ticks = max(1, min(50, int(round(mag_px / 100))))
            by = str(args.get("by", "line")).lower()
            return MCPToolCall(
                tool_name="scroll",
                arguments={"direction": direction, "amount": ticks, "by": by, **scope_args},
                intent=intent,
            )

        resolved_pid = pid if pid is not None else args.get("pid")
        resolved_wid = window_id if window_id is not None else args.get("window_id")
        resolved_sess = session if session is not None else args.get("session")

        # 5. 截图观察 (Take Screenshot)
        if act_type in ("take_screenshot", "screenshot"):
            if resolved_pid is not None and resolved_wid is not None:
                ws_args: Dict[str, Any] = {
                    "pid": int(resolved_pid),
                    "window_id": int(resolved_wid),
                    "include_screenshot": True,
                }
                if resolved_sess:
                    ws_args["session"] = str(resolved_sess)
                return MCPToolCall(tool_name="get_window_state", arguments=ws_args, intent=intent)

            ds_args: Dict[str, Any] = {}
            if resolved_sess:
                ds_args["session"] = str(resolved_sess)
            if "max_image_dimension" in args:
                ds_args["max_image_dimension"] = int(args["max_image_dimension"])
            return MCPToolCall(tool_name="get_desktop_state", arguments=ds_args, intent=intent)

        # 6. 等待与状态验证 (Wait / Verify)
        if act_type == "wait":
            sec = float(args.get("seconds", 1))
            ms = max(0, min(60000, int(round(sec * 1000))))
            if args.get("expect") and resolved_pid is not None and resolved_wid is not None:
                vs_args: Dict[str, Any] = {
                    "pid": int(resolved_pid),
                    "window_id": int(resolved_wid),
                    "expect": args["expect"],
                    "timeout_ms": min(10000, ms),
                }
                if resolved_sess:
                    vs_args["session"] = str(resolved_sess)
                return MCPToolCall(tool_name="verify_state", arguments=vs_args, intent=intent)

            rs_args: Dict[str, Any] = {
                "script": f"await cua.sleep({ms}); return {{waited_ms: {ms}}};",
                "timeout_ms": max(5000, ms + 5000),
            }
            if resolved_sess:
                rs_args["session"] = str(resolved_sess)
            return MCPToolCall(tool_name="run_script", arguments=rs_args, intent=intent)

        # 6.5 原生菜单路径直达 (Invoke Menu)
        if act_type == "invoke_menu":
            raw_path = args.get("path", [])
            if isinstance(raw_path, str):
                menu_path = [seg.strip() for seg in raw_path.split(">") if seg.strip()]
            else:
                menu_path = [str(seg).strip() for seg in raw_path if str(seg).strip()]
            menu_args: Dict[str, Any] = {"path": menu_path}
            if resolved_pid is not None:
                menu_args["pid"] = int(resolved_pid)
            if resolved_wid is not None:
                menu_args["window_id"] = int(resolved_wid)
            if args.get("delivery_mode"):
                menu_args["delivery_mode"] = str(args["delivery_mode"])
            if resolved_sess:
                menu_args["session"] = str(resolved_sess)
            return MCPToolCall(tool_name="invoke_menu", arguments=menu_args, intent=intent)

        # 兜底默认降级为态势探测
        logger.info("未知 Gemini 动作类型 '%s'，降级为窗口态势感知", act_type)
        if resolved_pid is not None and resolved_wid is not None:
            fb_ws: Dict[str, Any] = {"pid": int(resolved_pid), "window_id": int(resolved_wid)}
            if resolved_sess:
                fb_ws["session"] = str(resolved_sess)
            return MCPToolCall(tool_name="get_window_state", arguments=fb_ws, intent=intent)

        lw_args: Dict[str, Any] = {}
        if resolved_pid is not None:
            lw_args["pid"] = int(resolved_pid)
        if resolved_sess:
            lw_args["session"] = str(resolved_sess)
        return MCPToolCall(tool_name="list_windows", arguments=lw_args, intent=intent)

    def build_narrow_window_query(
        self,
        pid: int,
        window_id: int,
        query: Optional[str] = None,
        since: Optional[str] = None,
        include_screenshot: bool = False,
        max_elements: Optional[int] = None,
        max_depth: Optional[int] = None,
        include_accessibility_tree: Optional[bool] = None,
        tree_format: Optional[str] = None,
        session: Optional[str] = None,
        intent: str = "",
    ) -> MCPToolCall:
        """构建窄化 UIA 查询与增量 Diff 读取载荷，显著降低 Token 消耗"""
        args: Dict[str, Any] = {
            "pid": int(pid),
            "window_id": int(window_id),
            "include_screenshot": bool(include_screenshot),
        }
        if query is not None and str(query).strip():
            args["query"] = str(query).strip()
        if since is not None:
            args["since"] = str(since)
        if max_elements is not None:
            args["max_elements"] = max(1, int(max_elements))
        if max_depth is not None:
            args["max_depth"] = max(1, int(max_depth))
        if include_accessibility_tree is not None:
            args["include_accessibility_tree"] = bool(include_accessibility_tree)
        if tree_format is not None:
            args["tree_format"] = str(tree_format)
        if session:
            args["session"] = str(session)
        return MCPToolCall(
            tool_name="get_window_state",
            arguments=args,
            intent=intent or "窄化查询窗口 UIA 状态",
        )

    def build_run_steps_batch(
        self,
        steps: List[Dict[str, Any]],
        pid: Optional[int] = None,
        window_id: Optional[int] = None,
        app: Optional[str] = None,
        window: Optional[str] = None,
        observe: Optional[Union[Dict[str, Any], bool]] = None,
        delivery_mode: Optional[str] = None,
        foreground_fallback: bool = False,
        delay_ms: Optional[int] = None,
        session: Optional[str] = None,
        intent: str = "",
    ) -> MCPToolCall:
        """构建 cua-driver 原生 run_steps 批处理调用（支持按名称免预读、wait_for/expect 断言及 observe Diff）"""
        if not steps:
            raise ValueError("steps 不能为空，至少需要 1 个动作步骤")

        args: Dict[str, Any] = {"steps": [dict(step) for step in steps]}
        if pid is not None:
            args["pid"] = int(pid)
        if window_id is not None:
            args["window_id"] = int(window_id)
        if app is not None:
            args["app"] = str(app)
        if window is not None:
            args["window"] = str(window)

        if observe is None or observe is True:
            args["observe"] = {}
        elif isinstance(observe, dict):
            args["observe"] = dict(observe)

        if delivery_mode is not None:
            args["delivery_mode"] = str(delivery_mode)
        if foreground_fallback:
            args["foreground_fallback"] = True
        if delay_ms is not None:
            args["delay_ms"] = max(0, min(2000, int(delay_ms)))
        if session:
            args["session"] = str(session)

        return MCPToolCall(
            tool_name="run_steps",
            arguments=args,
            intent=intent or "批量执行桌面自动化步骤",
        )

    def build_foreground_resident_sequence(
        self,
        steps: List[Dict[str, Any]],
        pid: int,
        window_id: Optional[int] = None,
        observe: Optional[Union[Dict[str, Any], bool]] = None,
        delay_ms: Optional[int] = None,
        session: Optional[str] = None,
        intent: str = "",
    ) -> List[MCPToolCall]:
        """
        构建「不可后台则先 bring_to_front 常驻前台直跑防闪屏」调用序列：
        先单次置顶常驻目标窗口，再批量执行 foreground 动作，避免单步反复切窗闪烁。
        """
        front_args: Dict[str, Any] = {"pid": int(pid)}
        if window_id is not None:
            front_args["window_id"] = int(window_id)
        if session:
            front_args["session"] = str(session)

        bring_call = MCPToolCall(
            tool_name="bring_to_front",
            arguments=front_args,
            intent=intent or "置顶目标窗口常驻前台以防连续操作闪屏",
        )
        batch_call = self.build_run_steps_batch(
            steps=steps,
            pid=pid,
            window_id=window_id,
            observe=observe,
            delivery_mode="foreground",
            delay_ms=delay_ms,
            session=session,
            intent=intent or "常驻前台批量执行步骤",
        )
        return [bring_call, batch_call]
