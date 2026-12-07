# -*- coding: utf-8 -*-
"""
验证测试再实施 (TDD) 前置测试集：
极简孵化苗圃 (Lab) 与工程毕业收编 (Graduation) 两权分立门禁测试
(Test Lean Lab Incubation & Project Graduation Gate - SPEC-31)
"""
import sys
import tempfile
import unittest
from pathlib import Path

from agy_builder.gatekeeper import AGYGatekeeper
from agy_builder.lab_incubator import LabIncubator, LabGraduationError


class TestLabAndGraduation(unittest.TestCase):
    """测试极简孵化开荒与毕业收编的两阶段生命周期解耦"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.temp_dir.name)
        self.workspace_dir = self.test_root / "workspace"
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.desktop_dir = self.test_root / "desktop"
        self.desktop_dir.mkdir(parents=True, exist_ok=True)
        self.brain_dir = self.test_root / "brain"
        self.brain_dir.mkdir(parents=True, exist_ok=True)

        self.incubator = LabIncubator(desktop_dir=self.desktop_dir)
        self.gatekeeper = AGYGatekeeper(workspace_dir=self.workspace_dir, brain_dir=self.brain_dir)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_create_lab_minimalist_invariance(self):
        """测试 1: 极简苗圃创建必须满足零负担不变量 (0 STATE.md, 0 .agents, 仅立 run.py)"""
        lab_res = self.incubator.create_lab(name="ppt-demo", template_type="ppt")

        lab_path = Path(lab_res["lab_dir"])
        self.assertTrue(lab_path.exists(), "实验目录必须成功创建")
        self.assertTrue((lab_path / "run.py").exists(), "必须包含单文件入口 run.py")

        # 核心物理断言: 严禁注入任何母港沉重包袱
        self.assertFalse((lab_path / "STATE.md").exists(), "开荒期严禁注入 STATE.md")
        self.assertFalse((lab_path / ".agents").exists(), "开荒期严禁注入 .agents 目录与子代理")
        self.assertFalse((lab_path / "tests").exists(), "开荒期严禁注入 tests 自动化测试套件")
        self.assertEqual(lab_res["status"], "LAB_READY")

    def test_02_graduate_blocks_empty_unverified_lab(self):
        """测试 2: 毕业门禁拦截——未跑出真实物理样件前，内核级阻断毕业收编 (Fail-Fast)"""
        lab_res = self.incubator.create_lab(name="empty-demo")
        lab_path = Path(lab_res["lab_dir"])

        # 此时尚未生成任何产物 (如 sample_output.pptx 或 output.txt)
        with self.assertRaises(LabGraduationError) as ctx:
            self.incubator.graduate_lab(lab_dir=lab_path, target_name="EmptyApp")

        self.assertIn("未检测到真实有效产物样件", str(ctx.exception))

    def test_03_graduate_arms_full_app_upon_verified_artifact(self):
        """测试 3: 样件真实跑通后，毕业收编正式铺装母港全家桶 (STATE.md, .agents, 单测与快照)"""
        lab_res = self.incubator.create_lab(name="vision-demo")
        lab_path = Path(lab_res["lab_dir"])

        # 模拟样件跑通，产生实际物理交付物
        sample_file = lab_path / "sample_output.pptx"
        sample_file.write_bytes(b"PK\x03\x04mock_pptx_data_bytes_123456789")

        # 触发人类认可后的正式毕业收编
        grad_res = self.incubator.graduate_lab(lab_dir=lab_path, target_name="VisionApp")

        app_path = Path(grad_res["app_dir"])
        self.assertTrue(app_path.exists(), "正式业务工程目录必须创建")
        self.assertTrue((app_path / "STATE.md").exists(), "毕业后必须装配 STATE.md 焦点中枢")
        self.assertTrue((app_path / ".agents" / "rules" / "GEMINI.md").exists(), "毕业后必须装配规则")
        self.assertTrue((app_path / "tests" / "test_smoke.py").exists(), "毕业后必须装配自动化冒烟测试")
        self.assertEqual(grad_res["status"], "GRADUATED_PASS")

    def test_04_gatekeeper_cli_lab_and_graduate_wiring(self):
        """测试 4: 校验 gatekeeper 门禁中枢是否成功挂载 lab 与 graduate 命令"""
        self.assertTrue(hasattr(self.gatekeeper, "create_lab"), "gatekeeper 必须具备 create_lab 方法")
        self.assertTrue(hasattr(self.gatekeeper, "graduate_lab"), "gatekeeper 必须具备 graduate_lab 方法")


if __name__ == "__main__":
    unittest.main()
