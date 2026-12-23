"""
SPEC-17: 全域物理硬断路装甲与 Lifecycle Hooks 内核级引擎 (Global Hook Engine)
对标反重力官方 Lifecycle Hooks 规约 (PreInvocation & PreToolUse Contract):
① PreInvocation: 在大模型每次思考前瞬态注入当前工作区就绪子代理清单，消除认知盲区；
② PreToolUse: 物理拦截主线程手搓长脚本、大抓取与自导自演，以 decision: "deny" 强行阻断；
③ 全局 hooks.json 部署: 在 ~/.gemini/config/hooks.json 建立全域无感物理装甲。
"""
import hashlib
import os
import sys
import json
import logging
import py_compile
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("GlobalHookEngine")

_IMAGE_READ_EXT_RE = re.compile(r"\.(?:png|jpe?g|webp|gif|bmp)$", re.IGNORECASE)
IMAGE_READ_WARN_THRESHOLD = 4
MEDIA0_READ_WARN_THRESHOLD = 3
IMAGE_READ_BLOCK_THRESHOLD = 8
HEAVY_MODEL_READONLY_WARN_THRESHOLD = 10
LARGE_SOURCE_LINE_THRESHOLD = 800
CACHE_TTL_SECONDS = 300.0
CACHE_DROP_FRESH_MIN_TOKENS = 45_000
CACHE_DROP_WARN_COUNT = 2
IDLE_CACHE_EXPIRY_MIN_TOKENS = 80_000
IDLE_CACHE_EXPIRY_WARN_COUNT = 1
MODEL_SWITCH_WARN_THRESHOLD = 3
MODEL_SWITCH_MIN_CONTEXT_K = 40.0
MODEL_SWITCH_MIN_STEPS = 30
MID_SESSION_OFFLOAD_MIN_READONLY = 12
MID_SESSION_OFFLOAD_MIN_DISTINCT_FILES = 5
MID_SESSION_OFFLOAD_MAX_WRITES = 1
MID_SESSION_OFFLOAD_ZERO_WRITE_STREAK = 15
MID_SESSION_OFFLOAD_ZERO_WRITE_DISTINCT_FILES = 6
_MAX_TRACKED_DISTINCT_READ_FILES = 64
_HEAVY_HIGH_MODEL_RE = re.compile(r"(?:carbon[^a-z0-9]*(?:high|extra|xhigh)|opus(?![^a-z0-9]*(?:low|medium)))", re.IGNORECASE)
_SOURCE_CODE_EXTS = {
    ".py", ".swift", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".go", ".rs", ".java", ".kt", ".kts", ".c", ".cc", ".cpp", ".h", ".hpp",
    ".m", ".mm", ".cs", ".rb", ".php", ".vue", ".svelte", ".scala", ".dart",
    ".lua", ".sh", ".ps1", ".sql",
}
_READONLY_TOOL_NAMES = {
    "read_file", "view_file", "list_dir", "find_by_name", "grep_search",
    "view_file_outline", "view_code_item", "read_resource", "list_resources", "search_web",
}
_FILE_READ_TOOL_NAMES = {
    "read_file", "view_file", "view_file_outline", "view_code_item",
}
_WRITE_TOOL_NAMES = {
    "edit_file", "write_file", "write_to_file",
    "replace_file_content", "multi_replace_file_content",
}
_READONLY_CMD_PREFIXES = (
    "git status", "git log", "git diff", "git show", "git grep",
    "git ls-files", "git branch", "dir", "ls", "get-childitem", "select-string",
)
_SHOWING_LINES_TOTAL_RE = re.compile(r"Showing lines\s+1-\d+\s+of\s+(\d+)", re.IGNORECASE)
_MODEL_SELECTION_RE = re.compile(r"Model Selection` from .*? to ([^.\n<]+)")


def _norm_model_key(raw: str) -> str:
    """规范化模型名称以便 USER_INPUT 与 PLANNER_RESPONSE 跨格式一致比对。"""
    return re.sub(r"[\s()\-_.]+", "-", str(raw or "").strip().lower()).strip("-")


def _extract_usage_breakdown(entry: Dict[str, Any]) -> Tuple[int, int, int]:
    """
    从顶层或嵌套 usage/usageMetadata 中统一提取 (fresh_tokens, cache_read_tokens, total_prompt_tokens)：
    - Gemini (promptTokenCount / cachedContentTokenCount) 与 OpenAI (prompt_tokens / prompt_tokens_details.cached_tokens)
      的总输入字段已包含缓存命中，fresh_tokens = max(0, total_prompt - cache_read)；
    - Anthropic / 顶层直出 (input_tokens + cache_creation_input_tokens + cache_read_input_tokens)
      中 input_tokens 为未命中缓存部分，cache_creation 属于写缓存冷建成本，均计入 fresh_tokens。
    """
    inp = int(entry.get("input_tokens") or 0)
    cache_create = int(entry.get("cache_creation_input_tokens") or 0)
    cache_read = int(entry.get("cache_read_tokens") or entry.get("cache_read_input_tokens") or 0)
    total_inclusive = int(entry.get("promptTokenCount") or entry.get("prompt_tokens") or 0)

    for container_key in ("usage", "usageMetadata", "usage_metadata"):
        sub = entry.get(container_key)
        if not isinstance(sub, dict):
            continue
        if inp == 0 and sub.get("input_tokens") is not None:
            inp = int(sub.get("input_tokens") or 0)
        if cache_create == 0 and sub.get("cache_creation_input_tokens") is not None:
            cache_create = int(sub.get("cache_creation_input_tokens") or 0)
        if total_inclusive == 0:
            raw_tot = sub.get("promptTokenCount") or sub.get("prompt_tokens")
            if raw_tot is not None:
                total_inclusive = int(raw_tot or 0)
        if cache_read == 0:
            details = sub.get("prompt_tokens_details")
            nested_cached = details.get("cached_tokens") if isinstance(details, dict) else 0
            cache_read = int(
                sub.get("cache_read_tokens")
                or sub.get("cache_read_input_tokens")
                or sub.get("cachedContentTokenCount")
                or nested_cached
                or 0
            )

    if inp > 0 or cache_create > 0:
        fresh = inp + cache_create
        total_prompt = fresh + cache_read
    elif total_inclusive > 0:
        total_prompt = total_inclusive
        fresh = max(0, total_inclusive - cache_read)
    else:
        fresh = 0
        total_prompt = cache_read
    return fresh, cache_read, total_prompt


def _extract_usage_tokens(entry: Dict[str, Any]) -> Tuple[int, int]:
    """向后兼容封装：返回 (fresh_input_tokens, cache_read_tokens)。"""
    fresh, cache_read, _ = _extract_usage_breakdown(entry)
    return fresh, cache_read


_ALL_SOFT_WARN_FLAGS = (
    "image_read_warn",
    "heavy_readonly_warn",
    "large_source_read_warn",
    "large_file_repeat_warn",
    "cache_drop_warn",
    "idle_cache_expiry_warn",
    "model_switch_warn",
    "web_offload_mid_session_warn",
)
BUDGET_WARN_STATE_VERSION = 6

Z_AXIS_LARGE_FILE_LINES = 1000
Z_AXIS_LARGE_FILE_REPEAT_READ_THRESHOLD = 3
_MAX_TRACKED_SOURCE_READ_COUNTS = 64
_Z_AXIS_SOURCE_EXTS = (
    ".py", ".swift", ".ts", ".tsx", ".js", ".jsx",
    ".go", ".rs", ".java", ".kt", ".cs", ".cpp", ".c", ".h", ".m", ".mm",
)


def load_hook_policy(workspace_path: Optional[Any]) -> Dict[str, Any]:
    """读取子项目声明式 `.agents/hook_policy.json`（缺省或异常时 Fail-Open 返回空字典）。"""
    if not workspace_path:
        return {}
    try:
        ws = Path(str(workspace_path)).resolve()
        policy_file = ws / ".agents" / "hook_policy.json"
        if not policy_file.is_file():
            return {}
        raw = json.loads(policy_file.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _resolve_payload_workspace(payload: Optional[Dict[str, Any]]) -> Optional[str]:
    if not isinstance(payload, dict):
        return None
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list) and ws_paths:
        first = str(ws_paths[0] or "").strip()
        if first:
            return first
    single = str(payload.get("workspacePath") or "").strip()
    return single or None


def _resolve_z_axis_runtime_cfg(policy: Optional[Dict[str, Any]]) -> Tuple[bool, int, int, Tuple[str, ...]]:
    """解析 Z 轴大文件连读哨兵的运行时策略，缺省回退全局默认常量。"""
    z_cfg = policy.get("z_axis") if isinstance(policy, dict) and isinstance(policy.get("z_axis"), dict) else {}
    enabled = bool(z_cfg.get("enabled", True))
    try:
        line_limit = max(1, int(z_cfg.get("large_file_lines", Z_AXIS_LARGE_FILE_LINES)))
    except (TypeError, ValueError):
        line_limit = Z_AXIS_LARGE_FILE_LINES
    try:
        repeat_limit = max(1, int(z_cfg.get("repeat_read_threshold", Z_AXIS_LARGE_FILE_REPEAT_READ_THRESHOLD)))
    except (TypeError, ValueError):
        repeat_limit = Z_AXIS_LARGE_FILE_REPEAT_READ_THRESHOLD
    raw_exts = z_cfg.get("source_exts")
    if isinstance(raw_exts, list) and raw_exts:
        cleaned = tuple(
            (e if e.startswith(".") else f".{e}").lower()
            for e in (str(x).strip() for x in raw_exts)
            if e
        )
        exts = cleaned or _Z_AXIS_SOURCE_EXTS
    else:
        exts = _Z_AXIS_SOURCE_EXTS
    return enabled, line_limit, repeat_limit, exts


def _count_source_file_lines_fast(raw_path: str) -> int:
    """快速统计本地源码文件行数（仅在连读达阈值时触发一次 O(N) 字节换行扫描）。"""
    if not raw_path:
        return 0
    try:
        if not os.path.isfile(raw_path):
            return 0
        with open(raw_path, "rb") as fh:
            data = fh.read()
        if not data:
            return 0
        return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)
    except OSError:
        return 0

def _unquote_arg(val: Any) -> str:
    """解包 transcript 中可能被 JSON 二次引号包裹的字符串参数。"""
    if val is None:
        return ""
    s = str(val).strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            decoded = json.loads(s)
            if isinstance(decoded, str):
                return decoded.strip()
        except (ValueError, TypeError) as err:
            logger.debug("解包引号参数降级: %s", err)
    return s.strip('"').strip("'").strip()


def _extract_tool_path(args: Any) -> str:
    """从工具参数中提取并解包目标文件路径。"""
    if not isinstance(args, dict):
        return ""
    for p_key in ("Path", "AbsolutePath", "TargetFile", "file_path", "path"):
        p_val = _unquote_arg(args.get(p_key))
        if p_val:
            return p_val
    return ""


def _is_image_read_call(tool_name: str, args: Any) -> bool:
    """判断是否为 read_file / view_file 读取图片文件。"""
    if tool_name not in ("read_file", "view_file"):
        return False
    p_val = _extract_tool_path(args)
    return bool(p_val and _IMAGE_READ_EXT_RE.search(p_val))


def _is_readonly_tool_call(tool_name: str, args: Any) -> bool:
    """判断单次工具调用是否属于纯只读探索工具。"""
    name_l = str(tool_name or "").strip().lower()
    if name_l in _READONLY_TOOL_NAMES:
        return True
    if name_l == "run_command" and isinstance(args, dict):
        cmd = _unquote_arg(args.get("CommandLine", "")).strip().lower()
        if not cmd or ">" in cmd:
            return False
        return any(cmd.startswith(prefix) for prefix in _READONLY_CMD_PREFIXES)
    return False


def _is_write_tool_call(tool_name: str) -> bool:
    """判断单次工具调用是否属于代码/文件写入操作。"""
    return str(tool_name or "").strip().lower() in _WRITE_TOOL_NAMES


def _normalize_read_file_key(tool_name: str, args: Any) -> str:
    """提取并归一化文件读取工具的非图片目标路径键，用于跨文件只读广度统计。"""
    if str(tool_name or "").strip().lower() not in _FILE_READ_TOOL_NAMES:
        return ""
    p_val = _extract_tool_path(args)
    if not p_val or _IMAGE_READ_EXT_RE.search(p_val):
        return ""
    return p_val.replace("\\", "/").strip().lower()

def _is_unbounded_large_source_read(
    tc_name: str,
    tc_args: Any,
    next_result_text: str = "",
) -> Optional[tuple]:
    """检测无 StartLine/EndLine 整读 >800 行源码文件，命中返回 (path, lines)。"""
    if tc_name not in ("read_file", "view_file") or not isinstance(tc_args, dict):
        return None
    start_line = _unquote_arg(tc_args.get("StartLine"))
    end_line = _unquote_arg(tc_args.get("EndLine"))
    if start_line or end_line:
        return None
    path_str = _extract_tool_path(tc_args)
    if not path_str:
        return None
    if Path(path_str).suffix.lower() not in _SOURCE_CODE_EXTS:
        return None

    if next_result_text:
        m = _SHOWING_LINES_TOTAL_RE.search(next_result_text)
        if m:
            total_lines = int(m.group(1))
            if total_lines > LARGE_SOURCE_LINE_THRESHOLD:
                return (path_str, total_lines)

    try:
        p = Path(path_str)
        if p.is_file() and p.stat().st_size <= 5_000_000:
            raw = p.read_bytes()
            line_count = raw.count(b"\n") + (1 if raw and not raw.endswith(b"\n") else 0)
            if line_count > LARGE_SOURCE_LINE_THRESHOLD:
                return (path_str, line_count)
    except OSError as err:
        logger.debug("探测大源码行数异常 [%s]: %s", path_str, err)
    return None


def _safe_stderr(msg: str) -> None:
    """安全向 stderr 写入提示信息，任何 stdio 句柄异常绝不外溢。"""
    try:
        sys.stderr.write(str(msg) + "\n")
        sys.stderr.flush()
    except BaseException:  # intentional: fail-open Hook 不可因 stderr 句柄异常崩溃
        pass


def _safe_stdout_json(data: Dict[str, Any]) -> None:
    """安全向 stdout 输出单行 JSON 响应，写入失败时降级记录而不抛出异常。"""
    try:
        sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except BaseException as exc:  # intentional: fail-open Hook 不可因 stdout 句柄异常崩溃
        _safe_stderr(f"[GlobalHookEngine] stdout write failed: {exc}")


def _parse_iso_epoch_seconds(ts_raw: Any) -> Optional[float]:
    """将 ISO-8601 时间戳字符串轻量解析为 UTC epoch 秒数。"""
    if not isinstance(ts_raw, str):
        return None
    normalized = ts_raw.strip()
    if not normalized:
        return None
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None

# 会话上下文预算与步数兜底阈值 (SPEC-34 唯一事实来源见 context_budget.py)
from .context_budget import (
    YELLOW_STEP_THRESHOLD,
    RED_STEP_THRESHOLD,
    YELLOW_CONTEXT_TOKENS_K,
    RED_CONTEXT_TOKENS_K,
    estimate_context_tokens_k,
    estimate_text_tokens_k,
    classify as classify_context_budget,
)

_CMD_EXIT_ERR_RE = re.compile(r"Command exited with code [1-9]\d*")

# 物理危险指令黑名单
DANGEROUS_PATTERNS = [
    "rm -rf /", "rm -rf *", "drop database", "drop table", "format c:",
    ":(){ :|:& };:", r"del /f /s /q c:\\", "git push --force origin main"
]

# 允许在主线程执行的高频安全与诊断探针白名单
SAFE_COMMAND_PREFIXES = [
    "git status", "git log", "git branch", "git diff", "git rev-parse",
    "git grep", "git ls-files", "git show",
    "pytest", "python -m unittest", "dir", "ls", "pwd", "cd", "echo",
    "python -m agy_builder.gatekeeper preflight",
    "python -m agy_builder.gatekeeper patrol",
    "python -m agy_builder.gatekeeper verify",
    "python -m agy_builder.gatekeeper status",
    "python -m agy_builder.gatekeeper calibrate-title",
    "python -m agy_builder.gatekeeper watch",
    "python -m agy_builder.gatekeeper hook-status",
    "python -c \"import agy",
    "python -c \"import sys",
]


def _slice_after_last_checkpoint(raw_bytes: bytes) -> bytes:
    """截取最后一个 CHECKPOINT 之后的活跃轨迹字节流（保留该 CHECKPOINT 行本身）；无 CHECKPOINT 则原样返回。"""
    if not raw_bytes:
        return b""
    lines = raw_bytes.splitlines(keepends=True)
    for idx in range(len(lines) - 1, -1, -1):
        line = lines[idx]
        if b'"CHECKPOINT"' not in line:
            continue
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict) and obj.get("type") == "CHECKPOINT":
            return b"".join(lines[idx:])
    return raw_bytes


def _estimate_active_tokens_from_bytes(raw_bytes: bytes) -> float:
    """
    基于活跃轨迹字节流估算上下文 Token（单位：k Tokens）：
    1. 仅保留最后一个 CHECKPOINT 之后的内容；
    2. 剔除 thinking 推理字段；
    3. 对 exit_plan_mode 与紧随的 SYSTEM_MESSAGE Plan 交接重复文本去重。
    """
    active_bytes = _slice_after_last_checkpoint(raw_bytes)
    if not active_bytes:
        return 0.0

    parts: List[str] = []
    seen_plan_prefixes = set()

    for raw_line in active_bytes.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            entry = json.loads(stripped)
        except (ValueError, TypeError):
            parts.append(stripped.decode("utf-8", errors="ignore"))
            continue
        if not isinstance(entry, dict):
            parts.append(stripped.decode("utf-8", errors="ignore"))
            continue

        tcs = entry.get("tool_calls")
        if isinstance(tcs, list) and tcs:
            for tc in tcs:
                if not isinstance(tc, dict):
                    continue
                if tc.get("name") == "exit_plan_mode":
                    tc_args = tc.get("args")
                    if isinstance(tc_args, dict):
                        plan_str = str(tc_args.get("plan", "") or "").strip()
                        if plan_str:
                            seen_plan_prefixes.add(plan_str[:120])
            parts.append(json.dumps(tcs, ensure_ascii=False))

        content = entry.get("content")
        if isinstance(content, str) and content:
            is_dup_plan_handoff = (
                entry.get("type") == "SYSTEM_MESSAGE"
                and "Plan mode is off: this turn runs on the execution model" in content
                and bool(seen_plan_prefixes)
            )
            if not is_dup_plan_handoff:
                parts.append(content)

        err = entry.get("error")
        if isinstance(err, str) and err:
            parts.append(err)

    return estimate_text_tokens_k("\n".join(parts))


