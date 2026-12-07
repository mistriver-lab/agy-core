# -*- coding: utf-8 -*-
"""
Lean Gates (精炼物理门禁中枢)
将“三问裁决”、“四准四斥”、“三检交付”固化为物理级代码门禁：
1. LeanProjectTriager: 立项前置三问裁决与物理骨架拦截
2. OSSAdoptionAuditor: 开源采纳四准四斥一票否决
3. DeliveryAuditor: 交付出口字数断言、脱毒正则扫描与防伪验证
4. RuleBudgetAuditor: 规约预算与 24KB 物理防截断门禁 (SPEC-35)
"""
import os
import re
import copy
import logging
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, field

logger = logging.getLogger("lean_gates")


class ProjectTrack(str, Enum):
    TRACK_A_ACTION_FIRST = "TRACK_A_ACTION_FIRST"      # 实施先行 · 示踪弹流 (高熵/内容/小说/剧本)
    TRACK_B_SKELETON_FIRST = "TRACK_B_SKELETON_FIRST"  # 骨架先行 · 规范工程流 (确定性/电网/财务/合规/工具链)


class TruthSource(str, Enum):
    INSTITUTIONAL_RULE = "INSTITUTIONAL_RULE"      # 制度裁决域：答案来自法定规程/国标/制度 (Code-as-Law 0自由度)
    BIFURCATED_CREATIVE = "BIFURCATED_CREATIVE"    # 创作双层域：内层状态动态有据严管 + 外层自然文字宽松灵气
    DETERMINISTIC_SYSTEM = "DETERMINISTIC_SYSTEM"  # 确定性工程域：常规软件/协议/工具链 (契约与单测先行)


@dataclass
class TriageResult:
    track: ProjectTrack
    mode: str
    allow_heavy_skeleton: bool
    recommendation: str
    rationale: str
    truth_source: str = TruthSource.DETERMINISTIC_SYSTEM.value
    governance_paradigm: str = "CONTRACT_FIRST"
    auto_gate_directives: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "track": self.track.value,
            "mode": self.mode,
            "allow_heavy_skeleton": self.allow_heavy_skeleton,
            "recommendation": self.recommendation,
            "rationale": self.rationale,
            "truth_source": self.truth_source,
            "governance_paradigm": self.governance_paradigm,
            "auto_gate_directives": list(self.auto_gate_directives),
        }


