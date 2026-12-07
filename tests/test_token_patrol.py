"""
Unit tests for agy_builder.token_patrol (zero-token daily patrol).
Does not register any real Windows Scheduled Task.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from agy_builder import token_patrol
from agy_builder.file_lock import file_lock


def _make_record(**overrides):
    base = {
        "cid": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        "project": "项目构建器",
        "date": "2026-12-03",
        "level": "HEALTHY",
        "active_steps": 20,
        "main_image_reads": 0,
        "oversized_agent_msgs": 0,
        "injection_waste": {},
        "actual_input_tokens": 100_000,
        "actual_cache_read_tokens": 900_000,
        "actual_output_tokens": 5_000,
        "total_tokens": 500_000,
        "checkpoint_count": 0,
    }
    base.update(overrides)
    return base


class TestTokenPatrol(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.patrol_home = Path(self.tmp_dir.name) / "token_patrol"
        self._orig_patrol_home = token_patrol.PATROL_HOME
        token_patrol.PATROL_HOME = self.patrol_home

    def tearDown(self):
        token_patrol.PATROL_HOME = self._orig_patrol_home
        self.tmp_dir.cleanup()

    def _fake_tg(self, by_date):
        def _scan(target_date=None):
            return list(by_date.get(target_date, []))

        return SimpleNamespace(scan_sessions=_scan)

    def test_01_idempotent_daily_run_force_and_failed_retry(self):
        tg = self._fake_tg({
            "2026-12-02": [_make_record(cid="11111111-1111-1111-1111-111111111111", date="2026-12-02")],
            "2026-12-03": [_make_record(cid="22222222-2222-2222-2222-222222222222", level="CRITICAL", active_steps=250)],
        })
        submitted = []

        res1 = token_patrol.run(today="2026-12-03", tg=tg, submit=lambda s: submitted.append(s) or {"status": "success"})
        self.assertEqual(res1["status"], "ok")
        self.assertEqual(len(submitted), 1)
        self.assertTrue((self.patrol_home / "reports" / "2026-12-03.md").is_file())
        self.assertTrue((self.patrol_home / "reports" / "2026-12-03.json").is_file())
        self.assertTrue((self.patrol_home / "LATEST.md").is_file())
        marker = json.loads((self.patrol_home / "last_run.json").read_text(encoding="utf-8"))
        self.assertEqual(marker["date"], "2026-12-03")
        self.assertEqual(marker["status"], "ok")

        # Second run same day is skipped and does not re-submit
        res2 = token_patrol.run(today="2026-12-03", tg=tg, submit=lambda s: submitted.append(s))
        self.assertEqual(res2["status"], "skipped_already_done")
        self.assertEqual(len(submitted), 1)

        # force=True reruns
        res3 = token_patrol.run(force=True, today="2026-12-03", tg=tg, submit=lambda s: submitted.append(s))
        self.assertEqual(res3["status"], "ok")
        self.assertEqual(len(submitted), 2)

        # A failed marker allows a retry on next run
        (self.patrol_home / "last_run.json").write_text(
            json.dumps({"date": "2026-12-03", "status": "failed"}), encoding="utf-8"
        )
        res4 = token_patrol.run(today="2026-12-03", tg=tg, submit=lambda s: submitted.append(s))
        self.assertEqual(res4["status"], "ok")
        self.assertEqual(len(submitted), 3)

    def test_02_held_lock_returns_skipped_locked(self):
        self.patrol_home.mkdir(parents=True, exist_ok=True)
        tg = self._fake_tg({})
        with file_lock(self.patrol_home / "run.lock", blocking=False) as acquired:
            self.assertTrue(acquired)
            res = token_patrol.run(today="2026-12-03", tg=tg, submit=lambda s: None)
            self.assertEqual(res["status"], "skipped_locked")

    def test_03_anomaly_rules_and_submit_gating(self):
        reports_dir = self.patrol_home / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        for d in ("2026-11-30", "2026-12-01", "2026-12-02"):
            (reports_dir / f"{d}.json").write_text(
                json.dumps({"scope_total_tokens": 10_000_000}), encoding="utf-8"
            )

        # Medium-only case: low cache hit + oversized msgs -> submit NOT called
        med_tg = self._fake_tg({
            "2026-12-03": [
                _make_record(
                    cid="33333333-3333-3333-3333-333333333333",
                    project="办公文档工坊",
                    actual_input_tokens=3_000_000,
                    actual_cache_read_tokens=3_000_000,
                    oversized_agent_msgs=22,
                )
            ]
        })
        med_submitted = []
        res_med = token_patrol.run(today="2026-12-03", tg=med_tg, submit=lambda s: med_submitted.append(s))
        self.assertEqual(res_med["status"], "ok")
        kinds_med = {a["kind"] for a in res_med["anomalies"]}
        self.assertIn("low_cache_hit", kinds_med)
        self.assertIn("oversized_agent_msgs", kinds_med)
        self.assertEqual(len(med_submitted), 0)

        # High anomalies: CRITICAL >=200 steps, stop_block, trend spike (>1.5x median 10M -> 20M)
        high_records = [
            _make_record(
                cid="44444444-4444-4444-4444-444444444444",
                level="CRITICAL",
                active_steps=250,
                actual_input_tokens=10_000_000,
                actual_cache_read_tokens=10_000_000,
                injection_waste={"stop_block": {"n": 2, "chars": 600, "replay_tokens": 1000}},
            )
        ]
        hist = token_patrol.load_history_totals(reports_dir, "2026-12-03")
        anomalies = token_patrol.detect_anomalies(high_records, hist)
        by_kind = {a["kind"]: a for a in anomalies}
        self.assertEqual(by_kind["critical_session"]["severity"], "high")
        self.assertEqual(by_kind["stop_block"]["severity"], "high")
        self.assertEqual(by_kind["usage_spike"]["severity"], "high")

    def test_04_build_register_script_contains_required_flags(self):
        script = token_patrol.build_register_script("09:30")
        for expected in (
            "-StartWhenAvailable",
            "AtLogOn",
            "IgnoreNew",
            "AGY-TokenPatrol-Daily",
            "-m agy_builder.token_patrol run",
        ):
            self.assertIn(expected, script)

    def test_05_cache_drop_regression_and_frequent_model_switch(self):
        # Medium cache drop (2) + frequent model switch (5) -> both medium
        med_records = [
            _make_record(
                cid="55555555-5555-5555-5555-555555555555",
                cache_drop_events=2,
                cache_drop_fresh_tokens=120_000,
                model_switches=5,
            )
        ]
        med_anomalies = {a["kind"]: a for a in token_patrol.detect_anomalies(med_records, [])}
        self.assertEqual(med_anomalies["cache_drop_regression"]["severity"], "medium")
        self.assertEqual(med_anomalies["frequent_model_switch"]["severity"], "medium")

        # High cache drop (>=5) -> high severity
        high_records = [
            _make_record(
                cid="66666666-6666-6666-6666-666666666666",
                cache_drop_events=6,
                cache_drop_fresh_tokens=2_500_000,
            )
        ]
        high_anomalies = {a["kind"]: a for a in token_patrol.detect_anomalies(high_records, [])}
        self.assertEqual(high_anomalies["cache_drop_regression"]["severity"], "high")
        self.assertIn("2.5M", high_anomalies["cache_drop_regression"]["detail"])


if __name__ == "__main__":
    unittest.main()
