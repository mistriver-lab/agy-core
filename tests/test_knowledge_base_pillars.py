"""
Antigravity 2.0 Project Builder - GitHub Knowledge Base Pillars Unit Tests
验证 6 大 AI SE 顶尖流派的完整持久化、避坑模式检索与 Markdown 导出功能
"""
import unittest
import tempfile
import shutil
from pathlib import Path
import sys

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.github_knowledge_base import GitHubKnowledgeBase

class TestKnowledgeBasePillars(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_kb_test_")
        self.kb_file = Path(self.test_dir) / "test_kb.json"
        self.kb = GitHubKnowledgeBase(storage_path=str(self.kb_file))

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_default_ai_se_pillars_loaded(self):
        """测试知识库初始化时已包含 AI SE 核心流派"""
        data = self.kb.load_knowledge()
        repo_names = [item["repo_name"] for item in data]
        
        expected_pillars = [
            "geekan/MetaGPT",
            "princeton-nlp/SWE-agent",
            "Aider-AI/aider",
            "All-Hands-AI/OpenHands",
            "microsoft/LLMLingua",
            "langchain-ai/langgraph",
            "INK-Q/agy-fast"
        ]
        for pillar in expected_pillars:
            self.assertIn(pillar, repo_names, f"知识库中应包含经典流派: {pillar}")

    def test_find_by_primitive(self):
        """测试按技术积木分类检索"""
        orchestration_gems = self.kb.find_by_primitive("orchestration")
        self.assertGreaterEqual(len(orchestration_gems), 2)
        names = [g["repo_name"] for g in orchestration_gems]
        self.assertIn("geekan/MetaGPT", names)

    def test_pitfalls_avoidance_lookup(self):
        """测试获取开源避坑指南"""
        pitfalls = self.kb.get_pitfalls_avoidance("SWE-agent")
        self.assertGreaterEqual(len(pitfalls), 1)
        self.assertTrue(any("避免" in p for p in pitfalls))

    def test_export_markdown_report(self):
        """测试导出格式化 Markdown 知识库报告"""
        export_path = Path(self.test_dir) / "output_knowledge.md"
        self.kb.export_markdown_report(str(export_path))
        self.assertTrue(export_path.exists())
        content = export_path.read_text(encoding="utf-8")
        self.assertIn("geekan/MetaGPT", content)
        self.assertIn("核心架构模式", content)
        self.assertIn("规避的致命缺陷", content)

if __name__ == "__main__":
    unittest.main()
