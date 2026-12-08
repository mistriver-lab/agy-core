"""
Antigravity 2.0 - Automated Test Verification & Quality Gate Test Suite
测试验证全自动落地门禁系统集成测试
"""
import os
import sys
import json
import shutil
import tempfile
import unittest
import subprocess
import importlib.util
from pathlib import Path


import pytest
pytestmark = pytest.mark.slow
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from scripts.install_git_hooks import install_hook
from scripts.test_watcher_daemon import get_file_mtimes

class TestAutomatedVerificationPipeline(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_autoverify_")

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_generator_auto_verification(self):
        """测试新项目生成时自动链式触发三轮测试与满绿报告"""
        config = ProjectBuildConfig(
            project_name="auto-verify-app",
            output_dir=self.test_dir,
            template_id="universal-agent-starter",
            auto_verify=True,
            auto_heal=True
        )
        generator = AntigravityProjectGenerator(config)
        res = generator.generate()

        self.assertEqual(res["status"], "success")
        self.assertIn("verification_report", res)
        vr = res["verification_report"]
        self.assertIsNotNone(vr)
        self.assertTrue(vr["total_passed"], "新生成工程应自动通过全部三轮冒烟验证")
        self.assertEqual(len(vr["rounds"]), 3)

    def test_git_pre_commit_hook_installation(self):
        """测试 Git pre-commit 自动化测试门禁安装"""
        dummy_git = Path(self.test_dir) / "dummy_repo"
        dummy_git.mkdir(parents=True, exist_ok=True)
        # 初始化假 git 目录
        (dummy_git / ".git" / "hooks").mkdir(parents=True, exist_ok=True)

        installed = install_hook(str(dummy_git))
        self.assertTrue(installed)
        hook_path = dummy_git / ".git" / "hooks" / "pre-commit"
        self.assertTrue(hook_path.exists())
        content = hook_path.read_text(encoding="utf-8")
        self.assertIn("pytest", content)
        self.assertIn("exit 1", content)

    def test_post_turn_audit_clean_pass(self):
        """测试 Stop Hook 在无代码破坏时正常放行"""
        audit_script = ROOT_DIR / "scripts" / "post_turn_audit.py"
        self.assertTrue(audit_script.exists())

        proc = subprocess.run(
            [sys.executable, str(audit_script)],
            input=json.dumps({"terminationReason": "model_stop"}),
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
            timeout=30
        )
        self.assertEqual(proc.returncode, 0)
        out_data = json.loads(proc.stdout.strip())
        self.assertIn("decision", out_data)
        self.assertEqual(out_data["decision"], "allow")

    def test_post_turn_audit_agents_scripts_base_dir_and_dirty_repo(self):
        """测试 .agents/scripts/post_turn_audit.py 准确解析仓库根目录并在脏工作区正常执行 pytest"""
        loaded_mods = []
        for script_rel in [".agents/scripts/post_turn_audit.py", "scripts/post_turn_audit.py"]:
            script_path = ROOT_DIR / script_rel
            spec = importlib.util.spec_from_file_location(f"audit_{script_rel.replace('/', '_')}", str(script_path))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.assertEqual(mod.BASE_DIR, ROOT_DIR.resolve())
            self.assertEqual(
                mod.resolve_base_dir(ROOT_DIR / ".agents" / "scripts" / "post_turn_audit.py"),
                ROOT_DIR.resolve(),
            )
            self.assertEqual(
                mod.resolve_base_dir(ROOT_DIR / "scripts" / "post_turn_audit.py"),
                ROOT_DIR.resolve(),
            )
            loaded_mods.append(mod)

        repo = Path(self.test_dir) / "audit_repo"
        (repo / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
        (repo / "tests").mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)

        shutil.copy2(
            ROOT_DIR / ".agents" / "scripts" / "post_turn_audit.py",
            repo / ".agents" / "scripts" / "post_turn_audit.py",
        )
        (repo / "dirty_mod.py").write_text("x = 1\n", encoding="utf-8")
        (repo / "tests" / "test_builder.py").write_text(
            "def test_ok():\n    assert True\n",
            encoding="utf-8",
        )

        env = os.environ.copy()
        env.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        env.pop("ANTIGRAVITY_SOURCE_METADATA", None)

        proc_ok = subprocess.run(
            [sys.executable, "./scripts/post_turn_audit.py"],
            input=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(repo / ".agents"),
            env=env,
            timeout=30,
        )
        self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
        out_ok = json.loads(proc_ok.stdout.strip())
        self.assertEqual(out_ok.get("decision"), "allow")

        (repo / "tests" / "test_builder.py").write_text(
            "def test_fail():\n    assert False\n",
            encoding="utf-8",
        )
        proc_fail = subprocess.run(
            [sys.executable, "./scripts/post_turn_audit.py"],
            input=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(repo / ".agents"),
            env=env,
            timeout=30,
        )
        self.assertEqual(proc_fail.returncode, 0, msg=proc_fail.stderr)
        out_fail = json.loads(proc_fail.stdout.strip())
        self.assertEqual(out_fail.get("decision"), "continue")
        reason = out_fail.get("reason", "")
        self.assertTrue("test_fail" in reason or "assert False" in reason, msg=reason)
        self.assertNotIn("file or directory not found", reason.lower())

    def test_post_turn_audit_missing_gate_target_allows_stop(self):
        """测试当 tests/test_builder.py 缺失导致 pytest 返回 exit 4/5 时直接放行不误拦截"""
        repo = Path(self.test_dir) / "audit_missing_target_repo"
        (repo / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
        (repo / "tests").mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)

        shutil.copy2(
            ROOT_DIR / ".agents" / "scripts" / "post_turn_audit.py",
            repo / ".agents" / "scripts" / "post_turn_audit.py",
        )
        (repo / "dirty_mod.py").write_text("x = 1\n", encoding="utf-8")

        env = os.environ.copy()
        env.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        env.pop("ANTIGRAVITY_SOURCE_METADATA", None)

        proc = subprocess.run(
            [sys.executable, "./scripts/post_turn_audit.py"],
            input=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(repo / ".agents"),
            env=env,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        out = json.loads(proc.stdout.strip())
        self.assertEqual(out.get("decision"), "allow")
        self.assertIn("Gate target missing", proc.stderr)

    def test_watcher_mtime_scanner(self):
        """测试文件变动监听器的扫描逻辑"""
        mtimes = get_file_mtimes()
        self.assertIsInstance(mtimes, dict)
        self.assertGreater(len(mtimes), 0)
        # 确保关键目录文件被纳入监控
        has_builder = any("agy_builder" in k for k in mtimes.keys())
        self.assertTrue(has_builder)

if __name__ == "__main__":
    unittest.main()
