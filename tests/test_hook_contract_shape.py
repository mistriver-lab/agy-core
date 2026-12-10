"""SessionStart 焦点行内嵌 '待办:' 拆分回归 + 官方 Flat/嵌套契约校验。"""
from pathlib import Path
from agy_builder.global_hook_engine import generate_global_hooks_config, handle_session_start


def test_inline_todo_split(tmp_path):
    (tmp_path / "STATE.md").write_text(
        "## 🎯 当前核心推进焦点 (Active Focus)\n`臃肿已闭环; 待办: 全底座体检`\n",
        encoding="utf-8",
    )
    msg = handle_session_start({"workspacePaths": [str(tmp_path)]})["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "焦点: 臃肿已闭环 |" in msg
    assert "待办: 全底座体检" in msg


def test_hooks_config_official_shape():
    node = generate_global_hooks_config()["agy-global-circuit-breaker"]
    matcher = node["PreToolUse"][0]["matcher"]
    assert "read_file" in matcher
    assert "edit_file" in matcher
    assert "write_file" in matcher
    assert all("command" in h and "hooks" not in h for h in node["SessionStart"])
    assert "PostInvocation" in node
    assert all("command" in h and "hooks" not in h for h in node["PostInvocation"])
    assert "post-invocation" in node["PostInvocation"][0]["command"]
    assert "PreInvocation" in node
    assert all("command" in h and "hooks" not in h for h in node["PreInvocation"])
    assert "smart-pre-invocation" in node["PreInvocation"][0]["command"]


def test_pre_tool_use_step_idx_and_read_file_contract(tmp_path):
    from agy_builder.context_budget import RED_STEP_THRESHOLD
    from agy_builder.global_hook_engine import SessionBudgetProber, handle_post_invocation, handle_pre_tool_use

    # 1. 官方 payload stepIdx >= RED_STEP_THRESHOLD (SPEC-34 步数兜底红线) 时触发 RED_CRITICAL 强提醒且不中断正常操作
    high_step = RED_STEP_THRESHOLD + 10
    info = SessionBudgetProber().probe_session("c1", step_idx=high_step)
    assert info["status"] == "RED_CRITICAL"
    assert info["should_warn"] is True
    assert info["should_block"] is False

    res_edit_allow = handle_pre_tool_use({
        "conversationId": "c1",
        "stepIdx": high_step,
        "toolCall": {"name": "edit_file", "args": {"Path": "foo.py"}},
    })
    assert res_edit_allow["decision"] == "allow"

    res_state_allow = handle_pre_tool_use({
        "conversationId": "c1",
        "stepIdx": high_step,
        "toolCall": {"name": "edit_file", "args": {"Path": "STATE.md"}},
    })
    assert res_state_allow["decision"] == "allow"

    # 1.5 PostInvocation 必须把红线预警注入官方 injectSteps -> systemMessage (+ user_markdown)
    state_dir = tmp_path / "budget_state"
    post_res_step = handle_post_invocation(
        {"conversationId": "c1", "stepIdx": high_step},
        state_dir=state_dir,
    )
    assert post_res_step.get("terminationBehavior", "") == ""
    steps = post_res_step.get("injectSteps", [])
    assert len(steps) == 1
    sys_msg_obj = steps[0]["systemMessage"]
    assert str(RED_STEP_THRESHOLD) in sys_msg_obj["systemMessage"]
    assert "/compact" in sys_msg_obj["systemMessage"]
    assert "metadata" not in sys_msg_obj

    # PostInvocation 也应兼容官方 initialNumSteps 字段
    post_res_init = handle_post_invocation(
        {"conversationId": "c2", "initialNumSteps": high_step},
        state_dir=state_dir,
    )
    assert len(post_res_init.get("injectSteps", [])) == 1

    # 2. 使用新工具名 read_file (Path 参数) 偷看子代理 transcript.jsonl 必须拦截
    res_read_transcript = handle_pre_tool_use({
        "conversationId": "c1",
        "stepIdx": 10,
        "toolCall": {
            "name": "read_file",
            "args": {"Path": "C:/Users/alice/.gemini/antigravity/brain/sub-1/.system_generated/logs/transcript.jsonl"},
        },
    })
    assert res_read_transcript["decision"] == "deny"


def test_stop_sync_updates_state_md_auto_recent_block_idempotently(tmp_path: Path):
    import json
    from agy_builder.global_hook_engine import _sync_state_md_from_handover

    state_file = tmp_path / "STATE.md"
    state_file.write_text(
        "# 项目状态\n- **最后活跃时间**：`2026-11-20 16:15:30`\n\n## 当前焦点\n`旧焦点`\n",
        encoding="utf-8",
    )
    mem_dir = tmp_path / ".agents" / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    handover_file = mem_dir / "latest_handover.json"
    handover_file.write_text(
        json.dumps(
            {
                "latest_cid": "51848dc1-0676-47be-8c66-9a58f496d43b",
                "updated_at": 1796693616.0,
                "handover": {
                    "evolution_goal": "完成转分包检查培训提取",
                    "in_flight_anchors": {
                        "modified_files": [
                            "c:\\repo\\a.md",
                            "c:\\repo\\b.py",
                        ]
                    },
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    assert _sync_state_md_from_handover(tmp_path) is True
    content1 = state_file.read_text(encoding="utf-8")
    assert "2026-11-20 16:15:30" not in content1
    assert content1.count("<!-- AGY_AUTO_RECENT_START -->") == 1
    assert "完成转分包检查培训提取" in content1
    assert "a.md, b.py" in content1

    # 无新变更再次调用应幂等返回 False
    assert _sync_state_md_from_handover(tmp_path) is False

    # 更新最新焦点后应原地替换，且标记块仍只出现 1 次
    handover_file.write_text(
        json.dumps(
            {
                "latest_cid": "51848dc1-0676-47be-8c66-9a58f496d43b",
                "updated_at": 1796693700.0,
                "handover": {
                    "evolution_goal": "补齐冒烟测试收尾",
                    "in_flight_anchors": {"modified_files": ["c:\\repo\\c.py"]},
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert _sync_state_md_from_handover(tmp_path) is True
    content2 = state_file.read_text(encoding="utf-8")
    assert content2.count("<!-- AGY_AUTO_RECENT_START -->") == 1
    assert "补齐冒烟测试收尾" in content2
    assert "c.py" in content2
    assert "完成转分包检查培训提取" not in content2


def test_long_question_guard_and_pure_chat_no_dirty_state_md(tmp_path: Path, monkeypatch) -> None:
    """长探讨问句（含 STATE.md）不覆写焦点，且无代码改动时 Stop Hook 不脏写 STATE.md。"""
    import json
    from agy_builder.global_hook_engine import handle_stop_memory_sync
    from agy_builder.session_memory import _is_substantive_goal_prompt

    long_q = "目前那个 STATE.md 运行是否完善了，这样是不是最好的、与直接复制对话 id 相比哪个省额度？"
    assert _is_substantive_goal_prompt(long_q) is False
    assert _is_substantive_goal_prompt("请帮我修复 session_memory.py 的长疑问句过滤") is True

    state_file = tmp_path / "STATE.md"
    initial_state = (
        "# 🧭 STATE\n"
        "- **最后活跃时间**：`2026-12-10 10:00:00`\n"
        "<!-- AGY_AUTO_RECENT_START -->\n"
        "## 🔄 最近会话自动同步 (Auto-Sync)\n"
        "- **时间**: `2026-12-10 10:00:00` | **会话**: `11111111` | **最新焦点**: `旧核心焦点`\n"
        "<!-- AGY_AUTO_RECENT_END -->\n"
    )
    state_file.write_text(initial_state, encoding="utf-8")

    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        json.dumps({"type": "USER_INPUT", "content": long_q}, ensure_ascii=False)
        + "\n"
        + json.dumps({"type": "PLANNER_RESPONSE", "content": "已分析两种方案的额度差异。"}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("AGY_MEMORY_DISABLE_COLD_DB", "1")
    res = handle_stop_memory_sync(
        {
            "workspacePath": str(tmp_path),
            "conversationId": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            "transcriptPath": str(transcript),
        }
    )
    assert res == {"decision": "allow"}
    assert state_file.read_text(encoding="utf-8") == initial_state


def test_session_start_reads_failed_regression_badge_below_heading(tmp_path: Path, monkeypatch) -> None:
    """SessionStart 不应被门禁标题行提前 break，AGY:REGRESSION 为 FAILED 时必须输出 🔴 FAILED。"""
    from agy_builder.global_hook_engine import handle_session_start

    state_file = tmp_path / "STATE.md"
    state_file.write_text(
        "# 🧭 STATE\n"
        "## 🎯 当前核心推进焦点\n"
        "`测试门禁解析`\n"
        "## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)\n"
        "<!-- AGY:REGRESSION:START -->\n"
        "> 🔴 **[VERIFIED FAILED]** `pytest -q` `1 failed`\n"
        "<!-- AGY:REGRESSION:END -->\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("AGY_MEMORY_DISABLE_COLD_DB", "1")
    out = handle_session_start({"workspacePath": str(tmp_path)})
    step = out["injectSteps"][0]["systemMessage"]
    text = step["systemMessage"] if isinstance(step, dict) else step
    assert "🔴 FAILED" in text
    assert "🟢 PASS" not in text


def test_format_handover_summary_preserves_anchors_under_compact_budget(tmp_path: Path) -> None:
    """decisions/pitfalls 较长时，format_handover_summary(max_chars=450) 仍保留 📍 断点。"""
    import json
    from agy_builder.session_memory import SessionMemoryManager

    mgr = SessionMemoryManager(tmp_path)
    ho_path = tmp_path / ".agents" / "memory" / "latest_handover.json"
    ho_path.parent.mkdir(parents=True, exist_ok=True)
    ho_path.write_text(
        json.dumps(
            {
                "latest_cid": "12345678-0000-0000-0000-000000000000",
                "revision": 1,
                "updated_at": 1796873000.0,
                "handover": {
                    "evolution_goal": "优化跨对话记忆",
                    "decisions": [
                        {"summary": "决策一：" + "A" * 110},
                        {"summary": "决策二：" + "B" * 110},
                        {"summary": "决策三：" + "C" * 110},
                    ],
                    "constraints_and_pitfalls": [
                        {"text": "约束一：" + "X" * 120, "status": "active"},
                        {"text": "约束二：" + "Y" * 120, "status": "active"},
                    ],
                    "in_flight_anchors": {
                        "modified_files": ["session_memory.py", "global_hook_engine.py"],
                        "symbols": ["_is_substantive_goal_prompt"],
                        "next_step": "跑回归单测并发布 hook-release",
                    },
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    summary = mgr.format_handover_summary(max_chars=450)
    assert len(summary) <= 450
    assert "📍 断点:" in summary
    assert "session_memory.py" in summary
    assert "跑回归单测并发布 hook-release" in summary
