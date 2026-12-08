"""
Antigravity 2.0 Project Builder - Legacy Project Subagent Upgrade Verification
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
from agy_builder.log_analyzer import LogAnalyzer
from agy_builder.upgrader import ProjectUpgrader
from agy_builder.subagent_manager import SubagentManager

class TestLegacyProjectSubagentUpgrade(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_legacy_sub_test_")
        # 1. 模拟创建一个没有 subagents 目录的老旧工程
        config = ProjectBuildConfig(
            project_name="old-legacy-app",
            output_dir=self.test_dir,
            template_id="universal-agent-starter"
        )
        generator = AntigravityProjectGenerator(config)
        gen_res = generator.generate()
        self.proj_path = Path(gen_res["project_path"])

        # 手动删除 subagents 目录模拟老旧工程
        sub_dir = self.proj_path / ".agents" / "subagents"
        if sub_dir.exists():
            shutil.rmtree(sub_dir)

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_legacy_project_detect_and_upgrade_subagents(self):
        # 验证初始状态确实没有 subagents
        self.assertFalse((self.proj_path / ".agents" / "subagents").exists())

        # 1. 运行诊断，应该检测到缺失子代理集群
        analyzer = LogAnalyzer(str(self.proj_path))
        diag = analyzer.analyze()
        issue_titles = [i["title"] for i in diag["issues"]]
        self.assertTrue(any("子代理" in t for t in issue_titles))

        # 2. 执行智能升级
        upgrader = ProjectUpgrader(str(self.proj_path))
        up_res = upgrader.upgrade(rule_patches=diag["suggested_rules"])
        self.assertEqual(up_res["status"], "success")
        self.assertGreaterEqual(len(up_res["added_subagents"]), 5)

        # 3. 验证子代理角色已成功注入
        sub_mgr = SubagentManager(str(self.proj_path))
        active_subs = sub_mgr.list_active_subagents()
        self.assertGreaterEqual(len(active_subs), 5)

        # 4. 验证 GEMINI.md 规则中已注入 Subagent-First 协作准则
        gemini_rule = (self.proj_path / ".agents" / "rules" / "GEMINI.md").read_text(encoding="utf-8")
        self.assertIn("Subagent-First", gemini_rule)

if __name__ == "__main__":
    unittest.main()
