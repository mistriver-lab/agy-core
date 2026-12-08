"""
Unit and Integration Tests for Antigravity 2.0 Specs Alignment Upgrades:
- SSE Remote MCP Transport (serverUrl)
- skills.json and plugins.json Declarative Configs
- permissioned-github Gating Protocol in git-workflow-pro
- Generative UI Prefers-Color-Scheme Integration
"""
import os
import json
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

from agy_builder.models import ProjectBuildConfig, MCPServerConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.templates_registry import AVAILABLE_MCPS, AVAILABLE_SKILLS

class TestAntigravity20SpecsUpgrade(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="agy_20_specs_")
        self.workspace = Path(self.tmp_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_mcp_sse_remote_support(self):
        """Verify MCPServerConfig with server_url serializes to serverUrl without command/args"""
        # Inject temporary SSE MCP server
        AVAILABLE_MCPS["remote-test-sse"] = MCPServerConfig(
            name="remote-test-sse",
            server_url="https://mcp.testcompany.com/sse",
            description="Remote SSE MCP Test Server"
        )
        try:
            config = ProjectBuildConfig(
                project_name="test-sse-mcp",
                output_dir=str(self.workspace),
                template_id="universal-agent-starter",
                selected_mcp=["remote-test-sse", "filesystem"],
                enable_git_init=False
            )
            generator = AntigravityProjectGenerator(config)
            report = generator.generate()
            self.assertEqual(report["status"], "success")

            mcp_json_path = self.workspace / "test-sse-mcp" / ".agents" / "mcp_config.json"
            self.assertTrue(mcp_json_path.exists())
            data = json.loads(mcp_json_path.read_text(encoding="utf-8"))

            servers = data.get("mcpServers", {})
            self.assertIn("remote-test-sse", servers)
            self.assertEqual(servers["remote-test-sse"].get("serverUrl"), "https://mcp.testcompany.com/sse")
            self.assertNotIn("command", servers["remote-test-sse"])

            # Verify standard stdio server still works as expected
            self.assertIn("filesystem", servers)
            self.assertIn("command", servers["filesystem"])
        finally:
            AVAILABLE_MCPS.pop("remote-test-sse", None)

    def test_skills_json_manifest_generation(self):
        """Verify .agents/skills.json is generated following official 2.0 schema"""
        config = ProjectBuildConfig(
            project_name="test-skills-manifest",
            output_dir=str(self.workspace),
            template_id="universal-agent-starter",
            selected_skills=["generative-ui-expert"],
            enable_git_init=False
        )
        generator = AntigravityProjectGenerator(config)
        generator.generate()

        skills_json = self.workspace / "test-skills-manifest" / ".agents" / "skills.json"
        self.assertTrue(skills_json.exists())
        data = json.loads(skills_json.read_text(encoding="utf-8"))
        self.assertIn("$schema", data)
        self.assertIn("entries", data)
        self.assertTrue(any(e.get("path") == ".agents/skills" for e in data["entries"]))

    def test_plugins_json_manifest_generation(self):
        """Verify .agents/plugins.json is generated for plugin bundles"""
        config = ProjectBuildConfig(
            project_name="my-cool-plugin",
            output_dir=str(self.workspace),
            template_id="antigravity-plugin-bundle",
            enable_git_init=False
        )
        generator = AntigravityProjectGenerator(config)
        generator.generate()

        plugins_json = self.workspace / "my-cool-plugin" / ".agents" / "plugins.json"
        self.assertTrue(plugins_json.exists())
        data = json.loads(plugins_json.read_text(encoding="utf-8"))
        self.assertIn("$schema", data)
        self.assertIn("entries", data)
        self.assertTrue(any("my-cool-plugin" in e.get("path", "") for e in data["entries"]))

    def test_permissioned_github_spec_in_skills(self):
        """Verify git-workflow-pro skill includes permissioned-github permission format"""
        git_skill = AVAILABLE_SKILLS.get("git-workflow-pro")
        self.assertIsNotNone(git_skill)
        skill_content = git_skill.files.get("SKILL.md", "")
        self.assertIn("permissioned-github", skill_content)
        self.assertIn("gh.create", skill_content)
        self.assertIn("git.read", skill_content)

    def test_generative_ui_theme_media_query(self):
        """Verify Generative UI dashboard includes prefers-color-scheme light/dark support"""
        config = ProjectBuildConfig(
            project_name="test-theme-ui",
            output_dir=str(self.workspace),
            template_id="universal-agent-starter",
            enable_generative_ui=True,
            enable_git_init=False
        )
        generator = AntigravityProjectGenerator(config)
        generator.generate()

        dashboard_html = self.workspace / "test-theme-ui" / "artifacts" / "project_dashboard.html"
        self.assertTrue(dashboard_html.exists())
        content = dashboard_html.read_text(encoding="utf-8")
        self.assertIn("prefers-color-scheme: light", content)

if __name__ == "__main__":
    unittest.main()
