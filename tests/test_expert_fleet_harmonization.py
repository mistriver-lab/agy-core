"""
Unit & Integration Tests for Fleet-Wide Expert Rollout & Subagent Harmonization
全域项目群多角色专家智囊团铺装与旧子代理平滑融合自动化测试
"""

import os
import sys
import json
import shutil
import tempfile
import unittest
from pathlib import Path


import pytest
pytestmark = pytest.mark.fleet
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.expert_engine import (
    LegacySubagentHarmonizer,
    ExpertHarmonizer,
    ExpertRegistry,
    DeliberationEngine
)
from agy_builder.gatekeeper import AGYGatekeeper
import agy

class FleetHarmonizationTestCase(unittest.TestCase):
    """测试全域工程专家铺装与既有子代理平滑融合"""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="agy_test_fleet_harm_"))

    def tearDown(self):
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_honglou_legacy_subagent_harmonization(self):
        """测试红楼式 4 合 1 复合审查子代理平滑解耦为 4 席独立专家"""
        # 模拟红楼工程结构与既有 subagents
        subagents_dir = self.test_dir / ".agents" / "subagents"
        subagents_dir.mkdir(parents=True)

        # 模拟 writer.json (主力执行者)
        (subagents_dir / "writer.json").write_text(json.dumps({
            "name": "creative-writer",
            "role": "长篇小说与剧情创作专家",
            "model": "inherit",
            "description": "专用于长篇文学创作与正文起草"
        }, ensure_ascii=False), encoding="utf-8")

        # 模拟 gatekeeper.json (4 合 1 挤在同一个 prompt)
        (subagents_dir / "gatekeeper.json").write_text(json.dumps({
            "name": "gold-gatekeeper-auditor",
            "role": "金牌责编与独立质检审查员",
            "system_prompt": "你是互相制衡的四个审查角色：红楼原著研究者、番茄红楼目标读者、番茄商业证据审查者、AI叙事结构审查者。你的唯一原则是‘只审不改’……"
        }, ensure_ascii=False), encoding="utf-8")

        # 执行融合识别
        res = LegacySubagentHarmonizer.detect_and_harmonize(self.test_dir)
        self.assertTrue(res["legacy_found"])
        self.assertEqual(len(res["harmonized_experts"]), 4)

        exp_ids = [e["expert_id"] for e in res["harmonized_experts"]]
        self.assertIn("honglou_lore_scholar", exp_ids)
        self.assertIn("fanqie_target_reader", exp_ids)
        self.assertIn("commercial_evidence_auditor", exp_ids)
        self.assertIn("ai_de_flavor_director", exp_ids)

        # 验证关联执行类子代理
        self.assertEqual(len(res["linked_executors"]), 1)
        self.assertEqual(res["linked_executors"][0]["name"], "creative-writer")

    def test_02_expert_harmonizer_project_scaffolding(self):
        """测试 ExpertHarmonizer 为工程落地沙箱工件"""
        subagents_dir = self.test_dir / ".agents" / "subagents"
        subagents_dir.mkdir(parents=True)
        (subagents_dir / "gatekeeper.json").write_text(json.dumps({
            "name": "gold-gatekeeper",
            "system_prompt": "你是互相制衡的四个审查角色：红楼原著研究者、番茄红楼目标读者、番茄商业证据审查者、AI叙事结构审查者"
        }, ensure_ascii=False), encoding="utf-8")

        harm_res = ExpertHarmonizer.harmonize_project(self.test_dir)
        self.assertTrue(harm_res["success"])
        self.assertTrue(harm_res["legacy_harmonized"])
        self.assertEqual(harm_res["experts_count"], 4)

        # 检查沙箱文件是否生成
        exp_dir = self.test_dir / ".agents" / "experts"
        self.assertTrue((exp_dir / "catalog.json").exists())
        self.assertTrue((exp_dir / "honglou_lore_scholar.json").exists())
        self.assertTrue((exp_dir / "fanqie_target_reader.json").exists())

    def test_03_app_adapter_integration(self):
        """测试 AppAdapter 原生调用 audit_topic 与 list_experts"""
        # 初始化沙箱
        subagents_dir = self.test_dir / ".agents" / "subagents"
        subagents_dir.mkdir(parents=True)
        (subagents_dir / "gatekeeper.json").write_text(json.dumps({
            "name": "gold-gatekeeper",
            "system_prompt": "红楼原著研究者、番茄目标读者"
        }, ensure_ascii=False), encoding="utf-8")
        ExpertHarmonizer.harmonize_project(self.test_dir)

        # 挂载应用
        app = agy.mount(self.test_dir, "test_honglou_app")
        experts = app.list_experts()
        self.assertGreaterEqual(len(experts), 3)

        # 执行议题会审
        audit_res = app.audit_topic("北静王与宝玉初次相见礼仪考据与冲突方案")
        self.assertIn("council_held", audit_res)
        self.assertTrue(audit_res["council_held"])
        self.assertGreaterEqual(len(audit_res["expert_opinions"]), 3)

    def test_04_gatekeeper_arm_experts_command(self):
        """测试 gatekeeper.arm_app_experts 物理铺装入口"""
        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT)
        arm_res = gk.arm_app_experts(str(self.test_dir))
        self.assertTrue(arm_res["success"])
        self.assertTrue(Path(arm_res["catalog_path"]).exists())

    def test_05_power_grid_harmonization(self):
        """测试电力基建工程的标准铺装"""
        (self.test_dir / "01_施工图纸").mkdir(parents=True)
        (self.test_dir / "01_施工图纸" / "line.dwg").write_text("dwg", encoding="utf-8")
        (self.test_dir / "02_安规").mkdir(parents=True)
        (self.test_dir / "02_安规" / "安规.pdf").write_text("pdf", encoding="utf-8")

        harm_res = ExpertHarmonizer.harmonize_project(self.test_dir)
        self.assertTrue(harm_res["success"])
        self.assertEqual(harm_res["experts_count"], 4)
        exp_ids = [e["expert_id"] for e in harm_res["experts"]]
        self.assertIn("safety_inspector", exp_ids)
        self.assertIn("site_foreman", exp_ids)

if __name__ == "__main__":
    unittest.main()
