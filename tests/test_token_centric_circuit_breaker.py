"""
测试 Gatekeeper 以 Token 为主、轮数为辅的双轨联合物理熔断器
严格遵循“实证测试先行 (先红后绿)”铁律：
先断言高 Token 低轮次会话必须触发预警和熔断，暴露原有阈值过高 (500k) 导致的漏报盲区。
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

class TestTokenCentricCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_brain = Path(self.temp_dir.name) / "brain"
        self.mock_brain.mkdir(parents=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_mock_session_with_tokens(self, cid: str, user_turns: int, approx_tokens_k: float) -> Path:
        """根据目标 Token 数量与轮次构造精确的会话转录日志"""
        conv_dir = self.mock_brain / cid
        logs_dir = conv_dir / ".system_generated" / "logs"
        logs_dir.mkdir(parents=True)
        transcript = logs_dir / "transcript.jsonl"

        # 估算需要的字符总数:
        # formula: est_tokens_k = ((total_chars / 3.5) * (1.0 + min(effective_turns, 20) * 0.1)) / 1000.0
        multiplier = 1.0 + min(user_turns, 20) * 0.1
        needed_chars = int((approx_tokens_k * 1000.0 / multiplier) * 3.5)

        lines = []
        chars_per_turn = needed_chars // max(1, user_turns)
        
        for turn in range(user_turns):
            # 每轮一条 USER_INPUT 和一条包含大量文本/日志的 PLANNER_RESPONSE
            lines.append(json.dumps({
                "step_index": len(lines),
                "type": "USER_INPUT",
                "content": f"Turn {turn}"
            }))
            # 填充工具输出字符
            payload = "x" * max(10, chars_per_turn - 100)
            lines.append(json.dumps({
                "step_index": len(lines),
                "type": "PLANNER_RESPONSE",
                "content": payload,
                "tool_calls": [{"name": "run_command"}]
            }))

        transcript.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return conv_dir

    def test_01_high_token_low_turns_must_trigger_red_meltdown(self):
        """
        核心实证测试：当用户仅仅交互了 12 轮，但 Token 物理水位已达 230k (超过 200k 工业红线)
        门禁必须判定为 RED_MELTDOWN 硬熔断！绝不允许因轮数少而误报为 HEALTHY / GREEN！
        """
        cid = "token-red-0000-0000-0000-000000000001"
        self._create_mock_session_with_tokens(cid, user_turns=12, approx_tokens_k=230.0)

        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT, brain_dir=self.mock_brain)
        metrics = gk.get_latest_session_metrics()

        # 验证估算的 Token 确实在 200k 以上
        self.assertGreaterEqual(metrics["est_tokens_k"], 200.0, "构造的 Token 估算必须达到高水位")
        # 必须触发红线熔断
        self.assertEqual(metrics["level"], "RED_MELTDOWN", "Token ≥ 200k 的高能耗会话必须坚决触发 RED_MELTDOWN")
        self.assertEqual(metrics["status"], "CRITICAL_MELTDOWN")

    def test_02_medium_token_low_turns_must_trigger_yellow_warning(self):
        """
        核心实证测试：当用户仅仅交互了 15 轮，但 Token 水位达到 140k (处于 120k~180k 警戒区)
        门禁必须判定为 YELLOW_WARNING 黄线预警！提示用户阶段性归档换窗。
        """
        cid = "token-yellow-0000-0000-0000-00000000002"
        self._create_mock_session_with_tokens(cid, user_turns=15, approx_tokens_k=140.0)

        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT, brain_dir=self.mock_brain)
        metrics = gk.get_latest_session_metrics()

        self.assertGreaterEqual(metrics["est_tokens_k"], 120.0)
        self.assertEqual(metrics["level"], "YELLOW_WARNING", "Token 达到 140k 时必须触发黄线预警")
        self.assertEqual(metrics["status"], "WARNING")

    def test_03_turns_fallback_still_protects_dilution(self):
        """
        长程衰减防御：即使单轮很短（总 Token 只有 30k），但交互轮次达到 85 轮
        辅助防线必须依然生效，坚决触发 RED_MELTDOWN！
        """
        cid = "turns-red-0000-0000-0000-000000000003"
        self._create_mock_session_with_tokens(cid, user_turns=85, approx_tokens_k=30.0)

        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT, brain_dir=self.mock_brain)
        metrics = gk.get_latest_session_metrics()

        self.assertEqual(metrics["level"], "RED_MELTDOWN", "达到 85 轮的长对话依然必须触发熔断")

if __name__ == "__main__":
    unittest.main()
