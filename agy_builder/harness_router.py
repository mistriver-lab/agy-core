"""AGY-OS 原生 Harness 必要性判别引擎 (SPEC-39).

核心原则:
1. Y 轴选模型与 X 轴判拓扑正交解耦；
2. Default-Off 默认不触发：90% 日常问答与单点修改返回 action="none"；
3. 反僵化：不设任何对 run_workflow / swarm / ask_question 的硬阻断，仅提供轻量参考或界面建议。
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from .routing_patterns import MICRO_EDIT_RE as _MICRO_EDIT_RE

_CONCEPT_QUESTION_RE = re.compile(
    r"^\s*(?:什么是|啥是|解释一下|解释下|介绍一下|介绍下|聊聊|请问|如何理解|怎么理解|为什么叫|对比一下)"
    r"|^\s*(?:what is|explain|how does)\b",
    re.IGNORECASE,
)

_EXECUTION_SIGNAL_RE = re.compile(
    r"(?:扫描|全仓|批量|逐个|同时|并行开发|开蜂群|分别重构|分别实现|从零设计|重设计|深度排查|修绿|迁移|拷打|对齐需求|别写代码)",
    re.IGNORECASE,
)

_READONLY_LOOKUP_RE = re.compile(
    r"(?:查下|查一下|找一下|在哪|哪个文件|位置|定义|看看|读一下)",
    re.IGNORECASE,
)

_WRITE_ACTION_RE = re.compile(
    r"(?:开发|实现|编写|重构|修改|改造|新建|生成|搭建|修复|写入)",
    re.IGNORECASE,
)

_BTW_RE = re.compile(
    r"(?:主任务继续|后台继续|先别停|顺便问|插问一句|刚才那个.*(?:在哪|定义|值))",
    re.IGNORECASE,
)

_BOOST_RE = re.compile(
    r"(?:死锁|竞态|race\s*condition|连撞[两2]?轮|反复失败|根因未明|深度排查)",
    re.IGNORECASE,
)

_TEAMWORK_RE = re.compile(
    r"(?:跨多天|多天|数十个文件|几十个文件|全仓架构重构|大规模重构|大迁移)",
    re.IGNORECASE,
)

_GOAL_RE = re.compile(
    r"(?:全部修完之前别.*停|彻底跑通修绿|修绿为止|全部通过前不要停|别中途停)",
    re.IGNORECASE,
)

_GRILL_RE = re.compile(
    r"(?:先别写代码|拷打|逐题澄清|需求对齐|对齐一下需求|先问清楚|需求还不明确)",
    re.IGNORECASE,
)

_SWARM_RE = re.compile(
    r"(?:开蜂群|蜂群模式|/swarm|多模块并行|分别(?:开发|重构|实现|改造)|独立模块.*验货)",
    re.IGNORECASE,
)

_BATCH_TARGET_RE = re.compile(
    r"(?:全仓|所有工程|全部工程|桌面工程|批量|逐个|逐一|(?<!\d)[4-9]\s*个|(?<!\d)\d{2,}\s*个)",
    re.IGNORECASE,
)

_AUDIT_PIPELINE_RE = re.compile(
    r"(?:审计|扫描|巡检|核验|检查.*漂移|汇总|结构化汇总|流水线|pipeline)",
    re.IGNORECASE,
)

_DESIGN_SPEC_RE = re.compile(
    r"(?:从零设计|重设计|多页视觉|视觉规范|UI\s*规范|设计系统|去掉?\s*AI\s*味|产品宣传片|Remotion|Stitch)",
    re.IGNORECASE,
)

_WEB_OFFLOAD_EXCLUDE_RE = re.compile(r"(?:接外脑球|收外脑方案|按外脑|落地外脑)", re.IGNORECASE)

_Z_AXIS_CI_VERSION_EXCLUDE_RE = re.compile(
    r"^\s*(?:查下?|看下?|看一下)?\s*(?:CI|GitHub\s*Actions|流水线|构建状态|改版本(?:号)?|升版本(?:号)?|bump\s*version|打\s*tag|发版|commit|提交一下|跑一下?测试)\b",
    re.IGNORECASE,
)

_WEB_OFFLOAD_RE = re.compile(
    r"(?:"
    r"(?:(?:[2-9]\d|\d{3,})\s*页|超长(?:文档|PDF|标书|规范|合同)|几十页|百页).*(?:拆解|提取|梳理|总结|清单|分析|研读)"
    r"|(?:预?拆解|提取|梳理).*(?:(?:[2-9]\d|\d{3,})\s*页|超长(?:文档|PDF|标书|规范|合同)|几十页|百页)"
    r"|翻(?:一下|一翻)?.*(?:旧章|旧稿|前\s*\d+\s*章|前面.*章)|核对.*(?:伏笔|时间线)|卡文.*(?:反转|脑暴)|(?:高自由度|放飞).*(?:细纲|脑暴|文风)"
    r"|全局架构体检|全库.*(?:体检|评级|诊断)|架构体检(?:与|和)?评级|跨多?文件.*(?:疑难|会诊|排错)|先别改代码.*(?:体检|诊断|方案)"
    r"|日志排查|排查日志|分析日志|为什么慢|变慢|卡顿|掉帧|闪退|崩溃|内存泄漏|连续卡壳|卡壳|跨文件重构|打包喂外脑"
    r")",
    re.IGNORECASE,
)

_WEB_OFFLOAD_SCOPE_RE = re.compile(
    r"(?:"
    r"整个(?:项目|工程|仓库|代码库|系统|链路)"
    r"|全(?:仓|库|项目|工程|流程|链路)"
    r"|(?:这|那)?(?:几个|多个|一堆|一大堆|好多|几份|所有|全部).*(?:文件|模块|脚本|文档|日志|章节|设定|大纲|方案)"
    r"|前(?:面|边)?[\u4e00-\u9fa5]{0,4}(?:章|回|大纲|设定)"
    r"|跨(?:模块|工程|仓库|文件|层)"
    r"|(?:太长|很长|好长|几万字|上万字|大部头)"
    r")",
    re.IGNORECASE,
)

_WEB_OFFLOAD_INTENT_RE = re.compile(
    r"(?:"
    r"(?:通读|通盘|从头到尾|从头|全面|系统性?|完整|彻底).*(?:看|过一遍|梳理|理一遍|理清|查|盘点|分析|排查|核对|评估)"
    r"|理不清|绕晕|盘一盘|盘清楚|顺一遍|摸一遍|过一遍|捋一遍|捋清楚|吃书|前后矛盾|逻辑漏洞"
    r"|哪(?:里|儿)?(?:别扭|不合理|耦合|冗余|有问题)|优缺点|利弊|改动面|影响面"
    r"|(?:给|出)个?(?:完整)?(?:改造|重构|优化|架构)?方案|头脑风暴|脑暴|多给几个思路|拓宽思路"
    r"|拎出(?:重点|问题|清单)|会诊|找找根因|查清根因"
    r")",
    re.IGNORECASE,
)

_WEB_OFFLOAD_NO_WRITE_RE = re.compile(
    r"(?:先别|先不要|暂不|不要|别急着)(?:改|动|急着写|急着改|写)代码",
    re.IGNORECASE,
)

_WEB_OFFLOAD_ANALYSIS_CORE_RE = re.compile(
    r"(?:分析|排查|诊断|梳理|盘点|盘清楚|评估|会诊|隐患|漏洞|耦合|利弊|优缺点|改动面|影响面|方案|哪里.*(?:问题|别扭|不合理)|体检)",
    re.IGNORECASE,
)

_PLAN_MODE_RE = re.compile(
    r"(?:"
    r"(?:分步|分阶段|按步骤|端到端|全链路).*(?:实现|开发|改造|重构|打通|落地|接入)"
    r"|(?:跨(?:模块|文件|层)|多(?:个)?(?:文件|模块)).*(?:重构|改造|实现|修改|联调|适配|迁移)"
    r"|(?:重构|改造|联调|适配|迁移).*(?:跨(?:模块|文件|层)|多(?:个)?(?:文件|模块)|整套|整个)"
    r"|先(?:出|给|制定|列)(?:个|一份)?(?:实施|改造|重构|开发)?(?:计划|方案|步骤).*(?:再|然后)(?:改|写|实现|落地|执行)"
    r")",
    re.IGNORECASE,
)


def _matches_web_offload(text: str) -> bool:
    """判别是否命中 Z 轴外脑分流（高置信显式词 / 禁写深度分析 / 广度x深度口语化双槽位）。"""
    if not text or _WEB_OFFLOAD_EXCLUDE_RE.search(text):
        return False
    if _Z_AXIS_CI_VERSION_EXCLUDE_RE.search(text) and "打包喂外脑" not in text:
        return False
    if _WEB_OFFLOAD_RE.search(text):
        return True
    if _WEB_OFFLOAD_NO_WRITE_RE.search(text) and _WEB_OFFLOAD_ANALYSIS_CORE_RE.search(text):
        return True
    if _WEB_OFFLOAD_SCOPE_RE.search(text) and _WEB_OFFLOAD_INTENT_RE.search(text):
        return True
    return False

@dataclass
class HarnessDecision:
    """X 轴 Harness 执行拓扑判别结果。"""

    action: str = "none"  # none | workflow | swarm | grill | design_spec | slash_hint | web_offload | plan_mode
    confidence: float = 0.0
    reason: str = ""
    recommended_tool: str = ""
    recommended_skill: str = ""
    recommended_slash: str = ""
    workflow_template: str = ""
    advisory_text: str = ""
    user_markdown: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为可 JSON 序列化的字典。"""
        return asdict(self)


