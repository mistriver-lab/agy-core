"""
Antigravity 2.0 Project Builder - Retrospective & GitHub Benchmarking Unit Tests
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.retro_engine import RetroEngine
from agy_builder.gatekeeper import AGYGatekeeper

class TestRetroEngine(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_retro_test_")
        self.project_path = Path(self.test_dir)
        # 初始化基础结构
        (self.project_path / ".agents").mkdir(parents=True, exist_ok=True)
        (self.project_path / "STATE.md").write_text(
            "# 🧭 STATE.md\n## 🎯 当前核心推进焦点\n`【测试推进】完成全链路复盘与对标验证`\n- [ ] **待办1**\n",
            encoding="utf-8"
        )

    def tearDown(self):
        if self.project_path.exists():
            shutil.rmtree(self.project_path, ignore_errors=True)

    def test_capture_and_scan_gap_signal(self):
        engine = RetroEngine(str(self.project_path))
        
        # 记录痛点信号
        sig_file = engine.capture_gap_signal({
            "category": "状态与持久化",
            "title": "长程大纲生成中的伏笔丢失",
            "description": "第10章与第2章伏笔产生冲突，角色设定漂移",
            "severity": "HIGH",
            "trigger": "长篇小说连贯性测试"
        })
        self.assertTrue(sig_file.exists())

        # 扫描痛点
        gaps = engine.scan_in_use_friction(hours=24)
        self.assertTrue(len(gaps) >= 1)
        found = any(g["title"] == "长程大纲生成中的伏笔丢失" for g in gaps)
        self.assertTrue(found)
        self.assertEqual(gaps[0]["gap_id"], "GAP-01")

    def test_scan_logs_for_friction(self):
        # 模拟日志文件包含 GBK 和 KeyError 报错
        log_file = self.project_path / "runtime.log"
        log_file.write_text(
            "2026-10-10 ERROR UnicodeEncodeError: 'gbk' codec can't encode character\n"
            "2026-10-10 ERROR KeyError: 'chapter_id' missing in response payload\n",
            encoding="utf-8"
        )
        
        engine = RetroEngine(str(self.project_path))
        gaps = engine.scan_in_use_friction(hours=24)
        titles = [g["title"] for g in gaps]
        self.assertTrue(any("跨平台编码异常" in t for t in titles))
        self.assertTrue(any("数据契约缺失" in t for t in titles))

    def test_benchmark_against_github(self):
        engine = RetroEngine(str(self.project_path))
        mock_gaps = [{
            "gap_id": "GAP-01",
            "title": "多智能体任务分发与状态机编排中断",
            "description": "长流水线执行时各 Agent 角色之间缺乏标准 SOP 工件传递与有向状态机",
            "category": "架构协同",
            "severity": "HIGH",
            "source": "mock"
        }]
        benchmarked = engine.benchmark_against_github(mock_gaps)
        self.assertEqual(len(benchmarked), 1)
        item = benchmarked[0]
        bm = item["github_benchmark"]
        self.assertTrue("stars" in bm)
        self.assertTrue(bm["stars"] > 1000)
        self.assertTrue(len(bm["core_gems"]) > 0)
        self.assertTrue(len(bm["adoptable_aspects"]) > 0)

    def test_run_retrospective_end_to_end(self):
        engine = RetroEngine(str(self.project_path))
        report = engine.run_retrospective(hours=48, save_artifact=True)

        self.assertIn("project_name", report)
        self.assertIn("active_focus", report)
        self.assertIn("benchmarks", report)
        self.assertIn("markdown_report", report)
        self.assertIn("artifact_file", report)

        art_file = Path(report["artifact_file"])
        self.assertTrue(art_file.exists())
        content = art_file.read_text(encoding="utf-8")
        self.assertIn("阶段性使用复盘与 GitHub 开源对标决策报告", content)
        self.assertIn("GitHub 工业级开源对标", content)

    def test_gatekeeper_run_retro(self):
        gk = AGYGatekeeper()
        res = gk.run_retro(target=str(self.project_path), hours=24, save_artifact=True)
        self.assertEqual(res["project_name"], self.project_path.name)
        self.assertTrue(res["gaps_count"] > 0)
        dashboard_str = RetroEngine.render_terminal_dashboard(res)
        self.assertIn("看板", dashboard_str)
        self.assertIn("GitHub 标杆", dashboard_str)

if __name__ == "__main__":
    unittest.main()
