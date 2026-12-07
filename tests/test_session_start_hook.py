# -*- coding: utf-8 -*-
"""
tests/test_session_start_hook.py
测试 Antigravity SessionStart 内核级钩子 (SPEC-35)
验证会话启动时自动从 workspace 根目录提取 STATE.md 信息并构造 injectSteps 中的 systemMessage。
"""
import os
import sys
import json
import tempfile
import unittest
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.global_hook_engine import (
    handle_session_start,
    generate_global_hooks_config,
)


class TestSessionStartHook(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_session_start_extracts_state_md_to_system_message(self):
        """测试存在 STATE.md 时，自动提取焦点与待办并构造 injectSteps systemMessage"""
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`智能底座应用`\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`实施 SessionStart 钩子机制与真机验证`\n\n"
            "## 📋 任务推进与交付看板\n\n"
            "### ✅ 已达成里程碑\n"
            "- [x] 阶段一规则门禁完成\n\n"
            "### ⏳ 待办任务清单\n"
            "- [ ] 阶段二钩子测试验证\n"
            "- [ ] 阶段三子代理适配\n\n"
            "## 🧪 最近一次自动化门禁状态\n"
            "- **门禁评级**：🟢 [VERIFIED PASS] 21/21 满绿\n",
            encoding="utf-8"
        )

        payload = {
            "workspacePaths": [str(self.workspace)]
        }
        res = handle_session_start(payload)

        self.assertIsInstance(res, dict)
        self.assertIn("injectSteps", res)
        self.assertGreater(len(res["injectSteps"]), 0)

        step = res["injectSteps"][0]
        self.assertIn("systemMessage", step)
        # 官方规约：systemMessage 为嵌套对象
        self.assertIsInstance(step["systemMessage"], dict)
        sys_msg = step["systemMessage"]["systemMessage"]

        # 断言提取出的核心要素
        self.assertIn("现场复原", sys_msg)
        self.assertIn("实施 SessionStart 钩子机制与真机验证", sys_msg)
        self.assertIn("阶段二钩子测试验证", sys_msg)
        self.assertIn("🟢 PASS", sys_msg)

    def test_session_start_handles_missing_state_md_gracefully(self):
        """测试未创建 STATE.md 的工作区，返回友好提示引导初始化，不抛出异常"""
        payload = {
            "workspacePaths": [str(self.workspace)]
        }
        res = handle_session_start(payload)

        self.assertIsInstance(res, dict)
        self.assertIn("injectSteps", res)
        step = res["injectSteps"][0]
        self.assertIn("systemMessage", step)
        self.assertIn("未检测到 STATE.md", step["systemMessage"]["systemMessage"])

    def test_session_start_cli_stdin_stdout(self):
        """测试 CLI 通过 stdin/stdout 调用 session-start 动作"""
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# STATE.md\n## 🎯 当前核心推进焦点 (Active Focus)\n`CLI通道联调`\n",
            encoding="utf-8"
        )
        payload = json.dumps({"workspacePaths": [str(self.workspace)]})

        proc = subprocess.run(
            [sys.executable, "-m", "agy_builder.global_hook_engine", "session-start"],
            input=payload,
            text=True,
            encoding="utf-8",
            capture_output=True,
            cwd=str(PROJECT_ROOT)
        )
        self.assertEqual(proc.returncode, 0)
        output_data = json.loads(proc.stdout.strip())
        self.assertIn("injectSteps", output_data)
        self.assertIn("CLI通道联调", output_data["injectSteps"][0]["systemMessage"]["systemMessage"])

    def test_generate_global_hooks_config_includes_session_start(self):
        """测试 generate_global_hooks_config 默认包含 SessionStart 节点配置"""
        cfg = generate_global_hooks_config()
        breaker = cfg["agy-global-circuit-breaker"]
        self.assertIn("SessionStart", breaker)
        self.assertIsInstance(breaker["SessionStart"], list)
        self.assertGreater(len(breaker["SessionStart"]), 0)
        # 官方规约：SessionStart 为 Flat 结构，handler 直接位于列表中，禁止 hooks 分组包裹
        self.assertNotIn("hooks", breaker["SessionStart"][0])
        self.assertIn("session-start", breaker["SessionStart"][0]["command"])

    def test_session_start_extracts_asterisk_bullet_todos(self):
        """测试 STATE.md 使用 '* [ ]' 缩进列表时，SessionStart 仍能准确提取待办而非误报无待办"""
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# STATE.md\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`根治AGY-OS注册表测试污染`\n"
            "- 待办接力：\n"
            "  * [ ] P1: 修复注册表测试污染\n"
            "  * [ ] P2: 移除旧规则反弹逻辑\n",
            encoding="utf-8"
        )
        res = handle_session_start({"workspacePaths": [str(self.workspace)]})
        sys_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("P1: 修复注册表测试污染", sys_msg)
        self.assertNotIn("待办: 无待办", sys_msg)

    def test_session_start_injects_thinking_level_guidance(self):
        """测试 SessionStart 注入的选模辅助门禁必须包含思考等级与 Low/Medium/High/Extra 指导"""
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# STATE.md\n## 🎯 当前核心推进焦点 (Active Focus)\n`日常选模与思考等级检查`\n",
            encoding="utf-8"
        )
        res = handle_session_start({"workspacePaths": [str(self.workspace)]})
        sys_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
        for token in ("思考等级", "Low", "Medium", "High", "Extra", "Carbon"):
            self.assertIn(token, sys_msg)
        self.assertNotIn("Argon周池", sys_msg)
        self.assertLessEqual(len(sys_msg), 2400)

    def test_session_start_injects_builtin_image_generator_guidance(self):
        """测试 SessionStart 注入的选模辅助门禁包含内置 image-generator 与 Nano Banana 指引"""
        state_file = self.workspace / "STATE.md"
        state_file.write_text(
            "# STATE.md\n## 🎯 当前核心推进焦点 (Active Focus)\n`生图门禁注入验证`\n",
            encoding="utf-8"
        )
        res = handle_session_start({"workspacePaths": [str(self.workspace)]})
        sys_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("image-generator", sys_msg)
        self.assertIn("Nano Banana", sys_msg)

    def test_session_start_truth_source_ignores_todo_noise(self):
        """测试 SessionStart 真值分流仅基于工程名与焦点，不被待办中出现的'核验'等噪声词误判为制度工程"""
        ws = self.workspace / "项目构建器"
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "STATE.md").write_text(
            "# STATE.md\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`选模引擎升级`\n"
            "- 待办接力：\n"
            "  * [ ] 同步配网基建智能核验系统并核验\n",
            encoding="utf-8",
        )
        res = handle_session_start({"workspacePaths": [str(ws)]})
        sys_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("DETERMINISTIC_SYSTEM", sys_msg)
        self.assertNotIn("INSTITUTIONAL_RULE", sys_msg)


if __name__ == "__main__":
    unittest.main()