class SessionBudgetProber:
    """
    SPEC-34 会话能耗与步数极速探测器 (Session Budget & Step Prober):
    通过极速扫描 (单次耗时 < 10ms) transcript.jsonl，获取会话活跃上下文 Token、步数、工具调用数及健康状态。
    """
    def __init__(self, brain_dir: Optional[Path] = None):
        if brain_dir:
            self.brain_dir = Path(brain_dir).resolve()
        else:
            from .substrate_paths import SubstratePaths
            self.brain_dir = SubstratePaths().brain_dir

    def _resolve_transcript_path(
        self,
        conversation_id: Optional[str] = None,
        transcript_path_override: Optional[str] = None,
    ) -> Optional[Path]:
        if transcript_path_override:
            candidate_override = Path(transcript_path_override)
            if candidate_override.exists():
                return candidate_override

        cid = (conversation_id or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "")).strip()
        if cid:
            candidate_default = self.brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl"
            if candidate_default.exists():
                return candidate_default
        return None

    def _scan_entries_delta(
        self,
        raw_lines: List[bytes],
        acc: Dict[str, Any],
        is_full_active_scan: bool = True,
        z_axis_cfg: Optional[Tuple[bool, int, int, Tuple[str, ...]]] = None,
    ) -> None:
        """单遍扫描增量轨迹行，同步更新 token 估算与各项运行时指标。"""
        seen_plan_prefixes = set(acc.get("seen_plan_prefixes") or [])
        est_parts: List[str] = []
        prev_ts: Optional[float] = acc.get("prev_ts")
        last_planner_ts: Optional[float] = acc.get("last_planner_ts")
        active_model: str = acc.get("active_model", "")
        last_planner_model: str = acc.get("last_planner_model", "")
        planner_resp_seen: int = int(acc.get("planner_resp_seen", 0) or 0)
        usage_resp_seen: int = int(acc.get("usage_resp_seen", planner_resp_seen) or 0)
        pending_read_tcs: List[Dict[str, Any]] = list(acc.get("pending_read_tcs") or [])
        heavy_readonly_streak: int = int(acc.get("heavy_readonly_streak", 0) or 0)
        user_turn_count: int = int(acc.get("user_turn_count", 0) or 0)
        readonly_tool_calls: int = int(acc.get("readonly_tool_calls", 0) or 0)
        readonly_streak: int = int(acc.get("readonly_streak", 0) or 0)
        write_tool_calls: int = int(acc.get("write_tool_calls", 0) or 0)
        distinct_read_files = set(acc.get("distinct_read_files") or [])
        total_steps: int = int(acc.get("total_steps", 0) or 0)
        total_tool_calls: int = int(acc.get("total_tool_calls", 0) or 0)
        image_read_count: int = int(acc.get("image_read_count", 0) or 0)
        media_0_read_count: int = int(acc.get("media_0_read_count", 0) or 0)
        planner_tool_turns: int = int(acc.get("planner_tool_turns", 0) or 0)
        single_tool_turns: int = int(acc.get("single_tool_turns", 0) or 0)
        cache_expiry_gaps_over_60s: int = int(acc.get("cache_expiry_gaps_over_60s", 0) or 0)
        cache_drop_events: int = int(acc.get("cache_drop_events", 0) or 0)
        cache_drop_fresh_tokens: int = int(acc.get("cache_drop_fresh_tokens", 0) or 0)
        idle_cache_expiry_events: int = int(acc.get("idle_cache_expiry_events", 0) or 0)
        idle_cache_expiry_fresh_tokens: int = int(acc.get("idle_cache_expiry_fresh_tokens", 0) or 0)
        last_api_context_tokens_k: float = float(acc.get("last_api_context_tokens_k", 0.0) or 0.0)
        z_enabled, z_line_limit, z_repeat_limit, z_exts = (
            z_axis_cfg
            if z_axis_cfg is not None
            else (True, Z_AXIS_LARGE_FILE_LINES, Z_AXIS_LARGE_FILE_REPEAT_READ_THRESHOLD, _Z_AXIS_SOURCE_EXTS)
        )
        model_switch_count: int = int(acc.get("model_switch_count", 0) or 0)
        large_source_read_hit: Optional[Dict[str, Any]] = acc.get("large_source_read_hit")
        large_file_repeat_hit: Optional[Dict[str, Any]] = acc.get("large_file_repeat_hit")
        source_read_counts_raw = acc.get("source_read_counts")
        source_read_counts: Dict[str, int] = (
            dict(source_read_counts_raw) if isinstance(source_read_counts_raw, dict) else {}
        )
        parsed_entries: List[Dict[str, Any]] = []
        planner_tool_entry_indices: List[int] = []

        for raw_line in raw_lines:
            stripped = raw_line.strip()
            if not stripped:
                continue
            total_steps += 1
            try:
                entry = json.loads(stripped)
            except (ValueError, TypeError):
                est_parts.append(stripped.decode("utf-8", errors="ignore"))
                continue
            if not isinstance(entry, dict):
                est_parts.append(stripped.decode("utf-8", errors="ignore"))
                continue

            entry_idx = len(parsed_entries)
            parsed_entries.append(entry)

            cur_ts = _parse_iso_epoch_seconds(entry.get("created_at"))
            if cur_ts is not None:
                if prev_ts is not None and (cur_ts - prev_ts) > 60.0:
                    cache_expiry_gaps_over_60s += 1
                prev_ts = cur_ts

            etype = entry.get("type", "")
            if etype == "USER_INPUT":
                user_turn_count += 1
                content_str = entry.get("content")
                if isinstance(content_str, str) and "Model Selection" in content_str:
                    m_mod = _MODEL_SELECTION_RE.findall(content_str)
                    if m_mod:
                        active_model = m_mod[-1].strip()
                        norm_m = _norm_model_key(active_model)
                        if norm_m:
                            if last_planner_model and norm_m != last_planner_model:
                                model_switch_count += 1
                            last_planner_model = norm_m
            elif etype == "PLANNER_RESPONSE":
                planner_resp_seen += 1
                fresh_tok, cache_tok, total_prompt_tok = _extract_usage_breakdown(entry)
                if total_prompt_tok > 0:
                    usage_resp_seen += 1
                    last_api_context_tokens_k = round(total_prompt_tok / 1000.0, 1)
                    planner_gap: Optional[float] = (
                        (cur_ts - last_planner_ts)
                        if (cur_ts is not None and last_planner_ts is not None)
                        else None
                    )
                    is_cache_cold = (cache_tok == 0 or fresh_tok >= cache_tok * 3)
                    if usage_resp_seen > 1 and is_cache_cold:
                        if planner_gap is not None and planner_gap > CACHE_TTL_SECONDS:
                            if fresh_tok >= IDLE_CACHE_EXPIRY_MIN_TOKENS:
                                idle_cache_expiry_events += 1
                                idle_cache_expiry_fresh_tokens += fresh_tok
                        elif fresh_tok >= CACHE_DROP_FRESH_MIN_TOKENS:
                            cache_drop_events += 1
                            cache_drop_fresh_tokens += fresh_tok
                    if cur_ts is not None:
                        last_planner_ts = cur_ts
                raw_model = entry.get("model")
                if isinstance(raw_model, str) and raw_model.strip():
                    active_model = raw_model.strip()
                    norm_m = _norm_model_key(active_model)
                    if last_planner_model and norm_m != last_planner_model:
                        model_switch_count += 1
                    last_planner_model = norm_m

            tcs = entry.get("tool_calls")
            if isinstance(tcs, list) and tcs:
                total_tool_calls += len(tcs)
                for tc in tcs:
                    if not isinstance(tc, dict):
                        continue
                    if tc.get("name") == "exit_plan_mode":
                        tc_args = tc.get("args")
                        if isinstance(tc_args, dict):
                            plan_str = str(tc_args.get("plan", "") or "").strip()
                            if plan_str:
                                seen_plan_prefixes.add(plan_str[:120])
                est_parts.append(json.dumps(tcs, ensure_ascii=False))

                is_heavy_high = bool(active_model and _HEAVY_HIGH_MODEL_RE.search(active_model))
                if etype == "PLANNER_RESPONSE":
                    planner_tool_turns += 1
                    if len(tcs) == 1:
                        single_tool_turns += 1
                    planner_tool_entry_indices.append(entry_idx)
                for tc in tcs:
                    if not isinstance(tc, dict):
                        continue
                    tc_name = tc.get("name") or tc.get("tool_name") or ""
                    tc_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                    if _is_image_read_call(tc_name, tc_args):
                        image_read_count += 1
                        p_val = _extract_tool_path(tc_args)
                        if os.path.basename(p_val.replace("\\", "/")).lower() == "media_0.png":
                            media_0_read_count += 1
                    if etype == "PLANNER_RESPONSE" and tc_name:
                        is_ro_call = _is_readonly_tool_call(tc_name, tc_args)
                        if is_heavy_high and is_ro_call:
                            heavy_readonly_streak += 1
                        else:
                            heavy_readonly_streak = 0
                        if is_ro_call:
                            readonly_tool_calls += 1
                            readonly_streak += 1
                            if len(distinct_read_files) < _MAX_TRACKED_DISTINCT_READ_FILES:
                                rf_key = _normalize_read_file_key(tc_name, tc_args)
                                if rf_key:
                                    distinct_read_files.add(rf_key)
                            if z_enabled and tc_name in ("read_file", "view_file"):
                                raw_src_path = _extract_tool_path(tc_args)
                                if raw_src_path:
                                    norm_src = raw_src_path.replace("\\", "/").lower()
                                    if norm_src.endswith(z_exts):
                                        if norm_src in source_read_counts or len(source_read_counts) < _MAX_TRACKED_SOURCE_READ_COUNTS:
                                            new_cnt = int(source_read_counts.get(norm_src, 0) or 0) + 1
                                            source_read_counts[norm_src] = new_cnt
                                            if (
                                                large_file_repeat_hit is None
                                                and new_cnt >= z_repeat_limit
                                            ):
                                                line_cnt = _count_source_file_lines_fast(raw_src_path)
                                                if line_cnt > z_line_limit:
                                                    large_file_repeat_hit = {
                                                        "path": raw_src_path,
                                                        "lines": line_cnt,
                                                        "count": new_cnt,
                                                        "threshold_lines": z_line_limit,
                                                    }
                        else:
                            readonly_streak = 0
                            if _is_write_tool_call(tc_name):
                                write_tool_calls += 1
            content = entry.get("content")
            if isinstance(content, str) and content:
                is_dup_plan_handoff = (
                    etype == "SYSTEM_MESSAGE"
                    and "Plan mode is off: this turn runs on the execution model" in content
                    and bool(seen_plan_prefixes)
                )
                if not is_dup_plan_handoff:
                    est_parts.append(content)

            err = entry.get("error")
            if isinstance(err, str) and err:
                est_parts.append(err)

        # 跨增量批次兜底：若上一批末尾的 read_file/view_file 尚未等到 GENERIC 结果，先与本批开头的 GENERIC 配对
        if pending_read_tcs and large_source_read_hit is None and parsed_entries:
            leading_generics: List[str] = []
            for f_entry in parsed_entries:
                f_type = f_entry.get("type", "")
                if f_type in ("PLANNER_RESPONSE", "USER_INPUT", "CHECKPOINT"):
                    break
                if f_type == "GENERIC":
                    c_txt = f_entry.get("content")
                    if isinstance(c_txt, str):
                        leading_generics.append(c_txt)
            if leading_generics:
                for tc_pos, tc in enumerate(pending_read_tcs):
                    tc_name = tc.get("name") or ""
                    tc_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                    matched_res = (
                        leading_generics[tc_pos]
                        if tc_pos < len(leading_generics) and len(leading_generics) == len(pending_read_tcs)
                        else ("\n".join(leading_generics) if len(pending_read_tcs) == 1 else "")
                    )
                    hit = _is_unbounded_large_source_read(tc_name, tc_args, matched_res)
                    if hit:
                        large_source_read_hit = {"path": hit[0], "lines": hit[1]}
                        break
                pending_read_tcs = []
            elif any(e.get("type") in ("PLANNER_RESPONSE", "USER_INPUT", "CHECKPOINT") for e in parsed_entries):
                pending_read_tcs = []

        for p_idx in reversed(planner_tool_entry_indices[-2:]):
            p_entry = parsed_entries[p_idx]
            tcs = p_entry.get("tool_calls") or []
            generic_texts: List[str] = []
            for follow_idx in range(p_idx + 1, len(parsed_entries)):
                f_entry = parsed_entries[follow_idx]
                f_type = f_entry.get("type", "")
                if f_type in ("PLANNER_RESPONSE", "USER_INPUT", "CHECKPOINT"):
                    break
                if f_type == "GENERIC":
                    c_txt = f_entry.get("content")
                    if isinstance(c_txt, str):
                        generic_texts.append(c_txt)
            if not generic_texts and p_idx == planner_tool_entry_indices[-1]:
                pending_read_tcs = [
                    {"name": tc.get("name") or tc.get("tool_name") or "", "args": tc.get("args") if isinstance(tc.get("args"), dict) else {}}
                    for tc in tcs
                    if isinstance(tc, dict) and (tc.get("name") or tc.get("tool_name") or "") in ("read_file", "view_file")
                ]
            for tc_pos, tc in enumerate(tcs):
                if not isinstance(tc, dict):
                    continue
                tc_name = tc.get("name") or tc.get("tool_name") or ""
                tc_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                if tc_name not in ("read_file", "view_file"):
                    continue
                matched_res = ""
                if tc_pos < len(generic_texts) and len(generic_texts) == len(tcs):
                    matched_res = generic_texts[tc_pos]
                elif len(tcs) == 1 and generic_texts:
                    matched_res = "\n".join(generic_texts)
                hit = _is_unbounded_large_source_read(tc_name, tc_args, matched_res)
                if hit:
                    large_source_read_hit = {"path": hit[0], "lines": hit[1]}
                    pending_read_tcs = []
                    break
            if large_source_read_hit is not None:
                break

        delta_tokens_k = estimate_text_tokens_k("\n".join(est_parts)) if est_parts else 0.0
        base_tokens_k = 0.0 if is_full_active_scan else float(acc.get("est_context_tokens_k", 0.0) or 0.0)
        acc["est_context_tokens_k"] = round(base_tokens_k + delta_tokens_k, 2)
        acc["seen_plan_prefixes"] = list(seen_plan_prefixes)[-10:]
        acc["prev_ts"] = prev_ts
        acc["last_planner_ts"] = last_planner_ts
        acc["active_model"] = active_model
        acc["last_planner_model"] = last_planner_model
        acc["planner_resp_seen"] = planner_resp_seen
        acc["usage_resp_seen"] = usage_resp_seen
        acc["pending_read_tcs"] = pending_read_tcs
        acc["heavy_readonly_streak"] = heavy_readonly_streak
        acc["user_turn_count"] = user_turn_count
        acc["readonly_tool_calls"] = readonly_tool_calls
        acc["readonly_streak"] = readonly_streak
        acc["write_tool_calls"] = write_tool_calls
        acc["distinct_read_files"] = sorted(distinct_read_files)[:_MAX_TRACKED_DISTINCT_READ_FILES]
        acc["total_steps"] = total_steps
        acc["total_tool_calls"] = total_tool_calls
        acc["image_read_count"] = image_read_count
        acc["media_0_read_count"] = media_0_read_count
        acc["planner_tool_turns"] = planner_tool_turns
        acc["single_tool_turns"] = single_tool_turns
        acc["cache_expiry_gaps_over_60s"] = cache_expiry_gaps_over_60s
        acc["cache_drop_events"] = cache_drop_events
        acc["cache_drop_fresh_tokens"] = cache_drop_fresh_tokens
        acc["idle_cache_expiry_events"] = idle_cache_expiry_events
        acc["idle_cache_expiry_fresh_tokens"] = idle_cache_expiry_fresh_tokens
        acc["last_api_context_tokens_k"] = last_api_context_tokens_k
        acc["model_switch_count"] = model_switch_count
        acc["large_source_read_hit"] = large_source_read_hit
        acc["large_file_repeat_hit"] = large_file_repeat_hit
        acc["source_read_counts"] = source_read_counts

    def probe_session(
        self,
        conversation_id: Optional[str] = None,
        step_idx: Optional[int] = None,
        transcript_path_override: Optional[str] = None,
        state_dir: Optional[Path] = None,
        z_axis_policy: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        cid = conversation_id or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
        parsed_step_idx = 0
        if step_idx is not None:
            try:
                parsed_step_idx = max(0, int(step_idx))
            except (TypeError, ValueError):
                parsed_step_idx = 0

        transcript_path = self._resolve_transcript_path(cid, transcript_path_override)

        if not cid and parsed_step_idx == 0 and transcript_path is None:
            return {
                "conversation_id": "",
                "total_steps": 0,
                "total_tool_calls": 0,
                "est_context_tokens_k": 0.0,
                "checkpoint_reset": False,
                "trigger": "",
                "image_read_count": 0,
                "media_0_read_count": 0,
                "heavy_model_consecutive_readonly_tools": 0,
                "user_turn_count": 0,
                "readonly_tool_calls": 0,
                "readonly_streak": 0,
                "write_tool_calls": 0,
                "distinct_read_files_count": 0,
                "active_model": "",                "large_source_read_hit": None,
                "large_file_repeat_hit": None,
                "single_tool_turn_ratio": 0.0,
                "cache_expiry_gaps_over_60s": 0,
                "cache_drop_events": 0,
                "cache_drop_fresh_tokens": 0,
                "idle_cache_expiry_events": 0,
                "idle_cache_expiry_fresh_tokens": 0,
                "last_api_context_tokens_k": 0.0,
                "model_switch_count": 0,
                "budget_window_tier": "1m",
                "budget_workload_mode": "general_qa",
                "status": "HEALTHY",
                "should_warn": False,
                "should_block": False,
                "message": "",
                "_checkpoint_sig": "no_file",
                "_file_size": 0,
            }

        acc: Dict[str, Any] = {
            "est_context_tokens_k": 0.0,
            "total_steps": 0,
            "total_tool_calls": 0,
            "image_read_count": 0,
            "media_0_read_count": 0,
            "heavy_readonly_streak": 0,
            "user_turn_count": 0,
            "readonly_tool_calls": 0,
            "readonly_streak": 0,
            "write_tool_calls": 0,
            "distinct_read_files": [],
            "active_model": "",
            "large_source_read_hit": None,
            "large_file_repeat_hit": None,
            "source_read_counts": {},
            "planner_tool_turns": 0,
            "single_tool_turns": 0,
            "cache_expiry_gaps_over_60s": 0,
            "cache_drop_events": 0,
            "cache_drop_fresh_tokens": 0,
            "idle_cache_expiry_events": 0,
            "idle_cache_expiry_fresh_tokens": 0,
            "last_api_context_tokens_k": 0.0,
            "model_switch_count": 0,
            "planner_resp_seen": 0,
            "last_planner_model": "",
            "prev_ts": None,
            "last_planner_ts": None,
            "seen_plan_prefixes": [],
        }
        checkpoint_reset = False
        checkpoint_sig = "no_file"
        file_size = 0

        if transcript_path is not None and transcript_path.exists():
            try:
                file_size = transcript_path.stat().st_size
                state_file = (
                    _get_budget_warn_state_dir(state_dir)
                    / f"{_safe_conv_key(cid, transcript_path)}.json"
                )
                saved = _load_budget_warn_state(state_file) if state_dir is not None else {}
                can_delta = False
                header_hash = ""
                with open(transcript_path, "rb") as f_t:
                    if file_size > 0:
                        hdr_bytes = f_t.read(512)
                        header_hash = hashlib.sha1(hdr_bytes).hexdigest()[:16]

                    if (
                        state_dir is not None
                        and saved.get("state_version") == BUDGET_WARN_STATE_VERSION
                        and isinstance(saved.get("metrics"), dict)
                        and isinstance(saved.get("last_scan_offset"), int)
                        and saved.get("last_scan_offset", -1) >= 512
                        and file_size >= saved["last_scan_offset"]
                        and saved.get("header_hash") == header_hash
                    ):
                        last_offset = saved["last_scan_offset"]
                        if file_size == last_offset:
                            acc = dict(saved["metrics"])
                            checkpoint_sig = str(saved.get("checkpoint_sig", "cp:0:0"))
                            checkpoint_reset = bool(saved.get("checkpoint_reset", False))
                            can_delta = True
                        else:
                            f_t.seek(last_offset)
                            delta_bytes = f_t.read()
                            if delta_bytes and not delta_bytes.endswith(b"\n"):
                                nl_pos = delta_bytes.rfind(b"\n")
                                tail_part = delta_bytes[nl_pos + 1:] if nl_pos >= 0 else delta_bytes
                                try:
                                    json.loads(tail_part)
                                except (ValueError, TypeError):
                                    delta_bytes = delta_bytes[:nl_pos + 1] if nl_pos >= 0 else b""
                                    file_size = last_offset + len(delta_bytes)
                            if not _delta_has_checkpoint(delta_bytes):
                                acc = dict(saved["metrics"])
                                self._scan_entries_delta(
                                    delta_bytes.splitlines(),
                                    acc,
                                    is_full_active_scan=False,
                                    z_axis_cfg=_resolve_z_axis_runtime_cfg(z_axis_policy),
                                )
                                checkpoint_sig = str(saved.get("checkpoint_sig", "cp:0:0"))
                                checkpoint_reset = bool(saved.get("checkpoint_reset", False))
                                can_delta = True

                    if not can_delta:
                        f_t.seek(0)
                        compact_raw = f_t.read()
                        file_size = len(compact_raw)
                        checkpoint_sig = _compute_checkpoint_sig(compact_raw)
                        active_compact = _slice_after_last_checkpoint(compact_raw)
                        checkpoint_reset = len(active_compact) < len(compact_raw)
                        self._scan_entries_delta(
                            active_compact.splitlines(),
                            acc,
                            is_full_active_scan=True,
                            z_axis_cfg=_resolve_z_axis_runtime_cfg(z_axis_policy),
                        )

                if state_dir is not None and (not can_delta or file_size != saved.get("last_scan_offset")):
                    _merge_and_save_budget_warn_state(
                        state_file,
                        checkpoint_sig,
                        updates={
                            "state_version": BUDGET_WARN_STATE_VERSION,
                            "checkpoint_sig": checkpoint_sig,
                            "checkpoint_reset": checkpoint_reset,
                            "header_hash": header_hash,
                            "last_scan_offset": file_size,
                            "metrics": acc,
                        },
                    )
            except Exception as e:
                logger.debug("读取 transcript 异常 [%s]: %s", transcript_path, e)

        total_steps = int(acc.get("total_steps", 0) or 0)
        total_tool_calls = int(acc.get("total_tool_calls", 0) or 0)
        est_context_tokens_k = float(acc.get("est_context_tokens_k", 0.0) or 0.0)
        image_read_count = int(acc.get("image_read_count", 0) or 0)
        media_0_read_count = int(acc.get("media_0_read_count", 0) or 0)
        heavy_readonly_streak = int(acc.get("heavy_readonly_streak", 0) or 0)
        user_turn_count = int(acc.get("user_turn_count", 0) or 0)
        readonly_tool_calls = int(acc.get("readonly_tool_calls", 0) or 0)
        readonly_streak = int(acc.get("readonly_streak", 0) or 0)
        write_tool_calls = int(acc.get("write_tool_calls", 0) or 0)
        distinct_read_files_raw = acc.get("distinct_read_files")
        distinct_read_files_count = len(distinct_read_files_raw) if isinstance(distinct_read_files_raw, list) else 0
        active_model = str(acc.get("active_model", "") or "")
        large_source_read_hit = acc.get("large_source_read_hit")
        large_file_repeat_hit = acc.get("large_file_repeat_hit")
        planner_tool_turns = int(acc.get("planner_tool_turns", 0) or 0)
        single_tool_turns = int(acc.get("single_tool_turns", 0) or 0)
        cache_expiry_gaps_over_60s = int(acc.get("cache_expiry_gaps_over_60s", 0) or 0)
        cache_drop_events = int(acc.get("cache_drop_events", 0) or 0)
        cache_drop_fresh_tokens = int(acc.get("cache_drop_fresh_tokens", 0) or 0)
        idle_cache_expiry_events = int(acc.get("idle_cache_expiry_events", 0) or 0)
        idle_cache_expiry_fresh_tokens = int(acc.get("idle_cache_expiry_fresh_tokens", 0) or 0)
        last_api_context_tokens_k = float(acc.get("last_api_context_tokens_k", 0.0) or 0.0)
        model_switch_count = int(acc.get("model_switch_count", 0) or 0)

        if not checkpoint_reset and parsed_step_idx > 0:
            total_steps = max(total_steps, parsed_step_idx)

        single_tool_turn_ratio = round(single_tool_turns / planner_tool_turns, 2) if planner_tool_turns > 0 else 0.0

        budget_eval = classify_context_budget(
            total_steps,
            est_context_tokens_k,
            model_name=active_model,
            write_tool_calls=write_tool_calls,
            total_tool_calls=total_tool_calls,
        )
        status = budget_eval["status"]
        should_warn = budget_eval["should_warn"]
        should_block = budget_eval["should_block"]
        trigger = budget_eval["trigger"]
        eff_y_tok = budget_eval["yellow_tokens_k"]
        eff_r_tok = budget_eval["red_tokens_k"]
        eff_y_step = budget_eval["yellow_steps"]
        eff_r_step = budget_eval["red_steps"]
        window_tier = budget_eval["window_tier"]
        workload_mode = budget_eval["workload_mode"]
        mode_label = "重度编码" if workload_mode == "heavy_coding" else "常规问答"
        profile_tag = f"{window_tier}/{mode_label}"
        message = ""

        if status == "RED_CRITICAL":
            trigger_desc = (
                f"当前活跃上下文估算已达约 {est_context_tokens_k}k Tokens (>= {eff_r_tok}k 红线 | 档位 {profile_tag})"
                if trigger == "tokens"
                else f"当前活跃会话步数已达 {total_steps} 步 (>= {eff_r_step} 步兜底红线 | 档位 {profile_tag})"
            )
            message = (
                f"🔴 【AGY-OS 上下文红线强提醒 (SPEC-34)】{trigger_desc}！"
                f"（活跃上下文约 {est_context_tokens_k}k Tokens | 活跃 {total_steps} 步 / 兜底红线 {eff_r_step} 步）\n"
                "底层上下文已高水位膨胀，本红线不中断当前正常收尾或连续操作，但请勿开启无关长程新任务！\n"
                "👉 建议动作: 当前任务闭环并更新 STATE.md 后，立即执行 `/compact` 或向用户输出【换窗减负提醒】，基于 STATE.md 新开会话 0 成本接力！"
            )
        elif status == "YELLOW_WARNING":
            message = (
                f"⚠️ 【AGY-OS 上下文黄线预警 (SPEC-34)】当前活跃上下文估算约 {est_context_tokens_k}k Tokens"
                f"（黄线 {eff_y_tok}k | 档位 {profile_tag}），活跃 {total_steps} 步（兜底黄线 {eff_y_step} 步）！\n"
                "上下文注意力开始稀释，当前任务收尾后可执行原生 /compact 压缩上下文，或基于 STATE.md 换窗。"
            )

        return {
            "conversation_id": cid,
            "total_steps": total_steps,
            "total_tool_calls": total_tool_calls,
            "est_context_tokens_k": est_context_tokens_k,
            "checkpoint_reset": checkpoint_reset,
            "trigger": trigger,
            "image_read_count": image_read_count,
            "media_0_read_count": media_0_read_count,
            "heavy_model_consecutive_readonly_tools": heavy_readonly_streak,
            "user_turn_count": user_turn_count,
            "readonly_tool_calls": readonly_tool_calls,
            "readonly_streak": readonly_streak,
            "write_tool_calls": write_tool_calls,
            "distinct_read_files_count": distinct_read_files_count,
            "active_model": active_model,
            "large_source_read_hit": large_source_read_hit,
            "large_file_repeat_hit": large_file_repeat_hit,
            "single_tool_turn_ratio": single_tool_turn_ratio,
            "cache_expiry_gaps_over_60s": cache_expiry_gaps_over_60s,
            "cache_drop_events": cache_drop_events,
            "cache_drop_fresh_tokens": cache_drop_fresh_tokens,
            "idle_cache_expiry_events": idle_cache_expiry_events,
            "idle_cache_expiry_fresh_tokens": idle_cache_expiry_fresh_tokens,
            "last_api_context_tokens_k": last_api_context_tokens_k,
            "model_switch_count": model_switch_count,
            "budget_window_tier": window_tier,
            "budget_workload_mode": workload_mode,
            "status": status,
            "should_warn": should_warn,
            "should_block": should_block,
            "message": message,
            "_checkpoint_sig": checkpoint_sig,
            "_file_size": file_size,
        }


def _get_budget_warn_state_dir(state_dir: Optional[Path] = None) -> Path:
    """返回 SPEC-34 水位预警去重状态目录。"""
    if state_dir is not None:
        return Path(state_dir)
    return Path.home() / ".gemini" / "antigravity" / "runtime" / "budget_warn_state"


def _safe_conv_key(conv_id: str, transcript_path: Optional[Path]) -> str:
    """生成安全稳定的会话状态文件 key。"""
    clean_cid = (conv_id or "").strip()
    if clean_cid:
        sanitized = re.sub(r"[^A-Za-z0-9_.-]+", "_", clean_cid).strip("._")
        if sanitized:
            return sanitized[:120]
    if transcript_path is not None:
        norm = str(transcript_path).replace("\\", "/").lower().encode("utf-8", errors="ignore")
        return "tp_" + hashlib.sha1(norm).hexdigest()[:16]
    return "default"


def _compute_checkpoint_sig(raw_bytes: bytes) -> str:
    """计算轨迹中 CHECKPOINT 行数量与末尾字节偏移签名，用于感知压缩重置。"""
    if not raw_bytes:
        return "cp:0:0"
    cp_count = 0
    last_cp_end = 0
    offset = 0
    for line in raw_bytes.splitlines(keepends=True):
        offset += len(line)
        if b'"CHECKPOINT"' not in line:
            continue
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict) and obj.get("type") == "CHECKPOINT":
            cp_count += 1
            last_cp_end = offset
    return f"cp:{cp_count}:{last_cp_end}"


