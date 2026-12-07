"""
Antigravity 2.0 & Power Grid Subagent & Expert Standard Verification Suite
实证先行·先红后绿：配网基建工程领域子代理集群与执行防火墙标准契约测试
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
import json
import sys

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.subagent_manager import (
    SubagentManager,
    DEFAULT_SUBAGENTS,
    DOMAIN_SWARMS,
    StepClassifier
)
from agy_builder.expert_engine import (
    AssetFingerprinter,
    ExpertRegistry,
    DomainType
)


class TestPowerGridSubagentsAndExpertsStandard(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_grid_std_test_")
        self.proj_path = Path(self.test_dir) / "配网基建智能核验系统"
        self.proj_path.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_default_subagents_contain_grid_specialists(self):
        """1. 断言 DEFAULT_SUBAGENTS 包含配网基建五大垂直业务子代理且权限权责对等"""
        expected_specialists = [
            "doc_auditor",            # 受检工程资料结构化解析专责
            "vision_inspector",       # 现场实拍物证识别专责
            "backward_trace_analyst", # 咨询级倒推破绽审查官
            "rule_compliance_guard",  # 权威条规对标与零猜测安全门禁专责
            "dossier_synthesizer"     # 迎检综合卷宗与整改通知书编制专责
        ]
        for role in expected_specialists:
            self.assertIn(role, DEFAULT_SUBAGENTS, f"DEFAULT_SUBAGENTS 必须包含配网业务角色: {role}")
            profile = DEFAULT_SUBAGENTS[role]
            self.assertTrue(profile.get("role"), f"{role} 必须定义中文角色名称")
            self.assertTrue(profile.get("description"), f"{role} 必须定义职责描述")
            self.assertTrue(profile.get("system_prompt"), f"{role} 必须定义专属 system_prompt")

        # 权责对等断言：doc_auditor 与 dossier_synthesizer 必须赋予写与脚本执行权限以解析 docx/xlsx 并生成整改卷宗
        self.assertTrue(
            DEFAULT_SUBAGENTS["doc_auditor"].get("enable_write_tools"),
            "doc_auditor 必须开启 enable_write_tools 以运行 Python docx/COM 离线解析脚本"
        )
        self.assertTrue(
            DEFAULT_SUBAGENTS["dossier_synthesizer"].get("enable_write_tools"),
            "dossier_synthesizer 必须开启 enable_write_tools 以生成整改通知书与卷宗工件"
        )

    def test_02_domain_swarms_power_grid_has_dedicated_roles(self):
        """2. 断言 DOMAIN_SWARMS 包含 power_grid 领域，且装配配网 5 岗及质检、调研子代理"""
        self.assertIn("power_grid", DOMAIN_SWARMS, "DOMAIN_SWARMS 必须包含 power_grid 领域")
        grid_roles = DOMAIN_SWARMS["power_grid"]
        self.assertIn("doc_auditor", grid_roles)
        self.assertIn("vision_inspector", grid_roles)
        self.assertIn("backward_trace_analyst", grid_roles)
        self.assertIn("rule_compliance_guard", grid_roles)
        self.assertIn("dossier_synthesizer", grid_roles)
        self.assertIn("qa_reviewer", grid_roles)
        self.assertIn("researcher", grid_roles)

    def test_03_detect_project_domain_identifies_power_grid(self):
        """3. 断言 detect_project_domain 精准识别配网基建工程特征指纹"""
        # 场景 A: 目录名包含配网
        self.assertEqual(
            SubagentManager.detect_project_domain(self.proj_path),
            "power_grid"
        )

        # 场景 B: 目录下包含安规与基建规程文件
        other_path = Path(self.test_dir) / "substation_audit_tool"
        other_path.mkdir(parents=True, exist_ok=True)
        (other_path / "南网安规配电部分2022.pdf").write_bytes(b"%PDF-1.4 mock")
        self.assertEqual(
            SubagentManager.detect_project_domain(other_path),
            "power_grid"
        )

    def test_04_step_classifier_routes_grid_auditing_steps(self):
        """4. 断言 StepClassifier 能够将工程资料核对与安规对标自动路由至配网专业子代理"""
        # 文档资料核查
        res_doc = StepClassifier.classify_step("受检资料核实", "核实岗位安全生产职责落实情况评估表.docx")
        self.assertEqual(res_doc["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res_doc["role"], "doc_auditor")

        # 条规对标
        res_rule = StepClassifier.classify_step("安规标准对标", "对标南网安规配电部分与附录K违章条款")
        self.assertEqual(res_rule["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res_rule["role"], "rule_compliance_guard")

    def test_05_generate_subagent_runtime_rule_for_power_grid(self):
        """5. 断言生成的配网领域 GEMINI.md 规则包含配网专属 5 岗调度总则与防自导自演执行防火墙"""
        rule_text = SubagentManager.generate_subagent_runtime_rule("配网基建智能核验系统", domain="power_grid")
        self.assertIn("doc_auditor", rule_text)
        self.assertIn("rule_compliance_guard", rule_text)
        self.assertIn("backward_trace_analyst", rule_text)
        self.assertIn("vision_inspector", rule_text)
        self.assertIn("dossier_synthesizer", rule_text)
        self.assertIn("执行防火墙", rule_text)
        self.assertIn("严禁主智能体在未派发状态下连续在主线程自导自演", rule_text)


if __name__ == "__main__":
    unittest.main()
