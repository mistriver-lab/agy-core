"""
Antigravity 2.0 Project Builder - Auto-Repair & Upgrade from Work Logs Test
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
from agy_builder.self_reflection_engine import SelfReflectionEngine
from agy_builder.upgrader import ProjectUpgrader
from agy_builder.test_orchestrator import MultiRoundTestOrchestrator

class TestProjectRepair(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_repair_test_")
        # 创建一个初始工程
        config = ProjectBuildConfig(
            project_name="damaged-app",
            output_dir=self.test_dir,
            template_id="universal-agent-starter",
            selected_skills=[],
            selected_mcp=[]
        )
        generator = AntigravityProjectGenerator(config)
        gen_res = generator.generate()
        self.proj_path = Path(gen_res["project_path"])

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_full_repair_flow(self):
        # 1. 模拟写入故障工作日志（数据库缺失、视频分镜需求、编码报错）
        logs_dir = self.proj_path / ".gemini" / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        with open(logs_dir / "work_history.log", "w", encoding="utf-8") as f:
            f.write("OperationalError: sqlite3.OperationalError: no such table: customers\n")
            f.write("Task Execution: video camera push-in veo render storyboard\n")
            f.write("UnicodeEncodeError: 'gbk' codec can't encode character in position 0\n")

        # 2. 读取工作日志进行诊断与自我反思
        analyzer = LogAnalyzer(str(self.proj_path))
        diag = analyzer.analyze()
        self.assertIn("sqlite", diag["suggested_mcps"])

        reflector = SelfReflectionEngine(str(self.proj_path))
        ref_res = reflector.reflect_and_learn()
        self.assertGreaterEqual(ref_res["reflections_count"], 1)

        # 3. 自动注入修复补丁与升级能力
        upgrader = ProjectUpgrader(str(self.proj_path))
        up_res = upgrader.upgrade(
            skills_to_add=diag["suggested_skills"],
            mcps_to_add=diag["suggested_mcps"],
            rule_patches=diag["suggested_rules"] + ref_res["rule_amendments"]
        )
        self.assertEqual(up_res["status"], "success")

        # 4. 执行多轮自动化测试
        orchestrator = MultiRoundTestOrchestrator(str(self.proj_path))
        test_res = orchestrator.run_all_rounds()
        self.assertTrue(test_res["total_passed"])

if __name__ == "__main__":
    unittest.main()
