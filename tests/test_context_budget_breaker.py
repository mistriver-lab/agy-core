"""
Unit tests for SPEC-34: Token-Centric Context Budget Breaker with Step Backstop
TDD 先红后绿前置测试套件:
① 高 Token 低步数 (30 步 / ~600KB ≈ 200k Tokens) 触发红线拦截;
② 中等 Token 低步数 (30 步 / ~400KB ≈ 133k Tokens) 放行并在预警信息中建议 /compact;
③ 160 步轻量会话不再被旧版 150 步红线误杀，正常放行;
④ 260 步轻量会话触发步数兜底红线拦截，reason 包含 RED_STEP_THRESHOLD;
⑤ 高 Token 红线下豁免收尾操作 (git commit / 编辑 STATE.md);
⑥ context_budget.classify 纯函数边界测试;
⑦ AgentWatchdog 红线告警统一使用 RED_STEP_THRESHOLD 且不再残留 "80 步".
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

from agy_builder.agent_watchdog import AgentWatchdog
from agy_builder.context_budget import (
    RED_CONTEXT_TOKENS_K,
    RED_STEP_THRESHOLD,
    YELLOW_CONTEXT_TOKENS_K,
    YELLOW_STEP_THRESHOLD,
    classify,
    estimate_context_tokens_k,
    estimate_text_tokens_k,
)
from agy_builder.global_hook_engine import SessionBudgetProber, handle_pre_tool_use


class TestContextBudgetBreaker(unittest.TestCase):
    def setUp(self):
        self._prev_subagent = os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.brain_dir = Path(self.tmp_dir.name) / "brain"
        self.brain_dir.mkdir(parents=True, exist_ok=True)
        self.conv_id = "test-conv-context-budget-001"
        self.session_log_dir = self.brain_dir / self.conv_id / ".system_generated" / "logs"
        self.session_log_dir.mkdir(parents=True, exist_ok=True)
        self.transcript_file = self.session_log_dir / "transcript.jsonl"

    def tearDown(self):
        self.tmp_dir.cleanup()
        if self._prev_subagent is not None:
            os.environ["AGY_SUBAGENT_ACTIVE"] = self._prev_subagent
        else:
            os.environ.pop("AGY_SUBAGENT_ACTIVE", None)

    def _write_transcript(self, line_count: int, target_total_bytes: int = 0) -> None:
        per_line_pad = max(0, (target_total_bytes // max(1, line_count)) - 90)
        lines = []
        for i in range(line_count):
            entry = {
                "step_index": i,
                "type": "USER_INPUT" if i % 2 == 0 else "PLANNER_RESPONSE",
                "content": ("x" * per_line_pad) if per_line_pad > 0 else f"step {i}",
            }
            lines.append(json.dumps(entry, ensure_ascii=False))
        self.transcript_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_01_high_token_low_steps_warns_without_midturn_blocking(self):
        """场景 a: 30 行约 1.15MB ASCII (~287k Tokens >= 280k 红线) 仅发强预警，不腰斩正常工具"""
        self._write_transcript(line_count=30, target_total_bytes=1_150_000)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)
        self.assertEqual(info["status"], "RED_CRITICAL")
        self.assertTrue(info["should_warn"])
        self.assertFalse(info["should_block"])
        self.assertEqual(info["trigger"], "tokens")
        self.assertGreaterEqual(info["est_context_tokens_k"], RED_CONTEXT_TOKENS_K)
        self.assertIn("k Tokens", info["message"])

        res = handle_pre_tool_use(
            {
                "conversationId": self.conv_id,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "npm install foo"}},
            },
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res.get("decision"), "allow")

    def test_02_medium_token_low_steps_warns_with_compact_and_allows(self):
        """场景 b: 30 行约 640KB ASCII (~160k Tokens，介于 140k~200k) 放行，probe_session 黄线预警且含 /compact"""
        self._write_transcript(line_count=30, target_total_bytes=640_000)
        res = handle_pre_tool_use(
            {
                "conversationId": self.conv_id,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "npm install foo"}},
            },
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res.get("decision"), "allow")

        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)
        self.assertEqual(info["status"], "YELLOW_WARNING")
        self.assertTrue(info["should_warn"])
        self.assertFalse(info["should_block"])
        self.assertGreaterEqual(info["est_context_tokens_k"], YELLOW_CONTEXT_TOKENS_K)
        self.assertIn("/compact", info["message"])

    def test_03_260_small_steps_yellow_warning_allowed(self):
        """场景 c: 260 行轻量会话（介于 200~350 步）处于黄线预警且正常放行"""
        self._write_transcript(line_count=260, target_total_bytes=0)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)
        self.assertEqual(info["status"], "YELLOW_WARNING")
        self.assertTrue(info["should_warn"])
        self.assertFalse(info["should_block"])

        res = handle_pre_tool_use(
            {
                "conversationId": self.conv_id,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "npm install foo"}},
            },
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res.get("decision"), "allow")

    def test_04_360_small_steps_red_warning_non_blocking(self):
        """场景 d: 360 行轻量会话 (>= 350 步兜底红线) 触发 RED_CRITICAL 强提醒（message 含 RED_STEP_THRESHOLD），但不中断正常执行"""
        self._write_transcript(line_count=360, target_total_bytes=0)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)
        self.assertEqual(info["status"], "RED_CRITICAL")
        self.assertEqual(info["trigger"], "steps")
        self.assertTrue(info["should_warn"])
        self.assertFalse(info["should_block"])
        self.assertIn(str(RED_STEP_THRESHOLD), info["message"])

        res = handle_pre_tool_use(
            {
                "conversationId": self.conv_id,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "npm install foo"}},
            },
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res.get("decision"), "allow")

    def test_05_checkpoint_resets_active_tokens_and_steps(self):
        """场景 e: CHECKPOINT 之后的会话重新计数活跃步数与 Token，且不被历史 step_idx 拉回红线"""
        lines = [
            json.dumps({"step_index": i, "type": "PLANNER_RESPONSE", "content": "x" * 60_000}, ensure_ascii=False)
            for i in range(22)
        ]
        lines.append(json.dumps({"step_index": 22, "type": "CHECKPOINT", "content": "compacted summary"}, ensure_ascii=False))
        for i in range(5):
            lines.append(json.dumps({"step_index": 23 + i, "type": "PLANNER_RESPONSE", "content": f"after cp {i}"}, ensure_ascii=False))
        self.transcript_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id, step_idx=400)
        self.assertTrue(info["checkpoint_reset"])
        self.assertEqual(info["total_steps"], 6)
        self.assertLess(info["est_context_tokens_k"], 10.0)
        self.assertEqual(info["status"], "HEALTHY")
        self.assertFalse(info["should_block"])

    def test_06_classify_pure_function_boundaries(self):
        """场景 f: context_budget.classify 与 estimate_text_tokens_k / estimate_context_tokens_k 边界测试"""
        self.assertEqual(estimate_context_tokens_k(0), 0.0)
        self.assertEqual(estimate_context_tokens_k(3000), 1.0)
        self.assertEqual(estimate_text_tokens_k("a" * 4000), 1.0)
        self.assertEqual(estimate_text_tokens_k("字" * 2200), 3.0)

        h1 = classify(0, 0.0)
        self.assertEqual(h1["status"], "HEALTHY")
        self.assertFalse(h1["should_warn"])
        self.assertFalse(h1["should_block"])
        self.assertEqual(h1["trigger"], "")

        h2 = classify(YELLOW_STEP_THRESHOLD - 1, YELLOW_CONTEXT_TOKENS_K - 0.1)
        self.assertEqual(h2["status"], "HEALTHY")

        y_tok = classify(10, YELLOW_CONTEXT_TOKENS_K)
        self.assertEqual(y_tok["status"], "YELLOW_WARNING")
        self.assertTrue(y_tok["should_warn"])
        self.assertFalse(y_tok["should_block"])
        self.assertEqual(y_tok["trigger"], "tokens")

        y_step = classify(YELLOW_STEP_THRESHOLD, 10.0)
        self.assertEqual(y_step["status"], "YELLOW_WARNING")
        self.assertTrue(y_step["should_warn"])
        self.assertFalse(y_step["should_block"])
        self.assertEqual(y_step["trigger"], "steps")

        y_both = classify(YELLOW_STEP_THRESHOLD, YELLOW_CONTEXT_TOKENS_K)
        self.assertEqual(y_both["status"], "YELLOW_WARNING")
        self.assertEqual(y_both["trigger"], "tokens")

        r_tok = classify(10, RED_CONTEXT_TOKENS_K)
        self.assertEqual(r_tok["status"], "RED_CRITICAL")
        self.assertTrue(r_tok["should_warn"])
        self.assertFalse(r_tok["should_block"])
        self.assertEqual(r_tok["trigger"], "tokens")

        r_step = classify(RED_STEP_THRESHOLD, 10.0)
        self.assertEqual(r_step["status"], "RED_CRITICAL")
        self.assertTrue(r_step["should_warn"])
        self.assertFalse(r_step["should_block"])
        self.assertEqual(r_step["trigger"], "steps")

        r_both = classify(RED_STEP_THRESHOLD, RED_CONTEXT_TOKENS_K)
        self.assertEqual(r_both["status"], "RED_CRITICAL")
        self.assertTrue(r_both["should_warn"])
        self.assertFalse(r_both["should_block"])
        self.assertEqual(r_both["trigger"], "tokens")

    def test_07_watchdog_uses_unified_step_thresholds(self):
        """场景 g: AgentWatchdog 使用 RED_STEP_THRESHOLD 且不再残留 '80 步'"""
        watchdog_transcript = Path(self.tmp_dir.name) / "watchdog_transcript.jsonl"
        lines = [
            json.dumps({"type": "USER_INPUT", "content": f"step {i}"}, ensure_ascii=False)
            for i in range(RED_STEP_THRESHOLD + 5)
        ]
        watchdog_transcript.write_text("\n".join(lines) + "\n", encoding="utf-8")

        res = AgentWatchdog.audit_transcript(watchdog_transcript)
        criticals = [a for a in res["anomalies"] if a["type"] == "circuit_breaker_critical"]
        self.assertTrue(len(criticals) > 0, "Expected circuit_breaker_critical above RED_STEP_THRESHOLD")
        msg = criticals[0]["message"]
        self.assertNotIn("80 步", msg)
        self.assertIn(str(RED_STEP_THRESHOLD), msg)

    def test_08_full_transcript_size_and_thinking_plan_dedup(self):
        """场景 h: transcript.jsonl 达 1.15MB 触发 RED_CRITICAL（不再扫描 transcript_full.jsonl）；同时验证 thinking 剔除与 Plan 交接去重"""
        self.transcript_file.write_text("x" * 1_150_000, encoding="utf-8")

        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id)
        self.assertGreaterEqual(info["est_context_tokens_k"], RED_CONTEXT_TOKENS_K)
        self.assertEqual(info["status"], "RED_CRITICAL")
        self.assertTrue(info["should_warn"])
        self.assertFalse(info["should_block"])

        # 验证 thinking 剔除与 exit_plan_mode + SYSTEM_MESSAGE Plan 交接去重
        plan_text = "P" * 100_000
        dedup_lines = [
            json.dumps({"type": "USER_INPUT", "content": "start"}, ensure_ascii=False),
            json.dumps({
                "type": "PLANNER_RESPONSE",
                "thinking": "T" * 400_000,
                "content": "",
                "tool_calls": [{"name": "exit_plan_mode", "args": {"plan": plan_text}}],
            }, ensure_ascii=False),
            json.dumps({
                "type": "SYSTEM_MESSAGE",
                "content": f"Plan mode is off: this turn runs on the execution model.\n<plan>\n{plan_text}\n</plan>",
            }, ensure_ascii=False),
        ]
        self.transcript_file.write_text("\n".join(dedup_lines) + "\n", encoding="utf-8")
        dedup_info = prober.probe_session(self.conv_id)
        # 100KB ASCII plan -> ~25k Tokens；剔除 400KB thinking 并去重后应远低于 35k
        self.assertLess(dedup_info["est_context_tokens_k"], 35.0)

    def test_09_runtime_loop_breaker_and_closing_exemption(self):
        """场景 i: 同一用户轮次内连续 4 次相同调用或连续 4 次报错触发死循环熔断，且豁免只读与收尾操作"""
        # 1. 同一轮连续 3 次相同调用 -> 第 4 次被拦
        same_call = {"name": "run_command", "args": {"CommandLine": "npm run build"}}
        lines_loop = [
            json.dumps({"type": "USER_INPUT", "content": "build it"}),
            json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [same_call]}),
            json.dumps({"type": "GENERIC", "status": "DONE", "content": "ok 1"}),
            json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [same_call]}),
            json.dumps({"type": "GENERIC", "status": "DONE", "content": "ok 2"}),
            json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [same_call]}),
            json.dumps({"type": "GENERIC", "status": "DONE", "content": "ok 3"}),
        ]
        self.transcript_file.write_text("\n".join(lines_loop) + "\n", encoding="utf-8")
        res_4th = handle_pre_tool_use(
            {"conversationId": self.conv_id, "toolCall": same_call},
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res_4th.get("decision"), "deny")
        self.assertIn("死循环熔断", res_4th.get("reason", ""))

        # 插入新 USER_INPUT 后不再受上一轮历史计数影响
        lines_loop.append(json.dumps({"type": "USER_INPUT", "content": "next turn"}))
        self.transcript_file.write_text("\n".join(lines_loop) + "\n", encoding="utf-8")
        res_new_turn = handle_pre_tool_use(
            {"conversationId": self.conv_id, "toolCall": same_call},
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res_new_turn.get("decision"), "allow")

        # 2. 同一轮连续 4 次报错 -> 拦非收尾工具，放行 read_file / view_file / STATE.md / git push / gh run / gh pr
        lines_err = [
            json.dumps({"type": "USER_INPUT", "content": "fix bug"}),
            json.dumps({"type": "GENERIC", "status": "ERROR", "error": "boom 1"}),
            json.dumps({"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1\nfail 2"}),
            json.dumps({"type": "GENERIC", "status": "ERROR", "error": "boom 3"}),
            json.dumps({"type": "GENERIC", "status": "DONE", "content": "Command exited with code 2\nfail 4"}),
        ]
        self.transcript_file.write_text("\n".join(lines_err) + "\n", encoding="utf-8")

        res_blocked = handle_pre_tool_use(
            {"conversationId": self.conv_id, "toolCall": {"name": "run_command", "args": {"CommandLine": "npm run build"}}},
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res_blocked.get("decision"), "deny")
        self.assertIn("死循环熔断", res_blocked.get("reason", ""))

        exempt_calls = [
            {"name": "read_file", "args": {"Path": "C:/repo/src/app.py"}},
            {"name": "view_file", "args": {"AbsolutePath": "C:/repo/src/app.py"}},
            {"name": "edit_file", "args": {"Path": "C:/repo/STATE.md"}},
            {"name": "run_command", "args": {"CommandLine": "git push origin main"}},
            {"name": "run_command", "args": {"CommandLine": "gh run view 12345"}},
            {"name": "run_command", "args": {"CommandLine": "gh pr list"}},
        ]
        for tc in exempt_calls:
            res_ok = handle_pre_tool_use(
                {"conversationId": self.conv_id, "toolCall": tc},
                brain_dir=self.brain_dir,
            )
            self.assertEqual(res_ok.get("decision"), "allow", f"Expected exempt allow for {tc}")

    def test_10_post_invocation_injects_official_system_message_and_dedups_per_checkpoint(self):
        """场景 j: PostInvocation 注入官方 systemMessage+user_markdown，同压缩周期黄/红线各仅注入 1 次，CHECKPOINT 后重置"""
        from agy_builder.global_hook_engine import handle_post_invocation

        state_dir = Path(self.tmp_dir.name) / "budget_state"
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}

        # 1. 绿线会话不注入
        self._write_transcript(line_count=10, target_total_bytes=0)
        res_green = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(res_green, {"injectSteps": [], "terminationBehavior": ""})

        # 2. 跨黄线 (~160k Tokens): 第 1 次注入黄线，第 2 次同周期去重返回空
        self._write_transcript(line_count=30, target_total_bytes=640_000)
        res_y1 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(res_y1.get("terminationBehavior", ""), "")
        self.assertEqual(len(res_y1.get("injectSteps", [])), 1)
        y_msg = res_y1["injectSteps"][0]["systemMessage"]
        self.assertIn("黄线", y_msg["systemMessage"])
        self.assertIn("/compact", y_msg["systemMessage"])
        self.assertNotIn("metadata", y_msg)

        res_y2 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(res_y2.get("injectSteps"), [])

        # 3. 升级到红线 (~300k Tokens): 第 1 次注入红线，第 2 次及追加普通行后均去重不刷屏
        self._write_transcript(line_count=30, target_total_bytes=1_200_000)
        res_r1 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_r1.get("injectSteps", [])), 1)
        r_msg = res_r1["injectSteps"][0]["systemMessage"]
        self.assertIn("红线", r_msg["systemMessage"])
        self.assertIn("STATE.md", r_msg["systemMessage"])
        self.assertIn("/compact", r_msg["systemMessage"])
        self.assertNotIn("metadata", r_msg)

        res_r2 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(res_r2.get("injectSteps"), [])

        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "PLANNER_RESPONSE", "content": "extra normal step"}) + "\n")
        res_r3 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(res_r3.get("injectSteps"), [])

        # 4. 追加 CHECKPOINT 与少量新行 -> 恢复健康并重置去重状态
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "CHECKPOINT", "content": "compacted"}) + "\n")
            f.write(json.dumps({"type": "PLANNER_RESPONSE", "content": "fresh turn"}) + "\n")
        res_cp = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(res_cp.get("injectSteps"), [])

        # 5. 新 CHECKPOINT 后再次超黄线/红线 -> 能重新注入预警
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for _ in range(11):
                f.write(json.dumps({"type": "PLANNER_RESPONSE", "content": "x" * 60_000}) + "\n")
        res_y_again = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_y_again.get("injectSteps", [])), 1)
        self.assertIn("黄线", res_y_again["injectSteps"][0]["systemMessage"]["systemMessage"])

        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for _ in range(5):
                f.write(json.dumps({"type": "PLANNER_RESPONSE", "content": "x" * 60_000}) + "\n")
        res_r_again = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_r_again.get("injectSteps", [])), 1)
        self.assertIn("红线", res_r_again["injectSteps"][0]["systemMessage"]["systemMessage"])

        # 6. 子代理环境豁免，不注入预警
        os.environ["AGY_SUBAGENT_ACTIVE"] = "1"
        try:
            with open(self.transcript_file, "a", encoding="utf-8") as f:
                f.write(json.dumps({"type": "CHECKPOINT", "content": "cp2"}) + "\n")
                for _ in range(25):
                    f.write(json.dumps({"type": "PLANNER_RESPONSE", "content": "x" * 60_000}) + "\n")
            res_sub = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
            self.assertEqual(res_sub.get("injectSteps"), [])
        finally:
            os.environ.pop("AGY_SUBAGENT_ACTIVE", None)

    def test_10b_legacy_budget_warn_state_without_version_resets_and_rewarns(self):
        """场景 j-2: 旧版无 state_version 的 budget_warn_state 自动解锁，补发 1 次红线预警并升级为 state_version=2"""
        from agy_builder.global_hook_engine import (
            BUDGET_WARN_STATE_VERSION,
            _safe_conv_key,
            handle_post_invocation,
        )

        state_dir = Path(self.tmp_dir.name) / "legacy_budget_state"
        state_dir.mkdir(parents=True, exist_ok=True)
        self._write_transcript(line_count=30, target_total_bytes=1_200_000)
        file_size = self.transcript_file.stat().st_size

        state_file = state_dir / f"{_safe_conv_key(self.conv_id, self.transcript_file)}.json"
        state_file.write_text(
            json.dumps({
                "checkpoint_sig": "cp:0:0",
                "warned_levels": ["YELLOW_WARNING", "RED_CRITICAL"],
                "warned_flags": ["cache_drop_warn"],
                "last_scan_offset": file_size,
            }),
            encoding="utf-8",
        )

        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}
        res_rewarn = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_rewarn.get("injectSteps", [])), 1)
        sys_msg = res_rewarn["injectSteps"][0]["systemMessage"]
        self.assertIn("红线", sys_msg["systemMessage"])
        self.assertNotIn("metadata", sys_msg)

        saved = json.loads(state_file.read_text(encoding="utf-8"))
        self.assertEqual(saved.get("state_version"), BUDGET_WARN_STATE_VERSION)

        res_dedup = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(res_dedup.get("injectSteps"), [])

    def test_11_post_invocation_via_shim_subprocess_end_to_end(self):
        """场景 k: 通过 agy_hook_shim.py post-invocation 子进程端到端验收高水位注入与损坏快照 Fail-Open"""
        import shutil
        import subprocess

        shim_src = PROJECT_ROOT / "agy_builder" / "agy_hook_shim.py"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_home = Path(tmp)
            rel_dir = tmp_home / ".gemini" / "antigravity" / "runtime" / "releases"
            good_rel = rel_dir / "test_good_v1"
            shutil.copytree(
                PROJECT_ROOT / "agy_builder",
                good_rel / "agy_builder",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            (rel_dir / "current.txt").write_text("test_good_v1", encoding="utf-8")

            self._write_transcript(line_count=30, target_total_bytes=1_200_000)
            payload = json.dumps({
                "conversationId": self.conv_id,
                "transcriptPath": str(self.transcript_file),
            })

            env = os.environ.copy()
            env["USERPROFILE"] = str(tmp_home)
            env["HOME"] = str(tmp_home)
            env.pop("AGY_SUBAGENT_ACTIVE", None)

            proc_ok = subprocess.run(
                [sys.executable, str(shim_src), "post-invocation"],
                input=payload,
                cwd=str(PROJECT_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
            out_ok = json.loads(proc_ok.stdout.strip())
            self.assertEqual(len(out_ok.get("injectSteps", [])), 1)
            sys_msg = out_ok["injectSteps"][0]["systemMessage"]
            self.assertIn("红线", sys_msg["systemMessage"])
            self.assertNotIn("metadata", sys_msg)

            # 第二次同周期调用应去重返回空
            proc_dup = subprocess.run(
                [sys.executable, str(shim_src), "post-invocation"],
                input=payload,
                cwd=str(PROJECT_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_dup.returncode, 0, msg=proc_dup.stderr)
            out_dup = json.loads(proc_dup.stdout.strip())
            self.assertEqual(out_dup.get("injectSteps"), [])

            # 损坏发布快照 Fail-Open
            bad_rel = rel_dir / "test_bad_v1" / "agy_builder"
            bad_rel.mkdir(parents=True, exist_ok=True)
            (bad_rel / "__init__.py").write_text("", encoding="utf-8")
            (bad_rel / "global_hook_engine.py").write_text("raise RuntimeError('broken post')\n", encoding="utf-8")
            (rel_dir / "current.txt").write_text("test_bad_v1", encoding="utf-8")

            proc_bad = subprocess.run(
                [sys.executable, str(shim_src), "post-invocation"],
                input=payload,
                cwd=str(PROJECT_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_bad.returncode, 0)
            out_bad = json.loads(proc_bad.stdout.strip())
            self.assertEqual(out_bad, {"injectSteps": [], "terminationBehavior": ""})
            fail_log = tmp_home / ".gemini" / "antigravity" / "logs" / "hook_failures.log"
            self.assertTrue(fail_log.is_file())
            self.assertIn("broken post", fail_log.read_text(encoding="utf-8"))

    def test_12_image_read_tiered_warn_and_block_with_quoted_paths(self):
        """场景 l: 主线程直读图片 1-2 张放行；>=4 张或 media_0.png >=3 次发 PostInvocation 软提醒；>=8 张 PreToolUse 仅拦看图"""
        from agy_builder.global_hook_engine import handle_post_invocation

        state_dir = Path(self.tmp_dir.name) / "budget_state_img"
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}

        def _img_step(path_val: str):
            return json.dumps({
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "read_file", "args": {"Path": path_val}}],
                "content": "",
            }, ensure_ascii=False)

        # 1. 仅读 2 张用户附图 -> PostInvocation 静默放行，PreToolUse 放行
        self.transcript_file.write_text(
            "\n".join([
                json.dumps({"type": "USER_INPUT", "content": "check shots"}),
                _img_step('"C:\\\\shots\\\\u1.png"'),
                _img_step('"C:\\\\shots\\\\u2.png"'),
            ]) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])
        self.assertEqual(
            handle_pre_tool_use(
                {"conversationId": self.conv_id, "toolCall": {"name": "read_file", "args": {"Path": '"C:\\\\shots\\\\u3.png"'}}},
                brain_dir=self.brain_dir,
            )["decision"],
            "allow",
        )

        # 2. 达到 4 张图片 (含 JSON 二次引号路径) -> PostInvocation 注入温和提醒且同周期去重
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(_img_step('"C:\\\\shots\\\\u3.png"') + "\n")
            f.write(_img_step('"C:\\\\shots\\\\u4.png"') + "\n")
        res_w1 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_w1["injectSteps"]), 1)
        self.assertIn("多模态节流提醒", res_w1["injectSteps"][0]["systemMessage"]["systemMessage"])
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

        # 3. 累计达 8 张 -> PreToolUse 仅拦截看图，放行源码读取、编辑与命令，且子代理环境豁免看图
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for idx in range(5, 9):
                f.write(_img_step(f'"C:\\\\shots\\\\u{idx}.png"') + "\n")

        res_block_img = handle_pre_tool_use(
            {"conversationId": self.conv_id, "toolCall": {"name": "read_file", "args": {"Path": '"C:\\\\shots\\\\u9.png"'}}},
            brain_dir=self.brain_dir,
        )
        self.assertEqual(res_block_img["decision"], "deny")
        self.assertIn("看图防爆熔断", res_block_img["reason"])

        for allowed_tc in [
            {"name": "read_file", "args": {"Path": "C:/repo/app.py"}},
            {"name": "edit_file", "args": {"Path": "C:/repo/app.py"}},
            {"name": "run_command", "args": {"CommandLine": "pytest -q"}},
        ]:
            res_ok = handle_pre_tool_use(
                {"conversationId": self.conv_id, "toolCall": allowed_tc},
                brain_dir=self.brain_dir,
            )
            self.assertEqual(res_ok["decision"], "allow", f"Expected non-image tool allow: {allowed_tc}")

        os.environ["AGY_SUBAGENT_ACTIVE"] = "1"
        try:
            res_sub_img = handle_pre_tool_use(
                {"conversationId": self.conv_id, "toolCall": {"name": "read_file", "args": {"Path": '"C:\\\\shots\\\\u9.png"'}}},
                brain_dir=self.brain_dir,
            )
            self.assertEqual(res_sub_img["decision"], "allow")
        finally:
            os.environ.pop("AGY_SUBAGENT_ACTIVE", None)

        # 4. CHECKPOINT 后重置，且连读 media_0.png 3 次也触发软提醒
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "CHECKPOINT", "content": "compacted"}) + "\n")
            for _ in range(3):
                f.write(_img_step('"C:\\\\brain\\\\steps\\\\29\\\\media_0.png"') + "\n")
        res_m0 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_m0["injectSteps"]), 1)
        self.assertIn("media_0.png", res_m0["injectSteps"][0]["systemMessage"]["systemMessage"])

    def test_13_heavy_high_model_consecutive_readonly_soft_warn(self):
        """场景 m: carbon-high / opus-*-high 连续 >=10 次纯只读触发 PostInvocation 降档提醒，遇编辑或切模型归零"""
        from agy_builder.global_hook_engine import handle_post_invocation

        state_dir = Path(self.tmp_dir.name) / "budget_state_ro"
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}

        def _ro_step(model_id: str, idx: int):
            return json.dumps({
                "type": "PLANNER_RESPONSE",
                "model": model_id,
                "tool_calls": [{"name": "read_file", "args": {"Path": f"C:/repo/f{idx}.py", "StartLine": 1, "EndLine": 50}}],
                "content": "",
            })

        # 1. carbon-high 连续 9 次只读 + 1 次 edit_file -> 归零不触发
        lines = [json.dumps({"type": "USER_INPUT", "content": "audit"})]
        for i in range(9):
            lines.append(_ro_step("gemini-4-carbon-high", i))
        lines.append(json.dumps({
            "type": "PLANNER_RESPONSE",
            "model": "gemini-4-carbon-high",
            "tool_calls": [{"name": "edit_file", "args": {"Path": "C:/repo/f0.py"}}],
            "content": "",
        }))
        self.transcript_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

        # 2. 切 neon-high 连续 12 次只读 -> 不触发 heavy-high 提醒
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for i in range(12):
                f.write(_ro_step("gemini-4-neon-high", i) + "\n")
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

        # 3. claude-opus-4-high 连续 10 次只读 -> 触发 1 次温和提醒且去重
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for i in range(10):
                f.write(_ro_step("claude-opus-4-high", i) + "\n")
        res_w1 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_w1["injectSteps"]), 1)
        self.assertIn("算力降档提醒", res_w1["injectSteps"][0]["systemMessage"]["systemMessage"])
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

    def test_14_unbounded_large_source_read_soft_warn(self):
        """场景 n: 无行号整读 >800 行源码触发 PostInvocation 温和提醒（不硬拦），带行号/小文件/非源码不误报，红线后不吞软提醒"""
        from agy_builder.global_hook_engine import handle_post_invocation

        state_dir = Path(self.tmp_dir.name) / "budget_state_src"
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}

        big_py = Path(self.tmp_dir.name) / "big_module.py"
        big_py.write_text("\n".join(f"x_{i} = {i}" for i in range(850)) + "\n", encoding="utf-8")
        small_py = Path(self.tmp_dir.name) / "small_module.py"
        small_py.write_text("\n".join(f"x_{i} = {i}" for i in range(200)) + "\n", encoding="utf-8")
        big_md = Path(self.tmp_dir.name) / "big_doc.md"
        big_md.write_text("\n".join(f"line {i}" for i in range(900)) + "\n", encoding="utf-8")

        # 1. 带 StartLine/EndLine 读大源码、整读小源码、整读大 .md -> 均不触发
        self.transcript_file.write_text(
            "\n".join([
                json.dumps({"type": "USER_INPUT", "content": "read files"}),
                json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "read_file", "args": {"Path": str(big_py), "StartLine": 1, "EndLine": 120}}]}),
                json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "read_file", "args": {"Path": str(small_py)}}]}),
                json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "read_file", "args": {"Path": str(big_md)}}]}),
            ]) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

        # 2. 先触发 RED_CRITICAL，再追加无行号整读 >800 行源码（基于 transcript Showing lines 输出路径）-> 红线短路不吞软提醒
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            for _ in range(15):
                f.write(json.dumps({"type": "PLANNER_RESPONSE", "content": "x" * 60_000}) + "\n")
        res_red = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_red["injectSteps"]), 1)
        self.assertIn("红线", res_red["injectSteps"][0]["systemMessage"]["systemMessage"])

        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "read_file", "args": {"Path": "C:/nonexistent/Engine.swift"}}],
                "content": "",
            }) + "\n")
            f.write(json.dumps({
                "type": "GENERIC",
                "content": "Showing lines 1-800 of 1250\n1: import Foundation",
            }) + "\n")

        res_src = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_src["injectSteps"]), 1)
        self.assertIn("源码精读提醒", res_src["injectSteps"][0]["systemMessage"]["systemMessage"])
        self.assertIn("Engine.swift", res_src["injectSteps"][0]["systemMessage"]["systemMessage"])
        # 同周期去重
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

    def test_17_incremental_delta_5mb_benchmark_and_exact_tool_count(self):
        """P1-1: 5MB/10,000 行轨迹下连续 10 次增量热路径 < 20ms/次，且日志字面量 CommandLine 不虚增 total_tool_calls"""
        import time as _time
        from agy_builder.global_hook_engine import detect_runtime_loop, handle_post_invocation

        state_dir = Path(self.tmp_dir.name) / "budget_state_bench"
        state_dir.mkdir(parents=True, exist_ok=True)
        # 构造 10,000 行 (~5MB) 模拟轨迹，内容中故意包含字面量 "CommandLine"
        sample_row = json.dumps({
            "type": "PLANNER_RESPONSE",
            "content": 'Checking "CommandLine" and "Path" and "AbsolutePath" in prose ' + ("A" * 380),
            "tool_calls": [{"name": "run_command", "args": {"CommandLine": "git status"}}],
        }, ensure_ascii=False)
        rows = [json.dumps({"type": "USER_INPUT", "content": "start bench"})]
        rows.extend([sample_row] * 9999)
        self.transcript_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
        self.assertGreater(self.transcript_file.stat().st_size, 4_000_000)

        # 验证精确 tool_calls 计数 (9999 次真实 tool_calls，不被正文字面量虚增)
        prober = SessionBudgetProber(brain_dir=self.brain_dir)
        info = prober.probe_session(self.conv_id, state_dir=state_dir)
        self.assertEqual(info["total_tool_calls"], 9999)

        # 预热一次 handle_post_invocation 建好增量游标
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}
        handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)

        # 连续 10 次追加小行并测量单次增量耗时
        elapsed_ms = []
        loop_ms = []
        for idx in range(10):
            with open(self.transcript_file, "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "type": "PLANNER_RESPONSE",
                    "content": f"step {idx}",
                    "tool_calls": [{"name": "read_file", "args": {"Path": f"f{idx}.py"}}],
                }) + "\n")
            t0 = _time.perf_counter()
            handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
            t1 = _time.perf_counter()
            detect_runtime_loop(self.transcript_file, "edit_file", {"Path": f"e{idx}.py"})
            t2 = _time.perf_counter()
            elapsed_ms.append((t2 - t0) * 1000.0)
            loop_ms.append((t2 - t1) * 1000.0)

        avg_ms = sum(elapsed_ms) / len(elapsed_ms)
        median_ms = sorted(elapsed_ms)[len(elapsed_ms) // 2]
        avg_loop_ms = sum(loop_ms) / len(loop_ms)
        self.assertLess(avg_loop_ms, 10.0, f"detect_runtime_loop 均耗时过高: {avg_loop_ms:.2f}ms")
        self.assertLess(median_ms, 60.0, f"5MB 增量热路径中位数耗时过高: {median_ms:.2f}ms ({elapsed_ms})")
        self.assertLess(avg_ms, 100.0, f"5MB 增量热路径均耗时过高: {avg_ms:.2f}ms ({elapsed_ms})")

    def test_18_mid_session_readonly_expansion_web_offload_warn(self):
        """SPEC-39: 中途多轮膨胀成跨文件大排查时经 PostInvocation 注入 1 次外脑分流提醒，零缓存污染且绝不硬拦"""
        from agy_builder.global_hook_engine import handle_post_invocation, handle_pre_tool_use

        state_dir = Path(self.tmp_dir.name) / "budget_state_mid_offload"
        payload = {"conversationId": self.conv_id, "transcriptPath": str(self.transcript_file)}

        def _ro(path_val: str):
            return json.dumps({
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-neon-medium",
                "tool_calls": [{"name": "read_file", "args": {"Path": path_val, "StartLine": 1, "EndLine": 80}}],
                "content": "",
            })

        def _wr(path_val: str):
            return json.dumps({
                "type": "PLANNER_RESPONSE",
                "model": "gemini-4-neon-medium",
                "tool_calls": [{"name": "edit_file", "args": {"Path": path_val}}],
                "content": "",
            })

        # 1. 首轮少量只读 -> 静默不触发
        lines = [
            json.dumps({"type": "USER_INPUT", "content": "帮我看下 login.py 报错"}),
            _ro("C:/repo/login.py"),
            _ro("C:/repo/auth.py"),
        ]
        self.transcript_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

        # 2. 第 2 轮膨胀成跨 5 个文件累计 >=12 次只读且 0 写入 -> 注入 1 次中途外脑分流提醒并同周期去重
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "USER_INPUT", "content": "顺便把关联的几个模块都查一遍"}) + "\n")
            for idx in range(10):
                f.write(_ro(f"C:/repo/mod_{idx % 5}.py") + "\n")

        res1 = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res1["injectSteps"]), 1)
        msg1 = res1["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("中途外脑分流提醒", msg1)
        self.assertIn("接外脑球", msg1)
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

        # 绝不触发 PreToolUse deny
        pre_res = handle_pre_tool_use(
            {
                "conversationId": self.conv_id,
                "transcriptPath": str(self.transcript_file),
                "toolName": "read_file",
                "toolArgs": {"Path": "C:/repo/mod_0.py", "StartLine": 1, "EndLine": 50},
            },
            brain_dir=self.brain_dir,
        )
        self.assertEqual(pre_res["decision"], "allow")

        # 3. CHECKPOINT 后若处于正常高频写代码（writes=2），即使只读 >=12 次也不误报
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "CHECKPOINT", "content": "compacted"}) + "\n")
            f.write(json.dumps({"type": "USER_INPUT", "content": "u1"}) + "\n")
            f.write(_wr("C:/repo/a.py") + "\n")
            f.write(_wr("C:/repo/b.py") + "\n")
            f.write(json.dumps({"type": "USER_INPUT", "content": "u2"}) + "\n")
            for idx in range(12):
                f.write(_ro(f"C:/repo/w_{idx % 6}.py") + "\n")
        self.assertEqual(handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)["injectSteps"], [])

        # 4. CHECKPOINT 后单轮零写入连续深挖 >=15 次只读跨 >=6 文件 -> 触发兜底外脑分流提醒
        with open(self.transcript_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "CHECKPOINT", "content": "compacted2"}) + "\n")
            f.write(json.dumps({"type": "USER_INPUT", "content": "单轮深挖"}) + "\n")
            for idx in range(15):
                f.write(_ro(f"C:/repo/deep_{idx % 6}.py") + "\n")
        res_deep = handle_post_invocation(payload, brain_dir=self.brain_dir, state_dir=state_dir)
        self.assertEqual(len(res_deep["injectSteps"]), 1)
        self.assertIn("中途外脑分流提醒", res_deep["injectSteps"][0]["systemMessage"]["systemMessage"])


if __name__ == "__main__":    unittest.main()
