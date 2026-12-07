"""
Antigravity 2.0 Project Builder - Traceback Sanitizer & Transactional Guard Tests
验证 SWE-agent 启示的 Traceback 堆栈智能裁剪以及长日志安全读取防御
"""
import unittest
from pathlib import Path
import sys

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.log_analyzer import LogAnalyzer

class TestTracebackSanitizer(unittest.TestCase):
    def test_normal_text_not_truncated(self):
        """测试无异常堆栈的普通文本日志不被截断，保留完整长程语义"""
        normal_lines = "\n".join([f"Step {i}: Model produced valuable artifact content." for i in range(100)])
        result = LogAnalyzer.sanitize_and_truncate_traceback(normal_lines)
        self.assertEqual(result, normal_lines, "无 Traceback 的常规日志不应被截断")

    def test_massive_traceback_head_tail_truncation(self):
        """测试超长 Traceback 异常堆栈被正确裁剪为首尾 15 行，防止上下文被冲刷"""
        tb_header = "Traceback (most recent call last):\n"
        tb_frames = "".join([f'  File "module_{i}.py", line {i*10}, in func_{i}\n    do_something_{i}()\n' for i in range(80)])
        tb_error = "ZeroDivisionError: division by zero\n"
        raw_traceback = tb_header + tb_frames + tb_error

        truncated = LogAnalyzer.sanitize_and_truncate_traceback(raw_traceback, max_head_lines=15, max_tail_lines=15)
        
        self.assertIn("Traceback (most recent call last):", truncated)
        self.assertIn("ZeroDivisionError: division by zero", truncated)
        self.assertIn("SWE-agent 启示：已截断中间", truncated)
        self.assertLess(len(truncated.splitlines()), 35, "裁剪后总行数应受控在约 31 行以内")

if __name__ == "__main__":
    unittest.main()
