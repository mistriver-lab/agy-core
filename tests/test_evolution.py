"""
Antigravity 2.0 Project Builder - Evolution & Rollback Verification Tests
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

import pytest
pytestmark = pytest.mark.slow

# 引入项目包
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.snapshot_manager import SnapshotManager
from agy_builder.log_analyzer import LogAnalyzer
from agy_builder.upgrader import ProjectUpgrader

class TestEvolutionAndRollback(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_evolve_test_")
        # 创建一个基础项目
        config = ProjectBuildConfig(
            project_name="evolve-demo",
            output_dir=self.test_dir,
            template_id="universal-agent-starter",
            selected_skills=["git-workflow-pro"],
            selected_mcp=["filesystem"]
        )
        generator = AntigravityProjectGenerator(config)
        self.gen_res = generator.generate()
        self.proj_path = Path(self.gen_res["project_path"])

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_snapshot_and_rollback(self):
        # 1. 验证初始快照存在
        snapshots = SnapshotManager.list_snapshots(str(self.proj_path))
        self.assertGreaterEqual(len(snapshots), 1)
        init_snap_id = snapshots[0]["snapshot_id"]

        # 2. 修改项目文件并新增文件
        dummy_file = self.proj_path / "src" / "dummy_change.txt"
        with open(dummy_file, "w", encoding="utf-8") as f:
            f.write("temporary content")

        self.assertTrue(dummy_file.exists())

        # 3. 回退至初始快照
        restore_res = SnapshotManager.restore_snapshot(str(self.proj_path), init_snap_id)
        self.assertEqual(restore_res["status"], "success")

        # 4. 验证新增的 dummy 文件已被完全清理恢复
        self.assertFalse(dummy_file.exists())

    def test_log_analyzer_and_upgrader(self):
        # 1. 在项目中模拟写入一段包含 SQL 报错和视频分镜的运行日志
        log_dir = self.proj_path / ".gemini" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with open(log_dir / "session.log", "w", encoding="utf-8") as f:
            f.write("Error: sqlite.OperationalError: no such table: users\n")
            f.write("Task: Generating video storyboard with veo motion camera push-in\n")

        # 2. 运行日志诊断
        analyzer = LogAnalyzer(str(self.proj_path))
        report = analyzer.analyze()

        self.assertIn("sqlite", report["suggested_mcps"])
        self.assertIn("antigravity-video-studio", report["suggested_skills"])
        self.assertLess(report["health_score"], 100)

        # 3. 运行项目智能升级
        upgrader = ProjectUpgrader(str(self.proj_path))
        up_res = upgrader.upgrade(
            skills_to_add=report["suggested_skills"],
            mcps_to_add=report["suggested_mcps"],
            rule_patches=["强化对 SQLite 数据库的只读防误写约束"]
        )

        self.assertEqual(up_res["status"], "success")
        self.assertTrue((self.proj_path / ".agents" / "skills" / "antigravity-video-studio" / "SKILL.md").exists())

        # 4. 再次诊断，得分应该显著提升
        re_report = analyzer.analyze()
        self.assertGreater(re_report["health_score"], report["health_score"])

if __name__ == "__main__":
    unittest.main()
