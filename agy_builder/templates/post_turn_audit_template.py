# AGY_HOOK_STDIO_SAFE_V2
import sys
import os
import io
import json
import contextlib
from pathlib import Path

def _safe_err(msg):
    try:
        sys.stderr.write(str(msg) + "\n")
        sys.stderr.flush()
    except BaseException:  # intentional: fail-open Hook 不可因 stderr 句柄异常崩溃
        pass

try:
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
except Exception as exc:
    _safe_err(f"[PostTurnAudit] Encoding init notice: {exc}")

def resolve_base_dir(script_path=None):
    resolved = Path(script_path if script_path is not None else __file__).resolve()
    parent_dir = resolved.parent
    # 位于 .agents/scripts/ 时，工程根目录需向上三级 (.parent.parent.parent)
    if parent_dir.name == "scripts" and parent_dir.parent.name == ".agents":
        return parent_dir.parent.parent
    return parent_dir.parent

BASE_DIR = resolve_base_dir()

def safe_print(data):
    try:
        sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except BaseException as exc:
        _safe_err(f"[PostTurnAudit] safe_print failed: {exc}")

def main():
    # 遵循 Antigravity 2.0 Stop hook 协议 (兼容 NO_TOOL_CALL / model_stop 与 allow 响应)
    try:
        if sys.stdin is not None and not sys.stdin.isatty():
            raw_in = sys.stdin.readline()
            if raw_in and raw_in.strip():
                payload = json.loads(raw_in)
                term_reason = payload.get("terminationReason", "")
                if term_reason and term_reason not in ("model_stop", "NO_TOOL_CALL"):
                    safe_print({"decision": "allow"})
                    return
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        _safe_err(f"[PostTurnAudit] Failed to parse stop hook payload: {exc}")

    # 每个交互回合结束时，自动比对文件变动并捕获快照 (如新章节生成、代码变更)
    try:
        manage_py = BASE_DIR / "manage.py"
        if manage_py.exists():
            import importlib.util
            spec = importlib.util.spec_from_file_location("manage", str(manage_py))
            manage = importlib.util.module_from_spec(spec)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                spec.loader.exec_module(manage)
                if hasattr(manage, "auto_snapshot"):
                    manage.auto_snapshot(trigger="auto_turn")
    except Exception as exc:
        _safe_err(f"[PostTurnAudit] Auto snapshot warning: {exc}")
    safe_print({"decision": "allow"})

if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        if isinstance(exc, SystemExit):
            raise
        _safe_err(f"[PostTurnAudit] Fatal error: {exc}")
        safe_print({"decision": "allow"})
