"""
Tests for SubstratePaths Single Source of Truth (物理单一真理源前置验证测试)
严格贯彻“实证先行 / 验证后实施”铁律：先定义物理环境契约测试，断言其能统一收口全域路径
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 注意：此时 agy_builder.substrate_paths 尚未实现，导入必将失败 (Red)
try:
    from agy_builder.substrate_paths import SubstratePaths
except ImportError:
    SubstratePaths = None

class SubstratePathsTruthTest(unittest.TestCase):
    """测试物理真理源的路径收口与会话索引能力"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_home = Path(self.temp_dir.name)
        self.mock_gemini = self.mock_home / ".gemini"
        self.mock_desktop = self.mock_home / "Desktop"
        self.mock_brain = self.mock_gemini / "antigravity" / "brain"
        self.mock_brain.mkdir(parents=True)
        self.mock_desktop.mkdir(parents=True)

        # 创建一个测试业务 App 与对应的 brain 会话
        self.test_app = self.mock_desktop / "NovelCraftAI"
        self.test_app.mkdir()
        (self.test_app / "STATE.md").write_text("# State", encoding="utf-8")

        conv_dir = self.mock_brain / "mock-conv-12345678"
        logs_dir = conv_dir / ".system_generated" / "logs"
        logs_dir.mkdir(parents=True)
        t_file = logs_dir / "transcript.jsonl"
        t_file.write_text(json.dumps({"type": "USER_INPUT", "content": "打开 NovelCraftAI"}) + "\n", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_substrate_paths_module_must_exist(self):
        """测试物理单一真理源模块必须就绪"""
        self.assertIsNotNone(SubstratePaths, "SubstratePaths 核心真理源模块必须就绪")

    def test_02_canonical_directories_contract(self):
        """测试全局标准路径契约确定性"""
        sp = SubstratePaths(gemini_home=self.mock_gemini, desktop_dir=self.mock_desktop)
        self.assertEqual(sp.gemini_home, self.mock_gemini)
        self.assertEqual(sp.brain_dir, self.mock_brain)
        self.assertEqual(sp.bus_dir, self.mock_gemini / "antigravity" / "bus")
        self.assertEqual(sp.mcp_dir, self.mock_gemini / "antigravity" / "mcp")
        self.assertEqual(sp.rules_dir, self.mock_gemini / "config" / "rules")

    def test_03_resolve_desktop_app_path(self):
        """测试跨工程应用物理路径解析 (严禁盲猜)"""
        sp = SubstratePaths(gemini_home=self.mock_gemini, desktop_dir=self.mock_desktop)
        resolved = sp.resolve_app("NovelCraftAI")
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved, self.test_app)

        not_found = sp.resolve_app("NonExistentApp")
        self.assertIsNone(not_found, "不存在的项目必须安全返回 None，严禁盲猜捏造")

    def test_04_find_app_transcripts_linkage(self):
        """测试从全局 brain 精准索引关联工程的会话轨迹"""
        sp = SubstratePaths(gemini_home=self.mock_gemini, desktop_dir=self.mock_desktop)
        transcripts = sp.find_app_transcripts("NovelCraftAI")
        self.assertEqual(len(transcripts), 1)
        self.assertIn("mock-conv-12345678", str(transcripts[0]))

if __name__ == "__main__":
    unittest.main()
