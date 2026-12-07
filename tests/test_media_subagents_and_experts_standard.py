"""
Antigravity 2.0 & Media Subagent & Expert Standard Verification Suite
实证先行·先红后绿：多媒体与短视频搬运领域子代理集群与专家智囊团标准契约测试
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
    LegacySubagentHarmonizer,
    ExpertHarmonizer,
    DomainType
)


class TestMediaSubagentsAndExpertsStandard(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_media_std_test_")
        self.proj_path = Path(self.test_dir) / "survival_media_studio"
        self.proj_path.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_default_subagents_contain_media_specialists(self):
        """1. 断言 DEFAULT_SUBAGENTS 包含多媒体四大垂直业务子代理"""
        expected_specialists = [
            "video_cutter",          # 分镜切片与画面消重剪辑师
            "narrator_writer",       # 解说词剧本与文案写手
            "voice_audio_engineer",  # 配音合成与音轨处理工程师
            "cover_designer"         # 爆款封面海报设计师
        ]
        for role in expected_specialists:
            self.assertIn(role, DEFAULT_SUBAGENTS, f"DEFAULT_SUBAGENTS 必须包含多媒体业务角色: {role}")
            profile = DEFAULT_SUBAGENTS[role]
            self.assertTrue(profile.get("role"), f"{role} 必须定义中文角色名称")
            self.assertTrue(profile.get("description"), f"{role} 必须定义职责描述")
            self.assertTrue(profile.get("system_prompt"), f"{role} 必须定义专属 system_prompt")

    def test_02_domain_swarms_media_has_dedicated_roles(self):
        """2. 断言 DOMAIN_SWARMS['media'] 不再照抄 software，而是装配多媒体专业集群"""
        self.assertIn("media", DOMAIN_SWARMS)
        media_roles = DOMAIN_SWARMS["media"]
        self.assertIn("video_cutter", media_roles, "media 集群必须包含 video_cutter")
        self.assertIn("narrator_writer", media_roles, "media 集群必须包含 narrator_writer")
        self.assertIn("voice_audio_engineer", media_roles, "media 集群必须包含 voice_audio_engineer")
        self.assertIn("cover_designer", media_roles, "media 集群必须包含 cover_designer")
        self.assertIn("qa_reviewer", media_roles, "media 集群必须保留 qa_reviewer 独立质检验收员")
        self.assertIn("researcher", media_roles, "media 集群必须保留 researcher 素材检索调研员")

    def test_03_export_subagent_profiles_for_media_domain(self):
        """3. 断言 SubagentManager 能为多媒体工程完整导出专业角色卡片"""
        sub_mgr = SubagentManager(str(self.proj_path))
        exported = sub_mgr.export_subagent_profiles(domain="media")
        self.assertGreaterEqual(len(exported), 6, "至少导出 6 个专业子代理")

        subagents_dir = self.proj_path / ".agents" / "subagents"
        for role in ["video_cutter", "narrator_writer", "voice_audio_engineer", "cover_designer", "qa_reviewer"]:
            card_file = subagents_dir / f"{role}.json"
            self.assertTrue(card_file.exists(), f"必须生成子代理卡片: {card_file.name}")
            data = json.loads(card_file.read_text(encoding="utf-8"))
            self.assertEqual(data.get("role"), DEFAULT_SUBAGENTS[role]["role"])

    def test_04_harmonizer_links_media_executors_and_media_experts(self):
        """4. 断言 Harmonizer 自动识别媒体工程并装配媒体三席专家和关联多媒体执行子代理"""
        # 写入媒体工程特征 (mp4, pipeline.py)
        (self.proj_path / "pipeline.py").write_text("# media pipeline", encoding="utf-8")
        (self.proj_path / "output").mkdir(parents=True, exist_ok=True)
        (self.proj_path / "output" / "sample.mp4").write_bytes(b"\x00" * 100)

        # 先导出媒体子代理
        sub_mgr = SubagentManager(str(self.proj_path))
        sub_mgr.export_subagent_profiles(domain="media")

        # 执行和谐化铺装
        res = ExpertHarmonizer.harmonize_project(self.proj_path)
        self.assertTrue(res["success"])
        
        # 验证专家三席为媒体版权、剪辑、完播
        cat_file = ExpertRegistry.get_catalog_path(self.proj_path)
        self.assertTrue(cat_file.exists())
        cat_data = json.loads(cat_file.read_text(encoding="utf-8"))
        expert_ids = [e["expert_id"] for e in cat_data["experts"]]
        self.assertIn("copyright_compliance_officer", expert_ids)
        self.assertIn("visual_editor_lead", expert_ids)
        self.assertIn("audience_retention_analyst", expert_ids)

        # 验证关联执行者包含多媒体执行体
        linked_names = [exec_item["name"] for exec_item in res.get("linked_executors", [])]
        self.assertTrue(
            any("cutter" in n or "video" in n or "narrator" in n for n in linked_names),
            f"关联执行者必须包含多媒体执行体，实际为: {linked_names}"
        )

    def test_05_runtime_rule_for_media_is_free_from_builder_leak(self):
        """5. 断言生成的媒体领域 GEMINI.md 规则具备多媒体专属工作流且无母港构建器残留"""
        rule_text = SubagentManager.generate_subagent_runtime_rule("野外生存视频搬运台", domain="media")
        self.assertNotIn("项目构建器 (AGY-Builder) 专属智能体协作", rule_text)
        self.assertIn("video_cutter", rule_text)
        self.assertIn("narrator_writer", rule_text)
        self.assertIn("qa_reviewer", rule_text)
        self.assertIn("Media Swarm", rule_text)


if __name__ == "__main__":
    unittest.main()