def _count_enumerated_items(text: str) -> int:
    """估算文本中通过顿号/逗号/和并列列举的模块数量。"""
    chunks = [c.strip() for c in re.split(r"[、,，和及与/]+", text) if c.strip()]
    return len(chunks)


def _build_advisory(headline: str, suggestion: str) -> str:
    """生成精简且显式声明非强制的轻量提示文本 (<= 220 字符)。"""
    text = f"【可选拓扑提示·非强制】{headline}。{suggestion}。请结合代码实况自主判断是否采用，不强制。"
    return text[:220]


class HarnessNecessityGate:
    """两级结构必要性漏斗：先一票否决放行，再检验结构门槛。"""

    def evaluate(self, user_input: Any, policy: Optional[Dict[str, Any]] = None) -> HarnessDecision:
        """评估用户输入是否真正需要高阶 Antigravity Harness 能力。"""
        text = str(user_input or "").strip()
        if len(text) < 4:
            return HarnessDecision(reason="empty_or_greeting")

        # Stage 1: Negative-First Fast Exit
        is_conceptual_question = bool(_CONCEPT_QUESTION_RE.search(text)) and (
            not _EXECUTION_SIGNAL_RE.search(text) or bool(re.search(r"(?:的原理|是什么|怎么回事)[？?]?$", text))
        )
        if is_conceptual_question:
            return HarnessDecision(reason="conceptual_question_fast_exit")

        z_cfg = policy.get("z_axis") if isinstance(policy, dict) and isinstance(policy.get("z_axis"), dict) else {}
        z_enabled = bool(z_cfg.get("enabled", True))
        z_excluded = False
        z_extra_hit = False
        if z_enabled and not _WEB_OFFLOAD_EXCLUDE_RE.search(text):
            text_l = text.lower()
            excl_kw = z_cfg.get("exclude_keywords")
            if isinstance(excl_kw, list):
                z_excluded = any(str(k).strip().lower() in text_l for k in excl_kw if str(k).strip())
            if not z_excluded:
                extra_kw = z_cfg.get("extra_keywords")
                if isinstance(extra_kw, list):
                    z_extra_hit = any(str(k).strip().lower() in text_l for k in extra_kw if str(k).strip())

        is_web_offload_candidate = z_enabled and not z_excluded and (z_extra_hit or _matches_web_offload(text))
        has_high_order_signal = is_web_offload_candidate or any(
            rx.search(text)
            for rx in (_BATCH_TARGET_RE, _SWARM_RE, _TEAMWORK_RE, _BOOST_RE, _GOAL_RE, _GRILL_RE, _DESIGN_SPEC_RE)
        )
        if _MICRO_EDIT_RE.search(text) and not has_high_order_signal:
            return HarnessDecision(reason="micro_or_single_file_edit")

        # 旁路问答优先于普通只读退避：仅当明确处于长任务中途插问时提示 /btw
        if _BTW_RE.search(text):
            return HarnessDecision(
                action="slash_hint",
                confidence=0.92,
                reason="side_question_during_running_task",
                recommended_slash="/btw",
                advisory_text=_build_advisory(
                    "检测到主任务进行中的旁路插问",
                    "此类事实速查适合在客户端使用 `/btw` 只读分叉窗口处理，避免打断主会话上下文",
                ),
                user_markdown="💡 **可选建议**：此类中途插问可在客户端输入 `/btw`（只读侧窗查代码，不打断当前主任务、不写回主历史）。",
            )

        # 纯只读查询绝不拉起重型多写编排
        if (
            _READONLY_LOOKUP_RE.search(text)
            and not _WRITE_ACTION_RE.search(text)
            and not _AUDIT_PIPELINE_RE.search(text)
            and not is_web_offload_candidate
        ):
            return HarnessDecision(reason="readonly_lookup_no_orchestration")
        # Stage 2: Structural Necessity Threshold
        if _BOOST_RE.search(text):
            return HarnessDecision(
                action="slash_hint",
                confidence=0.9,
                reason="hard_concurrency_or_repeated_bug",
                recommended_slash="/boost",
                advisory_text=_build_advisory(
                    "检测到疑难并发/反复受阻问题",
                    "若需多轮深度交叉推演，可建议用户使用 `/boost`（付费版）或切高思模型点射",
                ),
                user_markdown="💡 **可选建议**：此类复杂死锁/疑难根因排查可使用客户端 `/boost` 启动多视角深度推演。",
            )

        if _TEAMWORK_RE.search(text):
            return HarnessDecision(
                action="slash_hint",
                confidence=0.9,
                reason="multi_day_large_scale_migration",
                recommended_slash="/teamwork",
                advisory_text=_build_advisory(
                    "检测到跨多天/数十文件级大迁移",
                    "此类超长跨度重构可提示用户考虑客户端 `/teamwork` 多智能体团队协作",
                ),
                user_markdown="💡 **可选建议**：跨多天、数十文件的大规模迁移可使用客户端 `/teamwork` 进行长程里程碑协同。",
            )

        if _GOAL_RE.search(text):
            return HarnessDecision(
                action="slash_hint",
                confidence=0.9,
                reason="continuous_goal_until_all_green",
                recommended_slash="/goal",
                advisory_text=_build_advisory(
                    "检测到持续运行至全绿的目标约束",
                    "客户端 `/goal` 模式可自动防止中途停顿早退",
                ),
                user_markdown="💡 **可选建议**：希望彻底跑通修绿前不中断，可在客户端使用 `/goal` 锁定闭环目标。",
            )

        if _GRILL_RE.search(text):
            return HarnessDecision(
                action="grill",
                confidence=0.91,
                reason="ambiguous_new_project_needs_clarification",
                recommended_tool="ask_question",
                recommended_slash="/plan /grill-me",
                advisory_text=_build_advisory(
                    "检测到先对齐细节的澄清诉求",
                    "建议先查代码可确认项，再用 `ask_question` 逐题给出推荐答案澄清决策点",
                ),
                user_markdown="💡 **可选建议**：也可在客户端使用 `/plan /grill-me` 逐题交互拍板后再出完整计划。",
            )

        if _SWARM_RE.search(text) and _WRITE_ACTION_RE.search(text):
            if _count_enumerated_items(text) >= 3 or "蜂群" in text or "多模块" in text or "独立模块" in text:
                return HarnessDecision(
                    action="swarm",
                    confidence=0.9,
                    reason="three_or_more_decoupled_write_modules",
                    recommended_tool="swarm",
                    recommended_skill="agy-swarm-dispatch",
                    recommended_slash="/swarm",
                    advisory_text=_build_advisory(
                        "检测到 >=3 个解耦模块的并行修改需求",
                        "若确认各模块边界独立，可读取 `.agents/skills/agy-swarm-dispatch/SKILL.md` 启动原生蜂群协同",
                    ),
                    user_markdown="💡 **可选建议**：多模块独立并行改造可打开 Open Swarm 看板跟踪任务分工与 `@verifier` 验收。",
                )

        if _BATCH_TARGET_RE.search(text) and _AUDIT_PIPELINE_RE.search(text):
            fleet_tpl = ".agents/workflows/fleet_drift_audit.py"
            parallel_tpl = ".agents/workflows/parallel_code_audit.py"
            if re.search(r"工程|fleet|STATE\.md|hooks\.json", text, re.IGNORECASE) and (Path.cwd() / fleet_tpl).is_file():
                template = fleet_tpl
            else:
                template = parallel_tpl
            return HarnessDecision(
                action="workflow",
                confidence=0.92,
                reason="multi_target_fanout_audit_or_pipeline",
                recommended_tool="run_workflow",
                recommended_slash="/run-workflow",
                workflow_template=template,
                advisory_text=_build_advisory(
                    "检测到多对象批量扇出审计/巡检",
                    f"适合通过 `run_workflow`（参考 `{template}`）并行执行并结构化汇总，保护主上下文",
                ),
            )

        if _DESIGN_SPEC_RE.search(text):
            return HarnessDecision(
                action="design_spec",
                confidence=0.88,
                reason="from_scratch_visual_design_system",
                recommended_skill="stitch-design",
                advisory_text=_build_advisory(
                    "检测到从零构建多页视觉规范/宣传片诉求",
                    "建议先沉淀 `DESIGN.md` 视觉契约；如需专业界面与 Remotion 流水线可选装 `stitch` MCP",
                ),
            )

        if is_web_offload_candidate:
            return HarnessDecision(
                action="web_offload",
                confidence=0.89,
                reason="high_read_long_context_or_brainstorm_offload",
                recommended_tool="agy-web-mcp",
                recommended_skill="agy-os",
                advisory_text=_build_advisory(
                    "[Z-AXIS HINT] 检测到高读低写/疑难会诊/日志排查/跨文件重构信号",
                    "可先执行 `python -m tools.agy_web_mcp.pack_for_web --root . --paths <目标...> --desktop` 单包投递至 `桌面/外脑投递箱/` 交由 Gemini 网页外脑出补丁/方案，本窗口仅“接外脑球”切片轻审落盘验绿",
                ),
                user_markdown="🌐 **[Z-AXIS HINT] 可选外脑分流**：此类高读/日志排查/跨文件会诊活可先打包喂 Gemini 网页外脑（`agy-web-mcp` / `pack_for_web --desktop`）省本地额度，分析完回本窗口说 **“接外脑球”** 轻量审查落盘验收。",
            )

        if not _WEB_OFFLOAD_EXCLUDE_RE.search(text) and _PLAN_MODE_RE.search(text):
            return HarnessDecision(
                action="plan_mode",
                confidence=0.86,
                reason="multi_step_or_cross_file_implementation",
                recommended_slash="/plan",
                advisory_text=_build_advisory(
                    "检测到跨文件/多步实现或改造任务",
                    "若当前处于聊天(Fast)模式，建议切换至任务模式（Planning / `/plan`）先锁计划再落盘",
                ),
                user_markdown="💡 **可选模式建议**：此类多步/跨文件改造建议使用客户端 **任务模式（Planning / `/plan`）** 先锁定方案再执行；简单小改留在聊天模式即可。",
            )

        return HarnessDecision(reason="default_single_track")


