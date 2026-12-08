"""
Antigravity 2.0 Project Builder - RepoArchaeologist Unit Tests
测试五维深度演进考古引擎、先驱标杆档案库、事前防爆装甲集成与 Markdown 报告导出
"""
import unittest
import tempfile
import shutil
from pathlib import Path
import sys

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.archaeologist import RepoArchaeologist, CURATED_ARCHAEOLOGY_DOSSIERS
from agy_builder.github_scout import GitHubScout
from agy_builder.feasibility_analyzer import FeasibilityAnalyzer

class TestArchaeologyEngine(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_arch_test_")
        self.archaeologist = RepoArchaeologist(storage_dir=self.test_dir)

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_curated_dossiers_five_dimensions(self):
        """测试预置的 AI SE 顶级标杆档案均具备完整五维深度结构"""
        expected_titans = [
            "Aider-AI/aider",
            "geekan/MetaGPT",
            "princeton-nlp/SWE-agent",
            "microsoft/LLMLingua"
        ]
        required_fields = [
            "repo_name",
            "category",
            "stars",
            "origin_motivation",
            "evolution_milestones",
            "solved_nightmares",
            "current_open_bottlenecks",
            "strategic_advantage_for_us"
        ]

        for titan in expected_titans:
            self.assertIn(titan, CURATED_ARCHAEOLOGY_DOSSIERS, f"缺少关键标杆: {titan}")
            dossier = CURATED_ARCHAEOLOGY_DOSSIERS[titan]
            for field in required_fields:
                self.assertIn(field, dossier, f"{titan} 缺少五维字段: {field}")
            
            # 校验深层列表丰富度
            self.assertGreaterEqual(len(dossier["evolution_milestones"]), 1)
            self.assertGreaterEqual(len(dossier["solved_nightmares"]), 1)
            self.assertGreaterEqual(len(dossier["current_open_bottlenecks"]), 1)
            self.assertGreaterEqual(len(dossier["strategic_advantage_for_us"]), 1)

    def test_excavate_for_idea_matching(self):
        """测试根据不同业务点子自动匹配对应的开源先驱考古档案"""
        # 匹配多智能体协同流水线
        agent_dossiers = self.archaeologist.excavate_for_idea("我想做一个多智能体协同的自动构建流水线")
        self.assertGreaterEqual(len(agent_dossiers), 1)
        names = [d["repo_name"] for d in agent_dossiers]
        self.assertTrue(any("MetaGPT" in n for n in names))

        # 匹配终端自愈
        terminal_dossiers = self.archaeologist.excavate_for_idea("命令行终端测试自愈与错误代码修复系统")
        self.assertGreaterEqual(len(terminal_dossiers), 1)
        t_names = [d["repo_name"] for d in terminal_dossiers]
        self.assertTrue(any("SWE-agent" in n for n in t_names))

    def test_generate_archaeology_markdown_report(self):
        """测试导出格式化 Markdown 考古研报"""
        dossiers = self.archaeologist.excavate_for_idea("代码修改与上下文压缩")
        report_file = Path(self.test_dir) / "archaeology_report.md"
        
        md = self.archaeologist.generate_archaeology_markdown_report(dossiers, target_path=str(report_file))
        self.assertTrue(report_file.exists())
        self.assertIn("开源标杆深度演进考古与前瞻避坑档案", md)
        self.assertIn("初心与原动力", md)
        self.assertIn("关键架构跃迁里程碑", md)
        self.assertIn("历史大坑与根治手段", md)
        self.assertIn("社区现存未解顽疾与瓶颈", md)
        self.assertIn("针对我们新项目的降维破局建议", md)

    def test_feasibility_preemptive_defenses_integration(self):
        """测试可行性研究模块是否自动整合了考古先驱的事前防爆装甲"""
        analyzer = FeasibilityAnalyzer("safe-app", "多角色智能体流水线协同与代码修改")
        rep = analyzer.evaluate()
        
        self.assertIn("preemptive_defenses", rep, "可行性报告应包含事前防爆装甲清单")
        defenses = rep["preemptive_defenses"]
        self.assertGreaterEqual(len(defenses), 1)
        first_defense = defenses[0]
        self.assertIn("source_benchmark", first_defense)
        self.assertIn("historical_trap", first_defense)
        self.assertIn("preemptive_solution", first_defense)

    def test_github_scout_archaeology_integration(self):
        """测试 GitHubScout 中 analyze_and_propose 与 excavate_archaeology 接口"""
        scout = GitHubScout()
        res = scout.analyze_and_propose("智能代码助手，带终端自愈与Token成本防御")
        self.assertIn("archaeology_dossiers", res)
        self.assertGreaterEqual(len(res["archaeology_dossiers"]), 1)

        arch_res = scout.excavate_archaeology("企业级智能体路由")
        self.assertEqual(arch_res["idea"], "企业级智能体路由")
        self.assertGreaterEqual(len(arch_res["dossiers"]), 1)
        self.assertIn("markdown_report", arch_res)

if __name__ == "__main__":
    unittest.main()
