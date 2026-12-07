"""
Antigravity 2.0 & Codex-Grade Hybrid Desktop Driver (Codex级桌面混合控制中枢)
兼并 Vercel agent-desktop (UIA无头快车道与Ref快照签名) 与 cua-driver (Gemini 3.8视觉兜底 + CDP专线)
"""

import os
import re
import json
import time
import subprocess
import logging
from enum import Enum
from typing import Dict, Any, List, Optional, Tuple, Callable, Union

from agy_builder.computer_use_bridge import (
    ScreenViewport,
    GeminiAction,
    MCPToolCall,
    ComputerUseBridge
)

logger = logging.getLogger(__name__)


class TrackType(str, Enum):
    """三轨分流通道类型"""
    UIA_SEMANTIC = "uia"          # 轨道 A: agent-desktop 无头语义快车道 (带版本快照 Ref)
    VISION_GROUNDING = "vision"  # 轨道 B: cua-driver + Gemini 3.8 视觉视口兜底
    CDP_BROWSER = "cdp"          # 轨道 C: cua-driver 浏览器原生 CDP 专线


class RefSpec:
    """cua-driver element_token (s<hex>:<row>) 与历史 agent-desktop Ref (@<snapshot_id>:e<id>) 解析器"""

    REF_PATTERN = re.compile(r"^'?@([a-zA-Z0-9]+):([a-zA-Z0-9_]+)'?$")
    CUA_TOKEN_PATTERN = re.compile(r"^'?(s[0-9a-fA-F]+):(\d+)'?$")

    def __init__(self, raw_ref: str):
        self.raw_ref = str(raw_ref).strip()
        cua_match = self.CUA_TOKEN_PATTERN.match(self.raw_ref)
        if cua_match:
            self.snapshot_id: Optional[str] = cua_match.group(1)
            self.element_id: Optional[str] = cua_match.group(2)
            self.is_valid: bool = True
            self.is_cua_token: bool = True
        else:
            match = self.REF_PATTERN.match(self.raw_ref)
            if match:
                self.snapshot_id = match.group(1)
                self.element_id = match.group(2)
                self.is_valid = True
                self.is_cua_token = False
            else:
                self.snapshot_id = None
                self.element_id = None
                self.is_valid = False
                self.is_cua_token = False

    def to_element_token(self) -> str:
        """返回原生 cua-driver element_token 字符串 (<snapshot_id>:<row>)"""
        if not self.is_valid:
            return self.raw_ref
        if self.is_cua_token:
            return f"{self.snapshot_id}:{self.element_id}"
        return f"@{self.snapshot_id}:{self.element_id}"

    def to_powershell_safe(self) -> str:
        """
        在 Windows PowerShell 下将 @token 包裹单引号，
        彻底杜绝 PowerShell 将 @ 识别为 Splatting 变量展开并静默吞噬参数。
        """
        if not self.is_valid:
            return self.raw_ref
        if self.is_cua_token:
            return f"{self.snapshot_id}:{self.element_id}"
        clean_token = f"@{self.snapshot_id}:{self.element_id}"
        return f"'{clean_token}'"

    def __repr__(self) -> str:
        return f"<RefSpec valid={self.is_valid} snap={self.snapshot_id} elem={self.element_id}>"


