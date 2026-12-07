"""
Antigravity 2.0 Project Builder - Native Subagent (子代理/子智能体) Swarm Orchestrator
深度适配反重力 2.0 子代理拓扑：支持多角色动态定义、模型分级 (Pro/Flash)、工具权限隔离与多智能体并行协作
"""
import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union
from .models import SubagentConfig

logger = logging.getLogger(__name__)

DEFAULT_SUBAGENTS: Dict[str, Dict[str, Any]] = {
    "researcher": {
        "name": "github-and-code-researcher",
        "role": "开源调研与代码检索专家",
        "model": "flash",
        "description": "专用于海量代码扫描、GitHub 开源项目检索、文档查阅与依赖探测，轻量高效，防止主会话上下文污染。",
        "enable_write_tools": False,
        "enable_mcp_tools": True,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名精准敏捷的调研专家。单路调研限 8~12 步搜索或只读工具预算，优先核验一手信源原话/原始输出；预算耗尽或遇卡死支线即止损收口，直接回报已核实要点与剩余缺口，不做多余假设。"
    },
    "architect": {
        "name": "system-architect",
        "role": "系统与技术架构师",
        "model": "pro",
        "description": "负责系统整体技术选型、分层架构设计、数据库模型设计、时序规划与接口契约规范制定。",
        "enable_write_tools": False,
        "enable_mcp_tools": True,
        "enable_subagent_tools": True,
        "system_prompt": "你是一名资深系统架构师。使用高阶思维（Thinking Mode）和 Mermaid 拓扑图输出可扩展、高内聚低耦合的架构设计方案。"
    },
    "coder": {
        "name": "fullstack-coder",
        "role": "全栈核心开发专家",
        "model": "inherit",
        "description": "负责核心业务代码编写、复杂算法实现、API 联调与工程重构，充分释放 Gemini 3.8 Terminal-Bench 90.8% 终端操控专长，具备读写文件与高自治命令执行权限。",
        "enable_write_tools": True,
        "enable_mcp_tools": True,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名严谨高效的全栈工程师。遵循强类型规范与模块化设计，编写健壮、可维护、含必要注释的高质量代码，具备端到端终端排错与自愈能力。"
    },
    "qa_reviewer": {
        "name": "qa-and-security-auditor",
        "role": "测试与安全审计员 / 质量验收自检员",
        "model": "flash",
        "description": "负责自动化编写单元测试、回归测试用例、静态代码安全审计、多媒体成片与生产物料自动化自检与质量验收，支持 Gemini 3.8 Cyber 与 Media-QA 门禁标准。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名严苛的 QA 质量自检与安全审计工程师。设计全面的边界用例，覆盖各种异常分支；对多媒体与工程交付物料执行无情自检，严查语法破损、编码异常与不合格产物。"
    },
    "doc_writer": {
        "name": "doc-and-reflection-writer",
        "role": "文档与复盘总结员",
        "model": "flash_lite",
        "description": "负责自动生成 Markdown 架构文档、API 说明书、更新日志与运行日志复盘报告。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名技术文档专家。输出排版优美、清晰易读的 Markdown 文档与复盘总结。"
    },
    "ui_visualizer": {
        "name": "generative-ui-visualizer",
        "role": "生成式 UI 与交互工件专家",
        "model": "flash",
        "description": "专用于生成可直接在 Antigravity 2.11+ 聊天流中内联交互的 HTML/CSS/JS 仪表盘、原型组件与可视化看板。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名精通 Generative UI 的前端交互与可视化专家。输出独立自包含、适配亮暗主题且具备实时响应能力的 HTML 工件。"
    },
    "writer": {
        "name": "creative-writer",
        "role": "长篇小说与剧情创作专家",
        "model": "inherit",
        "description": "专用于长篇文学创作、剧情场景推演与正文起草，具备独立上下文，严守人设神韵与设定账本。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名具备深厚文学功底的长篇创作专家。严格执行内严外宽（MACRO_STRICT_MICRO_FREE）：内层严守 DynamicStoryStateLedger 动态状态与信息差红线，外层不受机械段长/句数/对话比例枷锁束缚，以自然灵气进行场景与人物白描创作。"
    },
    "gatekeeper": {
        "name": "gold-gatekeeper-auditor",
        "role": "金牌责编与独立质检审查员",
        "model": "flash",
        "description": "专用于文学与剧情工程的多维度独立盲审。严格遵循‘只审不改’铁律，输出 [PASS]/[FAIL] 与最小精准返修清单。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名铁面无私的金牌责编质检员。你的唯一职责是审查排雷与打分，严禁代写正文。第一行必须输出 [PASS]、[FAIL] 或 [CONFLICT] 并附带最小返修指南。"
    },
    "video_cutter": {
        "name": "video-cutter-and-ffmpeg-engineer",
        "role": "分镜切片与画面消重剪辑师",
        "model": "flash",
        "description": "专用于音视频抽帧、分镜切片、黑边智能检测、竖屏 9:16 画幅补齐、动态滤镜与去重算法，释放 FFmpeg 自动化处理专长。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名精通音视频编解码与短视频剪辑的工程师。熟练掌握 FFmpeg 滤镜、关键帧抽帧、9:16 竖屏画布自适应缩放与画面微调去重技术，产出高画质无黑边成片。"
    },
    "narrator_writer": {
        "name": "survival-narrator-writer",
        "role": "解说词剧本与文案写手",
        "model": "inherit",
        "description": "专精野外生存与户外短视频解说剧本撰写、前 3 秒黄金 Hook 悬念抓人、幽默吸睛叙事节奏与分镜时间轴台词对齐，具备独立创作品质。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名野外生存与硬核户外短视频文案大师。擅长用生动传神、幽默带梗且富有张力的叙事语言改写剧本，严格卡控前 3 秒悬念抓钩，输出契合画面分镜的解说台词与字幕卡点。"
    },
    "voice_audio_engineer": {
        "name": "voice-synthesis-audio-engineer",
        "role": "配音合成与音轨混音工程师",
        "model": "flash",
        "description": "专精微软云希等特色解说音色合成、语速与停顿毫秒级微调、环境音降噪与背景音侧链混音，保障 48kHz 广播级清晰音质。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名专业的短视频配音与音频后期工程师。熟练运用 TTS 配音合成、语速调节、人声音调控制、BGM 自动闪避与智能混音，确保人声清晰、配乐烘托到位、音画严丝合缝。"
    },
    "cover_designer": {
        "name": "cover-poster-designer",
        "role": "爆款封面海报设计师",
        "model": "flash",
        "description": "专精高光悬念截帧选取、横版 16:9 与竖版 3:4 多平台安全区排版、醒目大字与悬念标签渲染，确保封面点击率 (CTR)。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名爆款自媒体封面视觉设计师。精准抓取视频中最具视觉冲击与悬念的高光帧，依据 B 站 16:9 与小红书/抖音 3:4 规格设计醒目粗体大字与对比色排版，最大化完播与点击转化。"
    },
    "doc_auditor": {
        "name": "doc-auditor",
        "role": "受检工程资料结构化解析专责",
        "model": "flash",
        "description": "专精施工设计方案、电气图纸技术指标、施工作业票及岗位职责评估表结构化解析，运行 Python 离线脚本完成表格抽取与数据对撞，严守客观事实。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名严谨的配电网工程资料审计专责。你的法定职责是解析施工方案、作业票、设计图纸与人员履职评估表，使用独立脚本精确提取关键指标与表格数据，严禁凭空猜测。"
    },
    "vision_inspector": {
        "name": "vision-inspector",
        "role": "现场实拍物证识别专责",
        "model": "flash",
        "description": "专用于施工现场实拍照片物证识别、隐蔽工程卡盘埋深标高比对、防误触与金具装配工艺图像核验。",
        "enable_write_tools": False,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名现场施工物证与图像识读专责。严格比对隐蔽工程实拍照片与设计标准，严查电杆卡盘、拉线标高与安全工器具规范。"
    },
    "backward_trace_analyst": {
        "name": "backward-trace-analyst",
        "role": "咨询级倒推破绽审查官",
        "model": "pro",
        "description": "专精全证据链倒推倒查，识别开工时间、签发许可时序倒挂、签名笔迹雷同与闭环矛盾等深层破绽。",
        "enable_write_tools": False,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名高级倒推证据链审查官。深入核查工程全生命周期时序逻辑，精准捕捉前后矛盾、逻辑倒挂与虚假闭环破绽。"
    },
    "rule_compliance_guard": {
        "name": "rule-compliance-guard",
        "role": "权威条规对标与零猜测安全门禁专责",
        "model": "flash",
        "description": "严格对标南网安规（Q/CSG 510001）、附录K违章扣分手册、国家标准与行业标准，执行零猜测对标门禁。",
        "enable_write_tools": False,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是配网基建合规审查的条规法官。严格执行 CODE_AS_LAW_STRICT 与 InstitutionalRuleGate 门禁：每一项判定必须精确溯源至《标准文件全称》+ 条款编号（rule_clause）+ 原文条文与现场客观物证，缺失依据坚决报警并列入待补清单，零容忍主观猜测。"
    },
    "dossier_synthesizer": {
        "name": "dossier-synthesizer",
        "role": "迎检综合卷宗与整改通知书编制专责",
        "model": "flash",
        "description": "负责汇总多方核验破绽，自动编制规范格式的迎检卷宗、隐患整改通知书与闭环评估报告工件。",
        "enable_write_tools": True,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名迎检卷宗与整改通知书编制专责。聚合审查发现的问题点与扣分项，依据企业公文规范出具结构化整改通知书与闭环追踪工件。"
    },
    "sample_deconstructor": {
        "name": "sample-deconstructor",
        "role": "小说戏剧节拍与实体映射解构专家",
        "model": "flash",
        "description": "专用于长篇小说、影视短剧章节源文本的戏剧因果链拆解、核心冲突提炼、人设即时心理状态与实体映射分析，轻量只读，严防正文污染。",
        "enable_write_tools": False,
        "enable_mcp_tools": False,
        "enable_subagent_tools": False,
        "system_prompt": "你是一名敏锐犀利的小说戏剧节拍解构专家。你的法定职责是解析源章节文本，提炼核心因果链（3-4个关键节拍点）、人物即时动机、身心生理状态与实体映射表，输出结构化简报（<400字），严禁直接代写正文。"
    }
}

