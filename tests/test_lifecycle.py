"""
Antigravity 2.0 Project Builder - 5-Stage Lifecycle Verification Tests
"""
import unittest
from pathlib import Path
import tempfile
import shutil
import sys

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.feasibility_analyzer import FeasibilityAnalyzer
from agy_builder.test_orchestrator import MultiRoundTestOrchestrator

class TestLifecycle(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_life_test_")

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_feasibility_evaluation(self):
        analyzer = FeasibilityAnalyzer("ai-agent-hub", "构建企业级智能体路由与工具分发中枢")
        rep = analyzer.evaluate()
        self.assertEqual(rep["project_name"], "ai-agent-hub")
        self.assertGreaterEqual(rep["tech_feasibility"]["score"], 90)
        self.assertIn("risks", rep)

    def test_multi_round_testing(self):
        # 1. 生成一个标准项目
        config = ProjectBuildConfig(
            project_name="lifecycle-demo",
            output_dir=self.test_dir,
            template_id="fullstack-web",
            selected_skills=["web-dev-expert", "security-auditor"],
            selected_mcp=["filesystem", "github"]
        )
        generator = AntigravityProjectGenerator(config)
        gen_res = generator.generate()
        proj_path = gen_res["project_path"]

        # 2. 执行三轮自动化测试
        orchestrator = MultiRoundTestOrchestrator(proj_path)
        test_res = orchestrator.run_all_rounds()

        self.assertTrue(test_res["total_passed"])
        self.assertEqual(len(test_res["rounds"]), 3)
        self.assertTrue(test_res["rounds"][0]["passed"])
        self.assertTrue(test_res["rounds"][1]["passed"])
        self.assertTrue(test_res["rounds"][2]["passed"])

if __name__ == "__main__":
    unittest.main()