class PostActionAssertion:
    """Codex 级真实后验断言引擎 (Post-Action Assertion Engine)"""

    @staticmethod
    def assert_file_written(
        path: str,
        min_bytes: int = 1,
        min_mtime: Optional[float] = None
    ) -> Tuple[bool, str]:
        """物理断言文件已在磁盘成功落盘且达到预期容量与刷新时间"""
        if not os.path.exists(path):
            return False, f"断言失败: 目标文件不存在: {path}"

        try:
            stat = os.stat(path)
            if stat.st_size < min_bytes:
                return False, f"断言失败: 文件存在但大小不足 ({stat.st_size} < {min_bytes} bytes)"

            if min_mtime is not None and stat.st_mtime < min_mtime:
                return False, f"断言失败: 文件修改时间未更新 (mtime {stat.st_mtime} < 基准 {min_mtime})"

            return True, f"断言合格: 文件物理落盘成功 ({stat.st_size} bytes)"
        except Exception as e:
            return False, f"断言异常: 检查文件失败: {e}"

    @staticmethod
    def assert_window_title(
        expected_substring: str,
        current_title: str
    ) -> Tuple[bool, str]:
        """断言窗口标题匹配预期子串 (大小写不敏感)"""
        exp = str(expected_substring).strip().lower()
        curr = str(current_title).strip().lower()
        if exp in curr:
            return True, f"断言合格: 窗口标题包含预期子串 '{expected_substring}'"
        return False, f"断言不匹配: 当前标题 '{current_title}' 未包含预期 '{expected_substring}'"

    @staticmethod
    def assert_ui_text_contains(
        current_text: str,
        expected_substring: str
    ) -> Tuple[bool, str]:
        """断言 UI 提取文本包含预期成功标识"""
        if expected_substring in current_text:
            return True, f"断言合格: UI文本包含成功标识 '{expected_substring}'"
        return False, f"断言失败: UI文本未包含 '{expected_substring}'"

    @staticmethod
    def assert_process_state(
        process_name: str,
        should_be_running: bool = True
    ) -> Tuple[bool, str]:
        """断言进程存活或已退出状态"""
        # 轻量检查 Windows 任务管理器中的进程
        try:
            cmd = f'tasklist /FI "IMAGENAME eq {process_name}"'
            output = subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL)
            is_running = process_name.lower() in output.lower()
            if is_running == should_be_running:
                status_str = "运行中" if is_running else "已退出"
                return True, f"断言合格: 进程 {process_name} 状态符合预期 ({status_str})"
            return False, f"断言不匹配: 进程 {process_name} 实际状态与预期不符 (当前运行={is_running})"
        except Exception as e:
            return False, f"断言执行异常: {e}"


class AgentDesktopAdapter:
    """Vercel agent-desktop CLI 安全调用适配器"""

    def __init__(self, cli_bin: str = "agent-desktop"):
        self.cli_bin = cli_bin

    def parse_envelope(self, raw_output: str) -> Dict[str, Any]:
        """解析 agent-desktop 标准 JSON 信封 (ok, data, error, disposition)"""
        try:
            # 清理控制台可能附带的非 JSON 前缀
            raw = raw_output.strip()
            first_brace = raw.find("{")
            last_brace = raw.rfind("}")
            if first_brace != -1 and last_brace != -1:
                json_str = raw[first_brace : last_brace + 1]
                data = json.loads(json_str)
            else:
                return {
                    "ok": False,
                    "code": "INVALID_JSON",
                    "message": "输出中未找到合法 JSON 信封",
                    "retry": "safe"
                }

            is_ok = data.get("ok", False)
            if is_ok:
                data_body = data.get("data", {})
                disp = data_body.get("disposition", {}) if isinstance(data_body, dict) else {}
                return {
                    "ok": True,
                    "command": data.get("command"),
                    "data": data_body,
                    "delivery": disp.get("delivery", "delivered_unverified"),
                    "retry": disp.get("retry", "unsafe")
                }
            else:
                err = data.get("error", {})
                disp = err.get("disposition", {}) if isinstance(err, dict) else {}
                return {
                    "ok": False,
                    "code": err.get("code", "UNKNOWN_ERROR"),
                    "message": err.get("message", "未知执行错误"),
                    "delivery": disp.get("delivery", "not_delivered"),
                    "retry": disp.get("retry", "safe")
                }
        except Exception as e:
            return {
                "ok": False,
                "code": "PARSE_ERROR",
                "message": f"解析信封失败: {e}",
                "retry": "safe"
            }

    def execute(self, command: str, args: Optional[List[str]] = None, timeout_s: float = 15.0) -> Dict[str, Any]:
        """执行 agent-desktop 底层命令"""
        cmd_list = [self.cli_bin, command]
        if args:
            for a in args:
                # 针对 Ref 自动防吞转换
                ref = RefSpec(a)
                if ref.is_valid:
                    cmd_list.append(ref.to_powershell_safe())
                else:
                    cmd_list.append(a)

        try:
            proc = subprocess.run(
                cmd_list,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                shell=True
            )
            raw = proc.stdout if proc.stdout else proc.stderr
            return self.parse_envelope(raw)
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "code": "TIMEOUT",
                "message": f"agent-desktop 命令 '{command}' 执行超时 ({timeout_s}s)",
                "retry": "safe"
            }
        except Exception as e:
            return {
                "ok": False,
                "code": "EXEC_FAIL",
                "message": f"执行失败: {e}",
                "retry": "safe"
            }


