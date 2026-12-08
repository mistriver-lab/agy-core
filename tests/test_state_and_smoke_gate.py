"""
Antigravity 2.0 - Empirical Verification Test Suite for StateManager & SmokeGenerator
严格遵循“验证测试后再实施 (Verify & Test Before Implement)”铁律，全面覆盖状态交接、冷启动快照、零依赖冒烟测试与满绿门禁徽章
"""
import os
import shutil
import tempfile
import unittest
import sys
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.state_manager import StateManager, ProjectState
from agy_builder.smoke_generator import SmokeGenerator

class TestStateAndSmokeGate(unittest.TestCase):
    """实证沙箱测试套件"""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="agy_test_gate_"))

    def tearDown(self):
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_state_manager_init_and_roundtrip(self):
        """测试 STATE.md 首次初始化与强容错读取持久化"""
        state = StateManager.init_or_load(
            self.test_dir,
            default_focus="测试反重力记忆接力机制",
            default_tasks=["任务A", "任务B"]
        )
        self.assertTrue((self.test_dir / "STATE.md").exists())
        self.assertEqual(state.active_focus, "测试反重力记忆接力机制")
        self.assertIn("任务A", state.pending_tasks)

        # 重新读取
        loaded = StateManager.read_state(self.test_dir)
        self.assertEqual(loaded.project_name, self.test_dir.name)
        self.assertEqual(loaded.active_focus, "测试反重力记忆接力机制")
        self.assertEqual(len(loaded.pending_tasks), 2)

    def test_02_cold_start_briefing_length_constraint(self):
        """测试冷启动【现场复原快照】字数严控在 50 汉字以内，零废话"""
        StateManager.init_or_load(
            self.test_dir,
            default_focus="极速小说创作大纲重构与付费卡点设计",
            default_tasks=["重构第3幕情绪高潮点", "输出去AI化分场剧本"]
        )
        briefing = StateManager.generate_briefing(self.test_dir)
        self.assertIn("现场复原", briefing)
        self.assertIn(self.test_dir.name, briefing)
        # 汉字与字符总长验证，确保轻量快速
        self.assertLessEqual(len(briefing), 90, f"现场复原简报过长: {briefing}")

    def test_03_smoke_generator_creation_and_pass(self):
        """测试冒烟测试代码生成与对合法代码的 100% 满绿执行"""
        # 创建一个合法的业务代码
        sample_code = self.test_dir / "sample_service.py"
        sample_code.write_text("def compute_score(x: int) -> int:\n    return x * 10\n", encoding="utf-8")

        # 生成冒烟测试
        smoke_path = SmokeGenerator.generate_smoke_test(self.test_dir)
        self.assertTrue(smoke_path.exists())

        # 执行门禁验证
        res = SmokeGenerator.run_verification(self.test_dir)
        self.assertTrue(res["passed"], f"冒烟测试应通过，实际输出: {res.get('raw_output')}")
        self.assertIn("[VERIFIED PASS]", res["badge"])
        self.assertGreater(res["tests_count"], 0)

    def test_04_smoke_generator_syntax_error_detection(self):
        """测试当代码存在语法错误时，冒烟门禁能否准确定位拦截并拒绝放行"""
        # 写入一个存在致命语法错误的坏文件
        bad_code = self.test_dir / "broken_logic.py"
        bad_code.write_text("def broken_syntax(:\n    invalid syntax here\n", encoding="utf-8")

        # 强制生成测试并运行
        SmokeGenerator.generate_smoke_test(self.test_dir, force=True)
        res = SmokeGenerator.run_verification(self.test_dir)
        
        # 门禁必须拦截 (passed == False)
        self.assertFalse(res["passed"], "存在语法错误的代码必须被门禁拦截！")
        self.assertIn("[VERIFICATION FAILED]", res["badge"])

    def test_05_record_verification_into_state(self):
        """测试将门禁结果回写更新到 STATE.md"""
        StateManager.init_or_load(self.test_dir)
        StateManager.record_verification(self.test_dir, passed=True, tests_count=5, duration_ms=45)
        
        updated = StateManager.read_state(self.test_dir)
        self.assertEqual(updated.latest_verification["status"], "PASS")
        self.assertEqual(updated.latest_verification["tests_count"], 5)
        self.assertEqual(updated.latest_verification["duration_ms"], 45)

    def test_06_smoke_generator_scaffolds_zero_pollution_pytest_and_conftest(self):
        """测试 SmokeGenerator 自动生成零污染飞地隔离 conftest.py 与 pytest.ini，且不覆盖已有自定义配置"""
        smoke_path = SmokeGenerator.generate_smoke_test(self.test_dir)
        self.assertTrue(smoke_path.exists())

        pytest_ini = self.test_dir / "pytest.ini"
        conftest_py = self.test_dir / "tests" / "conftest.py"
        self.assertTrue(pytest_ini.exists(), "应自动生成最小化 pytest.ini")
        self.assertTrue(conftest_py.exists(), "应自动生成飞地隔离 tests/conftest.py")

        ini_text = pytest_ini.read_text(encoding="utf-8")
        self.assertIn("pythonpath = .", ini_text)
        self.assertIn("testpaths = tests", ini_text)
        self.assertIn("real_bus", ini_text)

        conftest_text = conftest_py.read_text(encoding="utf-8")
        self.assertIn("AGY_BUS_DIR", conftest_text)
        self.assertIn("real_bus", conftest_text)

        # 自定义已有配置在 force=False 时不得被覆盖
        custom_ini = "[pytest]\npythonpath = custom\n"
        pytest_ini.write_text(custom_ini, encoding="utf-8")
        SmokeGenerator.generate_smoke_test(self.test_dir, force=False)
        self.assertEqual(pytest_ini.read_text(encoding="utf-8"), custom_ini)

        # force=True 时应刷新回标准骨架
        SmokeGenerator.generate_smoke_test(self.test_dir, force=True)
        self.assertIn("testpaths = tests", pytest_ini.read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
