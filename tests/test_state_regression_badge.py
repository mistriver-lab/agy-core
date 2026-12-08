"""
tests/test_state_regression_badge.py
测试 STATE.md 自动化回归徽章去手写化与门禁联动

验证场景：
1. 真实测试统计数据（通过、失败、跳过、耗时、时间戳）成功注入 STATE.md 标记块；
2. 连续多次执行时，标记块原地幂等替换，不发生重复冗余；
3. 测试失败时徽章准确呈现 🔴 [VERIFIED FAILED]，且命令行退出码非 0；
4. 测试全部通过时徽章准确呈现 🟢 [VERIFIED PASS]，命令行退出码为 0。
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import subprocess

import pytest
pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.gatekeeper import AGYGatekeeper, main as gatekeeper_main


class TestStateRegressionBadge(unittest.TestCase):
    def setUp(self):
        self.gk = AGYGatekeeper()

    def test_update_state_regression_badge_pass(self):
        """测试满绿测试结果成功写入并替换标记块"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_state = Path(tmp_dir) / "STATE.md"
            initial_content = """# 项目状态
## 📋 任务推进与交付看板
- [x] 全域自动化回归验证已接入动态门禁看板（实时统计见下方 <!-- AGY:REGRESSION:START --> 标记块）

## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)
<!-- AGY:REGRESSION:START -->
> ⚪ **[VERIFIED PENDING]** 等待执行
<!-- AGY:REGRESSION:END -->
- **会话状态**：🟢 ACTIVE
"""
            fake_state.write_text(initial_content, encoding="utf-8")

            stats = {
                "success": True,
                "passed_count": 578,
                "failed_count": 0,
                "skipped_count": 1,
                "elapsed_ms": 12345.6,
                "timestamp": "2026-10-26 16:00:00"
            }

            ok = self.gk.update_state_regression_badge(stats, state_path=fake_state)
            self.assertTrue(ok)

            updated = fake_state.read_text(encoding="utf-8")
            self.assertIn("<!-- AGY:REGRESSION:START -->", updated)
            self.assertIn("<!-- AGY:REGRESSION:END -->", updated)
            # 仅统计独占一行的真实标记；正文行内引用的标记字面量必须原样保留
            self.assertEqual(updated.splitlines().count("<!-- AGY:REGRESSION:START -->"), 1)
            self.assertIn("实时统计见下方 <!-- AGY:REGRESSION:START --> 标记块", updated)
            self.assertIn("🟢 **[VERIFIED PASS]**", updated)
            self.assertIn("578 passed, 0 failed, 1 skipped", updated)
            self.assertIn("12.35s", updated)
            self.assertIn("2026-10-26 16:00:00", updated)

    def test_update_state_regression_badge_fail(self):
        """测试失败测试结果准确写入红牌报警"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_state = Path(tmp_dir) / "STATE.md"
            fake_state.write_text("## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)\n", encoding="utf-8")

            stats = {
                "success": False,
                "passed_count": 572,
                "failed_count": 5,
                "skipped_count": 1,
                "elapsed_ms": 8200.0,
                "timestamp": "2026-10-26 16:05:00"
            }

            ok = self.gk.update_state_regression_badge(stats, state_path=fake_state)
            self.assertTrue(ok)

            updated = fake_state.read_text(encoding="utf-8")
            self.assertIn("🔴 **[VERIFIED FAILED]**", updated)
            self.assertIn("572 passed, 5 failed, 1 skipped", updated)
            self.assertIn("8.2s", updated)

    def test_idempotent_multiple_updates(self):
        """测试多次更新时原地幂等替换，不发生标记块膨胀"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_state = Path(tmp_dir) / "STATE.md"
            fake_state.write_text("# STATE\n## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)\n", encoding="utf-8")

            for i in range(3):
                stats = {
                    "success": True,
                    "passed_count": 100 + i,
                    "failed_count": 0,
                    "skipped_count": 0,
                    "elapsed_ms": 1000.0 * (i + 1),
                    "timestamp": f"2026-10-26 16:0{i}:00"
                }
                self.gk.update_state_regression_badge(stats, state_path=fake_state)

            content = fake_state.read_text(encoding="utf-8")
            self.assertEqual(content.count("<!-- AGY:REGRESSION:START -->"), 1)
            self.assertEqual(content.count("<!-- AGY:REGRESSION:END -->"), 1)
            self.assertIn("102 passed", content)

    @patch("subprocess.run")
    def test_cli_verify_with_update_state_success(self, mock_subproc):
        """测试 verify CLI --update-state 满绿通过并返回退出码 0"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_state = Path(tmp_dir) / "STATE.md"
            fake_state.write_text("# STATE\n## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)\n", encoding="utf-8")

            mock_res = MagicMock()
            mock_res.returncode = 0
            mock_res.stdout = "================ 50 passed in 2.50s ================\n"
            mock_res.stderr = ""
            mock_subproc.return_value = mock_res

            code = gatekeeper_main(["verify", "--update-state", "--state-file", str(fake_state)])
            self.assertEqual(code, 0)

            content = fake_state.read_text(encoding="utf-8")
            self.assertIn("🟢 **[VERIFIED PASS]**", content)
            self.assertIn("50 passed", content)

    @patch("subprocess.run")
    def test_cli_verify_with_update_state_failure_returns_nonzero(self, mock_subproc):
        """测试 verify CLI --update-state 测试失败时退出码非 0，且标记块写入红牌"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_state = Path(tmp_dir) / "STATE.md"
            fake_state.write_text("# STATE\n## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)\n", encoding="utf-8")

            mock_res = MagicMock()
            mock_res.returncode = 1
            mock_res.stdout = "================ 48 passed, 2 failed in 3.10s ================\n"
            mock_res.stderr = "FAILED test_something.py"
            mock_subproc.return_value = mock_res

            code = gatekeeper_main(["verify", "--update-state", "--state-file", str(fake_state)])
            self.assertNotEqual(code, 0, "测试失败时 gatekeeper verify 必须返回非 0 退出码")

            content = fake_state.read_text(encoding="utf-8")
            self.assertIn("🔴 **[VERIFIED FAILED]**", content)
            self.assertIn("48 passed, 2 failed", content)