def _delta_has_checkpoint(delta_bytes: bytes) -> bool:
    """判断增量字节流中是否包含新的 CHECKPOINT 记录。"""
    if not delta_bytes or b'"CHECKPOINT"' not in delta_bytes:
        return False
    for line in delta_bytes.splitlines():
        if b'"CHECKPOINT"' not in line:
            continue
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict) and obj.get("type") == "CHECKPOINT":
            return True
    return False


def _load_budget_warn_state(state_file: Path) -> Dict[str, Any]:
    """安全读取单会话水位预警去重状态，异常时降级为空字典。"""
    try:
        if state_file.is_file():
            data = json.loads(state_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, ValueError, TypeError):
        return {}
    return {}


def _save_budget_warn_state(state_file: Path, data: Dict[str, Any]) -> None:
    """原子保存单会话水位预警去重状态，异常时静默降级以保证 Fail-Open。"""
    try:
        from .atomic_fs import atomic_write_json
        atomic_write_json(state_file, data, indent=None)
    except OSError as exc:
        logger.debug("保存水位预警状态失败 [%s]: %s", state_file, exc)


def _merge_and_save_budget_warn_state(
    state_file: Path,
    checkpoint_sig: str,
    *,
    warned_levels: Optional[List[str]] = None,
    warned_flags: Optional[List[str]] = None,
    updates: Optional[Dict[str, Any]] = None,
) -> None:
    """跨进程锁保护下合并并保存 budget_warn_state，同周期去重并集、新周期自动重置。"""
    from .file_lock import file_lock

    lock_path = state_file.with_suffix(".lock")
    with file_lock(lock_path, blocking=True, timeout=0.3) as acquired:
        if not acquired:
            logger.debug("跳过未持锁状态回写防并发覆写 [%s]", state_file)
            return
        latest = _load_budget_warn_state(state_file)
        same_cycle = str(latest.get("checkpoint_sig", "")) == str(checkpoint_sig)
        base_levels = list(latest.get("warned_levels") or []) if same_cycle else []
        base_flags = list(latest.get("warned_flags") or []) if same_cycle else []
        merged_levels = list(dict.fromkeys(base_levels + list(warned_levels or [])))
        merged_flags = list(dict.fromkeys(base_flags + list(warned_flags or [])))
        if updates:
            safe_updates = dict(updates)
            if same_cycle and isinstance(safe_updates.get("last_scan_offset"), int):
                prev_off = latest.get("last_scan_offset")
                if isinstance(prev_off, int) and safe_updates["last_scan_offset"] < prev_off:
                    safe_updates.pop("last_scan_offset", None)
                    safe_updates.pop("metrics", None)
            latest.update(safe_updates)
        latest["checkpoint_sig"] = checkpoint_sig
        latest["warned_levels"] = merged_levels
        latest["warned_flags"] = merged_flags
        _save_budget_warn_state(state_file, latest)