def build_pre_invocation_response(payload: Any) -> Dict[str, Any]:
    """
    为 PreInvocation Hook 构建零缓存污染、非强制的拓扑提示响应。
    - invocationNum > 1 一律毫秒级返回 {}；
    - 子代理沙箱中一律返回 {}；
    - action == "none" 一律返回 {}。
    """
    if not isinstance(payload, dict):
        return {}
    try:
        inv_num = int(payload.get("invocationNum", 1) or 1)
    except (TypeError, ValueError, OverflowError):
        inv_num = 1
    if inv_num > 1:
        return {}

    from .global_hook_engine import _resolve_payload_workspace, is_subagent_environment, load_hook_policy

    if is_subagent_environment():
        return {}

    last_input = str(payload.get("lastUserInput", "") or "")
    policy = load_hook_policy(_resolve_payload_workspace(payload))
    decision = HarnessNecessityGate().evaluate(last_input, policy=policy)
    if decision.action == "none" or not decision.advisory_text:
        return {}

    sys_msg_text = decision.advisory_text
    if decision.user_markdown and decision.user_markdown not in sys_msg_text:
        sys_msg_text = f"{sys_msg_text}\n{decision.user_markdown}"

    return {"injectSteps": [{"systemMessage": {"systemMessage": sys_msg_text}}]}