class LeanProjectTriager:
    """立项前置三问裁决与真值来源自动分流门禁"""

    INSTITUTIONAL_KEYWORDS = [
        "配网", "电网", "安规", "制度", "规程", "国标", "定额", "作业票",
        "报验", "对账", "发票", "合规", "审计", "核验", "安全教育卡", "迎检", "扣分"
    ]
    CREATIVE_KEYWORDS = [
        "小说", "网文", "言情", "故事", "剧本", "创作", "人设",
        "白描", "财阀", "高武", "战神", "霸总", "短篇", "散文", "诗歌", "分镜",
        "ppt", "pptx", "演示文稿", "排版", "幻灯片", "视觉", "原型", "设计", "新项目", "开荒"
    ]
    ENGINEERING_KEYWORDS = [
        "配网", "电网", "财务", "发票", "对账", "mcp", "插件",
        "协议", "json-rpc", "编译器", "数据库", "监控", "黑匣子", "接口", "sdk", "合规",
        "安规", "制度", "规程", "国标", "定额", "审计", "核验"
    ]

    def _infer_truth_profile(self, q_lower: str) -> tuple:
        """按答案/真值来源自动判别治理范式，无需人类提醒"""
        is_institutional = any(kw in q_lower for kw in self.INSTITUTIONAL_KEYWORDS)
        is_creative = any(kw in q_lower for kw in self.CREATIVE_KEYWORDS)

        if is_institutional:
            return (
                TruthSource.INSTITUTIONAL_RULE.value,
                "CODE_AS_LAW_STRICT",
                [
                    "强制挂载 InstitutionalRuleGate：必须先落盘结构化制度库 rules_db（条款号 + 规程出处）",
                    "所有核验结论必须 100% 绑定 rule_clause 与客观物证，禁止主观概率猜测"
                ],
            )
        if is_creative:
            return (
                TruthSource.BIFURCATED_CREATIVE.value,
                "MACRO_STRICT_MICRO_FREE",
                [
                    "内严：强制挂载 DynamicStoryStateLedger 追踪人物状态/资产/认知边界，所有状态变更必须有理有据（evidence_reason）",
                    "外宽：启用 CreativeFreedomAuditor 与 relax_mechanical_quotas，撤除机械段长/对话比枷锁，保护自然文字灵气"
                ],
            )
        return (
            TruthSource.DETERMINISTIC_SYSTEM.value,
            "CONTRACT_FIRST",
            ["契约与自动化冒烟测试先行，严守确定性接口校验"],
        )

    def triage(self, query: str) -> TriageResult:
        q_lower = query.lower()
        truth_source, governance_paradigm, auto_gate_directives = self._infer_truth_profile(q_lower)
        is_institutional = truth_source == TruthSource.INSTITUTIONAL_RULE.value

        # 优先使用精细化意图分流（制度裁决域绝不降级为无骨架模式）
        if not is_institutional:
            try:
                from .benchmark_triage_and_objectivity import triage_user_intent
                intent_res = triage_user_intent(query)
                if intent_res.get("launch_mode") == "MODE_C_TRACER_BULLET":
                    return TriageResult(
                        track=ProjectTrack.TRACK_A_ACTION_FIRST,
                        mode="ACTION_FIRST",
                        allow_heavy_skeleton=False,
                        recommendation="采用示踪弹流（Tracer Bullet）：严禁创建重型骨架！仅允许桌面空白目录 + run.py，先跑出第 1 件真实样件！",
                        rationale=intent_res.get("rationale", "高熵探索与全新业务：核心在于真人审美反馈，骨架先行会导致机械僵化。"),
                        truth_source=truth_source,
                        governance_paradigm=governance_paradigm,
                        auto_gate_directives=auto_gate_directives,
                    )
            except Exception as e:
                logger.debug("意图分流探测降级: %s", e)

        is_creative = any(kw in q_lower for kw in self.CREATIVE_KEYWORDS)
        is_engineering = any(kw in q_lower for kw in self.ENGINEERING_KEYWORDS) or is_institutional

        if is_creative and not is_engineering:
            return TriageResult(
                track=ProjectTrack.TRACK_A_ACTION_FIRST,
                mode="ACTION_FIRST",
                allow_heavy_skeleton=False,
                recommendation="采用示踪弹流（Tracer Bullet）：严禁创建重型骨架！内层用 DynamicStoryStateLedger 严管状态账本，外层松绑机械规则跑出自然灵气正文！",
                rationale="高熵内容创作任务（内严外宽）：逻辑状态与信息差必须有理有据，而正文语流与表达节奏需要自由宽松环境。",
                truth_source=truth_source,
                governance_paradigm=governance_paradigm,
                auto_gate_directives=auto_gate_directives,
            )
        else:
            return TriageResult(
                track=ProjectTrack.TRACK_B_SKELETON_FIRST,
                mode="SKELETON_FIRST",
                allow_heavy_skeleton=True,
                recommendation="采用规范工程流（Skeleton-First）：允许契约先行与类型定义，强制制度规则库与自动化冒烟门禁！",
                rationale="确定性工程/制度裁决系统：答案源自客观制度或强类型契约，容错代价极高，必须依靠代码与硬门禁零自由度锁定。",
                truth_source=truth_source,
                governance_paradigm=governance_paradigm,
                auto_gate_directives=auto_gate_directives,
            )

    def enforce_track_a_policy(self, project_dir: Union[str, Path]) -> bool:
        """物理检查 Track A 目录是否违规创建了重型架构骨架"""
        p = Path(project_dir).resolve()
        if not p.exists():
            return True

        violations = []
        if (p / "core").exists():
            violations.append("检测到 core/ 架构目录")
        if (p / "book_router.py").exists() or (p / "core" / "book_router.py").exists():
            violations.append("检测到 book_router.py 多书路由")
        if (p / "tests").exists() and any((p / "tests").glob("test_*router*.py")):
            violations.append("检测到多租户路由测试用例")

        if violations:
            raise AssertionError(
                f"🛑 【Track A 物理门禁拦截】严禁在第 1 章跑通前创建重型骨架！违规项: {violations}。"
                "请剥离多余骨架，回归极简示踪弹（sources/ + run.py + prompt.txt）！"
            )
        return True


