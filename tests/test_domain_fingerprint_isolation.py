import os
import shutil
import tempfile
import unittest
from pathlib import Path

from agy_builder.expert_engine import AssetFingerprinter, DomainType, LegacySubagentHarmonizer
from agy_builder.subagent_manager import SubagentManager


class TestDomainFingerprintIsolation(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_domain_iso_")
        self.proj_dir = Path(self.test_dir) / "假装财阀二代"
        self.proj_dir.mkdir(parents=True)

        # 模拟 1 个章节正文 (英文命名 chapter_001.txt)
        chapters_dir = self.proj_dir / "chapters"
        chapters_dir.mkdir()
        (chapters_dir / "chapter_001.txt").write_text("第一章 财阀归来，天凉王破。", encoding="utf-8")

        # 模拟 .agents/.snapshots 下存在 100 个历史 python 框架备份文件
        snap_backup = self.proj_dir / ".agents" / ".snapshots" / "snap_123" / "backup"
        snap_backup.mkdir(parents=True)
        for i in range(50):
            (snap_backup / f"framework_code_{i}.py").write_text("def run(): pass", encoding="utf-8")

        # 模拟根目录下仅有的 2 个引导脚本
        (self.proj_dir / "novel.py").write_text("print('novel')", encoding="utf-8")
        (self.proj_dir / "config.py").write_text("DEBUG=True", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_fingerprint_ignores_snapshots_directory(self):
        """验证资产指纹扫描器彻底忽略 .snapshots 目录中的源码"""
        res = AssetFingerprinter.scan(self.proj_dir)
        source_files = res["matched_assets"]["source_code"]
        # source_code 绝不应该包含来自 .snapshots 的 50 个文件
        snapshot_sources = [f for f in source_files if ".snapshots" in f]
        self.assertEqual(len(snapshot_sources), 0, f"发现泄漏的快照源码: {snapshot_sources}")
        self.assertLessEqual(len(source_files), 5, f"源码文件数异常超标: {len(source_files)}")

    def test_chapter_and_chaebol_domain_classification(self):
        """验证英文 chapter 命名与财阀流派被精准判定为小说创作"""
        res = AssetFingerprinter.scan(self.proj_dir)
        self.assertEqual(res["domain"], DomainType.NOVEL_CREATION.value)
        self.assertGreater(len(res["matched_assets"]["novel_drafts"]), 0)

    def test_subagent_manager_detects_creative(self):
        """验证 SubagentManager 排除快照后将财阀二代识别为 creative"""
        dom = SubagentManager.detect_project_domain(self.proj_dir)
        self.assertEqual(dom, "creative")

    def test_harmonize_proposes_novel_experts_not_software(self):
        """验证为假装财阀二代推荐的专家为网文四轴专家，而非软件架构师"""
        harm_res = LegacySubagentHarmonizer.detect_and_harmonize(self.proj_dir)
        experts = harm_res["harmonized_experts"]
        expert_ids = [e["expert_id"] for e in experts]
        
        # 绝不能是软件安全与核心落地架构师
        self.assertNotIn("quality_security_architect", expert_ids)
        self.assertNotIn("core_implementer", expert_ids)

        # 必须是网文四轴专家
        self.assertTrue(
            any("character" in eid or "plot" in eid or "novel" in eid or "toxic" in eid or "commercial" in eid
                for eid in expert_ids)
        )


if __name__ == "__main__":
    unittest.main()
