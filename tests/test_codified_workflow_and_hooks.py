"""
Unit tests for Codified Workflow and Hooks (代码化固定流程与 Lifecycle Hooks 装甲)
践行 SPEC-32 省额度准则与先红后绿 TDD 铁律:
① PreToolUse 拦截器 matcher 必须完整覆盖 run_command, schedule, view_file, invoke_subagent;
② PreToolUse 针对 invoke_subagent 实施 SPEC-32 额度硬阻断 (未证成常规任务严禁透传 Model='inherit');
③ Gatekeeper.boot_workflow 代码化开局宏 (preflight + briefing + title_calibration 一步完成);
④ Gatekeeper.close_workflow 代码化收官宏 (verify + compact_state + snapshot + archive_session 原子收敛).
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.global_hook_engine import (
    handle_pre_tool_use,
    generate_global_hooks_config,
)
from agy_builder.gatekeeper import AGYGatekeeper


class TestCodifiedWorkflowAndHooks(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp_dir.name)
        if "AGY_SUBAGENT_ACTIVE" in os.environ:
            del os.environ["AGY_SUBAGENT_ACTIVE"]

    def tearDown(self):
        self.tmp_dir.cleanup()
        if "AGY_SUBAGENT_ACTIVE" in os.environ:
            del os.environ["AGY_SUBAGENT_ACTIVE"]

    def test_01_hooks_config_matcher_covers_critical_tools(self):
        """测试 1: generate_global_hooks_config matcher 必须覆盖四大关键工具"""
        cfg = generate_global_hooks_config()
        pre_tool = cfg["agy-global-circuit-breaker"]["PreToolUse"]
        matcher = pre_tool[0]["matcher"]
        for tool in ["run_command", "schedule", "view_file", "invoke_subagent"]:
            self.assertIn(tool, matcher, f"matcher 应包含关键工具: {tool}")

    def test_02_pre_tool_use_allows_inherit_subagent_contract(self):
        """测试 2: invoke_subagent 遵循工具原生契约，默认与显式 inherit 均放行 allow"""
        # 1. 常规任务且 Model="inherit" -> allow
        payload_inherit = {
            "toolName": "invoke_subagent",
            "toolArgs": {
                "TypeName": "self",
                "Role": "Coder",
                "Prompt": "常规修改配置文件并运行测试",
                "Model": "inherit"
            }
        }
        res_inherit = handle_pre_tool_use(payload_inherit)
        self.assertEqual(res_inherit.get("decision"), "allow")

        # 2. 未传 Model（默认等效 inherit）-> allow
        payload_no_model = {
            "toolName": "invoke_subagent",
            "toolArgs": {
                "TypeName": "self",
                "Role": "Coder",
                "Prompt": "常规修改配置文件并运行测试"
            }
        }
        res_no_model = handle_pre_tool_use(payload_no_model)
        self.assertEqual(res_no_model.get("decision"), "allow")

        # 3. 指定 Model="flash" 或 Model="pro" -> allow
        for model in ["flash", "pro"]:
            payload_allowed = {
                "toolName": "invoke_subagent",
                "toolArgs": {
                    "TypeName": "self",
                    "Role": "Coder",
                    "Prompt": "常规修改配置文件并运行测试",
                    "Model": model
                }
            }
            res_allowed = handle_pre_tool_use(payload_allowed)
            self.assertEqual(res_allowed.get("decision"), "allow", f"Model={model} 应被允许")

        # 4. 高难特征 Prompt 且 Model="inherit" -> allow (RouteLLM 直通)
        payload_high_diff = {
            "toolName": "invoke_subagent",
            "toolArgs": {
                "TypeName": "self",
                "Role": "Coder",
                "Prompt": "排查跨模块并发死锁并重写 AST 编译器核心架构",
                "Model": "inherit"
            }
        }
        res_high_diff = handle_pre_tool_use(payload_high_diff)
        self.assertEqual(res_high_diff.get("decision"), "allow")

    def test_03_gatekeeper_boot_workflow_codified_macro(self):
        """测试 3: gatekeeper.boot_workflow 代码化开局宏，一次性返回 preflight、briefing、title_calibration"""
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`沙箱宏测试`\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`验证代码化开局宏`\n\n"
            "## 📋 任务推进与交付看板\n\n"
            "### ✅ 已达成里程碑\n"
            "- [x] 模块基础构建\n\n"
            "### ⏳ 待办任务清单\n"
            "- [ ] 运行开局宏验证\n\n"
            "## 🧪 最近一次自动化门禁状态\n"
            "- **门禁评级**：🟢 [VERIFIED PASS] 通过 1 个用例\n",
            encoding="utf-8"
        )
        gk = AGYGatekeeper(workspace_dir=str(self.workspace))
        res = gk.boot_workflow(target=str(self.workspace), title="代码化开局宏测试")
        self.assertIsInstance(res, dict)
        self.assertIn("preflight", res)
        self.assertIn("briefing", res)
        self.assertIn("title_calibration", res)
        self.assertIn("🎯", res["briefing"])

    def test_04_gatekeeper_close_workflow_codified_macro(self):
        """测试 4: gatekeeper.close_workflow 代码化收官宏，原子完成测试、瘦身、快照与会话归档"""
        # 1. 准备沙箱工程 STATE.md (含 6 条里程碑)
        milestones_text = "\n".join([f"- [x] 里程碑第 {i} 项功能交付" for i in range(1, 7)])
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`沙箱收官测试`\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`验证代码化收官宏`\n\n"
            "## 📋 任务推进与交付看板\n\n"
            "### ✅ 已达成里程碑\n"
            f"{milestones_text}\n\n"
            "### ⏳ 待办任务清单\n"
            "- [ ] 全部任务已收尾\n\n"
            "## 🧪 最近一次自动化门禁状态\n"
            "- **门禁评级**：🟢 [VERIFIED PASS] 通过 1 个用例\n",
            encoding="utf-8"
        )
        # 2. 准备可通过的 tests/test_smoke.py
        tests_dir = self.workspace / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        smoke_file = tests_dir / "test_smoke.py"
        smoke_file.write_text(
            "def test_smoke():\n"
            "    assert True\n",
            encoding="utf-8"
        )

        gk = AGYGatekeeper(workspace_dir=str(self.workspace))
        res = gk.close_workflow(target=str(self.workspace), summary="代码化收官宏测试", keep_recent=2)

        self.assertIsInstance(res, dict)
        self.assertTrue(res.get("verify_passed"))
        self.assertEqual(res.get("state_compacted", {}).get("archived_count"), 4)
        self.assertTrue((self.workspace / "CHANGELOG.md").exists())
        self.assertTrue(bool(res.get("snapshot_id")))
        self.assertTrue((self.workspace / "SESSION_HISTORY.md").exists())


if __name__ == "__main__":
    unittest.main()