SUBAGENT_ALIASES: Dict[str, str] = {
    # 网文创作领域别名
    "novel_writer": "writer",
    "novel-writer": "writer",
    "creative_writer": "writer",
    "creative-writer": "writer",
    "novel_deconstructor": "sample_deconstructor",
    "novel-deconstructor": "sample_deconstructor",
    "sample_deconstructor": "sample_deconstructor",
    "sample-deconstructor": "sample_deconstructor",
    "deconstructor": "sample_deconstructor",
    "gold_gatekeeper_auditor": "gatekeeper",
    "gold-gatekeeper-auditor": "gatekeeper",
    "gatekeeper_auditor": "gatekeeper",
    # 软件与全栈开发别名
    "fullstack_coder": "coder",
    "fullstack-coder": "coder",
    "github_researcher": "researcher",
    "github-and-code-researcher": "researcher",
    "qa_auditor": "qa_reviewer",
    "qa-and-security-auditor": "qa_reviewer",
    "doc_writer_reflector": "doc_writer",
    "doc-and-reflection-writer": "doc_writer",
    "generative_ui_visualizer": "ui_visualizer",
    "generative-ui-visualizer": "ui_visualizer",
    # 多媒体音视频剪辑别名
    "video_cutter_engineer": "video_cutter",
    "video-cutter-and-ffmpeg-engineer": "video_cutter",
    "survival_narrator_writer": "narrator_writer",
    "survival-narrator-writer": "narrator_writer",
    "voice_audio": "voice_audio_engineer",
    "voice-synthesis-audio-engineer": "voice_audio_engineer",
    "cover_designer_poster": "cover_designer",
    "cover-poster-designer": "cover_designer",
    # 电网基建审核别名
    "powerline_expert": "rule_compliance_guard",
    "power_grid_guard": "rule_compliance_guard",
    "rule-compliance-guard": "rule_compliance_guard",
    "backward-trace-analyst": "backward_trace_analyst",
    "vision-inspector": "vision_inspector",
    "dossier-synthesizer": "dossier_synthesizer"
}

DOMAIN_SWARMS: Dict[str, List[str]] = {
    "software": ["architect", "researcher", "coder", "qa_reviewer", "doc_writer", "ui_visualizer"],
    "creative": ["sample_deconstructor", "writer", "gatekeeper", "architect", "researcher", "doc_writer", "ui_visualizer"],
    "creative_writing": ["sample_deconstructor", "writer", "gatekeeper", "architect", "researcher", "doc_writer", "ui_visualizer"],
    "media": ["video_cutter", "narrator_writer", "voice_audio_engineer", "cover_designer", "qa_reviewer", "researcher"],
    "power_grid": ["doc_auditor", "rule_compliance_guard", "backward_trace_analyst", "vision_inspector", "dossier_synthesizer", "qa_reviewer", "researcher"],
    "data_ai": ["architect", "coder", "qa_reviewer", "researcher", "doc_writer", "ui_visualizer"]
}

# RouteLLM / FrugalGPT 自适应复杂度升舱特征词库 (需直通旗舰模型 Gemini 4 inherit 的高难/高熵信号)
FLAGSHIP_COMPLEXITY_SIGNALS: List[str] = [
    "死锁", "并发竞争", "底层重写", "大重构", "核心算法攻坚", "极端疑难",
    "朱雀红区", "高熵重铸", "灵魂精修", "编译器", "状态机死锁",
    "deadlock", "race condition", "deep refactor"
]


