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
    r"^(?:我?选(?:择)?|答案(?:是)?|就选)?\s*(?:[A-Fa-f]|第?[一二三四五六1-6]个?)(?:选项)?$",
    re.IGNORECASE,
)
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

MEMORY_MODE_TAIL_ONLY = "tail_only"
MEMORY_MODE_STRUCTURED_HOT = "structured_hot"
MEMORY_MODE_DEEP_COLD_RECALL = "deep_cold_recall"

_COLD_RECALL_TRIGGER_RE = re.compile(
    r"(?:之前|上次|以前|历史|伏笔|时间线|为什么当初|否决过|回滚|之前怎么修|回忆|前文|最早)",
    re.IGNORECASE,
)
_QUIZ_OPTION_LINE_RE = re.compile(r"(?:^|\n)\s*[A-Da-d1-4][.、)\s]")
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


def _extract_assistant_tail_summary(raw_content: str, max_chars: int = 180) -> str:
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

    tail_window = text[-600:]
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


def _atomic_write_json(path: Path, data: Any) -> None:
    """原子写入 JSON 文件，使用进程/线程唯一临时名并对 Windows 并发写锁退避重试。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    last_err: Optional[Exception] = None
    for attempt in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.02 * (attempt + 1))
    try:
        if tmp_path.exists():
            tmp_path.unlink()
    except OSError as unlink_err:
        logger.debug("清理原子写临时文件失败 [%s]: %s", tmp_path, unlink_err)
    if last_err is not None:
        raise last_err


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
        self.checkpoints_dir.mkdir(parents=True, exist_ok=True)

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

    def load_latest_handover(self) -> Dict[str, Any]:
        """O(1) 读取热层交接记忆。"""
        if self.latest_file.is_file():
            try:
                data = json.loads(self.latest_file.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("handover"), dict):
                    return data
            except Exception as err:
                logger.debug("读取 latest_handover.json 失败 [%s]: %s", self.latest_file, err)
        return {"latest_cid": "", "updated_at": 0.0, "handover": self._empty_handover()}

    def _load_slot(self, cid: str) -> Dict[str, Any]:
        slot_file = self.sessions_dir / f"{cid[:8]}.json"
        if slot_file.is_file():
            try:
                data = json.loads(slot_file.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("handover"), dict):
                    return data
            except Exception as err:
                logger.debug("读取会话分槽失败 [%s]: %s", slot_file, err)

        ho = self._empty_handover()
        latest = self.load_latest_handover().get("handover", {})
        if latest:
            ho["evolution_goal"] = latest.get("evolution_goal", "")
            ho["decisions"] = list(latest.get("decisions", []))
            ho["constraints_and_pitfalls"] = [
                dict(p) for p in latest.get("constraints_and_pitfalls", []) if p.get("status") == "active"
            ]
            ho["user_preferences"] = list(latest.get("user_preferences", []))
        return {"cid": cid, "byte_offset": 0, "updated_at": 0.0, "handover": ho}

    def _thread_id(self, cid: str) -> str:
        return f"memory:{self.workspace_dir.name}:{cid[:8]}"

    def _index_cold_sqlite(self, cid: str, handover: Dict[str, Any]) -> None:
        try:
            self.checkpointer.put(
                thread_id=self._thread_id(cid),
                state=handover,
                metadata={
                    "cid": cid,
                    "workspace": str(self.workspace_dir),
                    "goal": handover.get("evolution_goal", ""),
                },
            )
        except Exception as err:
            logger.debug("SQLite 冷库写入异常 [%s]: %s", cid, err)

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
        lock_path = self.sessions_dir / f".slot_{cid[:8]}.lock"
        return file_lock(lock_path, blocking=True, timeout=2.0, stale_seconds=15.0)

    def _save_slot_and_latest(self, cid: str, slot_data: Dict[str, Any]) -> None:
        self._ensure_dirs()
        slot_file = self.sessions_dir / f"{cid[:8]}.json"

        lock_path = self.memory_dir / ".latest_handover.lock"
        with file_lock(lock_path, blocking=True, timeout=2.0, stale_seconds=15.0) as acquired:
            if not acquired:
                logger.debug("跳过 latest_handover 合并写入（跨进程锁忙，仅落盘本地 slot）: %s", cid)
                _atomic_write_json(slot_file, slot_data)
            else:
                prev_latest = self.load_latest_handover()
                prev_rev = int(prev_latest.get("revision", 0) or 0)
                if prev_latest.get("latest_cid") and prev_latest.get("latest_cid") != cid:
                    self._merge_with_latest_handover(slot_data["handover"], prev_latest.get("handover", {}))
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
                latest_payload = {
                    "latest_cid": cid,
                    "revision": next_revision,
                    "updated_at": slot_data["updated_at"],
                    "handover": slot_data["handover"],
                }
                _atomic_write_json(self.latest_file, latest_payload)

        self._index_cold_sqlite(cid, slot_data["handover"])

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
        with self._slot_lock(eff_cid):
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

        with self._slot_lock(eff_cid):
            return self._capture_stop_delta_locked(eff_cid=eff_cid, t_path=t_path, artifact_dir=artifact_dir)

    def _capture_stop_delta_locked(
        self,
        eff_cid: str,
        t_path: Path,
        artifact_dir: Optional[Union[Path, str]] = None,
    ) -> Dict[str, Any]:
        slot_file = self.sessions_dir / f"{eff_cid[:8]}.json"
        existing_slot = None
        if slot_file.is_file():
            try:
                existing_slot = json.loads(slot_file.read_text(encoding="utf-8"))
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

        lines = chunk.decode("utf-8", errors="replace").splitlines()
        has_user_input = False
        new_prompts: List[str] = []
        new_files: List[str] = []
        last_assistant_raw = ""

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
                prompt = redact_secrets(_extract_user_request(ev.get("content", "")))
                if prompt:
                    new_prompts.append(prompt)
            elif ev_type == "PLANNER_RESPONSE":
                raw_resp = ev.get("content") or ev.get("text") or ev.get("response") or ""
                if isinstance(raw_resp, str) and raw_resp.strip():
                    last_assistant_raw = raw_resp
            for tc in ev.get("tool_calls", []) or []:
                if not isinstance(tc, dict):
                    continue
                tc_name = str(tc.get("name") or "").strip().lower()
                if tc_name and tc_name not in _MUTATION_TOOL_NAMES:
                    continue
                args = tc.get("args", {}) or {}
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
