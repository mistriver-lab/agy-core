# -*- coding: utf-8 -*-
"""
验证测试再实施 (TDD) 前置测试集：
开局 preflight 自动意图抓取与立项三层分流硬拦截门禁测试
(Test Preflight Automatic Intent Extraction & Launch Mode Triage Gate)
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agy_builder.gatekeeper import AGYGatekeeper
from agy_builder.benchmark_triage_and_objectivity import triage_user_intent


class TestPreflightIntentTriage(unittest.TestCase):
    """测试 preflight 自动意图分流与穿甲弹硬拦截回路"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.temp_dir.name)
        self.workspace_dir = self.test_root / "workspace"
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.brain_dir = self.test_root / "brain"
        self.brain_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_mock_session(self, user_content: str):
        """构造模拟会话目录与 transcript.jsonl"""
        conv_dir = self.brain_dir / "11111111-2222-3333-4444-555555555555"
        log_dir = conv_dir / ".system_generated" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        transcript_file = log_dir / "transcript.jsonl"

        lines = [
            {"type": "USER_INPUT", "content": f"<USER_REQUEST>\n{user_content}\n</USER_REQUEST>"},
        ]
        with open(transcript_file, "w", encoding="utf-8") as f:
            for item in lines:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
        return conv_dir

    def test_01_triage_user_intent_ppt_and_new_projects(self):
        """测试 1: 语义分流函数必须准确识别 PPT、视觉与从零开荒需求为 MODE_C_TRACER_BULLET"""
        # PPT 探索类需求
        res1 = triage_user_intent("我现在想做一个ppt的项目你看该如何")
        self.assertEqual(res1["launch_mode"], "MODE_C_TRACER_BULLET")
        self.assertFalse(res1.get("allow_heavy_skeleton", True))
        self.assertTrue(any("未跑通首件真实样件" in p for p in res1.get("prohibited_actions", [])))

        # 新项目开荒需求
        res2 = triage_user_intent("帮我新开一个小说项目写言情")
        self.assertEqual(res2["launch_mode"], "MODE_C_TRACER_BULLET")

        # 日常维护/Bug 修复需求 (不应误判为 Mode C 阻断)
        res3 = triage_user_intent("修复一下 tests/test_smoke.py 里的断言错误")
        self.assertNotEqual(res3["launch_mode"], "MODE_C_TRACER_BULLET")

    def test_02_preflight_auto_extracts_intent_and_intercepts(self):
        """测试 2: preflight 探查必须自动提取会话中最新的 USER_INPUT 并输出拦截看板"""
        self._create_mock_session("我现在想做一个ppt的项目你看该如何")

        gatekeeper = AGYGatekeeper(workspace_dir=self.workspace_dir, brain_dir=self.brain_dir)
        info = gatekeeper.preflight()

        # 核心物理断言: preflight 返回数据中必须挂载 intent_triage
        self.assertIn("intent_triage", info, "preflight 探查必须包含 intent_triage 字段")
        triage_info = info["intent_triage"]
        self.assertEqual(triage_info["launch_mode"], "MODE_C_TRACER_BULLET")
        self.assertTrue(triage_info["is_blocked"], "新项目或高熵探索在未跑通首件样件前必须标记为 is_blocked=True")
        self.assertIn("ppt", triage_info.get("detected_keywords", []))

    def test_03_preflight_allows_routine_development(self):
        """测试 3: 常规工程推进（如查日志、修Bug）正常放行，不发生误杀拦截"""
        self._create_mock_session("查看最近的测试日志并优化查询耗时")

        gatekeeper = AGYGatekeeper(workspace_dir=self.workspace_dir, brain_dir=self.brain_dir)
        info = gatekeeper.preflight()

        self.assertIn("intent_triage", info)
        triage_info = info["intent_triage"]
        self.assertFalse(triage_info.get("is_blocked", False), "日常任务不应被标记为 is_blocked")


if __name__ == "__main__":
    unittest.main()