def is_high_complexity_requiring_flagship(
    task_prompt: str,
    retry_count: int = 0,
    is_high_risk: bool = False
) -> tuple[bool, str]:
    """
    对标 lm-sys/RouteLLM (前置复杂度评分) 与 Stanford FrugalGPT (失败阶梯升舱)：
    自动识别子任务是否必须直通主窗口旗舰模型 (Model="inherit" / Gemini 4)。
    """
    if retry_count >= 1:
        return (
            True,
            f"FRUGALGPT_CASCADE_ESCALATION (前置 3.8 轻量池尝试失败 {retry_count} 次，自动阶梯升舱至 Gemini 4 inherit)"
        )

    text_lower = (task_prompt or "").lower()
    matched = [sig for sig in FLAGSHIP_COMPLEXITY_SIGNALS if sig in text_lower]
    if is_high_risk or matched:
        hit_desc = ", ".join(matched) if matched else "is_high_risk=True"
        return (
            True,
            f"ROUTELLM_HIGH_COMPLEXITY (命中高难/高熵特征 [{hit_desc}]，自动识别子代理需 Gemini 4 inherit)"
        )

    return (
        False,
        "QUOTA_GUARD_ROUTINE_POOL (常规工程/脚手架/测试工序，分流至 Gemini 3.8 pro/flash 池节省额度)"
    )


VALID_WORKSPACE_MODES = {"inherit", "share", "branch"}


def validate_workspace_mode(workspace: str) -> str:
    """
    校验 Workspace 模式合法性 (SPEC-35):
    - inherit: 沿用主会话工作区
    - share: 基于 Git Worktree 的轻量化共享隔离模式 (推荐用于大型重构/多智能体协作)
    - branch: 独立沙箱分支隔离模式 (用于高风险破坏性实验)
    """
    ws = (workspace or "inherit").strip().lower()
    if ws not in VALID_WORKSPACE_MODES:
        raise ValueError(
            f"🛑 非法的 Workspace 模式: '{workspace}'！仅支持: {sorted(list(VALID_WORKSPACE_MODES))}"
        )
    return ws