class HybridAction:
    """统一混合桌面动作实体"""

    def __init__(
        self,
        action_type: str,
        track: TrackType,
        args: Optional[Dict[str, Any]] = None,
        intent: str = ""
    ):
        self.action_type = action_type.strip().lower()
        self.track = track
        self.args = args or {}
        self.intent = intent.strip()

    def __repr__(self) -> str:
        return f"<HybridAction type='{self.action_type}' track={self.track.value} intent='{self.intent}'>"


class ExecutionResult:
    """统一执行结果回报实体"""

    def __init__(
        self,
        success: bool,
        healed: bool = False,
        final_track: TrackType = TrackType.UIA_SEMANTIC,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        assertion_passed: Optional[bool] = None,
        assertion_message: Optional[str] = None,
        mcp_call: Optional[MCPToolCall] = None
    ):
        self.success = success
        self.healed = healed
        self.final_track = final_track
        self.error_code = error_code
        self.error_message = error_message
        self.data = data or {}
        self.assertion_passed = assertion_passed
        self.assertion_message = assertion_message
        self.mcp_call = mcp_call

    def __repr__(self) -> str:
        return (
            f"<ExecutionResult success={self.success} track={self.final_track.value} "
            f"healed={self.healed} assert={self.assertion_passed}>"
        )


