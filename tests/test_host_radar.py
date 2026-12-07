"""
Unit & Integration Tests for HostEnvironmentInspector, UpdateRadar, and FleetDoctor
"""
import os
import json
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.host_radar import HostEnvironmentInspector, UpdateRadar, FleetDoctor
from agy_builder.cli import main

class TestHostRadar(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="agy_radar_test_")
        self.workspace = Path(self.tmp_dir)

        # 构建模拟的 .gemini/antigravity 结构
        self.gemini_home = self.workspace / ".gemini"
        self.antigravity_dir = self.gemini_home / "antigravity"
        self.builtin_skills_dir = self.antigravity_dir / "builtin" / "skills"
        self.builtin_skills_dir.mkdir(parents=True, exist_ok=True)

        # 模拟内置技能
        s1 = self.builtin_skills_dir / "demo-skill"
        s1.mkdir()
        (s1 / "SKILL.md").write_text("# Demo Skill\n", encoding="utf-8")

        # 模拟 mcp_config.json
        mcp_cfg = {
            "mcpServers": {
                "test-mcp": {"command": "node", "args": ["index.js"]}
            }
        }
        (self.antigravity_dir / "mcp_config.json").write_text(json.dumps(mcp_cfg), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_host_inspector(self):
        inspector = HostEnvironmentInspector(gemini_home=str(self.gemini_home))
        info = inspector.inspect()

        self.assertTrue(info["antigravity_installed"])
        self.assertEqual(info["builtin_skills_count"], 1)
        self.assertEqual(info["builtin_skills"][0]["name"], "demo-skill")
        self.assertEqual(info["mcp_servers_count"], 1)
        self.assertEqual(info["mcp_servers"][0]["name"], "test-mcp")
        self.assertIn("terminal_accuracy", info["model_profile"])

    def test_update_radar_fingerprint_and_diff(self):
        cache_file = self.workspace / "fingerprint_cache.json"
        radar = UpdateRadar(gemini_home=str(self.gemini_home), cache_file=str(cache_file))

        # 1. 首次检查，建立初始指纹基线
        res1 = radar.check_local_updates(save_if_new=True)
        self.assertEqual(res1["status"], "baseline_established")
        self.assertFalse(res1["changed"])
        self.assertTrue(cache_file.exists())

        # 2. 第二次检查，无任何物理变动
        res2 = radar.check_local_updates()
        self.assertEqual(res2["status"], "up_to_date")
        self.assertFalse(res2["changed"])

        # 3. 产生物理更新（如新增内置技能）
        new_skill = self.builtin_skills_dir / "new-ai-skill"
        new_skill.mkdir()
        (new_skill / "SKILL.md").write_text("# New AI Skill\n", encoding="utf-8")

        # 4. 再次检查，立即捕获到底层更新变动
        res3 = radar.check_local_updates(save_if_new=True)
        self.assertEqual(res3["status"], "updated")
        self.assertTrue(res3["changed"])
        self.assertIn("检测到本地反重力客户端底层组件已更新", res3["message"])

    def test_fleet_doctor_diagnosis(self):
        fleet_root = self.workspace / "desktop"
        fleet_root.mkdir()

        # 优质项目 A: 满分/优秀
        proj_a = fleet_root / "ProjectA"
        proj_a.mkdir()
        (proj_a / ".agents" / "rules").mkdir(parents=True)
        (proj_a / ".agents" / "rules" / "GEMINI.md").write_text("# Gemini\n", encoding="utf-8")
        (proj_a / ".agents" / "rules" / "TOKEN_GUARD.md").write_text("# Guard\n", encoding="utf-8")
        (proj_a / ".agents" / "mcp_config.json").write_text("{}", encoding="utf-8")
        s_dir = proj_a / ".agents" / "skills" / "my-skill"
        s_dir.mkdir(parents=True)
        (s_dir / "SKILL.md").write_text("# Skill\n", encoding="utf-8")
        t_dir = proj_a / "tests"
        t_dir.mkdir()
        (t_dir / "test_app.py").write_text("def test_ok(): pass\n", encoding="utf-8")

        # 残缺项目 B: 缺少 TOKEN_GUARD 与测试
        proj_b = fleet_root / "ProjectB"
        proj_b.mkdir()
        (proj_b / "main.py").write_text("print('hello')\n", encoding="utf-8")

        # 非项目目录 C: 忽略
        (fleet_root / "random_folder").mkdir()

        doctor = FleetDoctor(root_dir=str(fleet_root))
        reports = doctor.scan_fleet()

        self.assertEqual(len(reports), 2)
        rep_a = next(r for r in reports if r["name"] == "ProjectA")
        rep_b = next(r for r in reports if r["name"] == "ProjectB")

        self.assertEqual(rep_a["score"], 100)
        self.assertEqual(rep_a["health_level"], "EXCELLENT")

        self.assertLess(rep_b["score"], 50)
        self.assertEqual(rep_b["health_level"], "AT_RISK")
        self.assertTrue(any("TOKEN_GUARD" in iss for iss in rep_b["issues"]))

    def test_cli_host_radar_and_fleet_doctor_help(self):
        sys_argv_backup = sys.argv
        try:
            sys.argv = ["cli.py", "host-radar", "--help"]
            with self.assertRaises(SystemExit) as cm:
                main()
            self.assertEqual(cm.exception.code, 0)

            sys.argv = ["cli.py", "fleet-doctor", "--help"]
            with self.assertRaises(SystemExit) as cm2:
                main()
            self.assertEqual(cm2.exception.code, 0)
        finally:
            sys.argv = sys_argv_backup

if __name__ == "__main__":
    unittest.main()
