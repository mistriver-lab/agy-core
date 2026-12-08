"""Legacy Hook compatibility exports (moved out of global_hook_engine.py in P2-1)."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class ConsecutiveMistakeBreaker:
    """
    SPEC-18 连续错误与死循环检测器 (保留向后兼容):
    - 正常推进时允许单轮连续自动执行 15~20 步（默认 max_auto_steps=20），零中途打断；
    - 仅当连续报错 >= max_consecutive_errors (默认 3) 或重复相同工具调用 >= max_identical_calls (默认 3) 时触发熔断。
    """
    def __init__(
        self,
        max_auto_steps: int = 20,
        max_consecutive_errors: int = 3,
        max_identical_calls: int = 3
    ):
        self.max_auto_steps = max_auto_steps
        self.max_consecutive_errors = max_consecutive_errors
        self.max_identical_calls = max_identical_calls
        self.step_count = 0
        self.consecutive_errors = 0
        self.history_signatures: List[str] = []

    def record_step(self, tool_name: str, args_sig: str = "", is_error: bool = False) -> Dict[str, Any]:
        self.step_count += 1
        sig = f"{tool_name}:{args_sig}"
        self.history_signatures.append(sig)

        if is_error:
            self.consecutive_errors += 1
        else:
            self.consecutive_errors = 0

        if self.consecutive_errors >= self.max_consecutive_errors:
            return {"should_interrupt": True, "reason": "consecutive_errors_exceeded"}

        if len(self.history_signatures) >= self.max_identical_calls:
            tail = self.history_signatures[-self.max_identical_calls:]
            if len(set(tail)) == 1:
                return {"should_interrupt": True, "reason": "identical_tool_repetition_loop"}

        if self.step_count >= self.max_auto_steps:
            return {"should_interrupt": True, "reason": "max_auto_steps_reached"}

        return {"should_interrupt": False, "reason": "flow_healthy"}


def handle_pre_invocation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    PreInvocation Hook 处理器 (保留函数接口以向后兼容既有单测，默认不挂载至全局 hooks.json):
    动态扫描当前工作区的专属子代理并生成 ephemeralMessage。
    """
    workspace_paths = payload.get("workspacePaths", [])
    subagents_found = []

    for ws in workspace_paths:
        ws_p = Path(ws).resolve()
        sub_dir = ws_p / ".agents" / "subagents"
        if sub_dir.exists():
            for f in sorted(sub_dir.glob("*.json")):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    name = data.get("name", f.stem)
                    role = data.get("role", "业务专家")
                    desc = data.get("description", "")
                    subagents_found.append(f"• `{name}`: {role} ({desc[:40]}...)")
                except Exception as e:
                    logger.debug("解析子代理配置失败 [%s]: %s", f, e)

    if subagents_found:
        roles_text = "\n".join(subagents_found[:8])
        msg = (
            "【AGY-OS 物理铁律·前置感知】当前工作区具备以下已就绪的专属子代理:\n"
            f"{roles_text}\n"
            "👉 强制调度门禁: 严禁在主线程手搓长脚本自导自演！复杂开发、正文撰写、深度检索请通过 "
            "`invoke_subagent` 派发沙箱独立执行！"
        )
    else:
        msg = (
            "【AGY-OS 物理铁律·前置感知】当前工作区未检测到垂直私有子代理。复杂任务请派发母港基石角色:\n"
            "• `fullstack-coder`: 全栈复杂代码编写与算法实现\n"
            "• `github-and-code-researcher`: 跨目录检索与 GitHub 调研 (Flash Tier)\n"
            "• `qa-and-security-auditor`: 批量测试与安全审计\n"
            "👉 强制调度门禁: 严禁在主线程手搓长脚本自导自演！"
        )

    return {
        "injectSteps": [
            {
                "ephemeralMessage": msg
            }
        ]
    }
