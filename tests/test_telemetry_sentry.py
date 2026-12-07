"""
Unit tests for CrashTelemetrySentry (运行时崩溃黑匣子单测套件)
验证异常指纹生成、调用栈智能裁剪、频次聚合、飞地遥测工件与顶层 API
"""
import sys
import unittest
import tempfile
import traceback
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agy
from agy_builder.telemetry_sentry import (
    CrashTelemetrySentry,
    compute_fingerprint,
    sanitize_traceback,
    get_telemetry_dir
)


class CrashTelemetrySentryTest(unittest.TestCase):
    """测试运行时崩溃黑匣子各项能力"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_bus_dir = Path(self.temp_dir.name) / "bus"
        self.mock_telemetry_dir = self.mock_bus_dir / "telemetry"
        self.mock_telemetry_dir.mkdir(parents=True, exist_ok=True)
        self.patcher = patch("agy_builder.telemetry_sentry.get_telemetry_dir", return_value=self.mock_telemetry_dir)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        CrashTelemetrySentry.uninstall_hook()
        self.temp_dir.cleanup()

    def test_01_compute_fingerprint(self):
        """测试异常调用栈指纹计算的一致性与区分度"""
        try:
            1 / 0
        except ZeroDivisionError:
            t, v, tb = sys.exc_info()
            fp1 = compute_fingerprint(t, v, tb)
            fp2 = compute_fingerprint(t, v, tb)
            self.assertEqual(fp1, fp2)
            self.assertEqual(len(fp1), 12)

        try:
            int("invalid")
        except ValueError:
            t2, v2, tb2 = sys.exc_info()
            fp3 = compute_fingerprint(t2, v2, tb2)
            self.assertNotEqual(fp1, fp3)

    def test_02_sanitize_traceback(self):
        """测试超长 Traceback 智能首尾裁剪"""
        short_tb = "Traceback (most recent call last):\n  File 'a.py', line 1\nZeroDivisionError"
        self.assertEqual(sanitize_traceback(short_tb), short_tb)

        # 构造超过 40 行的堆栈
        long_lines = ["Traceback (most recent call last):"] + [f"  File 'frame_{i}.py', line {i}" for i in range(50)] + ["ValueError: boom"]
        long_tb = "\n".join(long_lines)
        cut_tb = sanitize_traceback(long_tb, max_head=5, max_tail=5)
        self.assertIn("智能裁剪", cut_tb)
        self.assertLess(len(cut_tb.splitlines()), 25)

    def test_03_capture_exception_and_aggregation(self):
        """测试异常捕获落盘与同一指纹多次发生频次自增"""
        try:
            raise KeyError("missing_key")
        except KeyError:
            t, v, tb = sys.exc_info()
            file_path = CrashTelemetrySentry.capture_exception(t, v, tb, app_name="手打写作台")
            self.assertTrue(file_path.exists())

            # 第一次捕获
            crashes = CrashTelemetrySentry.list_crashes(app_name="手打写作台")
            self.assertEqual(len(crashes), 1)
            self.assertEqual(crashes[0]["occurrences"], 1)
            self.assertEqual(crashes[0]["exc_type"], "KeyError")

            # 再次捕获相同异常，频次应累加
            CrashTelemetrySentry.capture_exception(t, v, tb, app_name="手打写作台")
            crashes_updated = CrashTelemetrySentry.list_crashes(app_name="手打写作台")
            self.assertEqual(len(crashes_updated), 1)
            self.assertEqual(crashes_updated[0]["occurrences"], 2)

    def test_04_list_and_clear_crashes(self):
        """测试崩溃列表按应用过滤与清理"""
        try:
            raise TypeError("bad type")
        except TypeError:
            t, v, tb = sys.exc_info()
            CrashTelemetrySentry.capture_exception(t, v, tb, app_name="AppA")

        try:
            raise ValueError("bad val")
        except ValueError:
            t, v, tb = sys.exc_info()
            CrashTelemetrySentry.capture_exception(t, v, tb, app_name="AppB")

        self.assertEqual(len(CrashTelemetrySentry.list_crashes()), 2)
        self.assertEqual(len(CrashTelemetrySentry.list_crashes(app_name="AppA")), 1)
        self.assertEqual(len(CrashTelemetrySentry.list_crashes(app_name="AppB")), 1)

        # 清除 AppA 的指纹
        fp_a = CrashTelemetrySentry.list_crashes(app_name="AppA")[0]["fingerprint"]
        cleared = CrashTelemetrySentry.clear_crashes(fingerprint=fp_a)
        self.assertEqual(cleared, 1)
        self.assertEqual(len(CrashTelemetrySentry.list_crashes(app_name="AppA")), 0)
        self.assertEqual(len(CrashTelemetrySentry.list_crashes(app_name="AppB")), 1)

        # 清除全部
        cleared_all = CrashTelemetrySentry.clear_crashes()
        self.assertEqual(cleared_all, 1)
        self.assertEqual(len(CrashTelemetrySentry.list_crashes()), 0)

    def test_05_top_level_agy_api(self):
        """测试顶层 agy.enable_crash_sentry 与 agy.crashes 接口"""
        self.assertTrue(callable(agy.enable_crash_sentry))
        self.assertTrue(callable(agy.crashes))
        self.assertTrue(callable(agy.clear_crashes))

        # 测试安装与卸载
        CrashTelemetrySentry.install_hook(app_name="TestApp")
        self.assertTrue(CrashTelemetrySentry._installed)
        CrashTelemetrySentry.uninstall_hook()
        self.assertFalse(CrashTelemetrySentry._installed)


if __name__ == "__main__":
    unittest.main()
