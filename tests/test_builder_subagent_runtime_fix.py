"""
Antigravity 2.0 & Builder Subagent Swarm Runtime Fix Verification Suite
实证先行·先红后绿：构建器本体子代理集群工序分流、领域精准识别与防旁路门禁测试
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

from agy_builder.subagent_manager import (
    SubagentManager,
    DEFAULT_SUBAGENTS,
    DOMAIN_SWARMS,
    StepClassifier,
    SubagentExecutionGate
)


class TestBuilderSubagentRuntimeFix(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_builder_subagent_test_")
        self.mother_ship_path = root_dir

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_detect_project_domain_excludes_tests_and_identifies_builder(self):
        """1. 断言 detect_project_domain 排除 tests 目录并将母港精准识别为 software"""
        # 场景 A: 母港本身 (虽然 tests/ 下有各类领域的测试用例) 必须识别为 software
        detected_mother = SubagentManager.detect_project_domain(self.mother_ship_path)
        self.assertEqual(
            detected_mother,
            "software",
            f"母港工程【项目构建器】必须被精准识别为 software，而不是被误判为: {detected_mother}"
        )

        # 场景 B: 普通工程根目录下若仅在 tests/ 中包含配网或文学 mock 文件，不得影响根工程判定
        mock_proj = Path(self.test_dir) / "clean_software_project"
        mock_proj.mkdir(parents=True, exist_ok=True)
        (mock_proj / "src").mkdir(parents=True, exist_ok=True)
        (mock_proj / "src" / "main.py").write_text("print('hello')", encoding="utf-8")
        
        # 在 tests 目录下放入容易引起误判的测试文件
        mock_tests = mock_proj / "tests"
        mock_tests.mkdir(parents=True, exist_ok=True)
        (mock_tests / "test_power_grid_audit.py").write_text("# mock grid test", encoding="utf-8")
        (mock_tests / "test_novel_chapter.py").write_text("# mock novel test", encoding="utf-8")

        detected_mock = SubagentManager.detect_project_domain(mock_proj)
        self.assertEqual(
            detected_mock,
            "software",
            "测试套件目录 (tests/) 中的文件必须被排除，不得污染工程真实领域识别"
        )

    def test_02_step_classifier_routes_software_coder(self):
        """2. 断言 StepClassifier 精准识别全栈核心开发工序并强制派发 coder (fullstack-coder)"""
        # 测试编码与复杂实现工序
        res_coder1 = StepClassifier.classify_step("核心代码编写", "实现底层调度引擎与算法模块")
        self.assertEqual(res_coder1["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res_coder1["role"], "coder")
        self.assertEqual(res_coder1["model_tier"], "inherit")

        res_coder2 = StepClassifier.classify_step("工程重构", "重构核心模块与接口契约")
        self.assertEqual(res_coder2["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res_coder2["role"], "coder")

    def test_03_step_classifier_routes_ui_and_doc(self):
        """3. 断言 StepClassifier 能够将前端交互与文档复盘工序精准派发给 ui_visualizer 与 doc_writer"""
        # 前端交互与生成式 UI 工序
        res_ui = StepClassifier.classify_step("生成式UI开发", "设计开发交互式仪表盘与前端组件")
        self.assertEqual(res_ui["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res_ui["role"], "ui_visualizer")
        self.assertEqual(res_ui["model_tier"], "flash")

        # 文档与复盘总结工序
        res_doc = StepClassifier.classify_step("复盘总结编制", "自动生成 Markdown 架构文档与更新日志")
        self.assertEqual(res_doc["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res_doc["role"], "doc_writer")
        self.assertEqual(res_doc["model_tier"], "flash_lite")

    def test_04_execution_gate_intercepts_coder_bypass(self):
        """4. 断言工序门禁能够有效拦截 coder 核心工序的自导自演旁路"""
        step_coder = StepClassifier.classify_step("核心模块编写", "落地实现全栈代码")
        self.assertEqual(step_coder["execution_mode"], "MUST_SUBAGENT")

        # 违规：主智能体自写代码，未调用 invoke_subagent
        fake_calls = ["view_file", "write_to_file", "run_command"]
        gate_res = SubagentExecutionGate.validate_execution(step_coder, fake_calls)
        self.assertFalse(gate_res["passed"])
        self.assertEqual(gate_res["violation"], "MONOLOGUE_BYPASS")

        # 合规：真实调用 invoke_subagent
        valid_calls = ["invoke_subagent", "manage_task"]
        gate_valid = SubagentExecutionGate.validate_execution(step_coder, valid_calls)
        self.assertTrue(gate_valid["passed"])

    def test_05_runtime_definitions_software_full_coverage(self):
        """5. 断言母港 software 领域运行时输出具备 6 席完整子代理参数定义"""
        mgr = SubagentManager(str(self.mother_ship_path))
        defs = mgr.get_runtime_definitions(domain="software")
        self.assertEqual(len(defs), 6)
        names = [d["name"] for d in defs]
        self.assertIn("system-architect", names)
        self.assertIn("fullstack-coder", names)
        self.assertIn("qa-and-security-auditor", names)
        self.assertIn("github-and-code-researcher", names)
        self.assertIn("doc-and-reflection-writer", names)
        self.assertIn("generative-ui-visualizer", names)


if __name__ == "__main__":
    unittest.main()
