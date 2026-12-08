"""
Antigravity 2.0 Project Builder - Full Self-Reflection & Knowledge Retention Tests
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
from agy_builder.github_knowledge_base import GitHubKnowledgeBase
from agy_builder.self_reflection_engine import SelfReflectionEngine
from agy_builder.test_orchestrator import MultiRoundTestOrchestrator

class TestFullReflectionAndKnowledge(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_reflect_test_")

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_github_knowledge_retention(self):
        kb_storage = Path(self.test_dir) / "test_knowledge.json"
        kb = GitHubKnowledgeBase(str(kb_storage))
        
        # 1. 记忆一个新 GitHub 开源项目亮点
        kb.remember_repo_gems(
            repo_name="vllm-project/vllm",
            category="推理加速",
            gems=["PagedAttention 内存分页管理", "连续批处理 (Continuous Batching) 调度"]
        )

        data = kb.load_knowledge()
        repo_names = [d["repo_name"] for d in data]
        self.assertIn("vllm-project/vllm", repo_names)

        # 2. 导出为 Markdown
        export_md = Path(self.test_dir) / "knowledge.md"
        kb.export_markdown_report(str(export_md))
        self.assertTrue(export_md.exists())
        content = export_md.read_text(encoding="utf-8")
        self.assertIn("PagedAttention", content)

    def test_end_to_end_project_and_self_reflection(self):
        # 1. 模拟生成一个完整项目
        config = ProjectBuildConfig(
            project_name="reflection-app",
            output_dir=self.test_dir,
            template_id="fullstack-web",
            selected_skills=["web-dev-expert", "security-auditor"],
            selected_mcp=["filesystem", "sqlite"]
        )
        generator = AntigravityProjectGenerator(config)
        gen_res = generator.generate()
        proj_path = Path(gen_res["project_path"])

        # 验证 GitHub 知识沉淀库已自动导出至 docs/github_knowledge_base.md
        self.assertTrue((proj_path / "docs" / "github_knowledge_base.md").exists())

        # 2. 在项目中模拟写入真实的智能体踩坑运行日志（包含 Windows 编码和数据库异常）
        logs_dir = proj_path / ".gemini" / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        with open(logs_dir / "agent_session.log", "w", encoding="utf-8") as lf:
            lf.write("Error: UnicodeEncodeError: 'gbk' codec can't encode character in position 0\n")
            lf.write("OperationalError: no such table: orders\n")
            lf.write("Security Alert: [安全拦截] command blocked: rm -rf /var/data\n")

        # 3. 触发智能体自我反思与认知复盘引擎
        reflector = SelfReflectionEngine(str(proj_path))
        reflection_res = reflector.reflect_and_learn()

        self.assertEqual(reflection_res["status"], "success")
        self.assertGreaterEqual(reflection_res["reflections_count"], 3)
        self.assertTrue(Path(reflection_res["report_file"]).exists())

        # 4. 验证 GEMINI.md 规则库已被自动内化修正
        gemini_rule = (proj_path / ".agents" / "rules" / "GEMINI.md").read_text(encoding="utf-8")
        self.assertIn("运行日志自我反思进化规则", gemini_rule)
        self.assertIn("UTF-8", gemini_rule)

        # 5. 执行多轮自动化回归测试，确保项目依旧健康且完备
        orchestrator = MultiRoundTestOrchestrator(str(proj_path))
        multi_test_res = orchestrator.run_all_rounds()
        self.assertTrue(multi_test_res["total_passed"])

if __name__ == "__main__":
    unittest.main()
