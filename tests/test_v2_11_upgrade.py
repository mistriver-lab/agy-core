"""
Unit & Integration Tests for Antigravity 2.11 & Gemini 3.8/3.7 Upgrades
"""
import os
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agy_builder.models import ProjectBuildConfig
from agy_builder.templates_registry import AVAILABLE_SKILLS, PROJECT_TEMPLATES
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.subagent_manager import SubagentManager, DEFAULT_SUBAGENTS
from agy_builder.upgrader import ProjectUpgrader

import pytest
pytestmark = pytest.mark.slow

class TestV211Upgrade(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix='agy_v211_test_')
        self.temp_workspace = Path(self.tmp_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_models_and_templates_defaults(self):
        config = ProjectBuildConfig(project_name='demo-v211')
        self.assertTrue('3.7' in config.gemini_model or '3.8' in config.gemini_model)
        self.assertTrue(config.enable_generative_ui)
        self.assertTrue(config.enable_git_init)
        
        self.assertIn('generative-ui-expert', AVAILABLE_SKILLS)
        self.assertIn('audio-multimodal-processor', AVAILABLE_SKILLS)
        
        self.assertNotIn('generative-ui-expert', PROJECT_TEMPLATES['fullstack-web'].default_skills)
        self.assertIn('audio-multimodal-processor', PROJECT_TEMPLATES['ai-multimodal-studio'].default_skills)

    def test_generator_with_v211_inlining_and_artifacts(self):
        config = ProjectBuildConfig(
            project_name='test-v211-app',
            output_dir=str(self.temp_workspace),
            template_id='fullstack-web',
            selected_skills=['web-dev-expert', 'generative-ui-expert'],
            selected_mcp=['filesystem', 'sqlite'],
            enable_generative_ui=True,
            enable_git_init=False
        )
        generator = AntigravityProjectGenerator(config)
        report = generator.generate()

        self.assertEqual(report['status'], 'success')
        project_root = self.temp_workspace / 'test-v211-app'
        self.assertTrue(project_root.exists())

        # 1. GEMINI.md @inlining
        gemini_md = project_root / '.agents' / 'rules' / 'GEMINI.md'
        self.assertTrue(gemini_md.exists())
        content = gemini_md.read_text(encoding='utf-8')
        self.assertTrue('@.agents/rules/coding-style.md' in content or '](.agents/rules/coding-style.md)' in content)
        self.assertTrue('@.agents/rules/security.md' in content or '](.agents/rules/security.md)' in content)
        self.assertIn('Generative UI', content)

        # 2. Generative UI dashboard
        dashboard = project_root / 'artifacts' / 'project_dashboard.html'
        self.assertTrue(dashboard.exists())

        # 3. settings.json
        settings_file = project_root / '.gemini' / 'config' / 'settings.json'
        self.assertTrue(settings_file.exists())
        with open(settings_file, 'r', encoding='utf-8') as sf:
            s_data = json.load(sf)
            self.assertTrue('3.7' in s_data['projectSettings']['activeModel'] or '3.8' in s_data['projectSettings']['activeModel'])

        # 4. hooks.json is Antigravity 2.0 standard
        hooks_file = project_root / '.agents' / 'hooks.json'
        self.assertTrue(hooks_file.exists())
        with open(hooks_file, 'r', encoding='utf-8') as hf:
            h_data = json.load(hf)
            self.assertIn('security-interceptor', h_data)
            self.assertIn('PreToolUse', h_data['security-interceptor'])

    def test_subagents_v211_swarm(self):
        proj_dir = self.temp_workspace / 'subagent-test'
        proj_dir.mkdir(parents=True, exist_ok=True)
        
        self.assertIn('ui_visualizer', DEFAULT_SUBAGENTS)
        mgr = SubagentManager(str(proj_dir))
        exported_files = mgr.export_subagent_profiles()
        self.assertGreaterEqual(len(exported_files), 6)
        
        roles = [Path(f).stem for f in exported_files]
        self.assertIn('ui_visualizer', roles)

    def test_upgrader_to_v211_and_38_migration(self):
        legacy_dir = self.temp_workspace / 'legacy-project'
        legacy_dir.mkdir(parents=True, exist_ok=True)
        
        # settings.json
        settings_dir = legacy_dir / '.gemini' / 'config'
        settings_dir.mkdir(parents=True, exist_ok=True)
        with open(settings_dir / 'settings.json', 'w', encoding='utf-8') as sf:
            json.dump({'projectSettings': {'activeModel': 'Gemini 2.0 Pro'}}, sf)

        # GEMINI.md
        rules_dir = legacy_dir / '.agents' / 'rules'
        rules_dir.mkdir(parents=True, exist_ok=True)
        with open(rules_dir / 'GEMINI.md', 'w', encoding='utf-8') as rf:
            rf.write('---\ntrigger: always_on\n---\n# Legacy Rule\nSome legacy content.')

        # legacy workflow
        wf_dir = legacy_dir / '.agents' / 'workflows'
        wf_dir.mkdir(parents=True, exist_ok=True)
        (wf_dir / 'old_flow.md').write_text('# Old Workflow\nDo something.', encoding='utf-8')

        upgrader = ProjectUpgrader(str(legacy_dir))
        res = upgrader.upgrade_to_gemini_3_8()

        self.assertEqual(res['status'], 'success')
        self.assertTrue(res['model_upgraded_to_gemini_3_8'])
        self.assertTrue(res['rule_inlined'])
        self.assertTrue(res['generative_ui_created'])
        self.assertTrue(res['hooks_upgraded'])
        self.assertIn('old_flow', res['migrated_workflows'])

        with open(settings_dir / 'settings.json', 'r', encoding='utf-8') as sf:
            s_data = json.load(sf)
            self.assertIn('3.8', s_data['projectSettings']['activeModel'])

        upgraded = (rules_dir / 'GEMINI.md').read_text(encoding='utf-8')
        self.assertIn('@.agents/rules/coding-style.md', upgraded)

        self.assertTrue((legacy_dir / 'artifacts' / 'project_dashboard.html').exists())
        self.assertTrue((legacy_dir / '.agents' / 'skills' / 'old_flow' / 'SKILL.md').exists())
        self.assertTrue((wf_dir / 'old_flow.md.bak').exists())

        sec_root = (legacy_dir / 'scripts' / 'security_interceptor.py').read_text(encoding='utf-8')
        sec_agents = (legacy_dir / '.agents' / 'scripts' / 'security_interceptor.py').read_text(encoding='utf-8')
        self.assertEqual(sec_root, sec_agents)
        self.assertIn('safe_print', sec_root)

        for rel in ['scripts/post_turn_audit.py', '.agents/scripts/post_turn_audit.py']:
            audit_txt = (legacy_dir / rel).read_text(encoding='utf-8')
            self.assertIn('resolve_base_dir', audit_txt)
            self.assertIn('NO_TOOL_CALL', audit_txt)
            self.assertIn('"decision": "allow"', audit_txt)
            self.assertIn('redirect_stdout', audit_txt)
