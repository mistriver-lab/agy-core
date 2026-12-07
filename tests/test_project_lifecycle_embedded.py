"""
Antigravity 2.0 Embedded Project Lifecycle & Management Tests
验证新生成项目内置的 manage.py、项目管理.bat、project-lifecycle 技能及自适应升级双快照闭环
"""
import os
import json
import shutil
import tempfile
import unittest
import subprocess
import sys
import importlib.util
from pathlib import Path

# 引入项目构建器包
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.upgrader import ProjectUpgrader
from agy_builder.snapshot_manager import SnapshotManager

class TestEmbeddedProjectLifecycle(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_lifecycle_test_")
        self.config = ProjectBuildConfig(
            project_name="lifecycle-demo",
            output_dir=self.test_dir,
            template_id="universal-agent-starter",
            selected_skills=[],
            selected_mcp=["filesystem"]
        )
        self.generator = AntigravityProjectGenerator(self.config)
        self.gen_res = self.generator.generate()
        self.proj_path = Path(self.gen_res["project_path"])

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_scaffolded_project_has_lifecycle_assets(self):
        """验证新生成工程默认包含本地管理控制台与生命周期技能"""
        manage_py = self.proj_path / "manage.py"
        bat_file = self.proj_path / "项目管理.bat"
        lifecycle_skill = self.proj_path / ".agents" / "skills" / "project-lifecycle" / "SKILL.md"
        gemini_rule = self.proj_path / ".agents" / "rules" / "GEMINI.md"

        self.assertTrue(manage_py.exists(), "manage.py 必须内置在工程根目录")
        self.assertTrue(bat_file.exists(), "项目管理.bat 必须内置在工程根目录")
        self.assertTrue(lifecycle_skill.exists(), "project-lifecycle 技能包必须默认安装")
        self.assertTrue(gemini_rule.exists())

        # 验证 GEMINI.md 包含生命周期规则
        content = gemini_rule.read_text(encoding="utf-8")
        self.assertIn("项目自主生命周期与版本快照", content)
        self.assertIn("manage.py", content)

    def test_manage_py_cli_snapshot_and_rollback(self):
        """测试在生成项目中直接调用 manage.py 执行快照与自然语言式回退"""
        manage_py = self.proj_path / "manage.py"

        # 1. 执行快照
        cmd_snap = [sys.executable, str(manage_py), "snapshot", "--desc", "业务里程碑1"]
        res_snap = subprocess.run(cmd_snap, cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_snap.returncode, 0)
        self.assertIn("安全快照创建成功", res_snap.stdout)

        # 2. 列出快照
        cmd_list = [sys.executable, str(manage_py), "snapshots"]
        res_list = subprocess.run(cmd_list, cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_list.returncode, 0)
        self.assertIn("项目版本快照时间轴", res_list.stdout)
        self.assertIn("业务里程碑1", res_list.stdout)

        # 3. 产生污染改动
        dirty_file = self.proj_path / "src" / "unexpected_leak.txt"
        dirty_file.parent.mkdir(parents=True, exist_ok=True)
        dirty_file.write_text("should be rolled back", encoding="utf-8")
        self.assertTrue(dirty_file.exists())

        # 4. 执行自然语言式无 ID 回退 (自动识别上一版本，并生成救援快照)
        cmd_rollback = [sys.executable, str(manage_py), "rollback"]
        res_rb = subprocess.run(cmd_rollback, cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_rb.returncode, 0)
        self.assertIn("成功秒级回退至快照", res_rb.stdout)
        self.assertIn("已自动创建救援快照", res_rb.stdout)

        # 5. 验证污染文件已完全清除
        self.assertFalse(dirty_file.exists(), "回退后污染文件必须被消除")

    def test_manage_py_doctor_and_upgrade(self):
        """测试 manage.py 的 doctor 全科体检与 upgrade 演进升级"""
        manage_py = self.proj_path / "manage.py"

        # 1. doctor 体检
        cmd_doc = [sys.executable, str(manage_py), "doctor"]
        res_doc = subprocess.run(cmd_doc, cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_doc.returncode, 0)
        self.assertIn("体检综合评分", res_doc.stdout)

        # 2. upgrade 升级 (自动生成升级前与升级后双快照)
        cmd_up = [sys.executable, str(manage_py), "upgrade", "--desc", "测试自演进"]
        res_up = subprocess.run(cmd_up, cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_up.returncode, 0)
        self.assertIn("升级前快照", res_up.stdout)
        self.assertIn("升级后快照", res_up.stdout)

        # 3. 验证快照列表中存在 pre_upgrade 与 post_upgrade
        snaps = SnapshotManager.list_snapshots(str(self.proj_path))
        triggers = [s.get("trigger") for s in snaps]
        self.assertIn("pre_upgrade", triggers)
        self.assertIn("post_upgrade", triggers)

    def test_auto_snapshot_detection_and_chapter_milestone(self):
        """测试全自动变动检测快照与类似 NovelCraftAI 的章节沉淀自动快照机制"""
        manage_py = self.proj_path / "manage.py"
        audit_script = self.proj_path / "scripts" / "post_turn_audit.py"

        # 1. 无文件变动时执行 auto_snapshot -> 静默跳过
        cmd_no_change = [sys.executable, str(manage_py), "auto_snapshot"]
        res_no_change = subprocess.run(cmd_no_change, cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_no_change.returncode, 0)
        self.assertIn("无文件变动", res_no_change.stdout)

        # 2. 模拟 NovelCraftAI 沉淀新章节 (如 clean_chapters/第001章_天降横财.txt)
        chapter_dir = self.proj_path / "data" / "outputs" / "clean_chapters"
        chapter_dir.mkdir(parents=True, exist_ok=True)
        chapter_file = chapter_dir / "第001章_天降横财_纯净正文.txt"
        chapter_file.write_text("第一章正文内容...", encoding="utf-8")

        # 3. 触发 post_turn_audit.py (模拟 Antigravity 官方 Stop Hook 在回合结束时的自动调用)
        res_hook = subprocess.run([sys.executable, str(audit_script)], cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_hook.returncode, 0)
        self.assertEqual(json.loads(res_hook.stdout.strip()).get("decision"), "allow")

        # 4. 验证最新快照是否被自动捕获，且 trigger 为 auto_chapter，说明包含章节信息
        snaps = SnapshotManager.list_snapshots(str(self.proj_path))
        latest = snaps[0]
        self.assertEqual(latest.get("trigger"), "auto_chapter")
        self.assertIn("第001章", latest.get("description", ""))

        # 5. 模拟又沉淀了第002章
        chapter_file_2 = chapter_dir / "第002章_石破天惊_纯净正文.txt"
        chapter_file_2.write_text("第二章正文内容...", encoding="utf-8")

        res_hook_2 = subprocess.run([sys.executable, str(audit_script)], cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_hook_2.returncode, 0)
        self.assertEqual(json.loads(res_hook_2.stdout.strip()).get("decision"), "allow")

        snaps_after = SnapshotManager.list_snapshots(str(self.proj_path))
        latest_2 = snaps_after[0]
        self.assertEqual(latest_2.get("trigger"), "auto_chapter")
        self.assertIn("第002章", latest_2.get("description", ""))

        # 6. 测试秒级回退至第001章状态 (自然回退)
        res_rb = subprocess.run([sys.executable, str(manage_py), "rollback"], cwd=str(self.proj_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(res_rb.returncode, 0)
        self.assertIn("成功秒级回退至快照", res_rb.stdout)

        # 验证第002章已被自动消除，回到第001章状态
        self.assertFalse(chapter_file_2.exists())
        self.assertTrue(chapter_file.exists())

    def test_agents_scripts_post_turn_audit_resolves_project_root_and_auto_snapshots(self):
        """测试业务工程 .agents/scripts/post_turn_audit.py 从 .agents 工作目录调用时也能正确解析工程根目录并触发自动快照"""
        agents_audit = self.proj_path / ".agents" / "scripts" / "post_turn_audit.py"
        self.assertTrue(agents_audit.exists())

        spec = importlib.util.spec_from_file_location("embedded_agents_audit", str(agents_audit))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.BASE_DIR, self.proj_path.resolve())

        chapter_dir = self.proj_path / "data" / "outputs" / "clean_chapters"
        chapter_dir.mkdir(parents=True, exist_ok=True)
        chapter_file = chapter_dir / "第003章_路径对齐_纯净正文.txt"
        chapter_file.write_text("第三章正文内容...", encoding="utf-8")

        snaps_before = SnapshotManager.list_snapshots(str(self.proj_path))
        res_abort = subprocess.run(
            [sys.executable, "./scripts/post_turn_audit.py"],
            cwd=str(self.proj_path / ".agents"),
            input=json.dumps({"terminationReason": "error"}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(res_abort.returncode, 0, msg=res_abort.stderr)
        self.assertEqual(json.loads(res_abort.stdout.strip()).get("decision"), "allow")
        self.assertEqual(len(SnapshotManager.list_snapshots(str(self.proj_path))), len(snaps_before))

        res_hook = subprocess.run(
            [sys.executable, "./scripts/post_turn_audit.py"],
            cwd=str(self.proj_path / ".agents"),
            input=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(res_hook.returncode, 0, msg=res_hook.stderr)
        self.assertEqual(json.loads(res_hook.stdout.strip()).get("decision"), "allow")

        snaps = SnapshotManager.list_snapshots(str(self.proj_path))
        self.assertGreater(len(snaps), len(snaps_before))
        latest = snaps[0]
        self.assertEqual(latest.get("trigger"), "auto_chapter")
        self.assertIn("第003章", latest.get("description", ""))

    def test_upgrader_fixes_legacy_post_turn_audit_base_dir(self):
        """测试 ProjectUpgrader 能升级旧版仅含 auto_snapshot 但硬编码 parent.parent 的 post_turn_audit.py"""
        legacy_dir = Path(tempfile.mkdtemp(prefix="agy_legacy_audit_"))
        try:
            (legacy_dir / ".agents" / "rules").mkdir(parents=True, exist_ok=True)
            (legacy_dir / ".agents" / "rules" / "GEMINI.md").write_text("old gemini rule", encoding="utf-8")
            (legacy_dir / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
            (legacy_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (legacy_dir / "src").mkdir(parents=True, exist_ok=True)
            (legacy_dir / "src" / "app.py").write_text("print('hello')", encoding="utf-8")

            legacy_audit = (
                "from pathlib import Path\n"
                "BASE_DIR = Path(__file__).resolve().parent.parent\n"
                "def main():\n"
                "    # legacy auto_snapshot\n"
                "    pass\n"
            )
            (legacy_dir / ".agents" / "scripts" / "post_turn_audit.py").write_text(legacy_audit, encoding="utf-8")
            (legacy_dir / "scripts" / "post_turn_audit.py").write_text(legacy_audit, encoding="utf-8")

            upgrader = ProjectUpgrader(str(legacy_dir))
            up_res = upgrader.upgrade(description="修复审计脚本路径")
            self.assertEqual(up_res["status"], "success")

            for rel in [".agents/scripts/post_turn_audit.py", "scripts/post_turn_audit.py"]:
                upgraded_text = (legacy_dir / rel).read_text(encoding="utf-8")
                self.assertIn("resolve_base_dir", upgraded_text)
                self.assertIn("NO_TOOL_CALL", upgraded_text)
                self.assertIn('"decision": "allow"', upgraded_text)
                self.assertIn("redirect_stdout", upgraded_text)
                self.assertIn("AGY_HOOK_STDIO_SAFE_V2", upgraded_text)
                self.assertNotIn("BASE_DIR = Path(__file__).resolve().parent.parent", upgraded_text)
        finally:
            if legacy_dir.exists():
                shutil.rmtree(legacy_dir, ignore_errors=True)

    def test_sync_post_turn_audit_scripts_surgical_and_preserves_custom(self):
        """测试微创同步仅更新 post_turn_audit.py 且绝不触碰业务文件与含 pytest 的自定义门禁"""
        biz_dir = Path(tempfile.mkdtemp(prefix="agy_surgical_audit_"))
        custom_dir = Path(tempfile.mkdtemp(prefix="agy_custom_audit_"))
        try:
            (biz_dir / ".agents" / "rules").mkdir(parents=True, exist_ok=True)
            (biz_dir / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
            (biz_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (biz_dir / "src").mkdir(parents=True, exist_ok=True)
            gemini_orig = "# untouched rule\n"
            app_orig = "print('business')\n"
            (biz_dir / ".agents" / "rules" / "GEMINI.md").write_text(gemini_orig, encoding="utf-8")
            (biz_dir / "src" / "app.py").write_text(app_orig, encoding="utf-8")
            old_audit = (
                "from pathlib import Path\n"
                "BASE_DIR = Path(__file__).resolve().parent.parent\n"
                "def main():\n"
                "    # auto_snapshot\n"
                "    print('{\"decision\": \"stop\"}')\n"
            )
            (biz_dir / ".agents" / "scripts" / "post_turn_audit.py").write_text(old_audit, encoding="utf-8")
            (biz_dir / "scripts" / "post_turn_audit.py").write_text(old_audit, encoding="utf-8")

            res1 = ProjectUpgrader(str(biz_dir)).sync_post_turn_audit_scripts()
            self.assertEqual(res1["status"], "updated")
            self.assertEqual(len(res1["updated_files"]), 2)
            self.assertEqual((biz_dir / ".agents" / "rules" / "GEMINI.md").read_text(encoding="utf-8"), gemini_orig)
            self.assertEqual((biz_dir / "src" / "app.py").read_text(encoding="utf-8"), app_orig)
            for rel in [".agents/scripts/post_turn_audit.py", "scripts/post_turn_audit.py"]:
                txt = (biz_dir / rel).read_text(encoding="utf-8")
                self.assertIn("resolve_base_dir", txt)
                self.assertIn("NO_TOOL_CALL", txt)
                self.assertIn('"decision": "allow"', txt)
                self.assertIn("redirect_stdout", txt)
                self.assertIn("AGY_HOOK_STDIO_SAFE_V2", txt)

            res2 = ProjectUpgrader(str(biz_dir)).sync_post_turn_audit_scripts()
            self.assertEqual(res2["status"], "already_up_to_date")

            (custom_dir / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
            custom_txt = "# custom pytest gate\nimport subprocess\n# pytest\n"
            (custom_dir / ".agents" / "scripts" / "post_turn_audit.py").write_text(custom_txt, encoding="utf-8")
            res_custom = ProjectUpgrader(str(custom_dir)).sync_post_turn_audit_scripts()
            self.assertEqual(res_custom["status"], "skipped_custom")
            self.assertEqual(
                (custom_dir / ".agents" / "scripts" / "post_turn_audit.py").read_text(encoding="utf-8"),
                custom_txt,
            )
        finally:
            for d in (biz_dir, custom_dir):
                if d.exists():
                    shutil.rmtree(d, ignore_errors=True)

    def test_sync_hooks_and_security_scripts_surgical_and_idempotent(self):
        """测试微创同步 hooks.json 与 security_interceptor.py：去重 safety-gate、修空钩子、升级旧脚本且排除 AGY-OS"""
        desktop_root = Path(tempfile.mkdtemp(prefix="agy_desktop_hooks_"))
        try:
            dup_proj = desktop_root / "dup_proj"
            (dup_proj / ".agents" / "rules").mkdir(parents=True, exist_ok=True)
            (dup_proj / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
            (dup_proj / "scripts").mkdir(parents=True, exist_ok=True)
            gemini_orig = "# custom 14 business rules\n"
            (dup_proj / ".agents" / "rules" / "GEMINI.md").write_text(gemini_orig, encoding="utf-8")
            dup_hooks = {
                "security-interceptor": {
                    "enabled": True,
                    "PreToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": "python ./scripts/security_interceptor.py", "timeout": 10}]}],
                },
                "post-turn-audit": {
                    "enabled": True,
                    "Stop": [{"type": "command", "command": "python ./scripts/post_turn_audit.py", "timeout": 15}],
                },
                "safety-gate": {
                    "enabled": True,
                    "PreToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": "python ./scripts/security_interceptor.py", "timeout": 10}]}],
                },
                "custom-hook": {
                    "enabled": True,
                    "PreToolUse": [{"matcher": "write_file", "hooks": [{"type": "command", "command": "python ./custom.py", "timeout": 5}]}],
                },
            }
            (dup_proj / ".agents" / "hooks.json").write_text(json.dumps(dup_hooks, ensure_ascii=False, indent=2), encoding="utf-8")
            (dup_proj / ".agents" / "scripts" / "security_interceptor.py").write_text(
                "import sys, json\nprint(json.dumps({'decision': 'allow'}))\n", encoding="utf-8"
            )
            (dup_proj / ".agents" / "scripts" / "post_turn_audit.py").write_text("# audit\n", encoding="utf-8")
            full_sec_orig = (
                "# AGY_HOOK_STDIO_SAFE_V2\n"
                "# keep full scripts copy\nimport sys, json\nDANGEROUS_PATTERNS = ['rm -rf /']\n"
                "def safe_print(d): sys.stdout.write(json.dumps(d))\n"
                "def main(): _ = sys.stdin.readline()\n"
            )
            (dup_proj / "scripts" / "security_interceptor.py").write_text(full_sec_orig, encoding="utf-8")

            empty_proj = desktop_root / "empty_proj"
            (empty_proj / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
            empty_hooks = {
                "safety-gate": {"enabled": True, "PreToolUse": []},
                "qa-gatekeeper": {"enabled": True, "Stop": []},
            }
            (empty_proj / ".agents" / "hooks.json").write_text(json.dumps(empty_hooks, ensure_ascii=False, indent=2), encoding="utf-8")
            (empty_proj / ".agents" / "scripts" / "post_turn_audit.py").write_text("# audit\n", encoding="utf-8")
            (empty_proj / ".agents" / "scripts" / "security_interceptor.py").write_text(
                "import sys, json\ndef safe_print(d): sys.stdout.write(json.dumps(d))\n"
                "def main(): safe_print({'decision': 'allow'})\n",
                encoding="utf-8",
            )

            agy_os_dir = desktop_root / "AGY-OS"
            (agy_os_dir / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
            agy_os_hooks_orig = json.dumps({"safety-gate": {"enabled": True, "PreToolUse": []}}, ensure_ascii=False)
            agy_os_sec_orig = "# agy-os untouched\n"
            (agy_os_dir / ".agents" / "hooks.json").write_text(agy_os_hooks_orig, encoding="utf-8")
            (agy_os_dir / ".agents" / "scripts" / "security_interceptor.py").write_text(agy_os_sec_orig, encoding="utf-8")

            res1 = ProjectUpgrader.sync_desktop_hooks_and_security(desktop_path=str(desktop_root))
            self.assertEqual(res1["status"], "completed")
            self.assertEqual(res1["failed_count"], 0)
            self.assertEqual(res1["updated_count"], 2)

            hooks_dup_after = json.loads((dup_proj / ".agents" / "hooks.json").read_text(encoding="utf-8"))
            self.assertNotIn("safety-gate", hooks_dup_after)
            self.assertIn("security-interceptor", hooks_dup_after)
            self.assertIn("post-turn-audit", hooks_dup_after)
            self.assertIn("custom-hook", hooks_dup_after)

            dup_sec_after = (dup_proj / ".agents" / "scripts" / "security_interceptor.py").read_text(encoding="utf-8")
            for tok in ("safe_print", "sys.stdin", "DANGEROUS_PATTERNS", "AGY_HOOK_STDIO_SAFE_V2"):
                self.assertIn(tok, dup_sec_after)
            self.assertEqual((dup_proj / "scripts" / "security_interceptor.py").read_text(encoding="utf-8"), full_sec_orig)
            self.assertEqual((dup_proj / ".agents" / "rules" / "GEMINI.md").read_text(encoding="utf-8"), gemini_orig)

            hooks_empty_after = json.loads((empty_proj / ".agents" / "hooks.json").read_text(encoding="utf-8"))
            self.assertNotIn("safety-gate", hooks_empty_after)
            self.assertNotIn("qa-gatekeeper", hooks_empty_after)
            self.assertIn("security-interceptor", hooks_empty_after)
            self.assertTrue(hooks_empty_after["security-interceptor"].get("PreToolUse"))
            self.assertIn("post-turn-audit", hooks_empty_after)
            self.assertTrue(hooks_empty_after["post-turn-audit"].get("Stop"))

            empty_sec_after = (empty_proj / ".agents" / "scripts" / "security_interceptor.py").read_text(encoding="utf-8")
            for tok in ("safe_print", "sys.stdin", "DANGEROUS_PATTERNS", "AGY_HOOK_STDIO_SAFE_V2"):
                self.assertIn(tok, empty_sec_after)

            self.assertEqual((agy_os_dir / ".agents" / "hooks.json").read_text(encoding="utf-8"), agy_os_hooks_orig)
            self.assertEqual((agy_os_dir / ".agents" / "scripts" / "security_interceptor.py").read_text(encoding="utf-8"), agy_os_sec_orig)

            res2 = ProjectUpgrader.sync_desktop_hooks_and_security(desktop_path=str(desktop_root))
            self.assertEqual(res2["updated_count"], 0)
            self.assertEqual(res2["failed_count"], 0)
            self.assertGreaterEqual(res2["up_to_date_count"], 2)
        finally:
            if desktop_root.exists():
                shutil.rmtree(desktop_root, ignore_errors=True)

    def test_upgrader_retrofitted_legacy_project(self):
        """测试使用构建器升级已有旧项目时，自动补齐 manage.py、批处理与双快照"""
        legacy_dir = Path(tempfile.mkdtemp(prefix="agy_legacy_proj_"))
        try:
            # 建立一个老旧简易项目
            (legacy_dir / ".agents" / "rules").mkdir(parents=True, exist_ok=True)
            (legacy_dir / ".agents" / "rules" / "GEMINI.md").write_text("old gemini rule", encoding="utf-8")
            (legacy_dir / "src").mkdir(parents=True, exist_ok=True)
            (legacy_dir / "src" / "app.py").write_text("print('hello')", encoding="utf-8")

            # 执行升级
            upgrader = ProjectUpgrader(str(legacy_dir))
            up_res = upgrader.upgrade(description="老项目现代化升级")

            self.assertEqual(up_res["status"], "success")
            self.assertIn("pre_snapshot_id", up_res)
            self.assertIn("post_snapshot_id", up_res)

            # 验证旧工程被补齐了控制台与生命周期技能
            self.assertTrue((legacy_dir / "manage.py").exists())
            self.assertTrue((legacy_dir / "项目管理.bat").exists())
            self.assertTrue((legacy_dir / ".agents" / "skills" / "project-lifecycle" / "SKILL.md").exists())

            # 验证规则被追加了生命周期守则
            rule_text = (legacy_dir / ".agents" / "rules" / "GEMINI.md").read_text(encoding="utf-8")
            self.assertIn("项目自主生命周期与版本快照", rule_text)

        finally:
            if legacy_dir.exists():
                shutil.rmtree(legacy_dir, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
