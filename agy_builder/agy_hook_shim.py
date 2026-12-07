"""AGY-OS Fail-Open Lifecycle Hook Shim (标准库零依赖入口垫片).

从受控发布快照 (~/.gemini/antigravity/runtime/releases/<current.txt>) 加载
agy_builder.global_hook_engine，剥离开发工作区 sys.path 实时耦合；
任何阶段捕获 BaseException 一律日志落盘并 Fail-Open 放行 (exit 0)。
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


def _resolve_home() -> Path:
    """解析用户主目录，优先尊重测试注入的 USERPROFILE / HOME。"""
    env_home = os.environ.get("USERPROFILE") or os.environ.get("HOME")
    if env_home:
        try:
            return Path(env_home).expanduser().resolve()
        except OSError:
            return Path(env_home)
    return Path.home().resolve()


def _fail_open_output(action: str) -> str:
    """根据 Hook 阶段返回 Fail-Open 放行输出。"""
    norm = (action or "").strip().lower()
    if norm in ("pre-tool-use", "pretooluse", "stop-sync", "stop"):
        return '{"decision": "allow"}\n'
    if norm in ("post-invocation", "postinvocation"):
        return '{"injectSteps": [], "terminationBehavior": ""}\n'
    if norm in ("harness-pre-invocation", "model-switch-pre-invocation", "smart-pre-invocation"):
        return "{}\n"
    return ""


def _log_failure(home: Path, action: str, err_msg: str) -> None:
    """将 Hook 垫片异常追加写入 ~/.gemini/antigravity/logs/hook_failures.log。"""
    try:
        log_dir = home / ".gemini" / "antigravity" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "hook_failures.log"
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        entry = f"[{ts}] action={action}\n{err_msg.rstrip()}\n{'-' * 60}\n"
        with open(log_file, "a", encoding="utf-8", errors="replace") as f:
            f.write(entry)
    except BaseException:  # intentional: fail-open 垫片写入故障日志失败时绝不向上抛出
        return


def _is_under_dir(candidate: Path, parent: Path) -> bool:
    """判断 candidate 是否位于 parent 目录或其内部。"""
    try:
        candidate.relative_to(parent)
        return True
    except ValueError:
        return False


def _strip_dev_workspace_paths(releases_dir: Path) -> None:
    """从 sys.path 与 sys.modules 中剥离非发布目录的开发工作区路径。"""
    try:
        releases_resolved = releases_dir.resolve()
    except OSError:
        releases_resolved = releases_dir

    shim_parent = None
    shim_grandparent = None
    try:
        shim_file = Path(__file__).resolve()
        if shim_file.parent.name == "agy_builder":
            shim_parent = shim_file.parent
            shim_grandparent = shim_file.parent.parent
    except OSError:  # intentional: 路径解析异常时按无开发树父路径处理
        shim_parent = None

    cleaned: list[str] = []
    for entry in list(sys.path):
        try:
            resolved = (Path(entry) if entry else Path.cwd()).resolve()
        except OSError:
            cleaned.append(entry)
            continue

        if _is_under_dir(resolved, releases_resolved):
            cleaned.append(entry)
            continue

        if shim_parent is not None and (resolved == shim_parent or resolved == shim_grandparent):
            continue

        if (resolved / "agy_builder").is_dir():
            continue

        cleaned.append(entry)

    sys.path[:] = cleaned

    for mod_name in [m for m in list(sys.modules) if m == "agy_builder" or m.startswith("agy_builder.")]:
        sys.modules.pop(mod_name, None)


def _configure_utf8_stdio() -> None:
    """确保 stdin/stdout/stderr 使用 UTF-8 编码。"""
    for stream in (sys.stderr, sys.stdout, sys.stdin):
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):  # intentional: 终端流不支持重配编码时保留默认编码
            continue


def _read_stdin_payload() -> Dict[str, Any]:
    """安全读取并解析 stdin JSON payload。"""
    try:
        raw = sys.stdin.read()
        if raw and raw.strip():
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
    except Exception:  # intentional: stdin 非合法 JSON 时降级为空 payload
        return {}
    return {}


def main() -> None:
    """垫片 CLI 入口：全逻辑收入 try 块 -> 剥离开发树 -> 加载发布快照 -> 执行 Hook -> 全异常 Fail-Open。"""
    action = "pre-tool-use"
    home: Optional[Path] = None

    try:
        action = sys.argv[1] if len(sys.argv) > 1 else "pre-tool-use"
        _configure_utf8_stdio()
        home = _resolve_home()

        releases_dir = home / ".gemini" / "antigravity" / "runtime" / "releases"
        cur_file = releases_dir / "current.txt"
        if not cur_file.is_file():
            raise FileNotFoundError(f"Release pointer missing: {cur_file}")

        ver = cur_file.read_text(encoding="utf-8").strip()
        if not ver:
            raise ValueError(f"Empty release pointer in {cur_file}")

        rel_dir = (releases_dir / ver).resolve()
        if not _is_under_dir(rel_dir, releases_dir.resolve()) or rel_dir == releases_dir.resolve():
            raise ValueError(f"Invalid release version path: {ver}")

        engine_file = rel_dir / "agy_builder" / "global_hook_engine.py"
        if not engine_file.is_file():
            raise FileNotFoundError(f"Released global_hook_engine.py not found: {engine_file}")

        _strip_dev_workspace_paths(releases_dir)
        sys.path.insert(0, str(rel_dir))

        from agy_builder import global_hook_engine as engine  # type: ignore

        payload = _read_stdin_payload()
        norm = action.strip().lower()

        if norm in ("pre-tool-use", "pretooluse"):
            res = engine.handle_pre_tool_use(payload)
        elif norm in ("session-start", "sessionstart"):
            res = engine.handle_session_start(payload)
        elif norm in ("pre-invocation", "preinvocation"):
            res = engine.handle_pre_invocation(payload)
        elif norm == "harness-pre-invocation":
            if hasattr(engine, "handle_harness_pre_invocation"):
                res = engine.handle_harness_pre_invocation(payload)
            else:
                res = {}
        elif norm == "model-switch-pre-invocation":
            if hasattr(engine, "handle_model_switch_pre_invocation"):
                res = engine.handle_model_switch_pre_invocation(payload)
            else:
                res = {}
        elif norm == "smart-pre-invocation":
            if hasattr(engine, "handle_smart_pre_invocation"):
                res = engine.handle_smart_pre_invocation(payload)
            else:
                res = {}
        elif norm in ("post-invocation", "postinvocation"):
            if hasattr(engine, "handle_post_invocation"):
                res = engine.handle_post_invocation(payload)
            else:
                res = {"injectSteps": [], "terminationBehavior": ""}
        elif norm in ("stop-sync", "stop"):
            if hasattr(engine, "handle_stop_memory_sync"):
                res = engine.handle_stop_memory_sync(payload)
            else:
                res = {"decision": "allow"}
        else:
            res = {"decision": "allow"}

        sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except BaseException:
        try:
            log_home = home if home is not None else _resolve_home()
            _log_failure(log_home, action, traceback.format_exc())
        except BaseException:  # intentional: fail-open 故障日志路径解析失败时绝不阻断放行
            return
        out = _fail_open_output(action)
        if out:
            try:
                sys.stdout.write(out)
                sys.stdout.flush()
            except BaseException:  # intentional: fail-open 输出流不可写时仍保证 exit 0
                sys.exit(0)
        sys.exit(0)


if __name__ == "__main__":
    main()
