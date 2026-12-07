"""
Antigravity 2.0 - Media QA & Subagent Swarm Verification Tests
先验证测试再实施：断言多媒体/视频搬运自检子代理、工序分类器、全域自动铺装与物料质检引擎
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
    StepClassifier
)
from agy_builder.snapshot_manager import SnapshotManager


class TestMediaQASubagents(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_media_qa_test_")
        self.proj_path = Path(self.test_dir) / "survival_media_app"
        self.proj_path.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_domain_swarms_contains_media_and_qa_reviewer(self):
        """测试 DOMAIN_SWARMS 包含 media 领域并装备 qa_reviewer 质量自检子代理"""
        self.assertIn("media", DOMAIN_SWARMS, "DOMAIN_SWARMS 必须包含 media 领域")
        self.assertIn("qa_reviewer", DOMAIN_SWARMS["media"], "media 领域必须包含 qa_reviewer 自检子代理")
        self.assertIn("qa_reviewer", DEFAULT_SUBAGENTS)
        qa_desc = DEFAULT_SUBAGENTS["qa_reviewer"]["description"]
        # 验证 qa_reviewer 具备物料自检与成片验收能力
        self.assertTrue("自检" in qa_desc or "验收" in qa_desc or "质检" in qa_desc or "测试" in qa_desc)

    def test_02_step_classifier_identifies_media_qa(self):
        """测试 StepClassifier 能精准识别多媒体物料自检并强制派发 qa_reviewer"""
        res1 = StepClassifier.classify_step("视频成片自检", "检查视频黑边、音画同步与时长")
        self.assertEqual(res1["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res1["role"], "qa_reviewer")

        res2 = StepClassifier.classify_step("搬运物料质检验收", "全套成片、字幕、海报与文案自动化质检")
        self.assertEqual(res2["execution_mode"], "MUST_SUBAGENT")
        self.assertEqual(res2["role"], "qa_reviewer")

    def test_03_arm_app_automatically_exports_subagents(self):
        """测试 SnapshotManager.arm_app 能够自动识别工程领域并导出 .agents/subagents"""
        # 创建模拟视频搬运工程结构
        (self.proj_path / "pipeline.py").write_text("# video pipeline", encoding="utf-8")
        (self.proj_path / "core").mkdir(parents=True, exist_ok=True)
        (self.proj_path / "core" / "ffmpeg_driver.py").write_text("# ffmpeg", encoding="utf-8")

        res = SnapshotManager.arm_app(str(self.proj_path))
        self.assertTrue(Path(res["armor_path"]).exists())

        subagents_dir = self.proj_path / ".agents" / "subagents"
        self.assertTrue(subagents_dir.exists(), "arm_app 必须自动创建 .agents/subagents 目录")
        
        qa_file = subagents_dir / "qa_reviewer.json"
        self.assertTrue(qa_file.exists(), "arm_app 必须为工程铺装 qa_reviewer.json 自检子代理配置")

    def test_04_media_qa_inspector_functionality(self):
        """测试 MediaQAInspector 能对搬运任务全套物料进行物理级质检"""
        from agy_builder.media_qa import MediaQAInspector
        
        task_dir = self.proj_path / "task_20261007_test"
        task_dir.mkdir(parents=True, exist_ok=True)

        # 1. 缺失产物时检测为 FAIL
        res_fail = MediaQAInspector.inspect_task_dir(task_dir)
        self.assertFalse(res_fail["passed"], "空任务目录必须自检失败")
        self.assertGreater(len(res_fail["errors"]), 0)

        # 2. 补齐模拟合格产物
        (task_dir / "chinese_subtitles.srt").write_text(
            "1\n00:00:01,000 --> 00:00:03,000\n暴风雪正在席卷林海\n",
            encoding="utf-8"
        )
        (task_dir / "story_voiceover.wav").write_bytes(b"RIFF" + b"\x00" * 20000)
        (task_dir / "熟肉成片_暴雪求生.mp4").write_bytes(b"\x00" * 150000)
        (task_dir / "发布文案.txt").write_text("【标题】暴雪求生\n#荒野求生 #露营", encoding="utf-8")
        
        # 模拟生成封面
        from PIL import Image
        img_16_9 = Image.new("RGB", (1280, 720), (50, 60, 50))
        img_16_9.save(task_dir / "封面海报_B站横版_16x9.jpg")
        img_3_4 = Image.new("RGB", (900, 1200), (40, 50, 40))
        img_3_4.save(task_dir / "封面海报_小红书竖版_3x4.jpg")

        res_pass = MediaQAInspector.inspect_task_dir(task_dir)
        self.assertTrue(res_pass["passed"], f"合格任务目录应自检通过，报错: {res_pass.get('errors')}")
        self.assertEqual(res_pass["score"], 100.0)
        self.assertTrue((task_dir / "qa_report.md").exists(), "必须生成自检报告 Markdown 工件")

    def test_05_agy_api_and_manage_qa_integration(self):
        """测试 agy 顶层 API 与 AppAdapter 原生挂载 qa 质检能力"""
        import agy
        self.assertTrue(hasattr(agy, "media_qa"))
        self.assertTrue(callable(agy.qa_check))

        app = agy.mount(str(self.proj_path))
        self.assertTrue(hasattr(app, "qa"))
        self.assertTrue(callable(app.qa))


if __name__ == "__main__":
    unittest.main()
