# AGY_HOOK_STDIO_SAFE_V2
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

_MUTATION_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "apply_patch",
    "create_file",
    "delete_file",
})

_READONLY_CMD_PREFIXES = (
    "git status",
    "git log",
    "git diff",
    "git branch",
    "git rev-parse",
    "git grep",
    "git ls-files",
    "git show",
    "pytest",
    "python -m pytest",
    "python -m unittest",
    "dir",
    "ls",
    "pwd",
)

_LOOP_GUARD_WINDOW_SEC = 60.0
_LOOP_GUARD_MAX_BLOCKS = 2
_PYTEST_LOCK_STALE_SEC = 45.0


def _safe_err(msg):
    try:
        sys.stderr.write(str(msg) + "\n")
        sys.stderr.flush()
    except BaseException:  # intentional: fail-open Hook 不可因 stderr 句柄异常崩溃
        pass


# 设置编码安全防护
try:
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
except Exception as e:
    _safe_err(f"Encoding init notice: {e}")


def resolve_base_dir(script_path=None):
    resolved = Path(script_path if script_path is not None else __file__).resolve()
    parent_dir = resolved.parent
    # 位于 .agents/scripts/ 时，仓库根目录需向上三级 (.parent.parent.parent)
    if parent_dir.name == "scripts" and parent_dir.parent.name == ".agents":
        return parent_dir.parent.parent
    return parent_dir.parent


BASE_DIR = resolve_base_dir()


def safe_print(data):
    try:
        sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except BaseException as e:
        _safe_err(f"safe_print failed: {e}")


def _is_pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k32.GetExitCodeProcess.restype = wintypes.BOOL
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL

            handle = k32.OpenProcess(0x1000, False, pid)
            if not handle:
                return ctypes.get_last_error() == 5
            try:
                code = wintypes.DWORD()
                if k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return int(code.value) == 259
                return True
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            time.sleep(0.02 * (attempt + 1))
    try:
        if tmp_path.exists():
            tmp_path.unlink()
    except OSError:  # intentional: best-effort temp file cleanup
        pass


