"""
Unit tests for ProcessCrashSentry (SPEC-15 工业级后台进程崩溃哨兵探针)
遵从 TDD 先红后绿规范，严格覆盖 5 大场景:
① 未捕获致命异常 (如 ZeroDivisionError) 堆栈识别与前置现场提取；
② 普通 Warning、Deprecation 及已捕获异常零告警静默过滤；
③ 死循环爆发性报错的 MD5 指纹去重与 10s 冷却节流 (Throttling)；
④ 无堆栈突发非零退出码 (sys.exit(1)) 从 RingBuffer 倒查最后现场；
⑤ 大并发彩色 ANSI 控制码清洗与管道防死锁。
"""
import os
import sys
import time
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.crash_sentry import (
    ProcessCrashSentry,
    StreamCleaner,
    RingBuffer,
    CrashFSM,
    FingerprintThrottler,
    ContextTrimmer,
    CrashEvent,
    CrashReport,
)


class TestProcessCrashSentry(unittest.TestCase):
    def test_01_detect_python_fatal_traceback(self):
        """场景①: 未捕获致命异常 (ZeroDivisionError) 堆栈识别与前置现场提取"""
        sentry = ProcessCrashSentry(cooldown_seconds=10.0)
        
        # 模拟后台服务打印前置日志后抛出 ZeroDivisionError
        code = (
            "import sys, time; "
            "sys.stdout.write('[INFO] Service initializing...\\n'); sys.stdout.flush(); "
            "sys.stdout.write('[INFO] Serving API requests on port 8000\\n'); sys.stdout.flush(); "
            "sys.stdout.write('[DEBUG] Processing request #1042\\n'); sys.stdout.flush(); "
            "raise ZeroDivisionError('division by zero')"
        )
        cmd = [sys.executable, "-c", code]
        report = sentry.watch(cmd)

        self.assertNotEqual(report.exit_code, 0)
        self.assertTrue(report.has_crashes)
        self.assertGreaterEqual(len(report.crashes), 1)

        event = report.crashes[0]
        self.assertEqual(event.error_type, "ZeroDivisionError")
        self.assertIn("division by zero", event.error_message)
        
        # 验证提取到的堆栈
        stack_str = "\n".join(event.stack_trace)
        self.assertIn("ZeroDivisionError", stack_str)

        # 验证前置现场日志 (breadcrumbs) 成功提取
        crumbs_str = "\n".join(event.breadcrumbs)
        self.assertIn("[INFO] Service initializing...", crumbs_str)
        self.assertIn("[DEBUG] Processing request #1042", crumbs_str)

        # 验证卡片输出紧凑且受控 (< 30 行)
        card = ContextTrimmer.format_crash_card(event)
        card_lines = card.splitlines()
        self.assertLessEqual(len(card_lines), 30)
        self.assertIn("ZeroDivisionError", card)

    def test_02_filter_noise_and_handled_warnings(self):
        """场景②: 普通 Warning、Deprecation 及已捕获异常零告警静默过滤"""
        sentry = ProcessCrashSentry(cooldown_seconds=10.0)

        # 模拟产生大量警告及已捕获异常处理，最后正常退出
        code = (
            "import warnings, sys\n"
            "warnings.warn('This is a DeprecationWarning', DeprecationWarning)\n"
            "warnings.warn('This is a UserWarning', UserWarning)\n"
            "print('[WARNING] Database pool capacity at 75%')\n"
            "try:\n"
            "    1 / 0\n"
            "except ZeroDivisionError:\n"
            "    print('[INFO] Successfully caught internal error and recovered')\n"
            "sys.exit(0)\n"
        )
        cmd = [sys.executable, "-c", code]
        report = sentry.watch(cmd)

        self.assertEqual(report.exit_code, 0)
        self.assertFalse(report.has_crashes)
        self.assertEqual(len(report.crashes), 0)
        self.assertEqual(report.suppressed_crashes, 0)

    def test_03_fingerprint_deduplication_and_throttle(self):
        """场景③: 死循环爆发性报错的 MD5 指纹去重与 10s 冷却节流 (Throttling)"""
        throttler = FingerprintThrottler(cooldown_seconds=10.0)

        error_type = "ConnectionRefusedError"
        error_msg = "[Errno 111] Connection refused"
        stack = [
            '  File "worker.py", line 42, in connect_redis',
            '    return socket.connect(addr)',
            'ConnectionRefusedError: [Errno 111] Connection refused'
        ]

        # 1. 指纹稳定性
        fp1 = FingerprintThrottler.compute_fingerprint(error_type, error_msg, stack)
        fp2 = FingerprintThrottler.compute_fingerprint(error_type, error_msg, stack)
        self.assertEqual(fp1, fp2)
        self.assertEqual(len(fp1), 32)  # MD5 hex 长度为 32

        now = 1000.0
        # 第 1 次触发: 应放行 (不节流)
        self.assertFalse(throttler.is_throttled(fp1, now=now))

        # 爆发 100 次相同的异常 (在 10s 冷却期内)
        for i in range(1, 100):
            # 冷却期内, 应全部被抑制
            self.assertTrue(throttler.is_throttled(fp1, now=now + (i * 0.05)))

        self.assertEqual(throttler.get_suppressed_count(fp1), 99)
        self.assertEqual(throttler.get_total_count(fp1), 100)

        # 经过 11 秒后再次触发: 冷却期结束, 应该重新放行
        self.assertFalse(throttler.is_throttled(fp1, now=now + 11.0))

    def test_04_abrupt_process_exit_with_nonzero_code(self):
        """场景④: 无堆栈突发非零退出码 (sys.exit(1)) 从 RingBuffer 倒查最后现场"""
        sentry = ProcessCrashSentry(cooldown_seconds=10.0)

        # 模拟程序无 traceback 突然 exit 1
        code = (
            "import sys\n"
            "for i in range(15):\n"
            "    print(f'Step {i}: running normal task')\n"
            "print('FATAL: Assertion failed, aborting without traceback')\n"
            "sys.exit(1)\n"
        )
        cmd = [sys.executable, "-c", code]
        report = sentry.watch(cmd)

        self.assertEqual(report.exit_code, 1)
        self.assertTrue(report.has_crashes)
        self.assertGreaterEqual(len(report.crashes), 1)

        event = report.crashes[0]
        self.assertEqual(event.exit_code, 1)
        self.assertIn("NonZeroExit", event.error_type)

        # 检查是否从 RingBuffer 倒查并提取了最后现场
        crumbs_str = "\n".join(event.breadcrumbs)
        self.assertIn("Step 14: running normal task", crumbs_str)
        self.assertIn("FATAL: Assertion failed, aborting without traceback", crumbs_str)

    def test_05_stream_ansi_clean_and_no_deadlock(self):
        """场景⑤: 大并发彩色 ANSI 控制码清洗与管道防死锁 (>128KB 流量)"""
        cleaner = StreamCleaner()

        # 1. ANSI 颜色与控制字符清洗单元测试
        dirty_text = "\x1b[31;1m[ERROR]\x1b[0m \x1b[2K\rFailed to load module\r\n"
        cleaned = cleaner.clean(dirty_text)
        self.assertNotIn("\x1b", cleaned)
        self.assertIn("[ERROR] Failed to load module", cleaned)
        self.assertNotIn("\r", cleaned)

        # 2. 管道超大吞吐防死锁测试 (> 128KB 远超 64KB OS Pipe Buffer)
        sentry = ProcessCrashSentry(cooldown_seconds=10.0)
        code = (
            "import sys\n"
            "chunk = '\\x1b[32m[INFO] Processing heavy batch record #%d\\x1b[0m\\n'\n"
            "for i in range(2500):\n"
            "    sys.stdout.write(chunk % i)\n"
            "sys.stdout.flush()\n"
            "sys.stderr.write('\\x1b[31m[ERROR] Final boom!\\x1b[0m\\n')\n"
            "sys.stderr.flush()\n"
            "raise RuntimeError('Pipeline completed with deliberate error')\n"
        )
        cmd = [sys.executable, "-c", code]
        
        start_t = time.time()
        # 如果管道没有非阻塞消费，会死锁超时；在此验证 5 秒内顺利消费完
        report = sentry.watch(cmd)
        elapsed = time.time() - start_t

        self.assertLess(elapsed, 8.0, "管道发生阻塞卡死，未能及时消费完成")
        self.assertTrue(report.has_crashes)
        event = report.crashes[0]
        self.assertEqual(event.error_type, "RuntimeError")
        self.assertIn("Pipeline completed with deliberate error", event.error_message)

        # 确保 RingBuffer 中的文本不含 ANSI 转义符
        recent = sentry.ring_buffer.get_recent(5)
        for line in recent:
            self.assertNotIn("\x1b", line)


if __name__ == "__main__":
    unittest.main()
