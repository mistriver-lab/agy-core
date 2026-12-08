"""
Unit tests for SPEC-34 cache_drop_warn & model_switch_warn in global_hook_engine.
验证：
1. SessionBudgetProber 跳过每段首次冷启动，精准统计第 2 轮起的 cache_drop_events、cache_drop_fresh_tokens 与 model_switch_count；
2. handle_post_invocation 达阈值后各注入 1 次 cache_drop_warn / model_switch_warn，同 checkpoint_sig 去重，绝不触发 PreToolUse deny；
3. 红线已发但软提醒未发满时，纯 PLANNER_RESPONSE（带 input_tokens 无 tool_calls）不被增量短路漏检。
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.global_hook_engine import (
    SessionBudgetProber,
    handle_post_invocation,
    handle_pre_tool_use,
)


class TestCacheDropAndModelSwitchGuard(unittest.TestCase):
    def setUp(self):
        self._prev_subagent = os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.brain_dir = Path(self.tmp_dir.name) / "brain"
        self.conv_id = "test-conv-cache-drop-001"
        self.logs_dir = self.brain_dir / self.conv_id / ".system_generated" / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.transcript_file = self.logs_dir / "transcript.jsonl"
        self.state_dir = Path(self.tmp_dir.name) / "budget_state"

    def tearDown(self):
        if self._prev_subagent is not None:
            os.environ["AGY_SUBAGENT_ACTIVE"] = self._prev_subagent
        else:
            os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
        self.tmp_dir.cleanup()

    def test_01_prober_skips_cold_start_and_counts_drops_and_switches(self):
        entries = [
            {"type": "USER_INPUT", "content": "start"},
            # 第 1 轮冷启动 cache_read_tokens=0 不应算作缓存断崖
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-hydrogen-medium",
                "input_tokens": 45_000,
                "cache_read_tokens": 0,
                "content": "first",
            },
            # 第 2 轮正常走缓存，切模型 1 次
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-neon-medium",
                "input_tokens": 2_000,
                "cache_read_tokens": 40_000,
                "content": "second",
            },
            # 第 3 轮缓存归零且 input_tokens=55_000 -> 计 1 次 drop；切模型第 2 次
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-hydrogen-high",
                "input_tokens": 55_000,
                "cache_read_tokens": 0,
                "content": "third",
            },
            # 第 4 轮缓存归零但 input_tokens=10_000 (<30k) -> 不计 drop；同模型不计 switch
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-hydrogen-high",
                "input_tokens": 10_000,
                "cache_read_tokens": 0,
                "content": "fourth",
            },
            # 第 5 轮缓存归零且 input_tokens=60_000 -> 计第 2 次 drop；切模型第 3 次
            {
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-neon-high",
                "input_tokens": 60_000,
                "cache_read_tokens": 0,
                "content": "fifth",
            },
        ]
        self.transcript_file.write_text(
            "\n".join(json.dumps(e) for e in entries) + "\n",
            encoding="utf-8",
        )

        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id, transcript_path_override=str(self.transcript_file))
        self.assertEqual(info["cache_drop_events"], 2)
        self.assertEqual(info["cache_drop_fresh_tokens"], 115_000)
        self.assertEqual(info["model_switch_count"], 3)

    def test_02_post_invocation_warns_dedups_and_never_blocks_pre_tool_use(self):
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}

        # 先构造 <40k / <30 步且仅有 1 次 drop + 2 次切模 -> 不应触发
        base_entries = [
            {"type": "USER_INPUT", "content": "init"},
            {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-medium", "input_tokens": 40_000, "cache_read_tokens": 0, "content": "a"},
            {"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-medium", "input_tokens": 35_000, "cache_read_tokens": 0, "content": "b"},
            {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-high", "input_tokens": 5_000, "cache_read_tokens": 30_000, "content": "c"},
        ]
        self.transcript_file.write_text("\n".join(json.dumps(e) for e in base_entries) + "\n", encoding="utf-8")
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=self.state_dir)["injectSteps"], [])

        # 追加第 2 次 drop 与第 3 次切模，并把步数推到 >=30 满足长窗切模前提
        extra = [{"type": "USER_INPUT", "content": f"u{i}"} for i in range(28)]
        extra.append({
            "type": "PLANNER_RESPONSE",
            "model": "gemini-4-neon-high",
            "input_tokens": 50_000,
            "cache_read_tokens": 0,
            "content": "drop2",
        })
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for e in extra:
                f.write(json.dumps(e) + "\n")

        res1 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=self.state_dir)
        self.assertEqual(len(res1["injectSteps"]), 1)
        sys_msg = res1["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("缓存断崖预警", sys_msg)
        self.assertIn("长窗切模预警", sys_msg)
        self.assertIn("Never", sys_msg)

        # 同 checkpoint_sig 去重，不重复注入
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=self.state_dir)["injectSteps"], [])

        # 绝不触发 PreToolUse deny
        pre_res = handle_pre_tool_use(
            {
                "conversationId": self.conv_id,
                "transcriptPath": str(self.transcript_file),
                "toolName": "edit_file",
                "toolArgs": {"Path": "foo.py"},
            },
            brain_dir=self.brain_dir,
        )
        self.assertEqual(pre_res["decision"], "allow")

        # CHECKPOINT 压缩后应重置软提醒去重状态
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "CHECKPOINT", "content": "compacted"}) + "\n")
            for m, inp, cr in [
                ("gemini-4-hydrogen-medium", 35_000, 0),
                ("gemini-4-neon-medium", 35_000, 0),
                ("gemini-4-hydrogen-high", 35_000, 0),
            ]:
                f.write(json.dumps({"type": "PLANNER_RESPONSE", "model": m, "input_tokens": inp, "cache_read_tokens": cr, "content": "x"}) + "\n")

        res_after_cp = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=self.state_dir)
        self.assertEqual(len(res_after_cp["injectSteps"]), 1)
        self.assertIn("缓存断崖预警", res_after_cp["injectSteps"][0]["systemMessage"]["systemMessage"])

    def test_03_red_short_circuit_does_not_skip_pure_planner_response_without_tool_calls(self):
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}
        entries = [{"type": "USER_INPUT", "content": "heavy"}]
        for i in range(15):
            entries.append({
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-neon-medium",
                "input_tokens": 5_000,
                "cache_read_tokens": 40_000,
                "content": "x" * 60_000,
            })
        self.transcript_file.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")

        res_red = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=self.state_dir)
        self.assertEqual(len(res_red["injectSteps"]), 1)
        self.assertIn("红线", res_red["injectSteps"][0]["systemMessage"]["systemMessage"])

        # 追加两条纯文本 PLANNER_RESPONSE（无 tool_calls，仅含 input_tokens 且 cache_read_tokens=0）
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for _ in range(2):
                f.write(json.dumps({
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-medium",
                    "input_tokens": 80_000,
                    "cache_read_tokens": 0,
                    "content": "pure text reply",
                }) + "\n")

        res_drop = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=self.state_dir)
        self.assertEqual(len(res_drop["injectSteps"]), 1)
        self.assertIn("缓存断崖预警", res_drop["injectSteps"][0]["systemMessage"]["systemMessage"])


if __name__ == "__main__":
    unittest.main()
