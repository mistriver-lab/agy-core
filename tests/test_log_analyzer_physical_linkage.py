"""
Tests for LogAnalyzer Physical Brain Linkage (会话日志物理链路穿透实证测试)
严格贯彻“实证先行”铁律：复现 LogAnalyzer 无法关联全局 brain 目录日志导致分析空转的缺陷
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.log_analyzer import LogAnalyzer

class LogAnalyzerPhysicalLinkageTest(unittest.TestCase):
    """测试 LogAnalyzer 与宿主反重力 brain 轨迹的物理穿透联动"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.temp_dir.name)
        
        # 1. 模拟业务工程目录 (真实场景：项目根目录没有任何 transcript.jsonl)
        self.mock_project = self.base_path / "Desktop" / "MyNovelProject"
        self.mock_project.mkdir(parents=True)
        (self.mock_project / "manage.py").write_text("# project entry", encoding="utf-8")
        
        # 2. 模拟全局 brain 轨迹目录
        self.mock_brain = self.base_path / ".gemini" / "antigravity" / "brain"
        self.mock_conv = self.mock_brain / "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        logs_dir = self.mock_conv / ".system_generated" / "logs"
        logs_dir.mkdir(parents=True)
        
        # 写入包含该工程工作区与真实 SQLite 报错的会话日志
        transcript_file = logs_dir / "transcript.jsonl"
        log_lines = [
            json.dumps({
                "type": "USER_INPUT",
                "content": f"请检查工程 {str(self.mock_project)}"
            }),
            json.dumps({
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "run_command"}]
            }),
            json.dumps({
                "type": "GENERIC",
                "content": "sqlite3.OperationalError: no such table: novel_characters"
            })
        ]
        transcript_file.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_penetrate_global_brain_transcripts(self):
        """
        核心防御测试：当工程目录下无日志，但全局 brain 存在对应会话时，
        LogAnalyzer 必须能物理穿透读取 brain 轨迹，并准确识别出 sqlite3 数据库报错！
        """
        # 实例化 LogAnalyzer 并传入全局 brain 路径 (或自动感知)
        analyzer = LogAnalyzer(str(self.mock_project), brain_dir=self.mock_brain)
        report = analyzer.analyze()

        # 断言必须扫描到了相关日志
        self.assertGreater(report["scanned_files_count"], 0, "必须穿透扫描到全局 brain 中的对应会话轨迹")
        
        # 断言必须识别出 SQLite 数据库报错并建议接入 sqlite MCP
        self.assertIn("sqlite", report["suggested_mcps"], "必须根据会话真实报错精准推荐 sqlite MCP")
        found_db_issue = any("数据库" in iss.get("title", "") for iss in report["issues"])
        self.assertTrue(found_db_issue, "必须在诊断报告中出具数据库工具链瓶颈问题")

if __name__ == "__main__":
    unittest.main()
