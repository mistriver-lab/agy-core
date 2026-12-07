"""
Pre-implementation Verification Test Suite for SPEC-37:
Gemini Multi-Account Quota Sentinel & Failover Dispatcher.
Strictly follows 'Test First, Implement Later' (TDD Red Phase).
"""
import os
import sys
import json
import shutil
import unittest
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

# Attempt to import QuotaSentinel (will fail if not implemented)
try:
    from agy_builder.quota_sentinel import QuotaSentinel, QuotaAccount
except ImportError:
    QuotaSentinel = None
    QuotaAccount = None

from agy_builder.gatekeeper import main as gk_main


class TestQuotaSentinel(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(__file__).parent / "_test_quota_tmp"
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)
        self.test_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.test_dir / "quota_accounts.json"

    def tearDown(self):
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def _create_mock_accounts(self):
        accounts = [
            {
                "id": "acc_01",
                "label": "主账号 (Default Dev)",
                "status": "active",
                "quota_percent": 80,
                "model_quotas": {
                    "gemini-3.8-flash": 85,
                    "gemini-3.8-pro": 70
                },
                "rpm_limit": 60,
                "rpm_used": 15
            },
            {
                "id": "acc_02",
                "label": "备载账号 (Backup HighLoad)",
                "status": "standby",
                "quota_percent": 100,
                "model_quotas": {
                    "gemini-3.8-flash": 100,
                    "gemini-3.8-pro": 100
                },
                "rpm_limit": 60,
                "rpm_used": 0
            }
        ]
        self.config_path.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_01_import_and_schema_validation(self):
        """QuotaSentinel module must exist and validate schema."""
        self.assertIsNotNone(QuotaSentinel, "Module agy_builder.quota_sentinel must be implemented")
        sentinel = QuotaSentinel(config_path=str(self.config_path))
        self.assertTrue(hasattr(sentinel, "load_accounts"))
        self.assertTrue(hasattr(sentinel, "get_overview"))

    def test_02_load_accounts_and_overview(self):
        """Must load accounts and compute aggregate quota overview."""
        self.assertIsNotNone(QuotaSentinel, "QuotaSentinel not implemented")
        self._create_mock_accounts()
        sentinel = QuotaSentinel(config_path=str(self.config_path))
        overview = sentinel.get_overview()

        self.assertEqual(overview["status"], "ACTIVE")
        self.assertEqual(overview["poolSize"], 2)
        self.assertEqual(overview["activeAccountId"], "acc_01")
        self.assertIn("accounts", overview)
        self.assertEqual(len(overview["accounts"]), 2)

    def test_03_failover_recommendation_when_rate_limited(self):
        """Must automatically recommend failover switch when active account is depleted or 429."""
        self.assertIsNotNone(QuotaSentinel, "QuotaSentinel not implemented")
        self._create_mock_accounts()
        sentinel = QuotaSentinel(config_path=str(self.config_path))

        # Simulate active account quota depleted to 0%
        sentinel.mark_account_status("acc_01", "rate_limited", remaining_quota=0)
        overview = sentinel.get_overview()

        self.assertEqual(overview["recommendation"], "FAILOVER_RECOMMENDED")
        self.assertEqual(overview["suggestedNextId"], "acc_02")

    def test_04_gatekeeper_cli_commands(self):
        """Gatekeeper CLI must support `quota list` and `quota probe` subcommands."""
        self._create_mock_accounts()
        code1 = gk_main(["quota", "list", "--config", str(self.config_path)])
        self.assertEqual(code1, 0, "CLI quota list must return 0")

        code2 = gk_main(["quota", "probe", "--config", str(self.config_path)])
        self.assertEqual(code2, 0, "CLI quota probe must return 0")

    def test_05_quota_init_and_json_output(self):
        """Gatekeeper CLI must support `quota init` and JSON formatted output."""
        init_path = self.test_dir / "new_quota_pool.json"
        code_init = gk_main(["quota", "init", "--config", str(init_path), "--json"])
        self.assertEqual(code_init, 0, "CLI quota init must return 0")
        self.assertTrue(init_path.exists(), "Init config file must be created")

        # Test --json flag on list and probe
        code_list_json = gk_main(["quota", "list", "--config", str(init_path), "--json"])
        self.assertEqual(code_list_json, 0)

        code_probe_json = gk_main(["quota", "probe", "--config", str(init_path), "--json"])
        self.assertEqual(code_probe_json, 0)


if __name__ == "__main__":
    unittest.main()