class AdoptionStatus(str, Enum):
    ACCEPT = "ACCEPT"                    # 放行：成熟轻量基础轮子
    REJECT = "REJECT"                    # 阻断：命中四斥硬红线
    ACCEPT_SNIPPET = "ACCEPT_SNIPPET"    # 放行切片：仅抄纯函数，不引入包


@dataclass
class AdoptionResult:
    name: str
    status: AdoptionStatus
    reason: str
    action: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "reason": self.reason,
            "action": self.action,
        }


class OSSAdoptionAuditor:
    """开源采纳四准四斥一票否决门禁"""

    HEAVY_FRAMEWORK_PATTERNS = ["langchain", "crewai", "autogen", "superagi", "agentgpt", "babyagi"]

    def audit_candidate(
        self,
        name: str,
        repo_url: str = "",
        license_name: str = "MIT",
        days_since_last_commit: int = 0,
        has_windows_wheel: bool = True,
        is_heavy_framework: bool = False
    ) -> AdoptionResult:
        clean_name = (name or "").strip()
        if not clean_name and repo_url:
            clean_name = repo_url.rstrip("/").split("/")[-1].strip()
        if not clean_name or clean_name.lower() in ("unknown", "none", "null"):
            return AdoptionResult(
                name=clean_name or "unknown",
                status=AdoptionStatus.REJECT,
                reason="未提供有效的候选库名称或仓库 URL，触发 Fail-Closed 零盲信阻断",
                action="请显式传入候选包名称（如 --name requests 或位置参数）或合法的 --url 仓库地址。"
            )
        name = clean_name
        n_lower = name.lower()
        lic_upper = (license_name or "").upper()

        # 1. 协议否决 (GPL/AGPL/无协议)
        if any(g in lic_upper for g in ["GPL", "AGPL"]) or not license_name or license_name.lower() in ["none", "no license"]:
            return AdoptionResult(
                name=name,
                status=AdoptionStatus.REJECT,
                reason=f"GPL/AGPL 强传染协议 ({license_name})，商业闭源高危地雷",
                action="立即放弃！寻找 MIT/Apache-2.0 宽松协议替代品或纯自研函数。"
            )

        # 2. 僵尸否决 (> 365 天无维护)
        if days_since_last_commit > 365:
            return AdoptionResult(
                name=name,
                status=AdoptionStatus.REJECT,
                reason=f"超过 365 天无更新 ({days_since_last_commit}天未提交)，属于僵尸项目已停止维护",
                action="立即放弃！避免引入无人修复安全漏洞的弃坑代码。"
            )

        # 3. 重型框架整车否决
        if is_heavy_framework or any(f in n_lower for f in self.HEAVY_FRAMEWORK_PATTERNS):
            return AdoptionResult(
                name=name,
                status=AdoptionStatus.REJECT,
                reason=f"属于重型框架整车侵入 ({name})，会造成上下文膨胀与反客为主",
                action="坚决阻断整包引入！仅允许提取其核心纯函数，或用原生 API SDK 编写。"
            )

        # 4. Windows 编译地雷否决
        if not has_windows_wheel:
            return AdoptionResult(
                name=name,
                status=AdoptionStatus.REJECT,
                reason="缺失 Windows pre-built Wheel，需要额外 C++ 编译环境，容易造成环境灾难",
                action="立即放弃！优先选择提供官方 pre-built binary wheel 的成熟工具。"
            )

        # 全绿放行
        return AdoptionResult(
            name=name,
            status=AdoptionStatus.ACCEPT,
            reason="符合四准放行规范：协议友好、社区活跃、支持 Windows Wheel、轻量解耦",
            action="允许直接在 requirements.txt 引入作为底层工具零件。"
        )


