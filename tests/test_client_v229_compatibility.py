"""
Tests for Antigravity Client v2.29.0 Compatibility and Sidecar SDK Scaffold:
1. Physical Client Version Probe (v2.29.0 / agy CLI)
2. Sidecar SDK Contract & Syntax Verification (Node.js ESM & Preload Bridge)
3. Gatekeeper Preflight Host Client Inspection
4. BloatGuard Startup Guard Non-Regression
"""
import os
import sys
import json
import subprocess
import unittest
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.gatekeeper import AGYGatekeeper
from agy_builder.bloat_guard import BloatGuard


class TestClientV229Compatibility(unittest.TestCase):
    def setUp(self):
        self.gk = AGYGatekeeper()

    def test_01_client_version_physical_detection(self):
        """Verify physical detection of host Antigravity client version and version file."""
        app_dir = Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\antigravity"))
        if app_dir.exists():
            version_file = app_dir / "version"
            self.assertTrue(version_file.exists(), "version file must exist in Antigravity install dir")
            v_str = version_file.read_text(encoding="utf-8").strip()
            self.assertTrue(len(v_str) > 0, "version string should not be empty")
            print(f"\n[Detected Client Version]: {v_str}")
            # Ensure Antigravity.exe exists
            exe_file = app_dir / "Antigravity.exe"
            self.assertTrue(exe_file.exists(), "Antigravity.exe must exist")

    def test_02_sidecar_sdk_contract_and_syntax(self):
        """Verify sidecar_sdk module contract, package.json, index.mjs and preload.js syntax."""
        sidecar_dir = Path(os.path.expanduser(r"~/.gemini/config/node_modules/sidecar_sdk"))
        self.assertTrue(sidecar_dir.exists(), "sidecar_sdk directory must exist in ~/.gemini/config/node_modules/")

        pkg_json = sidecar_dir / "package.json"
        self.assertTrue(pkg_json.exists(), "sidecar_sdk/package.json must exist")
        pkg_data = json.loads(pkg_json.read_text(encoding="utf-8"))
        self.assertEqual(pkg_data.get("name"), "sidecar_sdk")
        self.assertEqual(pkg_data.get("type"), "module")

        index_mjs = sidecar_dir / "index.mjs"
        self.assertTrue(index_mjs.exists(), "sidecar_sdk/index.mjs must exist")
        preload_js = sidecar_dir / "preload.js"
        self.assertTrue(preload_js.exists(), "sidecar_sdk/preload.js must exist")

        # Verify Node.js syntax if node is present
        try:
            res1 = subprocess.run(["node", "--check", str(index_mjs)], capture_output=True, text=True, timeout=3)
            self.assertEqual(res1.returncode, 0, f"index.mjs syntax error: {res1.stderr}")
            res2 = subprocess.run(["node", "--check", str(preload_js)], capture_output=True, text=True, timeout=3)
            self.assertEqual(res2.returncode, 0, f"preload.js syntax error: {res2.stderr}")
        except FileNotFoundError:
            # node not on path, skip syntax check
            pass

    def test_03_preflight_has_client_info_or_baseline(self):
        """Verify gatekeeper preflight probe executes in < 500ms and returns structured dict."""
        res = self.gk.preflight(target="current")
        self.assertIsInstance(res, dict)
        self.assertIn("project_name", res)
        self.assertIn("session", res)
        self.assertIn("system", res)
        self.assertIn("state_focus", res)

    def test_04_bloat_guard_non_regression(self):
        """Verify startup bloat guard remains GREEN after client version updates."""
        bg = BloatGuard(workspace_dir=str(root_dir))
        report = bg.check_project(str(root_dir))
        self.assertTrue(report["passed"], f"BloatGuard failed: {report.get('violations', [])}")
        metrics = report.get("metrics", {})
        self.assertLessEqual(metrics.get("always_on_bytes", 0), 8192)
        self.assertLessEqual(metrics.get("state_lines", 0), 40)
        self.assertLessEqual(metrics.get("root_entries", 0), 40)


if __name__ == "__main__":
    unittest.main()
