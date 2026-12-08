"""
Tests for SPEC-36 Antigravity Sidecar Scaffold & Validator:
1. Scaffolding standard Web UI sidecar (sidecar.json, index.mjs, package.json, public/index.html)
2. Scaffolding daemon sidecar without Web UI
3. Physical validation gate (schema, name regex, restartPolicy, entrypoints)
4. Node.js syntax verification (node --check)
5. Tampered manifest / missing fields failure detection
6. Multi-directory sidecar discovery
7. Gatekeeper CLI subcommands (list, validate, scaffold)
"""
import os
import sys
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.sidecar_scaffold import SidecarScaffold
from agy_builder.gatekeeper import main as gk_main


class TestSidecarScaffold(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="test_sidecar_"))

    def tearDown(self):
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_scaffold_default_structure(self):
        """Scaffold standard sidecar with Web UI and verify all files and schemas."""
        sc_dir = self.test_dir / "my-monitor"
        res = SidecarScaffold.scaffold(
            name="my-monitor",
            display_name="监控大盘",
            description="实况监控指标",
            has_ui=True,
            target_dir=str(sc_dir)
        )
        self.assertEqual(res["status"], "CREATED")
        self.assertTrue((sc_dir / "sidecar.json").exists())
        self.assertTrue((sc_dir / "index.mjs").exists())
        self.assertTrue((sc_dir / "package.json").exists())
        self.assertTrue((sc_dir / "public" / "index.html").exists())

        # Verify sidecar.json content
        manifest = json.loads((sc_dir / "sidecar.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "my-monitor")
        self.assertEqual(manifest["displayName"], "监控大盘")
        self.assertTrue(manifest["has_web_ui"])
        self.assertIn("SIDECAR_UI_ENTRYPOINT_AUX_PANE", manifest["entrypoints"])
        self.assertEqual(manifest["restartPolicy"], "on-failure")

    def test_02_scaffold_daemon_no_ui(self):
        """Scaffold headless daemon sidecar without Web UI."""
        sc_dir = self.test_dir / "daemon-sync"
        res = SidecarScaffold.scaffold(
            name="daemon-sync",
            has_ui=False,
            target_dir=str(sc_dir),
            restart_policy="always"
        )
        self.assertEqual(res["status"], "CREATED")
        self.assertFalse((sc_dir / "public" / "index.html").exists())
        manifest = json.loads((sc_dir / "sidecar.json").read_text(encoding="utf-8"))
        self.assertFalse(manifest["has_web_ui"])
        self.assertEqual(manifest["entrypoints"], [])
        self.assertEqual(manifest["restartPolicy"], "always")

    def test_03_validation_pass_and_node_syntax(self):
        """Verify created sidecar passes physical validation and Node.js syntax check."""
        sc_dir = self.test_dir / "valid-app"
        SidecarScaffold.scaffold(name="valid-app", target_dir=str(sc_dir))

        val = SidecarScaffold.validate(str(sc_dir))
        self.assertTrue(val["valid"], f"Validation failed: {val['errors']}")
        self.assertEqual(len(val["errors"]), 0)

    def test_04_name_and_policy_rejection(self):
        """Verify invalid name formats and invalid restart policies are rejected."""
        # Invalid name (uppercase, spaces, special chars)
        with self.assertRaises(ValueError):
            SidecarScaffold.scaffold(name="My_Sidecar!", target_dir=str(self.test_dir / "err"))

        with self.assertRaises(ValueError):
            SidecarScaffold.scaffold(name="my-app", restart_policy="invalid_policy", target_dir=str(self.test_dir / "err2"))

    def test_05_tampered_manifest_detection(self):
        """Verify validator catches missing required fields and corrupt JSON."""
        sc_dir = self.test_dir / "tampered-app"
        SidecarScaffold.scaffold(name="tampered-app", target_dir=str(sc_dir))

        # Tamper manifest: remove displayName and set bad restartPolicy
        m_file = sc_dir / "sidecar.json"
        data = json.loads(m_file.read_text(encoding="utf-8"))
        del data["displayName"]
        data["restartPolicy"] = "UNKNOWN_POLICY"
        m_file.write_text(json.dumps(data), encoding="utf-8")

        val = SidecarScaffold.validate(str(sc_dir))
        self.assertFalse(val["valid"])
        err_str = " ".join(val["errors"])
        self.assertIn("displayName", err_str)
        self.assertIn("restartPolicy", err_str)

    def test_06_node_syntax_error_detection(self):
        """Verify validator flags JavaScript syntax errors in entrypoint."""
        sc_dir = self.test_dir / "syntax-error-app"
        SidecarScaffold.scaffold(name="syntax-error-app", target_dir=str(sc_dir))

        # Inject invalid JS syntax
        (sc_dir / "index.mjs").write_text("const broken = ;;; function {{{", encoding="utf-8")
        val = SidecarScaffold.validate(str(sc_dir))
        self.assertFalse(val["valid"])
        self.assertTrue(any("syntax error" in e.lower() for e in val["errors"]))

    def test_07_list_sidecars_discovery(self):
        """Verify discovery finds multiple sidecars across directories."""
        sc1 = self.test_dir / "sc-alpha"
        sc2 = self.test_dir / "sc-beta"
        SidecarScaffold.scaffold(name="sc-alpha", target_dir=str(sc1))
        SidecarScaffold.scaffold(name="sc-beta", target_dir=str(sc2))

        discovered = SidecarScaffold.list_sidecars(search_roots=[str(self.test_dir)])
        names = {item["name"] for item in discovered}
        self.assertIn("sc-alpha", names)
        self.assertIn("sc-beta", names)

    def test_08_cli_commands(self):
        """Verify gatekeeper sidecar CLI subcommands exit with code 0."""
        target_dir = str(self.test_dir / "cli-scaffolded")
        # 1. scaffold
        code1 = gk_main(["sidecar", "scaffold", "--name", "cli-test-app", "--dir", target_dir])
        self.assertEqual(code1, 0)

        # 2. validate
        code2 = gk_main(["sidecar", "validate", target_dir])
        self.assertEqual(code2, 0)

        # 3. list
        code3 = gk_main(["sidecar", "list"])
        self.assertEqual(code3, 0)


if __name__ == "__main__":
    unittest.main()