@dataclass
class DeliveryResult:
    is_valid: bool
    word_count: int
    toxic_hits: List[str]
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "word_count": self.word_count,
            "toxic_hits": self.toxic_hits,
            "message": self.message,
        }


class DeliveryAuditor:
    """出口交付物理防伪与三检门禁"""

    TOXIC_AI_WORDS = [
        "冷白皮", "玩味", "挑眉", "修罗场在这一刻", "深邃的眸子",
        "嘴角勾起", "女人你成功引起了我的注意", "邪魅一笑", "顶级皮囊", "雪松白茶"
    ]

    def verify_novel_delivery(
        self,
        file_path: Union[str, Path],
        min_words: int = 2400,
        relax_mechanical_quotas: bool = False,
    ) -> DeliveryResult:
        path = Path(file_path).resolve()
        assert path.exists(), f"🛑 【交付门禁拦截】物理文件不存在: {path}"
        assert path.is_file(), f"🛑 【交付门禁拦截】目标必须为有效文件: {path}"

        content = path.read_text(encoding="utf-8", errors="replace")
        # 统计纯汉字与词汇
        pure_chinese = re.findall(r'[\u4e00-\u9fa5]', content)
        word_count = len(pure_chinese)

        effective_min_words = min(min_words, 600) if relax_mechanical_quotas else min_words
        assert word_count >= effective_min_words, (
            f"🛑 【交付门禁拦截】字数未达标: 实际汉字仅 {word_count} 字，"
            f"低于法定最低交付标准 {effective_min_words} 字！拒绝成稿落盘！"
        )

        toxic_hits = [w for w in self.TOXIC_AI_WORDS if w in content]
        assert not toxic_hits, (
            f"🛑 【交付门禁拦截】命中 AI 油腻禁词: {toxic_hits}！"
            "检测到大模型套路化抒情，必须在沙箱中重铸去AI后再行交付！"
        )

        return DeliveryResult(
            is_valid=True,
            word_count=word_count,
            toxic_hits=[],
            message=f"🟢 [VERIFIED PASS] 物理正文合格: {word_count} 纯汉字，0 禁词，零工具污染"
        )


@dataclass
class RuleBudgetResult:
    is_valid: bool
    file_path: str
    size_bytes: int
    max_bytes: int = 24000
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "file_path": self.file_path,
            "size_bytes": self.size_bytes,
            "max_bytes": self.max_bytes,
            "message": self.message,
        }


class RuleBudgetAuditor:
    """规约预算与 24KB 物理防截断门禁 (SPEC-35)"""

    MAX_RULE_FILE_BYTES: int = 24000  # 官方规则单文件物理截断上限 24,000 字节

    def audit_rule_file(
        self,
        file_path: Union[str, Path],
        max_bytes: int = MAX_RULE_FILE_BYTES,
        raise_on_violation: bool = True
    ) -> RuleBudgetResult:
        """检查单个规则文件大小，断言单文件严格 < max_bytes (默认 24,000 字节)"""
        path = Path(file_path).resolve()
        assert path.exists(), f"🛑 【规则截断门禁拦截】目标规则文件不存在: {path}"
        assert path.is_file(), f"🛑 【规则截断门禁拦截】目标路径必须为文件: {path}"

        size_bytes = path.stat().st_size
        if size_bytes >= max_bytes:
            msg = (
                f"🛑 【规则截断门禁拦截】规则文件 '{path.name}' 体积为 {size_bytes} 字节，"
                f"超出 Antigravity 24KB 上限 ({max_bytes} 字节)！客户端会在行边界对其静默截断！"
            )
            if raise_on_violation:
                raise AssertionError(msg)
            return RuleBudgetResult(
                is_valid=False,
                file_path=str(path),
                size_bytes=size_bytes,
                max_bytes=max_bytes,
                message=msg
            )

        return RuleBudgetResult(
            is_valid=True,
            file_path=str(path),
            size_bytes=size_bytes,
            max_bytes=max_bytes,
            message=f"🟢 [RULE BUDGET PASS] 规则文件 '{path.name}' 合规 ({size_bytes}/{max_bytes} 字节)"
        )

    # 别名支持
    audit_file = audit_rule_file

    def audit_directory(
        self,
        rules_dir: Union[str, Path],
        max_bytes: int = MAX_RULE_FILE_BYTES,
        raise_on_violation: bool = True
    ) -> List[RuleBudgetResult]:
        """扫描目录下所有 .md 规则文件并核验体积"""
        p = Path(rules_dir).resolve()
        if not p.exists() or not p.is_dir():
            return []

        results: List[RuleBudgetResult] = []
        rule_files = sorted(list(p.glob("*.md")))
        for rf in rule_files:
            res = self.audit_rule_file(
                rf,
                max_bytes=max_bytes,
                raise_on_violation=raise_on_violation
            )
            results.append(res)
        return results


