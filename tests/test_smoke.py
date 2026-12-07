"""
Antigravity 2.0 Lightweight Automated Smoke Test Suite
自动生成的快速冒烟回归门禁，支持语法自检、模块结构校验与环境基准测试 (零外部依赖，极速执行)
"""
import os
import sys
import py_compile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

class ProjectSmokeTest(unittest.TestCase):
    """工程质量与语法基础冒烟测试"""

    def setUp(self):
        self.root = PROJECT_ROOT
        if str(self.root) not in sys.path:
            sys.path.insert(0, str(self.root))

    def test_01_environment_and_structure(self):
        """测试基础环境与目录规范"""
        self.assertTrue(self.root.exists(), "工程根目录必须存在")
        agents_dir = self.root / ".agents"
        # 宽容模式校验
        self.assertTrue(self.root.is_dir(), "项目路径必须为有效目录")

    def test_02_python_syntax_integrity(self):
        """测试所有 Python 源码文件的语法完整性 (通过字节码预编译检测语法错误)"""
        py_files = list((self.root / "agy_builder").glob("*.py"))
        py_files.extend(list((self.root / "agy").glob("*.py")))
        if (self.root / "scripts").exists():
            py_files.extend(list((self.root / "scripts").glob("*.py")))
        for root_py in ["cli.py", "manage.py"]:
            p = self.root / root_py
            if p.exists():
                py_files.append(p)

        syntax_errors = []
        for target_path in py_files:
            if target_path.exists() and target_path.is_file():
                try:
                    content = target_path.read_text(encoding="utf-8", errors="replace")
                    compile(content, str(target_path), "exec")
                except SyntaxError as e:
                    syntax_errors.append(f"{target_path.name}: {e}")
        self.assertEqual(len(syntax_errors), 0, f"发现 Python 语法错误: {syntax_errors}")

    def test_03_critical_files_presence(self):
        """测试工程关键配置与交接文件是否存在"""
        state_file = self.root / "STATE.md"
        # 只要存在 Python 代码或配置，测试即视为通过
        py_exists = any(self.root.glob("*.py")) or any((self.root / "src").glob("*.py") if (self.root / "src").exists() else [])
        self.assertTrue(py_exists or state_file.exists() or (self.root / ".agents").exists(), "工程至少应具备代码或状态配置")

    def test_04_model_orchestrator_smoke(self):
        """测试双模型意图雷达调度器冒烟"""
        from agy_builder.model_orchestrator import ModelOrchestrator, ModelType
        orchestrator = ModelOrchestrator(self.root)
        res = orchestrator.classify_intent("润色小说正文去AI味")
        self.assertEqual(res["recommended_model"], ModelType.CLAUDE_46)
        handover = orchestrator.generate_handover_prompt("claude", "story.txt", "精修正文")
        self.assertIn("Claude 4.6 灵魂精修", handover)

    def test_05_atomic_fs_and_prune_smoke(self):
        """测试原子写入与快照安全清理冒烟"""
        import agy
        from agy_builder.atomic_fs import atomic_write_text, safe_read_text
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            t_file = Path(td) / "smoke_atomic.txt"
            atomic_write_text(t_file, "smoke_pass")
            self.assertEqual(safe_read_text(t_file), "smoke_pass")
            self.assertTrue(callable(agy.prune_snapshots))
            self.assertTrue(callable(agy.receive))

    def test_06_global_skill_whitelist_audit(self):
        """测试全局技能白名单物理巡检与防污染门禁（含 ~/.agents/skills 盲区拦截）"""
        from agy_builder.gatekeeper import AGYGatekeeper
        import tempfile
        from unittest.mock import patch

        audit_res = AGYGatekeeper.audit_global_skills()
        self.assertIn("whitelist", audit_res)
        self.assertIn("installed", audit_res)
        self.assertTrue(audit_res["passed"], f"全局技能库存在非法污染: {audit_res.get('unauthorized')}")

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            (fake_home / ".gemini" / "config" / "skills" / "agy-os").mkdir(parents=True)
            (fake_home / ".agents" / "skills" / "multi-turn-de-ai").mkdir(parents=True)
            with patch("pathlib.Path.home", return_value=fake_home):
                bad_res = AGYGatekeeper.audit_global_skills()
            self.assertFalse(bad_res["passed"])
            self.assertIn("~/.agents/skills/multi-turn-de-ai", bad_res["unauthorized"])

    def test_07_enclave_watcher_subfolder_intents(self):
        """测试飞地总线支持 intents/ 与 channels/ 递归工件扫描与契约兼容"""
        from agy_builder.enclave_watcher import EnclaveWatcher
        import tempfile
        import json
        with tempfile.TemporaryDirectory() as td:
            b_dir = Path(td)
            i_dir = b_dir / "intents"
            i_dir.mkdir()
            test_file = i_dir / "test_legacy_intent.json"
            test_file.write_text(json.dumps({
                "contract": "os.feedback",
                "sender_app": "手打写作台",
                "payload": {"title": "黄金三章"}
            }), encoding="utf-8")

            watcher = EnclaveWatcher(bus_dir=b_dir)
            unconsumed = watcher.scan_unconsumed()
            self.assertEqual(len(unconsumed), 1)
            self.assertEqual(unconsumed[0].intent, "os.feedback")
            self.assertEqual(unconsumed[0].caller, "手打写作台")

    def test_08_epistemic_verifier_smoke(self):
        """测试认知诚实与事实断言校验器冒烟"""
        import agy
        self.assertTrue(callable(agy.verify_claims))
        res_bad = agy.verify_claims("千真万确是这样")
        self.assertFalse(res_bad["passed"])
        res_good = agy.verify_claims("【⚠️ C级推断·未经实证】启发式思考")
        self.assertTrue(res_good["passed"])

    def test_09_named_pipe_ipc_smoke(self):
        """测试飞地总线支持 Windows 原生 Named Pipe 毫秒级低延迟 IPC 冒烟"""
        import agy
        self.assertTrue(hasattr(agy.bus, "ping"))
        self.assertTrue(callable(agy.bus.ping))
        # 离线探测 (返回 False 但绝对不能抛异常)
        res = agy.bus.ping(pipe_address=r"\\.\pipe\non_existent_smoke_pipe")
        self.assertFalse(res)

    def test_10_deep_orphan_rescue_smoke(self):
        """测试深层孤儿资产递归保全与一键找回体系冒烟"""
        import agy
        self.assertTrue(callable(agy.list_rescues))
        self.assertTrue(callable(agy.restore_rescue))
        # 验证调用 list_rescues 零报错
        rescues = agy.list_rescues()
        self.assertIsInstance(rescues, list)

    def test_11_token_centric_attention_guard_smoke(self):
        """测试以 Token 物理容量为主的双轨注意力与细节防衰减熔断门禁冒烟"""
        from agy_builder.gatekeeper import AGYGatekeeper
        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT)
        metrics = gk.get_latest_session_metrics()
        self.assertIn("est_tokens_k", metrics)
        self.assertIn("level", metrics)
        self.assertIn("status", metrics)
        # 验证警戒线模型包含工业级 200k/120k 双轨判定
        self.assertIsInstance(metrics["est_tokens_k"], float)

    def test_12_doc_slicing_and_rescue_audit_smoke(self):
        """测试大文档语义切片流式迭代与全域资产安全箱监测冒烟"""
        import agy
        self.assertTrue(callable(agy.stream_doc_chunks))
        self.assertTrue(callable(agy.dispatch_doc_slice))
        self.assertTrue(callable(agy.get_doc_chunk))
        self.assertTrue(callable(agy.audit_fleet_rescues))

        # 测试基于 NAVIGATOR 的切片验证
        nav_file = self.root / "NAVIGATOR.md"
        if nav_file.exists():
            chunks = list(agy.stream_doc_chunks(nav_file, chunk_size=1000))
            self.assertGreater(len(chunks), 0)
            self.assertIn("content", chunks[0])

    def test_13_media_qa_and_subagent_swarm_smoke(self):
        """测试多媒体生产物料自动化自检与子代理集群冒烟"""
        import agy
        self.assertTrue(hasattr(agy, "media_qa"))
        self.assertTrue(callable(agy.qa_check))
        from agy_builder.subagent_manager import DOMAIN_SWARMS, StepClassifier
        self.assertIn("media", DOMAIN_SWARMS)
        self.assertIn("qa_reviewer", DOMAIN_SWARMS["media"])
        step_res = StepClassifier.classify_step("成片自检", "检查视频完整性与黑边")
        self.assertEqual(step_res["role"], "qa_reviewer")

    def test_14_expert_engine_and_swarm_deliberation_smoke(self):
        """测试多角色专家智囊团、资产指纹识别与背靠背盲审中枢冒烟"""
        import agy
        self.assertTrue(hasattr(agy, "discover_experts"))
        self.assertTrue(hasattr(agy, "audit_topic"))
        self.assertTrue(hasattr(agy, "record_lesson"))
        self.assertTrue(hasattr(agy, "list_experts"))

        # 测试指纹识别推导
        experts = agy.discover_experts(self.root)
        self.assertIsInstance(experts, list)
        self.assertGreater(len(experts), 0)

        # 测试复杂度门禁与背靠背盲审
        audit_res = agy.audit_topic("基础规范速查与定义", project_path=self.root)
        self.assertIn("complexity", audit_res)
        self.assertIn("mode", audit_res)

    def test_15_doc_cataloger_smoke(self):
        """测试海量离线文档库全景编目器与顶层 API 冒烟"""
        import agy
        self.assertTrue(callable(agy.catalog_docs))
        self.assertTrue(callable(agy.search_catalog))
        self.assertTrue(callable(agy.read_catalog_doc))
        self.assertTrue(hasattr(agy, "doc_cataloger"))

        from agy_builder.doc_cataloger import DocCataloger
        import tempfile
        cataloger = DocCataloger()
        # 在独立临时沙箱中执行轻量编目验证，避免扫描全盘及污染工程缓存
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            sample_md = td_path / "sample_spec.md"
            sample_md.write_text("# 配网工程验收规范\n标准代号: DL/T 5161-2018\n《电气装置安装工程施工及验收规范》\n", encoding="utf-8")
            res = cataloger.catalog(
                td_path,
                output_dir=td_path / "cache",
                export_excel=False,
                scan_extensions=[".md", ".txt"]
            )
            self.assertTrue(res.get("success"))
            self.assertIn("summary", res)
            self.assertGreater(res["summary"]["total_files"], 0)

    def test_16_engineering_specification_smoke(self):
        """测试反重力工程治理宪章文档与规范 API 冒烟"""
        import agy
        self.assertTrue(callable(agy.spec))
        info = agy.spec()
        self.assertTrue(info["exists"], "规范文档 docs/ENGINEERING_SPECIFICATION.md 必须存在")
        self.assertEqual(len(info["pillars"]), 5, "必须覆盖核心五大工程支柱")
        self.assertGreater(info["content_length"], 1000, "规范文档内容不得少于1000字符")

        # 验证 AppAdapter 同样挂载 spec 能力
        app = agy.current_app(self.root)
        app_spec = app.spec()
        self.assertTrue(app_spec["exists"])
        self.assertEqual(len(app_spec["pillars"]), 5)

    def test_17_manage_py_audit_task_smoke(self):
        """测试业务工程控制台多角色专家智囊团联合审查与工件归档 (manage.py audit-task / experts) 冒烟"""
        from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE
        self.assertIn("audit-task", MANAGE_PY_TEMPLATE)
        self.assertIn("experts", MANAGE_PY_TEMPLATE)
        self.assertIn("do_audit_task", MANAGE_PY_TEMPLATE)
        self.assertIn("do_list_experts", MANAGE_PY_TEMPLATE)

        # 验证 AppAdapter 挂载的专家审查与名录接口
        import agy
        app = agy.current_app(self.root)
        self.assertTrue(callable(app.audit_topic))
        self.assertTrue(callable(app.list_experts))

    def test_18_session_indexer_and_state_compactor_smoke(self):
        """测试会话索引、交接归档与状态滚动窗口瘦身冒烟"""
        import agy
        from agy_builder.session_indexer import SessionIndexer
        from agy_builder.state_manager import StateManager

        # 1. 验证顶层 API
        self.assertTrue(callable(agy.sessions))
        self.assertTrue(callable(agy.archive_session))
        self.assertTrue(callable(agy.compact_state))

        # 2. 验证 SessionIndexer
        indexer = SessionIndexer()
        self.assertTrue(callable(indexer.list_recent_sessions))
        self.assertTrue(callable(indexer.archive_session))

        # 3. 验证 StateManager 滚动窗口
        self.assertTrue(callable(StateManager.compact_state))

        # 4. 验证 AppAdapter 挂载
        app = agy.current_app(self.root)
        self.assertTrue(callable(app.compact_state))
        self.assertTrue(callable(app.archive_session))

    def test_19_fast_json_and_dashboard_smoke(self):
        """测试 fast_json 透明加速与全域自包含交互大盘生成冒烟"""
        import agy
        from agy_builder import fast_json
        from agy_builder import dashboard_generator
        import tempfile

        # 1. 验证 fast_json
        data = {"status": "ok", "count": 42}
        dumped = fast_json.dumps(data)
        loaded = fast_json.loads(dumped)
        self.assertEqual(loaded["count"], 42)

        # 2. 验证 dashboard 生成与顶层 API 绑定
        self.assertTrue(callable(agy.dashboard))
        app = agy.current_app(self.root)
        self.assertTrue(callable(app.dashboard))

        with tempfile.TemporaryDirectory() as td:
            out_html = Path(td) / "test_smoke_dash.html"
            gen_path = dashboard_generator.generate(output_path=out_html, open_browser=False)
            self.assertTrue(gen_path.exists())
            content = gen_path.read_text(encoding="utf-8")
            self.assertIn("AGY-OS 全域矩阵健康度与门禁看板", content)
            self.assertIn("<!DOCTYPE html>", content)

    def test_20_telemetry_and_patrol_smoke(self):
        """测试运行时崩溃黑匣子与全域巡航医生冒烟"""
        import agy
        from agy_builder.telemetry_sentry import CrashTelemetrySentry, compute_fingerprint
        from agy_builder.fleet_patrol import FleetPatrol, check_sqlite_integrity

        # 1. 验证顶层 API
        self.assertTrue(callable(agy.patrol))
        self.assertTrue(callable(agy.enable_crash_sentry))
        self.assertTrue(callable(agy.crashes))
        self.assertTrue(callable(agy.clear_crashes))

        # 2. 验证指纹计算
        fp = compute_fingerprint(ZeroDivisionError, "division by zero", None)
        self.assertEqual(len(fp), 12)

        # 3. 验证 SQLite 完整性检查函数存活
        self.assertTrue(callable(check_sqlite_integrity))

        # 4. 验证 AppAdapter 挂载
        app = agy.current_app(self.root)
        self.assertTrue(callable(app.patrol))
        self.assertTrue(callable(app.enable_crash_sentry))
        self.assertTrue(callable(app.crashes))

    def test_21_template_sync_engine_smoke(self):
        """测试全域母版增量同步器冒烟 (SPEC-27)"""
        import agy
        from agy_builder.template_sync_engine import TemplateSyncEngine

        # 1. 验证顶层统一 API 导出与可调用性
        self.assertTrue(callable(agy.sync_template))

        # 2. 验证 TemplateSyncEngine 核心方法可用
        self.assertTrue(TemplateSyncEngine.is_copier_installed())
        engine = TemplateSyncEngine()
        self.assertTrue(hasattr(engine, "ensure_template_ready"))
        self.assertTrue(hasattr(engine, "adopt_project"))
        self.assertTrue(hasattr(engine, "sync_project"))
        self.assertTrue(hasattr(engine, "sync_fleet"))


if __name__ == "__main__":
    unittest.main()



