"""
Antigravity 2.0 Project Builder - Subagent Swarm Verification Tests
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.subagent_manager import SubagentManager, DEFAULT_SUBAGENTS, DOMAIN_SWARMS, StepClassifier, SubagentExecutionGate
from agy_builder.log_analyzer import LogAnalyzer

class TestSubagentSwarm(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_subagents_test_")

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_subagents_generation_and_roles(self):
        config = ProjectBuildConfig(
            project_name="swarm-app",
            output_dir=self.test_dir,
            template_id="fullstack-web"
        )
        generator = AntigravityProjectGenerator(config)
        gen_res = generator.generate()
        proj_path = Path(gen_res["project_path"])

        # 验证通用子代理角色全部生成
        subagents_dir = proj_path / ".agents" / "subagents"
        self.assertTrue(subagents_dir.exists())

        mgr = SubagentManager(str(proj_path))
        active_subagents = mgr.list_active_subagents()
        self.assertGreaterEqual(len(active_subagents), 5)

        roles_dict = {s["name"]: s for s in active_subagents}
        self.assertEqual(roles_dict["system-architect"]["model"], "pro")
        self.assertEqual(roles_dict["github-and-code-researcher"]["model"], "flash")
        self.assertFalse(roles_dict["github-and-code-researcher"]["enable_write_tools"])
        self.assertTrue(roles_dict["fullstack-coder"]["enable_write_tools"])

    def test_creative_domain_swarm_generation(self):
        proj_path = Path(self.test_dir) / "novel-app"
        proj_path.mkdir(parents=True, exist_ok=True)
        mgr = SubagentManager(str(proj_path))
        created = mgr.export_subagent_profiles(domain="creative")
        self.assertGreaterEqual(len(created), 5)

        subagents = mgr.list_active_subagents()
        names = {s["name"] for s in subagents}
        self.assertIn("creative-writer", names)
        self.assertIn("gold-gatekeeper-auditor", names)

    def test_subagent_runtime_rule_firewall(self):
        rule_software = SubagentManager.generate_subagent_runtime_rule("TestApp", domain="software")
        self.assertIn("invoke_subagent", rule_software)
        self.assertIn("Subagent Execution Firewall", rule_software)

        rule_creative = SubagentManager.generate_subagent_runtime_rule("NovelApp", domain="creative")
        self.assertIn("invoke_subagent", rule_creative)
        self.assertIn("阶段四：独立盲审", rule_creative)
        self.assertIn("阶段二：前置自检", rule_creative)

    def test_log_analyzer_detects_subagent_bypass(self):
        proj_path = Path(self.test_dir) / "monologue-app"
        proj_path.mkdir(parents=True, exist_ok=True)
        (proj_path / ".agents" / "rules").mkdir(parents=True, exist_ok=True)
        (proj_path / ".agents" / "rules" / "GEMINI.md").write_text("---\ntrigger: always_on\n---", encoding="utf-8")
        
        # 模拟主线程自导自演日志 (含 [PASS] 审查但未调用 invoke_subagent)
        fake_log = "User: 审查 410\nAI: [PASS] 审查结论一切合格，原著无违规。" * 100
        (proj_path / "app.log").write_text(fake_log, encoding="utf-8")

        analyzer = LogAnalyzer(str(proj_path))
        report = analyzer.analyze()
        issue_titles = [i["title"] for i in report["issues"]]
        self.assertIn("检测到子代理调用旁路（主线程自导自演）", issue_titles)
        self.assertIn("检测到伪造审查（口头脑补评审）", issue_titles)

    def test_step_classifier_accuracy(self):
        # 验证高噪检索分类
        res = StepClassifier.classify_step("开源深度演进考古", "调研开源项目架构与历史血泪坑")
        self.assertEqual(res["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res["role"], "researcher")
        self.assertEqual(res["model_tier"], "flash")

        # 验证质量审查分类
        res = StepClassifier.classify_step("代码安全与边界测试", "对全工程执行异常边界盲审")
        self.assertEqual(res["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res["role"], "qa_reviewer")

        # 验证顶层规划与单步执行
        res_arch = StepClassifier.classify_step("系统架构方案", "拟定分层与契约设计")
        self.assertEqual(res_arch["execution_mode"], "MAIN_AGENT")

        res_patch = StepClassifier.classify_step("依赖配置", "安装环境依赖并微调脚本")
        self.assertEqual(res_patch["execution_mode"], "MAIN_AGENT")

    def test_execution_gate_interception(self):
        step_req = StepClassifier.classify_step("代码安全盲审", "独立审查")
        
        # 1. 虚标拦截 (只有 define 没有 invoke)
        tools_fake = ["define_subagent", "write_to_file"]
        audit_fake = SubagentExecutionGate.validate_execution(step_req, tools_fake)
        self.assertFalse(audit_fake["passed"])
        self.assertEqual(audit_fake["violation"], "FAKE_DEFINITION_BYPASS")

        # 2. 口头脑补拦截 (完全没有 invoke)
        tools_monologue = ["view_file", "write_to_file"]
        audit_monologue = SubagentExecutionGate.validate_execution(step_req, tools_monologue)
        self.assertFalse(audit_monologue["passed"])
        self.assertEqual(audit_monologue["violation"], "MONOLOGUE_BYPASS")

        # 3. 合规通过
        tools_ok = ["invoke_subagent", "manage_task"]
        audit_ok = SubagentExecutionGate.validate_execution(step_req, tools_ok)
        self.assertTrue(audit_ok["passed"])

    def test_runtime_definitions_and_invocation_payload(self):
        proj_path = Path(self.test_dir) / "media-runtime-app"
        proj_path.mkdir(parents=True, exist_ok=True)
        mgr = SubagentManager(str(proj_path))
        mgr.export_subagent_profiles(domain="media")

        # 1. 验证获取 define_subagent 运行时参数
        runtime_defs = mgr.get_runtime_definitions(domain="media")
        self.assertGreaterEqual(len(runtime_defs), 6)
        names = [d["name"] for d in runtime_defs]
        self.assertIn("video-cutter-and-ffmpeg-engineer", names)
        self.assertIn("survival-narrator-writer", names)
        self.assertIn("voice-synthesis-audio-engineer", names)

        # 验证每个定义字段完整符合 define_subagent schema
        for item in runtime_defs:
            self.assertIn("name", item)
            self.assertIn("description", item)
            self.assertIn("system_prompt", item)
            self.assertIn("enable_write_tools", item)
            self.assertIn("enable_mcp_tools", item)
            self.assertIn("enable_subagent_tools", item)

        # 2. 验证 invoke_subagent 负载构造
        payload = mgr.get_invoke_template(
            "survival-narrator-writer",
            task_prompt="撰写第 1 集暴风雪求生解说词",
            workspace="inherit"
        )
        self.assertEqual(payload["TypeName"], "survival-narrator-writer")
        self.assertEqual(payload["Role"], "解说词剧本与文案写手")
        self.assertEqual(payload["Prompt"], "撰写第 1 集暴风雪求生解说词")
        self.assertEqual(payload["Model"], "inherit")

    def test_researcher_has_step_budget_and_anti_straggler_contract(self):
        """验证调研子代理模板与母港实例均包含 8~12 步硬预算与防拖延止损要求"""
        import json
        prompt_default = DEFAULT_SUBAGENTS["researcher"]["system_prompt"]
        researcher_file = root_dir / ".agents" / "subagents" / "researcher.json"
        self.assertTrue(researcher_file.exists())
        prompt_local = json.loads(researcher_file.read_text(encoding="utf-8"))["system_prompt"]

        for label, text in (("DEFAULT_SUBAGENTS", prompt_default), ("local researcher.json", prompt_local)):
            self.assertIn("8~12", text, f"{label} 必须规定 8~12 步检索预算上限")
            self.assertTrue(
                "一手" in text or "原话" in text,
                f"{label} 必须要求优先核验一手信源原话"
            )
            self.assertTrue(
                "缺口" in text or "止损" in text or "卡死" in text,
                f"{label} 必须规定耗尽/卡死时直接收口汇报缺口（Anti-Straggler）"
            )

if __name__ == "__main__":
    unittest.main()
