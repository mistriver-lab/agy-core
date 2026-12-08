"""
tests/test_session_archive_quality.py
验证会话历史归档质量 (T4 / SPEC-33):
1. 首问诉求精准从 <USER_REQUEST> 提取，清洗标签/换行，过滤 Conversation xxxx 假标题
2. close 宏默认摘要从 STATE.md 焦点智能回退替换
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from agy_builder.session_indexer import SessionIndexer
from agy_builder.gatekeeper import AGYGatekeeper

import pytest
pytestmark = pytest.mark.slow


class TestSessionArchiveQuality(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_archive_test_")
        self.brain_dir = Path(self.test_dir) / "brain"
        self.brain_dir.mkdir(parents=True, exist_ok=True)
        self.workspace = Path(self.test_dir) / "workspace"
        self.workspace.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _create_mock_session(self, cid: str, events: list) -> Path:
        conv_dir = self.brain_dir / cid / ".system_generated" / "logs"
        conv_dir.mkdir(parents=True, exist_ok=True)
        t_file = conv_dir / "transcript.jsonl"
        with open(t_file, "w", encoding="utf-8") as f:
            for ev in events:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return conv_dir

    def test_01_user_request_clean_extraction(self):
        """测试从 <USER_REQUEST> 标签提取并清洗 XML 标签与换行"""
        cid = "11111111-2222-3333-4444-555555555555"
        events = [
            {
                "type": "USER_INPUT",
                "content": "<USER_REQUEST>\n  请实现一个<b>安全教育卡</b>自动化工具  \n</USER_REQUEST><SYSTEM_MESSAGE>skip</SYSTEM_MESSAGE>"
            }
        ]
        self._create_mock_session(cid, events)
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        meta = indexer.parse_session_metadata(self.brain_dir / cid)
        self.assertIsNotNone(meta)
        self.assertEqual(meta["first_prompt"], "请实现一个安全教育卡自动化工具")

    def test_02_ignore_conversation_fake_titles(self):
        """测试忽略形如 Conversation xxxx 的假标题"""
        cid = "22222222-3333-4444-5555-666666666666"
        events = [
            {"type": "USER_INPUT", "content": "Conversation 22222222"},
            {"type": "USER_INPUT", "content": "<USER_REQUEST>真实用户核心诉求</USER_REQUEST>"}
        ]
        self._create_mock_session(cid, events)
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        meta = indexer.parse_session_metadata(self.brain_dir / cid)
        self.assertIsNotNone(meta)
        self.assertEqual(meta["first_prompt"], "真实用户核心诉求")

    def test_03_all_invalid_titles_falls_back_to_unrecorded(self):
        """若仅有 Conversation xxxx 假标题，应回退为（未记录用户输入）"""
        cid = "33333333-4444-5555-6666-777777777777"
        events = [
            {"type": "USER_INPUT", "content": "Conversation 33333333"}
        ]
        self._create_mock_session(cid, events)
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        meta = indexer.parse_session_metadata(self.brain_dir / cid)
        self.assertIsNotNone(meta)
        self.assertEqual(meta["first_prompt"], "（未记录用户输入）")

    def test_04_user_request_length_truncation(self):
        """超过 80 字的用户诉求应截断至 80 字以内"""
        cid = "44444444-5555-6666-7777-888888888888"
        long_text = "这是一段非常非常长的用户输入需求" * 10
        events = [
            {"type": "USER_INPUT", "content": f"<USER_REQUEST>{long_text}</USER_REQUEST>"}
        ]
        self._create_mock_session(cid, events)
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        meta = indexer.parse_session_metadata(self.brain_dir / cid)
        self.assertIsNotNone(meta)
        self.assertLessEqual(len(meta["first_prompt"]), 80)
        self.assertTrue(meta["first_prompt"].endswith("…"))

    def test_05_archive_session_falls_back_to_state_focus(self):
        """当 summary 为空或默认值时，archive_session 回退提取 STATE.md 核心焦点"""
        state_content = """# 🧭 STATE.md
## 🎯 当前核心推进焦点 (Active Focus)
`桌面工程冲突治理全链路闭环`
- 交付成果:
  * 平台核验引擎物理满绿
"""
        (self.workspace / "STATE.md").write_text(state_content, encoding="utf-8")
        cid = "55555555-6666-7777-8888-999999999999"
        events = [{"type": "USER_INPUT", "content": "<USER_REQUEST>进行工程冲突治理</USER_REQUEST>"}]
        self._create_mock_session(cid, events)

        indexer = SessionIndexer(brain_dir=self.brain_dir)
        res = indexer.archive_session(project_path=self.workspace, cid=cid, summary="阶段性闭环归档")
        self.assertTrue(res["success"])

        history_file = self.workspace / "SESSION_HISTORY.md"
        self.assertTrue(history_file.exists())
        content = history_file.read_text(encoding="utf-8")
        self.assertIn("桌面工程冲突治理全链路闭环", content)
        self.assertNotIn("阶段性闭环归档", content)

    def test_06_close_workflow_replaces_default_summary(self):
        """测试 close_workflow 在 summary 为默认值时以 STATE.md 焦点替换"""
        state_content = """# 🧭 STATE.md
## 🎯 当前核心推进焦点 (Active Focus)
`系统新问题修复与TDD验证`
- 交付成果:
  * 门禁测试全绿
"""
        (self.workspace / "STATE.md").write_text(state_content, encoding="utf-8")

        gk = AGYGatekeeper(workspace_dir=self.workspace, brain_dir=self.brain_dir)
        with patch.object(gk, "create_snapshot", return_value={"snapshot_id": "snap_test"}) as mock_snap:
            with patch.object(gk, "archive_session", return_value={"success": True}) as mock_arch:
                with patch.object(gk, "compact_state", return_value={"success": True}):
                    res = gk.close_workflow(target=str(self.workspace), summary="阶段性闭环归档")
                    self.assertTrue(res["verify_passed"])
                    mock_snap.assert_called_once_with(target=str(self.workspace), description="系统新问题修复与TDD验证")
                    mock_arch.assert_called_once_with(target=str(self.workspace), summary="系统新问题修复与TDD验证")