@contextmanager
def _try_single_flight_lock(lock_path, stale_seconds=_PYTEST_LOCK_STALE_SEC):
    """非阻塞跨进程单实例锁 (Windows msvcrt.locking / POSIX fcntl.flock)：抢占成功执行，已有活进程运行则跳过放行。"""
    del stale_seconds
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_fd = None
    try:
        fd = None
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    try:
                        os.write(fd, b" ")
                    except OSError:  # intentional: 并发初始化字节 0 时允许后续 seek+locking 竞争
                        pass
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                meta = json.dumps({"pid": os.getpid(), "token": uuid.uuid4().hex, "created_at": time.time()}).encode("utf-8")
                os.lseek(fd, 0, os.SEEK_SET)
                os.write(fd, meta)
                os.ftruncate(fd, len(meta))
            except OSError:  # intentional: lock metadata write is best-effort after OS lock acquire
                pass
            lock_fd = fd
        except OSError:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:  # intentional: best-effort fd cleanup
                    pass
        yield lock_fd is not None
    finally:
        if lock_fd is not None:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(lock_fd, 0, os.SEEK_SET)
                    msvcrt.locking(lock_fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
            except OSError:  # intentional: fail-open lock release
                pass
            finally:
                try:
                    os.close(lock_fd)
                except OSError:  # intentional: best-effort fd close
                    pass


def _is_readonly_command(cmd):
    norm = re.sub(r"\s+", " ", (cmd or "").strip().lower())
    if not norm:
        return True
    if any(tok in norm for tok in (">", ";", "&&", "||", "|", "`")):
        return False
    return any(norm == p or norm.startswith(p + " ") for p in _READONLY_CMD_PREFIXES)


def _session_write_activity(transcript_path):
    """解析本会话 transcript，返回 (touched_paths_lower, has_mutating_cmd)。"""
    touched = set()
    has_mutating_cmd = False
    try:
        raw_text = Path(transcript_path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return touched, True

    for line in raw_text.splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        for tc in ev.get("tool_calls", []) or []:
            if not isinstance(tc, dict):
                continue
            tc_name = str(tc.get("name") or "").strip().lower()
            args = tc.get("args") or {}
            if not isinstance(args, dict):
                continue
            if tc_name in _MUTATION_TOOLS:
                for k in ("Path", "TargetFile", "AbsolutePath", "file_path", "path", "file"):
                    val = args.get(k)
                    if isinstance(val, str) and val.strip():
                        cleaned = val.strip().strip('"').strip("'").replace("\\", "/").lower()
                        if cleaned:
                            touched.add(cleaned)
                        break
            elif tc_name == "run_command":
                cmd = str(args.get("CommandLine") or args.get("command") or "")
                if not _is_readonly_command(cmd):
                    has_mutating_cmd = True
    return touched, has_mutating_cmd


def _extract_git_rel_path(porcelain_line):
    body = porcelain_line[3:].strip() if len(porcelain_line) > 3 else porcelain_line.strip()
    if " -> " in body:
        body = body.split(" -> ")[-1].strip()
    return body.strip('"').replace("\\", "/")


def _paths_intersect(dirty_rel_paths, touched_paths):
    base_norm = str(BASE_DIR).replace("\\", "/").rstrip("/").lower()
    rel_touched = set()
    for tp in touched_paths:
        if tp.startswith(base_norm + "/"):
            rel_touched.add(tp[len(base_norm) + 1:].lstrip("./"))
        else:
            rel_touched.add(tp.lstrip("./"))

    for dirty in dirty_rel_paths:
        d_low = dirty.lstrip("./").lower()
        for tp_rel in rel_touched:
            if d_low == tp_rel or tp_rel.endswith("/" + d_low) or d_low.endswith("/" + tp_rel):
                return True
    return False


def _sanitize_cid_key(conv_id):
    raw = (conv_id or "").strip()[:8]
    safe = re.sub(r"[^a-zA-Z0-9_-]", "", raw)
    return safe or "default"


def _read_loop_guard(guard_file):
    if not guard_file.is_file():
        return 0
    try:
        data = json.loads(guard_file.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(data, dict):
            return 0
        updated_at = float(data.get("updated_at", 0.0) or 0.0)
        if time.time() - updated_at > _LOOP_GUARD_WINDOW_SEC:
            return 0
        return int(data.get("count", 0) or 0)
    except (OSError, ValueError, TypeError):
        return 0


def _write_loop_guard(guard_file, count):
    try:
        if count <= 0:
            if guard_file.exists():
                guard_file.unlink(missing_ok=True)
            return
        _atomic_write_json(guard_file, {"count": int(count), "updated_at": time.time()})
    except OSError as exc:
        _safe_err(f"Loop guard update notice: {exc}")


def main():
    payload = {}
    # 1. 解析 Stop Hook 输入载荷
    try:
        if sys.stdin is not None and not sys.stdin.isatty():
            raw_in = sys.stdin.read()
            if raw_in and raw_in.strip():
                parsed = json.loads(raw_in)
                if isinstance(parsed, dict):
                    payload = parsed
                    term_reason = str(payload.get("terminationReason", "") or "").strip()
                    # 若非智能体主动结束 (例如环境超限或错误终止)，直接放行 (兼容 Antigravity 原生 NO_TOOL_CALL 与旧版 model_stop)
                    if term_reason and term_reason not in ("model_stop", "NO_TOOL_CALL"):
                        safe_print({"decision": "allow"})
                        return
    except (json.JSONDecodeError, OSError, ValueError) as e:
        _safe_err(f"Failed to parse stop hook payload: {e}")

    conv_id = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
    transcript_path_str = str(payload.get("transcriptPath") or payload.get("transcript_path") or "").strip()

    def _calibrate_current_title() -> None:
        try:
            if str(BASE_DIR) not in sys.path:
                sys.path.insert(0, str(BASE_DIR))
            from agy_builder.title_calibrator import TitleCalibrator

            tc = TitleCalibrator()
            curr_cid = conv_id if conv_id else tc.resolve_current_cid(target_dir=BASE_DIR)
            if curr_cid and (tc.annotations_dir / f"{curr_cid}.pbtxt").is_file():
                tc.calibrate_session(curr_cid)
        except Exception as e:
            _safe_err(f"Title calibration notice: {e}")

    # 2. 检查是否有核心代码或配置文件受变动 (基于 Git 脏工作区检测)
    code_changes = []
    try:
        git_check = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        dirty_lines = [line for line in git_check.stdout.splitlines() if line.strip()]

        # 仅关注可执行代码与核心运行时配置（纯 .md 文档与普通数据 .json 变动免跑 pytest 兜底）
        critical_configs = frozenset({
            "pyproject.toml",
            ".agents/hooks.json",
            ".agents/mcp_config.json",
            ".agents/rules/bloat_budget.json",
        })
        for line in dirty_lines:
            rel_path = _extract_git_rel_path(line)
            rel_norm = rel_path.replace("\\", "/")
            if any(
                ignored in rel_norm
                for ignored in (".pytest_cache", ".snapshots", "__pycache__", "transcript", ".agents/memory")
            ):
                continue
            if rel_norm.endswith(".py") or rel_norm in critical_configs:
                code_changes.append(rel_path)

        if not code_changes:
            # 工作区无核心代码变动 (例如仅普通聊天或文件查看)，仍先完成英文标题自动汉化再放行
            _calibrate_current_title()
            safe_print({"decision": "allow"})
            return
    except (subprocess.SubprocessError, OSError) as e:
        # Git 检测异常时打印日志并继续兜底
        _safe_err(f"Git check failed in post_turn_audit: {e}")

    # 2.5 会话级写操作隔离：若传入当前会话 transcriptPath，仅在本会话确实写过受控文件或执行写命令时才审计
    if transcript_path_str:
        t_path = Path(transcript_path_str)
        if t_path.is_file():
            touched_paths, has_mutating_cmd = _session_write_activity(t_path)
            if not touched_paths and not has_mutating_cmd:
                _calibrate_current_title()
                safe_print({"decision": "allow"})
                return
            if touched_paths and not has_mutating_cmd and code_changes:
                if not _paths_intersect(code_changes, touched_paths):
                    _calibrate_current_title()
                    safe_print({"decision": "allow"})
                    return

    # 2.8 防死循环熔断 (Antigravity 版 stop_hook_active)
    mem_dir = BASE_DIR / ".agents" / "memory"
    guard_file = mem_dir / f".stop_guard_{_sanitize_cid_key(conv_id)}.json"
    block_count = _read_loop_guard(guard_file)
    if block_count >= _LOOP_GUARD_MAX_BLOCKS:
        _safe_err(f"[PostTurnAudit] Loop guard triggered for session {_sanitize_cid_key(conv_id)} ({block_count} blocks); allowing stop.")
        safe_print({"decision": "allow"})
        return

    # 3. 存在代码变动时，抢占 Single-Flight 锁后激活核心回归验证门禁
    lock_file = mem_dir / ".post_turn_pytest.lock"
    with _try_single_flight_lock(lock_file, stale_seconds=_PYTEST_LOCK_STALE_SEC) as lock_acquired:
        if not lock_acquired:
            _safe_err("[PostTurnAudit] Another pytest gate is active in this workspace; skipping duplicate run.")
            safe_print({"decision": "allow"})
            return

        try:
            selected_tests = []
            try:
                if str(BASE_DIR) not in sys.path:
                    sys.path.insert(0, str(BASE_DIR))
                from agy_builder.test_impact_analyzer import TestImpactAnalyzer
                impacted = TestImpactAnalyzer(BASE_DIR).analyze_impacted_tests(list(code_changes))
                for p in impacted:
                    try:
                        rel_p = Path(p).resolve().relative_to(BASE_DIR.resolve()).as_posix()
                    except ValueError:
                        rel_p = str(p)
                    if rel_p not in selected_tests:
                        selected_tests.append(rel_p)
                    if len(selected_tests) >= 3:
                        break
            except Exception as e:
                _safe_err(f"TestImpactAnalyzer fallback to smoke: {e}")

            if not selected_tests:
                for cand in ("tests/test_smoke.py", "tests/test_builder.py"):
                    if (BASE_DIR / cand).is_file():
                        selected_tests = [cand]
                        break
                if not selected_tests:
                    selected_tests = ["tests/test_smoke.py"]

            test_cmd = [sys.executable, "-m", "pytest", *selected_tests, "-q", "--tb=short"]
            test_proc = subprocess.run(
                test_cmd,
                cwd=str(BASE_DIR),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )

            combined_out = (test_proc.stdout or "") + "\n" + (test_proc.stderr or "")
            gate_target_missing = test_proc.returncode in (4, 5) and (
                "no tests ran" in combined_out.lower()
                or "file or directory not found" in combined_out.lower()
            )
            if gate_target_missing:
                _safe_err(
                    f"[PostTurnAudit] Gate target missing or collected no tests "
                    f"(exit code {test_proc.returncode}); allowing stop without blocking."
                )
                _write_loop_guard(guard_file, 0)
            elif test_proc.returncode != 0:
                _write_loop_guard(guard_file, block_count + 1)
                raw_err = combined_out.strip()
                lines = raw_err.splitlines()
                # 遵循 Traceback Sanitization Guard 智能裁剪，防止 Token 冲刷
                if len(lines) > 20:
                    summary = "\n".join(lines[:10] + ["... (中间日志已由安全护栏智能裁剪) ..."] + lines[-10:])
                else:
                    summary = "\n".join(lines)

                safe_print({
                    "decision": "continue",
                    "reason": (
                        f"🚨【反重力自动测试门禁告警】系统检测到本轮代码修改导致核心自动化测试失败 (exit code: {test_proc.returncode})！\n"
                        f"为保障交付零受损，质量门禁已强制拦截会话终止！\n\n"
                        f"📋 报错摘要:\n{summary}\n\n"
                        f"👉 请立即针对上述单测报错进行自愈排查与修复，测试 100% 满绿后方可交付用户。"
                    ),
                })
                return
            else:
                _write_loop_guard(guard_file, 0)
        except subprocess.TimeoutExpired as e:
            _safe_err(f"pytest check timed out: {e}")
        except (subprocess.SubprocessError, OSError) as e:
            _safe_err(f"pytest execution failed: {e}")

    # 4. 自动校准当前会话标题为准确中文 (优先锁定当前 payload 会话，防多窗串号)
    _calibrate_current_title()

    # 测试通过或无报错，准予正常交付终止
    safe_print({"decision": "allow"})


if __name__ == "__main__":
    try:
        main()
    except BaseException as e:
        if isinstance(e, SystemExit):
            raise
        _safe_err(f"Fatal error in post_turn_audit: {e}")
        safe_print({"decision": "allow"})