class InstitutionalRuleGate:
    """制度裁决域硬门禁 (Code-as-Law：依赖制度给答案时 0 自由度代码锁死)"""

    GUESSING_MARKERS = [
        "大概", "可能", "估计", "推测", "或许", "差不多",
        "应该没问题", "凭经验", "经验判断", "目测"
    ]

    def verify_institutional_answer(
        self,
        rules_db: List[Dict[str, Any]],
        verdict_items: List[Dict[str, Any]],
        raise_on_violation: bool = True,
    ) -> Dict[str, Any]:
        """校验制度裁决工程的规则库完备性、条款绑定与零猜测合规性"""
        violations: List[str] = []

        if not rules_db:
            violations.append("缺失结构化制度规则库 (rules_db 不能为空)")
        else:
            for idx, rule in enumerate(rules_db):
                if not str(rule.get("code", "")).strip() or not str(rule.get("standard_ref", "")).strip():
                    violations.append(f"制度库第 {idx + 1} 条规则缺少条款编码 (code) 或规程出处 (standard_ref)")

        if not verdict_items:
            violations.append("缺失待核验的制度裁决项 (verdict_items 不能为空)")
        else:
            for idx, item in enumerate(verdict_items):
                item_label = item.get("check_item") or f"条目#{idx + 1}"
                clause = str(item.get("rule_clause", "")).strip()
                evidence = str(item.get("field_evidence", "")).strip()
                verdict = str(item.get("verdict", "")).strip()

                if not clause:
                    violations.append(f"[{item_label}] 缺失制度条款绑定 (rule_clause)")
                if not evidence:
                    violations.append(f"[{item_label}] 缺失客观物证依据 (field_evidence)")

                combined = f"{evidence} {verdict}"
                for marker in self.GUESSING_MARKERS:
                    if marker in combined:
                        violations.append(
                            f"[{item_label}] 制度裁决严禁概率性主观猜测: 命中 '{marker}'"
                        )

        if violations and raise_on_violation:
            raise AssertionError(
                "🛑 【制度工程硬门禁拦截】" + "; ".join(violations)
            )

        return {
            "passed": len(violations) == 0,
            "verified_count": len(verdict_items) if not violations else 0,
            "violations": violations,
        }


