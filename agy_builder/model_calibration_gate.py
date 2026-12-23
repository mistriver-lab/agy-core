"""SPEC-40: 个性化与专业化双速选模校准引擎与严重失配即停门禁 (Pure Stdlib, < 5ms Hot Path)."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .model_orchestrator import ModelOrchestrator
from .routing_patterns import MICRO_L1_OVERRIDE_RE as _MICRO_L1_OVERRIDE_RE

logger = logging.getLogger(__name__)

VALID_SOURCE_LEVELS = frozenset({"A_official", "B_pro_feedback", "A_personal_empirical"})
VALID_TIERS = frozenset({"L1", "L2", "L3", "L4", "IMG"})
VALID_THINKING_LEVELS = frozenset({"low", "medium", "high", "extra"})

_TIER_TO_RANK: Dict[str, int] = {
    "L1": 1,
    "IMG": 1,
    "L2": 2,
    "L3": 3,
    "L4": 4,
}

_THINKING_TO_RANK: Dict[str, int] = {"low": 1, "medium": 2, "high": 3, "extra": 4}

_HEAVY_DEV_GUARD_RE = re.compile(
    r"(?:重构|排查|死锁|泄漏|崩溃|架构|设计|实现|优化|迁移|竞态|审查|体检|标书|多模块|跨文件|fallback|race\s+condition|deadlock|memory\s+leak|refactor|debug|audit)",
    re.IGNORECASE,
)

_SESSION_CLOSING_MICRO_RE = re.compile(
    r"(?:看下?日志|跑下?测试|更新\s*state\.md|查\s*ci|看状态|改版本号|下载\s*ipa)",
    re.IGNORECASE,
)

_CONTINUATION_ACK_RE = re.compile(
    r"^(?:来吧|继续|好的|好|行|可以|确认|开始|执行|没问题|同意|通过|ok|yes|go|proceed|continue|run|do it)[。！!.,，\s]*$",
    re.IGNORECASE,
)

_COLLOQUIAL_BUG_RE = re.compile(
    r"(?:卡顿|卡段|掉帧|适配|未解决|没解决|没办法|没反应|载入.{0,4}慢|加载.{0,4}慢|很慢|"
    r"登录|扫码|授权|动画|封面|黑框|错位|重叠|不显示|失效|打不开|放不了|播不了|播放不了|换源)",
    re.IGNORECASE,
)

_MULTI_ISSUE_SEQ_RE = re.compile(r"(?:第一个|第二个|第三个|然后|还有|另外|以及|其次|最后)")

_UPLOADED_IMAGES_RE = re.compile(r"uploaded\s+(\d+)\s+image", re.IGNORECASE)

_IMAGE_FILE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic"})


def _detect_colloquial_multi_bug(text: str, files: Optional[List[str]] = None) -> Optional[str]:
    """识别口语化多 Bug 反馈或多截图输入（规避缺乏书面工程词导致误判为 L1/IMG）。"""
    img_count = 0
    if files:
        for item in files:
            name = str(item or "").strip().lower()
            if Path(name).suffix in _IMAGE_FILE_EXTS:
                img_count += 1
    m = _UPLOADED_IMAGES_RE.search(text)
    if m:
        img_count = max(img_count, int(m.group(1)))

    bug_hits = len({hit.group(0).lower() for hit in _COLLOQUIAL_BUG_RE.finditer(text)})
    seq_hits = len(_MULTI_ISSUE_SEQ_RE.findall(text))

    reasons: List[str] = []
    if img_count >= 2:
        reasons.append(f"多截图({img_count}张)")
    if bug_hits >= 3:
        reasons.append(f"口语故障词({bug_hits}项)")
    elif len(text) >= 60 and bug_hits >= 2 and seq_hits >= 2:
        reasons.append(f"多问题枚举(故障{bug_hits}项/并列{seq_hits}处)")
    return "、".join(reasons) if reasons else None


def _build_fast_research_query(text: str) -> str:
    """过滤超长口语碎句，仅在具备明确可检索特征时生成 fast_research_query。"""
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) < 8:
        return ""
    seq_hits = len(_MULTI_ISSUE_SEQ_RE.findall(compact))
    has_tech_token = bool(re.search(r"[A-Za-z]{3,}", compact))
    if len(compact) > 50 and (seq_hits >= 2 or not has_tech_token):
        return ""
    snippet = compact[:40].strip()
    return f"Google Antigravity Gemini 4 Neon Hydrogen Carbon best model for {snippet}"


def _resolve_home() -> Path:
    """解析用户主目录，优先尊重测试注入的 USERPROFILE / HOME。"""
    env_home = os.environ.get("USERPROFILE") or os.environ.get("HOME")
    if env_home:
        try:
            return Path(env_home).expanduser().resolve()
        except OSError:
            return Path(env_home)
    return Path.home().resolve()


def get_seed_registry_path() -> Path:
    """返回随代码包/发布快照分发的种子校准账本路径。"""
    return Path(__file__).resolve().parent.parent / ".agents" / "knowledge" / "model_calibration_registry.json"


def get_global_registry_path(home: Optional[Path] = None) -> Path:
    """返回全局持久化校准账本路径 (~/.gemini/antigravity/knowledge/model_calibration_registry.json)。"""
    base = Path(home).resolve() if home is not None else _resolve_home()
    return base / ".gemini" / "antigravity" / "knowledge" / "model_calibration_registry.json"


def sync_calibration_registry_to_global(
    seed_path: Optional[Path] = None,
    global_path: Optional[Path] = None,
) -> Path:
    """将种子校准账本按 task_id 合并同步至全局持久化路径，保留用户动态追加与更新的词条。"""
    src = Path(seed_path).resolve() if seed_path is not None else get_seed_registry_path()
    dst = Path(global_path).resolve() if global_path is not None else get_global_registry_path()

    seed_data: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "official_doc_synced_at": datetime.now().strftime("%Y-%m-%d"),
        "entries": [],
    }
    if src.is_file():
        try:
            loaded = json.loads(src.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                seed_data.update(loaded)
        except (OSError, ValueError) as exc:
            logger.debug("读取种子模型校准账本异常 [%s]: %s", src, exc)

    existing_entries_by_id: Dict[str, Dict[str, Any]] = {}
    existing_order: List[str] = []
    if dst.is_file():
        try:
            loaded_dst = json.loads(dst.read_text(encoding="utf-8-sig"))
            if isinstance(loaded_dst, dict):
                for item in loaded_dst.get("entries", []):
                    if isinstance(item, dict) and item.get("task_id"):
                        tid = str(item["task_id"])
                        existing_entries_by_id[tid] = item
                        existing_order.append(tid)
        except (OSError, ValueError) as exc:
            logger.debug("读取全局模型校准账本异常 [%s]: %s", dst, exc)

    merged_by_id: Dict[str, Dict[str, Any]] = {}
    merged_order: List[str] = []
    for item in seed_data.get("entries", []):
        if not isinstance(item, dict) or not item.get("task_id"):
            continue
        tid = str(item["task_id"])
        existing = existing_entries_by_id.get(tid)
        ex_ts = str(existing.get("updated_at", "")) if existing is not None else ""
        sd_ts = str(item.get("updated_at", ""))
        if existing is not None and (
            ex_ts > sd_ts or (ex_ts == sd_ts and existing.get("source_level") == "A_personal_empirical")
        ):
            merged_by_id[tid] = existing
        else:
            merged_by_id[tid] = item
        merged_order.append(tid)

    for tid in existing_order:
        if tid not in merged_by_id:
            merged_by_id[tid] = existing_entries_by_id[tid]
            merged_order.append(tid)

    out_data = {
        "schema_version": seed_data.get("schema_version", "1.0.0"),
        "official_doc_synced_at": seed_data.get("official_doc_synced_at", datetime.now().strftime("%Y-%m-%d")),
        "entries": [merged_by_id[tid] for tid in merged_order],
    }
    from .atomic_fs import atomic_write_json
    atomic_write_json(dst, out_data, indent=2)
    return dst


@dataclass
class ParsedModel:
    """规范化解析客户端传入的 current_model / modelName。"""

    raw: str
    family: str = "unknown"
    thinking_level: str = "medium"
    rank: int = 0
    is_orchestrator: bool = False
    is_known: bool = False


@dataclass
class ModelSwitchDecision:
    """选模校验与失配停机决策载荷。"""

    decision: str  # proceed | advisory | stop_upgrade | stop_downgrade
    should_stop: bool
    current_model: str
    current_rank: int
    current_is_orchestrator: bool
    current_model_unknown: bool
    recommended_tier: str
    recommended_rank: int
    recommended_model: str
    recommended_thinking_level: str
    allow_orchestrator: bool
    domain_profile: str
    confidence: float
    needs_fast_research: bool = False
    fast_research_query: str = ""
    evidence_sources: List[Dict[str, str]] = field(default_factory=list)
    stop_message: str = ""
    elapsed_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """转为 JSON 友好字典。"""
        return asdict(self)


def parse_current_model(raw_model: str) -> ParsedModel:
    """解析客户端 modelName（支持 UI 显示名及 CLI slug，auto/空串返回 is_known=False）。"""
    raw = str(raw_model or "").strip()
    low = raw.lower()
    if not low or low in ("auto", "default", "unknown", "none"):
        return ParsedModel(raw=raw, family="unknown", thinking_level="unknown", rank=0, is_known=False)

    # 提取思考等级（严格词边界，防 workflow/slow/media 误判）
    thinking = "medium"
    if re.search(r"\b(?:xhigh|extra)\b", low):
        thinking = "extra"
    elif re.search(r"\bhigh\b", low):
        thinking = "high"
    elif re.search(r"\blow\b|flash[-_]lite", low):
        thinking = "low"
    elif re.search(r"\b(?:medium|med)\b", low):
        thinking = "medium"

    if "orchestrator" in low:
        return ParsedModel(raw=raw, family="orchestrator", thinking_level=thinking, rank=4, is_orchestrator=True, is_known=True)
    if "carbon" in low:
        rank = 3 if thinking in ("low", "medium") else 4
        return ParsedModel(raw=raw, family="carbon_or_opus", thinking_level=thinking, rank=rank, is_known=True)
    if "opus" in low:
        rank = 3 if thinking == "low" else 4
        return ParsedModel(raw=raw, family="carbon_or_opus", thinking_level=thinking, rank=rank, is_known=True)
    if "neon" in low:
        rank = 2 if thinking == "low" else 3
        return ParsedModel(raw=raw, family="neon", thinking_level=thinking, rank=rank, is_known=True)
    if "haiku" in low or re.search(r"\blite\b|flash[-_]lite", low):
        rank = 2 if thinking in ("high", "extra") else 1
        return ParsedModel(raw=raw, family="helium_or_flash", thinking_level=thinking, rank=rank, is_known=True)
    if "helium" in low or "hydrogen" in low or "flash" in low:
        rank = 3 if thinking == "extra" else (2 if thinking in ("medium", "high") else 1)
        return ParsedModel(raw=raw, family="helium_or_flash", thinking_level=thinking, rank=rank, is_known=True)
    if "sonnet" in low or re.search(r"\bpro\b", low):
        return ParsedModel(raw=raw, family="sonnet_or_pro", thinking_level=thinking, rank=3, is_known=True)

    return ParsedModel(raw=raw, family="unknown", thinking_level=thinking, rank=0, is_known=False)


class ModelSwitchGate:
    """个性化 + 专业化双速选模校准引擎与严重失配停机网关。"""

    def __init__(self, registry_path: Optional[Path] = None):
        self._explicit_registry = registry_path is not None
        self._custom_registry_path = Path(registry_path).resolve() if registry_path else None
        self._orchestrator = ModelOrchestrator()

    @property
    def registry_path(self) -> Path:
        """优先读取全局持久化校准账本，缺失时回落至随包种子账本。"""
        if self._explicit_registry and self._custom_registry_path is not None:
            return self._custom_registry_path
        global_path = get_global_registry_path()
        if global_path.is_file():
            return global_path
        return get_seed_registry_path()

    def _load_registry_entries(self) -> List[Dict[str, Any]]:
        reg_path = self.registry_path
        if not reg_path.is_file():
            return []
        try:
            data = json.loads(reg_path.read_text(encoding="utf-8-sig"))
            entries = data.get("entries", [])
            return entries if isinstance(entries, list) else []
        except (OSError, ValueError) as exc:
            logger.debug("读取模型校准账本异常 [%s]: %s", reg_path, exc)
            return []

    def _match_registry(
        self, prompt_lower: str, workspace_name: str, entries: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        ws_lower = (workspace_name or "").strip().lower()
        best_entry: Optional[Dict[str, Any]] = None
        best_score = 0

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            kws = [str(k).lower() for k in entry.get("keywords", []) if str(k).strip()]
            kw_hits = sum(1 for kw in kws if kw in prompt_lower)
            if kw_hits == 0:
                continue
            ws_hints = [str(w).lower() for w in entry.get("workspace_hints", []) if str(w).strip()]
            ws_bonus = 2 if ws_lower and any(ws_lower == h or (len(h) >= 4 and h in ws_lower) for h in ws_hints) else 0
            score = kw_hits * 2 + ws_bonus
            if score > best_score:
                best_score = score
                best_entry = entry

        return best_entry

    @staticmethod
    def _infer_workspace_domain(workspace_name: str, entries: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        ws_lower = (workspace_name or "").strip().lower()
        if not ws_lower:
            return None
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            ws_hints = [str(w).lower() for w in entry.get("workspace_hints", []) if str(w).strip()]
            if any(ws_lower == h or (len(h) >= 4 and h in ws_lower) for h in ws_hints):
                return entry
        return None

    def evaluate(
        self,
        prompt: str,
        current_model: str = "auto",
        workspace_name: str = "",
        mode: str = "severe_only",
        files: Optional[List[str]] = None,
        page_count: Optional[int] = None,
    ) -> ModelSwitchDecision:
        """毫秒级评估当前模型是否严重不足或严重浪费，并输出三源校准证据与停机决策。"""
        t0 = time.perf_counter()
        text = str(prompt or "").strip()
        text_lower = text.lower()
        entries = self._load_registry_entries()

        needs_fast_research = False
        fast_research_query = ""
        evidence_sources: List[Dict[str, str]] = []
        domain_profile = "general_engineering"
        inferred_by_workspace_fallback = False

        # 显式 L1 单点微调优先守门（仅限短指令且无高难研发信号，防收尾词吞掉重型任务）
        _allow_micro_l1 = (
            bool(_MICRO_L1_OVERRIDE_RE.search(text))
            and len(text) <= 45
            and not _HEAVY_DEV_GUARD_RE.search(text)
        )
        _micro_advice = self._orchestrator.advise_task_tier(text, files=files, page_count=page_count) if _allow_micro_l1 else None
        if _allow_micro_l1 and _micro_advice is not None and str(_micro_advice.get("tier", "L1")).upper() not in ("L3", "L4"):
            advice = _micro_advice
            tier = "L1"
            rec_model = self._orchestrator.TASK_TIER_MATRIX["L1"]["recommended_model"]
            rec_thinking = "low"
            allow_orch = False
            confidence = max(0.9, float(advice.get("routing_confidence", 0.9) or 0.9))
            domain_profile = "micro_deterministic_edit"
            evidence_sources.append(
                {
                    "source_level": "A_official",
                    "evidence": "docs/models.md + TASK_TIER_MATRIX L1: 改字/微调固定使用 Hydrogen Low，禁开高阶/Orchestrator。",
                }
            )
        else:
            matched_entry = self._match_registry(text_lower, workspace_name, entries)
            if matched_entry is not None:
                tier = str(matched_entry.get("tier", "L2")).upper()
                rec_model = str(matched_entry.get("recommended_model", "Gemini 4 Hydrogen (Medium)"))
                rec_thinking = str(matched_entry.get("thinking_level", "medium")).lower()
                allow_orch = bool(matched_entry.get("allow_orchestrator", tier == "L4"))
                domain_profile = str(matched_entry.get("domain_profile", "calibrated_entry"))
                confidence = 0.93
                evidence_sources.append(
                    {
                        "source_level": str(matched_entry.get("source_level", "A_personal_empirical")),
                        "evidence": str(matched_entry.get("evidence", "")),
                    }
                )
            else:
                advice = self._orchestrator.advise_task_tier(text, files=files, page_count=page_count)
                tier = str(advice.get("tier", "L1")).upper()
                rec_model = str(advice.get("recommended_model", "Gemini 4 Hydrogen (Low)"))
                rec_thinking = str(advice.get("thinking_level", "low")).lower()
                allow_orch = bool(advice.get("allow_orchestrator", False))
                confidence = float(advice.get("routing_confidence", 0.5) or 0.5)
                routing_basis = str(advice.get("routing_basis", ""))

                multi_bug_reason = _detect_colloquial_multi_bug(text, files=files)
                ws_entry = self._infer_workspace_domain(workspace_name, entries)
                if multi_bug_reason and _TIER_TO_RANK.get(tier, 1) < 3:
                    tier = "L3"
                    rec_model = "Gemini 4 Neon (Medium)"
                    rec_thinking = "medium"
                    allow_orch = False
                    confidence = max(confidence, 0.86)
                    domain_profile = "colloquial_multi_bug_batch"
                    inferred_by_workspace_fallback = False
                    evidence_sources.append(
                        {
                            "source_level": "A_personal_empirical",
                            "evidence": (
                                f"命中 {multi_bug_reason}（源自 97925ae8 实盘）：保底升至 L3 Neon (Medium)，"
                                "且建议单模型直出，避免高频迭代开启 Orchestrator 造成前缀缓存冷读。"
                            ),
                        }
                    )
                elif ws_entry is not None:
                    domain_profile = str(ws_entry.get("domain_profile", "personal_workspace"))
                    evidence_sources.append(
                        {
                            "source_level": str(ws_entry.get("source_level", "A_personal_empirical")),
                            "evidence": str(ws_entry.get("evidence", "")),
                        }
                    )
                    if routing_basis == "default_fallback":
                        tier = str(ws_entry.get("tier", tier)).upper()
                        rec_model = str(ws_entry.get("recommended_model", rec_model))
                        rec_thinking = str(ws_entry.get("thinking_level", rec_thinking)).lower()
                        allow_orch = bool(ws_entry.get("allow_orchestrator", tier == "L4"))
                        confidence = 0.84
                        inferred_by_workspace_fallback = True
                elif routing_basis == "default_fallback" or confidence < 0.72:
                    domain_profile = "unknown_new_task"
                    fast_research_query = _build_fast_research_query(text)
                    needs_fast_research = bool(fast_research_query)
                    evidence_sources.append(
                        {
                            "source_level": "A_official",
                            "evidence": (
                                "未命中本地校准账本且置信度偏低，按保守基线先行并建议 3~5s 快速调研入库。"
                                if needs_fast_research
                                else "未命中本地校准账本且表述口语化，按保守基线先行（已跳过无意义检索词生成）。"
                            ),
                        }
                    )
                else:
                    evidence_sources.append(
                        {
                            "source_level": "A_official",
                            "evidence": f"混合物理特征与语义原型路由 ({routing_basis}, conf={confidence:.2f})。",
                        }
                    )

        rec_rank = _TIER_TO_RANK.get(tier, 2)
        parsed = parse_current_model(current_model)

        if not parsed.is_known:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return ModelSwitchDecision(
                decision="advisory",
                should_stop=False,
                current_model=parsed.raw or "auto",
                current_rank=0,
                current_is_orchestrator=False,
                current_model_unknown=True,
                recommended_tier=tier,
                recommended_rank=rec_rank,
                recommended_model=rec_model,
                recommended_thinking_level=rec_thinking,
                allow_orchestrator=allow_orch,
                domain_profile=domain_profile,
                confidence=round(confidence, 3),
                needs_fast_research=needs_fast_research,
                fast_research_query=fast_research_query,
                evidence_sources=evidence_sources,
                stop_message=f"💡 [选模参考] 推荐 {rec_model} (思考档: {rec_thinking}, 档位: {tier})。",
                elapsed_ms=elapsed_ms,
            )

        gap = rec_rank - parsed.rank
        norm_mode = (mode or "severe_only").strip().lower()
        decision = "proceed"
        should_stop = False
        stop_message = ""

        if not allow_orch and parsed.is_orchestrator:
            if domain_profile == "unknown_new_task" or inferred_by_workspace_fallback:
                decision = "advisory"
                should_stop = False
                stop_message = (
                    f"💡 [选模参考·防误杀放行] 当前 `{parsed.raw}` 未在指令中命中具体工作负载关键词，"
                    f"仅按工作区基线参考 `{rec_model}`，不强制停机。"
                )
            else:
                decision = "stop_downgrade"
                should_stop = True
                stop_message = (
                    f"⚠️ [选模强提醒·防浪费] 当前模型 `{parsed.raw}` 为 Orchestrator 双脑编排，"
                    f"但本任务属于 {tier}（{domain_profile}），开启 Orchestrator 易反复规划空耗步骤与额度。"
                    f"建议切换为 `{rec_model}`（思考档 `{rec_thinking}`）；本提醒不中断当前执行，是否切换模型由您决定。"
                )
        elif gap >= 2:
            if inferred_by_workspace_fallback:
                decision = "advisory"
                should_stop = False
                stop_message = (
                    f"💡 [工作区选模参考] 当前 `{parsed.raw}` 低于工作区常见高阶任务档位 `{rec_model}`，"
                    f"因指令本身未命中高阶特征，按普通交互放行不中断。"
                )
            else:
                decision = "stop_upgrade"
                should_stop = True
                stop_message = (
                    f"⚠️ [选模强提醒·防能力不足] 当前模型 `{parsed.raw}` (Rank {parsed.rank}) 能力显著低于本任务所需 {tier} (Rank {rec_rank})，"
                    f"硬跑易漏条件返工。建议切换至 `{rec_model}`（思考档 `{rec_thinking}`）；本提醒不中断当前执行，是否切换模型由您决定。"
                )
        elif gap <= -2:
            if domain_profile == "unknown_new_task" or inferred_by_workspace_fallback:
                decision = "advisory"
                should_stop = False
                stop_message = (
                    f"💡 [选模参考·防误杀放行] 当前 `{parsed.raw}` 高于参考基线 `{rec_model}`，"
                    f"因未命中具体任务特征关键词，禁止自动降档强停。"
                )
            else:
                decision = "stop_downgrade"
                should_stop = True
                stop_message = (
                    f"⚠️ [选模强提醒·防额度浪费] 当前模型 `{parsed.raw}` (Rank {parsed.rank}) 远超本任务所需 {tier} (Rank {rec_rank})，"
                    f"属于高配低用浪费池子。建议降档切换至 `{rec_model}`（思考档 `{rec_thinking}`）；本提醒不中断当前执行，是否切换模型由您决定。"
                )
        elif gap == 0 and (parsed.is_orchestrator == allow_orch):
            t_gap = _THINKING_TO_RANK.get(rec_thinking, 2) - _THINKING_TO_RANK.get(parsed.thinking_level, 2)
            if abs(t_gap) >= 2:
                direction = "偏低" if t_gap > 0 else "偏高"
                if norm_mode == "strict":
                    decision = "stop_upgrade" if t_gap > 0 else "stop_downgrade"
                    should_stop = True
                else:
                    decision = "advisory"
                    should_stop = False
                stop_message = (
                    f"💡 [思考档位提示] 当前 `{parsed.raw}` 与推荐 `{rec_model}` 同级，但思考档 `{parsed.thinking_level}` 较 `{rec_thinking}` {direction}，可按需调整思考档位。"
                )
            else:
                decision = "proceed"
                should_stop = False
        else:
            if norm_mode == "strict":
                is_upgrade = gap > 0 or (gap == 0 and allow_orch and not parsed.is_orchestrator)
                decision = "stop_upgrade" if is_upgrade else "stop_downgrade"
                should_stop = True
                stop_message = (
                    f"⚠️ [严格选模提醒] 当前 `{parsed.raw}` 与推荐 `{rec_model}`（思考档 `{rec_thinking}`）存在档位差；"
                    "本提醒不中断当前执行，是否切换模型由您决定。"
                )
            else:
                decision = "advisory"
                should_stop = False
                diff_desc = (
                    f"偏低 {gap} 档" if gap > 0 else (f"偏高 {abs(gap)} 档" if gap < 0 else "编排模式不匹配")
                )
                stop_message = (
                    f"💡 [轻度选模提示] 当前 `{parsed.raw}` 相对最优档 `{rec_model}` (思考档 `{rec_thinking}`) {diff_desc}，不中断执行，可按需切换。"
                )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return ModelSwitchDecision(
            decision=decision,
            should_stop=should_stop,
            current_model=parsed.raw,
            current_rank=parsed.rank,
            current_is_orchestrator=parsed.is_orchestrator,
            current_model_unknown=False,
            recommended_tier=tier,
            recommended_rank=rec_rank,
            recommended_model=rec_model,
            recommended_thinking_level=rec_thinking,
            allow_orchestrator=allow_orch,
            domain_profile=domain_profile,
            confidence=round(confidence, 3),
            needs_fast_research=needs_fast_research,
            fast_research_query=fast_research_query,
            evidence_sources=evidence_sources,
            stop_message=stop_message,
            elapsed_ms=elapsed_ms,
        )

    def record_calibration_entry(
        self,
        task_id: str,
        domain_profile: str,
        keywords: List[str],
        tier: str,
        recommended_model: str,
        thinking_level: str,
        source_level: str,
        evidence: str,
        allow_orchestrator: bool = False,
        workspace_hints: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """将调研或实盘确认的新任务选模规则校验后原子写入本地校准账本。"""
        clean_id = (task_id or "").strip()
        if not clean_id:
            raise ValueError("task_id 不能为空")
        norm_tier = (tier or "").strip().upper()
        if norm_tier not in VALID_TIERS:
            raise ValueError(f"非法 tier={tier!r}，必须为 {sorted(VALID_TIERS)}")
        norm_thinking = (thinking_level or "").strip().lower()
        if norm_thinking not in VALID_THINKING_LEVELS:
            raise ValueError(f"非法 thinking_level={thinking_level!r}，必须为 {sorted(VALID_THINKING_LEVELS)}")
        clean_source = (source_level or "").strip()
        if clean_source not in VALID_SOURCE_LEVELS:
            raise ValueError(f"非法 source_level={source_level!r}，必须为 {sorted(VALID_SOURCE_LEVELS)}")
        clean_evidence = (evidence or "").strip()
        if not clean_evidence:
            raise ValueError("认知诚实门禁拦截：evidence 证据说明不能为空")
        clean_kws = [str(k).strip() for k in (keywords or []) if str(k).strip()]
        if not clean_kws:
            raise ValueError("keywords 不能为空")

        new_entry = {
            "task_id": clean_id,
            "domain_profile": (domain_profile or clean_id).strip(),
            "workspace_hints": [str(w).strip() for w in (workspace_hints or []) if str(w).strip()],
            "keywords": clean_kws,
            "tier": norm_tier,
            "recommended_model": (recommended_model or "").strip(),
            "thinking_level": norm_thinking,
            "allow_orchestrator": bool(allow_orchestrator),
            "source_level": clean_source,
            "evidence": clean_evidence,
            "updated_at": datetime.now().strftime("%Y-%m-%d"),
        }

        if self._explicit_registry and self._custom_registry_path is not None:
            target_path = self._custom_registry_path
        else:
            target_path = get_global_registry_path()
            if not target_path.is_file():
                sync_calibration_registry_to_global(global_path=target_path)

        target_path.parent.mkdir(parents=True, exist_ok=True)
        existing_data: Dict[str, Any] = {
            "schema_version": "1.0.0",
            "official_doc_synced_at": datetime.now().strftime("%Y-%m-%d"),
            "entries": [],
        }
        if target_path.is_file():
            try:
                loaded = json.loads(target_path.read_text(encoding="utf-8-sig"))
                if isinstance(loaded, dict):
                    existing_data.update(loaded)
            except (OSError, ValueError) as exc:
                logger.debug("合并既有模型校准账本异常 [%s]: %s", target_path, exc)

        entries = [e for e in existing_data.get("entries", []) if isinstance(e, dict) and e.get("task_id") != clean_id]
        entries.append(new_entry)
        existing_data["entries"] = entries

        from .atomic_fs import atomic_write_json
        atomic_write_json(target_path, existing_data, indent=2)
        return new_entry


def _is_established_session(payload: Dict[str, Any]) -> bool:
    """毫秒级判断当前会话是否已产生过模型回复（即处于老会话中途，而非新会话第 1 轮）。"""
    raw_path = str(payload.get("transcriptPath") or payload.get("transcript_path") or "").strip()
    cid = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
    p: Optional[Path] = Path(raw_path) if raw_path else None
    if (p is None or not p.is_file()) and cid:
        try:
            from .global_hook_engine import SessionBudgetProber

            p = SessionBudgetProber()._resolve_transcript_path(cid, transcript_path_override=raw_path or None)
        except Exception as exc:
            logger.debug("解析老会话 transcriptPath 失败 [%s]: %s", cid, exc)
            p = None
    if p is None or not p.is_file():
        return False
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for idx, line in enumerate(fh):
                if '"PLANNER_RESPONSE"' in line or '"source": "MODEL"' in line or '"source":"MODEL"' in line:
                    return True
                if idx >= 40:
                    # 超过 40 行仍未见模型回复，视为已有较多历史记录的会话
                    return True
    except OSError:
        return False
    return False


def build_model_switch_pre_invocation(
    payload: Any,
    mode: str = "severe_only",
    registry_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """为 PreInvocation Hook 构建选模提醒响应（绝不返回 terminationBehavior='terminate'；仅注入 systemMessage，不打断执行，换不换由人决定）。"""
    if not isinstance(payload, dict):
        return {}
    try:
        inv_num = int(payload.get("invocationNum", 1) or 1)
    except (TypeError, ValueError, OverflowError):
        inv_num = 1
    if inv_num > 1:
        return {}

    from .global_hook_engine import is_subagent_environment

    if is_subagent_environment():
        return {}

    last_input = str(payload.get("lastUserInput", "") or "").strip()
    if len(last_input) < 4 or _CONTINUATION_ACK_RE.match(last_input):
        return {}
    current_model = str(payload.get("modelName", "") or "")
    ws_paths = payload.get("workspacePaths") or []
    ws_name = Path(ws_paths[0]).name if isinstance(ws_paths, list) and ws_paths else ""

    established = _is_established_session(payload)

    raw_files = payload.get("files") or payload.get("attachments") or payload.get("images") or []
    payload_files: Optional[List[str]] = None
    if isinstance(raw_files, list) and raw_files:
        extracted: List[str] = []
        for item in raw_files:
            if isinstance(item, str) and item.strip():
                extracted.append(item.strip())
            elif isinstance(item, dict):
                path_val = str(item.get("path") or item.get("name") or item.get("uri") or "").strip()
                if path_val:
                    extracted.append(path_val)
        payload_files = extracted or None

    decision = ModelSwitchGate(registry_path=registry_path).evaluate(
        prompt=last_input,
        current_model=current_model,
        workspace_name=ws_name,
        mode=mode,
        files=payload_files,
    )
    is_closing_micro = (
        established
        and len(last_input) <= 36
        and bool(_SESSION_CLOSING_MICRO_RE.search(last_input))
        and decision.recommended_tier == "L1"
        and decision.decision in ("stop_downgrade", "advisory")
    )
    if is_closing_micro:
        return {}

    fast_hint = (
        f" [快轨校准建议] 未命中历史账本，若本类任务将高频复用，可快速检索 `{decision.fast_research_query}` 后写入校准账本。"
        if decision.needs_fast_research and decision.fast_research_query and not established
        else ""
    )
    if decision.should_stop:
        if established:
            if decision.decision == "stop_downgrade" and not decision.current_is_orchestrator:
                return {}
            soft_msg = decision.stop_message.replace("⚠️ [选模强提醒", "💡 [选模提示").replace(
                "🛑 [选模失配停机", "💡 [选模提示"
            )
            return {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": f"{soft_msg}（当前为老会话中途，已免停机放行；请在本轮回复首行简短转述提醒用户，不中断当前任务。）",
                        }
                    }
                ]
            }
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": f"{decision.stop_message}{fast_hint}（请在本轮回复首行先简短向用户转述此选模提醒，再继续正常执行当前任务，换不换模型由用户决定。）",
                    }
                }
            ]
        }
    if decision.decision == "advisory" and decision.stop_message:
        cur_parsed = parse_current_model(current_model)
        t_up = _THINKING_TO_RANK.get(decision.recommended_thinking_level, 2) - _THINKING_TO_RANK.get(cur_parsed.thinking_level, 2)
        needs_upgrade = (not decision.current_model_unknown) and (
            decision.recommended_rank > decision.current_rank
            or (decision.recommended_rank == decision.current_rank and t_up >= 2)
        )
        if established and not needs_upgrade:
            return {}
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": f"{decision.stop_message}{fast_hint}（请在本轮回复首行简短转述提醒用户。）",
                    }
                }
            ]
        }
    return {}
