"""
Unit and Integration Tests for Gemini 3.8 / 3.7 Adaptive Protocol & Swarm Upgrades
"""
import os
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agy_builder.models import ProjectBuildConfig
from agy_builder.templates_registry import AVAILABLE_SKILLS, AVAILABLE_RULES, PROJECT_TEMPLATES
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.subagent_manager import SubagentManager, DEFAULT_SUBAGENTS

import pytest
pytestmark = pytest.mark.slow

class TestAdaptive38Upgrade(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix='agy_38_test_')
        self.temp_workspace = Path(self.tmp_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_adaptive_rules_registry(self):
        """验证自适应协议规则与模板配置完备性"""
        self.assertIn("adaptive-model-protocol", AVAILABLE_RULES)
        rule = AVAILABLE_RULES["adaptive-model-protocol"]
        self.assertEqual(rule.trigger, "always_on")
        self.assertIn("3.8", rule.content)
        self.assertIn("3.7", rule.content)
        self.assertIn("Terminal-Bench 90.8%", rule.content)
        self.assertIn("Anti-Compression Dwell", rule.content)

        # 所有核心模板默认引入自适应协议
        for tpl_id, tpl in PROJECT_TEMPLATES.items():
            self.assertIn("adaptive-model-protocol.md", tpl.default_rules, f"Template {tpl_id} missing adaptive rule")

    def test_adaptive_build_config_defaults(self):
        """验证构建配置默认启用 3.8 自适应双轨模型"""
        config = ProjectBuildConfig(project_name="adaptive-demo")
        self.assertIn("3.8", config.gemini_model)
        self.assertIn("3.7", config.gemini_model)
        self.assertIn("Adaptive", config.gemini_model)

    def test_scaffold_with_adaptive_protocol(self):
        """验证新生成工程包含自适应规则与 3.8 终端操控规约"""
        config = ProjectBuildConfig(
            project_name="test-adaptive-app",
            output_dir=str(self.temp_workspace),
            template_id="fullstack-web",
            selected_skills=["web-dev-expert", "security-auditor"],
            selected_mcp=["filesystem"],
            enable_git_init=False
        )
        generator = AntigravityProjectGenerator(config)
        result = generator.generate()

        self.assertEqual(result["status"], "success")
        project_root = self.temp_workspace / "test-adaptive-app"
        self.assertTrue(project_root.exists())

        # 验证自适应规则文件落地
        adaptive_file = project_root / ".agents" / "rules" / "adaptive-model-protocol.md"
        self.assertTrue(adaptive_file.exists())
        adaptive_content = adaptive_file.read_text(encoding="utf-8")
        self.assertIn("Gemini 3.8", adaptive_content)
        self.assertIn("防极速压缩律", adaptive_content)
        self.assertIn("0-Token 质检自愈门禁", adaptive_content)

        # 验证 GEMINI.md 内联挂载
        gemini_md = project_root / ".agents" / "rules" / "GEMINI.md"
        self.assertTrue(gemini_md.exists())
        g_content = gemini_md.read_text(encoding="utf-8")
        has_macro = ("@.agents/rules/adaptive-model-protocol.md" in g_content) or ("@[adaptive-model-protocol](.agents/rules/adaptive-model-protocol.md)" in g_content)
        self.assertTrue(has_macro)
        self.assertIn("Gemini 3.8", g_content)

    def test_subagents_swarm_38_profiles(self):
        """验证子代理角色描述与配置导出完整性"""
        proj_dir = self.temp_workspace / "subagent-adaptive-test"
        proj_dir.mkdir(parents=True, exist_ok=True)

        self.assertIn("coder", DEFAULT_SUBAGENTS)
        self.assertIn("Terminal-Bench 90.8%", DEFAULT_SUBAGENTS["coder"]["description"])
        self.assertIn("Cyber", DEFAULT_SUBAGENTS["qa_reviewer"]["description"])

        mgr = SubagentManager(str(proj_dir))
        exported_files = mgr.export_subagent_profiles()
        self.assertGreaterEqual(len(exported_files), 6)

        # 检查导出的 coder 配置
        coder_file = proj_dir / ".agents" / "subagents" / "coder.json"
        self.assertTrue(coder_file.exists())
        with open(coder_file, "r", encoding="utf-8") as f:
            coder_data = json.load(f)
            self.assertEqual(coder_data["name"], "fullstack-coder")
            self.assertIn("Terminal-Bench 90.8%", coder_data["description"])
