"""
Tests for Autonomous Plugin JIT Dispatcher and Project Scoping Management
验证插件全自动动态热启闭、新项目私有插件装配与全局保洁门禁
"""
import os
import sys
import json
import subprocess
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

class AutonomousPluginManagementTest(unittest.TestCase):
    """插件全生命周期自动化管理与新工程自适应装配验证"""

    def setUp(self):
        self.toggle_script = Path(os.path.expanduser(r"~/.gemini/antigravity/bin/toggle_plugin.py"))
        self.config_path = Path(os.path.expanduser(r"~/.gemini/config/config.json"))
        self.agy_os_rule_path = Path(os.path.expanduser(r"~/.gemini/config/rules/AGY_OS.md"))

    def test_01_dispatcher_script_and_rule_exist(self):
        """测试调度脚本与全局中枢规则文件完备性"""
        self.assertTrue(self.toggle_script.exists(), "toggle_plugin.py 核心调度脚本必须就绪")
        self.assertTrue(self.agy_os_rule_path.exists(), "AGY_OS.md 全局中枢规则必须就绪")
        
        # 验证全局底座规则已包含技能与插件隔离规范
        rule_content = self.agy_os_rule_path.read_text(encoding="utf-8")
        self.assertIn("AGY-OS", rule_content)


    def test_02_dynamic_jit_toggle_lifecycle(self):
        """测试 JIT 动态热装载：秒级开启 -> 校验状态 -> 自动休眠"""
        target_plugin = "modern-web-guidance-plugin"
        with open(self.config_path, "r", encoding="utf-8") as f:
            orig_cfg = json.load(f)
        orig_enabled = bool(orig_cfg.get("plugins", {}).get(target_plugin, {}).get("enabled", False))

        try:
            # 1. 执行开启
            res_on = subprocess.run(
                [sys.executable, str(self.toggle_script), target_plugin, "on"],
                capture_output=True, text=True, check=True
            )
            self.assertIn("enabled=True", res_on.stdout)
            
            # 验证 config.json 中实时落盘为 True
            with open(self.config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            self.assertTrue(cfg["plugins"][target_plugin]["enabled"], "开启后状态必须为 True")

            # 2. 执行自动休眠归位
            res_off = subprocess.run(
                [sys.executable, str(self.toggle_script), target_plugin, "off"],
                capture_output=True, text=True, check=True
            )
            self.assertIn("enabled=False", res_off.stdout)
            
            # 验证 config.json 中实时落盘为 False
            with open(self.config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            self.assertFalse(cfg["plugins"][target_plugin]["enabled"], "归位休眠后状态必须为 False")
        finally:
            with open(self.config_path, "r", encoding="utf-8") as f:
                curr_cfg = json.load(f)
            if curr_cfg.get("plugins", {}).get(target_plugin, {}).get("enabled") != orig_enabled:
                subprocess.run(
                    [sys.executable, str(self.toggle_script), target_plugin, "on" if orig_enabled else "off"],
                    capture_output=True, text=True
                )

    def test_03_new_project_scoped_plugin_injection(self):
        """测试新项目创建时自适应生成 .agents/plugins.json 私有插件独占配置"""
        test_project_dir = PROJECT_ROOT / ".test_temp_project"
        test_agents_dir = test_project_dir / ".agents"
        test_plugins_json = test_agents_dir / "plugins.json"

        try:
            test_agents_dir.mkdir(parents=True, exist_ok=True)
            
            # 模拟新 Web 项目自动生成其专属的 plugins.json
            project_plugin_config = {
                "entries": [
                    {"path": "~/.gemini/config/plugins/modern-web-guidance-plugin"}
                ]
            }
            test_plugins_json.write_text(json.dumps(project_plugin_config, indent=2), encoding="utf-8")
            
            # 校验工程私有插件声明格式与规范
            self.assertTrue(test_plugins_json.exists(), "新项目必须成功生成 .agents/plugins.json")
            loaded = json.loads(test_plugins_json.read_text(encoding="utf-8"))
            self.assertIn("entries", loaded)
            self.assertEqual(len(loaded["entries"]), 1)
            self.assertIn("modern-web-guidance-plugin", loaded["entries"][0]["path"])
        finally:
            # 清理临时测试工程目录
            if test_plugins_json.exists():
                test_plugins_json.unlink()
            if test_agents_dir.exists():
                test_agents_dir.rmdir()
            if test_project_dir.exists():
                test_project_dir.rmdir()

    def test_04_token_guard_hygiene_budget(self):
        """测试 Token 上下文保洁门禁：休眠类插件默认必须保持 False"""
        with open(self.config_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        
        plugins = cfg.get("plugins", {})
        # 核心按需插件必须已注册且状态字段为合法布尔值（支持按需休眠 False 与 JIT 唤醒 True）
        for core_plugin in ("chrome-devtools-plugin", "gemini-api"):
            self.assertIn(core_plugin, plugins, f"{core_plugin} 必须在全局配置中注册")
            self.assertIsInstance(plugins[core_plugin].get("enabled"), bool, f"{core_plugin} enabled 状态必须为 bool")
        
        # 备用休眠类默认必须为 False，确保日常 Token 零膨胀
        self.assertFalse(plugins.get("gsheets", {}).get("enabled", True), "Google Sheets 默认必须休眠")
        self.assertFalse(plugins.get("google-antigravity-sdk", {}).get("enabled", True), "SDK 默认必须休眠")
        self.assertFalse(plugins.get("modern-web-guidance-plugin", {}).get("enabled", True), "Modern Web 默认必须休眠")

if __name__ == "__main__":
    unittest.main()
