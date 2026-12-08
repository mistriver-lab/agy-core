# -*- coding: utf-8 -*-

"""
Hook 并发隔离与跨进程锁先红后绿测试套件 (Red-Green TDD)。

覆盖场景:
1. SessionMemoryManager 并发同步防 Lost Update 与 revision 单调递增;
2. StateManager.compact_state 并发瘦身防重复归档与损坏;
3. post_turn_audit.py 会话作用域隔离 (A 留脏代码不误拦截纯问答 B);
4. post_turn_audit.py 单实例 Single-Flight 互斥与防死循环熔断;
5. embedded_manager MANAGE_PY_TEMPLATE auto_snapshot 并发互斥与 .last_state.json 原子写;
6. IncrementalCheckpointer 并发 put() 无 database is locked 且 step 严格单调连续。
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ---------------------------------------------------------------------------
# Windows spawn 模式要求所有 multiprocessing worker 为模块顶层函数
# ---------------------------------------------------------------------------

def _worker_sync_memory(
    idx: int,
    workspace: str,
    brain_dir: str,
    cp_dir: str,
    barrier,
    err_queue,
) -> None:
    try:
        from agy_builder.session_memory import SessionMemoryManager

        cid = f"{idx + 1:08x}-0000-4000-8000-00000000000{idx}"
        mgr = SessionMemoryManager(workspace, brain_dir=brain_dir, checkpoints_dir=cp_dir)
        barrier.wait(timeout=15)
        mgr.sync_memory(
            cid=cid,
            goal=f"并发窗口任务_{idx}",
            decisions=[{"summary": f"decision_{idx}", "rationale": f"rationale_{idx}"}],
        )
    except BaseException as exc:  # pragma: no cover - 收集并发失败堆栈
        err_queue.put((idx, repr(exc)))


def _worker_compact_state(
    idx: int,
    state_file: str,
    changelog_file: str,
    barrier,
    res_queue,
    err_queue,
) -> None:
    try:
        from agy_builder.state_manager import StateManager

        barrier.wait(timeout=15)
        res = StateManager.compact_state(
            state_file=state_file,
            changelog_file=changelog_file,
            keep_recent=2,
        )
        if not res.get("success"):
            err_queue.put((idx, f"compact_state failed: {res}"))
        else:
            res_queue.put((idx, res.get("archived_count", 0)))
    except BaseException as exc:  # pragma: no cover
        err_queue.put((idx, repr(exc)))


def _worker_auto_snapshot(
    idx: int,
    manage_py_path: str,
    barrier,
    res_queue,
    err_queue,
) -> None:
    try:
        spec = importlib.util.spec_from_file_location(f"embedded_manage_{idx}_{os.getpid()}", manage_py_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        barrier.wait(timeout=15)
        snap = mod.auto_snapshot(trigger="auto_turn")
        res_queue.put((idx, snap.get("snapshot_id") if isinstance(snap, dict) else None))
    except BaseException as exc:  # pragma: no cover
        err_queue.put((idx, repr(exc)))


def _worker_checkpointer_put(
    idx: int,
    cp_dir: str,
    thread_id: str,
    count: int,
    barrier,
    err_queue,
) -> None:
    try:
        from agy_builder.checkpointer import IncrementalCheckpointer

        cp = IncrementalCheckpointer(storage_dir=cp_dir, db_name="concurrent_test.sqlite")
        barrier.wait(timeout=15)
        for step_i in range(count):
            cp.put(thread_id, {"worker": idx, "iter": step_i}, metadata={"worker": idx})
    except BaseException as exc:  # pragma: no cover
        err_queue.put((idx, repr(exc)))


def _run_workers(target, args_builder, n_workers: int = 4) -> list:
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(n_workers)
    err_queue = ctx.Queue()
    procs = [
        ctx.Process(target=target, args=args_builder(i, barrier, err_queue))
        for i in range(n_workers)
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=30)
        assert not p.is_alive(), f"worker {p.name} timed out"
        assert p.exitcode == 0, f"worker {p.name} exited with {p.exitcode}"

    errors = []
    while not err_queue.empty():
        errors.append(err_queue.get())
    return errors


def _init_dirty_git_repo(repo: Path, test_passes: bool = False) -> None:
    (repo / "scripts").mkdir(parents=True, exist_ok=True)
    (repo / ".agents" / "scripts").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)
    shutil.copy2(PROJECT_ROOT / "scripts" / "post_turn_audit.py", repo / "scripts" / "post_turn_audit.py")
    shutil.copy2(PROJECT_ROOT / ".agents" / "scripts" / "post_turn_audit.py", repo / ".agents" / "scripts" / "post_turn_audit.py")
    (repo / "dirty_mod.py").write_text("value = 1\n", encoding="utf-8")
    body = "assert True" if test_passes else "assert False"
    (repo / "tests" / "test_builder.py").write_text(f"def test_case():\n    {body}\n", encoding="utf-8")


def _clean_env() -> dict:
    env = os.environ.copy()
    env.pop("ANTIGRAVITY_CONVERSATION_ID", None)
    env.pop("ANTIGRAVITY_SOURCE_METADATA", None)
    env.pop("AGY_SUBAGENT_ACTIVE", None)
    return env


def test_session_memory_concurrent_lost_update_protection(tmp_path: Path):
    ws = tmp_path / "ws"
    brain = tmp_path / "brain"
    cp_dir = tmp_path / "cp"
    ws.mkdir(parents=True)
    brain.mkdir(parents=True)
    cp_dir.mkdir(parents=True)

    errors = _run_workers(
        _worker_sync_memory,
        lambda i, b, q: (i, str(ws), str(brain), str(cp_dir), b, q),
        n_workers=4,
    )
    assert not errors, f"并发 sync_memory 出现异常: {errors}"

    latest_file = ws / ".agents" / "memory" / "latest_handover.json"
    assert latest_file.is_file()
    data = json.loads(latest_file.read_text(encoding="utf-8"))
    assert data.get("revision") == 4, f"期望 revision==4 (无并发覆盖), 实际: {data.get('revision')}"
    summaries = {d.get("summary") for d in data.get("handover", {}).get("decisions", [])}
    assert summaries == {f"decision_{i}" for i in range(4)}, f"发生 Lost Update, 丢失决策: {summaries}"


def test_state_compact_concurrent_no_duplicate_archive(tmp_path: Path):
    state_file = tmp_path / "STATE.md"
    changelog_file = tmp_path / "CHANGELOG.md"
    milestones = "\n".join(f"- [x] 里程碑条目_UNIQ_{i:02d}" for i in range(1, 31))
    state_file.write_text(
        "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
        "## 🎯 当前核心推进焦点 (Active Focus)\n`并发压缩测试`\n\n"
        "### ✅ 已达成里程碑 (Completed Milestones)\n"
        f"{milestones}\n\n"
        "### ⏳ 待办任务清单\n- [ ] 待办事项\n",
        encoding="utf-8",
    )

    ctx = multiprocessing.get_context("spawn")
    res_queue = ctx.Queue()
    barrier = ctx.Barrier(6)
    err_queue = ctx.Queue()
    procs = [
        ctx.Process(
            target=_worker_compact_state,
            args=(i, str(state_file), str(changelog_file), barrier, res_queue, err_queue),
        )
        for i in range(6)
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=30)
        assert not p.is_alive() and p.exitcode == 0

    errors = []
    while not err_queue.empty():
        errors.append(err_queue.get())
    assert not errors, f"并发 compact_state 出现异常: {errors}"

    archived_counts = []
    while not res_queue.empty():
        archived_counts.append(res_queue.get()[1])
    assert sum(1 for c in archived_counts if c > 0) == 1, f"应仅有 1 个进程执行归档, 实际: {archived_counts}"

    assert changelog_file.is_file()
    cl_text = changelog_file.read_text(encoding="utf-8")
    state_text = state_file.read_text(encoding="utf-8")

    for i in range(1, 29):
        token = f"里程碑条目_UNIQ_{i:02d}"
        assert cl_text.count(token) == 1, f"{token} 在 CHANGELOG.md 中出现 {cl_text.count(token)} 次 (期望 1)"
        assert token not in state_text
    for i in (29, 30):
        assert f"里程碑条目_UNIQ_{i:02d}" in state_text


def test_post_turn_audit_session_isolation_no_false_block(tmp_path: Path):
    repo = tmp_path / "repo_isolated"
    _init_dirty_git_repo(repo, test_passes=False)

    cid_b = "11111111-1111-4111-8111-111111111111"
    transcript = tmp_path / "session_b_transcript.jsonl"
    events = [
        {"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>解释一下代码结构</USER_REQUEST>"},
        {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [{"name": "read_file", "args": {"Path": str(repo / "dirty_mod.py")}}],
        },
    ]
    transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8")

    payload = {
        "terminationReason": "NO_TOOL_CALL",
        "conversationId": cid_b,
        "transcriptPath": str(transcript),
    }
    proc = subprocess.run(
        [sys.executable, str(repo / "scripts" / "post_turn_audit.py")],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(repo),
        env=_clean_env(),
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout.strip())
    assert out.get("decision") == "allow", f"只读会话 B 不应被任务 A 的脏文件误拦截: {out}"


def test_post_turn_audit_single_flight_and_loop_guard(tmp_path: Path):
    repo = tmp_path / "repo_guard"
    _init_dirty_git_repo(repo, test_passes=False)

    cid = "22222222-2222-4222-8222-222222222222"
    transcript = tmp_path / "writer_transcript.jsonl"
    events = [
        {"step_index": 0, "type": "USER_INPUT", "content": "<USER_REQUEST>修改 dirty_mod.py</USER_REQUEST>"},
        {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [{"name": "edit_file", "args": {"Path": str(repo / "dirty_mod.py")}}],
        },
    ]
    transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8")

    mem_dir = repo / ".agents" / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    lock_file = mem_dir / ".post_turn_pytest.lock"

    payload = {
        "terminationReason": "NO_TOOL_CALL",
        "conversationId": cid,
        "transcriptPath": str(transcript),
    }

    # 1. Single-Flight: 已有活跃 pytest OS 排他锁时跳过重复 pytest 直接放行
    from agy_builder.file_lock import file_lock

    with file_lock(lock_file, blocking=False) as held:
        assert held is True
        proc_locked = subprocess.run(
            [sys.executable, str(repo / "scripts" / "post_turn_audit.py")],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(repo),
            env=_clean_env(),
            timeout=30,
        )
    assert proc_locked.returncode == 0, proc_locked.stderr
    assert json.loads(proc_locked.stdout.strip()).get("decision") == "allow"

    # 2. Loop Guard: 连续拦截 2 次后第 3 次必须熔断放行，防死循环
    decisions = []
    for _ in range(3):
        proc = subprocess.run(
            [sys.executable, str(repo / "scripts" / "post_turn_audit.py")],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(repo),
            env=_clean_env(),
            timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        decisions.append(json.loads(proc.stdout.strip()).get("decision"))

    assert decisions == ["continue", "continue", "allow"], f"期望前2次拦截第3次熔断放行, 实际: {decisions}"


def test_embedded_auto_snapshot_concurrent_and_atomic_last_state(tmp_path: Path):
    from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE

    proj = tmp_path / "embedded_proj"
    proj.mkdir(parents=True)
    manage_py = proj / "manage.py"
    manage_py.write_text(MANAGE_PY_TEMPLATE, encoding="utf-8")
    (proj / "src").mkdir()
    for k in range(40):
        (proj / "src" / f"mod_{k:02d}.py").write_text(f"VAL = {k}\n" * 20, encoding="utf-8")

    # 初始化基线 .last_state.json
    init_res = subprocess.run(
        [sys.executable, str(manage_py), "auto_snapshot"],
        cwd=str(proj),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert init_res.returncode == 0, init_res.stderr

    # 制造一次文件变更
    ch_dir = proj / "data" / "outputs" / "clean_chapters"
    ch_dir.mkdir(parents=True)
    (ch_dir / "第001章_并发验证.txt").write_text("章节内容", encoding="utf-8")

    ctx = multiprocessing.get_context("spawn")
    res_queue = ctx.Queue()
    barrier = ctx.Barrier(4)
    err_queue = ctx.Queue()
    procs = [
        ctx.Process(
            target=_worker_auto_snapshot,
            args=(i, str(manage_py), barrier, res_queue, err_queue),
        )
        for i in range(4)
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=30)
        assert not p.is_alive() and p.exitcode == 0

    errors = []
    while not err_queue.empty():
        errors.append(err_queue.get())
    assert not errors, f"并发 auto_snapshot 出现异常: {errors}"

    created_ids = []
    while not res_queue.empty():
        sid = res_queue.get()[1]
        if sid:
            created_ids.append(sid)
    assert len(created_ids) == 1, f"期望仅有 1 个 worker 创建快照, 实际: {created_ids}"

    snap_dir = proj / ".agents" / ".snapshots"
    last_state_file = snap_dir / ".last_state.json"
    assert last_state_file.is_file()
    parsed = json.loads(last_state_file.read_text(encoding="utf-8"))
    assert "data/outputs/clean_chapters/第001章_并发验证.txt" in parsed

    snap_dirs = [p for p in snap_dir.iterdir() if p.is_dir() and p.name.startswith("snap_")]
    assert len(snap_dirs) == 1, f"同批并发变动应仅创建 1 个快照 (Single-Flight), 实际创建 {len(snap_dirs)} 个"


def test_checkpointer_concurrent_put_monotonic_steps(tmp_path: Path):
    cp_dir = tmp_path / "cp_concurrent"
    cp_dir.mkdir(parents=True)
    thread_id = "concurrent-thread-01"

    # 预先初始化建表后再并发压测 put()
    from agy_builder.checkpointer import IncrementalCheckpointer
    IncrementalCheckpointer(storage_dir=cp_dir, db_name="concurrent_test.sqlite")

    errors = _run_workers(
        _worker_checkpointer_put,
        lambda i, b, q: (i, str(cp_dir), thread_id, 10, b, q),
        n_workers=6,
    )
    assert not errors, f"并发 put() 发生 SQLite 锁冲突或异常: {errors}"

    cp = IncrementalCheckpointer(storage_dir=cp_dir, db_name="concurrent_test.sqlite")
    history = cp.list_history(thread_id, limit=100)
    assert len(history) == 60, f"期望写入 60 条检查点, 实际: {len(history)}"
    steps = [item["step"] for item in history]
    assert set(steps) == set(range(60)), f"期望 step 为 0..59 严格单调无重复, 实际: {sorted(steps)}"


def _worker_file_lock_counter(idx: int, lock_path_str: str, counter_path_str: str, barrier, err_queue) -> None:
    try:
        from agy_builder.file_lock import file_lock

        barrier.wait(timeout=10)
        with file_lock(lock_path_str, blocking=True, timeout=10.0) as acquired:
            if not acquired:
                err_queue.put((idx, "failed to acquire file_lock"))
                return
            cp = Path(counter_path_str)
            cur = int(cp.read_text(encoding="utf-8").strip() or "0") if cp.exists() else 0
            time.sleep(0.005)
            cp.write_text(str(cur + 1), encoding="utf-8")
    except Exception as exc:
        err_queue.put((idx, repr(exc)))


def _worker_hold_lock_forever(lock_path_str: str, ready_ev) -> None:
    from agy_builder.file_lock import file_lock

    with file_lock(lock_path_str, blocking=True, timeout=5.0) as acquired:
        if acquired:
            ready_ev.set()
            time.sleep(30)


def test_file_lock_10_processes_contention_and_kill_recovery(tmp_path: Path):
    """10 进程并发抢锁写计数零丢失，且强杀持锁子进程后 OS 立即自动释放锁。"""
    lock_file = tmp_path / "contend.lock"
    counter_file = tmp_path / "counter.txt"
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(10)
    err_queue = ctx.Queue()
    procs = [
        ctx.Process(
            target=_worker_file_lock_counter,
            args=(i, str(lock_file), str(counter_file), barrier, err_queue),
        )
        for i in range(10)
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=30)
        assert not p.is_alive() and p.exitcode == 0

    errors = []
    while not err_queue.empty():
        errors.append(err_queue.get())
    assert not errors, f"10 进程抢锁出现异常: {errors}"
    assert int(counter_file.read_text(encoding="utf-8").strip()) == 10

    # 强杀持锁子进程后，父进程应在 200ms 内立即重新获取锁
    kill_lock = tmp_path / "kill_recovery.lock"
    ready_ev = ctx.Event()
    holder = ctx.Process(target=_worker_hold_lock_forever, args=(str(kill_lock), ready_ev))
    holder.start()
    assert ready_ev.wait(timeout=10), "子进程未能获取初始锁"
    holder.kill()
    holder.join(timeout=5)

    from agy_builder.file_lock import file_lock

    t0 = time.perf_counter()
    with file_lock(kill_lock, blocking=True, timeout=0.2) as reacquired:
        elapsed_ms = (time.perf_counter() - t0) * 1000
    assert reacquired is True, f"强杀子进程后未能及时重获锁 ({elapsed_ms:.1f}ms)"
