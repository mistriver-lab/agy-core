# -*- coding: utf-8 -*-
"""
tests/test_domain_asset_readiness_gate.py
=============================================================================
验证测试：SPEC-25 领域资产包契约、开新业务就绪度门禁与动态上下文装配
=============================================================================
测试目标：
1. 领域资产包 (DomainAssetBundle) 强类型契约校验与自检；
2. 资产就绪度门禁 (AssetReadinessGate)：缺少黄金基因样本 (Few-Shot) 时内核级硬阻断抛出 AssetReadinessError；
3. 伪样本拦截：占位符 (TODO/未提供)、超短文本 (<100字) 敏感拦截；
4. 动态上下文装配器 (ContextAssembler)：彻底消除 if-else 硬编码，实现跨领域热插拔；
5. 多领域隔离断言：领域 A (高武) 与领域 B (言情) 资产装配互不干扰、零交叉污染。
"""

import os
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

class TestDomainAssetReadinessGate(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_missing_exemplar_raises_asset_readiness_error(self):
        """测试 1: 缺少黄金基因样本时，门禁强制硬阻断，抛出 AssetReadinessError，严禁 0 资产裸跑"""
        from agy_builder.domain_asset_gate import DomainAssetBundle, AssetReadinessGate, AssetReadinessError

        bundle = DomainAssetBundle(
            domain_id="korea_chaebol",
            domain_name="韩高财阀言情",
            exemplar_path=self.base_path / "non_existent_fewshot.txt"
        )
        gate = AssetReadinessGate()
        
        with self.assertRaises(AssetReadinessError) as ctx:
            gate.verify_readiness(bundle)
        self.assertIn("缺少专属黄金基因样本", str(ctx.exception))
        self.assertIn("korea_chaebol", str(ctx.exception))

    def test_02_placeholder_or_too_short_exemplar_rejected(self):
        """测试 2: 占位符或字数过短的虚假样本被门禁敏锐拦截"""
        from agy_builder.domain_asset_gate import DomainAssetBundle, AssetReadinessGate, AssetReadinessError

        # 占位符情况
        placeholder_file = self.base_path / "placeholder.txt"
        placeholder_file.write_text("TODO: 后续补充言情范本", encoding="utf-8")
        
        bundle = DomainAssetBundle(
            domain_id="korea_chaebol",
            domain_name="韩高财阀言情",
            exemplar_path=placeholder_file
        )
        gate = AssetReadinessGate()

        with self.assertRaises(AssetReadinessError) as ctx:
            gate.verify_readiness(bundle)
        self.assertIn("占位符", str(ctx.exception))

        # 过短样本情况 (< 100 字符)
        short_file = self.base_path / "short.txt"
        short_file.write_text("她走进了病房。医生摇了摇头。", encoding="utf-8")
        bundle_short = DomainAssetBundle(
            domain_id="korea_chaebol",
            domain_name="韩高财阀言情",
            exemplar_path=short_file
        )
        with self.assertRaises(AssetReadinessError) as ctx:
            gate.verify_readiness(bundle_short)
        self.assertIn("过短", str(ctx.exception))

    def test_03_valid_exemplar_passes_readiness_gate(self):
        """测试 3: 真实合格的高质量黄金样本顺利通过门禁"""
        from agy_builder.domain_asset_gate import DomainAssetBundle, AssetReadinessGate

        valid_file = self.base_path / "korea_samples_fewshot.txt"
        sample_text = (
            "纽约圣约翰医院的单人病房里，亚瑟医生低头看着报告，声音放得很轻：“很抱歉，宥真，上午的病理复核结果出来了，"
            "纵隔淋巴结的浸润还在扩大，第二代靶向药已经耐药了。以医院现有的手段，没办法再控制肿瘤扩散了。”\n"
            "林宥真靠在摇高的床头，苍白的脸上看不出多少血色。多轮放疗早就把她的头发折腾光了，每次呼吸都带着胸腔深处的闷痛。"
            "她把目光从医生脸上移开，看向白茫茫的天花板，哑着嗓子问道：“亚瑟博士，直说吧，我还剩多少时间？”"
        )
        valid_file.write_text(sample_text, encoding="utf-8")

        bundle = DomainAssetBundle(
            domain_id="korea_chaebol",
            domain_name="韩高财阀言情",
            exemplar_path=valid_file
        )
        gate = AssetReadinessGate()
        is_ready, details = gate.verify_readiness(bundle)
        self.assertTrue(is_ready)
        self.assertIn("就绪", details)

    def test_04_dynamic_context_assembler_eliminates_if_else(self):
        """测试 4: 动态装配器彻底消除 if-else 硬编码，按需拼装领域资产"""
        from agy_builder.domain_asset_gate import DomainAssetBundle, ContextAssembler

        # 创建高武领域
        gaowu_file = self.base_path / "gaowu_fewshot.txt"
        gaowu_file.write_text("苏白一拳轰碎了黑石擂台的围栏，暴喝一声：“下一位！”" * 5, encoding="utf-8")
        bundle_gaowu = DomainAssetBundle(
            domain_id="gaowu_subai",
            domain_name="高武废土",
            exemplar_path=gaowu_file
        )

        # 创建言情领域
        korea_file = self.base_path / "korea_fewshot.txt"
        korea_file.write_text("林宥真静静地签下临床试验同意书，字迹平稳克制。" * 5, encoding="utf-8")
        bundle_korea = DomainAssetBundle(
            domain_id="korea_chaebol",
            domain_name="韩高财阀",
            exemplar_path=korea_file
        )

        assembler = ContextAssembler()
        base_instruction = "你是一位顶级小说写作助手。"
        outline = "【大纲】：主角面临抉择。"

        # 装配高武
        prompt_gaowu = assembler.assemble_prompt(base_instruction, bundle_gaowu, outline)
        self.assertIn("苏白一拳轰碎", prompt_gaowu)
        self.assertNotIn("林宥真静静地", prompt_gaowu)

        # 装配言情
        prompt_korea = assembler.assemble_prompt(base_instruction, bundle_korea, outline)
        self.assertIn("林宥真静静地", prompt_korea)
        self.assertNotIn("苏白一拳轰碎", prompt_korea)

    def test_05_registry_prevents_unregistered_domain_execution(self):
        """测试 5: 注册中心对未注册或非法领域提供安全防呆拦截"""
        from agy_builder.domain_asset_gate import DomainAssetRegistry, AssetReadinessError

        registry = DomainAssetRegistry()
        with self.assertRaises(AssetReadinessError) as ctx:
            registry.get_bundle("unknown_domain")
        self.assertIn("未注册", str(ctx.exception))

    def test_06_gatekeeper_cli_check_domain(self):
        """测试 6: gatekeeper CLI check-domain 命令能够物理执行门禁核验与阻断"""
        from agy_builder.gatekeeper import main

        # 1. 成功测试
        good_file = self.base_path / "good.txt"
        good_file.write_text("这是合格的黄金样本。" * 15, encoding="utf-8")
        exit_code = main(["check-domain", "--domain", "test_domain", "--exemplar", str(good_file)])
        self.assertEqual(exit_code, 0)

        # 2. 失败阻断测试 (文件不存在)
        exit_code_fail = main(["check-domain", "--domain", "fail_domain", "--exemplar", str(self.base_path / "missing.txt")])
        self.assertEqual(exit_code_fail, 1)


if __name__ == "__main__":
    unittest.main()