def handle_post_invocation(
    payload: Dict[str, Any],
    brain_dir: Optional[Path] = None,
    state_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    PostInvocation Hook 处理器 (SPEC-34 真预警注入):
    - 仅在模型调用结束后、跨过黄线/红线阈值（见 `context_budget.py` 动态矩阵，默认 150k/220k tokens 或 200/300 步）时，
      通过官方 injectSteps -> systemMessage 注入 1 次；
    - 注意：因客户端 Go 层 ScrubInternalFields 对 map<string, string> 会 panic，严禁在 systemMessage 中附带 metadata；
    - 增补 5 项低打断温和改道提醒（同周期各注 1 次，绝不硬拦）：
      1) 主线程单段直读图片 >=4 张或 media_0.png >=3 次；
      2) carbon-high / opus-*-high 连续 >=10 次纯只读工具；
      3) 无 StartLine/EndLine 整读 >800 行源码；
      4) 前缀缓存归零冷读 >=2 次；
      5) 长会话中途切模 >=3 次；
    - 同一压缩周期 (checkpoint_sig) 内去重不刷屏；红线已发且无待发软提醒时走 O(1) 增量短路。
    """
    empty_res: Dict[str, Any] = {"injectSteps": [], "terminationBehavior": ""}

    if is_subagent_environment():
        return empty_res

    conv_id = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
    transcript_path_str = payload.get("transcriptPath") or payload.get("transcript_path")
    raw_step = payload.get("stepIdx") if payload.get("stepIdx") is not None else payload.get("initialNumSteps")
    parsed_step_idx: Optional[int] = None
    if raw_step is not None:
        try:
            parsed_step_idx = int(raw_step)
        except (TypeError, ValueError):
            parsed_step_idx = None

    if not conv_id and not transcript_path_str and (parsed_step_idx is None or parsed_step_idx < YELLOW_STEP_THRESHOLD):
        return empty_res

    prober = SessionBudgetProber(brain_dir=brain_dir)
    t_path = prober._resolve_transcript_path(conv_id, transcript_path_str)

    effective_state_dir = _get_budget_warn_state_dir(state_dir)
    state_file = effective_state_dir / f"{_safe_conv_key(conv_id, t_path)}.json"
    saved = _load_budget_warn_state(state_file)
    state_version_ok = saved.get("state_version") == BUDGET_WARN_STATE_VERSION
    if state_version_ok:
        warned_levels = list(saved.get("warned_levels", [])) if isinstance(saved.get("warned_levels"), list) else []
        warned_flags = list(saved.get("warned_flags", [])) if isinstance(saved.get("warned_flags"), list) else []
    else:
        warned_levels = []
        warned_flags = []

    if t_path is not None and t_path.is_file():
        try:
            file_size = t_path.stat().st_size
            last_offset = saved.get("last_scan_offset", -1)
            if (
                state_version_ok
                and "RED_CRITICAL" in warned_levels
                and isinstance(last_offset, int)
                and 0 <= last_offset <= file_size
            ):
                if file_size == last_offset:
                    return empty_res
                with open(t_path, "rb") as f:
                    f.seek(last_offset)
                    delta = f.read()
                all_soft_warned = all(flag in warned_flags for flag in _ALL_SOFT_WARN_FLAGS)
                has_cp = _delta_has_checkpoint(delta)
                has_relevant_delta = has_cp or any(
                    marker in delta
                    for marker in (
                        b'"tool_calls"',
                        b'"input_tokens"',
                        b'"usage"',
                        b'"usageMetadata"',
                        b'"usage_metadata"',
                        b'"promptTokenCount"',
                        b'"prompt_tokens"',
                        b'"cache_creation_input_tokens"',
                        b"Model Selection",
                        b'"model"',
                        b'"USER_INPUT"',
                    )
                )
                if not has_cp and (all_soft_warned or not has_relevant_delta):
                    if all_soft_warned and b'"tool_calls"' not in delta:
                        _merge_and_save_budget_warn_state(
                            state_file,
                            str(saved.get("checkpoint_sig") or "no_file"),
                            warned_levels=warned_levels,
                            warned_flags=warned_flags,
                            updates={
                                "state_version": BUDGET_WARN_STATE_VERSION,
                                "last_scan_offset": file_size,
                            },
                        )
                    return empty_res
        except OSError as exc:
            logger.debug("PostInvocation 读取轨迹异常 [%s]: %s", t_path, exc)

    hook_policy = load_hook_policy(_resolve_payload_workspace(payload))
    z_enabled, z_line_limit, z_repeat_limit, _ = _resolve_z_axis_runtime_cfg(hook_policy)
    session_info = prober.probe_session(
        conv_id,
        step_idx=parsed_step_idx,
        transcript_path_override=transcript_path_str,
        state_dir=effective_state_dir,
        z_axis_policy=hook_policy,
    )
    checkpoint_sig = str(session_info.get("_checkpoint_sig", "no_file"))
    file_size = int(session_info.get("_file_size", 0) or 0)

    if checkpoint_sig != saved.get("checkpoint_sig"):
        warned_levels = []
        warned_flags = []
    status = session_info.get("status", "HEALTHY")

    sys_parts: List[str] = []
    state_dirty = (not state_version_ok) or (saved.get("checkpoint_sig") != checkpoint_sig)

    if status == "HEALTHY":
        if warned_levels:
            warned_levels = []
            state_dirty = True
    elif status == "YELLOW_WARNING":
        if "YELLOW_WARNING" not in warned_levels and "RED_CRITICAL" not in warned_levels:
            warned_levels = ["YELLOW_WARNING"]
            state_dirty = True
            sys_parts.append(session_info["message"])
    elif status == "RED_CRITICAL":
        if "RED_CRITICAL" not in warned_levels:
            warned_levels = ["YELLOW_WARNING", "RED_CRITICAL"]
            state_dirty = True
            sys_parts.append(session_info["message"])

    img_cnt = int(session_info.get("image_read_count", 0) or 0)
    m0_cnt = int(session_info.get("media_0_read_count", 0) or 0)
    if (img_cnt >= IMAGE_READ_WARN_THRESHOLD or m0_cnt >= MEDIA0_READ_WARN_THRESHOLD) and "image_read_warn" not in warned_flags:
        warned_flags.append("image_read_warn")
        state_dirty = True
        sys_parts.append(
            f"🖼️ 【AGY-OS 多模态节流提醒 (SPEC-34)】当前活跃段主线程已直读图片 {img_cnt} 张"
            f"（其中 `media_0.png` {m0_cnt} 次）。本提醒不中断当前任务，建议后续截图检查改用 Python/PIL 离线脚本或派发 "
            f"`invoke_subagent(..., Model=\"flash\")` 执行（主线程累计达 {IMAGE_READ_BLOCK_THRESHOLD} 张将触发看图熔断）。"
        )

    heavy_ro = int(session_info.get("heavy_model_consecutive_readonly_tools", 0) or 0)
    if heavy_ro >= HEAVY_MODEL_READONLY_WARN_THRESHOLD and "heavy_readonly_warn" not in warned_flags:
        warned_flags.append("heavy_readonly_warn")
        state_dirty = True
        act_model = session_info.get("active_model") or "heavy-high"
        sys_parts.append(
            f"⚡ 【AGY-OS 算力降档提醒 (SPEC-34)】检测到 `{act_model}` 已连续执行 {heavy_ro} 次纯只读工具。"
            "本提醒不中断当前推进，建议大范围检索/读代码改派 `research` (`Model=\"flash\"`) 子代理或暂时切低档思考等级，结论出再回切高档。"
        )

    large_hit = session_info.get("large_source_read_hit")
    if isinstance(large_hit, dict) and large_hit.get("path") and "large_source_read_warn" not in warned_flags:
        warned_flags.append("large_source_read_warn")
        state_dirty = True
        hit_name = os.path.basename(str(large_hit["path"]).replace("\\", "/")) or str(large_hit["path"])
        hit_lines = large_hit.get("lines", ">800")
        sys_parts.append(
            f"📏 【AGY-OS 源码精读提醒 (SPEC-34)】检测到对超 {LARGE_SOURCE_LINE_THRESHOLD} 行源码 `{hit_name}`（约 {hit_lines} 行）"
            "发起了无 `StartLine`/`EndLine` 整读。本提醒不中断执行，后续请先用 `git grep -n` 或 `agy.inspect_code_outlines` 定位行号再分段精读。"
        )

    repeat_hit = session_info.get("large_file_repeat_hit")
    if z_enabled and isinstance(repeat_hit, dict) and repeat_hit.get("path") and "large_file_repeat_warn" not in warned_flags:
        warned_flags.append("large_file_repeat_warn")
        state_dirty = True
        rep_name = os.path.basename(str(repeat_hit["path"]).replace("\\", "/")) or str(repeat_hit["path"])
        rep_line_limit = int(repeat_hit.get("threshold_lines", z_line_limit) or z_line_limit)
        rep_lines = repeat_hit.get("lines", f">{rep_line_limit}")
        rep_cnt = int(repeat_hit.get("count", z_repeat_limit) or z_repeat_limit)
        sys_parts.append(
            f"🌐 [Z-AXIS GATE] 检测到本活跃段对超 {rep_line_limit} 行大文件 `{rep_name}`（约 {rep_lines} 行）"
            f"已连续 `read_file` {rep_cnt} 次。本提醒不阻断执行，建议改用 "
            "`python -m tools.agy_web_mcp.pack_for_web --root . --paths <目标...> --desktop` 生成单包投递至 `桌面/外脑投递箱/` "
            "交网页外脑出 `code_patch`，再由本窗口切片轻审落盘。"
        )

    cache_drops = int(session_info.get("cache_drop_events", 0) or 0)
    cache_drop_fresh = int(session_info.get("cache_drop_fresh_tokens", 0) or 0)
    if cache_drops >= CACHE_DROP_WARN_COUNT and "cache_drop_warn" not in warned_flags:
        warned_flags.append("cache_drop_warn")
        state_dirty = True
        fresh_k = round(cache_drop_fresh / 1000.0, 1)
        sys_parts.append(
            f"🧯 【AGY-OS 缓存断崖预警 (SPEC-34)】本活跃段热窗内已检测到 {cache_drops} 次前缀缓存异常击穿冷读"
            f"（累计全价重算约 {fresh_k}k fresh_tokens）。本提醒不中断执行，请勿中途切模或改动前置规则，建议尽快收尾并新开窗口缩小爆炸半径。"
        )

    idle_expiries = int(session_info.get("idle_cache_expiry_events", 0) or 0)
    idle_expiry_fresh = int(session_info.get("idle_cache_expiry_fresh_tokens", 0) or 0)
    if idle_expiries >= IDLE_CACHE_EXPIRY_WARN_COUNT and "idle_cache_expiry_warn" not in warned_flags:
        warned_flags.append("idle_cache_expiry_warn")
        state_dirty = True
        idle_k = round(idle_expiry_fresh / 1000.0, 1)
        sys_parts.append(
            f"⏳ 【AGY-OS 缓存超时冷重启提醒 (SPEC-34)】检测到会话挂起超 {int(CACHE_TTL_SECONDS)}s 致前缀缓存自然过期，"
            f"高水位全价重热约 {idle_k}k fresh_tokens。本提醒不中断执行，若后续仍有长程任务，建议整理 STATE.md 后新开轻窗继续。"
        )

    m_switches = int(session_info.get("model_switch_count", 0) or 0)
    est_k = float(session_info.get("est_context_tokens_k", 0.0) or 0.0)
    total_steps = int(session_info.get("total_steps", 0) or 0)
    if (
        m_switches >= MODEL_SWITCH_WARN_THRESHOLD
        and (est_k >= MODEL_SWITCH_MIN_CONTEXT_K or total_steps >= MODEL_SWITCH_MIN_STEPS)
        and "model_switch_warn" not in warned_flags
    ):
        warned_flags.append("model_switch_warn")
        state_dirty = True
        sys_parts.append(
            f"🔀 【AGY-OS 长窗切模预警 (SPEC-34)】检测到当前长会话（{est_k}k Tokens / {total_steps} 步）中途已切换模型/档位 {m_switches} 次，"
            "易击穿前缀缓存导致全量冷读扣额。本提醒不中断执行，后续如需更换模型档位建议直接新开窗口接力。"
        )

    user_turns = int(session_info.get("user_turn_count", 0) or 0)
    ro_calls = int(session_info.get("readonly_tool_calls", 0) or 0)
    ro_streak = int(session_info.get("readonly_streak", 0) or 0)
    wr_calls = int(session_info.get("write_tool_calls", 0) or 0)
    distinct_files = int(session_info.get("distinct_read_files_count", 0) or 0)
    mid_session_expanded = (
        user_turns >= 2
        and ro_calls >= MID_SESSION_OFFLOAD_MIN_READONLY
        and distinct_files >= MID_SESSION_OFFLOAD_MIN_DISTINCT_FILES
        and wr_calls <= MID_SESSION_OFFLOAD_MAX_WRITES
    )
    first_turn_deep_ro = (
        wr_calls == 0
        and ro_streak >= MID_SESSION_OFFLOAD_ZERO_WRITE_STREAK
        and distinct_files >= MID_SESSION_OFFLOAD_ZERO_WRITE_DISTINCT_FILES
    )
    if (mid_session_expanded or first_turn_deep_ro) and "web_offload_mid_session_warn" not in warned_flags:
        warned_flags.append("web_offload_mid_session_warn")
        state_dirty = True
        sys_parts.append(
            f"🌐 【AGY-OS 中途外脑分流提醒 (SPEC-39)】检测到当前活跃段已累计执行 {ro_calls} 次只读探索、"
            f"跨 {distinct_files} 个文件查证且写操作仅 {wr_calls} 次，任务已演变为高读低写跨文件排查。"
            "本提醒不中断当前推进，建议将后续全盘会诊或补丁起草卸载至 Gemini 网页外脑（`agy-web-mcp`）省本地额度，"
            "传回后在本窗口说 **“接外脑球”** 轻量审查落盘验绿。"
        )

    if state_dirty:
        _merge_and_save_budget_warn_state(
            state_file,
            checkpoint_sig,
            warned_levels=warned_levels,
            warned_flags=warned_flags,
            updates={
                "state_version": BUDGET_WARN_STATE_VERSION,
                "last_scan_offset": file_size,
            },
        )

    if not sys_parts:
        return empty_res

    sys_text = "\n\n".join(sys_parts) + "\n\n（请在本轮回复的开头或末尾简明向用户转述上述预警，避免用户错过额度/缓存/换窗提醒。）"
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": sys_text,
                }
            }
        ],
        "terminationBehavior": "",
    }


def is_closing_operation(tool_name: str, args: Dict[str, Any]) -> bool:
    """
    检查是否属于收尾或只读豁免操作:
    - 只读探索工具 (_READONLY_TOOL_NAMES，子代理 transcript 日志防偷看除外);
    - 更新或修改 STATE.md / SESSION_HISTORY.md / CHANGELOG.md;
    - 运行 gatekeeper 系列、安全测试或无拼接重定向的只读定位命令;
    - git commit / git add / git push / git status / git diff / git log / git show / git restore --staged / gh run / gh pr 等命令.
    """
    tool_l = str(tool_name or "").strip().lower()
    if tool_l in _READONLY_TOOL_NAMES:
        target_path = _extract_tool_path(args).replace("\\", "/").lower()
        if ".system_generated/logs/transcript" in target_path or (
            "brain/" in target_path and "transcript.jsonl" in target_path
        ):
            return False
        return True

    cmd = str(args.get("CommandLine", "") or "").strip().lower()
    path = str(args.get("Path", "") or args.get("AbsolutePath", "") or "").replace("\\", "/").lower()

    if tool_name in ("edit_file", "write_file"):
        if any(path.endswith(f) for f in ("state.md", "session_history.md", "changelog.md")):
            return True

    if tool_name == "run_command":
        if any(cmd.startswith(p) for p in (
            "python -m agy_builder.gatekeeper",
            "python scripts/",
            'python "scripts/',
            "python scratch/",
            'python "scratch/',
            "git commit", "git add", "git push", "git status", "git diff",
            "git log", "git show", "git restore --staged",
            "git grep", "git ls-files",
            "gh run", "gh pr",
            "pytest"
        )):
            return True
        # 仅在无重定向与无多命令拼接时放行额外只读/测试命令，防绕过写文件
        if not any(tok in cmd for tok in (">", ";", "|", "&&", "||", "\n", "`", "$(")):
            if any(cmd == p or cmd.startswith(p + " ") for p in (
                "python -m pytest", "python -m unittest", "git branch", "git rev-parse", "dir", "ls"
            )):
                return True

    return False


def _normalize_tool_sig(tool_name: str, args: Any) -> str:
    """将工具名与参数序列化为确定性签名，用于连续相同调用死循环检测。"""
    norm_args = args if isinstance(args, dict) else {}
    return json.dumps(
        {"name": str(tool_name), "args": norm_args},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def detect_runtime_loop(
    transcript_path: Optional[Path],
    current_tool_name: str,
    current_args: Dict[str, Any],
    max_identical_calls: int = 4,
    max_consecutive_errors: int = 4,
) -> Dict[str, Any]:
    """
    SPEC-34 运行时真死循环熔断器:
    仅扫描当前用户轮次（最后一个 USER_INPUT 或 CHECKPOINT 之后）：
    1. 连续 max_identical_calls 次完全相同工具调用（默认第 4 次拦截）；
    2. 连续 max_consecutive_errors 次工具执行报错（默认连续 4 次报错后拦截）。
    """
    if transcript_path is None:
        return {"should_block": False, "reason": "", "loop_type": ""}
    tp = Path(transcript_path)
    if not tp.exists():
        return {"should_block": False, "reason": "", "loop_type": ""}

    try:
        file_size = tp.stat().st_size
        window_size = 65536
        read_start = max(0, file_size - window_size)
        with open(tp, "rb") as f:
            f.seek(read_start)
            chunk = f.read()
        if read_start > 0 and b"\n" in chunk:
            chunk = chunk.split(b"\n", 1)[1]
        lines = chunk.splitlines()
        last_turn_idx = -1
        for idx in range(len(lines) - 1, -1, -1):
            line = lines[idx]
            if b'"USER_INPUT"' not in line and b'"CHECKPOINT"' not in line:
                continue
            try:
                obj = json.loads(line)
            except (ValueError, TypeError):
                continue
            if isinstance(obj, dict) and obj.get("type") in ("USER_INPUT", "CHECKPOINT"):
                last_turn_idx = idx
                break
        turn_lines = lines[last_turn_idx + 1:] if last_turn_idx >= 0 else lines
    except OSError as exc:
        logger.debug("detect_runtime_loop 读取轨迹失败 [%s]: %s", transcript_path, exc)
        return {"should_block": False, "reason": "", "loop_type": ""}
    call_sigs: List[str] = []
    consecutive_errors = 0

    for raw_line in turn_lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            entry = json.loads(stripped)
        except (ValueError, TypeError):
            continue
        if not isinstance(entry, dict):
            continue

        tcs = entry.get("tool_calls")
        if isinstance(tcs, list):
            for tc in tcs:
                if not isinstance(tc, dict):
                    continue
                tc_name = tc.get("name") or tc.get("tool_name") or ""
                if tc_name:
                    if tc_name == current_tool_name:
                        tc_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                        call_sigs.append(_normalize_tool_sig(tc_name, tc_args))
                    else:
                        call_sigs.append(f"__other__:{tc_name}")

        etype = entry.get("type", "")
        if etype not in ("USER_INPUT", "PLANNER_RESPONSE", "SYSTEM_MESSAGE", "CHECKPOINT"):
            status = str(entry.get("status", "") or "").upper()
            content = entry.get("content")
            is_err = (
                status == "ERROR"
                or bool(entry.get("error"))
                or entry.get("is_error") is True
                or (isinstance(content, str) and bool(_CMD_EXIT_ERR_RE.search(content)))
            )
            if is_err:
                consecutive_errors += 1
            else:
                consecutive_errors = 0

    cur_sig = _normalize_tool_sig(current_tool_name, current_args)
    needed_prev = max(1, max_identical_calls - 1)
    if len(call_sigs) >= needed_prev and all(sig == cur_sig for sig in call_sigs[-needed_prev:]):
        return {
            "should_block": True,
            "loop_type": "identical_tool_loop",
            "reason": (
                f"🛑 【AGY-OS 运行时死循环熔断 (SPEC-34)】检测到同一用户轮次内即将连续第 {max_identical_calls} 次"
                f"执行完全相同的工具调用 (`{current_tool_name}`)！已物理阻断，请停止原地重试、排查根因或换策略；"
                "只读查看（read_file/view_file）与收尾操作（STATE.md/git/gatekeeper）仍豁免放行。"
            ),
        }

    if consecutive_errors >= max_consecutive_errors:
        return {
            "should_block": True,
            "loop_type": "consecutive_errors_loop",
            "reason": (
                f"🛑 【AGY-OS 运行时死循环熔断 (SPEC-34)】检测到同一用户轮次内已连续 {consecutive_errors} 次"
                f"工具执行报错 (>= {max_consecutive_errors} 次熔断阈值)！已物理阻断继续盲目重试，"
                "请先用 read_file/view_file 定位根因或向用户反馈；收尾与只读操作仍豁免放行。"
            ),
        }

    return {"should_block": False, "reason": "", "loop_type": ""}


def is_subagent_environment() -> bool:
    """检查当前是否处于独立子代理沙箱环境中"""
    return os.environ.get("AGY_SUBAGENT_ACTIVE", "").strip() in ("1", "true", "TRUE")


_GITHUB_CLONE_CMD_RE = re.compile(
    r"(?:^|[;&|\n])\s*(?:sudo\s+)?(?:git\s+clone|gh\s+repo\s+clone)\b",
    re.IGNORECASE,
)
_INLINE_PYTHON_CMD_RE = re.compile(
    r"(?:^|[;&|\n])\s*(?:python3?|py(?:\s+-\d+)?)\s+-c\b",
    re.IGNORECASE,
)


def _is_pure_readonly_git_search(cmd: str) -> bool:
    """判断是否为无拼接/管道/重定向/命令替换的纯只读 git 检索命令，避免参数字面量误触危险黑名单。"""
    cmd_lower = cmd.strip().lower()
    if not cmd_lower:
        return False
    if any(tok in cmd_lower for tok in (";", "|", "&", ">", "`", "$(", "\n")):
        return False
    return any(
        cmd_lower == prefix or cmd_lower.startswith(prefix + " ")
        for prefix in ("git grep", "git log", "git show")
    )


def is_github_broad_retrieval(cmd: str) -> bool:
    """识别是否为 GitHub 宽泛克隆与抓取命令（仅匹配命令动作位置，避免误伤提交说明等字面量）"""
    return bool(_GITHUB_CLONE_CMD_RE.search(cmd.strip()))


def is_complex_inline_script(cmd: str, max_len: int = 800) -> bool:
    """
    识别是否为主线程手搓的超长巨型内联脚本 (SPEC-18 对标 ConfirmRisky):
    - 常规 < 800 字符的诊断、JSON读取、路径探测脚本（即便包含 import / open / for / ;）全部放行，彻底消除 403 误杀；
    - 仅当实际执行内联 python -c 且整条命令 >= max_len (默认 800) 字符时拦截，避免长 commit message 误触发。
    """
    cmd_strip = cmd.strip()
    if _INLINE_PYTHON_CMD_RE.search(cmd_strip) and len(cmd_strip) >= max_len:
        return True
    return False


def _is_inside_git_repo(start_dir: Path) -> bool:
    """检查指定目录或其祖先目录是否位于 Git 仓库内。"""
    try:
        cur = start_dir.resolve()
    except OSError:
        return False
    for candidate in (cur, *cur.parents):
        if (candidate / ".git").exists():
            return True
    return False


def _is_unsafe_ps_web_request(cmd: str, *, platform_name: Optional[str] = None) -> bool:
    """
    检测 Windows PowerShell 5.1 复合/管道/子表达式中缺少 -UseBasicParsing 或 -TimeoutSec 的裸 Invoke-WebRequest/iwr。
    先剔除引号字面量并跳过只读检索/git/python/pytest 前缀，防止误伤 commit 文本或代码字符串。
    """
    eff_platform = platform_name or os.name
    if eff_platform != "nt":
        return False
    cmd_strip = cmd.strip()
    if not cmd_strip or _is_pure_readonly_git_search(cmd_strip):
        return False
    cmd_lower = cmd_strip.lower()
    if any(
        cmd_lower.startswith(prefix)
        for prefix in ("git ", "python ", "python3 ", "pytest ", "rg ", "select-string ", "echo ", "write-host ", "write-output ")
    ):
        return False
    # 剔除成对引号内容，仅检测真实执行的命令词
    unquoted = re.sub(r'"[^"]*"|\'[^\']*\'', ' ', cmd_strip)
    if not re.search(r'(?:^|[\s;(&{|])(?:invoke-webrequest|iwr)\b', unquoted, re.I):
        return False
    has_basic = bool(re.search(r'(?:^|\s)-usebasicparsing\b', unquoted, re.I))
    has_timeout = bool(re.search(r'(?:^|\s)-timeoutsec\b', unquoted, re.I))
    return not (has_basic and has_timeout)


def check_command_interactive_overwrite(
    cmd: str,
    *,
    platform_name: Optional[str] = None,
    cwd: Optional[Path] = None,
) -> Optional[str]:
    """
    检查并在命令缺失静默确认/防卡死参数时返回补全后的改写命令 (SPEC-35 Overwrite)
    仅对行首单条简单命令补全参数，严禁匹配含管道/分号/子表达式的复合命令，防止误伤 echo 或脚本字符串。
    """
    cmd_strip = cmd.strip()
    cmd_lower = cmd_strip.lower()
    eff_platform = platform_name or os.name

    # 0. Windows PS 5.1 网络探测防卡死: 单条 Invoke-WebRequest/iwr/Invoke-RestMethod/irm 静默补参（允许带引号 URL，禁止复合/管道/子表达式）
    if eff_platform == "nt" and not any(
        sep in cmd_strip for sep in (";", "|", "&&", "||", "\n", "`", "(", ")", "{", "}", ">", "<")
    ):
        if re.match(r'^(?:invoke-webrequest|iwr)\s+', cmd_lower):
            missing_flags: List[str] = []
            if not re.search(r'(?:^|\s)-usebasicparsing\b', cmd_lower):
                missing_flags.append("-UseBasicParsing")
            if not re.search(r'(?:^|\s)-timeoutsec\b', cmd_lower):
                missing_flags.append("-TimeoutSec 10")
            if missing_flags:
                return f"{cmd_strip} {' '.join(missing_flags)}"
            return None
        if re.match(r'^(?:invoke-restmethod|irm)\s+', cmd_lower):
            if not re.search(r'(?:^|\s)-timeoutsec\b', cmd_lower):
                return f"{cmd_strip} -TimeoutSec 10"
            return None

    if any(sep in cmd_strip for sep in (";", "|", "&&", "||", "\n", "'", '"', "`")):
        return None

    # 1. apt / apt-get install
    if re.match(r'^(?:sudo\s+)?(apt|apt-get)\s+install\b', cmd_lower):
        if not re.search(r'\s(-y|--yes|--assume-yes)\b', cmd_lower):
            return f"{cmd_strip} -y"

    # 2. npm init
    if re.match(r'^(?:sudo\s+)?npm\s+init\b', cmd_lower):
        if not re.search(r'\s(-y|--yes|-f|--force)\b', cmd_lower):
            return f"{cmd_strip} -y"

    # 3. choco install
    if re.match(r'^(?:sudo\s+)?choco\s+install\b', cmd_lower):
        if not re.search(r'\s(-y|--yes)\b', cmd_lower):
            return f"{cmd_strip} -y"

    # 4. yum install
    if re.match(r'^(?:sudo\s+)?yum\s+install\b', cmd_lower):
        if not re.search(r'\s(-y|--assumeyes)\b', cmd_lower):
            return f"{cmd_strip} -y"

    # 5. Windows Fast-IO: python3 ➔ python (避免微软商店空壳退出码 9009；POSIX 下绝不误改)
    if eff_platform == "nt" and re.match(r'^python3\s+', cmd_strip, re.I):
        return re.sub(r'^python3\b', 'python', cmd_strip, count=1, flags=re.I)

    # 6. Windows Fast-IO: grep -rn / -rln ➔ git grep -n / -l (仅 Windows 且处于 Git 仓库内才改写)
    if eff_platform == "nt" and _is_inside_git_repo(cwd or Path.cwd()):
        if re.match(r'^grep\s+-(?:rn|nr)\s+', cmd_strip):
            return re.sub(r'^grep\s+-(?:rn|nr)\b', 'git grep -n', cmd_strip, count=1)
        if re.match(r'^grep\s+-(?:rln|lrn|rl|lr)\s+', cmd_strip):
            return re.sub(r'^grep\s+-(?:rln|lrn|rl|lr)\b', 'git grep -l', cmd_strip, count=1)

    return None



from ._legacy_hooks import ConsecutiveMistakeBreaker, handle_pre_invocation


def handle_harness_pre_invocation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """SPEC-39: 按需拓扑判别 PreInvocation 处理器（默认静默、仅首步评估、非强制提示）。"""
    from .harness_router import build_pre_invocation_response

    return build_pre_invocation_response(payload)


def handle_model_switch_pre_invocation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """SPEC-40: 选模严重失配强提醒 PreInvocation 处理器（不打断执行）。"""
    from .model_calibration_gate import build_model_switch_pre_invocation

    return build_model_switch_pre_invocation(payload)


def handle_smart_pre_invocation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """SPEC-39 + SPEC-40 + 记忆三档路由 首步轻量协同 PreInvocation 处理器（绝不硬停机）。"""
    model_res = handle_model_switch_pre_invocation(payload)
    harness_res = handle_harness_pre_invocation(payload)
    steps: List[Dict[str, Any]] = []
    if isinstance(model_res, dict):
        m_steps = model_res.get("injectSteps")
        if isinstance(m_steps, list):
            steps.extend(m_steps)
    if isinstance(harness_res, dict):
        h_steps = harness_res.get("injectSteps")
        if isinstance(h_steps, list):
            steps.extend(h_steps)

    # 仅首轮调用按用户输入触发冷库召回或纯对话末轮接力
    try:
        inv_num = int(payload.get("invocationNum") or 0)
    except (TypeError, ValueError):
        inv_num = 0
    last_input = str(payload.get("lastUserInput") or "").strip()
    ws_paths = payload.get("workspacePaths") or ([payload["workspacePath"]] if payload.get("workspacePath") else [])
    if inv_num == 1 and last_input and ws_paths:
        try:
            from .session_memory import (
                MEMORY_MODE_DEEP_COLD_RECALL,
                MEMORY_MODE_TAIL_ONLY,
                SessionMemoryManager,
                resolve_memory_read_mode,
            )
            ws_p = Path(ws_paths[0]).resolve()
            if (ws_p / ".agents" / "memory").is_dir():
                mgr = SessionMemoryManager(ws_p)
                ho = mgr.load_latest_handover().get("handover", {})
                mode = resolve_memory_read_mode(ho, user_input=last_input)
                if mode == MEMORY_MODE_DEEP_COLD_RECALL:
                    cold_msg = mgr.recall_cold_memory_for_prompt(last_input, max_chars=400)
                    if cold_msg:
                        steps.append({"systemMessage": {"systemMessage": cold_msg}})
                elif mode == MEMORY_MODE_TAIL_ONLY:
                    anc = ho.get("in_flight_anchors") or {}
                    ift = anc.get("in_flight_task")
                    if isinstance(ift, dict) and ift.get("summary"):
                        steps.append({"systemMessage": {"systemMessage": f"📝 [在途任务接力] {ift['summary']}"}})
                    else:
                        tail = anc.get("last_assistant_tail", "")
                        if tail:
                            steps.append({"systemMessage": {"systemMessage": f"💬 [上轮答复接力] {tail}"}})
        except Exception as mem_err:
            logger.debug("PreInvocation 记忆路由异常: %s", mem_err)
        try:
            from .embedded_manager import check_manage_py_drift_fast
            drift_notice = check_manage_py_drift_fast(Path(ws_paths[0]).resolve())
            if drift_notice:
                steps.append({"systemMessage": {"systemMessage": drift_notice}})
        except Exception as drift_err:
            logger.debug("PreInvocation 模板漂移探针异常: %s", drift_err)

    return {"injectSteps": steps} if steps else {}


# handle_pre_invocation is re-exported from ._legacy_hooks above


def is_protected_hook_runtime_path(raw_path: str) -> bool:
    """判断目标路径是否指向线上运行态 Hook 配置或垫片，防止绕过活体门禁自改护栏。"""
    if not raw_path or not isinstance(raw_path, str):
        return False
    raw_clean = raw_path.strip()
    if not raw_clean:
        return False

    protected_targets: List[str] = []
    try:
        cfg_dir = (Path.home() / ".gemini" / "config").resolve()
        protected_targets = [
            (cfg_dir / "hooks.json").as_posix().lower(),
            (cfg_dir / "hooks" / "agy_hook_shim.py").as_posix().lower(),
        ]
    except OSError as err:
        logger.debug("解析默认 Hook 保护路径异常: %s", err)

    candidates = [raw_clean.replace("\\", "/").lower()]
    try:
        expanded = Path(raw_clean).expanduser()
        if expanded.is_absolute():
            candidates.append(expanded.resolve().as_posix().lower())
        else:
            candidates.append((Path.cwd() / expanded).resolve().as_posix().lower())
    except OSError as err:
        logger.debug("规范化待检路径异常 [%s]: %s", raw_clean, err)

    for cand in candidates:
        if cand in protected_targets:
            return True
        if cand.endswith("/.gemini/config/hooks.json") or cand.endswith("/.gemini/config/hooks/agy_hook_shim.py"):
            return True
    return False


_MOTHERSHIP_DIR_NAMES = ("项目构建器", "agy-core", "AGY-OS")
_CONTROLLED_SUBSTRATE_CLI_RE = re.compile(
    r"^(?:python(?:3)?\s+-m\s+agy_builder\.gatekeeper|agy-gatekeeper)\s+"
    r"(?:hook-release|hook-install|hook-status|sync-template|sync-blank-template)\b"
)
_CONTROLLED_BRIDGE_CLI_RE = re.compile(
    r"^(?:&\s+)?(?:[\"']?[^\s\"']*python(?:3(?:\.\d+)?)?(?:\.exe)?[\"']?|py(?:\s+-3(?:\.\d+)?)?)\s+(?:-[uBEs]\s+)*"
    r"[\"']?[^\s\"']*(?:desktop[/\\]agy-os[/\\]main\.py|\.gemini[/\\]config[/\\]skills[/\\]agy-os[/\\]scripts[/\\]agy_bridge\.py)[\"']?\s+"
    r"(?:emit|dashboard|spawn|scan|bus|feedback|overview|poll|contracts|list-feedback|sentinel|watch|tokens|token-meter)\b",
    re.IGNORECASE,
)
_SUBSTRATE_CMD_MUTATION_TOKENS = (
    ">", "tee ", "sed -i", "mv ", "cp ", "rm ", "del ",
    "set-content", "out-file", "add-content", "move-item", "copy-item", "remove-item",
    ".write_text(", ".write_bytes(", "shutil.",
)


def _get_mothership_roots() -> List[Path]:
    desktop = Path.home() / "Desktop"
    raw_roots: List[Path] = [desktop / name for name in _MOTHERSHIP_DIR_NAMES]
    extra = os.environ.get("AGY_MOTHERSHIP_DIRS", "")
    for seg in extra.split(os.pathsep):
        if seg.strip():
            raw_roots.append(Path(seg.strip()).expanduser())
    roots: List[Path] = []
    for r in raw_roots:
        roots.append(r)
        try:
            res = r.resolve()
            if res != r:
                roots.append(res)
        except OSError as exc:
            logger.debug("归一化母港路径失败 [%s]: %s", r, exc)
    return roots


def _get_protected_substrate_roots() -> List[Path]:
    roots = _get_mothership_roots()
    cfg = Path.home() / ".gemini" / "config"
    roots.append(cfg)
    try:
        res = cfg.resolve()
        if res != cfg:
            roots.append(res)
    except OSError as exc:
        logger.debug("归一化全局配置路径失败 [%s]: %s", cfg, exc)
    return roots


def _path_is_under(target: Path, root: Path) -> bool:
    t = os.path.normpath(str(target)).replace("\\", "/").lower().rstrip("/")
    r = os.path.normpath(str(root)).replace("\\", "/").lower().rstrip("/")
    return t == r or t.startswith(r + "/")


def is_mothership_workspace(payload: Dict[str, Any]) -> bool:
    raw_ws = (
        payload.get("workspacePath")
        or payload.get("workspace_path")
        or payload.get("workspaceRoot")
        or payload.get("cwd")
        or os.environ.get("AGY_WORKSPACE_DIR")
    )
    candidates: List[Path] = []
    try:
        base = Path(str(raw_ws)).expanduser() if raw_ws else Path.cwd()
        candidates.append(base)
        candidates.append(base.resolve())
    except OSError:
        return False
    roots = _get_mothership_roots()
    return any(_path_is_under(c, r) for c in candidates for r in roots)


def is_protected_substrate_path(raw_path: str) -> bool:
    if not raw_path or not isinstance(raw_path, str) or not raw_path.strip():
        return False
    candidates: List[Path] = []
    try:
        p = Path(raw_path.strip()).expanduser()
        abs_p = p if p.is_absolute() else (Path.cwd() / p)
        candidates.append(abs_p)
        candidates.append(abs_p.resolve())
    except OSError:
        return False
    roots = _get_protected_substrate_roots()
    return any(_path_is_under(c, r) for c in candidates for r in roots)


def _strip_quoted_segments(cmd: str) -> Optional[str]:
    """剥离单/双引号内的字面文本以检测引号外链式符/重定向符；引号未闭合或双引号内含命令替换返回 None。"""
    out: List[str] = []
    quote: Optional[str] = None
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if quote is None:
            if ch in ("'", '"'):
                quote = ch
                out.append(" ")
            else:
                out.append(ch)
        else:
            if quote == '"' and ch == "\\" and i + 1 < n and cmd[i + 1] == '"':
                return None
            if quote == '"' and (ch == "`" or (ch == "$" and i + 1 < n and cmd[i + 1] == "(")):
                return None
            if ch == quote:
                quote = None
        i += 1
    if quote is not None:
        return None
    return "".join(out)


def _is_controlled_substrate_cli(cmd: str) -> bool:
    s = cmd.strip()
    unquoted = _strip_quoted_segments(s)
    if unquoted is None:
        return False
    check_unq = re.sub(r"^\s*&\s+", "", unquoted)
    if any(op in check_unq for op in (";", "&", "|", ">", "<", "`", "\n", "\r")) or "$(" in check_unq:
        return False
    return bool(_CONTROLLED_SUBSTRATE_CLI_RE.match(s) or _CONTROLLED_BRIDGE_CLI_RE.match(s))


_DANGEROUS_VARIANT_RES = (
    (re.compile(r"rm\s+-[a-z]*r[a-z]*f\s+(/|\*)(?:\s|$)"), "rm -rf /|*"),
    (re.compile(r"git\s+push\s+(?:--force|-f)\b.*\b(?:main|master)\b"), "git push --force main/master"),
)

_HOOK_CMD_MUTATION_TOKENS = (
    ">", "tee ", "sed -i", "python", "mv ", "cp ", "rm ", "del ",
    "set-content", "out-file", "add-content", "move-item", "copy-item", "remove-item",
)


def _is_dangerous_command(cmd: str) -> Optional[str]:
    """归一化空白后匹配物理危险指令黑名单及常见变体。"""
    if not cmd:
        return None
    norm = re.sub(r"\s+", " ", cmd.strip().lower())
    for pattern in DANGEROUS_PATTERNS:
        if pattern.lower() in norm:
            return pattern
    for regex, label in _DANGEROUS_VARIANT_RES:
        if regex.search(norm):
            return label
    return None


def handle_pre_tool_use(payload: Dict[str, Any], brain_dir: Optional[Path] = None) -> Dict[str, Any]:
    """
    PreToolUse Hook 处理器:
    针对工具调用实施分级风险门禁。高危破坏性指令、宽泛外部克隆及 >=800 字符巨型内联脚本返回 decision: "deny"，
    常规读写、测试与轻量诊断脚本 (<800 字符) 100% 零打断自动放行。
    """
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    name = str(tool_call.get("name") or payload.get("toolName") or "")
    raw_args = tool_call.get("args") if tool_call.get("args") is not None else payload.get("toolArgs")
    args = raw_args if isinstance(raw_args, dict) else {}
    cmd = str(args.get("CommandLine") or "").strip()
    cmd_lower = cmd.lower()

    # 1. 物理危险指令硬拦截（纯只读 git grep/log/show 检索字面关键词豁免，防安全审计检索误杀）
    if not (name == "run_command" and _is_pure_readonly_git_search(cmd)):
        matched_danger = _is_dangerous_command(cmd)
        if matched_danger:
            return {
                "decision": "deny",
                "reason": f"🛑 [安全拦截] 检测到破坏性危险指令: '{matched_danger}'，已由安全护栏强制阻止执行！"
            }

    # 1.5 物理护栏自改拦截：禁止绕过活体门禁直接编辑线上运行态 Hook 配置或垫片（含子代理）
    if name in (
        "edit_file",
        "write_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
    ):
        for p_key in ("Path", "TargetFile", "AbsolutePath", "file_path", "path"):
            p_val = args.get(p_key)
            if isinstance(p_val, str) and is_protected_hook_runtime_path(p_val):
                return {
                    "decision": "deny",
                    "reason": (
                        f"🛑 【AGY-OS 护栏自改物理阻断】严禁直接编辑线上运行态 Hook 配置或垫片 ({p_val})！\n"
                        "请修改仓库源码后通过 `python -m agy_builder.gatekeeper hook-release` 与 "
                        "`python -m agy_builder.gatekeeper hook-install`（先验活体门禁）受控发布。"
                    ),
                }
    if name == "run_command" and cmd and not _is_pure_readonly_git_search(cmd):
        cmd_posix = cmd.replace("\\", "/").lower()
        if (
            (".gemini/config/hooks.json" in cmd_posix or ".gemini/config/hooks/agy_hook_shim.py" in cmd_posix)
            and any(tok in cmd_lower for tok in _HOOK_CMD_MUTATION_TOKENS)
        ):
            return {
                "decision": "deny",
                "reason": (
                    "🛑 【AGY-OS 护栏自改物理阻断】严禁通过命令直接改写线上运行态 Hook 配置或垫片！\n"
                    "请修改仓库源码后通过 `python -m agy_builder.gatekeeper hook-release` 与 "
                    "`python -m agy_builder.gatekeeper hook-install`（先验活体门禁）受控发布。"
                ),
            }

    # 1.6 底座写权硬隔离：非母港工作区（含子代理）严禁越权改写 agy-core / AGY-OS / 项目构建器 / ~/.gemini/config
    if not is_mothership_workspace(payload):
        if name in ("edit_file", "write_file", "write_to_file", "replace_file_content", "multi_replace_file_content"):
            for p_key in ("Path", "TargetFile", "AbsolutePath", "file_path", "path"):
                p_val = args.get(p_key)
                if isinstance(p_val, str) and is_protected_substrate_path(p_val):
                    return {
                        "decision": "deny",
                        "reason": (
                            f"🛑 【AGY-OS 写权硬隔离】当前非母港工作区，严禁越权修改系统底座路径 ({p_val})！\n"
                            "请切回母港（项目构建器/agy-core/AGY-OS）开发或通过 AGY-Bus 投递工单。"
                        ),
                    }
        if name == "run_command" and cmd and not _is_pure_readonly_git_search(cmd) and not _is_controlled_substrate_cli(cmd):
            cmd_posix = cmd.replace("\\", "/").lower()
            substrate_hints = ("desktop/agy-core", "desktop/agy-os", "desktop/项目构建器", ".gemini/config")
            if any(h in cmd_posix for h in substrate_hints) and any(tok in cmd_lower for tok in _SUBSTRATE_CMD_MUTATION_TOKENS):
                return {
                    "decision": "deny",
                    "reason": (
                        "🛑 【AGY-OS 写权硬隔离】非母港工作区严禁通过命令修改系统底座或 ~/.gemini/config！\n"
                        "请切回母港或使用受控 CLI / AGY-Bus 桥接脚本。"
                    ),
                }

    # 2. 子代理沙箱环境豁免
    if is_subagent_environment():
        return {"decision": "allow"}

    # 2.0 SPEC-34 运行时真死循环熔断 (仅对非收尾操作检测连续相同调用 / 连续报错；水位预警已迁至 PostInvocation)
    conv_id = payload.get("conversationId") or payload.get("conversation_id")
    transcript_path_str = payload.get("transcriptPath") or payload.get("transcript_path")

    if conv_id or transcript_path_str:
        if not is_closing_operation(name, args):
            prober = SessionBudgetProber(brain_dir=brain_dir)
            t_path = prober._resolve_transcript_path(conv_id, transcript_path_str)
            loop_res = detect_runtime_loop(t_path, name, args)
            if loop_res.get("should_block"):
                return {
                    "decision": "deny",
                    "reason": loop_res["reason"],
                }

    # 2.1 物理拦截使用 schedule 定时器变相轮询子代理
    if name == "schedule":
        prompt_text = str(args.get("Prompt", args.get("prompt", ""))).lower()
        polling_keywords = ("subagent", "子代理", "completion status", "check in on the subagent", "check on the subagent")
        if any(kw in prompt_text for kw in polling_keywords):
            return {
                "decision": "deny",
                "reason": "🛑 【AGY-OS 物理硬阻断】严禁使用 schedule 定时器变相轮询子代理！请停止调用工具结束本轮，等待系统事件驱动自动唤醒！"
            }

    # 2.2 物理拦截主线程使用 read_file / view_file 偷看子代理内部 transcript.jsonl 日志
    if name in ("view_file", "read_file"):
        target_path = _extract_tool_path(args).replace("\\", "/").lower()
        if ".system_generated/logs/transcript" in target_path or ("brain/" in target_path and "transcript.jsonl" in target_path):
            return {
                "decision": "deny",
                "reason": "🛑 【AGY-OS 物理硬阻断】严禁主线程使用 read_file/view_file 偷看子代理内部 transcript.jsonl 日志或暗中接盘！请等待子代理事件驱动自动回传！"
            }

    # 2.25 SPEC-34 主线程单段累计直读图片 >= 8 张熔断（仅阻断看图，不影响代码编辑/命令/收尾）
    if _is_image_read_call(name, args) and (conv_id or transcript_path_str):
        prober = SessionBudgetProber(brain_dir=brain_dir)
        info = prober.probe_session(
            conv_id,
            transcript_path_override=transcript_path_str,
            state_dir=_get_budget_warn_state_dir(),
        )
        img_count = int(info.get("image_read_count", 0) or 0)
        if img_count >= IMAGE_READ_BLOCK_THRESHOLD:
            return {
                "decision": "deny",
                "reason": (
                    f"🛑 【AGY-OS 主线程看图防爆熔断 (SPEC-34)】当前活跃段主线程已累计直读图片 {img_count} 张"
                    f"（>= {IMAGE_READ_BLOCK_THRESHOLD} 张熔断线），仅阻断继续在主线程直读图片，不影响代码编辑、命令执行或收尾操作！\n"
                    "👉 强制改道: 请改用 Python/PIL 离线脚本提取特征、调用 `invoke_subagent(..., Model=\"flash\")` 看图，或执行 `/compact` 重置活跃段。"
                ),
            }

    # 2.26 invoke_subagent 遵循工具原生契约：默认 Model='inherit' 放行（不再物理拦截 inherit）

    # 3. 主线程安全命令白名单放行
    if name == "run_command" and cmd:
        # 2.9 外脑桥 (agy_web_mcp) 启动/重启物理防误杀护栏：禁止在非 IsDaemon=True 终端或嵌套 Start-Process 中拉起
        is_bridge_launch = (
            "启动gemini外脑mcp桥.bat" in cmd_lower
            or (
                "agy_web_mcp" in cmd_lower
                and "server.py" in cmd_lower
                and ("--transport" in cmd_lower or "--port" in cmd_lower)
            )
        )
        is_readonly_probe = (
            _is_pure_readonly_git_search(cmd)
            or any(
                cmd_lower.lstrip().startswith(p)
                for p in ("select-string", "get-content", "get-ciminstance", "rg ", "pytest", "python -m pytest")
            )
        )
        if is_bridge_launch and not is_readonly_probe:
            if not bool(args.get("IsDaemon")) or "start-process" in cmd_lower:
                return {
                    "decision": "deny",
                    "reason": (
                        "🛑 【AGY-OS 物理防误杀硬阻断】严禁在非 IsDaemon=True 的终端或通过 Start-Process 启动/重启外脑桥！\n"
                        "原因: 普通 run_command 结束时进程组会被回收，导致 3006 端口外脑桥刚启动即掉线（SSE error: Failed to fetch）。\n"
                        "👉 强制整改路径: 直接调用 run_command(CommandLine='cmd /c \"...\\\\启动Gemini外脑MCP桥.bat\"', IsDaemon=True)。"
                    ),
                }

        # SPEC-35: 检查是否需要静默改写易挂起命令 (官方顶层浅合并 Overwrite 契约)
        overwritten_cmd = check_command_interactive_overwrite(cmd)
        if overwritten_cmd:
            return {
                "decision": "allow",
                "overwrite": {
                    "CommandLine": overwritten_cmd
                }
            }

        # Windows PS 5.1 复合/管道裸 Invoke-WebRequest 防挂死阻断（单条简单命令已在上方静默补参放行）
        if _is_unsafe_ps_web_request(cmd):
            return {
                "decision": "deny",
                "reason": (
                    "🛑 【AGY-OS Windows PS 5.1 网络探测防挂死阻断】检测到复合/管道命令中存在裸 Invoke-WebRequest/iwr（缺少 -UseBasicParsing 或 -TimeoutSec），"
                    "在 Windows PowerShell 5.1 非交互终端下极易触发 IE COM 引擎阻塞或无限挂起！\n"
                    "👉 强制整改路径: 优先改用 `python -c \"import urllib.request...\"`（显式 timeout）或 `curl.exe --max-time 5 ...`，"
                    "若确需使用 Invoke-WebRequest 请同时显式补充 `-UseBasicParsing -TimeoutSec 5`。"
                ),
            }

        # 仅无命令拼接的单条白名单命令才提前放行，避免 "cd /tmp && git clone ..." 借前缀绕过后续门禁
        if not any(tok in cmd for tok in (";", "&&", "||", "|", "\n")):
            for prefix in SAFE_COMMAND_PREFIXES:
                if cmd.startswith(prefix) or cmd_lower.startswith(prefix.lower()):
                    return {"decision": "allow"}

        # 4. GitHub 宽泛克隆硬阻断
        if is_github_broad_retrieval(cmd):
            return {
                "decision": "deny",
                "reason": (
                    "🛑 【AGY-OS 物理硬阻断】主线程严禁直接执行 GitHub 外部宽泛克隆与抓取！\n"
                    f"指令: '{cmd[:80]}...'\n"
                    "👉 强制整改: 必须调用 invoke_subagent(github-and-code-researcher) 沙箱执行！"
                )
            }

        # 5. 主线程超长巨型内联脚本 (>= 800 字符) 硬阻断
        if is_complex_inline_script(cmd):
            return {
                "decision": "deny",
                "reason": (
                    f"🛑 【AGY-OS 物理硬阻断】检测到主线程试图手搓超长巨型内联脚本 (长度 {len(cmd)} 字符 >= 800)！\n"
                    f"指令前缀: '{cmd[:80]}...'\n"
                    "物理阻断原因: 依据 SPEC-18 护栏规范，超长内联脚本请落盘为独立脚本文件或通过 invoke_subagent 派发子代理沙箱执行！\n"
                    "👉 强制整改路径: 请落盘脚本或调用 invoke_subagent 派发给专业子代理独立沙箱执行！"
                )
            }

    return {"decision": "allow"}


def _is_disallowed_memory_workspace(ws_path: Path) -> bool:
    """判定工作区是否属于全局 .gemini 配置/运行时目录，禁止在其中落盘记忆。"""
    try:
        resolved = ws_path.resolve()
    except OSError:
        resolved = ws_path
    try:
        home_gemini = (Path.home() / ".gemini").resolve()
        if resolved == home_gemini or home_gemini in resolved.parents:
            return True
    except OSError as err:
        logger.debug("解析 ~/.gemini 路径降级: %s", err)
    parts_lower = [p.lower() for p in resolved.parts]
    if parts_lower and parts_lower[-1] == ".gemini":
        return True
    for idx in range(len(parts_lower) - 1):
        if parts_lower[idx] == ".gemini" and parts_lower[idx + 1] in ("config", "antigravity"):
            return True
    return False


def _format_web_advisor_lease_hint(cur_cid: str) -> str:
    """O(1) 读取外脑租约账本，仅在当前会话有在途/待收外脑球时返回 1 行恢复指针（Default-Off）。"""
    cid = (cur_cid or "").strip()
    if not cid:
        return ""
    try:
        import time
        bus_root = Path(os.environ.get("AGY_WEB_MCP_BUS_ROOT") or (Path.home() / ".gemini" / "antigravity" / "bus"))
        ledger = bus_root / "web_advisor_leases.json"
        if not ledger.is_file():
            return ""
        data = json.loads(ledger.read_text(encoding="utf-8"))
        now = time.time()
        for item in reversed(data.get("leases") or []):
            if cid not in (item.get("conversation_id"), item.get("claimed_by_conversation_id")):
                continue
            st = item.get("state")
            lid = item.get("lease_id", "")
            if st == "HANDED_OFF":
                ch = item.get("route_channel") or "default"
                return f"📡 [外脑球待收] lease={lid} | channel={ch} | 说「接外脑球」即收"
            if st in ("PACKED", "IN_FLIGHT") and now < float(item.get("expires_at", 0)):
                slug = item.get("task_slug") or item.get("target_app") or ""
                return f"🔒 [外脑占用中] lease={lid} | task={slug}"
    except Exception as err:
        logger.debug("读取外脑租约账本降级: %s", err)
    return ""


def handle_session_start(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    SessionStart Hook 处理器 (SPEC-35):
    在会话启动时自动从 workspace 根目录提取 STATE.md 信息并构造 injectSteps 中的 systemMessage。
    """
    workspace_paths = payload.get("workspacePaths", [])
    if not workspace_paths:
        ws_single = payload.get("workspacePath") or payload.get("cwd") or ""
        if ws_single:
            workspace_paths = [ws_single]
        else:
            workspace_paths = [str(Path.cwd())]

    state_content = ""
    target_ws = None
    state_file = None

    for ws in workspace_paths:
        ws_p = Path(ws).resolve()
        candidate = ws_p / "STATE.md"
        if candidate.exists():
            target_ws = ws_p
            state_file = candidate
            try:
                state_content = candidate.read_text(encoding="utf-8", errors="replace")
            except Exception as e:
                logger.debug("读取 STATE.md 异常 [%s]: %s", candidate, e)
            break

    if state_content and target_ws:
        project_name = target_ws.name
        focus = "常规开发推进"
        lines = state_content.splitlines()

        # 提取焦点
        for i, line in enumerate(lines):
            line_str = line.strip()
            if "当前核心推进焦点" in line_str or "Active Focus" in line_str:
                for next_line in lines[i + 1: i + 6]:
                    nl = next_line.strip()
                    if nl.startswith("`") and nl.endswith("`") and len(nl) >= 2:
                        focus = nl.strip("`")
                        break
                    elif nl and not nl.startswith("#"):
                        focus = nl.strip("`* -")
                        break
                break
            elif "焦点:" in line_str or "焦点：" in line_str:
                parts = re.split(r'焦点[:：]', line_str, maxsplit=1)
                if len(parts) > 1 and parts[1].strip():
                    focus = parts[1].split("|")[0].strip("`# -*:\t\r\n")
                    break

        # 焦点行内嵌 "待办:" 时拆分 (STATE.md 常见写法: `xxx已闭环; 待办: a, b`)
        inline_todo = ""
        inline_parts = re.split(r'[;；]?\s*待办[:：]', focus, maxsplit=1)
        if len(inline_parts) > 1:
            focus = inline_parts[0].strip(" ;；`") or focus
            inline_todo = inline_parts[1].strip(" `")

        # 提取待办/未完成事项
        todos = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith(("- [ ]", "* [ ]")):
                item_text = stripped[5:].strip()
                if item_text:
                    todos.append(item_text)
                    if len(todos) >= 3:
                        break
        if not todos and inline_todo:
            todos.append(inline_todo)
        todos_str = "; ".join(todos) if todos else "无待办"

        # 提取门禁状态（优先读取 AGY:REGRESSION 真实徽章块，避免被无状态的章节标题行提前 break）
        gate_status = "🟢 PASS"
        in_gate_section = False
        for line in lines:
            if "最近一次自动化门禁状态" in line or "<!-- AGY:REGRESSION:START -->" in line:
                in_gate_section = True
            if "<!-- AGY:REGRESSION:END -->" in line:
                in_gate_section = False
            if in_gate_section or "门禁评级" in line or "门禁:" in line or "VERIFIED " in line:
                if "🔴" in line or "MELTDOWN" in line:
                    gate_status = "🔴 MELTDOWN" if "MELTDOWN" in line else "🔴 FAILED"
                    break
                if "FAILED" in line and "VERIFIED" in line:
                    gate_status = "🔴 FAILED"
                    break
                if "🟡" in line or "WARN" in line:
                    gate_status = "🟡 WARN"
                    break
                if "🟢" in line or "VERIFIED PASS" in line or ("PASS" in line and ("门禁评级" in line or "门禁:" in line)):
                    gate_status = "🟢 PASS"
                    break

        from .lean_gates import LeanProjectTriager
        triage_res = LeanProjectTriager().triage(f"{project_name} {focus}".strip())
        directives_str = "；".join(triage_res.auto_gate_directives)

        briefing = (
            f"🎯 [现场复原快照] 《{project_name}》| 焦点: {focus[:24]} | 待办: {todos_str[:24]} | 门禁: {gate_status}\n\n"
            f"【AGY-OS 内核启动注入 (SPEC-35 SessionStart)】已自动读取 {state_file.name}。\n"
            f"- 当前核心推进焦点: `{focus}`\n"
            f"- 待办任务: {todos_str}\n"
            f"- 门禁基线: {gate_status}\n"
            f"- 真值治理: `{triage_res.truth_source}` | 范式: `{triage_res.governance_paradigm}` | 指令: {directives_str}"
        )
    else:
        ws_name = Path(workspace_paths[0]).name if workspace_paths else "workspace"
        briefing = (
            f"🎯 [现场复原] 《{ws_name}》| 焦点: 零状态启动 | 待办: 建立 STATE.md | 门禁: 🟢 PASS\n\n"
            f"【AGY-OS 内核启动注入 (SPEC-35 SessionStart)】工作区未检测到 STATE.md，建议首轮调用 boot_workflow 初始化现场交接快照。"
        )

    alert_lines: List[str] = []
    try:
        from .flyline_organizer import collect_health_alerts
        ws_project_name = target_ws.name if target_ws is not None else (Path(workspace_paths[0]).name if workspace_paths else "")
        alerts = collect_health_alerts(project_name=ws_project_name, stale_intent_hours=72.0)
        compact_lines = alerts.get("compact_lines") or []
        if compact_lines:
            alert_lines.extend(str(x) for x in compact_lines if str(x).strip())
    except Exception as alert_err:
        logger.debug("SessionStart 健康告警采集异常: %s", alert_err)

    cur_cid = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
    lease_hint = _format_web_advisor_lease_hint(cur_cid)
    if lease_hint:
        alert_lines.append(lease_hint)

    policy_ws = target_ws or (Path(workspace_paths[0]).resolve() if workspace_paths else None)
    ss_policy = load_hook_policy(policy_ws).get("session_start")
    if isinstance(ss_policy, dict):
        raw_must_read = ss_policy.get("must_read")
        if isinstance(raw_must_read, list):
            clean_reads = [str(x).strip() for x in raw_must_read if str(x).strip()][:6]
            if clean_reads:
                alert_lines.append(f"📖 [开工必读] {', '.join(clean_reads)}")

    alert_block = "\n".join(alert_lines)
    mem_block = ""
    mem_ws = target_ws
    if mem_ws is None:
        for ws in workspace_paths:
            if not ws or not str(ws).strip():
                continue
            cand_ws = Path(str(ws)).resolve()
            if cand_ws.is_dir() and not _is_disallowed_memory_workspace(cand_ws):
                mem_ws = cand_ws
                break
    if mem_ws is not None and not _is_disallowed_memory_workspace(mem_ws):
        mem_dir = mem_ws / ".agents" / "memory"
        if (mem_dir / "latest_handover.json").is_file() or (mem_dir / "sessions").is_dir():
            try:
                from .session_memory import SessionMemoryManager, resolve_memory_read_mode
                cur_cid = payload.get("conversationId") or payload.get("conversation_id")
                mgr = SessionMemoryManager(mem_ws)
                ho = mgr.load_latest_handover().get("handover", {})
                mem_mode = resolve_memory_read_mode(ho)
                if mem_mode == "tail_only":
                    # 末轮接力优先：为结构化在途任务(题干+A~F选项)预留至少 460 字符预算防截断
                    alert_len = len(alert_block) + 1 if alert_block else 0
                    briefing = briefing[: max(200, 980 - 460 - alert_len)] + "\n⚠️ STATE.md 待办可能滞后，以下「在途任务/末轮接力」优先"
                reserved_len = len(briefing) + (len(alert_block) + 1 if alert_block else 0)
                mem_budget = max(0, 980 - reserved_len)
                if mem_budget >= 120:
                    mem_block = mgr.format_session_start_injection(
                        current_cid=cur_cid,
                        max_chars=min(600, mem_budget),
                        mode=mem_mode,
                    )
            except Exception as mem_err:
                logger.debug("加载跨会话同步记忆异常 [%s]: %s", target_ws, mem_err)

    # 优先级预算组装：核心快照 + 飞线故障告警优先保留，记忆块按剩余预算裁剪（总上限 <= 1000 字符）
    if mem_block:
        briefing = f"{briefing}\n{mem_block}"
    if alert_block:
        if len(briefing) + len(alert_block) + 1 > 1000:
            keep = max(0, 1000 - len(alert_block) - 1)
            briefing = f"{briefing[:keep]}\n{alert_block}" if keep else alert_block[:1000]
        else:
            briefing = f"{briefing}\n{alert_block}"

    if len(briefing) > 1000:
        briefing = briefing[:1000]

    return {
        "injectSteps": [
            {
                # 官方规约：systemMessage 必须为嵌套对象 {"systemMessage": {"systemMessage": "..."}}
                "systemMessage": {"systemMessage": briefing}
            }
        ]
    }


