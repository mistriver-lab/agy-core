"""
Antigravity 2.0 Project Builder - GitHub Scout Abstraction Engine Unit Tests
测试语义积木逆向抽象、离线范式对标与全维度采纳建议生成
"""
import unittest
from pathlib import Path
import sys

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.github_scout import GitHubScout, CURATED_ARCHETYPES

class TestScoutAbstraction(unittest.TestCase):
    def setUp(self):
        self.scout = GitHubScout()

    def test_primitive_extraction_complex_agent(self):
        """测试复杂智能体需求能否准确逆向拆解为底层技术积木"""
        idea = "我想做一个自动化多智能体协作系统，支持命令行终端测试与错误自修复，防止Token费用超标"
        primitives = self.scout.extract_primitives(idea)
        
        primitive_ids = [p["primitive_id"] for p in primitives]
        self.assertIn("orchestration", primitive_ids, "应识别出多智能体协作与SOP")
        self.assertIn("execution_aci", primitive_ids, "应识别出终端闭环与自修复")
        self.assertIn("token_guard_context", primitive_ids, "应识别出Token熔断与成本防御")

    def test_curated_archetypes_integrity(self):
        """测试内置的全球 AI SE 顶尖流派完整性"""
        expected_keys = [
            "geekan/MetaGPT",
            "princeton-nlp/SWE-agent",
            "All-Hands-AI/OpenHands",
            "Aider-AI/aider",
            "microsoft/LLMLingua",
            "langchain-ai/langgraph"
        ]
        for key in expected_keys:
            self.assertIn(key, CURATED_ARCHETYPES)
            archetype = CURATED_ARCHETYPES[key]
            self.assertGreater(archetype["stars"], 5000)
            self.assertIn("adoptable_aspects", archetype)
            self.assertIn("core_gems", archetype)

    def test_offline_fallback_matching(self):
        """测试离线/断网时能否智能对标顶级开源范式，绝不返回空"""
        results = self.scout._match_fallback_archetypes("agent terminal loop", limit=3)
        self.assertGreaterEqual(len(results), 1)
        full_names = [r["full_name"] for r in results]
        # 终端自愈应命中 SWE-agent 或 OpenHands
        self.assertTrue(any("SWE-agent" in n or "OpenHands" in n for n in full_names))

    def test_analyze_and_propose_end_to_end(self):
        """测试端到端分析与采纳建议输出"""
        res = self.scout.analyze_and_propose("反重力工程构建器，具备上下文熔断与快照自愈", "")
        self.assertEqual(res["user_idea"], "反重力工程构建器，具备上下文熔断与快照自愈")
        self.assertGreaterEqual(len(res["extracted_primitives"]), 2)
        self.assertGreaterEqual(len(res["adoption_points"]), 1)
        
        # 验证采纳点包含高质量架构洞察
        first_adoption = res["adoption_points"][0]
        self.assertIn("repo_name", first_adoption)
        self.assertIn("adoptable_aspects", first_adoption)
        self.assertGreaterEqual(len(first_adoption["adoptable_aspects"]), 1)

if __name__ == "__main__":
    unittest.main()