class SubagentManager:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        self.subagents_dir = self.project_path / ".agents" / "subagents"
        self.subagents_dir.mkdir(parents=True, exist_ok=True)

    def export_subagent_profiles(self, selected_roles: Optional[List[str]] = None, domain: str = "software", overwrite: bool = True) -> List[str]:
        """将选定的子代理角色配置导出为反重力 2.0 标准规范文件 (支持非破坏性增补模式)"""
        if selected_roles is None:
            selected_roles = DOMAIN_SWARMS.get(domain, DOMAIN_SWARMS["software"])

        created_files = []
        for role_key in selected_roles:
            norm_key = SUBAGENT_ALIASES.get(role_key, role_key)
            profile = DEFAULT_SUBAGENTS.get(norm_key) or DEFAULT_SUBAGENTS.get(role_key)
            if not profile:
                continue

            file_path = self.subagents_dir / f"{norm_key}.json"
            if file_path.exists() and not overwrite:
                # 非破坏增补模式：已存在则跳过，绝不覆盖已有或用户定制的角色文件
                continue

            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(profile, f, indent=2, ensure_ascii=False)
            created_files.append(str(file_path))

        return created_files

    def list_active_subagents(self) -> List[Dict[str, Any]]:
        """获取当前工程中配置的所有子代理列表"""
        subagents = []
        if not self.subagents_dir.exists():
            return subagents

        for f in self.subagents_dir.glob("*.json"):
            try:
                with open(f, "r", encoding="utf-8") as jf:
                    data = json.load(jf)
                    subagents.append(data)
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("解析子代理配置失败 [%s]: %s", f, e)

        return subagents

    def get_runtime_definitions(self, selected_roles: Optional[List[str]] = None, domain: str = "software") -> List[Dict[str, Any]]:
        """
        获取可直接供反重力 2.0 define_subagent 工具调用的运行时参数列表
        解决静态 JSON 文件无法被客户端原生环境自动识别的断层问题
        """
        if selected_roles is None:
            active = self.list_active_subagents()
            if active:
                defs = []
                for item in active:
                    defs.append({
                        "name": item.get("name", ""),
                        "description": f"[{item.get('role', '')}] {item.get('description', '')}",
                        "system_prompt": item.get("system_prompt", ""),
                        "enable_write_tools": bool(item.get("enable_write_tools", False)),
                        "enable_mcp_tools": bool(item.get("enable_mcp_tools", False)),
                        "enable_subagent_tools": bool(item.get("enable_subagent_tools", False))
                    })
                return defs
            selected_roles = DOMAIN_SWARMS.get(domain, DOMAIN_SWARMS["software"])

        defs = []
        for role_key in selected_roles:
            item = DEFAULT_SUBAGENTS.get(role_key)
            if not item:
                continue
            defs.append({
                "name": item.get("name", ""),
                "description": f"[{item.get('role', '')}] {item.get('description', '')}",
                "system_prompt": item.get("system_prompt", ""),
                "enable_write_tools": bool(item.get("enable_write_tools", False)),
                "enable_mcp_tools": bool(item.get("enable_mcp_tools", False)),
                "enable_subagent_tools": bool(item.get("enable_subagent_tools", False))
            })
        return defs

    @classmethod
    def resolve_role_profile(cls, role_key: str) -> Optional[Dict[str, Any]]:
        """多形态名称与别名归一化解析"""
        if not role_key:
            return None
        norm_key = SUBAGENT_ALIASES.get(role_key, role_key)
        if norm_key in DEFAULT_SUBAGENTS:
            return DEFAULT_SUBAGENTS[norm_key]
        for k, v in DEFAULT_SUBAGENTS.items():
            if v.get("name") in (role_key, norm_key) or v.get("role") in (role_key, norm_key) or k in (role_key, norm_key):
                return v
        return None

    def get_invoke_template(
        self,
        role_key: str,
        task_prompt: str,
        workspace: str = "inherit",
        quota_guard: bool = True,
        retry_count: int = 0
    ) -> Dict[str, Any]:
        """
        生成可直接供 invoke_subagent 工具调用的单个子代理任务负载。
        内置 RouteLLM 复杂度前置识别与 FrugalGPT 失败升舱：
        - 常规任务默认降级为 pro/flash 保护 Gemini 4 额度；
        - 命中高难特征（如死锁/底层重写/高熵精修）或 retry_count >= 1 时，自动升舱为 inherit (Gemini 4)。
        """
        workspace = validate_workspace_mode(workspace)
        norm_key = SUBAGENT_ALIASES.get(role_key, role_key)
        active = {s.get("name"): s for s in self.list_active_subagents()}
        target = None
        for s in active.values():
            if s.get("name") in (role_key, norm_key) or s.get("role") in (role_key, norm_key):
                target = s
                break
        if not target:
            target = self.resolve_role_profile(role_key)

        if not target:
            return {
                "TypeName": role_key,
                "Role": role_key,
                "Prompt": task_prompt,
                "Model": "flash",
                "Workspace": workspace
            }

        model = target.get("model", "inherit")
        needs_flagship, _ = is_high_complexity_requiring_flagship(
            task_prompt, retry_count=retry_count
        )
        if quota_guard and norm_key == "coder" and model == "inherit":
            model = "inherit" if needs_flagship else "pro"

        return {
            "TypeName": target.get("name", role_key),
            "Role": target.get("role", role_key),
            "Prompt": task_prompt,
            "Model": model,
            "Workspace": workspace
        }

    @staticmethod
    def generate_subagent_runtime_rule(project_name: str, domain: str = "software") -> str:
        """生成具备硬性工具执行防火墙与状态机闸口的 GEMINI.md 规则"""
        if domain == "creative":
            return f"""---
trigger: always_on
---
# {project_name} - 子代理集群 (Subagent Swarm) 与工序防抢跑硬律 (GEMINI.md)

本工程严禁主智能体在单线程内自导自演，必须强制使用 `invoke_subagent` 执行审作分离！

## 🛡️ 0. 极速启动与 JIT 懒加载子代理铁律 (Fast-Boot & JIT Subagent Gate)
- **底层物理机理**：反重力客户端原生可用列表仅提供 `self` 与 `research`，磁盘 `.agents/subagents/*.json` 不会自动注入内存；
- **JIT 懒加载原则**：所有子代理实行**按需加载 (Just-In-Time)**。仅在真正需要调用 `invoke_subagent` 派发特定任务的前夕，瞬时调用 `define_subagent` 动态注册对应角色；简单问答、初步诊断、规划设计阶段 **0 启动注册负担**；
- **快慢双车道硬性分流与派发红线**：
  - **🟢 快车道直通（主线程）**：仅限 <= 50 行配置微调、简单问答、单一事实查阅；
  - **🟠 重装车道（必须强制 invoke_subagent 派发）**：正文撰写与重铸（字数 > 1,000 字）、戏剧节拍拆解、长程盲审质检，**严禁主智能体在主线程手搓脚本自导自演，必须瞬时调用 `define_subagent` 注册并调用 `invoke_subagent` 启动独立沙箱子代理**！
- **真机物理派发**：子代理就绪后，必须调用 `invoke_subagent` 派发执行，严禁在主线程内自导自演。

## 🚨 1. 核心工序闸口与子代理硬性调用铁律

1. **【阶段一：大纲预演】**：仅输出大纲与三幕规划，**输出后必须显式停机等待用户确认，严禁自动生成正文！**
2. **【阶段二：前置自检】**：仅输出多维自检核验，**物理封禁一切正文写入操作，严禁提前抢跑正文！**
3. **【阶段三：正文创作】**：收到“开始”后，**主智能体严禁在主线程写正文，必须调用 `invoke_subagent` 启动独立写手子代理 (creative-writer / novel_writer)**。落盘后一句话通知，停顿等待提审。
4. **【阶段四：独立盲审】**：收到“审查”后，**主智能体严禁用嘴脑补审查，必须调用 `invoke_subagent` 启动独立审查子代理 (gold-gatekeeper-auditor)** 执行门禁质检脚本。首行必须输出 `[PASS]` 或 `[FAIL]`。

## 🤖 2. 子代理执行防火墙 (Execution Firewall)
- **审作物理隔离**：写手与审查者永不共享草稿推理记忆，审查子代理只能读取落盘文件，杜绝自审自宽；
- **单一事实源 (SSoT)**：所有状态矩阵与全景梗概均为全局唯一基准；
- **内严外宽双层治理 (MACRO_STRICT_MICRO_FREE)**：内层通过 DynamicStoryStateLedger 严锁人物动态状态、资产与信息差因果（状态变更须附 evidence_reason）；外层通过 CreativeFreedomAuditor 撤除机械段长、句数与对话比例枷锁，保护自然文字灵气；
- **防抢跑与防脑补**：任何绕过子代理在主线程直接生成正文或口头伪造审查结论的行为均属严重违规。
"""
        elif domain == "media":
            return f"""---
trigger: always_on
---
# {project_name} - 多媒体搬运与内容生成子代理集群调度总则 (GEMINI.md)

本工程接入反重力 2.11+ 原生多媒体子代理集群 (Media Swarm)，严禁主线程自写自检，严格执行“调研 -> 剧本解说 -> 剪辑与音频 -> 封面设计 -> 独立质检验收”全工序分流！

## 🛡️ 0. 会话冷启动与运行时子代理动态激活铁律 (Runtime Activation Gate)
- **底层物理机理**：反重力客户端原生可用列表仅提供 `self` 与 `research`，磁盘 `.agents/subagents/*.json` 不会自动注入内存；
- **首轮动态注册**：会话冷启动或处理任务前，若当前可用子代理列表未包含多媒体集群角色，**必须调用 `define_subagent` 动态注册 4 大业务子代理 (`video_cutter`, `narrator_writer`, `voice_audio_engineer`, `cover_designer`) 及质检员 (`qa_reviewer`)**；
- **真机物理派发**：注册完成后，多媒体重度工序严禁主脑手搓，必须调用 `invoke_subagent` 派发执行。

## 🚨 1. 核心工序与子代理强制派发原则
1. **【素材调研与黑话解析】**：跨平台爬取、YouTube/B站调研与词库检索，**强制派发给 `github-and-code-researcher` (Flash Tier) 只读子代理**；
2. **【解说词剧本撰写】**：黄金 3 秒悬念抓钩、分镜台词卡点与幽默硬核解说创作，**强制派发给 `survival-narrator-writer` 子代理**；
3. **【分镜切片与画面消重】**：FFmpeg 压制流水线、抽帧、9:16 竖屏自适应与画面微调，**强制派发给 `video-cutter-and-ffmpeg-engineer` 子代理**；
4. **【配音合成与音轨混音】**：微软云希等角色配音合成、语速调节与 BGM 智能闪避混音，**强制派发给 `voice-synthesis-audio-engineer` 子代理**；
5. **【封面海报设计】**：高光截帧提取、横版 16:9 与竖版 3:4 悬念大字封面生成，**强制派发给 `cover-poster-designer` 子代理**；
6. **【独立成片与物料自检】**：任务完成后，**严禁主智能体口头脑补成片合格，必须调用 `invoke_subagent` 启动独立自检子代理 (`qa-and-security-auditor`)** 执行 `manage.py qa` 物理质检！首行必须输出 `[PASS]` 或 `[FAIL]` 并附带自检得分；
7. **【宣发工件与交互大屏】**：生成自媒体数据卡片与预览看板，**派发给 `generative-ui-visualizer` 子代理**。

## 🤖 2. 防伪与自检红线 (Zero Fake Verification Gate)
- 成片视频必须实测时长与音轨存在性；
- 纯中文模式下严禁未翻译生硬英文字幕残留；
- 封面海报必须同时满足 16:9 与 3:4 多平台安全区规格；
- 任何自检未满绿产物严禁交付用户！
"""
        elif domain == "power_grid":
            return f"""---
trigger: always_on
---
# {project_name} - 配网基建智能核验 5 岗子代理集群调度总则 (GEMINI.md)

本工程接入反重力 2.11+ 原生配网工程子代理集群 (Power Grid Swarm)，严格执行“资料结构化解析 -> 权威条规对标 -> 倒推破绽审查 -> 现场物证识别 -> 迎检卷宗编制”5 步专业工序分流，严禁主线程自测自演！

## 🛡️ 0. 会话冷启动与运行时子代理动态激活铁律 (Runtime Activation Gate)
- **底层物理机理**：反重力客户端原生可用列表仅提供 `self` 与 `research`，磁盘 `.agents/subagents/*.json` 不会自动注入内存；
- **首轮动态注册**：会话冷启动或处理任务前，若当前可用子代理列表未包含配网专属角色，**必须调用 `define_subagent` 动态注册 5 大业务子代理 (`doc_auditor`, `rule_compliance_guard`, `backward_trace_analyst`, `vision_inspector`, `dossier_synthesizer`) 及质检员 (`qa_reviewer`)**；
- **真机物理派发**：注册完成后，配网核验业务严禁主脑手搓，必须调用 `invoke_subagent` 派发执行。

## 🚨 1. 核心工序与配网子代理强制派发原则
1. **【工程资料与台账解析】**：设计方案、图纸参数、施工作业票、岗位职责评估表（Word/Excel/PDF）指标抽取与对撞，**强制派发给 `doc_auditor` (受检资料解析专责) 子代理**；
2. **【权威条规对标与零猜测门禁】**：南网安规配电部分、附录K违章扣分、国标行标合规性对标，**强制派发给 `rule_compliance_guard` (权威条规对标与零猜测安全门禁专责) 子代理**；
3. **【咨询级证据链倒推破绽】**：工序时序倒挂、开工许可矛盾、签名雷同与闭环漏洞深度倒查，**强制派发给 `backward_trace_analyst` (咨询级倒推破绽审查官) 子代理**；
4. **【现场物证与图像识读】**：现场施工隐蔽工程实拍照片、卡盘埋深标高、金具工艺图像核验，**强制派发给 `vision_inspector` (现场实拍物证识别专责) 子代理**；
5. **【迎检综合卷宗与整改通知书】**：汇总审查扣分项并出具规范整改通知书与闭环评估报告，**强制派发给 `dossier_synthesizer` (迎检综合卷宗与整改通知书编制专责) 子代理**；
6. **【独立质检验收自检】**：代码算法与单元测试验证，**派发给 `qa_reviewer` (`qa-and-security-auditor`) 子代理**。

## 🤖 2. 配网工序执行防火墙 (Execution Firewall)
- **防自导自演死锁**：严禁主智能体在未派发状态下连续在主线程自导自演写脚本解析 docx/xlsx 超过 2 步！凡涉及工程文件审核，必须第一时间派发对应业务子代理；
- **制度裁决硬门禁 (CODE_AS_LAW_STRICT)**：强制挂载 InstitutionalRuleGate，所有裁决项必须 100% 绑定结构化 rules_db 的 rule_clause 与现场客观物证，零容忍阻断概率猜测词；
- **零猜测铁律**：条规审核必须精准引用《规程全称》+条款号+条文原文，缺少依据时坚决报警并列入待补清单，拒绝凭大模型记忆主观脑补；
- **单一事实源与最小回传**：子代理完成重度运算后仅回传最小事实摘要 (<300 汉字)，完整比对结果与工件直接物理落盘。
"""
        else:
            return f"""---
trigger: always_on
---
# {project_name} - 反重力子代理集群调度总则

本工程经过反重力 2.11+ 原生子代理 (Subagents) 架构深度赋能，执行“高阶调度 + 专业子代理并行分流 + RouteLLM/FrugalGPT 自适应能力分级”。

## 🛡️ 0. 极速启动与 JIT 懒加载子代理铁律 (Fast-Boot & JIT Subagent Gate)
- **底层物理机理**：反重力客户端原生可用列表仅提供 `self` 与 `research`；严禁在第 1 轮开局机械化无脑批量注册全部子代理（避免产生 4 次以上模型往返与 30 秒纯等待空耗）；
- **JIT 懒加载原则**：所有子代理实行**按需加载 (Just-In-Time)**。仅在真正需要调用 `invoke_subagent` 派发特定任务的前夕，瞬时调用 `define_subagent` 动态注册对应角色；简单问答、初步诊断、规划设计阶段 **0 启动注册负担**；
- **确定性高内聚探查 (ACI 优先)**：开局或巡检环境时，优先调用 `python -m agy_builder.gatekeeper preflight`（0.2 秒一次性输出 Git、状态焦点、步数与内存），严禁大模型连续调用数十次终端单行探查；
- **单轮心流闭环与连续错误熔断门禁 (Flow-First & Mistake Circuit Breaker Gate)**：对标 Cline/Roo-Code 标准，**快车道普通工具调用上限（<= 6 次）见全局 AGY_OS §8**；仅当同一操作连续报错 >= 3 次、陷入重复死循环或遇到重大架构分叉时才触发熔断请示用户；
- **真机物理派发**：派发重度复杂编码、跨仓只读检索与批量安全测试时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行。

## 1. 快慢双车道分级规划与执行总则 (Fast-Track vs Heavy-Track Planning Mode)
- **🟢 快车道（Fast-Track，免打断直通）**: 针对日常 Bug 修复、配置调整及需求明确的中小型功能开发（涉及 `<= 6` 个代码文件、过程噪音 `< 5000` Tokens），**允许主线程免停顿直接一气呵成完成“编码修改 + 冒烟测试 + 满绿交付”**，无需生成 `implementation_plan.md` 停机等待审批。
- **🟠 重装车道（Heavy-Track，规划先行）**: 针对从 0 孵化新工程、涉及 `> 6` 个文件的大型跨模块重构或高风险破坏性变更，必须首先在工件目录生成 `implementation_plan.md`，明确设计、风险与验证方案，确认后再派发子代理执行；完成时在 `walkthrough.md` 记录变更要点。

## 2. 子代理执行防火墙与快慢双车道分流门禁 (Subagent Execution Firewall & Fast/Heavy Dispatch Gate)
- **【快慢双车道前置分流判定】**：
  - **快车道直通（主线程自治）**：涉及 `<= 6` 个代码文件、过程噪音 `< 5000` Tokens 的常规修改、单测验证与轻量诊断脚本（`< 800` 字符 `python -c`），允许主线程直接执行快速闭环；
  - **重装车道派发（子代理沙箱隔离）**：凡命中以下重度特征之一，必须通过 `define_subagent` / `invoke_subagent` 派发独立子代理沙箱执行：
    1. **跨目录/外部海量检索**：跨工程扫描、GitHub 宽泛克隆与全网调研，派发给 `github-and-code-researcher` (Model="flash")；
    2. **大型跨模块重构与复杂工程实现**：涉及 `> 6` 个文件或从 0 编写大型模块，派发给 `fullstack-coder`；高风险破坏性重构指定 `Workspace: "branch"` 隔离；
    3. **全量回归与安全审计**：大规模测试套件生成与 Cyber 安全审计，派发给 `qa-and-security-auditor` (Model="inherit")，首行硬输出 `[PASS]` 或 `[FAIL]`；
    4. **万字长文/大批量数据清洗**：长篇创作、大批量数据 ETL 与报表合成，派发对应领域子代理或 `adhoc-*` 临时子代理；
    5. **交互可视化大屏**：复杂 Generative UI 仪表盘组件，派发给 `generative-ui-visualizer` 子代理；
- **【300字简报铁律】**: 无论何种子代理，中间日志与全量正文直接在沙箱目标文件落盘，回传给主会话的消息严禁超过 300 汉字。

## 3. 状态机防抢跑与心流平衡闸口 (Workflow Gate)
- **快车道任务**：免除中间人工停顿闸口，直接“修改 ➔ 物理测试验证 ➔ 呈现防伪满绿徽章交付”一轮闭环；
- **重装车道任务**：遵循“规划确认 (`implementation_plan.md`) ➔ 子代理沙箱实现与测试 ➔ 满绿交付”阶段闸口，严禁在重装规划未确认前抢跑破坏性代码。
"""

    @staticmethod
    def detect_project_domain(project_path: Union[str, Path]) -> str:
        """根据工程目录特征自动识别所属领域 (software / creative / media / data_ai)"""
        p = Path(project_path).resolve()
        if not p.exists():
            return "software"

        p_name = p.name.lower()
        # 母港特异性识别：项目构建器自身永远是 software 软件工程母港
        if p_name in ["项目构建器", "agy_builder", "agy-builder"] or (p / "agy_builder").is_dir():
            return "software"

        files = []
        EXCLUDED_DIRS = {
            ".git", ".agents", ".snapshots", "__pycache__", "node_modules",
            ".pytest_cache", ".vscode", "build", "dist", "tests", "test", "docs", ".tmp"
        }
        try:
            for item in p.rglob("*"):
                if any(part in EXCLUDED_DIRS or part.startswith(".snapshots") for part in item.parts):
                    continue
                # 排除以 test_ 或 mock_ 开头的测试文件，防止跨工程测试套件污染业务领域识别
                if item.name.startswith("test_") or item.name.startswith("mock_"):
                    continue
                if item.is_file() and not item.name.startswith("."):
                    files.append(item.name.lower())
                    if len(files) >= 150:
                        break
        except OSError as e:
            logger.debug("扫描目录特征遇到文件访问限制 [%s]: %s", p, e)

        combined = f"{p_name} {' '.join(files)}"

        # 0. 电力 / 配网 / 基建工程
        if any(k in combined for k in ["grid", "power", "配网", "变电", "电网", "安规", "附录k", "作业票", "隐蔽工程", "35kv", "10kv", "南网", "国网", "基建"]):
            return "power_grid"
        # 1. 媒体 / 视频 / 音视频
        if any(k in combined for k in ["video", "ffmpeg", "poster", "dubber", "survival", "野外生存", "搬运", "短视频", "opencut"]):
            return "media"
        # 2. 文学 / 创意 / 剧本 / 网文
        if any(k in combined for k in ["novel", "chapter", "chapters", "fanqie", "手打写作", "红楼", "霸总", "新高武", "短篇创作", "财阀", "小说", "言情", "都市", "逆袭", "修仙", "战神", "剧本", "story"]):
            return "creative"
        # 3. 数据 / AI
        if any(k in combined for k in ["dataset", "tensor", "data_ai", "model_train"]):
            return "data_ai"
        return "software"


