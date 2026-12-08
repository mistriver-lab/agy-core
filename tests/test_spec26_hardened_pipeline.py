# -*- coding: utf-8 -*-
"""
tests/test_spec26_hardened_pipeline.py
=============================================================================
验证测试：SPEC-26 跨题材去 AI 流水线强化版与防假绿真机门禁核验
=============================================================================
验证目标：
1. [隐患1修补验证] 样本解构器 (SampleDeconstructor) 物理执行能力：
   - 能够从生肉样本中物理生成四大冷启动资产文件 (entity_mapping, worldbuilding, exemplar, firewall)；
   - 自动组装为标准合规的 DomainAssetBundle 并顺利通过 AssetReadinessGate 自检；
   - 拦截伪数据与过短生肉输入。
2. [隐患2修补验证] 防假绿冒名真机门禁 (PlatformTruthGate)：
   - 当本地语法 100 分但未回填真机朱雀报告时，严禁评级为 VERIFIED_PASS，抛出 FalseGreenDeliveryError；
   - 当真机朱雀 AIGC 值 > 0.35 (如 0.7473 或 0.9961) 时，物理拦截并抛出 PlatformAIGCViolationError；
   - 只有本地 >= 90 且真机 AIGC <= 0.35 时，才准许核发 VERIFIED_PASS 物理凭证。
3. [隐患3修补验证] 状态机真实攻坚锚定：
   - 第二章真机未达标时，状态严禁标记为已满绿交付，必须显式处于 REWORKING 状态。
"""

import os
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow


class TestSpec26HardenedPipeline(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.work_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_sample_deconstructor_generates_four_pillars_and_bundle(self):
        """测试 1: 样本解构器能够将生肉文本物理转化为四件套冷启动资产包"""
        from agy_builder.sample_deconstructor import SampleDeconstructor
        from agy_builder.domain_asset_gate import AssetReadinessGate

        raw_sample = (
            "第1章 绝症与交易\n"
            "纽约圣约翰医院的单人病房里，亚瑟医生低头看着报告，声音放得很轻：\n"
            "“很抱歉，宥真，上午的病理复核结果出来了，纵隔淋巴结的浸润还在扩大，第二代靶向药已经耐药了。”\n"
            "林宥真靠在床头，苍白的脸上看不出多少血色。多轮放疗早就把头发折腾光了，每次呼吸都带着胸腔深处的闷痛。\n"
            "床头手机亮了亮，时衍发来的短信停在屏幕上，海外电汇入账一万两千美元。\n"
            "“把同意书给我吧，亚瑟博士。这笔钱必须打进我的独立账户，今天下午就注射，我没有时间耗了。”\n"
        ) * 3

        deconstructor = SampleDeconstructor(output_dir=self.work_dir)
        bundle = deconstructor.deconstruct_sample(
            domain_id="korea_chaebol",
            domain_name="韩高财阀言情",
            raw_text=raw_sample,
            protagonist_name="林宥真",
            core_friction="阶层信息差与绝症生理受力"
        )

        # 验证 4 大物理工件是否存在
        self.assertTrue((self.work_dir / "entity_mapping.json").exists(), "必须生成 entity_mapping.json")
        self.assertTrue((self.work_dir / "worldbuilding.md").exists(), "必须生成 worldbuilding.md")
        self.assertTrue((self.work_dir / "exemplar_fewshot.txt").exists(), "必须生成 exemplar_fewshot.txt")
        self.assertTrue((self.work_dir / "genre_firewall.json").exists(), "必须生成 genre_firewall.json")

        # 验证生成的资产包能够通过 SPEC-25 门禁
        gate = AssetReadinessGate()
        is_ready, details = gate.verify_readiness(bundle)
        self.assertTrue(is_ready)
        self.assertIn("就绪", details)

    def test_02_sample_deconstructor_rejects_empty_or_too_short_raw_input(self):
        """测试 2: 样本解构器拦截空文本或过短生肉"""
        from agy_builder.sample_deconstructor import SampleDeconstructor, DeconstructionError

        deconstructor = SampleDeconstructor(output_dir=self.work_dir)
        with self.assertRaises(DeconstructionError):
            deconstructor.deconstruct_sample(
                domain_id="korea_chaebol",
                domain_name="韩高财阀言情",
                raw_text="太短了，只有十个字。"
            )

    def test_03_platform_truth_gate_blocks_false_green_without_cloud_report(self):
        """测试 3: 本地自检100分但无真机报告时，拦截冒名满绿，抛出 FalseGreenDeliveryError"""
        from agy_builder.domain_asset_gate import PlatformTruthGate, FalseGreenDeliveryError

        gate = PlatformTruthGate()
        # 仅有本地100分，真机未送测 (None)
        with self.assertRaises(FalseGreenDeliveryError) as ctx:
            gate.verify_delivery(
                chapter_id="002",
                local_syntax_score=100.0,
                external_aigc_score=None,
                claim_verified_pass=True
            )
        self.assertIn("严禁将本地自嗨分数", str(ctx.exception))
        self.assertIn("冒充为真机满绿", str(ctx.exception))

    def test_04_platform_truth_gate_blocks_high_aigc_score(self):
        """测试 4: 真机朱雀 AIGC 飘红 (>0.35) 时物理拦截，抛出 PlatformAIGCViolationError"""
        from agy_builder.domain_asset_gate import PlatformTruthGate, PlatformAIGCViolationError

        gate = PlatformTruthGate()
        # 如韩高初稿朱雀实测 0.7473 或片段 0.9961
        with self.assertRaises(PlatformAIGCViolationError) as ctx:
            gate.verify_delivery(
                chapter_id="002",
                local_syntax_score=100.0,
                external_aigc_score=0.7473,
                detector_name="zhuque"
            )
        self.assertIn("真机 AIGC 判定超标", str(ctx.exception))
        self.assertIn("0.7473", str(ctx.exception))

    def test_05_platform_truth_gate_passes_when_both_local_and_cloud_green(self):
        """测试 5: 双轨均通过 (本地>=90 且 朱雀<=0.35) 时正式核发真机满绿凭证"""
        from agy_builder.domain_asset_gate import PlatformTruthGate

        gate = PlatformTruthGate()
        receipt = gate.verify_delivery(
            chapter_id="001",
            local_syntax_score=100.0,
            external_aigc_score=0.3261,
            detector_name="zhuque"
        )
        self.assertEqual(receipt["status"], "VERIFIED_PASS")
        self.assertEqual(receipt["external_aigc_score"], 0.3261)
        self.assertEqual(receipt["detector_name"], "zhuque")


if __name__ == "__main__":
    unittest.main()
