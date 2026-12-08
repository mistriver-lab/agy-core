"""
Antigravity 2.0 Project Builder - Automated Verification Suite
"""
import os
import shutil
import unittest
from pathlib import Path
import tempfile
import sys

import pytest
pytestmark = pytest.mark.slow

# 引入项目包路径
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.templates_registry import PROJECT_TEMPLATES

class TestAntigravityBuilder(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_test_")

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_fullstack_generation(self):
        config = ProjectBuildConfig(
            project_name="demo-fullstack",
            output_dir=self.test_dir,
            template_id="fullstack-web",
            selected_skills=["web-dev-expert", "security-auditor"],
            selected_mcp=["github", "filesystem"],
            gemini_model="Gemini 2.0 / 3.0 Pro Thinking"
        )
        generator = AntigravityProjectGenerator(config)
        result = generator.generate()

        self.assertEqual(result["status"], "success")
        project_path = Path(result["project_path"])

        # 验证核心文件存在
        self.assertTrue((project_path / ".agents" / "rules" / "GEMINI.md").exists())
        self.assertTrue((project_path / ".agents" / "skills" / "web-dev-expert" / "SKILL.md").exists())
        self.assertTrue((project_path / ".agents" / "skills" / "security-auditor" / "SKILL.md").exists())
        self.assertTrue((project_path / ".agents" / "mcp_config.json").exists())
        self.assertTrue((project_path / ".agents" / "hooks.json").exists())
        self.assertTrue((project_path / ".agents" / "subagents" / "architect.json").exists())
        self.assertTrue((project_path / "src" / "main.py").exists())
        self.assertTrue((project_path / "README.md").exists())

    def test_all_templates_integrity(self):
        """确保所有注册模板均可顺利生成无报错"""
        for tpl_id in PROJECT_TEMPLATES.keys():
            config = ProjectBuildConfig(
                project_name=f"demo-{tpl_id}",
                output_dir=self.test_dir,
                template_id=tpl_id,
                selected_skills=[],
                selected_mcp=[]
            )
            generator = AntigravityProjectGenerator(config)
            result = generator.generate()
            self.assertEqual(result["status"], "success")
            self.assertTrue(Path(result["project_path"]).exists())

if __name__ == "__main__":
    unittest.main()
