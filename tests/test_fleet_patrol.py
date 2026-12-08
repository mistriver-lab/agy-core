"""
Unit tests for FleetPatrol (全域巡航医生单测套件)
验证 SQLite 完整性校验、死信扫描、全域健康巡航体检与崩溃自动转 STATE.md 待办工单
"""
import sys
import sqlite3
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch


import pytest
pytestmark = pytest.mark.fleet
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agy
from agy_builder.fleet_patrol import (
    FleetPatrol,
    check_sqlite_integrity,
    scan_dead_letters
)
from agy_builder.telemetry_sentry import CrashTelemetrySentry


class FleetPatrolTest(unittest.TestCase):
    """测试全域巡航医生与健康体检各项能力"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.fleet_dir = self.root / "Desktop"
        self.fleet_dir.mkdir(parents=True, exist_ok=True)
        self.bus_dir = self.root / "bus"
        self.telemetry_dir = self.bus_dir / "telemetry"
        self.telemetry_dir.mkdir(parents=True, exist_ok=True)

        self.patch_telemetry = patch("agy_builder.telemetry_sentry.get_telemetry_dir", return_value=self.telemetry_dir)
        self.patch_telemetry.start()

    def tearDown(self):
        self.patch_telemetry.stop()
        self.temp_dir.cleanup()

    def test_01_check_sqlite_integrity(self):
        """测试 SQLite 物理完整性检查"""
        valid_db = self.root / "valid.db"
        conn = sqlite3.connect(str(valid_db))
        conn.execute("CREATE TABLE users (id INT, name TEXT);")
        conn.commit()
        conn.close()

        ok, msg = check_sqlite_integrity(valid_db)
        self.assertTrue(ok)
        self.assertEqual(msg, "ok")

        # 损坏文件
        corrupted_db = self.root / "corrupted.db"
        corrupted_db.write_bytes(b"not a sqlite database file header")
        ok_corrupt, msg_corrupt = check_sqlite_integrity(corrupted_db)
        self.assertFalse(ok_corrupt)

    def test_02_scan_dead_letters(self):
        """测试飞地死信队列扫描"""
        import os
        import time

        # 创建一个新鲜工件和一个超时工件
        fresh_file = self.bus_dir / "fresh.json"
        fresh_file.write_text("{}", encoding="utf-8")

        expired_file = self.bus_dir / "expired.json"
        expired_file.write_text("{}", encoding="utf-8")
        # 将 expired_file 修改时间推移到 48 小时前
        old_time = time.time() - 48 * 3600
        os.utime(str(expired_file), (old_time, old_time))

        # 扫描 24 小时死信：只有 expired_file 应该被捕获
        dls_24 = scan_dead_letters(self.bus_dir, max_age_hours=24)
        self.assertEqual(len(dls_24), 1)
        self.assertEqual(dls_24[0]["file_name"], "expired.json")
        self.assertGreaterEqual(dls_24[0]["age_hours"], 47.9)

        # 扫描 max_age_hours=0 (全部工件)
        dls_all = scan_dead_letters(self.bus_dir, max_age_hours=0)
        self.assertEqual(len(dls_all), 2)

    def test_03_patrol_fleet_and_ratings(self):
        """测试全域巡检诊断评级与异常聚合"""
        # 1. 构造健康应用
        app1 = self.fleet_dir / "HealthyApp"
        app1.mkdir()
        (app1 / "STATE.md").write_text("# Healthy App\n- 状态: PASS\n", encoding="utf-8")
        (app1 / "main.py").write_text("print('healthy')", encoding="utf-8")

        # 2. 构造崩溃应用并注入未解决崩溃
        app2 = self.fleet_dir / "CrashingApp"
        app2.mkdir()
        (app2 / "STATE.md").write_text("# Crashing App\n### ⏳ 后续演进探索与待办\n- [ ] 原有待办\n", encoding="utf-8")
        try:
            raise RuntimeError("模拟现场运行时致命崩溃")
        except RuntimeError:
            t, v, tb = sys.exc_info()
            CrashTelemetrySentry.capture_exception(t, v, tb, app_name="CrashingApp")

        # 3. 执行全域巡检
        doctor = FleetPatrol(fleet_dir=self.fleet_dir)
        report = doctor.patrol(auto_register_todo=True)

        summary = report["summary"]
        self.assertEqual(summary["total_apps"], 2)
        self.assertEqual(summary["healthy_apps"], 1)
        self.assertEqual(summary["crash_apps"], 1)

        # 验证自动转化为待办工单 (Bug-to-STATE)
        app2_state = (app2 / "STATE.md").read_text(encoding="utf-8")
        self.assertIn("【运行时故障自愈】RuntimeError", app2_state)
        self.assertIn("指纹:", app2_state)

        # 再次巡检，验证防重复登记
        doctor.patrol(auto_register_todo=True)
        app2_state_recheck = (app2 / "STATE.md").read_text(encoding="utf-8")
        self.assertEqual(app2_state_recheck.count("【运行时故障自愈】"), 1)

    def test_04_top_level_agy_api(self):
        """测试顶层 agy.patrol 接口"""
        self.assertTrue(callable(agy.patrol))
        app = agy.current_app(PROJECT_ROOT)
        self.assertTrue(callable(app.patrol))
        self.assertTrue(callable(agy.clean_dead_letters))
        self.assertTrue(callable(app.clean_dead_letters))

    def test_05_clean_dead_letters(self):
        """测试死信队列安全清理"""
        import os
        import time
        from agy_builder.fleet_patrol import clean_dead_letters

        expired_file = self.bus_dir / "expired_to_clean.json"
        expired_file.write_text("{}", encoding="utf-8")
        old_time = time.time() - 30 * 3600
        os.utime(str(expired_file), (old_time, old_time))

        fresh_file = self.bus_dir / "fresh_stay.json"
        fresh_file.write_text("{}", encoding="utf-8")

        cleaned = clean_dead_letters(bus_dir=self.bus_dir, max_age_hours=24)
        self.assertEqual(cleaned, 1)
        self.assertFalse(expired_file.exists())
        self.assertTrue(fresh_file.exists())

    def test_06_scan_dead_letters_excludes_handover_and_scans_intents(self):
        """测试死信扫描排除 handover/ack/crash 并覆盖 intents/ 子目录"""
        import json
        import os
        import time

        old_time = time.time() - 48 * 3600
        excluded_files = {
            "handover.json": {"summary": "latest handover"},
            "intent_handover_latest.json": {"summary": "handover intent"},
            "ack_old.json": {"intent": "doc.ready"},
            "crash_old.json": {"exc_type": "RuntimeError"},
            "receipt.json": {"intent": "ACK_DONE"},
        }
        for name, payload in excluded_files.items():
            fp = self.bus_dir / name
            fp.write_text(json.dumps(payload), encoding="utf-8")
            os.utime(str(fp), (old_time, old_time))

        intents_dir = self.bus_dir / "intents"
        intents_dir.mkdir(parents=True, exist_ok=True)

        stale_intent = intents_dir / "stale_intent.json"
        stale_intent.write_text(
            json.dumps({"intent": "demo.task", "sender_app": "appA"}),
            encoding="utf-8",
        )
        os.utime(str(stale_intent), (old_time, old_time))

        fresh_intent = intents_dir / "fresh_intent.json"
        fresh_intent.write_text(
            json.dumps({"intent": "demo.task", "sender_app": "appA"}),
            encoding="utf-8",
        )

        dls = scan_dead_letters(self.bus_dir, max_age_hours=24)
        self.assertEqual(len(dls), 1)
        self.assertEqual(dls[0]["file_name"], "stale_intent.json")

    def test_07_clean_dead_letters_archives_intents_and_preserves_handover(self):
        """测试死信清理将 intents/ 超期意图安全归档并保留 handover.json"""
        import json
        import os
        import time
        from agy_builder.fleet_patrol import clean_dead_letters

        old_time = time.time() - 48 * 3600
        handover_file = self.bus_dir / "handover.json"
        handover_file.write_text(json.dumps({"summary": "keep me"}), encoding="utf-8")
        os.utime(str(handover_file), (old_time, old_time))

        intents_dir = self.bus_dir / "intents"
        intents_dir.mkdir(parents=True, exist_ok=True)
        stale_intent = intents_dir / "stale_intent.json"
        stale_intent.write_text(
            json.dumps({"intent": "demo.task", "sender_app": "appA"}),
            encoding="utf-8",
        )
        os.utime(str(stale_intent), (old_time, old_time))

        cleaned = clean_dead_letters(bus_dir=self.bus_dir, max_age_hours=24)
        self.assertEqual(cleaned, 1)
        self.assertTrue(handover_file.exists())
        self.assertFalse(stale_intent.exists())
        self.assertTrue((self.bus_dir / "archive" / "stale_intent.json").is_file())


if __name__ == "__main__":
    unittest.main()
