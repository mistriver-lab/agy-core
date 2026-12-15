"""SPEC-38: 跨对话高保真高速同步记忆引擎 (三层冷热分离 + 字节游标 + 脱敏 + 防碰撞)."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .atomic_fs import atomic_write_json as _fs_atomic_write_json, safe_read_text as _fs_safe_read_text
from .checkpointer import IncrementalCheckpointer
from .file_lock import file_lock
from .substrate_paths import SubstratePaths

logger = logging.getLogger("agy_builder.session_memory")

_SECRET_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_-]{12,}"), "[REDACTED]"),
    (re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"), "[REDACTED]"),
    (re.compile(r"Bearer\s+[A-Za-z0-9_.~+/-]{12,}"), "Bearer [REDACTED]"),
    (
        re.compile(
            r"(?i)((?:api[_-]?key|secret|token|password|passwd|access[_-]?key)\s*[:=]\s*['\"]?)([A-Za-z0-9_.+/=-]{8,})(['\"]?)"
        ),
        r"\1[REDACTED]\3",
    ),
]


def redact_secrets(text: str) -> str:
    """对文本中的密钥、JWT 与 Bearer Token 进行物理脱敏。"""
    if not text or not isinstance(text, str):
        return text if isinstance(text, str) else str(text)
    res = text
    for pat, repl in _SECRET_PATTERNS:
        res = pat.sub(repl, res)
    return res


def _redact_obj(obj: Any) -> Any:
    """递归对字典/列表/字符串执行密钥脱敏。"""
    if isinstance(obj, str):
        return redact_secrets(obj)
    if isinstance(obj, list):
        return [_redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _redact_obj(v) for k, v in obj.items()}
    return obj


def _extract_user_request(content: str) -> str:
    """从 USER_INPUT 载荷中提取纯净人类诉求。"""
    if not content:
        return ""
    m = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", content, re.DOTALL)
    target = m.group(1) if m else content
    clean = re.sub(r"<[^>]+>", "", target)
    clean = re.sub(r"\s+", " ", clean).strip()
    if re.match(r"^conversation\s+[0-9a-zA-Z_-]+$", clean, re.IGNORECASE):
        return ""
    return clean


_MUTATION_TOOL_NAMES = frozenset(
    {
        "write_file",
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
        "apply_patch",
        "create_file",
        "delete_file",
    }
)

_TRIVIAL_CONTINUATION_EXACT = frozenset(
    {
        "继续",
        "继续吧",
        "继续执行",
        "继续此对话",
        "继续推进",
        "接着",
        "接着做",
        "好的",
        "好",
        "行",
        "可以",
        "嗯",
        "确认",
        "同意",
        "开始",
        "开始吧",
        "执行",
        "执行吧",
        "按计划执行",
        "按你的计划执行",
        "ok",
        "okay",
        "yes",
        "y",
        "go",
        "go ahead",
        "continue",
        "proceed",
        "resume",
        "do it",
        "lgtm",
        "confirm",
    }
)

_UUID_PREFIX_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\s*"
)
_TRIVIAL_COMBO_RE = re.compile(
    r"^(?:好的|好|行|可以|嗯|确认|同意|按你的计划|按计划|继续|接着|执行|开始|推进|此对话|吧|了|"
    r"ok|okay|yes|go|ahead|continue|proceed|resume|do\s+it|lgtm|confirm|[\s,，、.!！?？;；])+$",
    re.IGNORECASE,
)
_TECH_ENTITY_RE = re.compile(
    r"(?:[a-zA-Z0-9_]+[/\\.][a-zA-Z0-9_./\\-]+|[a-zA-Z]+_[a-zA-Z0-9_]+|[a-z]+[A-Z][a-zA-Z0-9]*|P[0-2]\b|SPEC-?\d+|[0-9a-f]{7,40})",
    re.IGNORECASE,
)
_QUIZ_CHOICE_RE = re.compile(
    r"^(?:我?选(?:择)?|多?选|答案(?:是|为)?|就选|第\s*\d+\s*题)?\s*"
    r"(?:[A-Fa-f](?:[\s,，、/+&]*[A-Fa-f]){0,5}|[1-6](?:[\s,，、/+&]*[1-6]){0,5}|第?[一二三四五六1-6]个?|对|错|正确|错误)(?:选项)?$",
    re.IGNORECASE,
)
_SHORT_ALNUM_NOISE_RE = re.compile(r"^[A-Za-z0-9]{1,5}$")
_TRIVIAL_EN_SHORT_RE = re.compile(
    r"^(?:done|ready|status|why|how|next|next\s+step|continue|ok|yes|no|option\s*[a-f1-6])[?.!\s]*$",
    re.IGNORECASE,
)
_TRIVIAL_CHAT_PATTERNS = (
    "链接上了",
    "给我命令",
    "还有未修复",
    "开始吧",
    "全部修复",
    "都完事",
    "完事了",
    "都执行",
    "接外脑球",
    "收外脑方案",
    "好了吗",
    "搞定了吗",
    "怎么样",
    "什么情况",
    "继续执行",
    "下一题",
)
DECISION_MAX_AGE_REVISIONS = 50
MAX_ACTIVE_DECISIONS = 8
SESSION_RETENTION_DAYS = 14
MAX_HOT_SESSION_SLOTS = 24

MEMORY_MODE_TAIL_ONLY = "tail_only"
MEMORY_MODE_STRUCTURED_HOT = "structured_hot"
MEMORY_MODE_DEEP_COLD_RECALL = "deep_cold_recall"

_COLD_RECALL_TRIGGER_RE = re.compile(
    r"(?:之前|上次|以前|历史|伏笔|时间线|为什么当初|否决过|回滚|之前怎么修|回忆|前文|最早)",
    re.IGNORECASE,
)
_QUIZ_ALPHA_OPT_RE = re.compile(r"^\s*[（(]?[A-Fa-f][)）.、:：]\s*\S")
_QUIZ_NUM_OPT_RE = re.compile(r"^\s*[（(]?[1-6][)）.、:：]\s*\S")
_QUIZ_OPTION_LINE_RE = re.compile(r"(?:^|\n)\s*[（(]?[A-Fa-f][)）.、:：]\s*\S")
_QUIZ_SINGLE_OPT_RE = _QUIZ_ALPHA_OPT_RE
_CHOICE_PROMPT_CUE_RE = re.compile(
    r"(?:[?？]|请选择|选哪个|选哪项|选哪一个|选哪种|你选|请作答|请回复|以下哪|下列.*(?:正确|错误|属于|包括)|方案.*选|要不要|是否需要)"
)
_THOUGHT_TAG_RE = re.compile(r"<thought>.*?</thought>", re.DOTALL | re.IGNORECASE)
_SYSTEM_TAG_RE = re.compile(r"<system[^>]*>.*?</system[^>]*>", re.DOTALL | re.IGNORECASE)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_QUESTION_CUE_RE = re.compile(
    r"(?:是不是|是否|有没有|没有这种|对不对|行不行|好不好|可不可以|哪个(?:更|省|好|优)|"
    r"还有什么|为什么|怎么(?:回事|样|又|办)|什么情况|想问|请问|是吧|吗[？?]?$|么[？?]?$)"
)
_IMPERATIVE_ACTION_RE = re.compile(
    r"(?:^|[。！!;；\s])(?:请帮我|帮我|请把|把|将|直接|需求变更[:：]?|修复|修改|实现|新增|重构|补齐|删掉|删除|迁移|拆分|升级|落地)"
    r"[^?？]{0,24}(?:修复|修改|实现|新增|重构|补齐|删掉|删除|迁移|拆分|升级|落地|优化|改用|改为|加上|去掉|编写|创建|调整|解决|收口|更新|fix|add|implement|refactor|update|remove)",
    re.IGNORECASE,
)


def _is_substantive_goal_prompt(prompt: str) -> bool:
    """判断用户输入是否为实质性目标变更，过滤短续聊、刷题选项及纯疑问/探讨句。"""
    if not prompt or not isinstance(prompt, str):
        return False
    text = prompt.strip()
    while True:
        stripped_uuid = _UUID_PREFIX_RE.sub("", text, count=1).strip()
        if stripped_uuid == text:
            break
        text = stripped_uuid
    cleaned = text.strip(" \t\r\n.,!?;:。，！？；：、\"'“”‘’()（）[]【】")
    if len(cleaned) <= 2:
        return False
    norm = re.sub(r"[\s,，、.!！?？;；]+", " ", cleaned).strip().lower()
    collapsed = re.sub(r"[\s,，、.!！?？;；]+", "", cleaned).lower()
    if norm in _TRIVIAL_CONTINUATION_EXACT or collapsed in _TRIVIAL_CONTINUATION_EXACT:
        return False
    if _TRIVIAL_COMBO_RE.match(cleaned) or _QUIZ_CHOICE_RE.match(cleaned) or _TRIVIAL_EN_SHORT_RE.match(text):
        return False
    if _SHORT_ALNUM_NOISE_RE.match(cleaned) and not _TECH_ENTITY_RE.search(cleaned):
        return False
    is_interrogative = (
        text.endswith(("?", "？"))
        or cleaned.endswith(("吗", "么", "呢", "吧"))
        or len(_QUESTION_CUE_RE.findall(cleaned)) >= 2
    )
    if is_interrogative and not _IMPERATIVE_ACTION_RE.search(cleaned):
        return False
    if len(cleaned) <= 30 and not _TECH_ENTITY_RE.search(cleaned):
        if any(k in cleaned for k in ("是否", "是不是", "对不对", "想问", "怎么又")):
            return False
    if len(cleaned) <= 20 and not _TECH_ENTITY_RE.search(cleaned):
        if any(pat in cleaned for pat in _TRIVIAL_CHAT_PATTERNS):
            return False
    return True


def _clean_assistant_lines(raw_content: str) -> List[str]:
    if not raw_content or not isinstance(raw_content, str):
        return []
    cleaned = _THOUGHT_TAG_RE.sub(" ", raw_content)
    cleaned = _SYSTEM_TAG_RE.sub(" ", cleaned)
    cleaned = _HTML_COMMENT_RE.sub(" ", cleaned)
    cleaned = _CODE_BLOCK_RE.sub(" [代码略] ", cleaned)
    out: List[str] = []
    for ln in cleaned.splitlines():
        s = ln.strip()
        if not s or s.startswith(("🎯 [现场复原", "💡 【反重力", "💡 [选模提示]", "⚠️ 【AGY-OS", "🧯 【AGY-OS")):
            continue
        s = re.sub(r"^#{1,6}\s+", "", re.sub(r"^(?:>\s*)+", "", s)).strip()
        if s:
            out.append(s)
    return out


def _extract_in_flight_task(raw_content: str) -> Optional[Dict[str, Any]]:
    """Beads 式结构化在途任务提取：精准保留待答考题(A~F选项)、带提问语境的数字方案选择或待确认问句，避免普通 Markdown 编号列表误判。"""
    lines = _clean_assistant_lines(raw_content)
    if not lines:
        return None
    tail_lines = lines[-20:]
    alpha_idxs = [i for i, ln in enumerate(tail_lines) if _QUIZ_ALPHA_OPT_RE.match(ln)]
    if len(alpha_idxs) >= 2:
        first_opt = alpha_idxs[0]
        stem_lines = [ln for ln in tail_lines[max(0, first_opt - 4):first_opt] if not _QUIZ_ALPHA_OPT_RE.match(ln)]
        stem = redact_secrets(" ".join(stem_lines[-2:]))[:220]
        opts = [redact_secrets(tail_lines[i])[:80] for i in alpha_idxs[:6]]
        summary = f"[待答题] {stem} | {' '.join(opts)}"[:360]
        return {"kind": "quiz", "status": "awaiting_user", "pending_question": stem, "options": opts, "summary": summary, "updated_at": time.time()}

    # 数字编号列表(1./2./3.)仅在存在明确选择/提问语境时才视为待选项，防止普通技术要点列表被误判为选择题
    num_idxs = [i for i, ln in enumerate(tail_lines) if _QUIZ_NUM_OPT_RE.match(ln)]
    if len(num_idxs) >= 2:
        first_opt = num_idxs[0]
        last_opt = num_idxs[-1]
        stem_lines = [ln for ln in tail_lines[max(0, first_opt - 3):first_opt] if not _QUIZ_NUM_OPT_RE.match(ln)]
        after_lines = tail_lines[last_opt + 1:last_opt + 4]
        cue_context = " ".join(stem_lines + after_lines)
        if _CHOICE_PROMPT_CUE_RE.search(cue_context):
            stem = redact_secrets(" ".join((stem_lines[-2:] or after_lines[:1])))[:220]
            opts = [redact_secrets(tail_lines[i])[:80] for i in num_idxs[:6]]
            summary = f"[待选择] {stem} | {' '.join(opts)}"[:360]
            return {"kind": "choice", "status": "awaiting_user", "pending_question": stem, "options": opts, "summary": summary, "updated_at": time.time()}

    for idx in range(len(tail_lines) - 1, max(-1, len(tail_lines) - 6), -1):
        if re.search(r"[?？]|请选择|选哪个|要不要|是否需要|请作答", tail_lines[idx]):
            q = redact_secrets(tail_lines[idx])[:180]
            ctx = redact_secrets(" ".join(tail_lines[max(0, idx - 2):idx]))[:160]
            summary = f"[待确认] {q}" + (f" | 背景: {ctx}" if ctx else "")
            return {"kind": "question", "status": "awaiting_user", "pending_question": q, "options": [], "summary": summary[:320], "updated_at": time.time()}
    return None


def _extract_ask_question_task(args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """从宿主原生 ask_question 工具调用入参中提取结构化选择题，供换窗无缝接力。"""
    if not isinstance(args, dict):
        return None
    questions = args.get("questions")
    if not isinstance(questions, list) or not questions:
        return None
    first = questions[0] if isinstance(questions[0], dict) else None
    if not first:
        return None
    q_text = redact_secrets(str(first.get("question") or "").strip())[:200]
    raw_opts = first.get("options") if isinstance(first.get("options"), list) else []
    opts = []
    for idx, opt in enumerate(raw_opts[:6]):
        txt = str(opt.get("label") or opt.get("text") or opt.get("value") or "").strip() if isinstance(opt, dict) else str(opt).strip()
        if txt:
            opts.append(f"{chr(65 + idx)}. {redact_secrets(txt)[:70]}")
    if not q_text and not opts:
        return None
    summary = f"[待选择] {q_text} | {' '.join(opts)}"[:360] if opts else f"[待确认] {q_text}"[:320]
    return {
        "kind": "choice" if opts else "question",
        "status": "awaiting_user",
        "pending_question": q_text,
        "options": opts,
        "summary": summary,
        "source": "ask_question",
        "updated_at": time.time(),
    }


def _extract_assistant_tail_summary(raw_content: str, max_chars: int = 340) -> str:
    """安全提取末轮 PLANNER_RESPONSE 的轻量摘要（兼容选择题选项/待确认问句），用于纯对话接力。"""
    if not raw_content or not isinstance(raw_content, str):
        return ""
    cleaned = _THOUGHT_TAG_RE.sub(" ", raw_content)
    cleaned = _SYSTEM_TAG_RE.sub(" ", cleaned)
    cleaned = _HTML_COMMENT_RE.sub(" ", cleaned)
    cleaned = _CODE_BLOCK_RE.sub(" [代码略] ", cleaned)
    filtered_lines: List[str] = []
    for ln in cleaned.splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith(("🎯 [现场复原", "💡 【反重力", "💡 [选模提示]", "⚠️ 【AGY-OS", "🧯 【AGY-OS")):
            continue
        s = re.sub(r"^(?:>\s*)+", "", s)
        s = re.sub(r"^#{1,6}\s+", "", s).strip()
        if s:
            filtered_lines.append(s)
    text = "\n".join(filtered_lines).strip()
    if not text:
        return ""

    ift = _extract_in_flight_task(raw_content)
    if ift and ift.get("summary"):
        return str(ift["summary"])[:max_chars]
    tail_window = text[-1000:]
    if _QUIZ_OPTION_LINE_RE.search(tail_window) or tail_window.rstrip().endswith(("?", "？")):
        lines = [ln.strip() for ln in tail_window.splitlines() if ln.strip()]
        key_idx = -1
        for idx in range(len(lines) - 1, -1, -1):
            if re.search(r"[?？]|请选择|选哪个|想先|要不要|是否需要", lines[idx]):
                key_idx = idx
                break
        if key_idx >= 0:
            key = " ".join(lines[key_idx:])[:120]
            ctx = " ".join(lines[max(0, key_idx - 3):key_idx])
            summary = f"待回应: {key}"
            room = max_chars - len(summary) - 8
            if ctx and room > 20:
                summary += f" | 背景: {ctx[:room]}"
        else:
            picked: List[str] = []
            total = 0
            for ln in reversed(lines):
                if total + len(ln) + 1 > max_chars and picked:
                    break
                picked.append(ln)
                total += len(ln) + 1
            summary = " | ".join(reversed(picked))
    else:
        flat = re.sub(r"\s+", " ", text).strip()
        if len(flat) <= max_chars:
            summary = flat
        else:
            sents = [s.strip() for s in re.split(r"(?<=[。！？.!?])\s*", flat) if s.strip()]
            if len(sents) >= 2:
                head = sents[0][:70]
                tail = sents[-1][:100]
                summary = head if head == tail else f"{head} … {tail}"
            else:
                summary = flat[:max_chars]

    summary = redact_secrets(re.sub(r"\s+", " ", summary).strip())
    return summary[:max_chars]


def resolve_memory_read_mode(
    handover: Dict[str, Any],
    user_input: str = "",
    workspace_category: str = "",
) -> str:
    """按工作类型与交互特征判定三档记忆读取模式：tail_only / structured_hot / deep_cold_recall。"""
    prompt = (user_input or "").strip()
    if prompt and _COLD_RECALL_TRIGGER_RE.search(prompt):
        return MEMORY_MODE_DEEP_COLD_RECALL
    if workspace_category == "novel_creation" and any(k in prompt for k in ("设定", "章节", "人物", "大纲", "一致性")):
        return MEMORY_MODE_DEEP_COLD_RECALL

    anchors = handover.get("in_flight_anchors", {}) if isinstance(handover, dict) else {}
    mod_files = anchors.get("modified_files") or []
    non_state_files = [
        f for f in mod_files
        if os.path.basename(str(f or "").replace("\\", "/").strip()).lower() != "state.md"
    ]
    ift = anchors.get("in_flight_task") if isinstance(anchors, dict) else None
    if isinstance(ift, dict) and ift.get("status") == "awaiting_user" and ift.get("kind") == "quiz":
        return MEMORY_MODE_TAIL_ONLY
    next_src = anchors.get("next_step_source", "")
    if not non_state_files and next_src == "assistant_tail":
        return MEMORY_MODE_TAIL_ONLY
    if prompt and (not _is_substantive_goal_prompt(prompt)) and not non_state_files:
        return MEMORY_MODE_TAIL_ONLY
    return MEMORY_MODE_STRUCTURED_HOT


def _normalize_and_filter_file_path(raw: Any) -> str:
    """剥离 JSON 转义引号并过滤记忆、日志与全局配置内部路径。"""
    if not isinstance(raw, str):
        return ""
    s = raw.strip()
    for _ in range(2):
        if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
            try:
                unwrapped = json.loads(s)
                if isinstance(unwrapped, str):
                    s = unwrapped.strip()
                    continue
            except (json.JSONDecodeError, ValueError, TypeError) as err:
                logger.debug("JSON 引号解包路径降级 [%s]: %s", s[:60], err)
            s = s[1:-1].strip()
        elif len(s) >= 2 and s[0] == "'" and s[-1] == "'":
            s = s[1:-1].strip()
        else:
            break
    if not s:
        return ""
    s = redact_secrets(s)
    norm = s.replace("\\", "/").lower()
    if (
        "/.agents/memory/" in norm
        or norm.startswith(".agents/memory/")
        or norm.endswith("/.agents/memory")
        or norm == ".agents/memory"
        or "/.system_generated/logs/" in norm
        or norm.startswith(".system_generated/logs/")
        or "/.gemini/antigravity/brain/" in norm
        or "/.gemini/config/.agents/" in norm
        or norm.rsplit("/", 1)[-1] in ("transcript.jsonl", "transcript_full.jsonl")
    ):
        return ""
    return s


def _safe_slot_key(cid: str) -> str:
    """将 cid 前缀清洗为安全文件名片段，防止路径穿越与 Windows 非法字符。"""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", (cid or "").strip())[:8].strip("_")
    return cleaned or "default"


def _atomic_write_json(path: Path, data: Any) -> None:
    """统一委托 atomic_fs 执行 fsync + O_EXCL + 异常自动清理的原子 JSON 写入。"""
    _fs_atomic_write_json(path, data, indent=2, ensure_ascii=False, encoding="utf-8", max_retries=5)


class SessionMemoryManager:
    """管理热层 latest_handover.json、并发分槽 sessions/<cid8>.json 与冷层 SQLite WAL。"""

    def __init__(
        self,
        workspace_dir: Union[Path, str],
        brain_dir: Optional[Union[Path, str]] = None,
        checkpoints_dir: Optional[Union[Path, str]] = None,
    ) -> None:
        self.workspace_dir = Path(workspace_dir).resolve()
        sp = SubstratePaths()
        self.brain_dir = Path(brain_dir).resolve() if brain_dir else sp.brain_dir
        self.checkpoints_dir = Path(checkpoints_dir).resolve() if checkpoints_dir else sp.checkpoints_dir
        self.memory_dir = self.workspace_dir / ".agents" / "memory"
        self.sessions_dir = self.memory_dir / "sessions"
        self.tracks_dir = self.memory_dir / "tracks"
        self.latest_file = self.memory_dir / "latest_handover.json"
        self._checkpointer: Optional[IncrementalCheckpointer] = None

    @property
    def checkpointer(self) -> IncrementalCheckpointer:
        """延迟初始化冷层 IncrementalCheckpointer，避免纯读取场景触发 SQLite I/O。"""
        if self._checkpointer is None:
            self._checkpointer = IncrementalCheckpointer(
                storage_dir=self.checkpoints_dir,
                db_name="session_memory.sqlite",
            )
        return self._checkpointer

    def _ensure_dirs(self) -> None:
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.tracks_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoints_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _safe_track_key(track_id: Optional[str]) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", (track_id or "").strip().lower())[:24].strip("_")
        return cleaned or "default"

    @classmethod
    def _infer_track_id(cls, handover: Dict[str, Any], explicit_track: Optional[str] = None) -> str:
        if explicit_track:
            return cls._safe_track_key(explicit_track)
        anchors = handover.get("in_flight_anchors", {}) if isinstance(handover, dict) else {}
        ift = anchors.get("in_flight_task") if isinstance(anchors, dict) else None
        if isinstance(ift, dict) and ift.get("kind") == "quiz":
            return "quiz"
        mod_files = [f for f in (anchors.get("modified_files") or []) if os.path.basename(str(f).replace("\\", "/")).lower() != "state.md"]
        if mod_files:
            return "coding"
        return "default"

    @staticmethod
    def _empty_handover() -> Dict[str, Any]:
        return {
            "evolution_goal": "",
            "user_prompts_tail": [],
            "decisions": [],
            "constraints_and_pitfalls": [],
            "in_flight_anchors": {
                "modified_files": [],
                "symbols": [],
                "next_step": "",
                "next_step_source": "",
                "last_assistant_tail": "",
                "artifacts": [],
            },
            "verified_facts": [],
            "pending_or_unverified": [],
            "user_preferences": [],
        }

    def load_latest_handover(self, track_id: Optional[str] = None) -> Dict[str, Any]:
        """O(1) 读取热层交接记忆；支持按 track_id 读取指定主题轨（带 Windows 并发读重试）。"""
        if track_id:
            tf = self.tracks_dir / f"{self._safe_track_key(track_id)}.json"
            if tf.is_file():
                try:
                    data = json.loads(_fs_safe_read_text(tf, encoding="utf-8"))
                    if isinstance(data, dict) and isinstance(data.get("handover"), dict):
                        return data
                except Exception as err:
                    logger.debug("读取主题轨失败 [%s]: %s", tf, err)
        if self.latest_file.is_file():
            try:
                data = json.loads(_fs_safe_read_text(self.latest_file, encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("handover"), dict):
                    return data
            except Exception as err:
                logger.debug("读取 latest_handover.json 失败 [%s]: %s", self.latest_file, err)
        return {"latest_cid": "", "active_track": "default", "tracks": {}, "updated_at": 0.0, "handover": self._empty_handover()}

    def list_tracks(self) -> Dict[str, Any]:
        """列出当前工作区所有活跃主题轨摘要（多主题隔离视图）。"""
        return dict(self.load_latest_handover().get("tracks") or {})

    def _load_slot(self, cid: str) -> Dict[str, Any]:
        slot_file = self.sessions_dir / f"{_safe_slot_key(cid)}.json"
        if slot_file.is_file():
            try:
                data = json.loads(_fs_safe_read_text(slot_file, encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("handover"), dict):
                    return data
            except Exception as err:
                logger.debug("读取会话分槽失败 [%s]: %s", slot_file, err)

        ho = self._empty_handover()
        latest_doc = self.load_latest_handover()
        latest = latest_doc.get("handover", {})
        if latest:
            ho["evolution_goal"] = latest.get("evolution_goal", "")
            ho["decisions"] = list(latest.get("decisions", []))
            ho["constraints_and_pitfalls"] = [
                dict(p) for p in latest.get("constraints_and_pitfalls", []) if p.get("status") == "active"
            ]
            ho["user_preferences"] = list(latest.get("user_preferences", []))
        return {
            "cid": cid,
            "byte_offset": 0,
            "updated_at": 0.0,
            "handover": ho,
            "_inherited_from_track": str(latest_doc.get("active_track") or "default"),
        }

    def _thread_id(self, cid: str) -> str:
        return f"memory:{self.workspace_dir.name}:{cid[:8]}"

    def _index_cold_sqlite(self, cid: str, handover: Dict[str, Any], track_id: str = "default") -> None:
        try:
            ws_name = self.workspace_dir.name
            self.checkpointer.put(
                thread_id=self._thread_id(cid),
                state=handover,
                metadata={"cid": cid, "workspace": str(self.workspace_dir), "track_id": track_id, "goal": handover.get("evolution_goal", "")},
            )
            obs: List[Dict[str, Any]] = []
            anchors = handover.get("in_flight_anchors", {}) or {}
            files = list(anchors.get("modified_files") or [])
            if handover.get("evolution_goal"):
                obs.append({"workspace": ws_name, "track_id": track_id, "cid": cid, "kind": "goal", "title": handover["evolution_goal"][:120], "summary": handover["evolution_goal"][:240], "content": handover["evolution_goal"], "files": files})
            ift = anchors.get("in_flight_task")
            if isinstance(ift, dict) and ift.get("summary"):
                obs.append({"workspace": ws_name, "track_id": track_id, "cid": cid, "kind": f"in_flight_{ift.get('kind', 'task')}", "title": str(ift.get("pending_question") or ift["summary"])[:120], "summary": str(ift["summary"])[:260], "content": json.dumps(ift, ensure_ascii=False), "files": files})
            for d in (handover.get("decisions") or [])[-4:]:
                if isinstance(d, dict) and d.get("summary"):
                    obs.append({"workspace": ws_name, "track_id": track_id, "cid": cid, "kind": "decision", "title": str(d["summary"])[:120], "summary": str(d["summary"])[:240], "content": json.dumps(d, ensure_ascii=False), "files": files})
            for p in (handover.get("constraints_and_pitfalls") or [])[-6:]:
                if isinstance(p, dict) and p.get("status") == "active" and p.get("text"):
                    obs.append({"workspace": ws_name, "track_id": track_id, "cid": cid, "kind": str(p.get("kind") or "pitfall"), "title": str(p["text"])[:120], "summary": str(p["text"])[:240], "content": str(p["text"]), "files": files})
            if obs:
                self.checkpointer.put_observations(obs)
        except Exception as err:
            logger.debug("SQLite 冷库写入异常 [%s]: %s", cid, err)

    def search_observations(self, query: str, track_id: Optional[str] = None, kind: Optional[str] = None, limit: int = 15) -> List[Dict[str, Any]]:
        """L1 渐进检索：FTS5 返回紧凑 obs_id 索引，零全文 Token 膨胀。"""
        return self.checkpointer.search_observations(query=query, workspace=self.workspace_dir.name, track_id=track_id, kind=kind, limit=limit)

    def timeline_observations(self, anchor_obs_id: Optional[str] = None, track_id: Optional[str] = None, cid: Optional[str] = None, before: int = 3, after: int = 3, limit: int = 10) -> List[Dict[str, Any]]:
        """L2 渐进检索：围绕锚点 obs_id 或主题轨展开时间线上下文。"""
        return self.checkpointer.timeline_observations(anchor_obs_id=anchor_obs_id, workspace=self.workspace_dir.name, track_id=track_id, cid=cid, before=before, after=after, limit=limit)

    def get_observations(self, obs_ids: List[str]) -> List[Dict[str, Any]]:
        """L3 渐进检索：仅按需拉取目标 obs_id 完整正文与元数据。"""
        return self.checkpointer.get_observations(obs_ids)

    @staticmethod
    def _merge_with_latest_handover(ho: Dict[str, Any], prev_ho: Dict[str, Any]) -> None:
        """将磁盘最新交接中的决策、活跃踩坑约束与用户偏好无损并入当前会话记忆，防多窗口覆盖。"""
        if not isinstance(prev_ho, dict):
            return

        if not _is_substantive_goal_prompt(ho.get("evolution_goal", "")) and _is_substantive_goal_prompt(prev_ho.get("evolution_goal", "")):
            ho["evolution_goal"] = prev_ho["evolution_goal"]

        cur_decisions = ho.setdefault("decisions", [])
        seen_summaries = {d.get("summary") for d in cur_decisions if isinstance(d, dict) and d.get("summary")}
        merged_decisions: List[Dict[str, Any]] = []
        for d in prev_ho.get("decisions", []) or []:
            if not isinstance(d, dict):
                continue
            s = d.get("summary")
            if s and s in seen_summaries:
                continue
            if d not in merged_decisions and d not in cur_decisions:
                merged_decisions.append(dict(d))
        ho["decisions"] = merged_decisions + cur_decisions

        cur_cp = ho.setdefault("constraints_and_pitfalls", [])
        prev_resolved = {
            p.get("text")
            for p in (prev_ho.get("constraints_and_pitfalls", []) or [])
            if isinstance(p, dict) and p.get("status") == "resolved"
        }
        for p in cur_cp:
            if isinstance(p, dict) and p.get("text") in prev_resolved:
                p["status"] = "resolved"

        resolved_texts = {
            p.get("text") for p in cur_cp if isinstance(p, dict) and p.get("status") == "resolved"
        }
        existing_pairs = {(p.get("text"), p.get("kind")) for p in cur_cp if isinstance(p, dict)}
        extra_cp: List[Dict[str, Any]] = []
        for p in prev_ho.get("constraints_and_pitfalls", []) or []:
            if not isinstance(p, dict) or p.get("status") != "active":
                continue
            txt = p.get("text")
            kind = p.get("kind", "pitfall")
            if not txt or txt in resolved_texts or (txt, kind) in existing_pairs:
                continue
            extra_cp.append(dict(p))
            existing_pairs.add((txt, kind))
        ho["constraints_and_pitfalls"] = extra_cp + cur_cp

        cur_prefs = ho.setdefault("user_preferences", [])
        merged_prefs: List[str] = []
        for pref in (prev_ho.get("user_preferences", []) or []) + cur_prefs:
            if pref and pref not in merged_prefs:
                merged_prefs.append(pref)
        ho["user_preferences"] = merged_prefs

    def _slot_lock(self, cid: str):
        self._ensure_dirs()
        lock_path = self.sessions_dir / f".slot_{_safe_slot_key(cid)}.lock"
        return file_lock(lock_path, blocking=True, timeout=2.0, stale_seconds=15.0)

    def _save_slot_and_latest(self, cid: str, slot_data: Dict[str, Any]) -> bool:
        self._ensure_dirs()
        slot_file = self.sessions_dir / f"{_safe_slot_key(cid)}.json"
        synced_latest = False

        lock_path = self.memory_dir / ".latest_handover.lock"
        with file_lock(lock_path, blocking=True, timeout=2.0, stale_seconds=15.0) as acquired:
            if not acquired:
                logger.warning("跳过 latest_handover 合并写入（跨进程锁忙，仅落盘本地 slot）: %s", cid)
                _atomic_write_json(slot_file, slot_data)
            else:
                synced_latest = True
                cur_track = self._infer_track_id(slot_data["handover"], explicit_track=slot_data.get("track_id"))
                inherited_from = slot_data.pop("_inherited_from_track", None)
                slot_data["track_id"] = cur_track
                prev_latest = self.load_latest_handover()
                prev_rev = int(prev_latest.get("revision", 0) or 0)
                prev_track = str(prev_latest.get("active_track") or "default")
                if inherited_from and inherited_from != cur_track:
                    prev_ho = prev_latest.get("handover", {})
                    if slot_data["handover"].get("evolution_goal") == prev_ho.get("evolution_goal"):
                        slot_data["handover"]["evolution_goal"] = ""
                    prev_dec_sigs = {str(d.get("summary") or "") for d in (prev_ho.get("decisions") or []) if isinstance(d, dict)}
                    prev_pit_sigs = {str(p.get("text") or "") for p in (prev_ho.get("constraints_and_pitfalls") or []) if isinstance(p, dict)}
                    slot_data["handover"]["decisions"] = [
                        d for d in (slot_data["handover"].get("decisions") or [])
                        if not (isinstance(d, dict) and str(d.get("summary") or "") in prev_dec_sigs)
                    ]
                    slot_data["handover"]["constraints_and_pitfalls"] = [
                        p for p in (slot_data["handover"].get("constraints_and_pitfalls") or [])
                        if not (isinstance(p, dict) and str(p.get("text") or "") in prev_pit_sigs)
                    ]
                if prev_latest.get("latest_cid") and prev_latest.get("latest_cid") != cid:
                    if prev_track == cur_track:
                        self._merge_with_latest_handover(slot_data["handover"], prev_latest.get("handover", {}))
                    else:
                        same_track_file = self.tracks_dir / f"{cur_track}.json"
                        if same_track_file.is_file():
                            same_track_prev = self.load_latest_handover(track_id=cur_track)
                            if same_track_prev.get("latest_cid") and same_track_prev.get("latest_cid") != cid:
                                self._merge_with_latest_handover(slot_data["handover"], same_track_prev.get("handover", {}))
                        # 跨主题轨严格隔离，仅共享用户长期偏好，严禁互相覆盖目标与决策
                        cur_prefs = slot_data["handover"].setdefault("user_preferences", [])
                        for pf in (prev_latest.get("handover", {}).get("user_preferences") or []):
                            if pf and pf not in cur_prefs:
                                cur_prefs.append(pf)
                next_revision = prev_rev + 1
                slot_data["revision"] = next_revision

                # 对 decisions 执行版本 TTL 淘汰与活跃上限裁剪（pinned=True 豁免，按 rev 升序保新）
                pinned_decisions: List[Dict[str, Any]] = []
                regular_decisions: List[Dict[str, Any]] = []
                for dec in slot_data["handover"].get("decisions", []) or []:
                    if not isinstance(dec, dict):
                        continue
                    dec_rev = dec.get("rev")
                    if dec_rev is None:
                        dec["rev"] = next_revision
                    if dec.get("pinned") is True:
                        pinned_decisions.append(dec)
                        continue
                    try:
                        age = next_revision - int(dec.get("rev", next_revision))
                    except (TypeError, ValueError):
                        age = 0
                    if age <= DECISION_MAX_AGE_REVISIONS:
                        regular_decisions.append(dec)
                regular_decisions.sort(key=lambda d: int(d.get("rev") or 0))
                remain_cap = max(0, MAX_ACTIVE_DECISIONS - len(pinned_decisions))
                kept_regular = regular_decisions[-remain_cap:] if remain_cap > 0 else []
                slot_data["handover"]["decisions"] = pinned_decisions + kept_regular

                _atomic_write_json(slot_file, slot_data)
                track_payload = {"latest_cid": cid, "track_id": cur_track, "revision": next_revision, "updated_at": slot_data["updated_at"], "handover": slot_data["handover"]}
                _atomic_write_json(self.tracks_dir / f"{cur_track}.json", track_payload)
                tracks_index = dict(prev_latest.get("tracks") or {})
                anc_i = slot_data["handover"].get("in_flight_anchors", {}) or {}
                tracks_index[cur_track] = {"cid": cid[:8], "updated_at": slot_data["updated_at"], "goal": str(slot_data["handover"].get("evolution_goal") or "")[:80], "in_flight_summary": str((anc_i.get("in_flight_task") or {}).get("summary") or anc_i.get("next_step") or "")[:140]}
                latest_payload = {
                    "latest_cid": cid,
                    "active_track": cur_track,
                    "tracks": tracks_index,
                    "revision": next_revision,
                    "updated_at": slot_data["updated_at"],
                    "handover": slot_data["handover"],
                }
                _atomic_write_json(self.latest_file, latest_payload)

        self._index_cold_sqlite(cid, slot_data["handover"], track_id=slot_data.get("track_id", "default"))
        if synced_latest and (int(slot_data.get("revision") or 0) % 5 == 0):
            try:
                self.prune_stale_sessions(active_cid=cid)
            except Exception as err:
                logger.debug("过期会话分槽自清理跳过: %s", err)
        return synced_latest

    def prune_stale_sessions(
        self,
        max_keep: int = MAX_HOT_SESSION_SLOTS,
        max_age_days: int = SESSION_RETENTION_DAYS,
        active_cid: str = "",
    ) -> Dict[str, int]:
        """自动瘦身热目录 sessions/ 中的过期分槽与残余陈旧锁文件（不影响 SQLite 冷库全量历史）。"""
        removed_slots = 0
        removed_locks = 0
        if not self.sessions_dir.is_dir():
            return {"removed_slots": 0, "removed_locks": 0}

        now = time.time()
        age_cutoff = now - max(1, int(max_age_days)) * 86400
        protected: set = set()
        if active_cid:
            protected.add(_safe_slot_key(active_cid))
        try:
            latest_doc = self.load_latest_handover()
            latest_cid = str(latest_doc.get("latest_cid") or "")
            if latest_cid:
                protected.add(_safe_slot_key(latest_cid))
            for tr_info in (latest_doc.get("tracks") or {}).values():
                if isinstance(tr_info, dict) and tr_info.get("cid"):
                    protected.add(_safe_slot_key(str(tr_info["cid"])))
        except Exception as exc:
            logger.debug("prune_old_sessions 读取最新接力保护集失败: %s", exc)

        json_files = sorted(
            self.sessions_dir.glob("*.json"),
            key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
            reverse=True,
        )
        hard_cap = max(max_keep * 2, max_keep + 8)
        for idx, jf in enumerate(json_files):
            if jf.stem in protected:
                continue
            try:
                mtime = jf.stat().st_mtime
            except OSError:
                continue
            if (idx >= max_keep and mtime < age_cutoff) or idx >= hard_cap:
                try:
                    jf.unlink()
                    removed_slots += 1
                except OSError as exc:
                    logger.debug("prune_old_sessions 清理旧会话槽位失败 %s: %s", jf.name, exc)

        remaining_stems = {p.stem for p in self.sessions_dir.glob("*.json")}
        for lf in self.sessions_dir.glob(".slot_*.lock"):
            stem = lf.stem[len(".slot_"):] if lf.stem.startswith(".slot_") else ""
            if stem in protected:
                continue
            try:
                age = now - lf.stat().st_mtime
            except OSError:
                continue
            if age > 60.0 and stem not in remaining_stems:
                try:
                    lf.unlink()
                    removed_locks += 1
                except OSError as exc:
                    logger.debug("prune_old_sessions 清理孤儿锁文件失败 %s: %s", lf.name, exc)

        return {"removed_slots": removed_slots, "removed_locks": removed_locks}

    def search_memory(self, query: str, limit: int = 20) -> List[Dict[str, Any]]:
        """通过 IncrementalCheckpointer 冷库按关键词反查历史记忆。"""
        if not query or not query.strip():
            return []
        hits: List[Dict[str, Any]] = []
        raw_hits = self.checkpointer.search(
            query=query.strip(),
            thread_prefix=f"memory:{self.workspace_dir.name}:",
            limit=limit,
        )
        for item in raw_hits:
            meta = item.get("metadata") or {}
            hits.append(
                {
                    "cid": meta.get("cid") or item.get("thread_id", ""),
                    "checkpoint_id": item.get("checkpoint_id", ""),
                    "updated_at": item.get("timestamp", 0.0),
                    "created_at": item.get("created_at", ""),
                    "handover": item.get("state", {}),
                }
            )
        if not hits and self.sessions_dir.is_dir():
            q_lower = query.strip().lower()
            for sf in sorted(self.sessions_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
                try:
                    raw = sf.read_text(encoding="utf-8")
                    if q_lower in raw.lower():
                        slot = json.loads(raw)
                        hits.append(
                            {
                                "cid": slot.get("cid", sf.stem),
                                "checkpoint_id": "slot",
                                "updated_at": slot.get("updated_at", 0.0),
                                "created_at": "",
                                "handover": slot.get("handover", {}),
                            }
                        )
                        if len(hits) >= limit:
                            break
                except Exception as err:
                    logger.debug("兜底检索分槽异常 [%s]: %s", sf, err)
        return hits

    @staticmethod
    def _collect_artifacts(art_path: Path, existing: List[str]) -> None:
        if art_path.is_dir():
            for md in sorted(art_path.glob("*.md")):
                if md.name not in existing:
                    existing.append(md.name)

    def sync_memory(
        self,
        cid: Optional[str] = None,
        artifact_dir: Optional[Union[Path, str]] = None,
        goal: Optional[str] = None,
        decisions: Optional[List[Dict[str, Any]]] = None,
        constraints: Optional[List[str]] = None,
        pitfalls: Optional[List[str]] = None,
        modified_files: Optional[List[str]] = None,
        symbols: Optional[List[str]] = None,
        next_step: Optional[str] = None,
        verified_facts: Optional[List[Dict[str, Any]]] = None,
        unverified_notes: Optional[List[str]] = None,
        preferences: Optional[List[str]] = None,
        resolve_items: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """写入/更新 6 槽位结构化交接记忆，执行密钥脱敏、真伪隔离与冷热双写。"""
        eff_cid = (cid or os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "default-session").strip()
        with self._slot_lock(eff_cid) as acquired:
            if not acquired:
                logger.warning("sync_memory 获取槽位锁超时，跳过并发写以防覆写: %s", eff_cid)
                fallback = self._load_slot(eff_cid)
                fallback["skipped"] = True
                fallback["reason"] = "slot_lock_busy"
                return fallback
            return self._sync_memory_locked(
                eff_cid=eff_cid,
                artifact_dir=artifact_dir,
                goal=goal,
                decisions=decisions,
                constraints=constraints,
                pitfalls=pitfalls,
                modified_files=modified_files,
                symbols=symbols,
                next_step=next_step,
                verified_facts=verified_facts,
                unverified_notes=unverified_notes,
                preferences=preferences,
                resolve_items=resolve_items,
            )

    def _sync_memory_locked(
        self,
        eff_cid: str,
        artifact_dir: Optional[Union[Path, str]] = None,
        goal: Optional[str] = None,
        decisions: Optional[List[Dict[str, Any]]] = None,
        constraints: Optional[List[str]] = None,
        pitfalls: Optional[List[str]] = None,
        modified_files: Optional[List[str]] = None,
        symbols: Optional[List[str]] = None,
        next_step: Optional[str] = None,
        verified_facts: Optional[List[Dict[str, Any]]] = None,
        unverified_notes: Optional[List[str]] = None,
        preferences: Optional[List[str]] = None,
        resolve_items: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        slot = self._load_slot(eff_cid)
        ho = slot["handover"]

        if goal:
            ho["evolution_goal"] = redact_secrets(goal)

        if decisions:
            existing_by_summary = {d.get("summary"): idx for idx, d in enumerate(ho["decisions"]) if d.get("summary")}
            for dec in decisions:
                clean_dec = _redact_obj(dec)
                if isinstance(clean_dec, dict) and clean_dec.get("summary") in existing_by_summary:
                    ho["decisions"][existing_by_summary[clean_dec["summary"]]] = clean_dec
                else:
                    ho["decisions"].append(clean_dec)

        if resolve_items:
            for item in ho["constraints_and_pitfalls"]:
                text = item.get("text", "")
                if any(kw and kw in text for kw in resolve_items):
                    item["status"] = "resolved"
            ho["decisions"] = [
                d for d in ho["decisions"]
                if not (isinstance(d, dict) and any(kw and kw in str(d.get("summary", "")) for kw in resolve_items))
            ]

        existing_active = {
            (p.get("text"), p.get("kind"))
            for p in ho["constraints_and_pitfalls"]
            if p.get("status") == "active"
        }
        if constraints:
            for c in constraints:
                rc = redact_secrets(c)
                if (rc, "constraint") not in existing_active:
                    ho["constraints_and_pitfalls"].append({"text": rc, "kind": "constraint", "status": "active"})
                    existing_active.add((rc, "constraint"))
        if pitfalls:
            for p in pitfalls:
                rp = redact_secrets(p)
                if (rp, "pitfall") not in existing_active:
                    ho["constraints_and_pitfalls"].append({"text": rp, "kind": "pitfall", "status": "active"})
                    existing_active.add((rp, "pitfall"))

        anchors = ho["in_flight_anchors"]
        cleaned_existing: List[str] = []
        for ef in anchors.get("modified_files", []):
            cef = _normalize_and_filter_file_path(ef)
            if cef and cef not in cleaned_existing:
                cleaned_existing.append(cef)
        anchors["modified_files"] = cleaned_existing

        if modified_files:
            for f in modified_files:
                rf = _normalize_and_filter_file_path(f)
                if rf and rf not in anchors["modified_files"]:
                    anchors["modified_files"].append(rf)
        if symbols:
            for s in symbols:
                rs = redact_secrets(s)
                if rs and rs not in anchors["symbols"]:
                    anchors["symbols"].append(rs)
        if next_step:
            anchors["next_step"] = redact_secrets(next_step)
            anchors["next_step_source"] = "explicit"

        art_path = Path(artifact_dir) if artifact_dir else (self.brain_dir / eff_cid)
        self._collect_artifacts(art_path, anchors["artifacts"])

        if verified_facts:
            for vf in verified_facts:
                if isinstance(vf, dict) and vf.get("verified", True) is False:
                    note = redact_secrets(vf.get("fact", str(vf)))
                    if note not in ho["pending_or_unverified"]:
                        ho["pending_or_unverified"].append(note)
                else:
                    clean_vf = _redact_obj(vf)
                    if clean_vf not in ho["verified_facts"]:
                        ho["verified_facts"].append(clean_vf)

        if unverified_notes:
            for note in unverified_notes:
                rn = redact_secrets(note)
                if rn and rn not in ho["pending_or_unverified"]:
                    ho["pending_or_unverified"].append(rn)

        if preferences:
            for pref in preferences:
                rp = redact_secrets(pref)
                if rp and rp not in ho["user_preferences"]:
                    ho["user_preferences"].append(rp)

        slot["cid"] = eff_cid
        slot["updated_at"] = time.time()
        self._save_slot_and_latest(eff_cid, slot)
        return slot

    def capture_stop_delta(
        self,
        cid: Optional[str] = None,
        transcript_path: Optional[Union[Path, str]] = None,
        artifact_dir: Optional[Union[Path, str]] = None,
    ) -> Dict[str, Any]:
        """Stop Hook 专用 O(Delta) 字节游标增量提取，严格隔离受派发子代理。"""
        if os.environ.get("AGY_SUBAGENT_ACTIVE", "").strip() in ("1", "true", "TRUE"):
            return {"captured": False, "reason": "subagent_env"}

        eff_cid = (cid or os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "default-session").strip()
        t_path = Path(transcript_path) if transcript_path else (
            self.brain_dir / eff_cid / ".system_generated" / "logs" / "transcript.jsonl"
        )
        if not t_path.is_file():
            return {"captured": False, "reason": "no_transcript"}

        with self._slot_lock(eff_cid) as acquired:
            if not acquired:
                return {"captured": False, "reason": "slot_lock_busy", "cid": eff_cid}
            return self._capture_stop_delta_locked(eff_cid=eff_cid, t_path=t_path, artifact_dir=artifact_dir)

    def _capture_stop_delta_locked(
        self,
        eff_cid: str,
        t_path: Path,
        artifact_dir: Optional[Union[Path, str]] = None,
    ) -> Dict[str, Any]:
        slot_file = self.sessions_dir / f"{_safe_slot_key(eff_cid)}.json"
        existing_slot = None
        if slot_file.is_file():
            try:
                existing_slot = json.loads(_fs_safe_read_text(slot_file, encoding="utf-8"))
            except Exception as err:
                logger.debug("读取增量游标分槽失败 [%s]: %s", slot_file, err)

        offset = int(existing_slot.get("byte_offset", 0)) if isinstance(existing_slot, dict) else 0
        file_size = t_path.stat().st_size
        if file_size < offset:
            offset = 0

        if file_size == offset and existing_slot is not None:
            return {"captured": False, "reason": "no_delta", "byte_offset": offset, "cid": eff_cid}

        with t_path.open("rb") as f:
            f.seek(offset)
            chunk = f.read()
            new_offset = f.tell()

        # 防半行截断：若末尾无换行符且尾段非完整 JSON，则回退游标至最后一个换行符，留待下次消费
        if chunk and not chunk.endswith(b"\n"):
            last_nl = chunk.rfind(b"\n")
            tail_bytes = chunk[last_nl + 1:]
            if tail_bytes.strip():
                try:
                    json.loads(tail_bytes.decode("utf-8"))
                except Exception:
                    chunk = chunk[:last_nl + 1] if last_nl >= 0 else b""
                    new_offset = offset + len(chunk)
                    if not chunk:
                        return {"captured": False, "reason": "incomplete_line", "byte_offset": offset, "cid": eff_cid}

        lines = chunk.decode("utf-8", errors="replace").splitlines()
        has_user_input = False
        new_prompts: List[str] = []
        new_files: List[str] = []
        last_assistant_raw = ""
        last_ask_question_task: Optional[Dict[str, Any]] = None

        for line in lines:
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except Exception as err:
                logger.debug("跳过非合法 JSON transcript 行: %s", err)
                continue
            ev_type = ev.get("type", "")
            if ev_type == "USER_INPUT":
                has_user_input = True
                last_ask_question_task = None
                prompt = redact_secrets(_extract_user_request(ev.get("content", "")))
                if prompt:
                    new_prompts.append(prompt)
            elif ev_type == "PLANNER_RESPONSE":
                last_ask_question_task = None
                raw_resp = ev.get("content") or ev.get("text") or ev.get("response") or ""
                if isinstance(raw_resp, str) and raw_resp.strip():
                    last_assistant_raw = raw_resp
            for tc in ev.get("tool_calls", []) or []:
                if not isinstance(tc, dict):
                    continue
                tc_name = str(tc.get("name") or "").strip().lower()
                args = tc.get("args", {}) or {}
                if tc_name == "ask_question" and isinstance(args, dict):
                    aq_task = _extract_ask_question_task(args)
                    if aq_task:
                        last_ask_question_task = aq_task
                    continue
                if tc_name and tc_name not in _MUTATION_TOOL_NAMES:
                    continue
                if isinstance(args, dict):
                    for key in ("Path", "TargetFile", "AbsolutePath", "path", "file"):
                        nf = _normalize_and_filter_file_path(args.get(key))
                        if nf:
                            new_files.append(nf)

        if not has_user_input and offset == 0:
            return {"captured": False, "reason": "subagent_no_user_input"}

        slot = existing_slot if isinstance(existing_slot, dict) else self._load_slot(eff_cid)
        ho = slot["handover"]
        substantive_prompts: List[str] = []
        if new_prompts:
            ho["user_prompts_tail"].extend(new_prompts)
            ho["user_prompts_tail"] = ho["user_prompts_tail"][-8:]
            substantive_prompts = [p for p in new_prompts if _is_substantive_goal_prompt(p)]
            if substantive_prompts:
                ho["evolution_goal"] = substantive_prompts[-1]
            elif not _is_substantive_goal_prompt(ho.get("evolution_goal", "")):
                prev_goal = self.load_latest_handover().get("handover", {}).get("evolution_goal", "")
                if _is_substantive_goal_prompt(prev_goal):
                    ho["evolution_goal"] = prev_goal

        anchors = ho["in_flight_anchors"]
        cleaned_existing: List[str] = []
        for ef in anchors.get("modified_files", []):
            cef = _normalize_and_filter_file_path(ef)
            if cef and cef not in cleaned_existing:
                cleaned_existing.append(cef)
        anchors["modified_files"] = cleaned_existing
        for nf in new_files:
            if nf and nf not in anchors["modified_files"]:
                anchors["modified_files"].append(nf)

        ift = _extract_in_flight_task(last_assistant_raw) if last_assistant_raw else None
        if last_ask_question_task and (not ift or ift.get("kind") == "question"):
            ift = last_ask_question_task
        if ift:
            anchors["in_flight_task"] = ift
        elif last_assistant_raw:
            anchors.pop("in_flight_task", None)
        tail_summary = _extract_assistant_tail_summary(last_assistant_raw) if last_assistant_raw else ""
        if tail_summary:
            anchors["last_assistant_tail"] = tail_summary
            if not new_files and (not anchors.get("next_step") or anchors.get("next_step_source") != "explicit"):
                anchors["next_step"] = f"[上轮答复] {tail_summary}"
                anchors["next_step_source"] = "assistant_tail"

        art_path = Path(artifact_dir) if artifact_dir else (self.brain_dir / eff_cid)
        self._collect_artifacts(art_path, anchors["artifacts"])

        non_state_new_files = [
            nf for nf in new_files
            if os.path.basename(str(nf or "").replace("\\", "/").strip()).lower() != "state.md"
        ]
        slot["cid"] = eff_cid
        slot["byte_offset"] = new_offset
        slot["updated_at"] = time.time()
        self._save_slot_and_latest(eff_cid, slot)
        return {
            "captured": True,
            "byte_offset": new_offset,
            "cid": eff_cid,
            "has_file_mutations": bool(non_state_new_files),
            "pure_chat_only": bool(not non_state_new_files and not substantive_prompts),
        }

    def format_handover_summary(self, max_chars: int = 1200) -> str:
        """格式化 6 槽位结构化交接摘要：焦点与在途断点优先，紧凑预算下按槽分摊防截断。"""
        latest = self.load_latest_handover()
        ho = latest.get("handover", {})
        parts: List[str] = []
        compact = max_chars <= 700

        def _clip(text: str, limit: int) -> str:
            s = str(text or "").strip()
            return s if not compact or len(s) <= limit else s[: limit - 1].rstrip() + "…"

        if ho.get("evolution_goal"):
            parts.append(f"🎯 焦点演进: {_clip(ho['evolution_goal'], 90)}")

        anchors = ho.get("in_flight_anchors", {})
        if anchors.get("modified_files") or anchors.get("symbols") or anchors.get("next_step"):
            files_str = ",".join(anchors.get("modified_files", [])[-4:])
            syms_str = ",".join(anchors.get("symbols", [])[-4:])
            next_str = _clip(anchors.get("next_step", ""), 110)
            parts.append(f"📍 断点: files={files_str} symbols={syms_str} next={next_str}")

        ift = anchors.get("in_flight_task")
        if isinstance(ift, dict) and ift.get("status") == "awaiting_user" and ift.get("summary"):
            parts.append(f"📝 在途任务({ift.get('kind', 'task')}): {_clip(ift['summary'], 180 if compact else 280)}")

        if ho.get("decisions"):
            dec_limit = 2 if compact else 3
            dec_strs = [
                _clip(
                    f"{d.get('summary', '')}(否决:{','.join(d.get('rejected', []))})"
                    if d.get("rejected")
                    else d.get("summary", ""),
                    80,
                )
                for d in ho["decisions"][-dec_limit:]
            ]
            parts.append(f"🧭 关键决策: {'; '.join(dec_strs)}")

        active_cp = [
            _clip(p["text"], 80)
            for p in ho.get("constraints_and_pitfalls", [])
            if p.get("status") == "active"
        ]
        if active_cp:
            cp_limit = 2 if compact else 4
            parts.append(f"⚠️ 约束/踩坑: {'; '.join(active_cp[-cp_limit:])}")

        if anchors.get("artifacts"):
            parts.append(f"📄 工件: {','.join(anchors['artifacts'][-3:])}")
        if ho.get("verified_facts"):
            vf_strs = [
                _clip(vf.get("fact", str(vf)) if isinstance(vf, dict) else str(vf), 70)
                for vf in ho["verified_facts"][-2:]
            ]
            parts.append(f"✅ 已验证: {'; '.join(vf_strs)}")
        if ho.get("pending_or_unverified"):
            parts.append(f"⏳ 待验证: {'; '.join(_clip(x, 60) for x in ho['pending_or_unverified'][-2:])}")
        if ho.get("user_preferences"):
            parts.append(f"💡 偏好: {'; '.join(_clip(x, 50) for x in ho['user_preferences'][-3:])}")

        text = "\n".join(parts)
        return text[:max_chars]

    def format_tail_only_summary(self, max_chars: int = 360) -> str:
        """极简末轮接力摘要（用于纯问答/刷题场景，零多余热层与冷库 I/O）。"""
        ho = self.load_latest_handover().get("handover", {})
        parts: List[str] = []
        anchors = ho.get("in_flight_anchors", {})
        ift = anchors.get("in_flight_task")
        if isinstance(ift, dict) and ift.get("summary"):
            parts.append(f"📝 在途任务({ift.get('kind', 'task')}): {ift['summary']}")
        else:
            tail_next = anchors.get("last_assistant_tail") or anchors.get("next_step") or ""
            if tail_next:
                parts.append(f"💬 末轮接力: {tail_next}")
        prompts_tail = ho.get("user_prompts_tail") or []
        if prompts_tail:
            parts.append(f"🗣️ 近期提问: {' | '.join(prompts_tail[-2:])}")
        if ho.get("user_preferences"):
            parts.append(f"💡 偏好: {'; '.join(ho['user_preferences'][-2:])}")
        return "\n".join(parts)[:max_chars]

    def recall_cold_memory_for_prompt(self, prompt: str, max_chars: int = 400) -> str:
        """按用户输入抽取 1~3 个关键词从 SQLite 冷库召回历史命中摘要（受控预算 <=400 字）。"""
        if not prompt or not prompt.strip():
            return ""
        raw_tokens = re.findall(r"[a-zA-Z0-9_.-]{3,}|[\u4e00-\u9fff]{2,6}", prompt)
        stop_words = {"之前", "上次", "以前", "历史", "为什么", "当初", "这个", "那个", "怎么", "什么"}
        keywords = [t for t in raw_tokens if t not in stop_words][:3]
        if not keywords:
            return ""
        seen_goals: List[str] = []
        lines: List[str] = []
        for kw in keywords:
            for obs_hit in self.search_observations(kw, limit=2):
                label = f"[{obs_hit.get('obs_id', '')}/{obs_hit.get('track_id', '')}] {obs_hit.get('title', '')}"
                if label and label not in seen_goals:
                    seen_goals.append(label)
                    lines.append(f"- {label}")
            if len(lines) >= 3:
                break
            for hit in self.search_memory(kw, limit=2):
                ho_hit = hit.get("handover") or {}
                goal = str(ho_hit.get("evolution_goal") or "").strip()
                cid_s = str(hit.get("cid") or "")[:8]
                label = f"[{cid_s}] {goal}" if cid_s and goal else (goal or cid_s)
                if label and label not in seen_goals:
                    seen_goals.append(label)
                    lines.append(f"- {label}")
            if len(lines) >= 3:
                break
        if not lines:
            return ""
        return ("🧊 [冷库历史召回]\n" + "\n".join(lines))[:max_chars]

    def format_session_start_injection(
        self,
        current_cid: Optional[str] = None,
        max_chars: int = 1450,
        mode: Optional[str] = None,
    ) -> str:
        """为 SessionStart Hook 生成按工作类型分治的高保真交接注入块与并行窗口提醒。"""
        ho = self.load_latest_handover().get("handover", {})
        eff_mode = mode or resolve_memory_read_mode(ho)
        extra_lines: List[str] = []

        if self.sessions_dir.is_dir():
            cur_short = current_cid[:8] if current_cid else ""
            others = [
                f.stem
                for f in sorted(self.sessions_dir.glob("*.json"))
                if not cur_short or f.stem != cur_short
            ]
            if len(others) >= 2:
                extra_lines.append(f"🔀 并行活跃会话: {', '.join(others[:4])}")

        footer = "🔍 冷库反查: `python -m agy_builder.gatekeeper memory search <关键词>`"
        extra_block = "\n".join(extra_lines)
        overhead = len(footer) + 1 + (len(extra_block) + 1 if extra_block else 0)
        body_budget = max(160, max_chars - overhead)
        if eff_mode == MEMORY_MODE_TAIL_ONLY:
            body = self.format_tail_only_summary(max_chars=min(400, body_budget))
        else:
            body = self.format_handover_summary(max_chars=body_budget)
        segments = [s for s in (body, extra_block) if s]
        combined_body = "\n".join(segments)

        if not combined_body:
            return ""

        avail = max(0, max_chars - len(footer) - 1)
        if len(combined_body) > avail:
            combined_body = combined_body[:avail]
        return f"{combined_body}\n{footer}"
