"""
Unit and Integration Tests for Antigravity 2.0 Hooks, Plugins and Workflow Migration
"""
import os
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.upgrader import ProjectUpgrader
from agy_builder.log_analyzer import LogAnalyzer

class TestAntigravityV2Specs(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix='agy_v2_spec_')
        self.workspace = Path(self.tmp_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_antigravity_v2_hooks_generation_and_execution(self):
        """Verify generated hooks.json conforms to Antigravity 2.0 and interceptor blocks/allows correctly via JSON stdin/stdout"""
        config = ProjectBuildConfig(
            project_name='test-hooks-app',
            output_dir=str(self.workspace),
            template_id='universal-agent-starter',
            enable_git_init=False
        )
        generator = AntigravityProjectGenerator(config)
        report = generator.generate()
        self.assertEqual(report['status'], 'success')

        project_dir = self.workspace / 'test-hooks-app'
        hooks_file = project_dir / '.agents' / 'hooks.json'
        self.assertTrue(hooks_file.exists())

        hooks_data = json.loads(hooks_file.read_text(encoding='utf-8'))
        self.assertIn('security-interceptor', hooks_data)
        self.assertIn('PreToolUse', hooks_data['security-interceptor'])
        self.assertIn('post-turn-audit', hooks_data)
        self.assertIn('Stop', hooks_data['post-turn-audit'])

        sec_script = project_dir / 'scripts' / 'security_interceptor.py'
        self.assertTrue(sec_script.exists())

        # Test 1: Dangerous command blocked
        payload_danger = json.dumps({
            'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'rm -rf /'}},
            'stepIdx': 1
        })
        p1 = subprocess.run([sys.executable, str(sec_script)], input=payload_danger, text=True, capture_output=True)
        res1 = json.loads(p1.stdout.strip())
        self.assertEqual(res1.get('decision'), 'deny')

        # Test 2: Safe command allowed
        payload_safe = json.dumps({
            'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'python --version'}},
            'stepIdx': 2
        })
        p2 = subprocess.run([sys.executable, str(sec_script)], input=payload_safe, text=True, capture_output=True)
        res2 = json.loads(p2.stdout.strip())
        self.assertEqual(res2.get('decision'), 'allow')

    def test_plugin_bundle_template_generation(self):
        """Verify antigravity-plugin-bundle template generates plugin.json and isolated structure"""
        config = ProjectBuildConfig(
            project_name='my-custom-plugin',
            output_dir=str(self.workspace),
            template_id='antigravity-plugin-bundle',
            enable_git_init=False
        )
        generator = AntigravityProjectGenerator(config)
        report = generator.generate()
        self.assertEqual(report['status'], 'success')

        project_dir = self.workspace / 'my-custom-plugin'
        plugin_json = project_dir / '.agents' / 'plugins' / 'my-custom-plugin' / 'plugin.json'
        self.assertTrue(plugin_json.exists())

        manifest = json.loads(plugin_json.read_text(encoding='utf-8'))
        self.assertEqual(manifest['name'], 'my-custom-plugin')

        self.assertTrue((project_dir / '.agents' / 'plugins' / 'my-custom-plugin' / 'rules' / 'AGENTS.md').exists())
        self.assertTrue((project_dir / '.agents' / 'plugins' / 'my-custom-plugin' / 'skills' / 'my-custom-plugin-core' / 'SKILL.md').exists())

    def test_legacy_workflows_migration(self):
        """Verify legacy workflows are converted to skills and renamed to .md.bak"""
        proj_dir = self.workspace / 'legacy-flow-proj'
        wf_dir = proj_dir / '.agents' / 'workflows'
        wf_dir.mkdir(parents=True, exist_ok=True)
        (wf_dir / 'build_workflow.md').write_text('# Build Steps\nin build.', encoding='utf-8')

        upgrader = ProjectUpgrader(str(proj_dir))
        migrated = upgrader.migrate_legacy_workflows()

        self.assertIn('build_workflow', migrated)
        target_skill = proj_dir / '.agents' / 'skills' / 'build_workflow' / 'SKILL.md'
        self.assertTrue(target_skill.exists())
        self.assertIn('name: build_workflow', target_skill.read_text(encoding='utf-8'))
        self.assertTrue((wf_dir / 'build_workflow.md.bak').exists())
        self.assertFalse((wf_dir / 'build_workflow.md').exists())

    def test_log_analyzer_detects_legacy_workflows(self):
        """Verify log analyzer detects legacy workflows"""
        proj_dir = self.workspace / 'analyzer-test'
        wf_dir = proj_dir / '.agents' / 'workflows'
        wf_dir.mkdir(parents=True, exist_ok=True)
        (wf_dir / 'test.md').write_text('# Test flow', encoding='utf-8')

        analyzer = LogAnalyzer(str(proj_dir))
        report = analyzer.analyze()

        issues_titles = [i['title'] for i in report['issues']]
        self.assertTrue(any('Legacy Workflows' in t for t in issues_titles))

if __name__ == '__main__':
    unittest.main()
