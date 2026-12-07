# -*- coding: utf-8 -*-
"""
SPEC-32: Gemini 4 × Gemini 3.8 额度保护与自适应难度升舱 (RouteLLM + FrugalGPT) 门禁测试套件
遵循“验证测试再实施（先红后绿）”铁律：
1. 验证常规编码/测试任务默认开启 quota_guard，降级至 Gemini 3.8 (pro/flash) 池防止偷跑 Gemini 4 额度；
2. 验证对标 RouteLLM 的高难/高熵特征自动识别：遇到并发死锁、底层重写、高熵重铸等任务，自动让子代理直通 Model="inherit" (Gemini 4)；
3. 验证对标 FrugalGPT 的失败阶梯升舱 (Cascade Escalation)：当 3.8 轻量池首次尝试失败 (retry_count >= 1) 时，自动将子代理升舱为 Model="inherit" (Gemini 4)；
4. 验证 ModelOrchestrator 具备 Gemini 4 (刀刃决策) + Gemini 3.8 (高频执行) 双轨额度精算与任务拆解能力。
"""
import unittest
from agy_builder.subagent_manager import (
    SubagentManager,
    StepClassifier,
    classify_and_dispatch_gate,
    is_high_complexity_requiring_flagship,
)
from agy_builder.model_orchestrator import ModelOrchestrator, ModelType


