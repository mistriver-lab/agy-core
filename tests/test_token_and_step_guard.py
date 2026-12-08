"""
Unit tests for SPEC-34: Token & Session Step Guard Hard Circuit Breaker
(Token 与会话步数物理代码化与内核级硬门禁)
TDD 先红后绿前置测试套件:
① 会话步数极速探测器 SessionBudgetProber 测试 (从 transcript.jsonl 精准抓取步数/工具数);
② 正常安全绿线放行 (< 100 步);
③ 黄线预警 (>= 100 步且 < 150 步) 输出警报回显;
④ 红线熔断 (>= 150 步) 物理拦截非收尾重度指令;
⑤ 红线收尾豁免 (STATE.md 更新、gatekeeper close、git commit 等收尾操作正常放行);
⑥ 极速性能门禁 (< 15ms 快速完成探查).
"""

import os
import sys
import json
import time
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
    handle_pre_tool_use,
    YELLOW_STEP_THRESHOLD,
    RED_STEP_THRESHOLD,
)


class TestTokenAndStepGuard(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.brain_dir = Path(self.tmp_dir.name) / "brain"
        self.brain_dir.mkdir(parents=True, exist_ok=True)
        self.conv_id = "test-conv-step-guard-1234"
        self.session_log_dir = self.brain_dir / self.conv_id / ".system_generated" / "logs"
        self.session_log_dir.mkdir(parents=True, exist_ok=True)
        self.transcript_file = self.session_log_dir / "transcript.jsonl"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _generate_mock_transcript(self, step_count: int, tool_calls_per_step: int = 1):
        """生成模拟的 transcript.jsonl 数据"""
        lines = []
        for i in range(step_count):
            t_calls = [{"name": "run_command", "args": {"CommandLine": "dir"}}] * tool_calls_per_step
            entry = {
                "step_index": i,
                "type": "USER_INPUT" if i % 5 == 0 else "PLANNER_RESPONSE",
                "tool_calls": t_calls,
                "content": f"Mock step {i}"
            }
            lines.append(json.dumps(entry, ensure_ascii=False))
        self.transcript_file.write_text("\n".join(lines), encoding="utf-8")

    def test_01_session_budget_prober_accuracy(self):
        """测试步数与工具数解析的准确性"""
        self._generate_mock_transcript(42, tool_calls_per_step=2)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)

        self.assertEqual(info["total_steps"], 42)
        self.assertEqual(info["total_tool_calls"], 42 * 2)
        self.assertEqual(info["status"], "HEALTHY")

    def test_02_healthy_below_yellow_steps_allowed(self):
        """绿线区间 (< YELLOW_STEP_THRESHOLD 步): 正常工具调用完全放行"""
        self._generate_mock_transcript(50)
        payload = {
            "conversationId": self.conv_id,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "python test.py"}}
        }
        res = handle_pre_tool_use(payload, brain_dir=self.brain_dir)
        self.assertEqual(res.get("decision"), "allow")

    def test_03_yellow_warning_between_yellow_and_red_steps(self):
        """黄线区间 (YELLOW_STEP_THRESHOLD <= 步数 < RED_STEP_THRESHOLD): 放行但附带温和警报标记"""
        self._generate_mock_transcript(YELLOW_STEP_THRESHOLD + 5)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)
        self.assertEqual(info["status"], "YELLOW_WARNING")
        self.assertTrue(info["should_warn"])

    def test_04_red_threshold_warns_without_midturn_blocking(self):
        """红线区间 (>= RED_STEP_THRESHOLD 步): 触发 RED_CRITICAL 强提醒（不中断正常操作）"""
        self._generate_mock_transcript(RED_STEP_THRESHOLD + 5)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)
        self.assertEqual(info["status"], "RED_CRITICAL")
        self.assertTrue(info["should_warn"])
        self.assertFalse(info["should_block"])
        self.assertIn(str(RED_STEP_THRESHOLD), info["message"])
        self.assertIn("换窗", info["message"])
        self.assertIn("/compact", info["message"])

        payload = {
            "conversationId": self.conv_id,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "python long_running_task.py"}}
        }
        res = handle_pre_tool_use(payload, brain_dir=self.brain_dir)
        self.assertEqual(res.get("decision"), "allow")

    def test_05_red_and_loop_states_exempt_closing_and_readonly_operations(self):
        """红线及死循环熔断态: 豁免收尾与只读操作 (STATE.md、gatekeeper close、read_file、git push、gh run/pr)"""
        lines = [json.dumps({"type": "USER_INPUT", "content": "closing"}, ensure_ascii=False)]
        for i in range(RED_STEP_THRESHOLD + 10):
            lines.append(json.dumps({
                "step_index": i + 1,
                "type": "GENERIC",
                "status": "ERROR" if i >= RED_STEP_THRESHOLD + 6 else "DONE",
                "content": f"step {i}",
            }, ensure_ascii=False))
        self.transcript_file.write_text("\n".join(lines), encoding="utf-8")

        exempt_payloads = [
            {"name": "edit_file", "args": {"Path": "C:/Desktop/Project/STATE.md"}},
            {"name": "run_command", "args": {"CommandLine": "python -m agy_builder.gatekeeper close"}},
            {"name": "read_file", "args": {"Path": "C:/Desktop/Project/README.md"}},
            {"name": "run_command", "args": {"CommandLine": "git push origin main"}},
            {"name": "run_command", "args": {"CommandLine": "gh run list"}},
            {"name": "run_command", "args": {"CommandLine": "gh pr view 1"}},
        ]
        for tc in exempt_payloads:
            res = handle_pre_tool_use(
                {"conversationId": self.conv_id, "toolCall": tc},
                brain_dir=self.brain_dir,
            )
            self.assertEqual(res.get("decision"), "allow", f"Expected exempt allow for {tc}")

    def test_06_prober_performance_under_15ms(self):
        """性能测试: 即使针对 300 步的 transcript，稳定探查耗时仍必须 < 15ms (warmup 排除冷启动文件系统缓存抖动)"""
        self._generate_mock_transcript(300)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)

        # 预热一次排除 Windows 虚拟文件系统初次元数据读取延迟
        _ = prober.probe_session(self.conv_id)

        start = time.perf_counter()
        info = prober.probe_session(self.conv_id)
        duration_ms = (time.perf_counter() - start) * 1000

        self.assertLess(duration_ms, 15.0)
        self.assertEqual(info["total_steps"], 300)

    def test_07_is_closing_operation_expanded_allowlist(self):
        """测试 7: is_closing_operation 补充放行命令与防滥用拦截 (SPEC-34)"""
        from agy_builder.global_hook_engine import is_closing_operation

        # (c-1) 新增放行命令与只读工具必须返回 True
        allowed_commands = [
            "git log",
            "git log -n 5 --oneline",
            "git show",
            "git show HEAD:STATE.md",
            "git restore --staged",
            "git restore --staged STATE.md",
            "git push",
            "git push origin main",
            "gh run list",
            "gh pr status",
            "python -m agy_builder.gatekeeper preflight",
            "python -m agy_builder.gatekeeper preflight --target .",
            "python -m agy_builder.gatekeeper close --focus \"收尾焦点\"",
        ]
        for cmd in allowed_commands:
            self.assertTrue(
                is_closing_operation("run_command", {"CommandLine": cmd}),
                f"Expected '{cmd}' to be allowed"
            )
        self.assertTrue(is_closing_operation("read_file", {"Path": "C:/repo/foo.py"}))
        self.assertTrue(is_closing_operation("view_file", {"AbsolutePath": "C:/repo/bar.py"}))
        self.assertFalse(
            is_closing_operation("read_file", {"Path": "C:/brain/sub/.system_generated/logs/transcript.jsonl"})
        )

        # (c-2) 试图手搓脚本写 STATE.md 等任意命令仍必须返回 False (防滥用拦截)
        denied_commands = [
            "python some_script.py",
            "python some_script.py STATE.md",
            "python write_state.py",
            "python update_state.py",
            "python -c \"open('STATE.md', 'w').write('foo')\"",
            "bash write_state.sh STATE.md",
        ]
        for cmd in denied_commands:
            self.assertFalse(
                is_closing_operation("run_command", {"CommandLine": cmd}),
                f"Expected '{cmd}' to be denied"
            )

        # (c-3) 在连续 4 次报错死循环熔断态下通过 handle_pre_tool_use 端到端校验放行与拦截
        loop_lines = [
            json.dumps({"type": "USER_INPUT", "content": "fix"}, ensure_ascii=False),
            json.dumps({"type": "GENERIC", "status": "ERROR", "error": "err 1"}, ensure_ascii=False),
            json.dumps({"type": "GENERIC", "status": "ERROR", "error": "err 2"}, ensure_ascii=False),
            json.dumps({"type": "GENERIC", "status": "ERROR", "error": "err 3"}, ensure_ascii=False),
            json.dumps({"type": "GENERIC", "status": "ERROR", "error": "err 4"}, ensure_ascii=False),
        ]
        self.transcript_file.write_text("\n".join(loop_lines) + "\n", encoding="utf-8")

        for allowed_tc in [
            {"name": "run_command", "args": {"CommandLine": "python -m agy_builder.gatekeeper preflight"}},
            {"name": "run_command", "args": {"CommandLine": "git restore --staged STATE.md"}},
            {"name": "run_command", "args": {"CommandLine": "git push origin main"}},
            {"name": "run_command", "args": {"CommandLine": "gh pr status"}},
            {"name": "read_file", "args": {"Path": "C:/repo/foo.py"}},
        ]:
            res_ok = handle_pre_tool_use(
                {"conversationId": self.conv_id, "toolCall": allowed_tc},
                brain_dir=self.brain_dir,
            )
            self.assertEqual(res_ok.get("decision"), "allow", f"Expected allow for {allowed_tc}")

        # 拦截 python some_script.py
        res_denied = handle_pre_tool_use({
            "conversationId": self.conv_id,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "python some_script.py STATE.md"}}
        }, brain_dir=self.brain_dir)
        self.assertEqual(res_denied.get("decision"), "deny")

    def test_07b_is_closing_operation_readonly_tools_and_cmds(self):
        """测试 7b: 熔断态下全部纯只读定位工具与只读/测试命令豁免放行，但带重定向写文件不豁免"""
        from agy_builder.global_hook_engine import is_closing_operation

        for ro_tool, ro_args in [
            ("list_dir", {"DirectoryPath": "C:/repo"}),
            ("find_by_name", {"SearchDirectory": "C:/repo", "Pattern": "*.py"}),
            ("grep_search", {"SearchPath": "C:/repo", "Query": "foo"}),
            ("view_file_outline", {"AbsolutePath": "C:/repo/foo.py"}),
            ("view_code_item", {"File": "C:/repo/foo.py", "NodePaths": ["Bar"]}),
            ("list_resources", {"ServerName": "fs"}),
            ("read_resource", {"ServerName": "fs", "Uri": "file:///a"}),
        ]:
            self.assertTrue(
                is_closing_operation(ro_tool, ro_args),
                f"Expected readonly tool {ro_tool} to be exempt in closing/diagnostic check",
            )

        for ro_cmd in ("python -m pytest -q", "python -m unittest", "git branch", "git rev-parse HEAD", "dir"):
            self.assertTrue(
                is_closing_operation("run_command", {"CommandLine": ro_cmd}),
                f"Expected readonly/test cmd '{ro_cmd}' to be exempt",
            )

        # 带重定向写文件的 dir 或命令拼接禁止误放行
        self.assertFalse(is_closing_operation("run_command", {"CommandLine": "dir > out.txt"}))
        self.assertFalse(is_closing_operation("run_command", {"CommandLine": "git branch && python bad.py"}))

    def test_08_gatekeeper_close_focus_crlf_and_lf(self):
        """测试 8: gatekeeper close --focus 在 CRLF 与 LF 两种换行符样本上替换正确且只替换一行"""
        from agy_builder.gatekeeper import AGYGatekeeper

        # (a-1) CRLF 换行符样本
        crlf_dir = Path(self.tmp_dir.name) / "crlf_project"
        crlf_dir.mkdir(parents=True, exist_ok=True)
        crlf_state = crlf_dir / "STATE.md"
        crlf_content = (
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\r\n\r\n"
            "## 📌 项目基本元数据\r\n"
            "- **工程名称**：`CRLF测试工程`\r\n\r\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\r\n"
            "`旧焦点CRLF`\r\n"
            "- 方案全文：`path/to/plan`\r\n"
            "> 上一焦点（已完成）：`旧焦点历史`\r\n\r\n"
            "## 📋 任务推进与交付看板\r\n"
            "### ✅ 已达成里程碑\r\n"
            "- [x] 里程碑1\r\n"
        )
        crlf_state.write_bytes(crlf_content.encode("utf-8"))

        gk_crlf = AGYGatekeeper(workspace_dir=str(crlf_dir))
        res_crlf = gk_crlf.close_workflow(target=str(crlf_dir), focus="新推进焦点CRLF")
        self.assertTrue(res_crlf.get("verify_passed"))
        self.assertTrue(res_crlf.get("focus_updated"))

        crlf_bytes = crlf_state.read_bytes()
        # 验证必须保留原 CRLF 换行符 (不含孤立的 \n)
        self.assertIn(b"\r\n", crlf_bytes)
        self.assertNotIn(b"\n", crlf_bytes.replace(b"\r\n", b""))
        # 验证焦点行替换正确
        crlf_text = crlf_bytes.decode("utf-8")
        self.assertIn("`新推进焦点CRLF`", crlf_text)
        self.assertNotIn("`旧焦点CRLF`", crlf_text)
        # 验证只替换了一行，其他反引号包裹内容保持原样
        self.assertIn("`CRLF测试工程`", crlf_text)
        self.assertIn("`path/to/plan`", crlf_text)
        self.assertIn("`旧焦点历史`", crlf_text)

        # (a-2) LF 换行符样本
        lf_dir = Path(self.tmp_dir.name) / "lf_project"
        lf_dir.mkdir(parents=True, exist_ok=True)
        lf_state = lf_dir / "STATE.md"
        lf_content = (
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`LF测试工程`\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`旧焦点LF`\n"
            "- 方案全文：`path/to/plan`\n"
            "> 上一焦点（已完成）：`旧焦点历史`\n\n"
            "## 📋 任务推进与交付看板\n"
            "### ✅ 已达成里程碑\n"
            "- [x] 里程碑1\n"
        )
        lf_state.write_bytes(lf_content.encode("utf-8"))

        gk_lf = AGYGatekeeper(workspace_dir=str(lf_dir))
        res_lf = gk_lf.close_workflow(target=str(lf_dir), focus="新推进焦点LF")
        self.assertTrue(res_lf.get("verify_passed"))
        self.assertTrue(res_lf.get("focus_updated"))

        lf_bytes = lf_state.read_bytes()
        # 验证必须保留原 LF 换行符 (绝对零 \r)
        self.assertNotIn(b"\r", lf_bytes)
        self.assertIn(b"\n", lf_bytes)
        # 验证焦点行替换正确
        lf_text = lf_bytes.decode("utf-8")
        self.assertIn("`新推进焦点LF`", lf_text)
        self.assertNotIn("`旧焦点LF`", lf_text)
        # 验证只替换了一行，其他反引号包裹内容保持原样
        self.assertIn("`LF测试工程`", lf_text)
        self.assertIn("`path/to/plan`", lf_text)
        self.assertIn("`旧焦点历史`", lf_text)

    def test_09_gatekeeper_close_focus_missing_section_raises_and_file_unchanged(self):
        """测试 9: 缺少焦点段时报错且文件绝对不变 (Fail-Fast 且零文件写操作)"""
        from agy_builder.gatekeeper import AGYGatekeeper, main

        # (b-1) 场景 A: 存在标题但缺少反引号包裹的焦点行
        proj_dir_a = Path(self.tmp_dir.name) / "missing_focus_line"
        proj_dir_a.mkdir(parents=True, exist_ok=True)
        state_file_a = proj_dir_a / "STATE.md"
        content_a = (
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`缺少焦点行工程`\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "这里只有纯文本描述没有反引号包裹行\n"
            "- 方案：无\n\n"
            "## 📋 任务推进与交付看板\n"
        )
        state_file_a.write_bytes(content_a.encode("utf-8"))

        gk_a = AGYGatekeeper(workspace_dir=str(proj_dir_a))
        with self.assertRaises(ValueError):
            gk_a.close_workflow(target=str(proj_dir_a), focus="尝试写入新焦点")

        # 物理断言: 文件字节内容 100% 未被修改
        self.assertEqual(state_file_a.read_bytes(), content_a.encode("utf-8"))

        # (b-2) 场景 B: 完全缺少 '## 🎯 当前核心推进焦点 (Active Focus)' 标题段
        proj_dir_b = Path(self.tmp_dir.name) / "missing_focus_heading"
        proj_dir_b.mkdir(parents=True, exist_ok=True)
        state_file_b = proj_dir_b / "STATE.md"
        content_b = (
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`缺少标题工程`\n\n"
            "## 📋 任务推进与交付看板\n"
        )
        state_file_b.write_bytes(content_b.encode("utf-8"))

        gk_b = AGYGatekeeper(workspace_dir=str(proj_dir_b))
        with self.assertRaises(ValueError):
            gk_b.close_workflow(target=str(proj_dir_b), focus="尝试写入新焦点")

        # 物理断言: 文件字节内容 100% 未被修改
        self.assertEqual(state_file_b.read_bytes(), content_b.encode("utf-8"))

        # (b-3) 场景 C: 通过 main CLI 传入 --focus 针对缺少段落工程也必须报错且文件不变
        with self.assertRaises(ValueError):
            main(["close", str(proj_dir_a), "--focus", "尝试通过CLI写入新焦点"])
        self.assertEqual(state_file_a.read_bytes(), content_a.encode("utf-8"))

    def test_09_session_budget_prober_latency_hygiene_diagnostics(self):
        """测试 9: SessionBudgetProber 离线延迟体检指标（图片直读计数、>60s 缓存断崖、单工具碎片率）"""
        entries = [
            {
                "step_index": 0,
                "type": "USER_INPUT",
                "created_at": "2026-11-20T10:00:00Z",
                "tool_calls": [],
                "content": "Start",
            },
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-20T10:00:20Z",
                "tool_calls": [{"name": "read_file", "args": {"Path": "C:/shots/ui1.png"}}],
                "content": "",
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-20T10:02:20Z",
                "tool_calls": [
                    {"name": "read_file", "args": {"Path": "C:/shots/ui2.png"}},
                    {"name": "run_command", "args": {"CommandLine": "git status"}},
                ],
                "content": "",
            },
        ]
        self.transcript_file.write_text(
            "\n".join(json.dumps(e, ensure_ascii=False) for e in entries),
            encoding="utf-8",
        )
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)

        self.assertEqual(info["image_read_count"], 2)
        self.assertEqual(info["cache_expiry_gaps_over_60s"], 1)
        self.assertGreater(info["single_tool_turn_ratio"], 0)


if __name__ == "__main__":
    unittest.main()