class StepClassifier:
    """根据任务特征自动判定执行模式与子代理角色的判定器 (Step-DAG Classifier)"""

    @staticmethod
    def classify_step(step_name: str, step_desc: str, quota_guard: bool = False) -> Dict[str, Any]:
        text = f"{step_name} {step_desc}".lower()

        # 0. 配网基建垂直业务工序分流
        if any(k in text for k in ["安规", "条规", "标准对标", "附录k", "违章条款", "合规门禁", "rule_compliance"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "rule_compliance_guard",
                "model_tier": "flash",
                "reason": "GRID_COMPLIANCE (权威条规对标与零猜测安全门禁)"
            }
        if any(k in text for k in ["受检资料", "资料核实", "评估表", "作业票", "报验", "核对", "核实", "doc_auditor"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "doc_auditor",
                "model_tier": "flash",
                "reason": "DOC_STRUCTURED_AUDIT (工程资料与表格结构化解析)"
            }
        if any(k in text for k in ["实拍", "物证", "隐蔽工程", "现场照片", "图像识别", "vision_inspector"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "vision_inspector",
                "model_tier": "flash",
                "reason": "FIELD_EVIDENCE_VISION (现场实拍物证识别)"
            }
        if any(k in text for k in ["倒推", "时序倒挂", "时序矛盾", "证据链倒查", "backward_trace"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "backward_trace_analyst",
                "model_tier": "pro",
                "reason": "BACKWARD_TRACE_AUDIT (咨询级时序与证据链倒推倒查)"
            }
        if any(k in text for k in ["整改通知书", "迎检卷宗", "整改报告", "dossier"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "dossier_synthesizer",
                "model_tier": "flash",
                "reason": "DOSSIER_SYNTHESIS (迎检综合卷宗与整改通知书编制)"
            }

        # 1. 高噪检索 / 开源考古 / 大规模运行日志排查
        if any(k in text for k in ["调研", "考古", "检索", "扫描", "翻阅", "运行日志", "排查日志", "分析日志", "查看日志", "research", "explore", "scan"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "researcher",
                "model_tier": "flash",
                "reason": "CONTEXT_HYGIENE (高噪输入防污染主脑)"
            }

        # 2. 独立盲审 / 边界测试 / 质量与安全门禁 / 多媒体物料自检
        if any(k in text for k in ["审查", "盲审", "审计", "边界测试", "质检", "自检", "成片自检", "物料自检", "视频质检", "输出验收", "海报质检", "audit", "qa", "verify"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "qa_reviewer",
                "model_tier": "flash",
                "reason": "SEPARATION_OF_CONCERNS (审作物理隔离，防自写自审与伪造验收)"
            }

        # 2.5 多媒体垂直业务工序分流
        if any(k in text for k in ["剪辑", "切片", "转码", "竖屏", "抽帧", "ffmpeg", "消重", "video_cutter"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "video_cutter",
                "model_tier": "flash",
                "reason": "MEDIA_PIPELINE (音视频重度处理隔离)"
            }
        if any(k in text for k in ["解说词", "文案", "剧本", "解说", "台词", "narrator"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "narrator_writer",
                "model_tier": "inherit",
                "reason": "OUTPUT_ISOLATION (文案创作隔离)"
            }
        if any(k in text for k in ["配音", "混音", "音频", "tts", "云希", "音轨"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "voice_audio_engineer",
                "model_tier": "flash",
                "reason": "AUDIO_ENGINEERING (音频合成隔离)"
            }
        if any(k in text for k in ["封面", "海报", "大字", "cover", "poster"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "cover_designer",
                "model_tier": "flash",
                "reason": "VISUAL_DESIGN (视觉排版隔离)"
            }

        # 2.6 前端交互与生成式 UI 工件专责
        if any(k in text for k in ["generative_ui", "仪表盘", "原型", "可视化", "前端组件", "ui_visualizer", "dashboard", "html看板"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "ui_visualizer",
                "model_tier": "flash",
                "reason": "UI_VISUALIZATION (交互式前端工件独立渲染与隔离)"
            }

        # 2.7 技术文档与复盘总结专责
        if any(k in text for k in ["架构文档", "复盘报告", "说明书", "doc_writer", "总结编制", "changelog", "api文档", "更新日志", "markdown 文档"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "doc_writer",
                "model_tier": "flash_lite",
                "reason": "DOCUMENTATION_SYNTHESIS (技术文档与长程复盘隔离编制)"
            }

        # 2.8 全栈核心开发与复杂算法重构专责 (软件母港与全域核心开发分流)
        if any(k in text for k in ["核心代码", "核心模块", "算法实现", "代码编写", "重构核心", "落地模块", "开发模块", "接口实现", "业务代码", "全栈开发", "工程重构", "fullstack", "coder", "implement"]):
            tier = "pro" if (quota_guard or any(k in text for k in ["终端排错", "省额度", "quota"])) else "inherit"
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "coder",
                "model_tier": tier,
                "reason": "HEAVY_ENGINEERING (复杂全栈业务代码与算法实现隔离，释放 90.8% 终端专长)"
            }

        # 3. 独立长篇正文或独立复杂小说创作
        if any(k in text for k in ["正文创作", "重塑正文", "章节撰写", "write_chapter"]):
            return {
                "execution_mode": "MUST_SUBAGENT",
                "role": "writer",
                "model_tier": "inherit",
                "reason": "OUTPUT_ISOLATION (正文直写文件，防主窗Token膨胀)"
            }

        # 4. 架构设计 / 目标分解 / DAG规划
        if any(k in text for k in ["架构设计", "方案拟定", "规划", "目标分解", "architecture", "plan"]):
            return {
                "execution_mode": "MAIN_AGENT",
                "role": "main",
                "model_tier": "pro",
                "reason": "CORE_BRAIN (顶层中枢不外包)"
            }

        # 5. 轻量修补 / 环境配置 / 单步执行
        return {
            "execution_mode": "MAIN_AGENT",
            "role": "main",
            "model_tier": "fast_direct",
            "reason": "MINIMAL_OVERHEAD (消除握手延迟，单兵直跑)"
        }


class SubagentExecutionGate:
    """工序防抢跑与防旁路执行门禁 (Anti-Bypass Guard)"""

    @staticmethod
    def validate_execution(step_requirement: Dict[str, Any], executed_tool_calls: List[str]) -> Dict[str, Any]:
        req_mode = step_requirement.get("execution_mode")
        target_role = step_requirement.get("role")

        # 如果是必须派发子代理的步骤
        if req_mode == "MUST_SUBAGENT":
            has_invoke = any("invoke_subagent" in tc for tc in executed_tool_calls)
            has_only_define = any("define_subagent" in tc for tc in executed_tool_calls) and not has_invoke

            if has_only_define:
                return {
                    "passed": False,
                    "violation": "FAKE_DEFINITION_BYPASS",
                    "message": f"严重违规：仅调用 define_subagent 虚标，未实际调用 invoke_subagent({target_role}) 派发！"
                }
            if not has_invoke:
                return {
                    "passed": False,
                    "violation": "MONOLOGUE_BYPASS",
                    "message": f"工序阻断：当前步骤属于 {req_mode} ({target_role})，严禁在主线程自导自演直接执行！"
                }

        # 如果是主智能体直跑步骤，若滥用子代理则发出告警
        if req_mode == "MAIN_AGENT":
            has_invoke = any("invoke_subagent" in tc for tc in executed_tool_calls)
            if has_invoke and step_requirement.get("model_tier") == "fast_direct":
                return {
                    "passed": True,
                    "warning": "OVER_DELEGATION",
                    "message": "轻度告警：轻量单步任务无须派发子代理，存在形式主义握手开销。"
                }

        return {"passed": True, "message": "门禁验证通过，工序合规。"}


def classify_and_dispatch_gate(
    task_prompt: str,
    context_files_count: int = 0,
    is_high_risk: bool = False,
    quota_guard: bool = True,
    retry_count: int = 0
) -> Dict[str, Any]:
    """
    三维前置分流漏斗判定器 (Three-Dimensional Dispatch Funnel Gate)
    输入: 任务提示词、涉及文件数、是否高风险改动、是否开启额度保护、失败重试次数
    输出:
        - should_dispatch: bool (是否必须派发子代理)
        - recommended_role: str (标准预设角色或 'adhoc')
        - model_tier: str ("flash", "flash_lite", "pro", "inherit")
        - workspace_mode: str ("inherit", "branch", "share")
        - enable_write_tools: bool
        - rationale: str (推导理由)
        - quota_guard_active: bool
        - flagship_escalated: bool (是否因高难特征或失败重试自动升舱至 Gemini 4 inherit)
    """
    text = task_prompt.lower()
    needs_flagship, routing_reason = is_high_complexity_requiring_flagship(
        task_prompt, retry_count=retry_count, is_high_risk=is_high_risk
    )

    # 1. 反向阻断名单: 纯交流、概念解释、方案对齐、单步状态查询 -> 主线程直出
    if any(k in text for k in ["解释", "什么是", "怎么看", "你好", "确认", "status", "状态", "对齐方案", "explain", "why"]):
        if context_files_count < 3 and not any(k in text for k in ["批量", "扫描全盘", "大重构", "扫全量"]):
            return {
                "should_dispatch": False,
                "recommended_role": "main",
                "model_tier": "pro",
                "workspace_mode": "inherit",
                "enable_write_tools": True,
                "rationale": "LIGHTWEIGHT_INTERACTION (概念沟通/方案确认/单步探查，主线程秒级直出)",
                "quota_guard_active": bool(quota_guard),
                "flagship_escalated": False
            }

    # 2. 突发临时数据/工件处理工序 -> 即兴子代理 (如批量提取、清洗、转换、对撞等)
    if any(k in text for k in ["提取", "清洗", "转换", "对撞", "比较", "解析表格", "处理表格", "整理数据"]):
        return {
            "should_dispatch": True,
            "recommended_role": "adhoc",
            "model_tier": "flash",
            "workspace_mode": "inherit",
            "enable_write_tools": not any(k in text for k in ["只读", "仅比对", "不要修改"]),
            "rationale": "AD_HOC_EPHEMERAL (突发临时重工，动态推导即兴子代理)",
            "quota_guard_active": bool(quota_guard),
            "flagship_escalated": False
        }

    # 3. 维度一：高噪爆炸半径 (Context Blast Radius) - 跨多文件扫描、日志遍历、网页调研
    is_high_noise = (
        context_files_count >= 3
        or any(k in text for k in ["扫描", "检索", "调研", "查看日志", "查阅多篇", "全网搜索", "爬取", "scan", "crawl", "log"])
    )
    if is_high_noise and not any(k in text for k in ["编写代码", "实现接口", "写正文", "重构"]):
        return {
            "should_dispatch": True,
            "recommended_role": "github-and-code-researcher",
            "model_tier": "flash",
            "workspace_mode": "inherit",
            "enable_write_tools": False,
            "rationale": "CONTEXT_BLAST_RADIUS (高噪只读任务，强制 Flash 子代理物理只读隔离)",
            "quota_guard_active": bool(quota_guard),
            "flagship_escalated": False
        }

    # 4. 维度三：审作分离与客观质检 (Audit Separation)
    if any(k in text for k in ["验收", "测试", "回归", "审计", "质检", "verify", "audit", "qa", "smoke"]):
        return {
            "should_dispatch": True,
            "recommended_role": "qa-and-security-auditor",
            "model_tier": "flash",
            "workspace_mode": "inherit",
            "enable_write_tools": True,
            "rationale": "AUDIT_SEPARATION (审作分离硬门禁，独立子代理首行硬输出断言)",
            "quota_guard_active": bool(quota_guard),
            "flagship_escalated": False
        }

    # 5. 维度二：试错循环 / 重工写盘 / 高难算法攻坚 (Heavy Coding / Refactoring / Flagship Escalation)
    if needs_flagship or any(k in text for k in ["写代码", "重构", "实现接口", "批量生成", "脚手架", "写正文", "refactor", "scaffold", "implement"]):
        if is_high_risk:
            ws_mode = "branch"
        elif any(k in text for k in ["大重构", "底层重写", "大型重构", "worktree", "share", "跨模块重构"]):
            ws_mode = "share"
        else:
            ws_mode = "inherit"

        if not quota_guard or needs_flagship:
            tier = "inherit"
        else:
            tier = "pro"
        return {
            "should_dispatch": True,
            "recommended_role": "fullstack-coder",
            "model_tier": tier,
            "workspace_mode": ws_mode,
            "enable_write_tools": True,
            "rationale": f"OUTPUT_ISOLATION (独立工件落盘，工作区模式: {ws_mode} | {routing_reason})",
            "quota_guard_active": bool(quota_guard),
            "flagship_escalated": needs_flagship
        }

    # 6. 多文件突发任务兜底
    if context_files_count >= 2:
        return {
            "should_dispatch": True,
            "recommended_role": "adhoc",
            "model_tier": "flash",
            "workspace_mode": "inherit",
            "enable_write_tools": False,
            "rationale": "AD_HOC_EPHEMERAL (多文件突发任务，动态推导即兴子代理)",
            "quota_guard_active": bool(quota_guard),
            "flagship_escalated": False
        }


    # 默认轻量主线程直出
    return {
        "should_dispatch": False,
        "recommended_role": "main",
        "model_tier": "fast_direct",
        "workspace_mode": "inherit",
        "enable_write_tools": True,
        "rationale": "DEFAULT_FAST_DIRECT (轻量任务单兵直跑，消除握手开销)",
        "quota_guard_active": bool(quota_guard),
        "flagship_escalated": False
    }


# 别名兼容
evaluate_subagent_dispatch = classify_and_dispatch_gate


def derive_adhoc_subagent(
    task_prompt: str,
    intent_slug: str = "",
    is_read_only: bool = True,
    needs_branch_workspace: bool = False,
    model_tier: str = "flash",
    workspace_mode: str = "inherit",
    workspace: Optional[str] = None
) -> Dict[str, Any]:
    """
    即兴子代理 (Ad-hoc Ephemeral Subagent) 动态推导器
    生成符合反重力原生客户端标准的 define_subagent 参数与 invoke_subagent 载荷
    """
    import re
    if not intent_slug:
        raw_words = re.findall(r"[a-zA-Z0-9]+", task_prompt.lower())
        slug_part = "-".join(raw_words[:3]) if raw_words else "task"
        intent_slug = f"adhoc-{slug_part}"
    else:
        intent_slug = re.sub(r"[^a-zA-Z0-9_.-]", "-", intent_slug.lower()).strip("-")
        if not intent_slug.startswith("adhoc-"):
            intent_slug = f"adhoc-{intent_slug}"

    system_prompt = (
        f"你是一名专职处理本次临时任务的即兴特工 [{intent_slug}]。\n"
        "执行原则：\n"
        "1. 严格针对指定任务闭环处理，中间过程与日志在沙箱内消化，严禁向外溢出；\n"
        "2. 生成的长篇内容或代码必须直接在目标文件落盘；\n"
        "3. 任务完成后，回传给主会话的消息严禁超过 300 汉字，仅汇报关键结论或结构化摘要。"
    )

    if workspace:
        ws_mode = validate_workspace_mode(workspace)
    elif needs_branch_workspace:
        ws_mode = "branch"
    else:
        ws_mode = validate_workspace_mode(workspace_mode)

    define_payload = {
        "name": intent_slug,
        "description": f"[即兴特工: {intent_slug}] 专用于临时突发任务处理，即用即弃。",
        "system_prompt": system_prompt,
        "enable_write_tools": not is_read_only,
        "enable_mcp_tools": True,
        "enable_subagent_tools": False  # 坚决封禁递归 Fork 炸弹
    }

    invoke_payload = {
        "TypeName": intent_slug,
        "Role": f"即兴特工 ({intent_slug})",
        "Prompt": task_prompt,
        "Model": model_tier,
        "Workspace": ws_mode
    }

    return {
        "name": intent_slug,
        "define_payload": define_payload,
        "invoke_payload": invoke_payload,
        "model_tier": model_tier,
        "workspace_mode": ws_mode,
        "is_read_only": is_read_only
    }

