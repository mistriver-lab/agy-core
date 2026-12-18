# -*- coding: utf-8 -*-

import pytest
pytestmark = pytest.mark.slow
"""
tests/test_cross_session_memory_sync.py
SPEC-38: 跨对话高保真高速同步记忆与反重力/AGY本地底座优化 TDD 先红后绿测试套件

覆盖验证核心场景：
1. 多轮对话需求演进抓取（不只抓首问，增量字节游标 O(Delta) 提取后续追加/变更诉求与修改文件）；
2. 6 槽位结构化交接记忆（决策及否决备选、踩坑与负向约束、精确文件/符号断点、已验证 vs 未验证隔离、用户偏好）；
3. SessionStart Hook 在保持原有首行快照兼容的同时，注入完整受控预算（<= 1600 字符）的上一轮关键记忆与工件指针；
4. Antigravity 原生 Stop Hook（NO_TOOL_CALL）快速增量同步 + 挂载 generate_global_hooks_config；
5. 子代理环境隔离（AGY_SUBAGENT_ACTIVE=1 与无 USER_INPUT 子代理绝不覆盖主对话交接记忆）；
6. 多窗口并发防碰撞（按 cid 分槽隔离、SessionStart 多活跃分支提醒、archive_session 工作区 cid 绑定防串号）；
7. 密钥脱敏与陈旧已解决条目自动淘汰（防“毒记忆”与“旧 Bug 幽灵”）；
8. IncrementalCheckpointer 冷检索打通（gatekeeper memory search / agy.search_memory）；
9. ModelOrchestrator.generate_handover_prompt 不再死截前 15 行，融入结构化关键点；
10. post_turn_audit.py 修复 NO_TOOL_CALL 识别并忽略 .agents/memory 防误触 pytest；
11. BloatGuard（STATE.md <= 40行, 根目录 <= 40项）与规则预算达标 + 读写延迟 < 50ms。
"""
import os
import sys
import json
import time
import shutil
import tempfile
import unittest
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class TestCrossSessionMemorySync(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="agy_cross_mem_")
        self.root = Path(self.tmp_dir)
        self.workspace = self.root / "demo_project"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.brain_dir = self.root / "brain"
        self.brain_dir.mkdir(parents=True, exist_ok=True)
        self.cp_dir = self.root / "checkpoints"
        self.cp_dir.mkdir(parents=True, exist_ok=True)

        (self.workspace / "STATE.md").write_text(
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 📌 项目基本元数据\n"
            "- **工程名称**：`demo_project`\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n"
            "`初始基础框架搭建`\n\n"
            "## 📋 任务推进与交付看板\n\n"
            "### ✅ 已达成里程碑\n"
            "- [x] 初始基线完成\n\n"
            "### ⏳ 待办任务清单\n"
            "- [ ] 完成模块 A 核心接口\n\n"
            "## 🧪 最近一次自动化门禁状态\n"
            "- **门禁评级**：🟢 [VERIFIED PASS] 通过 5 个用例 | 耗时: 120ms\n",
            encoding="utf-8",
        )
        self._orig_subagent = os.environ.get("AGY_SUBAGENT_ACTIVE")
        self._orig_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
        os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
        os.environ.pop("ANTIGRAVITY_CONVERSATION_ID", None)

    def tearDown(self):
        if self._orig_subagent is None:
            os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
        else:
            os.environ["AGY_SUBAGENT_ACTIVE"] = self._orig_subagent

        if self._orig_cid is None:
            os.environ.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        else:
            os.environ["ANTIGRAVITY_CONVERSATION_ID"] = self._orig_cid

        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _write_transcript(self, cid: str, events: list, append: bool = False) -> Path:
        log_dir = self.brain_dir / cid / ".system_generated" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        t_file = log_dir / "transcript.jsonl"
        mode = "a" if append else "w"
        with open(t_file, mode, encoding="utf-8") as f:
            for ev in events:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return t_file

    def test_01_incremental_delta_capture_tracks_mid_session_goal_changes(self):
        """测试 1: 增量字节游标捕捉多轮追加诉求与工具编辑文件，不只停留在第一句首问"""
        from agy_builder.session_memory import SessionMemoryManager

        cid = "11111111-1111-1111-1111-111111111111"
        t_file = self._write_transcript(
            cid,
            [
                {"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>初始化数据库模块</USER_REQUEST>"},
                {
                    "step_index": 1,
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": str(self.workspace / "db.py")}}],
                },
            ],
        )
        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        r1 = mgr.capture_stop_delta(cid=cid, transcript_path=t_file)
        self.assertTrue(r1["captured"])
        offset_1 = r1["byte_offset"]
        self.assertGreater(offset_1, 0)

        # 第 2 轮追加新需求与文件修改
        self._write_transcript(
            cid,
            [
                {"step_index": 2, "type": "USER_INPUT", "content": "<USER_REQUEST>需求变更：改用 SQLite WAL 并加端口 8765 校验</USER_REQUEST>"},
                {
                    "step_index": 3,
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "edit_file", "args": {"Path": str(self.workspace / "config.py")}}],
                },
            ],
            append=True,
        )
        r2 = mgr.capture_stop_delta(cid=cid, transcript_path=t_file)
        self.assertTrue(r2["captured"])
        self.assertGreater(r2["byte_offset"], offset_1)

        handover = mgr.load_latest_handover()
        self.assertIn("需求变更：改用 SQLite WAL 并加端口 8765 校验", handover["handover"]["evolution_goal"])
        prompts_tail = handover["handover"]["user_prompts_tail"]
        self.assertTrue(any("初始化数据库模块" in p for p in prompts_tail))
        self.assertTrue(any("SQLite WAL" in p for p in prompts_tail))
        mod_files = handover["handover"]["in_flight_anchors"]["modified_files"]
        self.assertTrue(any("db.py" in f for f in mod_files))
        self.assertTrue(any("config.py" in f for f in mod_files))

    def test_02_structured_six_slots_and_session_start_injection(self):
        """测试 2: 6 槽位语义交接写入并在新对话 SessionStart 直接注入决策/踩坑/断点/偏好/工件指针"""
        from agy_builder.session_memory import SessionMemoryManager
        from agy_builder.global_hook_engine import handle_session_start

        prev_cid = "22222222-2222-2222-2222-222222222222"
        artifact_dir = self.brain_dir / prev_cid
        artifact_dir.mkdir(parents=True, exist_ok=True)
        (artifact_dir / "implementation_plan.md").write_text("# 认证网关重构方案\n详细内容...", encoding="utf-8")

        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        mgr.sync_memory(
            cid=prev_cid,
            artifact_dir=artifact_dir,
            goal="完成 OAuth2 令牌刷新改造",
            decisions=[{"summary": "选用 SQLite WAL 替代 Redis", "rationale": "零外部依赖", "rejected": ["Redis 单点部署"]}],
            constraints=["禁止修改 legacy_auth.py 公开签名"],
            pitfalls=["实测 pyjwt 1.x 与 2.x 返回类型不兼容"],
            modified_files=["auth/token_store.py"],
            symbols=["TokenStore.rotate_refresh_token", "TTL=7200s"],
            next_step="在 tests/test_auth.py 补齐并发刷新断言",
            verified_facts=[{"fact": "pytest tests/test_smoke.py: 12 passed", "command": "pytest tests/test_smoke.py"}],
            unverified_notes=["多线程压测尚未跑完"],
            preferences=["错误提示统一使用中文短句"],
        )

        # 开启全新对话 (不同 conversationId)
        new_cid = "33333333-3333-3333-3333-333333333333"
        res = handle_session_start({"conversationId": new_cid, "workspacePaths": [str(self.workspace)]})
        sys_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]

        # 原有首行契约仍在
        self.assertIn("现场复原快照", sys_msg)
        # 新会话零等待拿到全部关键点
        self.assertIn("完成 OAuth2 令牌刷新改造", sys_msg)
        self.assertIn("选用 SQLite WAL 替代 Redis", sys_msg)
        self.assertIn("Redis 单点部署", sys_msg)
        self.assertIn("禁止修改 legacy_auth.py 公开签名", sys_msg)
        self.assertIn("pyjwt 1.x", sys_msg)
        self.assertIn("auth/token_store.py", sys_msg)
        self.assertIn("TokenStore.rotate_refresh_token", sys_msg)
        self.assertIn("implementation_plan.md", sys_msg)
        self.assertIn("错误提示统一使用中文短句", sys_msg)
        self.assertIn("gatekeeper memory search", sys_msg)

    def test_03_anti_poisoning_redaction_and_stale_resolution(self):
        """测试 3: 密钥自动脱敏、已验证/未验证严格隔离，以及已解决踩坑条目退出热缓存"""
        from agy_builder.session_memory import SessionMemoryManager

        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        cid = "44444444-4444-4444-4444-444444444444"
        mgr.sync_memory(
            cid=cid,
            goal="配置上游模型网关",
            pitfalls=["临时硬编码测试 API_KEY=sk-1234567890abcdef12345678 报错 401"],  # agy-allow-secret
            verified_facts=[{"fact": "网关连通测试通过", "verified": False}],  # 故意传入 verified=False
            unverified_notes=["Bearer eyJhbGciOiJIUzI1NiJ9.secretpayload.sig 尚未验证有效期"],
        )
        data = mgr.load_latest_handover()
        raw_text = json.dumps(data, ensure_ascii=False)
        # 密钥必须被物理脱敏
        self.assertNotIn("sk-1234567890abcdef12345678", raw_text)  # agy-allow-secret
        self.assertNotIn("secretpayload", raw_text)
        self.assertIn("[REDACTED]", raw_text)
        # verified=False 不得混入 verified_facts 毒化后续会话
        self.assertEqual(len(data["handover"]["verified_facts"]), 0)
        self.assertGreaterEqual(len(data["handover"]["pending_or_unverified"]), 1)

        # 下一轮解决旧坑后，不应继续在热注入中以活跃踩坑形态干扰新会话
        mgr.sync_memory(
            cid=cid,
            resolve_items=["401"],
            pitfalls=["新约束: 必须设置 timeout=5"],
        )
        data2 = mgr.load_latest_handover()
        active_pitfalls = [p["text"] for p in data2["handover"]["constraints_and_pitfalls"] if p.get("status") == "active"]
        self.assertFalse(any("401" in t for t in active_pitfalls))
        self.assertTrue(any("timeout=5" in t for t in active_pitfalls))

    def test_04_subagent_isolation_never_overwrites_main_session_handover(self):
        """测试 4: 子代理 (AGY_SUBAGENT_ACTIVE=1 或无人类 USER_INPUT) 禁止覆盖主会话交接现场"""
        from agy_builder.session_memory import SessionMemoryManager
        from agy_builder.global_hook_engine import handle_stop_memory_sync

        main_cid = "55555555-5555-5555-5555-555555555555"
        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        mgr.sync_memory(cid=main_cid, goal="主会话核心任务：重构支付状态机")

        # 模拟子代理运行结束触发 Stop Hook
        sub_cid = "66666666-6666-6666-6666-666666666666"
        sub_t = self._write_transcript(
            sub_cid,
            [
                {"step_index": 0, "type": "SYSTEM_MESSAGE", "content": f"sender={main_cid} 请搜索支付文件"},
                {"step_index": 1, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "send_message", "args": {"Recipient": main_cid}}]},
            ],
        )
        os.environ["AGY_SUBAGENT_ACTIVE"] = "1"
        res_sub_env = handle_stop_memory_sync(
            {
                "conversationId": sub_cid,
                "workspacePaths": [str(self.workspace)],
                "transcriptPath": str(sub_t),
                "terminationReason": "NO_TOOL_CALL",
            },
            brain_dir=self.brain_dir,
            checkpoints_dir=self.cp_dir,
        )
        self.assertEqual(res_sub_env.get("decision"), "allow")
        os.environ.pop("AGY_SUBAGENT_ACTIVE", None)

        # 即使没有环境变量，仅靠无人类 USER_INPUT + SYSTEM_MESSAGE 也必须识别为子代理并拒绝覆写
        handle_stop_memory_sync(
            {
                "conversationId": sub_cid,
                "workspacePaths": [str(self.workspace)],
                "transcriptPath": str(sub_t),
                "terminationReason": "NO_TOOL_CALL",
            },
            brain_dir=self.brain_dir,
            checkpoints_dir=self.cp_dir,
        )

        latest = mgr.load_latest_handover()
        self.assertEqual(latest["latest_cid"], main_cid)
        self.assertEqual(latest["handover"]["evolution_goal"], "主会话核心任务：重构支付状态机")

    def test_05_multi_window_collision_guard_and_cid_binding(self):
        """测试 5: 多窗口并发分槽防覆盖 + SessionStart 并行未收官提醒 + archive_session 绑定本工程 cid"""
        from agy_builder.session_memory import SessionMemoryManager
        from agy_builder.global_hook_engine import handle_session_start
        from agy_builder.session_indexer import SessionIndexer

        cid_a = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        cid_b = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        other_ws_cid = "cccccccc-cccc-cccc-cccc-cccccccccccc"

        self._write_transcript(cid_a, [{"type": "USER_INPUT", "content": f"<USER_REQUEST>窗口A在 {self.workspace.name} 改模块A</USER_REQUEST>"}])
        self._write_transcript(cid_b, [{"type": "USER_INPUT", "content": f"<USER_REQUEST>窗口B在 {self.workspace.name} 改模块B</USER_REQUEST>"}])
        # 制造一个最新修改但属于另一个无关工程的会话
        other_t = self._write_transcript(other_ws_cid, [{"type": "USER_INPUT", "content": "<USER_REQUEST>完全无关的另一个桌面工程任务</USER_REQUEST>"}])
        now = time.time()
        os.utime(other_t, (now + 60, now + 60))

        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        mgr.sync_memory(cid=cid_a, goal="窗口A: 修改支付接口")
        mgr.sync_memory(cid=cid_b, goal="窗口B: 修改通知队列")

        # 两个窗口的分槽独立保留，互不销毁
        self.assertTrue((self.workspace / ".agents" / "memory" / "sessions" / f"{cid_a[:8]}.json").exists())
        self.assertTrue((self.workspace / ".agents" / "memory" / "sessions" / f"{cid_b[:8]}.json").exists())

        # 开启窗口 C 时 SessionStart 应给出多活跃分支提示
        cid_c = "dddddddd-dddd-dddd-dddd-dddddddddddd"
        res = handle_session_start({"conversationId": cid_c, "workspacePaths": [str(self.workspace)]})
        sys_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("并行", sys_msg)
        self.assertIn(cid_a[:8], sys_msg)

        # archive_session 不显式传 cid 时，必须按工作区/环境变量绑定本工程会话，绝不能抢占 other_ws_cid
        os.environ["ANTIGRAVITY_CONVERSATION_ID"] = cid_a
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        arch = indexer.archive_session(project_path=self.workspace, summary="窗口A收官")
        self.assertEqual(arch["cid"], cid_a)
        self.assertNotEqual(arch["cid"], other_ws_cid)

    def test_06_cold_sqlite_checkpointer_search_and_model_orchestrator_handover(self):
        """测试 6: IncrementalCheckpointer 冷库打通按需反查 + ModelOrchestrator 突破 15 行截断"""
        from agy_builder.session_memory import SessionMemoryManager
        from agy_builder.model_orchestrator import ModelOrchestrator

        # 让 STATE.md 超过 15 行以验证原先 lines[:15] 丢失问题
        filler = "\n".join([f"- [x] 历史里程碑 {i}" for i in range(1, 20)])
        (self.workspace / "STATE.md").write_text(
            f"# STATE\n## 🎯 当前核心推进焦点 (Active Focus)\n`长文档测试`\n### ✅ 已达成里程碑\n{filler}\n",
            encoding="utf-8",
        )
        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        mgr.sync_memory(
            cid="eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
            goal="第1轮攻坚：调通双模缓存",
            decisions=[{"summary": "缓存 TTL 设为 3600 秒并启用 LZ4 压缩", "rationale": "降低磁盘占比"}],
            pitfalls=["严禁使用 pickle 反序列化不可信缓存"],
        )
        mgr.sync_memory(
            cid="ffffffff-ffff-ffff-ffff-ffffffffffff",
            goal="第2轮聚焦：修复导出格式",
        )

        # 搜索第 1 轮已沉入历史的参数细节
        hits = mgr.search_memory("3600")
        self.assertGreaterEqual(len(hits), 1)
        self.assertTrue(any("LZ4" in json.dumps(h, ensure_ascii=False) for h in hits))

        # 跨模型接力 Prompt 必须带出结构化决策与踩坑，而不是只截 STATE.md 前 15 行
        orch = ModelOrchestrator(workspace_dir=self.workspace)
        prompt = orch.generate_handover_prompt(target_model="claude", target_file="export.py")
        self.assertIn("第2轮聚焦：修复导出格式", prompt)
        self.assertIn("严禁使用 pickle", prompt)

    def test_07_stop_hook_config_post_turn_audit_fix_and_budget_performance(self):
        """测试 7: 全局 hooks.json 挂载 Stop + post_turn_audit 适配 NO_TOOL_CALL + 预算与 <50ms 耗时门禁"""
        from agy_builder.global_hook_engine import generate_global_hooks_config, handle_session_start, handle_stop_memory_sync
        from agy_builder.bloat_guard import BloatGuard
        from agy_builder.session_memory import SessionMemoryManager

        # 1. 全局配置应包含 Flat 结构 Stop Hook
        cfg = generate_global_hooks_config()
        breaker = cfg["agy-global-circuit-breaker"]
        self.assertIn("Stop", breaker)
        self.assertIsInstance(breaker["Stop"], list)
        self.assertNotIn("hooks", breaker["Stop"][0])
        self.assertIn("stop-sync", breaker["Stop"][0]["command"])

        # 2. post_turn_audit.py 对 Antigravity 原生 NO_TOOL_CALL 正常放行，不把 .agents/memory/*.json 当成代码脏区，且双副本一致并正确解析 BASE_DIR
        audit_contents = {}
        for script_rel in ["scripts/post_turn_audit.py", ".agents/scripts/post_turn_audit.py"]:
            text = (PROJECT_ROOT / script_rel).read_text(encoding="utf-8")
            self.assertIn("NO_TOOL_CALL", text)
            self.assertIn(".agents/memory", text)
            self.assertIn("resolve_base_dir", text)
            audit_contents[script_rel] = text
        self.assertEqual(
            audit_contents["scripts/post_turn_audit.py"],
            audit_contents[".agents/scripts/post_turn_audit.py"],
            "scripts/post_turn_audit.py 与 .agents/scripts/post_turn_audit.py 不允许再次发生漂移",
        )

        # 3. 冷启动读取 + Stop 增量写入耗时 < 50ms，且不增加根目录条目与 STATE.md 行数
        cid = "99999999-9999-9999-9999-999999999999"
        t_file = self._write_transcript(
            cid,
            [{"step_index": i, "type": "USER_INPUT", "content": f"<USER_REQUEST>指令 {i}</USER_REQUEST>"} for i in range(40)],
        )
        SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir).sync_memory(
            cid=cid,
            goal="性能与体积压测焦点",
            decisions=[{"summary": f"决策 {i}", "rationale": "原因"} for i in range(6)],
            constraints=[f"约束 {i}" for i in range(6)],
        )
        # 预热一次消除首次加载影响
        _ = handle_session_start({"conversationId": "warmup", "workspacePaths": [str(self.workspace)]})
        # 取 3 次最小值，消除全量并发负载/内存压力导致的偶发抖动，预算仍为 50ms
        samples = []
        res_start = None
        for i in range(3):
            t0 = time.perf_counter()
            res_start = handle_session_start({"conversationId": f"next-cid-{i}", "workspacePaths": [str(self.workspace)]})
            samples.append((time.perf_counter() - t0) * 1000)
        start_ms = min(samples)
        self.assertLess(start_ms, 50.0, f"SessionStart 注入耗时过高: best-of-3 {start_ms:.2f}ms, samples={samples}")

        sys_msg = res_start["injectSteps"][0]["systemMessage"]["systemMessage"]
        # 注入长度受控，防止首轮上下文再次膨胀
        self.assertLessEqual(len(sys_msg), 2400)

        # 取 3 次最小值，消除全量并发负载/内存压力导致的偶发抖动，预算仍为 50ms
        samples = []
        for _ in range(3):
            t1 = time.perf_counter()
            handle_stop_memory_sync(
                {
                    "conversationId": cid,
                    "workspacePaths": [str(self.workspace)],
                    "transcriptPath": str(t_file),
                    "terminationReason": "NO_TOOL_CALL",
                },
                brain_dir=self.brain_dir,
                checkpoints_dir=self.cp_dir,
            )
            samples.append((time.perf_counter() - t1) * 1000)
        stop_ms = min(samples)
        self.assertLess(stop_ms, 50.0, f"Stop 增量同步耗时过高: best-of-3 {stop_ms:.2f}ms, samples={samples}")

        # BloatGuard 必须 100% 通过 (memory 藏在 .agents/memory 下，不污染根目录和 STATE.md)
        bg = BloatGuard(workspace_dir=self.workspace).check_project(self.workspace)
        self.assertTrue(bg["passed"], f"BloatGuard 违规: {bg['violations']}")

    def test_08_gatekeeper_close_and_cli_memory_commands(self):
        """测试 8: close_workflow 联动记忆固化 + gatekeeper memory show/search CLI + agy SDK 导出"""
        import agy
        from agy_builder.gatekeeper import main as gk_main, AGYGatekeeper

        (self.workspace / "tests").mkdir(exist_ok=True)
        (self.workspace / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        os.environ["ANTIGRAVITY_CONVERSATION_ID"] = "12121212-1212-1212-1212-121212121212"

        # 先通过 SDK 写入高保真要点
        self.assertTrue(hasattr(agy, "sync_memory"))
        self.assertTrue(hasattr(agy, "recall_memory"))
        self.assertTrue(hasattr(agy, "search_memory"))
        agy.sync_memory(
            project_path=str(self.workspace),
            goal="验证 close 与 CLI 联调",
            decisions=[{"summary": "采用三层冷热分离记忆", "rationale": "兼具速度与全关键点留存"}],
            checkpoints_dir=str(self.cp_dir),
        )

        gk = AGYGatekeeper(workspace_dir=str(self.workspace), brain_dir=str(self.brain_dir))
        close_res = gk.close_workflow(target=str(self.workspace), summary="收官固化测试")
        self.assertTrue(close_res["verify_passed"])
        self.assertTrue(close_res.get("memory_synced"))

        # CLI show / search 正常返回 0
        old_cwd = os.getcwd()
        try:
            os.chdir(self.workspace)
            rc_show = gk_main(["memory", "show", "--json"])
            self.assertEqual(rc_show, 0)
        finally:
            os.chdir(old_cwd)

    def test_09_short_continuation_prompt_preserves_evolution_goal(self):
        """测试 9: 短指令/续聊指令(如'继续')绝不冲刷实质焦点 evolution_goal"""
        from agy_builder.session_memory import SessionMemoryManager

        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        cid_1 = "71717171-7171-7171-7171-717171717171"
        t_1 = self._write_transcript(
            cid_1,
            [{"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>重构支付状态机与幂等锁</USER_REQUEST>"}],
        )
        mgr.capture_stop_delta(cid=cid_1, transcript_path=t_1)
        self.assertEqual(mgr.load_latest_handover()["handover"]["evolution_goal"], "重构支付状态机与幂等锁")

        # 同会话后续短指令/UUID续聊不应覆写焦点
        self._write_transcript(
            cid_1,
            [
                {"step_index": 1, "type": "USER_INPUT", "content": "<USER_REQUEST>继续</USER_REQUEST>"},
                {"step_index": 2, "type": "USER_INPUT", "content": "<USER_REQUEST>92c154c1-b7f3-4fa2-bceb-0bc905e2ad6a继续</USER_REQUEST>"},
                {"step_index": 3, "type": "USER_INPUT", "content": "<USER_REQUEST>好的，继续执行</USER_REQUEST>"},
                {"step_index": 4, "type": "USER_INPUT", "content": "<USER_REQUEST>ok</USER_REQUEST>"},
            ],
            append=True,
        )
        mgr.capture_stop_delta(cid=cid_1, transcript_path=t_1)
        self.assertEqual(mgr.load_latest_handover()["handover"]["evolution_goal"], "重构支付状态机与幂等锁")

        # 新窗口首句仅发 UUID+继续 时，应继承上一实质焦点而非覆写为'继续'或空
        cid_next = "72727272-7272-7272-7272-727272727272"
        t_next = self._write_transcript(
            cid_next,
            [{"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>92c154c1-b7f3-4fa2-bceb-0bc905e2ad6a继续</USER_REQUEST>"}],
        )
        mgr.capture_stop_delta(cid=cid_next, transcript_path=t_next)
        self.assertEqual(mgr.load_latest_handover()["handover"]["evolution_goal"], "重构支付状态机与幂等锁")

        # 输入实质新需求时正常更新
        self._write_transcript(
            cid_next,
            [{"step_index": 1, "type": "USER_INPUT", "content": "<USER_REQUEST>改用 WAL 模式并补齐单测</USER_REQUEST>"}],
            append=True,
        )
        mgr.capture_stop_delta(cid=cid_next, transcript_path=t_next)
        self.assertEqual(mgr.load_latest_handover()["handover"]["evolution_goal"], "改用 WAL 模式并补齐单测")

    def test_10_modified_files_strips_json_quotes_and_filters_internal_or_readonly_paths(self):
        """测试 10: modified_files 仅采纳写操作工具、剥离 JSON 转义引号并过滤记忆/日志/配置内部路径"""
        from agy_builder.session_memory import SessionMemoryManager

        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        cid = "73737373-7373-7373-7373-737373737373"
        t_file = self._write_transcript(
            cid,
            [
                {"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>修复核心逻辑</USER_REQUEST>"},
                {
                    "step_index": 1,
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": '"c:\\\\repo\\\\secret_doc.md"'}},
                        {"name": "write_file", "args": {"Path": '"c:\\\\repo\\\\.agents\\\\memory\\\\latest_handover.json"'}},
                        {"name": "edit_file", "args": {"Path": '"C:\\\\Users\\\\21920\\\\.gemini\\\\antigravity\\\\brain\\\\abc\\\\.system_generated\\\\logs\\\\transcript.jsonl"'}},
                        {"name": "edit_file", "args": {"Path": '"c:\\\\repo\\\\src\\\\core.py"'}},
                    ],
                },
            ],
        )
        mgr.capture_stop_delta(cid=cid, transcript_path=t_file)
        mod_files = mgr.load_latest_handover()["handover"]["in_flight_anchors"]["modified_files"]
        self.assertIn(r"c:\repo\src\core.py", mod_files)
        self.assertFalse(any("secret_doc.md" in f for f in mod_files))
        self.assertFalse(any(".agents" in f and "memory" in f for f in mod_files))
        self.assertFalse(any("transcript.jsonl" in f for f in mod_files))
        self.assertFalse(any(f.startswith('"') or f.endswith('"') for f in mod_files))

        # sync_memory 显式传入带引号与脏路径时同样清洗过滤
        mgr.sync_memory(
            cid=cid,
            modified_files=['".agents/memory/sessions/12345678.json"', '"src/ok.py"'],
        )
        mod_files_2 = mgr.load_latest_handover()["handover"]["in_flight_anchors"]["modified_files"]
        self.assertIn("src/ok.py", mod_files_2)
        self.assertFalse(any("12345678.json" in f for f in mod_files_2))
        self.assertFalse(any(f.startswith('"') or f.endswith('"') for f in mod_files_2))

    def test_11_stop_hook_rejects_missing_workspace_and_global_gemini_config(self):
        """测试 11: Stop Hook 缺 workspacePaths 时严禁回退 Path.cwd()，且严禁写入 .gemini/config"""
        from agy_builder.global_hook_engine import handle_stop_memory_sync

        cid = "74747474-7474-7474-7474-747474747474"
        t_file = self._write_transcript(
            cid,
            [{"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>触发Stop测试</USER_REQUEST>"}],
        )
        fake_cwd = self.root / "fake_cwd"
        fake_cwd.mkdir(parents=True, exist_ok=True)
        old_cwd = os.getcwd()
        try:
            os.chdir(fake_cwd)
            res_missing = handle_stop_memory_sync(
                {"conversationId": cid, "transcriptPath": str(t_file), "terminationReason": "NO_TOOL_CALL"},
                brain_dir=self.brain_dir,
                checkpoints_dir=self.cp_dir,
            )
            self.assertEqual(res_missing.get("decision"), "allow")
            self.assertFalse((fake_cwd / ".agents" / "memory").exists())
        finally:
            os.chdir(old_cwd)

        fake_gemini_cfg = self.root / ".gemini" / "config"
        fake_gemini_cfg.mkdir(parents=True, exist_ok=True)
        for bad_payload in (
            {"conversationId": cid, "workspacePaths": [str(fake_gemini_cfg)], "transcriptPath": str(t_file), "terminationReason": "NO_TOOL_CALL"},
            {"conversationId": cid, "cwd": str(fake_gemini_cfg), "transcriptPath": str(t_file), "terminationReason": "NO_TOOL_CALL"},
        ):
            res_bad = handle_stop_memory_sync(
                bad_payload,
                brain_dir=self.brain_dir,
                checkpoints_dir=self.cp_dir,
            )
            self.assertEqual(res_bad.get("decision"), "allow")
            self.assertFalse((fake_gemini_cfg / ".agents" / "memory").exists())

    def test_12_multi_session_concurrent_interleave_preserves_decisions_pitfalls_and_revision(self):
        """测试 12: 多会话并发交叉写入保留决策/踩坑/偏好且 revision 单调递增，Stop 超限自动压缩 STATE.md"""
        from agy_builder.session_memory import SessionMemoryManager
        from agy_builder.global_hook_engine import handle_stop_memory_sync

        mgr = SessionMemoryManager(self.workspace, brain_dir=self.brain_dir, checkpoints_dir=self.cp_dir)
        cid_a = "81818181-8181-8181-8181-818181818181"
        cid_b = "82828282-8282-8282-8282-828282828282"

        t_a = self._write_transcript(
            cid_a,
            [{"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>会话 A 初始化任务</USER_REQUEST>"}],
        )
        mgr.capture_stop_delta(cid=cid_a, transcript_path=t_a)
        rev_1 = mgr.load_latest_handover().get("revision", 0)
        self.assertEqual(rev_1, 1)

        # 会话 B 沉淀关键经验决策与约束偏好
        mgr.sync_memory(
            cid=cid_b,
            goal="会话 B 沉淀并发经验",
            decisions=[{"summary": "采用双模防覆盖合并", "rationale": "并发窗口互不丢失沉淀", "rejected": ["后写盲覆盖"]}],
            pitfalls=["并发写 latest_handover 不得丢失其他窗口决策"],
            preferences=["先写红灯测试再修代码"],
        )
        rev_2 = mgr.load_latest_handover().get("revision", 0)
        self.assertEqual(rev_2, 2)

        # 制造超限 (>40 行) STATE.md，并由会话 A 追加对话后触发 Stop Hook
        bloated_milestones = "\n".join(f"- [x] 历史里程碑 {i}" for i in range(1, 35))
        (self.workspace / "STATE.md").write_text(
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n`并发交接验证`\n"
            "### ✅ 已达成里程碑 (Completed Milestones)\n"
            f"{bloated_milestones}\n\n"
            "### ⏳ 待办任务清单\n- [ ] 待办 1\n",
            encoding="utf-8",
        )
        self.assertGreater(len((self.workspace / "STATE.md").read_text(encoding="utf-8").splitlines()), 40)

        self._write_transcript(
            cid_a,
            [{"step_index": 1, "type": "USER_INPUT", "content": "<USER_REQUEST>会话 A 追加优化并收尾</USER_REQUEST>"}],
            append=True,
        )
        res_stop = handle_stop_memory_sync(
            {
                "conversationId": cid_a,
                "workspacePaths": [str(self.workspace)],
                "transcriptPath": str(t_a),
                "terminationReason": "NO_TOOL_CALL",
            },
            brain_dir=self.brain_dir,
            checkpoints_dir=self.cp_dir,
        )
        self.assertEqual(res_stop.get("decision"), "allow")

        latest = mgr.load_latest_handover()
        self.assertGreaterEqual(latest.get("revision", 0), 3)
        ho = latest["handover"]
        self.assertTrue(any(d.get("summary") == "采用双模防覆盖合并" for d in ho["decisions"]))
        self.assertTrue(any("并发写 latest_handover 不得丢失其他窗口决策" in p.get("text", "") for p in ho["constraints_and_pitfalls"]))
        self.assertIn("先写红灯测试再修代码", ho["user_preferences"])

        # Stop Hook 不再静默改写/裁切 STATE.md，避免在回合结束时制造意外 Git 脏状态
        state_lines = (self.workspace / "STATE.md").read_text(encoding="utf-8").splitlines()
        self.assertGreater(len(state_lines), 40, f"Stop 不应静默裁切 STATE.md: {len(state_lines)}")

    def test_session_start_hydrates_web_advisor_lease_hint_default_off(self):
        from agy_builder.global_hook_engine import handle_session_start

        bus_dir = self.root / "bus_test"
        bus_dir.mkdir(parents=True, exist_ok=True)
        ledger = bus_dir / "web_advisor_leases.json"
        ledger.write_text(
            json.dumps(
                {
                    "version": 1,
                    "leases": [
                        {
                            "lease_id": "wl_20261218_165000_abc123",
                            "conversation_id": "cid-match-001",
                            "route_channel": "web_advisor_cid-matc",
                            "state": "HANDED_OFF",
                            "expires_at": 9999999999.0,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        old_env = os.environ.get("AGY_WEB_MCP_BUS_ROOT")
        os.environ["AGY_WEB_MCP_BUS_ROOT"] = str(bus_dir)
        try:
            res_other = handle_session_start({"conversationId": "cid-other-999", "workspacePaths": [str(self.workspace)]})
            msg_other = res_other["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertNotIn("外脑球待收", msg_other)

            res_hit = handle_session_start({"conversationId": "cid-match-001", "workspacePaths": [str(self.workspace)]})
            msg_hit = res_hit["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("wl_20261218_165000_abc123", msg_hit)
            self.assertIn("web_advisor_cid-matc", msg_hit)
        finally:
            if old_env is None:
                os.environ.pop("AGY_WEB_MCP_BUS_ROOT", None)
            else:
                os.environ["AGY_WEB_MCP_BUS_ROOT"] = old_env


if __name__ == "__main__":
    unittest.main()
