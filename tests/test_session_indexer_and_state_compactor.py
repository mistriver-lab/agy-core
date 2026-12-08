"""
实证先行测试：会话回顾索引器 (SessionIndexer)、状态滚动窗口瘦身 (StateCompactor) 与规则去重
严格践行 TDD 先红后绿：验证测试再实施
"""
import os
import json
import shutil
import tempfile
import unittest
from pathlib import Path

# 待测试与落地的模块
from agy_builder.state_manager import StateManager
from agy_builder.session_indexer import SessionIndexer

import pytest
pytestmark = pytest.mark.slow


class TestSessionIndexerAndStateCompactor(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_slimming_test_")
        self.workspace = Path(self.test_dir) / "test_app"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.brain_dir = Path(self.test_dir) / "mock_brain"
        self.brain_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_state_compactor_rolling_window(self):
        """测试 1: 状态文件滚动窗口瘦身，历史完工里程碑无损转移至 CHANGELOG.md"""
        state_file = self.workspace / "STATE.md"
        changelog_file = self.workspace / "CHANGELOG.md"

        # 模拟一个拥有 10 项已完成里程碑的臃肿 STATE.md
        bloated_content = """# 🧭 项目状态与会话交接中枢 (STATE.md)
## 📌 项目基本元数据
- **工程名称**：`test_app`

## 🎯 当前核心推进焦点 (Active Focus)
`【核心推进】正在进行短剧分镜导出测试`

## 📋 任务推进与交付看板
### ✅ 已达成里程碑 (Completed Milestones)
- [x] **【里程碑 01】** 规范初始化
- [x] **【里程碑 02】** 满绿门禁确立
- [x] **【里程碑 03】** 底座总线连通
- [x] **【里程碑 04】** 规则装甲铺装
- [x] **【里程碑 05】** 飞地总线支持
- [x] **【里程碑 06】** AST 反虚伪扫描
- [x] **【里程碑 07】** 孤儿资产救援箱
- [x] **【里程碑 08】** 双轨物理熔断器
- [x] **【里程碑 09】** 真实短剧改编
- [x] **【里程碑 10】** 分镜画面导出器

### ⏳ 后续演进探索与待办 (Next Evolution Roadmap)
- [ ] 针对长篇小说批量多集流水线

## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)
- **门禁评级**：🟢 [VERIFIED PASS]
"""
        state_file.write_text(bloated_content, encoding="utf-8")

        # 执行压缩，仅保留最近 3 项已完成里程碑
        res = StateManager.compact_state(state_file=state_file, changelog_file=changelog_file, keep_recent=3)
        self.assertTrue(res["success"])
        self.assertEqual(res["archived_count"], 7)
        self.assertEqual(res["retained_count"], 3)

        # 验证新 STATE.md 保留了元数据、Active Focus、最近 3 项里程碑、待办与门禁
        compacted_state = state_file.read_text(encoding="utf-8")
        self.assertIn("【里程碑 10】", compacted_state)
        self.assertIn("【里程碑 09】", compacted_state)
        self.assertIn("【里程碑 08】", compacted_state)
        self.assertNotIn("【里程碑 01】", compacted_state)
        self.assertIn("【核心推进】正在进行短剧分镜导出测试", compacted_state)
        self.assertIn("针对长篇小说批量多集流水线", compacted_state)
        self.assertIn("🟢 [VERIFIED PASS]", compacted_state)

        # 验证 CHANGELOG.md 包含了被归档的 7 项历史里程碑
        self.assertTrue(changelog_file.exists())
        changelog_content = changelog_file.read_text(encoding="utf-8")
        self.assertIn("【里程碑 01】", changelog_content)
        self.assertIn("【里程碑 07】", changelog_content)

    def test_02_session_indexer_extracts_metadata(self):
        """测试 2: SessionIndexer 智能扫描 brain 目录，提取首问意图与指标"""
        # 创建一个模拟会话目录
        cid = "a1b2c3d4-e5f6-7a8b-9c0d-112233445566"
        c_dir = self.brain_dir / cid / ".system_generated" / "logs"
        c_dir.mkdir(parents=True, exist_ok=True)
        t_file = c_dir / "transcript.jsonl"

        events = [
            {"type": "SESSION_META", "created_at": "2026-10-08T10:00:00Z"},
            {"type": "USER_INPUT", "content": "请帮我实现短剧分镜画面 AI 提示词导出器", "created_at": "2026-10-08T10:00:01Z"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "write_to_file"}]},
            {"type": "USER_INPUT", "content": "跑测试看看", "created_at": "2026-10-08T10:01:00Z"}
        ]
        with open(t_file, "w", encoding="utf-8") as f:
            for ev in events:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")

        indexer = SessionIndexer(brain_dir=self.brain_dir)
        sessions = indexer.list_recent_sessions(limit=5)
        self.assertEqual(len(sessions), 1)

        s0 = sessions[0]
        self.assertEqual(s0["cid"], cid)
        self.assertEqual(s0["cid_short"], cid[:8])
        self.assertEqual(s0["first_prompt"], "请帮我实现短剧分镜画面 AI 提示词导出器")
        self.assertEqual(s0["user_turns"], 2)
        self.assertTrue(s0["est_tokens_k"] > 0)

    def test_03_session_archive_writes_session_history(self):
        """测试 3: archive_current_session 自动为项目生成 SESSION_HISTORY.md 索引表"""
        cid = "fedcba98-7654-3210-fedc-ba9876543210"
        c_dir = self.brain_dir / cid / ".system_generated" / "logs"
        c_dir.mkdir(parents=True, exist_ok=True)
        t_file = c_dir / "transcript.jsonl"
        with open(t_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "USER_INPUT", "content": "全面体检系统是否臃肿混乱"}) + "\n")

        indexer = SessionIndexer(brain_dir=self.brain_dir)
        res = indexer.archive_session(
            project_path=self.workspace,
            cid=cid,
            summary="完成系统臃肿与会话归档机制体检",
            gate_badge="🟢 PASS"
        )
        self.assertTrue(res["success"])

        history_file = self.workspace / "SESSION_HISTORY.md"
        self.assertTrue(history_file.exists())
        content = history_file.read_text(encoding="utf-8")
        self.assertIn("fedcba98", content)
        self.assertIn("全面体检系统是否臃肿混乱", content)
        self.assertIn("完成系统臃肿与会话归档机制体检", content)
        self.assertIn("🟢 PASS", content)

    def test_04_gatekeeper_and_agy_top_level_integration(self):
        """测试 4: 验证 gatekeeper 与 agy 顶层 API 及 AppAdapter 的集成闭环"""
        import agy
        from agy_builder.gatekeeper import AGYGatekeeper

        gk = AGYGatekeeper()
        gk.brain_dir = self.brain_dir

        # 模拟会话
        cid = "12345678-9abc-def0-1234-56789abcdef0"
        c_dir = self.brain_dir / cid / ".system_generated" / "logs"
        c_dir.mkdir(parents=True, exist_ok=True)
        (c_dir / "transcript.jsonl").write_text(
            json.dumps({"type": "USER_INPUT", "content": "测试顶层集成链路"}) + "\n",
            encoding="utf-8"
        )

        # 1. gk.list_sessions
        sess = gk.list_sessions(limit=5)
        self.assertTrue(len(sess) >= 1)

        # 2. gk.archive_session
        arch_res = gk.archive_session(target=str(self.workspace), cid=cid, summary="顶层归档闭环")
        self.assertTrue(arch_res["success"])

        # 3. app.archive_session
        app = agy.AppAdapter(name="test_app", project_dir=self.workspace)
        app_arch = app.archive_session(cid=cid, summary="App 专属归档")
        self.assertTrue(app_arch["success"])

        # 4. app.compact_state
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# 🧭 STATE.md\n### ✅ 已达成里程碑 (Completed Milestones)\n- [x] A\n- [x] B\n- [x] C\n- [x] D\n- [x] E\n",
            encoding="utf-8"
        )
        compact_res = app.compact_state(keep=2)
        self.assertTrue(compact_res["success"])
        self.assertEqual(compact_res["retained_count"], 2)
        self.assertEqual(compact_res["archived_count"], 3)

    def test_05_mother_ship_state_md_lean_active_context_budget(self):
        """测试 5: 母港 STATE.md 保持 Cline activeContext 轻量热状态预算 (<= 95 行)，历史里程碑沉淀至 CHANGELOG.md"""
        root_dir = Path(__file__).resolve().parent.parent
        real_state = root_dir / "STATE.md"
        real_changelog = root_dir / "CHANGELOG.md"

        self.assertTrue(real_state.exists(), "根目录必须存在 STATE.md")
        lines = real_state.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(
            len(lines),
            95,
            f"STATE.md 行数 ({len(lines)}) 超出 Cline activeContext 预算 (<= 95 行)，产生冷启动 Token 税！",
        )

        self.assertTrue(real_changelog.exists(), "根目录必须存在 CHANGELOG.md 历史档案馆")
        changelog_content = real_changelog.read_text(encoding="utf-8")
        self.assertIn("历史已达成里程碑归档", changelog_content)
        self.assertIn("- [x]", changelog_content)

    def test_06_compact_state_without_sub_header_and_cumulative_count(self):
        """测试 6: 兼容无三级标题的看板区块（如配网基建）及二次归档计数自动累加"""
        state_file = self.workspace / "STATE_NO_SUB.md"
        changelog_file = self.workspace / "CHANGELOG_NO_SUB.md"
        state_file.write_text(
            "# 🧭 STATE.md\n"
            "## 📋 任务推进与交付看板\n\n"
            "- [x] 里程碑 1\n"
            "- [x] 里程碑 2\n"
            "- [x] 里程碑 3\n"
            "- [x] 里程碑 4\n"
            "- [x] 里程碑 5\n\n"
            "### ⏳ 待办任务清单\n"
            "- [ ] 待办 1\n",
            encoding="utf-8",
        )
        res1 = StateManager.compact_state(state_file=state_file, changelog_file=changelog_file, keep_recent=2)
        self.assertTrue(res1["success"], f"无三级标题看板应能正常归档: {res1}")
        self.assertEqual(res1["archived_count"], 3)
        self.assertEqual(res1["retained_count"], 2)
        text1 = state_file.read_text(encoding="utf-8")
        self.assertIn("### ✅ 已达成里程碑", text1)
        self.assertIn("更早的 3 项历史里程碑已归档至", text1)

        # 追加 2 项新里程碑并执行二次归档，验证归档计数从 3 累加到 5
        state_file.write_text(
            text1.replace(
                "### ⏳ 待办任务清单",
                "- [x] 里程碑 6\n- [x] 里程碑 7\n\n### ⏳ 待办任务清单",
            ),
            encoding="utf-8",
        )
        res2 = StateManager.compact_state(state_file=state_file, changelog_file=changelog_file, keep_recent=2)
        self.assertTrue(res2["success"])
        self.assertEqual(res2["archived_count"], 2)
        text2 = state_file.read_text(encoding="utf-8")
        self.assertIn("更早的 5 项历史里程碑已归档至", text2)

        # 验证倒序排列（Newest-First，如第七回在顶部、第一回在底部）自动保留顶部最新项
        rev_state = self.workspace / "STATE_REV.md"
        rev_cl = self.workspace / "CHANGELOG_REV.md"
        rev_state.write_text(
            "# 🧭 STATE.md\n"
            "### ✅ 已达成里程碑 (Completed Milestones)\n"
            "- [x] 第七回预演与归档\n"
            "- [x] 第六回预演与归档\n"
            "- [x] 第五回预演与归档\n"
            "- [x] 第二回预演与归档\n"
            "- [x] 第一回正文落盘\n\n"
            "### ⏳ 待办任务清单\n"
            "- [ ] 第八回预演\n",
            encoding="utf-8",
        )
        res_rev = StateManager.compact_state(state_file=rev_state, changelog_file=rev_cl, keep_recent=2)
        self.assertTrue(res_rev["success"])
        rev_text = rev_state.read_text(encoding="utf-8")
        self.assertIn("第七回预演与归档", rev_text)
        self.assertIn("第六回预演与归档", rev_text)
        self.assertNotIn("第一回正文落盘", rev_text)
        self.assertIn("第一回正文落盘", rev_cl.read_text(encoding="utf-8"))

    def test_07_session_indexer_system_message_fallback(self):
        """测试 7: 无 USER_INPUT 由系统消息唤起的会话，回退提取 [系统唤起] 发送者与内容"""
        cid = "sysmsg01-1111-2222-3333-444455556666"
        c_dir = self.brain_dir / cid / ".system_generated" / "logs"
        c_dir.mkdir(parents=True, exist_ok=True)
        t_file = c_dir / "transcript.jsonl"
        
        sys_content = (
            "The following is a <SYSTEM_MESSAGE> not actually sent by the user.\n"
            "<SYSTEM_MESSAGE>\n"
            "[Message] timestamp=2026-10-30T01:20:17Z sender=watchdog_sentinel priority=HIGH content=检测到后台任务构建完成\n"
            "</SYSTEM_MESSAGE>"
        )
        events = [
            {"type": "SYSTEM_MESSAGE", "content": sys_content},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "read_file"}]}
        ]
        with open(t_file, "w", encoding="utf-8") as f:
            for ev in events:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")

        indexer = SessionIndexer(brain_dir=self.brain_dir)
        meta = indexer.parse_session_metadata(self.brain_dir / cid)
        self.assertIsNotNone(meta)
        self.assertTrue(meta["first_prompt"].startswith("[系统唤起]"))
        self.assertIn("watchdog_sentinel", meta["first_prompt"])
        self.assertIn("检测到后台任务构建完成", meta["first_prompt"])
        self.assertLessEqual(len(meta["first_prompt"]), 60)

    def test_08_session_indexer_empty_conversation_filtered(self):
        """测试 8: 仅有 1 个占位事件且内容为 Conversation <cid> 的空会话被识别并过滤"""
        cid = "82e093c1-665b-46b7-95cb-b0f7e624cc60"
        c_dir = self.brain_dir / cid / ".system_generated" / "logs"
        c_dir.mkdir(parents=True, exist_ok=True)
        t_file = c_dir / "transcript.jsonl"
        with open(t_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "USER_INPUT", "content": f"Conversation {cid[:8]}"}) + "\n")

        indexer = SessionIndexer(brain_dir=self.brain_dir)
        meta = indexer.parse_session_metadata(self.brain_dir / cid)
        self.assertTrue(meta is None or meta.get("is_empty") is True)
        recent = indexer.list_recent_sessions(limit=10)
        self.assertFalse(any(s["cid"] == cid for s in recent))

    def test_09_session_history_rebuild_dry_run_and_apply(self):
        """测试 9: rebuild_history 支持 dry_run 仅打印差异，保留手写非默认摘要，过滤空会话并去重"""
        history_file = self.workspace / "SESSION_HISTORY.md"
        # 准备一个包含占位行、手写摘要行和重复行的历史记录
        cid_valid = "fedcba98-7654-3210-fedc-ba9876543210"
        cid_empty = "82e093c1-665b-46b7-95cb-b0f7e624cc60"
        
        # 写入真实有效的会话
        v_dir = self.brain_dir / cid_valid / ".system_generated" / "logs"
        v_dir.mkdir(parents=True, exist_ok=True)
        (v_dir / "transcript.jsonl").write_text(
            json.dumps({"type": "USER_INPUT", "content": "真实有效的新提示词"}) + "\n",
            encoding="utf-8"
        )
        
        # 写入空会话
        e_dir = self.brain_dir / cid_empty / ".system_generated" / "logs"
        e_dir.mkdir(parents=True, exist_ok=True)
        (e_dir / "transcript.jsonl").write_text(
            json.dumps({"type": "USER_INPUT", "content": f"Conversation {cid_empty[:8]}"}) + "\n",
            encoding="utf-8"
        )

        content = (
            "# 📜 会话历史与交接索引表 (SESSION_HISTORY.md)\n\n"
            "| 日期 | Session ID | 初始核心诉求 | 最终交付摘要 | 耗能 | 门禁状态 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
            f"| 2026-11-10 | [{cid_valid[:8]}](conversation://{cid_valid}) | （未记录用户输入） | 阶段性闭环归档 | 10.0k | 🟢 PASS |\n"
            f"| 2026-11-11 | [{cid_valid[:8]}](conversation://{cid_valid}) | （未记录用户输入） | 精心编写的手写摘要不能被覆盖 | 12.0k | 🟢 PASS |\n"
            f"| 2026-11-12 | [{cid_empty[:8]}](conversation://{cid_empty}) | Conversation {cid_empty[:8]} | 阶段性闭环归档 | 0.04k | 🟢 PASS |\n"
        )
        history_file.write_text(content, encoding="utf-8")

        indexer = SessionIndexer(brain_dir=self.brain_dir)
        # 1. dry-run
        res_dry = indexer.rebuild_history(history_file=history_file, dry_run=True)
        self.assertTrue(res_dry["success"])
        self.assertTrue(len(res_dry["diffs"]) > 0)
        # 确认包含 Token 重算差异报告
        self.assertTrue(any("[Token重算]" in d and cid_valid[:8] in d for d in res_dry["diffs"]))
        # 确认物理文件未被修改
        self.assertEqual(history_file.read_text(encoding="utf-8"), content)

        # 2. apply
        res_apply = indexer.rebuild_history(history_file=history_file, dry_run=False)
        self.assertTrue(res_apply["success"])
        new_content = history_file.read_text(encoding="utf-8")
        # 确认占位词已被替换为真实提取内容
        self.assertIn("真实有效的新提示词", new_content)
        # 确认手写摘要得以保留
        self.assertIn("精心编写的手写摘要不能被覆盖", new_content)
        # 确认空会话已被过滤移除
        self.assertNotIn(cid_empty, new_content)
        # 确认重复 cid 已被合并去重
        self.assertEqual(new_content.count(cid_valid), 1)

    def test_10_gatekeeper_session_history_cli(self):
        """测试 10: gatekeeper session-history rebuild [--apply] 命令行子命令集成"""
        from agy_builder.gatekeeper import main
        history_file = self.workspace / "SESSION_HISTORY.md"
        cid = "12345678-1234-1234-1234-123456789abc"

        content = (
            "# 📜 会话历史与交接索引表 (SESSION_HISTORY.md)\n\n"
            "| 日期 | Session ID | 初始核心诉求 | 最终交付摘要 | 耗能 | 门禁状态 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
            f"| 2026-11-10 | [{cid[:8]}](conversation://{cid}) | （未记录用户输入） | 阶段性闭环归档 | 10.0k | 🟢 PASS |\n"
        )
        history_file.write_text(content, encoding="utf-8")

        # 1. 验证 dry-run
        ret = main(["session-history", "rebuild", "--target", str(self.workspace)])
        self.assertEqual(ret, 0)
        # dry-run 不应修改文件
        self.assertEqual(history_file.read_text(encoding="utf-8"), content)

        # 2. 验证 --apply
        ret_apply = main(["session-history", "rebuild", "--target", str(self.workspace), "--apply"])
        self.assertEqual(ret_apply, 0)
        self.assertTrue(history_file.exists())

    def test_11_compact_state_focus_section_fallback_and_atomic_write(self):
        """测试 11: 当 STATE.md 仅有焦点区已完成子条目（无里程碑标题）时自动剥离归档并压至 < 35 行"""
        state_file = self.workspace / "STATE.md"
        changelog_file = self.workspace / "CHANGELOG.md"

        extra_lines = "\n".join(f"- 备注行 {i}" for i in range(1, 20))
        content = (
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`focus_app`\n"
            "- **当前阶段**：`多轮交付完成`\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`四阶段交付全部闭环`\n"
            "- 本轮已交付闭环：\n"
            "  * **P0-1 (选模推荐)**：已合入并复验通过\n"
            "  * [x] **P0-2 (防污修正)**：已清除配置污染\n"
            "  - [x] **P1-1 (钩子同步)**：完成 8 工程同步\n"
            "  * **P2-2 (规约补档)**：补充 SPEC-38 文档\n\n"
            "## 📚 领域规约按需路由 (JIT Specifications)\n"
            f"{extra_lines}\n\n"
            "## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)\n"
            "- **门禁评级**：🟢 [VERIFIED PASS] 通过 25 个用例 | 耗时: 1200ms\n"
        )
        state_file.write_text(content, encoding="utf-8")

        res = StateManager.compact_state(state_file=state_file, changelog_file=changelog_file, keep_recent=2)
        self.assertTrue(res["success"], f"焦点区回退归档失败: {res}")
        self.assertEqual(res["archived_count"], 2)
        self.assertEqual(res["retained_count"], 2)

        new_state = state_file.read_text(encoding="utf-8")
        self.assertLessEqual(len(new_state.splitlines()), 35)
        self.assertIn("P1-1", new_state)
        self.assertIn("P2-2", new_state)
        self.assertNotIn("P0-1", new_state)
        self.assertNotIn("P0-2", new_state)
        self.assertIn("更早的 2 项历史里程碑已归档至", new_state)

        cl_text = changelog_file.read_text(encoding="utf-8")
        self.assertIn("- [x] **P0-1 (选模推荐)**：已合入并复验通过", cl_text)
        self.assertIn("- [x] **P0-2 (防污修正)**：已清除配置污染", cl_text)


if __name__ == "__main__":
    unittest.main()