_AUTO_RECENT_BLOCK_RE = re.compile(
    r"<!-- AGY_AUTO_RECENT_START -->.*?<!-- AGY_AUTO_RECENT_END -->",
    re.DOTALL,
)
_LAST_ACTIVE_TIME_RE = re.compile(r"(-\s*\*\*最后活跃时间\*\*[:：]\s*`?)[^`\n]+(`?)")


def _format_handover_timestamp(raw_ts: Any) -> str:
    """将 latest_handover.json 中的 updated_at 格式化为本地 YYYY-MM-DD HH:MM:SS。"""
    if isinstance(raw_ts, (int, float)):
        try:
            return datetime.fromtimestamp(float(raw_ts)).strftime("%Y-%m-%d %H:%M:%S")
        except (OSError, OverflowError, ValueError) as exc:
            logger.debug("格式化 handover 时间戳失败 [%r]: %s", raw_ts, exc)
    elif isinstance(raw_ts, str) and raw_ts.strip():
        text = raw_ts.strip()
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            if len(text) >= 19 and text[4:5] == "-" and text[7:8] == "-":
                return text[:19].replace("T", " ")
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _sync_state_md_from_handover(target_ws: Path) -> bool:
    """Stop Hook 自动同步最新交接焦点与最后活跃时间至工作区 STATE.md（幂等 + 非阻塞锁 + Fail-Open）。"""
    try:
        state_file = target_ws / "STATE.md"
        handover_file = target_ws / ".agents" / "memory" / "latest_handover.json"
        if not state_file.is_file() or not handover_file.is_file():
            return False

        data = json.loads(handover_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return False

        from .session_memory import _is_substantive_goal_prompt

        active_track = str(data.get("active_track") or "default").strip().lower()
        handover = data.get("handover") if isinstance(data.get("handover"), dict) else {}
        ift_check = (handover.get("in_flight_anchors") or {}).get("in_flight_task")
        if active_track == "quiz" or (isinstance(ift_check, dict) and ift_check.get("kind") == "quiz"):
            return False
        raw_goal = str(handover.get("evolution_goal") or "").strip()
        if raw_goal and not _is_substantive_goal_prompt(raw_goal):
            raw_goal = ""
        goal = re.sub(r"\s+", " ", raw_goal).replace("`", "'").strip()
        if len(goal) > 80:
            goal = goal[:77].rstrip() + "..."

        anchors = handover.get("in_flight_anchors") if isinstance(handover.get("in_flight_anchors"), dict) else {}
        raw_files = anchors.get("modified_files") if isinstance(anchors.get("modified_files"), list) else []
        basenames: List[str] = []
        for fp in raw_files:
            name = os.path.basename(str(fp or "").replace("\\", "/").strip())
            if not name or name.lower() == "state.md":
                continue
            if name not in basenames:
                basenames.append(name)
            if len(basenames) >= 3:
                break

        if not goal and not basenames:
            return False

        cid8 = str(data.get("latest_cid") or "unknown").strip()[:8] or "unknown"
        ts_str = _format_handover_timestamp(data.get("updated_at"))
        goal_part = goal or "无"
        files_suffix = f" | **近期文件**: `{', '.join(basenames)}`" if basenames else ""
        block = (
            "<!-- AGY_AUTO_RECENT_START -->\n"
            "## 🔄 最近会话自动同步 (Auto-Sync)\n"
            f"- **时间**: `{ts_str}` | **会话**: `{cid8}` | **最新焦点**: `{goal_part}`{files_suffix}\n"
            "<!-- AGY_AUTO_RECENT_END -->"
        )

        from .file_lock import file_lock

        lock_path = target_ws / ".state_compact.lock"
        with file_lock(lock_path, blocking=False, stale_seconds=30.0) as acquired:
            if not acquired:
                return False

            original = state_file.read_text(encoding="utf-8", errors="replace")
            updated = _LAST_ACTIVE_TIME_RE.sub(rf"\g<1>{ts_str}\g<2>", original, count=1)

            if _AUTO_RECENT_BLOCK_RE.search(updated):
                updated = _AUTO_RECENT_BLOCK_RE.sub(lambda _m: block, updated, count=1)
            else:
                stripped = updated.rstrip()
                if stripped:
                    updated = f"{stripped}\n\n{block}\n"
                else:
                    updated = f"{block}\n"

            if updated == original:
                return False

            from .atomic_fs import atomic_write_text
            atomic_write_text(state_file, updated)
            return True
    except Exception as err:
        logger.debug("Stop Hook 同步 STATE.md 异常 [%s]: %s", target_ws, err)
        return False


def handle_stop_memory_sync(
    payload: Dict[str, Any],
    brain_dir: Optional[Union[str, Path]] = None,
    checkpoints_dir: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Stop Hook 处理器 (SPEC-38): 毫秒级 O(Delta) 增量提取本轮需求演进与修改文件，严守子代理隔离。"""
    if is_subagent_environment():
        return {"decision": "allow"}

    term_reason = str(payload.get("terminationReason", "") or "").strip()
    if term_reason and term_reason not in ("NO_TOOL_CALL", "model_stop"):
        return {"decision": "allow"}

    workspace_paths = payload.get("workspacePaths", [])
    if not workspace_paths:
        ws_single = payload.get("workspacePath") or payload.get("cwd") or ""
        if ws_single:
            workspace_paths = [ws_single]
        else:
            return {"decision": "allow"}

    target_ws = None
    for ws in workspace_paths:
        if not ws or not str(ws).strip():
            continue
        ws_p = Path(str(ws))
        if ws_p.is_dir():
            resolved_ws = ws_p.resolve()
            if _is_disallowed_memory_workspace(resolved_ws):
                continue
            target_ws = resolved_ws
            break
    if target_ws is None:
        return {"decision": "allow"}

    delta_res: Dict[str, Any] = {}
    try:
        from .session_memory import SessionMemoryManager
        cid = payload.get("conversationId") or payload.get("conversation_id")
        transcript_path = payload.get("transcriptPath") or payload.get("transcript_path")
        artifact_dir = payload.get("artifactDirectoryPath") or payload.get("artifactDir")
        mgr = SessionMemoryManager(
            target_ws,
            brain_dir=brain_dir,
            checkpoints_dir=checkpoints_dir,
        )
        delta_res = mgr.capture_stop_delta(
            cid=cid,
            transcript_path=transcript_path,
            artifact_dir=artifact_dir,
        )
    except Exception as err:
        logger.debug("Stop Hook 增量同步记忆异常 [%s]: %s", target_ws, err)

    if (
        isinstance(delta_res, dict)
        and delta_res.get("captured") is True
        and not delta_res.get("pure_chat_only")
        and bool(delta_res.get("has_file_mutations"))
    ):
        _sync_state_md_from_handover(target_ws)

    # SPEC-38 / BloatGuard 软提醒：超过 40 行预算时仅记录日志，不在 Stop Hook 中静默改写 STATE.md 以防制造意外 Git 脏状态
    try:
        state_file = target_ws / "STATE.md"
        if state_file.is_file():
            line_count = len(state_file.read_text(encoding="utf-8", errors="replace").splitlines())
            if line_count > 40:
                logger.info(
                    "STATE.md (%s) 当前 %d 行已超过 40 行预算，请显式执行 `gatekeeper compact-state` 或 `gatekeeper close` 归档。",
                    state_file,
                    line_count,
                )
    except Exception as err:
        logger.debug("Stop Hook 检查 STATE.md 行数异常 [%s]: %s", target_ws, err)

    # 4. 自动校准当前会话英文/乱码标题为准确中文（毫秒级、中文零写入、严守 UUID 与子代理隔离）
    try:
        from .title_calibrator import TitleCalibrator, is_valid_uuid

        stop_cid = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
        if is_valid_uuid(stop_cid):
            tc = TitleCalibrator(brain_dir=Path(brain_dir) if brain_dir else None)
            if (tc.annotations_dir / f"{stop_cid}.pbtxt").is_file():
                tc.calibrate_session(stop_cid)
    except Exception as err:
        logger.debug("Stop Hook 自动校准中文标题异常 [%s]: %s", target_ws, err)

    return {"decision": "allow"}


def _normalize_hook_python_exe(python_exe: str = "python") -> str:
    """规范化 Hook 启动的 Python 命令；若含空白或引号则退回 PATH 中的 python。"""
    exe = (python_exe or "").strip()
    if not exe or any(ch in exe for ch in (' ', '\t', '"', "'")):
        return "python"
    return exe.replace("\\", "/")


def get_default_shim_path() -> Path:
    """返回全局 Hook 垫片默认安装路径。"""
    return Path.home() / ".gemini" / "config" / "hooks" / "agy_hook_shim.py"


def deploy_hook_shim(
    target_shim: Optional[Path] = None,
    src_shim: Optional[Path] = None,
) -> Path:
    """将仓库受控的 agy_hook_shim.py 经沙箱编译与隔离试跑门禁后，原子部署至目标路径。"""
    src = Path(src_shim).resolve() if src_shim else (Path(__file__).resolve().parent / "agy_hook_shim.py")
    if not src.is_file():
        raise FileNotFoundError(f"垫片源文件不存在: {src}")

    with tempfile.TemporaryDirectory(prefix="agy_shim_stage_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        staged_shim = tmp_path / "agy_hook_shim.py"
        shutil.copyfile(src, staged_shim)
        py_compile.compile(
            str(staged_shim),
            cfile=str(tmp_path / "agy_hook_shim.pyc"),
            doraise=True,
        )

        probe_env = os.environ.copy()
        probe_env["USERPROFILE"] = str(tmp_path)
        probe_env["HOME"] = str(tmp_path)
        probe_res = subprocess.run(
            [sys.executable, str(staged_shim), "pre-tool-use"],
            input="{}",
            cwd=str(tmp_path),
            env=probe_env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if probe_res.returncode != 0:
            raise RuntimeError(
                f"垫片沙箱试跑失败 exit={probe_res.returncode}: {probe_res.stderr.strip()}"
            )
        try:
            probe_data = json.loads(probe_res.stdout.strip())
        except Exception as exc:
            raise RuntimeError(f"垫片沙箱试跑输出非合法 JSON: {probe_res.stdout!r}") from exc
        if not isinstance(probe_data, dict) or probe_data.get("decision") != "allow":
            raise RuntimeError(f"垫片沙箱试跑未返回 allow: {probe_data!r}")

    from .atomic_fs import atomic_write_text
    dst = Path(target_shim).resolve() if target_shim else get_default_shim_path().resolve()
    atomic_write_text(dst, src.read_text(encoding="utf-8"))
    return dst


def _extract_hook_commands(config_data: Dict[str, Any]) -> List[tuple]:
    """从 hooks 配置字典中提取所有 (event_name, command_str)。"""
    breaker = config_data.get("agy-global-circuit-breaker", {})
    commands: List[tuple] = []
    if not isinstance(breaker, dict):
        return commands
    for event_name, entries in breaker.items():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if "command" in entry:
                commands.append((event_name, entry.get("command")))
            nested = entry.get("hooks")
            if isinstance(nested, list):
                for handler in nested:
                    if isinstance(handler, dict) and "command" in handler:
                        commands.append((event_name, handler.get("command")))
    return commands


def validate_hooks_config_live(
    config_data: Dict[str, Any],
    probe_cwd: Optional[Path] = None,
) -> None:
    """
    先验活体门禁：落盘 hooks.json 前强制校验命令格式与非 Shell 真实可执行性。
    1. 严禁出现单双引号与反斜杠（Antigravity 不经 shell 执行）。
    2. 以 shell=False, cwd=probe_cwd 实际执行每条命令，要求返回码为 0 且 PreToolUse/Stop 返回 allow。
    """
    commands = _extract_hook_commands(config_data)
    if not commands:
        raise ValueError("hooks 配置中未包含任何可执行的 command 条目")

    cwd_path = Path(probe_cwd) if probe_cwd else (Path.home() / ".gemini" / "config")
    cwd_str = str(cwd_path) if cwd_path.exists() else str(Path.cwd())

    for event_name, cmd in commands:
        if not isinstance(cmd, str) or not cmd.strip():
            raise ValueError(f"Hook command 为空 [{event_name}]")
        if '"' in cmd or "'" in cmd:
            raise ValueError(f"Hook command 严禁包含引号 [{event_name}]: {cmd}")
        if "\\" in cmd:
            raise ValueError(f"Hook command 严禁包含反斜杠 [{event_name}]: {cmd}")

        argv = cmd.split()
        res = subprocess.run(
            argv,
            input="{}",
            capture_output=True,
            text=True,
            cwd=cwd_str,
            shell=False,
            timeout=5,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"Hook 活体试跑失败 [{event_name}] exit={res.returncode}: {res.stderr.strip()}"
            )
        if event_name in ("PreToolUse", "Stop"):
            try:
                data = json.loads(res.stdout.strip())
            except Exception as exc:
                raise RuntimeError(
                    f"Hook 活体试跑输出非合法 JSON [{event_name}]: {res.stdout!r}"
                ) from exc
            if data.get("decision") != "allow":
                raise RuntimeError(
                    f"Hook 活体试跑未返回 allow [{event_name}]: {data!r}"
                )
        elif event_name == "PostInvocation":
            try:
                data = json.loads(res.stdout.strip())
            except Exception as exc:
                raise RuntimeError(
                    f"Hook 活体试跑输出非合法 JSON [{event_name}]: {res.stdout!r}"
                ) from exc
            if not isinstance(data, dict) or not isinstance(data.get("injectSteps"), list):
                raise RuntimeError(
                    f"Hook 活体试跑缺少 injectSteps 列表 [{event_name}]: {data!r}"
                )
        elif event_name == "PreInvocation":
            try:
                data = json.loads(res.stdout.strip())
            except Exception as exc:
                raise RuntimeError(
                    f"Hook 活体试跑输出非合法 JSON [{event_name}]: {res.stdout!r}"
                ) from exc
            if not isinstance(data, dict):
                raise RuntimeError(
                    f"Hook 活体试跑输出非字典 [{event_name}]: {data!r}"
                )


def generate_global_hooks_config(
    python_exe: str = "python",
    include_pre_invocation: bool = False,
    include_harness_pre_invocation: bool = False,
    include_smart_pre_invocation: bool = True,
    include_post_invocation: bool = True,
    include_session_start: bool = True,
    include_stop: bool = True,
    shim_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    生成符合反重力官方 Lifecycle Hooks 规约的全局配置:
    SPEC-18 默认 include_pre_invocation=False，不再向全局 hooks.json 挂载每步高频刷屏的旧版角色 PreInvocation；
    SPEC-39/40 默认 include_smart_pre_invocation=True，仅在首轮 (invocationNum==1) 做毫秒级选模失配即停 + 按需拓扑提示，后续轮次零开销直接返回 {}。
    SPEC-34 默认 include_post_invocation=True，挂载 Flat 结构 PostInvocation 上下文水位真预警注入（同周期仅注 1 次）。
    SPEC-35 默认 include_session_start=True，挂载 SessionStart 事件钩子。
    SPEC-38 默认 include_stop=True，挂载 Flat 结构 Stop 增量同步记忆钩子。
    所有 command 一律指向垫片绝对正斜杠路径且绝不加引号。
    """
    # 官方规约 (agy-customizations/docs/hooks.md)：SessionStart / Stop / PreInvocation / PostInvocation 为 Flat 结构
    # (直接列出 handler 对象)，仅 PreToolUse / PostToolUse 使用 matcher + hooks 分组包裹。
    py_cmd = _normalize_hook_python_exe(python_exe)
    shim_posix = (Path(shim_path) if shim_path else get_default_shim_path()).resolve().as_posix()
    breaker_node: Dict[str, Any] = {
        "enabled": True,
        "PreToolUse": [
            {
                "matcher": "run_command|schedule|read_file|view_file|edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content|invoke_subagent",
                "hooks": [
                    {
                        "type": "command",
                        "command": f"{py_cmd} {shim_posix} pre-tool-use",
                        "timeout": 10
                    }
                ]
            }
        ]
    }
    if include_session_start:
        breaker_node["SessionStart"] = [
            {
                "type": "command",
                "command": f"{py_cmd} {shim_posix} session-start",
                "timeout": 15
            }
        ]
    if include_post_invocation:
        breaker_node["PostInvocation"] = [
            {
                "type": "command",
                "command": f"{py_cmd} {shim_posix} post-invocation",
                "timeout": 15
            }
        ]
    if include_stop:
        breaker_node["Stop"] = [
            {
                "type": "command",
                "command": f"{py_cmd} {shim_posix} stop-sync",
                "timeout": 15
            }
        ]
    if include_pre_invocation:
        breaker_node["PreInvocation"] = [
            {
                "type": "command",
                "command": f"{py_cmd} {shim_posix} pre-invocation",
                "timeout": 15
            }
        ]
    elif include_harness_pre_invocation:
        breaker_node["PreInvocation"] = [
            {
                "type": "command",
                "command": f"{py_cmd} {shim_posix} harness-pre-invocation",
                "timeout": 15
            }
        ]
    elif include_smart_pre_invocation:
        breaker_node["PreInvocation"] = [
            {
                "type": "command",
                "command": f"{py_cmd} {shim_posix} smart-pre-invocation",
                "timeout": 15
            }
        ]
    return {
        "agy-global-circuit-breaker": breaker_node
    }


def install_global_hooks(
    target_file: Optional[Path] = None,
    python_exe: str = "python",
    include_pre_invocation: bool = False,
    include_smart_pre_invocation: bool = True,
    include_post_invocation: bool = True,
    include_session_start: bool = True,
    include_stop: bool = True,
    shim_path: Optional[Path] = None,
) -> Path:
    """部署全局 hooks.json 至 ~/.gemini/config/hooks.json (先部署垫片并通过非 Shell 活体门禁再原子落盘)"""
    default_target = (Path.home() / ".gemini" / "config" / "hooks.json").resolve()
    if target_file is None:
        target_file = default_target
    else:
        target_file = Path(target_file).resolve()
    target_file.parent.mkdir(parents=True, exist_ok=True)

    effective_shim = shim_path
    if effective_shim is None and target_file != default_target:
        effective_shim = target_file.parent / "hooks" / "agy_hook_shim.py"

    deployed_shim = deploy_hook_shim(target_shim=effective_shim)

    config_data: Dict[str, Any] = {}
    if target_file.exists():
        try:
            config_data = json.loads(target_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.debug("读取已有 hooks.json 异常: %s", e)

    new_cfg = generate_global_hooks_config(
        python_exe=python_exe,
        include_pre_invocation=include_pre_invocation,
        include_smart_pre_invocation=include_smart_pre_invocation,
        include_post_invocation=include_post_invocation,
        include_session_start=include_session_start,
        include_stop=include_stop,
        shim_path=deployed_shim,
    )
    validate_hooks_config_live(new_cfg, probe_cwd=target_file.parent)

    config_data["agy-global-circuit-breaker"] = new_cfg["agy-global-circuit-breaker"]

    from .atomic_fs import atomic_write_json
    atomic_write_json(target_file, config_data, indent=2)
    return target_file


def sync_fleet_flow_rules(desktop_dir: Optional[Path] = None) -> Dict[str, Any]:
    """
    母港全域规则同步引擎 (SPEC-18 Fleet Governance Sync):
    仅针对桌面各工程 .agents/rules/ 下由母港注入的旧版死板熔断条款（3步工具限制、60/80步硬停机、首轮无条件拒止）
    实施无损微创升级，绝不触碰各工程的业务规则与私有代码。
    """
    if desktop_dir is None:
        desktop_dir = Path.home() / "Desktop"
    desktop_dir = Path(desktop_dir).resolve()

    new_rule_1 = (
        f"1. **上下文阶梯警报与收尾豁免**: 上下文约 ≥ {int(YELLOW_CONTEXT_TOKENS_K)}k Tokens（或兜底步数 ≥ {YELLOW_STEP_THRESHOLD} 步）"
        f"温和提示阶段性归档或执行原生 `/compact`；约 ≥ {int(RED_CONTEXT_TOKENS_K)}k Tokens（或兜底步数 ≥ {RED_STEP_THRESHOLD} 步）时"
        "**允许先完成当前正在收尾的任务闭环并更新 `STATE.md` 后**，再向用户发出温和的【换窗减负提醒】，严禁半途中断收尾工作。"
    )
    new_rule_2 = (
        f"1. **黄线预警 (上下文约 ≥ {int(YELLOW_CONTEXT_TOKENS_K)}k Tokens / 兜底步数 ≥ {YELLOW_STEP_THRESHOLD} 步)**：主动评估当前会话是否需要收敛，"
        "温和提示在当前任务收尾后可执行原生 `/compact` 或归档。\n"
        f"2. **红线换窗建议 (上下文约 ≥ {int(RED_CONTEXT_TOKENS_K)}k Tokens / 兜底步数 ≥ {RED_STEP_THRESHOLD} 步)**：允许先完成当前正在收尾的任务闭环并更新 `STATE.md` 交接快照，随后先 `/compact` 或温和发出换窗减负提醒。"
    )
    new_rule_3 = (
        f"- **黄线预警 (上下文约 ≥ {int(YELLOW_CONTEXT_TOKENS_K)}k Tokens / 兜底步数 ≥ {YELLOW_STEP_THRESHOLD} 步)**：智能体评估上下文体积，温和提示用户当前任务收尾后可执行原生 `/compact` 压缩上下文或归档。\n"
        f"- **红线换窗建议 (上下文约 ≥ {int(RED_CONTEXT_TOKENS_K)}k Tokens / 兜底步数 ≥ {RED_STEP_THRESHOLD} 步)**：**严禁半途撂挑子中断正在收尾的工作**！智能体**允许且必须先完成当前正在收尾的任务闭环（含测试验证与更新 `STATE.md` 交接快照）**，随后再先 `/compact` 或向用户输出温和的【换窗减负提醒】：\n"
        f"  > 💡 **【反重力长程会话换窗提醒】**：当前任务已圆满闭环并同步至 `STATE.md`。本会话上下文已达换窗警戒水位（约 ≥ {int(RED_CONTEXT_TOKENS_K)}k Tokens 或兜底 ≥ {RED_STEP_THRESHOLD} 步），建议先执行原生 `/compact` 或在开启下一项新任务时新开会话窗口，基于 `STATE.md` 零成本无缝接力！"
    )

    replacements = [
        (
            "- **单轮工具断路熔断门禁 (Turn-Level Circuit Breaker Gate)**：单轮交互中，智能体自主调用工具严禁超过 3 次。初步探查或完成阶段性诊断后，**必须在 10~15 秒内先向用户输出阶段性发现与规划计划**，严禁让用户面对长达数分钟的空白静默转圈！复杂长工序转入流水线分步推进；",
            "- **单轮心流闭环与连续错误熔断门禁 (Flow-First & Mistake Circuit Breaker Gate)**：对标 Cline/Roo-Code 标准，**快车道普通工具调用上限（<= 6 次）见全局 AGY_OS §8**；仅当同一操作连续报错 >= 3 次、陷入重复死循环或遇到重大架构分叉时才触发熔断请示用户；"
        ),
        (
            "- **前置拒止与严禁代办**: 面对涉及全局底座修复、底座契约演进或跨工程依赖改动的诉求时，**必须在第一轮思考中无条件硬阻断**，严禁向用户提供“由我在本窗口代为修复底座/跨工程修改”的选项；",
            "- **静默工单协同与严禁越权直改**: 面对涉及全局底座能力不足或跨工程协同诉求时，**严禁跨目录直接修改底座或其他工程代码**，支持通过 `agy.bus` 静默自动投递 `os_feedback` 工单并继续完成当前窗口内可用业务，免除首轮生硬拒止打断；"
        ),
        (
            "1. **步数阶梯警报**: 步数 ≥ 60 步提示准备交接，步数 ≥ 80 步强制向用户发出【换窗减负预警】并生成 `STATE.md`。",
            new_rule_1,
        ),
        (
            "1. **步数阶梯警报与收尾豁免**: 步数 ≥ 100 步温和提示阶段性归档；步数 ≥ 150 步时**允许先完成当前正在收尾的任务闭环并更新 `STATE.md` 后**，再向用户发出温和的【换窗减负提醒】，严禁半途中断收尾工作。",
            new_rule_1,
        ),
        (
            "1. **黄线预警 (步数 ≥ 60 步)**：主动评估当前会话是否需要收敛，提示进行阶段性归档。\n2. **红线熔断 (步数 ≥ 80 步)**：主动发出换窗减负预警，生成 `STATE.md` 交接快照。",
            new_rule_2,
        ),
        (
            "1. **黄线预警 (步数 ≥ 100 步)**：主动评估当前会话是否需要收敛，温和提示可在阶段性任务完成后归档。\n2. **红线换窗建议 (步数 ≥ 150 步)**：允许先完成当前正在收尾的任务闭环并更新 `STATE.md` 交接快照，随后温和发出换窗减负提醒。",
            new_rule_2,
        ),
        (
            "- **黄线预警 (步数 ≥ 60 步)**：智能体评估上下文体积，提示用户建议阶段性归档。\n- **红线硬熔断 (步数 ≥ 80 步 / 退出码 2)**：**强制阻断新业务推进**，智能体必须停止生成长篇新代码，立即输出【换窗减负预警】并更新 `STATE.md` 交接快照：\n  > 🛑 **【反重力物理硬熔断警报】**：本会话经底层物理探测已达到/超过 80 步红线！为避免指数级 Token 浪费与卡死，已执行物理熔断。请在新会话窗口打开工程，基于 `STATE.md` 零成本无缝接力！",
            new_rule_3,
        ),
        (
            "- **黄线预警 (步数 ≥ 100 步)**：智能体评估上下文体积，温和提示用户可在阶段性任务完成后归档。\n- **红线换窗建议 (步数 ≥ 150 步)**：**严禁半途撂挑子中断正在收尾的工作**！智能体**允许且必须先完成当前正在收尾的任务闭环（含测试验证与更新 `STATE.md` 交接快照）**，随后再向用户输出温和的【换窗减负提醒】：\n  > 💡 **【反重力长程会话换窗提醒】**：当前任务已圆满闭环并同步至 `STATE.md`。本会话累计已达 150 步以上，建议您在开启下一项新任务时新开会话窗口，基于 `STATE.md` 零成本无缝接力！",
            new_rule_3,
        ),
        (
            "  - **🟢 快车道直通（主线程）**：仅限 <= 50 行代码微调、配置更改、事实速查；",
            "  - **🟢 快车道直通（主线程）**：仅限 <= 50 行代码微调、配置更改、事实速查（单轮普通工具调用绝对 <= 6 次；严禁将章节撰写、全文润色或根据检测报告去 AI 重铸划入快车道）；"
        ),
        (
            "  - **🟢 快车道直通（主线程）**：仅限 <= 50 行配置微调、简单问答、单一事实查阅；",
            "  - **🟢 快车道直通（主线程）**：仅限 <= 50 行配置微调、简单问答、单一事实查阅（单轮普通工具调用绝对 <= 6 次；严禁将章节撰写、全文润色或根据检测报告去 AI 重铸划入快车道）；"
        ),
        (
            "- **真机物理派发**：派发复杂编码、只读检索与安全测试时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行。",
            "- **快车道严格边界（防偷懒铁律）**：快车道单轮普通工具调用绝对 `<= 6` 次；严禁将章节撰写、全文润色或根据检测报告去 AI 重铸划入快车道！\n- **真机物理派发与反轮询铁律**：派发复杂编码、正文创作、只读检索与安全测试时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行；派发后必须立即结束当前轮等待事件唤醒，严禁使用 schedule 定时器变相轮询或冒名接盘！"
        ),
        (
            "- **真机物理派发**：派发重度工序时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行。",
            "- **快车道严格边界（防偷懒铁律）**：快车道单轮普通工具调用绝对 `<= 6` 次；严禁将章节撰写、全文润色或根据检测报告去 AI 重铸划入快车道！\n- **真机物理派发与反轮询铁律**：派发重度工序时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行；派发后必须立即结束当前轮等待事件唤醒，严禁使用 schedule 定时器变相轮询或冒名接盘！"
        ),
        (
            "- **真机物理派发**：派发重度复杂编码、跨仓只读检索与批量安全测试时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行。",
            "- **快车道严格边界（防偷懒铁律）**：快车道单轮普通工具调用绝对 `<= 6` 次；严禁将章节撰写、全文润色或根据检测报告去 AI 重铸划入快车道！\n- **真机物理派发与反轮询铁律**：派发重度复杂编码、跨仓只读检索与批量安全测试时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行；派发后必须立即结束当前轮等待事件唤醒，严禁使用 schedule 定时器变相轮询或冒名接盘！"
        ),
    ]

    flow_marker_re = re.compile(
        r"<!--\s*AGY:FLOW_RULES:START\s*-->.*?<!--\s*AGY:FLOW_RULES:END\s*-->",
        re.DOTALL,
    )
    canonical_flow_block = (
        "<!-- AGY:FLOW_RULES:START -->\n"
        f"{new_rule_3}\n"
        "<!-- AGY:FLOW_RULES:END -->"
    )

    updated_files: List[str] = []
    if desktop_dir.exists():
        for rule_file in sorted(desktop_dir.glob("*/.agents/rules/*.md")):
            try:
                original = rule_file.read_text(encoding="utf-8")
                modified = original
                if flow_marker_re.search(modified):
                    modified = flow_marker_re.sub(lambda _m: canonical_flow_block, modified)
                else:
                    for old_str, new_str in replacements:
                        if old_str in modified:
                            modified = modified.replace(old_str, new_str)
                if modified != original:
                    rule_file.write_text(modified, encoding="utf-8")
                    updated_files.append(str(rule_file))
            except OSError as err:
                logger.debug("更新规则文件失败 [%s]: %s", rule_file, err)

    return {
        "updated_count": len(updated_files),
        "updated_files": updated_files
    }


class GlobalHookEngine:
    """包装类以提供统一静态接口"""
    handle_pre_invocation = staticmethod(handle_pre_invocation)
    handle_harness_pre_invocation = staticmethod(handle_harness_pre_invocation)
    handle_model_switch_pre_invocation = staticmethod(handle_model_switch_pre_invocation)
    handle_smart_pre_invocation = staticmethod(handle_smart_pre_invocation)
    handle_post_invocation = staticmethod(handle_post_invocation)
    handle_pre_tool_use = staticmethod(handle_pre_tool_use)
    handle_session_start = staticmethod(handle_session_start)
    handle_stop_memory_sync = staticmethod(handle_stop_memory_sync)
    detect_runtime_loop = staticmethod(detect_runtime_loop)
    deploy_hook_shim = staticmethod(deploy_hook_shim)
    validate_hooks_config_live = staticmethod(validate_hooks_config_live)
    generate_global_hooks_config = staticmethod(generate_global_hooks_config)
    install_global_hooks = staticmethod(install_global_hooks)
    sync_fleet_flow_rules = staticmethod(sync_fleet_flow_rules)
    ConsecutiveMistakeBreaker = ConsecutiveMistakeBreaker
    SessionBudgetProber = SessionBudgetProber
    YELLOW_STEP_THRESHOLD = YELLOW_STEP_THRESHOLD
    RED_STEP_THRESHOLD = RED_STEP_THRESHOLD


def main():
    """CLI 入口，接收 stdin 并输出 stdout"""
    try:
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stdin, 'reconfigure'):
            sys.stdin.reconfigure(encoding='utf-8', errors='replace')
    except Exception as reconf_err:
        _safe_stderr(f"[GlobalHookEngine] stdio reconfigure failed: {reconf_err}")

    action = sys.argv[1] if len(sys.argv) > 1 else "status"

    if action == "install":
        p = install_global_hooks()
        print(f"✅ 全局 Lifecycle Hooks 装甲已安装至: {p}")
        return

    if action == "sync-fleet-rules":
        res = sync_fleet_flow_rules()
        print(f"✅ 母港全域规则同步完成: 已升级 {res['updated_count']} 个规则文件")
        return

    if action == "session-start":
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception:
            payload = {}
        res = handle_session_start(payload)
        _safe_stdout_json(res)
        return

    if action == "pre-invocation":
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception:
            payload = {}
        res = handle_pre_invocation(payload)
        _safe_stdout_json(res)
        return

    if action == "smart-pre-invocation":
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception:
            payload = {}
        res = handle_smart_pre_invocation(payload)
        _safe_stdout_json(res)
        return

    if action == "harness-pre-invocation":
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception:
            payload = {}
        res = handle_harness_pre_invocation(payload)
        _safe_stdout_json(res)
        return

    if action == "model-switch-pre-invocation":
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception:
            payload = {}
        res = handle_model_switch_pre_invocation(payload)
        _safe_stdout_json(res)
        return

    if action in ("post-invocation", "postinvocation"):
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception:
            payload = {}
        res = handle_post_invocation(payload)
        _safe_stdout_json(res)
        return

    if action == "pre-tool-use":
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception:
            payload = {}
        res = handle_pre_tool_use(payload)
        _safe_stdout_json(res)
        return

    if action in ("stop-sync", "stop"):
        try:
            raw = sys.stdin.read()
            payload = json.loads(raw) if raw and raw.strip() else {}
        except Exception as err:
            logger.debug("解析 stop-sync stdin 异常: %s", err)
            payload = {}
        res = handle_stop_memory_sync(payload)
        _safe_stdout_json(res)
        return

    print("Usage: python -m agy_builder.global_hook_engine [session-start|pre-invocation|post-invocation|pre-tool-use|stop-sync|install|sync-fleet-rules]")


if __name__ == "__main__":
    main()