class TestGemini4QuotaGuard(unittest.TestCase):
    """Gemini 4 稀缺额度保护、高难特征自动识别与失败阶梯升舱测试"""

    def test_subagent_invoke_template_blocks_inherit_by_default(self):
        """验证常规任务默认降级至 pro/flash，保护主窗口 Gemini 4 额度"""
        mgr = SubagentManager(".")
        coder_payload = mgr.get_invoke_template("fullstack-coder", "实现常规接口模块并跑通 pytest")
        self.assertNotEqual(
            coder_payload["Model"],
            "inherit",
            "常规任务在 quota_guard=True 下严禁使用 inherit 透传消耗主窗口 Gemini 4 额度！"
        )
        self.assertIn(coder_payload["Model"], ("flash", "pro"))

        # 显式指定 quota_guard=False 时允许恢复 inherit
        legacy_payload = mgr.get_invoke_template(
            "fullstack-coder", "实现常规接口模块", quota_guard=False
        )
        self.assertEqual(legacy_payload["Model"], "inherit")

    def test_routellm_high_complexity_auto_recognition_to_gemini4(self):
        """验证对标 RouteLLM 的复杂度自动识别：遇到真正需要 Gemini 4 的硬骨头，子代理自动直通 inherit"""
        mgr = SubagentManager(".")
        # 场景 1: 复杂并发死锁与状态机死锁排查重写
        hard_payload = mgr.get_invoke_template(
            "fullstack-coder", "排查跨模块并发竞争与状态机死锁，完成核心算法攻坚"
        )
        self.assertEqual(
            hard_payload["Model"],
            "inherit",
            "命中高难特征（并发竞争/状态机死锁/核心算法攻坚）时，子代理必须自动识别并直通 Gemini 4 (inherit)！"
        )

        # 场景 2: classify_and_dispatch_gate 自动识别高风险底层重写并升舱
        gate_hard = classify_and_dispatch_gate(
            "执行编译器 AST 核心算法攻坚与底层重写", is_high_risk=True
        )
        self.assertTrue(gate_hard["should_dispatch"])
        self.assertEqual(gate_hard["model_tier"], "inherit")
        self.assertTrue(gate_hard["flagship_escalated"])
        self.assertIn("ROUTELLM_HIGH_COMPLEXITY", gate_hard["rationale"])

    def test_frugalgpt_failure_cascade_escalation_to_gemini4(self):
        """验证对标 FrugalGPT 的先轻后重失败升舱：当 3.8 池失败重试 (retry_count >= 1) 时自动升舱 Gemini 4"""
        mgr = SubagentManager(".")
        # 第 0 次尝试（常规任务）：走 3.8 池 (pro)
        first_try = mgr.get_invoke_template(
            "fullstack-coder", "修复边界测试用例并实现接口", retry_count=0
        )
        self.assertEqual(first_try["Model"], "pro")

        # 第 1 次重试（3.8 没跑好）：自动阶梯升舱至 Gemini 4 (inherit)
        escalated_try = mgr.get_invoke_template(
            "fullstack-coder", "修复边界测试用例并实现接口", retry_count=1
        )
        self.assertEqual(
            escalated_try["Model"],
            "inherit",
            "当 3.8 子代理首次未跑好 (retry_count=1) 时，必须自动升舱为 Gemini 4 (inherit)！"
        )

        needs_g4, reason = is_high_complexity_requiring_flagship("常规修复", retry_count=1)
        self.assertTrue(needs_g4)
        self.assertIn("FRUGALGPT_CASCADE_ESCALATION", reason)

    def test_classify_and_dispatch_gate_quota_guard(self):
        """验证三维分流漏斗在常规重构任务下默认锁定在 flash/pro 池"""
        res_code = classify_and_dispatch_gate("重构并实现接口代码，随后运行冒烟测试", context_files_count=4)
        self.assertTrue(res_code["should_dispatch"])
        self.assertNotEqual(
            res_code["model_tier"],
            "inherit",
            "常规分流默认不得返回 inherit，必须显式锁定 flash/pro 以保护主窗口 Gemini 4 额度"
        )
        self.assertTrue(res_code.get("quota_guard_active", False))
        self.assertFalse(res_code.get("flagship_escalated", True))

    def test_step_classifier_quota_guard(self):
        """验证 StepClassifier 默认将高频重度工序映射至非 inherit 模型层"""
        step_res = StepClassifier.classify_step("阶段四", "编写核心业务代码并终端排错")
        self.assertEqual(step_res["execution_mode"], "MUST_SUBAGENT")
        self.assertIn(step_res["model_tier"], ("flash", "pro"))
        self.assertNotEqual(step_res["model_tier"], "inherit")

    def test_model_orchestrator_gemini4_38_quota_plan(self):
        """验证 ModelOrchestrator 支持 Gemini 4 (刀刃期) 与 Gemini 3.8 (巡航期) 额度联动规划"""
        self.assertTrue(hasattr(ModelType, "GEMINI_4"), "ModelType 必须包含 GEMINI_4 定义")
        self.assertTrue(
            hasattr(ModelType, "GEMINI_4_38_HYBRID"),
            "ModelType 必须包含 GEMINI_4_38_HYBRID 双轨联动定义"
        )

        orch = ModelOrchestrator()
        plan = orch.plan_quota_saving_workflow("从零构建一个短剧剧本连续切片与断章卡点自动化工具")
        self.assertEqual(plan["strategy"], ModelType.GEMINI_4_38_HYBRID)
        self.assertGreaterEqual(plan["estimated_g4_quota_saved_pct"], 75.0)
        self.assertEqual(plan["subagent_model_policy"], "LOCK_FLASH_OR_PRO_NO_INHERIT")
        self.assertTrue(len(plan["g4_blade_phases"]) >= 1)
        self.assertTrue(len(plan["g38_cruising_phases"]) >= 2)

    def test_always_on_gemini_rules_contain_adaptive_model_routing(self):
        """验证母港活跃 GEMINI.md 与子代理规则生成器已烧录自适应能力档位与分级机制"""
        from pathlib import Path
        root_gemini = Path(__file__).resolve().parent.parent / ".agents" / "rules" / "GEMINI.md"
        content = root_gemini.read_text(encoding="utf-8")
        self.assertIn("Model=\"flash\"", content)
        self.assertIn("Model=\"pro\"", content)
        self.assertIn("Model=\"inherit\"", content)
        self.assertIn("自适应能力档位分级", content)

        generated_rule = SubagentManager.generate_subagent_runtime_rule("DemoApp", domain="software")
        self.assertIn("RouteLLM", generated_rule)
        self.assertIn("FrugalGPT", generated_rule)

    def test_closure_plan_substrate_resolution_and_fleet_compaction(self):
        """验证收官计划：SubstratePaths 桌面优先解析与 StateManager.compact_fleet 批量热冷归档"""
        import tempfile
        from pathlib import Path
        from agy_builder.substrate_paths import SubstratePaths
        from agy_builder.state_manager import StateManager

        sp = SubstratePaths()
        resolved_nc = sp.resolve_app("NovelCraftAI")
        self.assertEqual(resolved_nc.parent.name.lower(), "desktop")

        with tempfile.TemporaryDirectory() as tmpdir:
            fleet_root = Path(tmpdir)
            app_dir = fleet_root / "MockApp"
            app_dir.mkdir(parents=True, exist_ok=True)
            state_md = app_dir / "STATE.md"
            milestones = "\n".join([f"- [x] **M{i}**：历史交付里程碑 {i}" for i in range(1, 7)])
            state_md.write_text(
                f"# 📌 项目状态快照\n\n## 📋 任务推进与交付看板\n### ✅ 已达成里程碑\n{milestones}\n\n### ⏳ 待办任务清单\n- [ ] 待办 A\n",
                encoding="utf-8",
            )
            res = StateManager.compact_fleet(fleet_dir=fleet_root, keep=2, dry_run=False)
            self.assertTrue(res["success"])
            self.assertEqual(res["total_compacted"], 1)
            self.assertEqual(res["apps"][0]["archived_count"], 4)
            self.assertTrue((app_dir / "CHANGELOG.md").exists())


if __name__ == "__main__":
    unittest.main()
