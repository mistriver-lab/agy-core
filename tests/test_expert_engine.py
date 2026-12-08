"""
Unit and Integration Tests for Antigravity Domain Expert Swarm & Deliberation Engine
反重力多角色专家智囊团与背靠背盲审中枢全面自动化测试
"""

import os
import sys
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.expert_engine import (
    AssetFingerprinter,
    ExpertRegistry,
    ComplexityGate,
    DeliberationEngine,
    LessonsLearnedFeed,
    DomainType,
    ComplexityLevel
)
import agy

class ExpertEngineTestCase(unittest.TestCase):
    """专家智囊团全生命周期与盲审机制测试"""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="agy_test_expert_"))

    def tearDown(self):
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_asset_fingerprinter_power_grid(self):
        """测试电力基建类资产特征识别与专家推荐"""
        # 模拟电力工程文件结构 (DWG, 安规, GIS, 数据库)
        (self.test_dir / "01_施工图纸").mkdir(parents=True)
        (self.test_dir / "01_施工图纸" / "line_drawing.dwg").write_text("dummy dwg", encoding="utf-8")
        (self.test_dir / "02_安规标准").mkdir(parents=True)
        (self.test_dir / "02_安规标准" / "南网2025安规标准.pdf").write_text("dummy pdf", encoding="utf-8")
        (self.test_dir / "03_GIS数据").mkdir(parents=True)
        (self.test_dir / "03_GIS数据" / "tower_line.db").write_text("dummy db", encoding="utf-8")

        scan = AssetFingerprinter.scan(self.test_dir)
        self.assertEqual(scan["domain"], DomainType.POWER_GRID.value)
        self.assertGreater(scan["confidence"], 0.5)
        self.assertIn("cad_dwg", scan["matched_assets"])
        self.assertGreater(len(scan["matched_assets"]["cad_dwg"]), 0)

        experts = AssetFingerprinter.propose_experts(self.test_dir)
        self.assertEqual(len(experts), 4)
        exp_ids = [e["expert_id"] for e in experts]
        self.assertIn("safety_inspector", exp_ids)
        self.assertIn("site_foreman", exp_ids)
        self.assertIn("cost_auditor", exp_ids)
        self.assertIn("owner_coordinator", exp_ids)

        # 验证知识自动挂载
        safety_exp = next(e for e in experts if e["expert_id"] == "safety_inspector")
        self.assertTrue(any("安规" in km for km in safety_exp["knowledge_mounts"]))

    def test_02_asset_fingerprinter_novel_and_software(self):
        """测试长篇小说与软件开发领域的专家自适应推导"""
        # 小说项目目录
        novel_dir = self.test_dir / "小说项目"
        novel_dir.mkdir(parents=True)
        (novel_dir / "第一卷_第1章.txt").write_text("正文内容", encoding="utf-8")
        (novel_dir / "全书大纲与设定.md").write_text("大纲内容", encoding="utf-8")

        scan_novel = AssetFingerprinter.scan(novel_dir)
        self.assertEqual(scan_novel["domain"], DomainType.NOVEL_CREATION.value)
        novel_experts = AssetFingerprinter.propose_experts(novel_dir)
        novel_ids = [e["expert_id"] for e in novel_experts]
        self.assertIn("plot_pacing_reviewer", novel_ids)
        self.assertIn("character_consistency_auditor", novel_ids)
        self.assertIn("toxic_reader_critic", novel_ids)

        # 软件系统目录
        code_dir = self.test_dir / "代码项目"
        code_dir.mkdir(parents=True)
        (code_dir / "main.py").write_text("print('hello')", encoding="utf-8")
        (code_dir / "package.json").write_text("{}", encoding="utf-8")

        scan_code = AssetFingerprinter.scan(code_dir)
        self.assertEqual(scan_code["domain"], DomainType.SOFTWARE_DEV.value)
        code_experts = AssetFingerprinter.propose_experts(code_dir)
        self.assertTrue(any("architect" in e["expert_id"] or "implementer" in e["expert_id"] for e in code_experts))

    def test_03_expert_registry_sandbox_isolation(self):
        """测试专家注册表在工程私有 .agents/experts/ 的沙箱生命周期管理"""
        catalog = ExpertRegistry.init_experts(self.test_dir)
        self.assertGreater(catalog["experts_count"], 0)

        exp_dir = self.test_dir / ".agents" / "experts"
        self.assertTrue((exp_dir / "catalog.json").exists())

        # 读取专家列表
        cur_experts = ExpertRegistry.list_experts(self.test_dir)
        self.assertEqual(len(cur_experts), catalog["experts_count"])

        # 追加新专家
        new_expert = {
            "expert_id": "geotech_specialist",
            "name": "岩土工程地勘特约专家",
            "tension_axis": "实操与工艺实施轴",
            "scope": "查明孤石与暗河走向",
            "knowledge_mounts": ["地勘勘探报告.pdf"],
            "veto_rules": ["缺少静力触探报告一票否决"]
        }
        res_add = ExpertRegistry.add_expert(self.test_dir, new_expert)
        self.assertEqual(res_add["experts_count"], catalog["experts_count"] + 1)
        self.assertTrue((exp_dir / "geotech_specialist.json").exists())

        # 移除专家
        del_ok = ExpertRegistry.remove_expert(self.test_dir, "geotech_specialist")
        self.assertTrue(del_ok)
        self.assertFalse((exp_dir / "geotech_specialist.json").exists())
        self.assertEqual(len(ExpertRegistry.list_experts(self.test_dir)), catalog["experts_count"])

    def test_04_complexity_gate_stratification(self):
        """测试复杂度分流门禁 (L1极速直答 / L2单专精 / L3联合会审)"""
        # L1: 事实速查
        res_l1 = ComplexityGate.evaluate("N12 塔的经纬度坐标是多少？")
        self.assertEqual(res_l1["level"], ComplexityLevel.L1_FAST_FACT.value)
        self.assertFalse(res_l1["should_spawn_council"])

        # L2: 单一日常查询
        res_l2 = ComplexityGate.evaluate("请把这篇会议纪要的第二段语句润色一下")
        self.assertEqual(res_l2["level"], ComplexityLevel.L2_SINGLE_EXPERT.value)
        self.assertFalse(res_l2["should_spawn_council"])

        # L3: 重大高危与复合方案
        res_l3 = ComplexityGate.evaluate("N43 电缆顶管穿越公路现场施工方案与危大工程交底")
        self.assertEqual(res_l3["level"], ComplexityLevel.L3_PANEL_DELIBERATION.value)
        self.assertTrue(res_l3["should_spawn_council"])

    def test_05_deliberation_engine_blind_audit_and_fork(self):
        """测试背靠背独立盲审协议、强制挑刺与决策分叉"""
        # 初始化专家库
        ExpertRegistry.init_experts(self.test_dir)

        # L1 议题不开启全员开会
        res_fast = DeliberationEngine.audit(self.test_dir, "经纬度是多少")
        self.assertFalse(res_fast["council_held"])
        self.assertEqual(res_fast["mode"], "FAST_FACT")

        # L3 高危重大议题开启背靠背盲审
        topic = "N43 电缆顶管地下孤石破岩与泥浆回拖施工方案会审"
        audit_res = DeliberationEngine.audit(self.test_dir, topic)
        self.assertTrue(audit_res["council_held"])
        self.assertEqual(audit_res["mode"], "PANEL_DELIBERATION")
        self.assertGreaterEqual(audit_res["participants_count"], 3)

        # 验证强制挑刺配额 (Devil's Advocate)
        for op in audit_res["expert_opinions"]:
            self.assertIn("key_findings", op)
            self.assertGreater(len(op["key_findings"]), 0)
            self.assertIn("raised_vetos", op)

        # 验证提炼博弈冲突点
        self.assertGreater(len(audit_res["conflicts"]), 0)
        self.assertIn("施工实操工期 vs 安全红线停工卡控", audit_res["conflicts"][0]["tension"])

        # 验证输出决策分叉卡 (Decision Fork)
        self.assertGreater(len(audit_res["decision_forks"]), 0)
        fork = audit_res["decision_forks"][0]
        self.assertIn("option_a", fork)
        self.assertIn("option_b", fork)

        # 验证联合交底表
        self.assertGreater(len(audit_res["handover_table"]), 0)

    def test_06_lessons_learned_feed_and_veto_self_healing(self):
        """测试现场实战意外反馈与专家否决规则自愈沉淀"""
        (self.test_dir / "01_施工图纸").mkdir(parents=True, exist_ok=True)
        (self.test_dir / "01_施工图纸" / "line.dwg").write_text("dwg", encoding="utf-8")
        ExpertRegistry.init_experts(self.test_dir)
        incident = "N43工作坑机械开挖时，现场意外挖出地下未标明的老旧自来水铸铁管"
        learned_rule = "严禁在未组织管线物探雷达全域盲扫与人工探沟交底前擅自机械开挖"


        feed_res = LessonsLearnedFeed.record_incident(
            self.test_dir,
            expert_id="site_foreman",
            incident=incident,
            new_veto_rule=learned_rule
        )
        self.assertTrue(feed_res["success"])
        self.assertEqual(feed_res["total_lessons_count"], 1)

        # 验证专家的 veto_rules 是否成功自愈追加
        experts = ExpertRegistry.list_experts(self.test_dir)
        foreman = next(e for e in experts if e["expert_id"] == "site_foreman")
        self.assertIn(learned_rule, foreman["veto_rules"])

    def test_07_agy_top_level_api_integration(self):
        """测试 agy 顶级系统 API 的无缝集成调用"""
        # 测试 discover_experts
        experts = agy.discover_experts(self.test_dir)
        self.assertIsInstance(experts, list)
        self.assertGreater(len(experts), 0)

        # 测试 audit_topic
        audit_res = agy.audit_topic("N43 电缆顶管深基坑开挖施工方案", project_path=self.test_dir)
        self.assertIn("council_held", audit_res)

        # 测试 list_experts
        listed = agy.list_experts(self.test_dir)
        self.assertGreater(len(listed), 0)

        # 测试 record_lesson
        l_res = agy.record_lesson(
            expert_id=listed[0]["expert_id"],
            incident="测试现场微小渗漏",
            new_veto_rule="必须配备双备用水泵并联排水",
            project_path=self.test_dir
        )
        self.assertTrue(l_res["success"])

if __name__ == "__main__":
    unittest.main()