class HybridDesktopDriver:
    """Codex 级桌面混合控制中枢 (Hybrid Desktop Driver)"""

    FORBIDDEN_SHORTCUTS = {"win+l", "alt+f4", "win+d", "ctrl+shift+esc", "win+r", "win+x"}
    PROTECTED_PROCESSES = {
        "explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe",
        "services.exe", "lsass.exe", "smss.exe"
    }

    def __init__(
        self,
        viewport: Optional[ScreenViewport] = None,
        agent_adapter: Optional[Any] = None,
        bridge: Optional[ComputerUseBridge] = None
    ):
        self.viewport = viewport or ScreenViewport()
        self.agent_adapter = agent_adapter or AgentDesktopAdapter()
        self.bridge = bridge or ComputerUseBridge(self.viewport)

    def route_strategy(
        self,
        intent: str,
        target_context: Optional[Dict[str, Any]] = None
    ) -> TrackType:
        """
        自适应三轨策略路由：
        1. 若为 Web/浏览器页面 ➔ TrackType.CDP_BROWSER
        2. 若为标准 Windows 应用且具备可匹配 UIA 控件 ➔ TrackType.UIA_SEMANTIC (agent-desktop 优先)
        3. 若为 Canvas/自绘/游戏/或元素缺失 ➔ TrackType.VISION_GROUNDING (Gemini 视口兜底)
        """
        ctx = target_context or {}
        intent_lower = intent.lower()

        # 1. 检查是否为浏览器专属页面
        if ctx.get("is_web", False) or "chrome页面" in intent_lower or "edge页面" in intent_lower:
            return TrackType.CDP_BROWSER

        # 2. 检查是否为纯自绘/Canvas/无无障碍支持界面
        if ctx.get("is_canvas", False) or ctx.get("is_game", False):
            return TrackType.VISION_GROUNDING

        # 3. 检查是否具备可交互 UIA 元素
        available_elements = ctx.get("available_elements", [])
        if available_elements and isinstance(available_elements, list):
            return TrackType.UIA_SEMANTIC

        # 4. 默认策略：若指明了标准应用程序则优先尝试 UIA，否则进入视觉兜底
        if ctx.get("app") in ["notepad.exe", "calc.exe", "explorer.exe", "wordpad.exe"]:
            return TrackType.UIA_SEMANTIC

        return TrackType.VISION_GROUNDING

    def validate_safety(self, action: HybridAction) -> Tuple[bool, str]:
        """多层安全防护：阻断高危按键与破坏性杀死系统进程"""
        # 按键检查
        if action.action_type in ["press", "key_combo", "type"]:
            keys = str(action.args.get("keys", "")).lower()
            for forbidden in self.FORBIDDEN_SHORTCUTS:
                if forbidden in keys:
                    return False, f"安全阻断: 检测到破坏性高危快捷键 '{forbidden}'，已强行终止操作"

        # 进程关闭保护
        if action.action_type in ["close_app", "kill_process"]:
            app = str(action.args.get("app", "")).lower().strip()
            if app in self.PROTECTED_PROCESSES:
                return False, f"安全阻断: 严禁关闭受保护的系统进程 '{app}'"

        return True, "安全核验通过"

    def execute_with_assertion(
        self,
        action: HybridAction,
        assertion: Optional[Callable[[], Tuple[bool, str]]] = None,
        auto_heal: bool = True
    ) -> ExecutionResult:
        """
        Codex 级执行-断言闭环：
        1. 前置安全门禁核验；
        2. 轨道执行；
        3. 遇到 STALE_REF 等异常时自动差分自愈降级；
        4. 后置物理真实断言验证。
        """
        # 1. 前置安全核验
        is_safe, reason = self.validate_safety(action)
        if not is_safe:
            return ExecutionResult(
                success=False,
                error_code="SAFETY_BLOCKED",
                error_message=reason
            )

        current_track = action.track
        healed = False
        mcp_call = None
        exec_data = {}

        # 2. 轨道执行
        if current_track == TrackType.UIA_SEMANTIC:
            # 提取 Ref
            ref_val = action.args.get("ref", "")
            cmd_args = [ref_val] if ref_val else []

            # 调用 agent-desktop
            res = self.agent_adapter.execute(action.action_type, cmd_args)
            if res.get("ok"):
                exec_data = res.get("data", {})
            else:
                err_code = res.get("code", "")
                logger.warning("UIA 轨道执行失败 [%s]: %s", err_code, res.get("message"))

                # 3. 差分自愈机制：若命中 STALE_REF / AMBIGUOUS_TARGET 或底层崩溃，平滑切入视觉视口
                if auto_heal and err_code in ["STALE_REF", "AMBIGUOUS_TARGET", "INTERNAL", "ELEMENT_NOT_FOUND"]:
                    logger.info("触发差分自愈: 从 UIA 降级至 Track B (Gemini 3.8 视觉视口)")
                    current_track = TrackType.VISION_GROUNDING
                    healed = True

                    # 尝试从 fallback_xy 或视口推导坐标
                    norm_xy = action.args.get("fallback_xy", (500, 500))
                    gemini_act = GeminiAction(
                        action_type=action.action_type,
                        args={"x": norm_xy[0], "y": norm_xy[1]},
                        intent=action.intent
                    )
                    mcp_call = self.bridge.convert_gemini_to_mcp(gemini_act)
                    exec_data = {"healed_via": "vision_grounding", "mcp_call": mcp_call.to_dict()}
                else:
                    return ExecutionResult(
                        success=False,
                        final_track=current_track,
                        error_code=err_code,
                        error_message=res.get("message")
                    )

        elif current_track == TrackType.VISION_GROUNDING:
            # 视觉视口转换
            norm_x = action.args.get("x", 500)
            norm_y = action.args.get("y", 500)
            gemini_act = GeminiAction(
                action_type=action.action_type,
                args={"x": norm_x, "y": norm_y},
                intent=action.intent
            )
            mcp_call = self.bridge.convert_gemini_to_mcp(gemini_act)
            exec_data = {"mcp_call": mcp_call.to_dict()}

        elif current_track == TrackType.CDP_BROWSER:
            # CDP 专线
            exec_data = {"mode": "cdp_direct", "server": "cua-driver", "tool": "browser_click", "args": action.args}

        # 4. 后置物理真实断言验证
        assertion_passed = None
        assertion_message = None
        if assertion is not None:
            try:
                assertion_passed, assertion_message = assertion()
                if not assertion_passed:
                    return ExecutionResult(
                        success=False,
                        healed=healed,
                        final_track=current_track,
                        error_code="ASSERTION_FAILED",
                        error_message=assertion_message,
                        assertion_passed=False,
                        assertion_message=assertion_message,
                        mcp_call=mcp_call,
                        data=exec_data
                    )
            except Exception as e:
                return ExecutionResult(
                    success=False,
                    healed=healed,
                    final_track=current_track,
                    error_code="ASSERTION_EXCEPTION",
                    error_message=f"断言执行抛出异常: {e}",
                    assertion_passed=False,
                    assertion_message=str(e),
                    mcp_call=mcp_call,
                    data=exec_data
                )

        return ExecutionResult(
            success=True,
            healed=healed,
            final_track=current_track,
            data=exec_data,
            assertion_passed=assertion_passed,
            assertion_message=assertion_message,
            mcp_call=mcp_call
        )

    def build_cua_batch(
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
        """委托 ComputerUseBridge 构建原生 cua-driver 0.73.3 run_steps 批处理指令"""
        return self.bridge.build_run_steps_batch(
            steps=steps,
            pid=pid,
            window_id=window_id,
            app=app,
            window=window,
            observe=observe,
            delivery_mode=delivery_mode,
            foreground_fallback=foreground_fallback,
            delay_ms=delay_ms,
            session=session,
            intent=intent,
        )
