"""
Tests for Gatekeeper Session Metrics & Circuit Breaker Calibration (门禁步数与熔断校准回归测试)
严格贯彻“实证测试前置”铁律：先以自动化单测复现指标混淆导致的误杀，再验证修复后的精准度。
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.gatekeeper import AGYGatekeeper

class GatekeeperMetricsCalibrationTest(unittest.TestCase):
    """测试会话步数校准：解耦用户交互轮次 (Turns) 与工具调用流水 (Tool Events)"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_brain = Path(self.temp_dir.name) / "brain"
        self.mock_brain.mkdir(parents=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_mock_session(self, cid: str, user_inputs_count: int, tool_calls_count: int) -> Path:
        conv_dir = self.mock_brain / cid
        logs_dir = conv_dir / ".system_generated" / "logs"
        logs_dir.mkdir(parents=True)
        transcript = logs_dir / "transcript.jsonl"

        lines = []
        # 1. 模拟交互流
        for turn in range(user_inputs_count):
            lines.append(json.dumps({
                "step_index": len(lines),
                "type": "USER_INPUT",
                "content": f"User query {turn}"
            }))
            # 模拟智能体在每轮调用若干次工具
            calls_per_turn = tool_calls_count // user_inputs_count if user_inputs_count > 0 else 0
            for call in range(calls_per_turn):
                lines.append(json.dumps({
                    "step_index": len(lines),
                    "type": "PLANNER_RESPONSE",
                    "thinking": "calling tool...",
                    "tool_calls": [{"name": "run_command"}]
                }))
                lines.append(json.dumps({
                    "step_index": len(lines),
                    "type": "GENERIC",
                    "content": "command execution output"
                }))

        transcript.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return conv_dir

    def test_01_prevent_false_meltdown_on_deep_tool_execution(self):
        """
        核心防御测试：单轮任务中深度工具调用 (例如 3 轮用户对话 + 80 次工具调用 = 163 行事件)
        严禁被粗暴误判为 163 步超长会话并触发熔断！
        必须识别出 user_turns == 3，状态保持 HEALTHY 绿线！
        """
        cid = "11111111-2222-3333-4444-555555555555"
        self._create_mock_session(cid, user_inputs_count=3, tool_calls_count=80)

        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT, brain_dir=self.mock_brain)
        metrics = gk.get_latest_session_metrics()

        # 断言用户交互轮次必须为 3，而不是 163
        self.assertEqual(metrics.get("user_turns", metrics.get("steps")), 3, "用户会话轮次必须按 USER_INPUT 统计")
        # 状态必须是健康绿线，严禁误杀
        self.assertEqual(metrics["level"], "GREEN", "仅 3 轮用户交互的会话必须处于 GREEN 安全水位")
        self.assertEqual(metrics["status"], "HEALTHY")
        # 工具调用总数单独呈现
        self.assertGreaterEqual(metrics.get("tool_steps", 0), 75, "必须能够准确透视底层工具调用深度")

    def test_02_real_long_session_meltdown_trigger(self):
        """
        有效防御测试：当真实用户交互轮次确实达到 85 轮时，必须准确触发 RED_MELTDOWN 硬熔断！
        """
        cid = "99999999-8888-7777-6666-555555555555"
        self._create_mock_session(cid, user_inputs_count=85, tool_calls_count=85)

        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT, brain_dir=self.mock_brain)
        metrics = gk.get_latest_session_metrics()

        self.assertEqual(metrics.get("user_turns", metrics.get("steps")), 85)
        self.assertEqual(metrics["level"], "RED_MELTDOWN", "达到 85 轮用户对话的超长会话必须坚决熔断")
        self.assertEqual(metrics["status"], "CRITICAL_MELTDOWN")

if __name__ == "__main__":
    unittest.main()
