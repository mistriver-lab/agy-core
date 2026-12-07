"""
Pre-implementation Verification Test Suite for agy-fleet-monitor Sidecar.
Strictly follows 'Test First, Implement Later' methodology.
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

from agy_builder.sidecar_scaffold import SidecarScaffold


class TestFleetMonitorSidecar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sidecar_dir = Path(os.path.expanduser(r"~/.gemini/config/sidecars/agy-fleet-monitor"))
        cls.manifest_path = cls.sidecar_dir / "sidecar.json"
        cls.index_path = cls.sidecar_dir / "index.mjs"
        cls.html_path = cls.sidecar_dir / "public" / "index.html"

    def test_01_manifest_aux_pane_contract(self):
        """Manifest must exist, declare has_web_ui, and expose SIDECAR_UI_ENTRYPOINT_AUX_PANE."""
        self.assertTrue(self.manifest_path.exists(), f"Missing manifest: {self.manifest_path}")
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest.get("name"), "agy-fleet-monitor")
        self.assertTrue(manifest.get("has_web_ui"), "has_web_ui must be True")
        self.assertIn(
            "SIDECAR_UI_ENTRYPOINT_AUX_PANE",
            manifest.get("entrypoints", []),
            "Must register AUX_PANE entrypoint for IDE sidebar pane"
        )
        self.assertEqual(manifest.get("restartPolicy"), "on-failure")

        # Must pass standard SidecarScaffold validator
        val = SidecarScaffold.validate(str(self.sidecar_dir))
        self.assertTrue(val["valid"], f"Scaffold validator failed: {val['errors']}")

    def test_02_node_syntax_and_entrypoint_integrity(self):
        """Entrypoint index.mjs must pass Node.js syntax verification."""
        self.assertTrue(self.index_path.exists(), f"Missing index.mjs: {self.index_path}")
        proc = subprocess.run(
            ["node", "--check", str(self.index_path)],
            capture_output=True,
            text=True,
            timeout=5
        )
        self.assertEqual(proc.returncode, 0, f"Node syntax error: {proc.stderr}")

    def test_03_api_endpoints_declared(self):
        """Backend index.mjs must define core monitoring endpoints."""
        code = self.index_path.read_text(encoding="utf-8")

        required_endpoints = [
            "/api/status",
            "/api/fleet/summary",
            "/api/session/health",
            "/api/bus/status",
            "/api/quota/overview",
        ]
        for ep in required_endpoints:
            self.assertIn(ep, code, f"Endpoint '{ep}' is missing from index.mjs")

    def test_04_dashboard_ui_elements(self):
        """Frontend public/index.html must have core metric cards and control actions."""
        self.assertTrue(self.html_path.exists(), f"Missing index.html: {self.html_path}")
        html = self.html_path.read_text(encoding="utf-8")

        # Key DOM containers & badges
        expected_tokens = [
            "fleet-card",       # Matrix card
            "token-meter",      # Step / token meter
            "bus-card",         # Enclave bus status
            "quota-card",       # Gemini quota preview
            "btn-refresh",      # Manual refresh button
            "btn-clean-dlq",    # Dead letter queue clean button
        ]
        for token in expected_tokens:
            self.assertIn(token, html, f"Missing required UI element or ID: '{token}' in index.html")

    def test_05_offline_env_resilience(self):
        """Entrypoint must be resilient to missing host environment variables in test/stand-alone mode."""
        code = self.index_path.read_text(encoding="utf-8")
        # Must handle missing ANTIGRAVITY_LS_ADDRESS or provide test/fallback port
        self.assertTrue(
            ("ANTIGRAVITY_LS_ADDRESS" in code or "fallback" in code.lower() or "catch" in code),
            "Must have resilience or fallback handling for non-injected environments"
        )


if __name__ == "__main__":
    unittest.main()
