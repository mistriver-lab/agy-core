"""
Unit tests for SPEC-17: Global Physical Circuit Breaker & Lifecycle Hooks Armor
(全域物理硬断路装甲与 Lifecycle Hooks 终极治理)
TDD 先红后绿前置测试套件，全面覆盖:
① PreInvocation 瞬态角色注入 (动态探查工作区子代理并生成 ephemeralMessage)；
② PreToolUse 内核级物理阻断 (拦截主线程手搓长脚本与高危自演)；
③ 子代理沙箱环境豁免 (AGY_SUBAGENT_ACTIVE=1 100% 豁免)；
④ 诊断与日常安全命令放行 (零误伤: git status / pytest / preflight)；
⑤ 全局 hooks.json 契约合规与一键装配验证。
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 目标导入模块 (待实现，前置预期红灯)
from agy_builder.global_hook_engine import (
    GlobalHookEngine,
    ConsecutiveMistakeBreaker,
    handle_pre_invocation,
    handle_pre_tool_use,
    generate_global_hooks_config,
    install_global_hooks,
)


class TestGlobalHookCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.workspace_dir = Path(self.tmp_dir.name)
        if "AGY_SUBAGENT_ACTIVE" in os.environ:
            del os.environ["AGY_SUBAGENT_ACTIVE"]

    def tearDown(self):
        self.tmp_dir.cleanup()
        if "AGY_SUBAGENT_ACTIVE" in os.environ:
            del os.environ["AGY_SUBAGENT_ACTIVE"]

    def test_01_pre_invocation_injects_workspace_subagents(self):
        """场景①: PreInvocation 动态感知工作区子代理并注入瞬态系统消息"""
        subagents_dir = self.workspace_dir / ".agents" / "subagents"
        subagents_dir.mkdir(parents=True, exist_ok=True)

        # 模拟写入两席业务专属子代理
        writer_json = subagents_dir / "novel_writer.json"
        writer_json.write_text(json.dumps({
            "name": "novel_writer",
            "role": "长篇小说主笔作家",
            "description": "专司高突发度正文撰写"
        }), encoding="utf-8")

        auditor_json = subagents_dir / "lore_auditor.json"
        auditor_json.write_text(json.dumps({
            "name": "lore_auditor",
            "role": "世界观考据官",
            "description": "专司人设与伏笔防吃书审查"
        }), encoding="utf-8")

        payload = {
            "conversationId": "test-cid-1234",
            "workspacePaths": [str(self.workspace_dir)],
            "invocationNum": 1,
            "initialNumSteps": 0
        }

        res = handle_pre_invocation(payload)
        self.assertIn("injectSteps", res)
        self.assertTrue(len(res["injectSteps"]) > 0)
        ephemeral = res["injectSteps"][0].get("ephemeralMessage", "")
        self.assertIn("novel_writer", ephemeral)
        self.assertIn("lore_auditor", ephemeral)
        self.assertIn("AGY-OS 物理铁律", ephemeral)
        self.assertIn("invoke_subagent", ephemeral)

    def test_02_pre_invocation_handles_empty_subagents_gracefully(self):
        """场景②: 工作区无私有子代理时，PreInvocation 注入母港通用基石子代理提示"""
        payload = {
            "conversationId": "test-cid-5678",
            "workspacePaths": [str(self.workspace_dir)],
            "invocationNum": 1,
            "initialNumSteps": 0
        }
        res = handle_pre_invocation(payload)
        self.assertIn("injectSteps", res)
        ephemeral = res["injectSteps"][0].get("ephemeralMessage", "")
        self.assertIn("fullstack-coder", ephemeral)
        self.assertIn("github-and-code-researcher", ephemeral)

    def test_03_pre_tool_use_denies_complex_inline_script(self):
        """场景③: PreToolUse 物理拦截 >= 800 字符的主线程超长巨型内联脚本，放行 < 800 字符的常规诊断脚本"""
        # 1. 常规轻量诊断内联脚本 (< 800 字符，即便含 import/open/for/;) 必须 0 误杀放行
        diag_cmd = 'python -c "import os, sys, json; files = [f for f in os.listdir(\'.\') if f.endswith(\'.py\')]; print(len(files))"'
        self.assertLess(len(diag_cmd), 800)
        res_diag = handle_pre_tool_use({
            "toolCall": {"name": "run_command", "args": {"CommandLine": diag_cmd}},
            "stepIdx": 1,
            "workspacePaths": [str(self.workspace_dir)]
        })
        self.assertEqual(res_diag.get("decision"), "allow")

        # 2. 超长巨型内联脚本 (>= 800 字符) 必须物理拦截
        monster_cmd = 'python -c "' + ("import os, sys, json; x = [f for f in os.listdir('.')]; " * 16) + '"'
        self.assertGreaterEqual(len(monster_cmd), 800)
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {
                    "CommandLine": monster_cmd
                }
            },
            "stepIdx": 2,
            "workspacePaths": [str(self.workspace_dir)]
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("物理硬阻断", res.get("reason", ""))
        self.assertIn("invoke_subagent", res.get("reason", ""))

    def test_04_pre_tool_use_allows_safe_and_diagnostic_commands(self):
        """场景④: PreToolUse 零误伤放行常规诊断与测试指令"""
        safe_cmds = [
            "git status",
            "pytest tests/test_smoke.py",
            "python -m agy_builder.gatekeeper preflight",
            "dir",
            "python -m agy_builder.gatekeeper patrol",
            'python -c "import json; print(len(json.loads(open(\'STATE.md\').read())))"',
        ]
        for cmd in safe_cmds:
            payload = {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": cmd}
                },
                "stepIdx": 1,
                "workspacePaths": [str(self.workspace_dir)]
            }
            res = handle_pre_tool_use(payload)
            self.assertEqual(res.get("decision"), "allow", f"Safe command should be allowed: {cmd}")

    def test_05_pre_tool_use_exempts_subagent_environment(self):
        """场景⑤: 子代理沙箱环境 (AGY_SUBAGENT_ACTIVE=1) 拥有完整豁免权"""
        os.environ["AGY_SUBAGENT_ACTIVE"] = "1"
        monster_cmd = 'python -c "' + ("import os, sys, json; x = [f for f in os.listdir('.')]; " * 16) + '"'
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {
                    "CommandLine": monster_cmd
                }
            },
            "stepIdx": 5,
            "workspacePaths": [str(self.workspace_dir)]
        }
        res = handle_pre_tool_use(payload)
        self.assertEqual(res.get("decision"), "allow")

    def test_06_global_hooks_config_schema_conformance(self):
        """场景⑥: 生成的 hooks.json 配置契约与官方 schema 完全相符 (SPEC-39/40 默认挂载首步轻量 smart-pre-invocation)"""
        cfg = generate_global_hooks_config(python_exe="python")
        self.assertIn("agy-global-circuit-breaker", cfg)
        breaker = cfg["agy-global-circuit-breaker"]
        self.assertTrue(breaker.get("enabled", False))
        self.assertIn("PreInvocation", breaker)
        self.assertIn("smart-pre-invocation", breaker["PreInvocation"][0]["command"])
        self.assertNotIn("hooks", breaker["PreInvocation"][0])
        self.assertIn("PreToolUse", breaker)

        # 检查 PreToolUse 结构符合官方分组规范
        pre_tool = breaker["PreToolUse"]
        self.assertTrue(isinstance(pre_tool, list))
        self.assertIn("run_command", pre_tool[0]["matcher"])
        self.assertEqual(pre_tool[0]["hooks"][0]["type"], "command")

        # 显式关闭 smart_pre_invocation 时不包含 PreInvocation
        cfg_no_pre = generate_global_hooks_config(python_exe="python", include_smart_pre_invocation=False)
        self.assertNotIn("PreInvocation", cfg_no_pre["agy-global-circuit-breaker"])

        # 显式传入 include_pre_invocation=True 时兼容生成旧版 pre-invocation
        cfg_with_pre = generate_global_hooks_config(python_exe="python", include_pre_invocation=True)
        self.assertIn("PreInvocation", cfg_with_pre["agy-global-circuit-breaker"])
        self.assertRegex(cfg_with_pre["agy-global-circuit-breaker"]["PreInvocation"][0]["command"], r"\spre-invocation$")

    def test_07_consecutive_mistake_breaker(self):
        """场景⑦: SPEC-18 ConsecutiveMistakeBreaker 连续错误与死循环检测验证"""
        breaker = GlobalHookEngine.ConsecutiveMistakeBreaker(
            max_auto_steps=20,
            max_consecutive_errors=3,
            max_identical_calls=3
        )
        # 正常 12 步不同调用 -> 0 打断
        for i in range(12):
            r = breaker.record_step(f"tool_{i}", f"arg_{i}", is_error=False)
            self.assertFalse(r["should_interrupt"])

        # 连续 3 次报错 -> 立即熔断
        err_breaker = ConsecutiveMistakeBreaker()
        self.assertFalse(err_breaker.record_step("t1", "a1", is_error=True)["should_interrupt"])
        self.assertFalse(err_breaker.record_step("t2", "a2", is_error=True)["should_interrupt"])
        res_err = err_breaker.record_step("t3", "a3", is_error=True)
        self.assertTrue(res_err["should_interrupt"])
        self.assertEqual(res_err["reason"], "consecutive_errors_exceeded")

        # 连续 3 次完全相同调用 -> 立即熔断
        loop_breaker = ConsecutiveMistakeBreaker()
        self.assertFalse(loop_breaker.record_step("run_command", "same_cmd", is_error=False)["should_interrupt"])
        self.assertFalse(loop_breaker.record_step("run_command", "same_cmd", is_error=False)["should_interrupt"])
        res_loop = loop_breaker.record_step("run_command", "same_cmd", is_error=False)
        self.assertTrue(res_loop["should_interrupt"])
        self.assertEqual(res_loop["reason"], "identical_tool_repetition_loop")

    def test_08_sync_fleet_flow_rules(self):
        """场景⑧: 验证母港全域规则同步引擎微创替换旧版 3 步与 60/80 步打断条款"""
        app_rules_dir = self.workspace_dir / "DemoApp" / ".agents" / "rules"
        app_rules_dir.mkdir(parents=True, exist_ok=True)
        token_md = app_rules_dir / "TOKEN_GUARD.md"
        token_md.write_text(
            "1. **步数阶梯警报**: 步数 ≥ 60 步提示准备交接，步数 ≥ 80 步强制向用户发出【换窗减负预警】并生成 `STATE.md`。\n",
            encoding="utf-8"
        )
        from agy_builder.context_budget import (
            YELLOW_CONTEXT_TOKENS_K,
            RED_CONTEXT_TOKENS_K,
            YELLOW_STEP_THRESHOLD,
            RED_STEP_THRESHOLD,
        )
        res = GlobalHookEngine.sync_fleet_flow_rules(desktop_dir=self.workspace_dir)
        self.assertEqual(res["updated_count"], 1)
        updated_text = token_md.read_text(encoding="utf-8")
        self.assertIn(f"{int(YELLOW_CONTEXT_TOKENS_K)}k", updated_text)
        self.assertIn(f"{int(RED_CONTEXT_TOKENS_K)}k", updated_text)
        self.assertIn(str(YELLOW_STEP_THRESHOLD), updated_text)
        self.assertIn(str(RED_STEP_THRESHOLD), updated_text)
        self.assertIn("/compact", updated_text)
        self.assertNotIn("步数 ≥ 60 步", updated_text)

    def test_09_pre_tool_use_allows_subagent_unspecified_or_inherit_model(self):
        """场景⑨: PreToolUse 放行 invoke_subagent 缺省或指定 inherit（已取消硬拦截）"""
        # 1. 缺省 Model (默认 inherit) -> 放行 allow
        payload_default = {
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "Prompt": "扫描当前目录代码并提取所有函数名",
                    "TypeName": "research",
                    "Role": "Researcher"
                }
            }
        }
        res_default = handle_pre_tool_use(payload_default)
        self.assertEqual(res_default.get("decision"), "allow")

        # 2. 显式传入 Model='inherit' -> 放行 allow
        payload_inherit = {
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "Model": "inherit",
                    "Prompt": "运行 pytest 并回传测试结果摘要",
                    "TypeName": "tester",
                    "Role": "Tester"
                }
            }
        }
        res_inherit = handle_pre_tool_use(payload_inherit)
        self.assertEqual(res_inherit.get("decision"), "allow")

    def test_10_pre_tool_use_allows_subagent_flash_or_pro_or_high_complexity(self):
        """场景⑩: PreToolUse 验证显式指定 flash/pro 或核心高难任务的正常放行"""
        # 1. 显式指定 Model='flash' -> allow
        res_flash = handle_pre_tool_use({
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "Model": "flash",
                    "Prompt": "轻度检索文件列表",
                    "TypeName": "research",
                    "Role": "Researcher"
                }
            }
        })
        self.assertEqual(res_flash.get("decision"), "allow")

        # 2. 显式指定 Model='pro' -> allow
        res_pro = handle_pre_tool_use({
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "Model": "pro",
                    "Prompt": "编写常规单元测试",
                    "TypeName": "tester",
                    "Role": "Tester"
                }
            }
        })
        self.assertEqual(res_pro.get("decision"), "allow")

        # 3. 高难核心攻坚任务允许使用 inherit 直通旗舰模型 -> allow
        res_complex = handle_pre_tool_use({
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "Model": "inherit",
                    "Prompt": "攻坚底层并发竞争与状态机死锁高熵核心算法重构",
                    "TypeName": "architect",
                    "Role": "Architect"
                }
            }
        })
        self.assertEqual(res_complex.get("decision"), "allow")

    def test_11_pre_tool_use_avoids_false_positive_on_literal_mentions(self):
        """场景⑪: PreToolUse 消除对只读检索/提交描述中字面关键词的误伤，同时守住真实危险命令底线"""
        # 1. commit message 中提及 git clone 或超长描述里包含 python -c 字面量应放行
        safe_literal_cmds = [
            'git commit -m "fix git clone false positive"',
            'git commit -m "docs: mention python -c diagnostics ' + ('x' * 820) + '"',
            'git grep -n "rm -rf /" agy_builder/',
            'git log --grep="drop table" -n 5',
        ]
        for cmd in safe_literal_cmds:
            res = handle_pre_tool_use({
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                "stepIdx": 1,
                "workspacePaths": [str(self.workspace_dir)],
            })
            self.assertEqual(res.get("decision"), "allow", f"Expected allow for literal mention cmd: {cmd[:80]}")

        # 2. 真实子命令拼接的 git clone 或危险命令必须继续硬拦截
        real_blocked_cmds = [
            "cd /tmp && git clone https://github.com/example/repo.git",
            'git grep -n "foo" && rm -rf /',
            'bash -c "rm -rf /"',
        ]
        for cmd in real_blocked_cmds:
            res = handle_pre_tool_use({
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                "stepIdx": 2,
                "workspacePaths": [str(self.workspace_dir)],
            })
            self.assertEqual(res.get("decision"), "deny", f"Expected deny for dangerous/clone cmd: {cmd}")

        # 3. 多空格危险指令变体与 run_command 改写线上 hooks.json 必须硬拦截
        extra_blocked_cmds = [
            "echo '{}' > ~/.gemini/config/hooks.json",
            "rm -rf  /",
            "git push -f origin main",
        ]
        for cmd in extra_blocked_cmds:
            res = handle_pre_tool_use({
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                "stepIdx": 3,
                "workspacePaths": [str(self.workspace_dir)],
            })
            self.assertEqual(res.get("decision"), "deny", f"Expected deny for cmd: {cmd}")


if __name__ == "__main__":
    unittest.main()