if __name__ == "__main__":
    unittest.main()


class TestStateBadgeMarkerSafety(unittest.TestCase):
    """回归：正文行内引用标记字面量时，不得吞掉其与真实标记块之间的内容"""

    def test_inline_marker_mention_does_not_swallow_content(self):
        import tempfile
        gk = AGYGatekeeper()
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_state = Path(tmp_dir) / "STATE.md"
            fake_state.write_text(
                "- [x] 见下方 <!-- AGY:REGRESSION:START --> 标记块\n"
                "- [x] 必须保留的里程碑\n"
                "## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)\n"
                "<!-- AGY:REGRESSION:START -->\n"
                "> 旧徽章\n"
                "<!-- AGY:REGRESSION:END -->\n"
                "- 尾部内容\n",
                encoding="utf-8",
            )
            ok = gk.update_state_regression_badge(
                {"success": True, "passed_count": 3, "failed_count": 0, "skipped_count": 0, "elapsed_ms": 10.0},
                state_path=fake_state,
            )
            self.assertTrue(ok)
            out = fake_state.read_text(encoding="utf-8")
            self.assertIn("必须保留的里程碑", out)
            self.assertIn("见下方 <!-- AGY:REGRESSION:START --> 标记块", out)
            self.assertIn("尾部内容", out)
            self.assertNotIn("旧徽章", out)
            self.assertIn("3 passed", out)

    def test_execution_error_is_truncated_not_full_cmdline(self):
        import tempfile
        gk = AGYGatekeeper()
        long_err = "Command '[" + ", ".join(f"'tests/t{i}.py'" for i in range(200)) + "]' timed out after 900 seconds"
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_state = Path(tmp_dir) / "STATE.md"
            fake_state.write_text("<!-- AGY:REGRESSION:START -->\nx\n<!-- AGY:REGRESSION:END -->\n", encoding="utf-8")
            gk.update_state_regression_badge(
                {"success": False, "returncode": -1, "passed_count": 0, "failed_count": 1,
                 "skipped_count": 0, "elapsed_ms": 900000.0, "stderr": long_err},
                state_path=fake_state,
            )
            out = fake_state.read_text(encoding="utf-8")
            self.assertIn("VERIFIED FAILED", out)
            self.assertIn("timed out after 900 seconds", out)
            self.assertNotIn("t150.py", out)
            self.assertLess(len(out), 600)
