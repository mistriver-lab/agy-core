"""
Tests for AntiHypocrisyLinter (反虚伪与反异常吞噬扫描器前置验证测试)
严格贯彻“实证先行 / 验证后实施”铁律：先编写 AST 静态违禁检测测试，断言其能抓出静默吞噬
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 注意：此时 agy_builder.anti_hypocrisy 尚未实现，导入必将失败 (Red)
try:
    from agy_builder.anti_hypocrisy import AntiHypocrisyLinter
except ImportError:
    AntiHypocrisyLinter = None

class AntiHypocrisyLinterTest(unittest.TestCase):
    """测试 AST 反虚伪扫描器对静默异常吞噬的冷酷捕获能力"""

    def test_01_linter_module_must_exist(self):
        """测试反虚伪扫描器模块必须就绪"""
        self.assertIsNotNone(AntiHypocrisyLinter, "AntiHypocrisyLinter 模块必须就绪")

    def test_02_detect_silent_exception_swallowing(self):
        """测试能够精准抓取 except Exception: pass 违禁模式"""
        bad_code = """
def bad_function():
    try:
        x = 1 / 0
    except Exception:
        pass
"""
        linter = AntiHypocrisyLinter()
        violations = linter.scan_code_string(bad_code, filename="bad_sample.py")
        self.assertEqual(len(violations), 1, "必须抓取到 1 处静默异常吞噬违规")
        self.assertEqual(violations[0]["violation_type"], "SILENT_EXCEPTION_SWALLOW")
        self.assertEqual(violations[0]["line_number"], 5)

    def test_03_allow_compliant_exception_handling(self):
        """测试允许合规的异常处理 (记录日志或向上抛出)"""
        good_code = """
import logging

def good_function():
    try:
        x = 1 / 0
    except Exception as e:
        logging.warning(f"Handled error: {e}")
"""
        linter = AntiHypocrisyLinter()
        violations = linter.scan_code_string(good_code, filename="good_sample.py")
        self.assertEqual(len(violations), 0, "合规记录日志的异常处理严禁误判违规")

if __name__ == "__main__":
    unittest.main()
