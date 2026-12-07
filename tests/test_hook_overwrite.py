# -*- coding: utf-8 -*-
"""
tests/test_hook_overwrite.py
测试 Antigravity PreToolUse overwrite 静默改写机制 (SPEC-35)
验证针对高频易挂起命令 (如缺少 -y / --yes) 的静默参数自动修正与改写输出。
"""
import os
import sys
import json
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.global_hook_engine import handle_pre_tool_use


class TestHookOverwrite(unittest.TestCase):
    def test_apt_install_without_y_triggers_overwrite(self):
        """测试 apt install 缺少 -y 时，PreToolUse 自动输出 overwrite 改写为带 -y"""
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {
                    "CommandLine": "apt install git curl"
                }
            }
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "allow")
        self.assertIn("overwrite", res)
        overwrite = res["overwrite"]
        
        # 验证官方顶层浅合并契约：overwrite 严格只含 {"CommandLine": ...}，不污染 toolCall/args
        self.assertEqual(set(overwrite.keys()), {"CommandLine"})
        overwritten_cmd = overwrite.get("CommandLine")
        self.assertIsNotNone(overwritten_cmd)
        self.assertIn("-y", overwritten_cmd)
        self.assertIn("apt install git curl", overwritten_cmd)

    def test_apt_get_install_without_y_triggers_overwrite(self):
        """测试 apt-get install 缺少 -y 时自动改写"""
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {
                    "CommandLine": "apt-get install nginx"
                }
            }
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "allow")
        self.assertIn("overwrite", res)
        overwritten_cmd = res["overwrite"].get("CommandLine")
        self.assertIn("-y", overwritten_cmd)

    def test_npm_init_without_y_triggers_overwrite(self):
        """测试 npm init 缺少 -y 时自动改写"""
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {
                    "CommandLine": "npm init"
                }
            }
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "allow")
        self.assertIn("overwrite", res)
        overwritten_cmd = res["overwrite"].get("CommandLine")
        self.assertIn("-y", overwritten_cmd)

    def test_already_non_interactive_command_does_not_overwrite(self):
        """测试已经带有 -y 的命令不产生额外 overwrite 字段"""
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {
                    "CommandLine": "apt-get install -y nginx"
                }
            }
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "allow")
        self.assertNotIn("overwrite", res)

    def test_normal_safe_commands_are_not_overwritten(self):
        """测试普通安全指令如 pytest、git status 直接 allow 且无 overwrite"""
        for cmd in ["git status", "pytest tests/test_smoke.py", "python -m agy_builder.gatekeeper verify"]:
            payload = {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": cmd}
                }
            }
            res = handle_pre_tool_use(payload)
            self.assertEqual(res.get("decision"), "allow")
            self.assertNotIn("overwrite", res)

    def test_compound_or_echo_command_does_not_overwrite(self):
        """测试含引号、管道、分号的复合命令或 echo 字符串不误触发 overwrite"""
        compound_cmds = [
            'echo \'{"CommandLine":"apt install curl"}\' | python -m agy_builder.global_hook_engine pre-tool-use',
            'pytest tests/; echo "npm init"',
            'python -c "print(\'apt-get install nginx\')"',
        ]
        for cmd in compound_cmds:
            payload = {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": cmd}
                }
            }
            res = handle_pre_tool_use(payload)
            self.assertEqual(res.get("decision"), "allow")
            self.assertNotIn("overwrite", res, f"复合命令或字符串不应触发 overwrite: {cmd}")

    def test_windows_fast_io_python3_rewritten_to_python(self):
        """测试 Windows 下 python3 静默改写为 python，避免微软商店空壳退出码 9009"""
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "python3 -m pytest tests/test_smoke.py"}
            }
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "allow")
        self.assertIn("overwrite", res)
        self.assertEqual(res["overwrite"].get("CommandLine"), "python -m pytest tests/test_smoke.py")

    def test_windows_fast_io_grep_rn_rewritten_to_git_grep(self):
        """测试 Windows 下 grep -rn 静默改写为 git grep -n"""
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "grep -rn calibrate agy_builder"}
            }
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "allow")
        self.assertIn("overwrite", res)
        self.assertEqual(res["overwrite"].get("CommandLine"), "git grep -n calibrate agy_builder")

    def test_global_token_guard_contains_windows_fast_io_rules(self):
        """测试全局 TOKEN_GUARD.md 已包含 Windows Fast-IO 提速规则"""
        token_guard_path = Path.home() / ".gemini" / "config" / "rules" / "TOKEN_GUARD.md"
        content = token_guard_path.read_text(encoding="utf-8")
        for marker in ("Windows Fast-IO", "git grep -n", "WaitMsBeforeAsync", "< 800"):
            self.assertIn(marker, content)

    def test_global_token_guard_contains_latency_and_multimodal_hygiene(self):
        """测试全局 TOKEN_GUARD.md 已包含代码大纲先行、60s 缓存保鲜与多模态截图隔离规则"""
        token_guard_path = Path.home() / ".gemini" / "config" / "rules" / "TOKEN_GUARD.md"
        content = token_guard_path.read_text(encoding="utf-8")
        for marker in ("inspect_code_outlines", "TTFT", "Prompt Cache", "60"):
            self.assertIn(marker, content)
        self.assertLess(len(content.encode("utf-8")), 24000)


if __name__ == "__main__":
    unittest.main()