class DynamicStoryStateLedger:
    """小说内严治理层：人物动态状态与因果有据账本 (Macro-Strict)"""

    DEBILITATED_KEYWORDS = (
        "重度", "心衰", "绝症", "重症", "耐药", "卧床", "骨折", "失血", "重伤", "危重"
    )
    MIRACULOUS_CURE_PATTERNS = [
        r"(奇迹般.*痊愈|完全自愈|彻底好利索|突然痊愈|不再发作|毫无病痛)",
        r"(一口气.*跑了|冲上了.*楼|健步如飞|体能充沛.*毫无疲惫)",
        r"(心脏.*彻底好转|心脏病.*消失|心肌病.*自愈)",
    ]

    def __init__(self) -> None:
        self.characters: Dict[str, Dict[str, Any]] = {}
        self.canon_history: List[Dict[str, Any]] = []
        self.forbidden_secrets: List[str] = []
        self.canonical_names: Dict[str, List[str]] = {}

    def register_character(
        self,
        name: str,
        health_status: str = "正常",
        max_exertion: str = "",
        location: str = "",
        assets: Optional[Dict[str, Any]] = None,
        forbidden_secrets: Optional[List[str]] = None,
        canonical_names: Optional[Dict[str, List[str]]] = None,
    ) -> Dict[str, Any]:
        """登记角色初始状态基线、禁止泄底秘密与法定名称映射"""
        is_debilitated = any(kw in health_status for kw in self.DEBILITATED_KEYWORDS)
        profile = {
            "name": name,
            "health_status": health_status,
            "max_exertion": max_exertion,
            "location": location,
            "assets": copy.deepcopy(assets) if assets else {},
            "is_debilitated": is_debilitated,
            "allow_recovery": False,
        }
        self.characters[name] = profile

        if forbidden_secrets:
            for secret in forbidden_secrets:
                s = str(secret).strip()
                if s and s not in self.forbidden_secrets:
                    self.forbidden_secrets.append(s)

        if canonical_names:
            for canonical, aliases in canonical_names.items():
                existing = self.canonical_names.setdefault(canonical, [])
                for alias in aliases:
                    if alias not in existing:
                        existing.append(alias)

        return copy.deepcopy(profile)

    def apply_canon_patch(self, chapter_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        """执行有理有据的动态状态补丁更新，无剧情依据直接拦截"""
        evidence_reason = str(patch.get("evidence_reason", "")).strip()
        if not evidence_reason:
            raise AssertionError(
                "🛑 【动态状态账本拦截】动态管理必须有理有据！"
                "任何状态变更必须附带非空前置剧情依据 (evidence_reason)。"
            )

        char_name = str(patch.get("character", "")).strip()
        if not char_name or char_name not in self.characters:
            raise AssertionError(
                f"🛑 【动态状态账本拦截】未注册的目标角色: '{char_name}'"
            )

        target = self.characters[char_name]
        before_snapshot = copy.deepcopy(target)

        for field_name in ("health_status", "max_exertion", "location"):
            if field_name in patch and patch[field_name] is not None:
                target[field_name] = patch[field_name]

        if "assets" in patch and isinstance(patch["assets"], dict):
            target["assets"].update(patch["assets"])

        if "allow_recovery" in patch:
            target["allow_recovery"] = bool(patch["allow_recovery"])

        if "health_status" in patch:
            new_health = str(target["health_status"])
            still_debilitated = any(kw in new_health for kw in self.DEBILITATED_KEYWORDS)
            target["is_debilitated"] = still_debilitated and not target["allow_recovery"]

        if "unlocked_secrets" in patch:
            for sec in patch["unlocked_secrets"]:
                if sec in self.forbidden_secrets:
                    self.forbidden_secrets.remove(sec)

        self.canon_history.append(
            {
                "chapter_id": str(chapter_id),
                "character": char_name,
                "evidence_reason": evidence_reason,
                "before": before_snapshot,
                "after": copy.deepcopy(target),
            }
        )
        return copy.deepcopy(target)

    def verify_chapter_continuity(
        self,
        chapter_text: str,
        raise_on_violation: bool = True,
    ) -> Dict[str, Any]:
        """对照动态状态账本校验正文因果连续性、信息差与实体命名"""
        violations: List[str] = []

        # 1. 受限健康状态未打康复补丁时，严禁出现奇迹自愈或超限体能
        has_locked_debilitated = any(
            char.get("is_debilitated") and not char.get("allow_recovery")
            for char in self.characters.values()
        )
        if has_locked_debilitated:
            for pattern in self.MIRACULOUS_CURE_PATTERNS:
                matches = re.findall(pattern, chapter_text)
                if matches:
                    violations.append(
                        f"【动态状态吃书】角色处于受限病理状态且未提交康复补丁，禁止违规描写: '{matches[0]}'"
                    )

        # 2. 禁止未解锁秘密提前泄底
        for secret in self.forbidden_secrets:
            if secret in chapter_text:
                violations.append(f"【信息差泄底违规】提前泄露受保护秘密: '{secret}'")

        # 3. 法定标准名与错别名防护
        for canonical, wrong_aliases in self.canonical_names.items():
            for alias in wrong_aliases:
                if alias in chapter_text:
                    violations.append(
                        f"【实体命名污染】命中错别别名 '{alias}'，法定标准名为 '{canonical}'"
                    )

        if violations and raise_on_violation:
            raise AssertionError(
                "🛑 【动态状态连续性门禁拦截】" + " | ".join(violations)
            )

        return {
            "passed": len(violations) == 0,
            "violations": violations,
        }

    def get_state_snapshot(self) -> Dict[str, Any]:
        """获取当前动态状态账本完整快照"""
        return {
            "characters": copy.deepcopy(self.characters),
            "canon_history": copy.deepcopy(self.canon_history),
            "forbidden_secrets": list(self.forbidden_secrets),
            "canonical_names": copy.deepcopy(self.canonical_names),
        }


class CreativeFreedomAuditor:
    """小说外宽治理层：识别并剥离扼杀文笔灵气的机械枷锁 (Micro-Free)"""

    MECHANICAL_SHACKLE_PATTERNS = [
        (r"锁死\s*2[~到\-]3\s*句|每段(?:必须|严格|锁死).{0,8}句", "机械段内句数锁死（扼杀行文呼吸感）"),
        (r"80[~到\-]160\s*字[/每]段|每段.{0,6}字[以之]内", "机械段落字数锁死（诱发碎句焦虑）"),
        (r"纯汉字严格控制在|字数(?:必须)?严格(?:控制|锁死)在.{0,20}之间", "窄字数区间机械锁死"),
        (r"对话比例.{0,12}\d+%", "对话百分比机械配额锁死"),
        (r"突发度.{0,8}(?:>=|≥|不低于)|严禁出现以下\s*\d+\s*个词", "微观统计指标或长串负面禁词轰炸"),
    ]

    def audit_prompt_freedom(self, prompt_text: str) -> Dict[str, Any]:
        """审计创作提示词是否包含扼杀自然文字灵气的机械限制"""
        shackles: List[str] = []
        for pattern, desc in self.MECHANICAL_SHACKLE_PATTERNS:
            if re.search(pattern, prompt_text):
                shackles.append(desc)

        return {
            "is_free": len(shackles) == 0,
            "mechanical_shackles": shackles,
            "message": (
                "🟢 [MICRO-FREE PASS] 创作上下文清爽无机械枷锁，允许自然文字生长"
                if not shackles
                else f"⚠️ 检测到 {len(shackles)} 项机械枷锁压制文风灵气: {shackles}"
            ),
        }

    def build_free_creative_context(
        self,
        state_ledger: DynamicStoryStateLedger,
        scene_beats: List[str],
        exemplar_snippet: str = "",
    ) -> str:
        """构建内严外宽创作上下文：注入严谨动态状态锚点 + 正向语流样本，不施微观格式枷锁"""
        snapshot = state_ledger.get_state_snapshot()
        lines = ["【内严·当前动态事实锚点（写作必须严格遵循，不可吃书）】"]

        for char_name, info in snapshot["characters"].items():
            parts = [f"角色={char_name}", f"健康={info.get('health_status', '正常')}"]
            if info.get("max_exertion"):
                parts.append(f"体能上限={info['max_exertion']}")
            if info.get("location"):
                parts.append(f"当前位置={info['location']}")
            if info.get("assets"):
                parts.append(f"资产筹码={info['assets']}")
            lines.append("- " + " | ".join(parts))

        if snapshot["canonical_names"]:
            name_notes = [f"{k}（禁写：{','.join(v)}）" for k, v in snapshot["canonical_names"].items()]
            lines.append("- 法定名称：" + "；".join(name_notes))

        if snapshot["forbidden_secrets"]:
            lines.append("- 信息差红线（本章不可泄底）：" + "、".join(snapshot["forbidden_secrets"]))

        lines.append("\n【本章推进节拍】")
        for idx, beat in enumerate(scene_beats, start=1):
            lines.append(f"{idx}. {beat}")

        if exemplar_snippet.strip():
            lines.append("\n【外宽·正向语感参考切片（感受呼吸与留白，无需模仿字数）】")
            lines.append(exemplar_snippet.strip())

        lines.append(
            "\n【创作授权】以上事实边界不可越界；在边界之内，段落长短、句式节奏与叙事方式完全自由发挥，以自然灵气为第一准则。"
        )
        return "\n".join(lines)


