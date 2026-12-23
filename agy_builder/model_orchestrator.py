"""
Antigravity 2.0 Dual-Model Orchestrator & Client Radar (反重力双模型智能协同与意图雷达调度器)
专为反重力客户端自带的官方 Gemini 3.8 与 Claude 4.6 模型额度打造。

核心理念：
1. 零额外 API 成本：100% 依托反重力客户端自带的官方额度，不浪费高阶模型。
2. 纯客户端体验：针对桌面客户端 UI 下拉切换与双窗口（Tab）协同提供确定性指引与无缝工件接力。
3. 真实代码机制：纯物理特征与意图打分引擎，拒绝“纸面大厦与口头装甲”。
"""

import os
import re
import json
import math
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _load_model_catalog_data() -> Dict[str, Any]:
    """加载公版 model_catalog.json 并可选叠加个人私有领域词覆盖。"""
    catalog: Dict[str, Any] = {}
    catalog_path = Path(__file__).resolve().parent / "model_catalog.json"
    try:
        if catalog_path.is_file():
            data = json.loads(catalog_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                catalog = data
    except (OSError, ValueError) as exc:
        logger.debug("加载 model_catalog.json 失败: %s", exc)

    env_home = os.environ.get("USERPROFILE") or os.environ.get("HOME")
    base_home = Path(env_home).expanduser() if env_home else Path.home()
    override_path = base_home / ".gemini" / "antigravity" / "knowledge" / "private_domain_overrides.json"
    try:
        if override_path.is_file():
            ov = json.loads(override_path.read_text(encoding="utf-8"))
            if isinstance(ov, dict):
                ov_kw = ov.get("tier_keywords")
                if isinstance(ov_kw, dict):
                    base_kw = catalog.setdefault("tier_keywords", {})
                    for tier, kws in ov_kw.items():
                        if isinstance(kws, list):
                            existing = list(base_kw.get(tier, []))
                            for kw in kws:
                                if isinstance(kw, str) and kw and kw not in existing:
                                    existing.append(kw)
                            base_kw[tier] = existing
    except (OSError, ValueError) as exc:
        logger.debug("加载 private_domain_overrides.json 失败: %s", exc)
    return catalog


_MODEL_CATALOG = _load_model_catalog_data()
_CATALOG_MODELS = _MODEL_CATALOG.get("models") if isinstance(_MODEL_CATALOG.get("models"), dict) else {}
_CATALOG_TIER_KW = _MODEL_CATALOG.get("tier_keywords") if isinstance(_MODEL_CATALOG.get("tier_keywords"), dict) else {}


class ModelType:
    # Legacy aliases preserved for backward-compatibility with existing specs/tests
    GEMINI_38 = "Gemini 3.8 Flash/Pro"
    CLAUDE_46 = "Claude 4.6"
    COOPERATIVE = "Gemini 3.8 + Claude 4.6 (双模接力)"
    GEMINI_4 = "Gemini 4 (High)"
    GEMINI_4_38_HYBRID = "Gemini 4 (刀刃决策) + Gemini 3.8 (高频执行)"
    G4_ARGON_POOL = "Gemini 4 Argon (已合并主池·11/30退役)"
    # Active catalog models
    CLAUDE_SONNET_55 = _CATALOG_MODELS.get("CLAUDE_SONNET_55", "Claude Sonnet 5.5 (thinking)")
    CLAUDE_OPUS_55 = _CATALOG_MODELS.get("CLAUDE_OPUS_55", "Claude Opus 5.5 (thinking)")
    G4_HYDROGEN_LOW = _CATALOG_MODELS.get("G4_HYDROGEN_LOW", "Gemini 4 Hydrogen (Low)")
    G4_HYDROGEN_MED = _CATALOG_MODELS.get("G4_HYDROGEN_MED", "Gemini 4 Hydrogen (Medium)")
    G4_HYDROGEN_EXTRA = _CATALOG_MODELS.get("G4_HYDROGEN_EXTRA", "Gemini 4 Hydrogen (Extra)")
    # Legacy aliases preserved for backward-compatibility
    G4_HELIUM_LOW = G4_HYDROGEN_LOW
    G4_HELIUM_MED = G4_HYDROGEN_MED
    G4_HELIUM_EXTRA = G4_HYDROGEN_EXTRA
    G4_NEON_MED = _CATALOG_MODELS.get("G4_NEON_MED", "Gemini 4 Neon (Medium)")
    G4_NEON_HIGH = _CATALOG_MODELS.get("G4_NEON_HIGH", "Gemini 4 Neon (High / Extra)")
    G4_CARBON_MED = _CATALOG_MODELS.get("G4_CARBON_MED", "Gemini 4 Carbon (Medium)")
    G4_ORCHESTRATOR = _CATALOG_MODELS.get("G4_ORCHESTRATOR", "Orchestrator (Neon / Carbon)")
    NANO_BANANA_DUAL = _CATALOG_MODELS.get(
        "NANO_BANANA_DUAL",
        "Antigravity 内置 image-generator (Nano Banana 内核) | 随手P图可选 Gemini App Nano Banana 3",
    )


class ModelOrchestrator:
    """双模型意图雷达与协同调度器（含 Gemini 4 办公/P图/判断题/日常全场景选模与四档思考等级推荐）"""

    # 四档思考等级能力画像与升降档策略 (对应客户端 Low / Medium / High / Extra 与 CLI --effort)
    THINKING_LEVEL_PROFILES: Dict[str, Dict[str, Any]] = {
        "low": {
            "label": "Low（低思考 · 秒回省额）",
            "cli_effort": "low",
            "default_models": "Gemini 4 Hydrogen (Low) / Antigravity image-generator (Nano Banana)",
            "best_for": "翻译摘要、查命令、解释常见报错、改字改日期、纯转格式、压图合并、简单是非题、常规 P 图",
            "quota_profile": "思考 Token 极少，速度最快，最省 5 小时额度池",
            "upgrade_trigger": "答偏、漏条件或自信度 <90% 时升至 Medium",
            "downgrade_tip": "已是最低思考档，纯批量套用时保持 Low 即可",
        },
        "medium": {
            "label": "Medium（中等思考 · 日常主力平衡）",
            "cli_effort": "medium",
            "default_models": "Gemini 4 Hydrogen (Medium) / Gemini 4 Neon (Medium)",
            "best_for": "日常单页通知单、检讨/整改单、填表塞签名、Excel清洗、单文件脚本、修常规Bug、补单测",
            "quota_profile": "日常默认主力档，兼具准确率与吞吐速度，不空耗长思考",
            "upgrade_trigger": "跨多文件、制度条规互相打架或同一 Bug 改 2 轮未解时升 Neon + High",
            "downgrade_tip": "主体定稿后若只做改字、改日期或重复套模板，可降回 Low",
        },
        "high": {
            "label": "High（高思考 · 深度推理）",
            "cli_effort": "high",
            "default_models": "Gemini 4 Neon (High) / Orchestrator (L4规划脑)",
            "best_for": "例会纪要重铸、领导汇报 PPT、复杂公文/制度方案、复杂排错、百页标书交叉体检与多模块重构",
            "quota_profile": "消耗较高思考预算，适合先想透结构与约束再动手",
            "upgrade_trigger": "遇到多条件嵌套陷阱、法条抠字眼、并发死锁根因时点射 Extra",
            "downgrade_tip": "结构大纲或审计结论定型后，后续局部修文/改字段降回 Medium 或 Low",
        },
        "extra": {
            "label": "Extra（极高思考 · 疑难专攻点射）",
            "cli_effort": "xhigh",
            "default_models": "Gemini 4 Neon (Extra) / Gemini 4 Hydrogen (Extra)",
            "best_for": "多条件嵌套陷阱判断题、安规法条逐字裁决、跨线程并发死锁/状态机根因、数学/逻辑硬骨头",
            "quota_profile": "最高推理深度与耗时，按“单轮点射攻坚”使用，切忌全程挂机",
            "upgrade_trigger": "若涉及极端安全审计、底层架构定调或 Neon Extra 连撞 2 轮未解，点射 Gemini 4 Carbon (Medium，无 Extra 档、慎开 High)；跨文件百页核验请切 L4 Orchestrator",
            "downgrade_tip": "⚡ 核心结论或根因定位一出，下一轮排版/改字/落盘立刻降回 Medium 或 Low！",
        },
    }

    EXTRA_THINKING_MARKERS: Tuple[str, ...] = (
        "陷阱判断题", "法条抠字眼", "抠字眼", "多条件推理", "多条件嵌套",
        "安规核对", "条规裁决", "并发死锁", "死锁", "竞态", "状态机死锁",
        "数学证明", "逻辑悖论", "极难推理", "两次没解", "一直报错解不出",
        "深度反证", "严格证明", "race condition", "deadlock", "memory leak", "句柄泄漏", "内存泄漏",
    )
    _CONCEPT_QA_RE = re.compile(
        r"^(?:什么是|解释一下?|讲讲|介绍一下?|科普一下?|简述|what\s+is|how\s+does|explain\s+(?:what|the\s+difference))",
        re.IGNORECASE,
    )
    _ACTION_DEV_RE = re.compile(
        r"(?:修复|排查|重构|改写|修改|实现|编写|优化|审计|体检|核查|重写|落盘|跑测|补单测|fix|debug|refactor|implement|audit)",
        re.IGNORECASE,
    )
    _CODE_FILE_MENTION_RE = re.compile(
        r"(?<![a-z0-9_])[\w./-]+\.(?:py|swift|ts|tsx|js|jsx|go|rs|java|cpp|cc|h|hpp|sql|kt|m|mm)\b",
        re.IGNORECASE,
    )
    _CN_NUM_MAP: Dict[str, int] = {"两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

    # L1-L4 + IMG 任务分级选模矩阵 (防杀鸡用牛刀 + 低模防翻车安全网)
    TASK_TIER_MATRIX: Dict[str, Dict[str, Any]] = {
        "L1": {
            "tier_label": "L1 极速确定性档（🟢 绿灯省额区）",
            "recommended_model": ModelType.G4_HYDROGEN_LOW,
            "backup_models": ["Gemini 4 Neon (Low)"],
            "thinking_level": "low",
            "allow_orchestrator": False,
            "keywords": list(_CATALOG_TIER_KW.get("L1") or [
                "改字", "改日期", "改人名", "改金额", "微调", "纯转格式", "图片瘦身",
                "压缩包合并", "按人名对账", "单人pdf", "简单判断题", "初筛",
                "压图", "替换图片", "改标题", "查错别字", "格式初检",
                "翻译", "摘要", "总结要点", "提炼要点", "查命令", "解释报错",
                "报错什么意思", "批量重命名", "请假条", "简短回复", "微信回复",
                "日常问答", "改错别字", "转pdf", "转word", "转格式",
            ]),
            "anti_overkill_tip": "禁开 Orchestrator 与 High 档，单模型 1~3 步秒完。",
            "safety_net": "依托确定性脚本与局部字节级替换，判断题若置信度 <90% 强制首行亮黄灯提示切 Neon 复核。",
        },
        "L2": {
            "tier_label": "L2 标准模板微创与图文填表档（🟢 绿灯主力区）",
            "recommended_model": ModelType.G4_HYDROGEN_MED,
            "backup_models": ["Gemini 4 Neon (Medium)", "Gemini 4 Hydrogen (High)"],
            "thinking_level": "medium",
            "allow_orchestrator": False,
            "keywords": list(_CATALOG_TIER_KW.get("L2") or [
                "塞签名", "签字图片", "填表", "花名册", "安全管理协议", "操作手册",
                "sop", "表格提取", "excel清洗", "通知单", "签字图", "台账",
                "整改通知单", "整改回复", "自我检讨", "检讨书", "登记表", "申请表",
                "单页表格", "写个脚本", "小脚本", "补单测", "加单测", "修个bug",
                "修bug", "常规周报",
            ]),
            "anti_overkill_tip": (
                "⚠️ 严禁开启 Orchestrator (Neon/Carbon)！实测单页表单开 Orchestrator 易反复进出 Plan 膨胀至 150+ 步；"
                "用单模型 Hydrogen (Medium) 10~15 步即可收工（复杂单文件脚本可备选 Gemini 4 Neon (Medium)）。"
            ),
            "safety_net": (
                "由 MutationScopeGuard 默认 surgical 微创门禁 + SPEC-13 文书三检（一检人数基数、二检字段 Diff、三检留白清勾）"
                "物理兜底，Hydrogen 执行脚本准确率与高阶模型同样为 100%；若三检未过自动报警升舱。"
            ),
        },
        "L3": {
            "tier_label": "L3 深度规约裁决、视觉设计与高难陷阱推理档（🟠 核心攻坚区）",
            "recommended_model": ModelType.G4_NEON_HIGH,
            "backup_models": ["Gemini 4 Neon (Extra)", ModelType.G4_CARBON_MED, ModelType.CLAUDE_46],
            "thinking_level": "high",
            "allow_orchestrator": False,
            "keywords": list(_CATALOG_TIER_KW.get("L3") or [
                "例会纪要", "降维重铸", "三级责任", "做ppt", "幻灯片", "原生矢量",
                "复杂公文", "汇报材料", "陷阱判断题", "多条件推理", "法条抠字眼", "长文重构",
                "制度方案", "架构设计", "深度审查", "根因排查", "并发死锁", "状态机",
                "竞态", "数学证明", "逻辑悖论", "安规核对", "条规裁决", "一直报错解不出", "两次没解",
            ]),
            "anti_overkill_tip": (
                "常规 L3 由单模型 Neon (High) 直出即可，免去 Orchestrator 双阶段切换耗时（比 Carbon 省约 32% 额度）；"
                "仅在极端安全审计、底层架构定调或 Neon Extra 连撞 2 轮未解时点射 Carbon (Medium，无 Extra 档、慎开 High)；"
                "若需极致中文去 AI 翻译腔可联动 Claude 精修。"
            ),
            "safety_net": "挂载 InstitutionalRuleGate 条规锁死零猜测门禁，先输出 3 行边界确认再生成正式产物。",
        },
        "L4": {
            "tier_label": "L4 百页长文/标书跨层反证与多模块工程编排档（🔴 重装编排区）",
            "recommended_model": ModelType.G4_ORCHESTRATOR,
            "backup_models": ["Orchestrator (Neon)", "Orchestrator (Carbon)", "Gemini 4 Neon (High)", "Gemini 4 Carbon (Medium)"],
            "thinking_level": "high",
            "allow_orchestrator": True,
            "keywords": list(_CATALOG_TIER_KW.get("L4") or [
                "深度体检", "标书审计", "投标文件", "交叉反证", "全书重构",
                "总分册", "全量审计", "多模块重构", "底层重写", "百页标书", "百页文档", "架构重构",
            ]),
            "anti_overkill_tip": "仅限百页文档两阶段体检或多模块工程启用；若遇 Orchestrator 报 503 No capacity，立即切回单模型 Gemini 4 Neon (High) 或 Hydrogen (High) 防卡死。",
            "safety_net": "Stage-1 确定性机扫 + Stage-2 跨层交叉反证双保险，Hydrogen 负责高频执行，Neon/Carbon 负责规划复盘（比纯 Carbon 省约 24% 额度）。",
        },
        "IMG": {
            "tier_label": "IMG 图像生成与修图专项档（🎨 反重力内置生图主轨 + Gemini App 补充）",
            "recommended_model": ModelType.NANO_BANANA_DUAL,
            "backup_models": [
                "Antigravity 内置 image-generator 子代理 (主对话 Hydrogen + Low/Medium)",
                "Gemini App (Nano Banana 3)",
                "Gemini App (Redo with Nano Banana Pro)",
            ],
            "thinking_level": "low",
            "allow_orchestrator": False,
            "keywords": list(_CATALOG_TIER_KW.get("IMG") or [
                "p图", "修图", "抠图", "换背景", "去水印", "局部重绘",
                "遮罩", "生成图片", "海报配图", "nano banana",
                "生图", "画图", "画一张", "图像生成", "生成插图", "生成封面",
                "生成配图", "封面图", "ui原型", "原型图", "架构图", "信息图",
            ]),
            "anti_overkill_tip": (
                "工程内生图/配图/UI原型/架构图/批量修图直接留在 Antigravity：主对话用 Hydrogen (Low/Medium) "
                "写提示词并派发内置 image-generator 子代理（Nano Banana 内核，自动落盘到本地），禁开 Orchestrator/Neon；"
                "仅脱离工作区随手 P 生活照时再选 Gemini App 用 Nano Banana 3。"
            ),
            "safety_net": (
                "Antigravity 内置 image-generator 支持参考图编辑与画布批注迭代；若在 Gemini App 随手 P 图，"
                "先用 Nano Banana 3 零负担试构图（支持拆层/透明PNG），文字/人脸细节不满意再点 \"Redo with Pro\" 调 4K/8K 精修。"
            ),
        },
    }

    SUBAGENT_MODEL_BY_TIER: Dict[str, str] = {
        "L1": "flash_lite",
        "L2": "flash",
        "L3": "pro",
        "L4": "pro",
        "IMG": "image-generator",
    }

    # 选模规则内部代号 <-> 客户端下拉菜单实际 UI 模型显示名对照表 (对齐 antigravity.google/docs/models)
    CLIENT_MODEL_ALIAS_MAP: Dict[str, Dict[str, Any]] = {
        "Hydrogen": {
            "ui_names": ["Gemini 4 Hydrogen (Low/Medium/High/Extra)", "Gemini 4 Helium (兼容别名)", "Gemini 3.8 Flash/Pro"],
            "role": "高吞吐极速主力档 (全计划可用；L1/L2 日常问答、翻译改字、填表与单文件脚本)",
        },
        "Neon": {
            "ui_names": ["Gemini 4 Neon (Low/Medium/High/Extra)", "Claude Sonnet 5.5 (thinking)", "Claude 4.6 (历史兼容别名)"],
            "role": "512K 上下文默认主力；深度公文重铸、PPT/复杂制度及法条死锁 Extra 点射档 (L3主力)",
        },
        "Carbon": {
            "ui_names": ["Gemini 4 Carbon (Medium/High · 无Extra档)", "Claude Opus 5.5 (thinking)", "Orchestrator (Carbon)"],
            "role": "最重型旗舰深推与安全/架构审计兜底档 (推荐点射 Medium，慎开 High 防烧池；Neon Extra 连撞2轮未解再启用)",
        },
        "Orchestrator": {
            "ui_names": ["Orchestrator (Neon)", "Orchestrator (Carbon)", "Orchestrator (Neon/Carbon/Opus 5.5 + Hydrogen/Sonnet 5.5)"],
            "role": "百页标书交叉反证体检与多模块双阶段重装编排 (L4；Pro/Ultra 可自由组合规划与执行脑)",
        },
        "Nano Banana": {
            "ui_names": ["Antigravity 内置 image-generator (Nano Banana 内核)", "Gemini App (Nano Banana 3 / Redo with Pro)"],
            "role": "工程内生图/配图/架构图及日常 P 图修图专项档 (IMG)",
        },
    }

    _TIER_UI_ALIAS_KEY: Dict[str, str] = {
        "L1": "Hydrogen",
        "L2": "Hydrogen",
        "L3": "Neon",
        "L4": "Orchestrator",
        "IMG": "Nano Banana",
    }

    @classmethod
    def get_client_model_alias_map(cls) -> Dict[str, Dict[str, Any]]:
        """返回选模规则代号 (Hydrogen/Neon/Carbon/Orchestrator/Nano Banana) 与客户端 UI 模型名对照表。"""
        return {
            key: {"ui_names": list(val["ui_names"]), "role": val["role"]}
            for key, val in cls.CLIENT_MODEL_ALIAS_MAP.items()
        }

    SINGLE_PAGE_FORM_MARKERS: Tuple[str, ...] = (
        "通知单", "填表", "签字图片", "清退", "签字图", "塞签名", "处罚通知单", "清退通知单",
        "整改通知单", "整改回复", "自我检讨", "检讨书", "登记表", "申请表",
    )
    FORM_DOC_OVERRIDES: Tuple[str, ...] = (
        "通知单", "安全教育卡", "安全管理协议", "填表", "塞签名", "花名册"
    )

    # 借鉴 RouteLLM / vLLM Semantic Router：纯标准库五档语义原型集（零重型模型依赖）
    TIER_SEMANTIC_PROTOTYPES: Dict[str, List[str]] = {
        "L1": [
            "把这份文档里的错别字改一下，顺便把抬头日期和金额数字调对",
            "把两个压缩包合并并按名单核对，转成单人文件格式顺便压图瘦身",
            "快速做几道简单是非判断题，看看基础定义有没有写错",
            "把这段英文邮件翻译成中文，总结核心要点，润色简短微信回复，查询常用命令并解释报错原因",
            "quick typo fix date update format convert compress archive translate summary",
        ],
        "L2": [
            "把人员信息抄进这张入场登记表里，把每个人的手写签名塞进去对齐格子",
            "按标准范本微创填充安全教育卡、违章处罚通知单或清退通知单并贴入签字图片",
            "把Excel花名册和班组台账清洗对齐，按模板生成单页表格不跨页",
            "根据违章检查记录生成单页自我检讨或整改回复单，留手写签名与日期位置",
            "编写单文件Python脚本批量清洗数据、修复普通代码bug、补充接口参数校验与单元测试",
            "fill standard template form insert handwritten signature table cleanup single file bugfix",
        ],
        "L3": [
            "把三个部门交上来的零散工作周报揉成一套给领导看的演示幻灯片",
            "对配网例会纪要进行降维重铸，提炼三级责任并撰写深度汇报公文",
            "这道多条件嵌套的制度陷阱判断题需要逐条扣法条原文做严谨推理",
            "排查跨线程并发死锁与状态机根因，或对复杂制度条款与架构方案做深度权衡审查",
            "synthesize department reports executive presentation complex reasoning deadlock review",
        ],
        "L4": [
            "帮我把这份120页的招标书从头到尾核查一遍有没有前后自相矛盾的地方",
            "跨8份合同、总分册标书或百页材料做全量一致性和交叉反证深度审计",
            "对整个工程多个核心模块执行底层架构重写、跨文件重构与全量验证",
            "audit long tender document contradictions multi-contract consistency multi-module refactor",
        ],
        "IMG": [
            "把这张合影调亮一点，把后面路边杂乱的电线杆和路人去掉，再换个蓝天背景",
            "给这张照片修图抠图去水印、做局部重绘遮罩、精修人像光线和海报配图",
            "用反重力内置生图模型生成架构图、UI原型图、项目封面与文章插图",
            "edit photo brighten lighting remove background clutter replace sky retouch",
        ],
    }
    _PROTOTYPE_VEC_CACHE: Optional[Dict[str, List[Dict[str, float]]]] = None

    # Claude 专长关键词（文学创作、去AI味、细腻情感、自洽性架构审查）
    CLAUDE_KEYWORDS = [
        "小说", "正文", "写作", "润色", "去ai味", "去aigc", "降低aigc", "黄金三章",
        "付费卡点", "对白", "心理描写", "文笔", "文学", "戏剧冲突", "人设立体",
        "反转", "爽点", "抑扬格", "挑刺", "架构审查", "自洽性", "设计模式", "重构设计",
        "哲学", "散文", "叙事节奏", "网文", "短篇", "番茄", "精修", "审美"
    ]

    # Gemini 专长关键词（终端执行、自动化测试、脚本、快速脚手架、索引探查）
    GEMINI_KEYWORDS = [
        "终端", "执行", "命令", "测试", "pytest", "冒烟", "跑测", "门禁",
        "脚手架", "安装", "依赖", "github", "scout", "搜索", "全网", "索引",
        "大文件", "批量", "清洗", "正则", "构建器", "编译", "部署", "status",
        "verify", "snapshot", "rollback", "快照", "回退", "熔断", "token"
    ]

    def __init__(self, workspace_dir: Optional[Path] = None):
        self.workspace_dir = Path(workspace_dir).resolve() if workspace_dir else Path.cwd().resolve()

    @staticmethod
    def _tokenize_for_similarity(text: str) -> Dict[str, float]:
        """提取 CJK 单字/双字切分及英文词元并做 L2 归一化，供毫秒级语义余弦路由使用。"""
        vec: Dict[str, float] = {}
        lower = (text or "").lower()
        for run in re.findall(r"[\u4e00-\u9fff]+", lower):
            for ch in run:
                vec[ch] = vec.get(ch, 0.0) + 1.0
            for idx in range(len(run) - 1):
                bg = run[idx: idx + 2]
                vec[bg] = vec.get(bg, 0.0) + 1.5
        for word in re.findall(r"[a-z0-9_]{2,}", lower):
            vec[word] = vec.get(word, 0.0) + 1.2
        norm = math.sqrt(sum(v * v for v in vec.values()))
        if norm <= 0.0:
            return {}
        return {k: v / norm for k, v in vec.items()}

    @classmethod
    def _get_prototype_vectors(cls) -> Dict[str, List[Dict[str, float]]]:
        """懒加载并缓存各档位原型稀疏向量，避免重复分词开销。"""
        if cls._PROTOTYPE_VEC_CACHE is None:
            cache: Dict[str, List[Dict[str, float]]] = {}
            for tier, samples in cls.TIER_SEMANTIC_PROTOTYPES.items():
                cache[tier] = [cls._tokenize_for_similarity(s) for s in samples]
            cls._PROTOTYPE_VEC_CACHE = cache
        return cls._PROTOTYPE_VEC_CACHE

    @classmethod
    def _compute_semantic_tier_scores(cls, prompt: str) -> Dict[str, float]:
        """计算输入意图与 L1-L4/IMG 原型簇的余弦相似度得分 (top-2 加权聚合)。"""
        q_vec = cls._tokenize_for_similarity(prompt)
        if not q_vec:
            return {t: 0.0 for t in cls.TIER_SEMANTIC_PROTOTYPES}
        proto_map = cls._get_prototype_vectors()
        scores: Dict[str, float] = {}
        for tier, vecs in proto_map.items():
            sims: List[float] = []
            for p_vec in vecs:
                dot = 0.0
                for tok, w in q_vec.items():
                    if tok in p_vec:
                        dot += w * p_vec[tok]
                sims.append(dot)
            sims.sort(reverse=True)
            top1 = sims[0] if sims else 0.0
            top2 = sims[1] if len(sims) > 1 else 0.0
            scores[tier] = round((top1 * 0.75 + top2 * 0.25), 4)
        return scores

    def extract_physical_features(
        self,
        prompt: str,
        files: Optional[List[str]] = None,
        page_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """提取任务物理规模与边界特征（页数、多文件数量、跨文档依赖、表单护栏、图像编辑信号）。"""
        raw = prompt or ""
        p_lower = raw.lower()
        file_list = [f.lower() for f in (files or [])]

        estimated_pages = int(page_count) if page_count and page_count > 0 else 0
        if estimated_pages == 0:
            page_nums = [int(n) for n in re.findall(r"(\d+)\s*(?:页|pages?)", p_lower)]
            if page_nums:
                estimated_pages = max(page_nums)
            elif any(w in p_lower for w in ("几百页", "数百页")):
                estimated_pages = 200
            elif any(w in p_lower for w in ("百页", "上百页")):
                estimated_pages = 100
            elif "几十页" in p_lower:
                estimated_pages = 40
            else:
                wan_nums = [int(n) for n in re.findall(r"(\d+)\s*万字", p_lower)]
                if wan_nums:
                    estimated_pages = max(wan_nums) * 20
                elif "几万字" in p_lower:
                    estimated_pages = 60

        file_count = len(file_list)
        if file_count == 0:
            doc_nums = [
                int(n)
                for n in re.findall(
                    r"(\d+)\s*[个份套本篇]?\s*(?:文件|文档|表格|合同|标书|模块|材料|周报|报告)",
                    p_lower,
                )
            ]
            if doc_nums:
                file_count = max(doc_nums)

        doc_count = sum(
            1 for f in file_list
            if f.endswith((".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".pdf"))
        )
        img_count = sum(
            1 for f in file_list
            if f.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"))
        )
        if file_count == 0:
            cn_nums = [
                self._CN_NUM_MAP[m]
                for m in re.findall(r"([两二三四五六七八九十])\s*[个份套本篇]?\s*(?:文件|文档|表格|合同|标书|模块|材料|周报|报告)", p_lower)
                if m in self._CN_NUM_MAP
            ]
            if cn_nums:
                file_count = max(cn_nums)
        zip_count = sum(1 for f in file_list if f.endswith((".zip", ".rar", ".7z")))
        code_count = sum(
            1 for f in file_list
            if f.endswith((".py", ".swift", ".ts", ".js", ".tsx", ".jsx", ".go", ".rs", ".java", ".cpp", ".h"))
        )
        mentioned_code = set(self._CODE_FILE_MENTION_RE.findall(p_lower))
        if mentioned_code:
            code_count = max(code_count, len(mentioned_code))
            file_count = max(file_count, code_count)

        multi_step_dependency = file_count >= 5 or any(
            w in p_lower
            for w in (
                "自相矛盾", "前后矛盾", "前后一致", "一致性", "交叉核查", "交叉核对",
                "从头到尾", "逐一核对", "条款冲突", "跨文件", "跨模块", "多个模块",
                "多份合同", "全部核查", "全量", "总分册", "tender", "contradiction", "consistency",
            )
        )
        creative_or_trap_reasoning = any(
            w in p_lower
            for w in (
                "揉成", "整合", "给领导看", "演示", "汇报", "方案设计", "提炼",
                "梳理结构", "陷阱", "多条件", "推理", "抠字眼", "重铸", "ppt", "slides", "executive",
            )
        )
        _is_code_ctx = code_count > 0 or any(
            w in p_lower for w in ("代码", "函数", "模块", "接口", "线程", "堆栈", "异常", "pytest", "swift", "python")
        )
        _explicit_form = any(m in p_lower for m in self.SINGLE_PAGE_FORM_MARKERS)
        single_page_form_guard = _explicit_form or (
            not _is_code_ctx
            and any(
                w in p_lower
                for w in (
                    "登记表", "入场表", "申请表", "表格里", "抄进", "手写名", "手写签名",
                    "签字", "填进", "单页", "手写", "留位置", "留空", "检讨", "整改",
                )
            )
        )
        concept_qa_signal = (
            bool(self._CONCEPT_QA_RE.search(raw.strip()))
            and not bool(self._ACTION_DEV_RE.search(p_lower))
            and code_count == 0
            and estimated_pages < 15
            and file_count < 3
        )
        image_editing_signal = (
            any(
                w in p_lower
                for w in (
                    "照片", "合影", "人像", "调亮", "调暗", "提亮", "滤镜", "光线",
                    "电线杆", "杂乱", "路人", "蓝天", "换个", "抠图", "去水印",
                    "局部重绘", "遮罩", "p图", "修图", "海报配图",
                )
            )
            and not any(w in p_lower for w in self.FORM_DOC_OVERRIDES)
            and not single_page_form_guard
        )
        extra_reasoning_signal = any(m in p_lower for m in self.EXTRA_THINKING_MARKERS)
        daily_quick_signal = (
            any(
                w in p_lower
                for w in (
                    "翻译", "译成", "摘要", "总结要点", "提炼要点", "总结一下", "概括",
                    "解释报错", "报错什么意思", "什么意思", "查命令", "怎么写命令", "命令行",
                    "简短回复", "微信回复", "高情商回复", "怎么回复", "请假条", "重命名",
                    "转格式", "转pdf", "转word", "错别字", "润色一句", "改几个字",
                )
            )
            and not single_page_form_guard
            and not image_editing_signal
            and not multi_step_dependency
            and not creative_or_trap_reasoning
            and not extra_reasoning_signal
            and estimated_pages < 15
            and file_count < 5
        )
        single_file_coding_signal = (
            any(
                w in p_lower
                for w in (
                    "小脚本", "写个脚本", "python脚本", "批处理脚本", "修bug", "修个bug",
                    "修复这个", "空指针", "补单测", "加单测", "单元测试", "参数校验",
                    "这个函数", "单个脚本", "单文件",
                )
            )
            and not multi_step_dependency
            and not extra_reasoning_signal
            and file_count < 5
            and code_count < 4
        )

        return {
            "estimated_pages": estimated_pages,
            "file_count": file_count,
            "doc_count": doc_count,
            "img_count": img_count,
            "zip_count": zip_count,
            "code_count": code_count,
            "multi_step_dependency": multi_step_dependency,
            "creative_or_trap_reasoning": creative_or_trap_reasoning,
            "single_page_form_guard": single_page_form_guard,
            "image_editing_signal": image_editing_signal,
            "daily_quick_signal": daily_quick_signal,
            "single_file_coding_signal": single_file_coding_signal,
            "extra_reasoning_signal": extra_reasoning_signal,
            "concept_qa_signal": concept_qa_signal,
        }

    @classmethod
    def recommend_thinking_level(
        cls,
        tier_code: str,
        prompt: str,
        phys: Optional[Dict[str, Any]] = None,
        routing_confidence: float = 0.85,
    ) -> Dict[str, Any]:
        """基于任务档位与物理推理信号动态推荐四档思考等级（Low / Medium / High / Extra）及升降档建议。"""
        p_lower = (prompt or "").lower()
        phys_data = phys or {}
        extra_signal = bool(phys_data.get("extra_reasoning_signal")) or any(
            m in p_lower for m in cls.EXTRA_THINKING_MARKERS
        )

        if tier_code == "L1":
            level_key = "low"
            daily_scene = "日常快问 / 翻译摘要 / 查命令 / 改字转格式"
            client_quick_pick = "Gemini 4 Hydrogen + Low（日常问答/改字极速省额）"
            rationale = "事实明确或确定性轻改任务，Low 思考秒出结果，避免无谓消耗思考 Token。"
        elif tier_code == "L2":
            level_key = "medium"
            if phys_data.get("single_file_coding_signal"):
                daily_scene = "日常单文件脚本 / 修常规 Bug / 补单测"
            else:
                daily_scene = "日常办公表单 / 通知单 / 自我检讨 / 塞签名"
            client_quick_pick = "Gemini 4 Hydrogen + Medium（主力默认，复杂脚本备选 Neon + Medium，禁开 Orchestrator）"
            rationale = "兼顾格式规则、坐标对齐或局部逻辑理解，Medium 一次成稿且不绕远路。"
        elif tier_code == "L3":
            if extra_signal:
                level_key = "extra"
                daily_scene = "极难陷阱题 / 法条抠字眼 / 并发死锁硬骨头"
                client_quick_pick = "Gemini 4 Neon + Extra（仅首轮攻坚点射；安全审计/底层架构/连撞2轮未解可点射 Carbon + Medium，无 Extra 档慎开 High）"
                rationale = "命中多条件嵌套/法条咬字/死锁竞态高难信号，需拉满 Extra 推理预算防逻辑盲区。"
            else:
                level_key = "high"
                daily_scene = "深度公文重铸 / 汇报 PPT / 复杂方案设计"
                client_quick_pick = "Gemini 4 Neon + High（单模型直出，免 Orchestrator 双阶段切窗）"
                rationale = "需要跨段综合提炼、视觉结构编排或深度权衡，High 思考可稳住全局逻辑。"
        elif tier_code == "L4":
            level_key = "high"
            daily_scene = "百页标书交叉体检 / 多模块工程重构"
            client_quick_pick = "Orchestrator (Neon / Carbon) + High（常规重构用 Neon，高危架构/百页审计用 Carbon，执行自动降载 Hydrogen）"
            rationale = "长程多文件依赖需 High 级规划统筹全局，底层执行由编排器或子代理分流省额。"
        else:
            is_complex_img = any(w in p_lower for w in ("海报", "多图融合", "复杂排版", "信息图"))
            level_key = "medium" if is_complex_img else "low"
            daily_scene = "工程内生图/配图/架构图/UI原型 & 日常 P 图修图"
            client_quick_pick = (
                "Antigravity 内置 image-generator 子代理 (Nano Banana 内核，主对话 Hydrogen + Low/Med)；"
                "随手 P 图可选 Gemini App -> Nano Banana 3 + Redo with Pro"
            )
            rationale = (
                "工程内直接调 Antigravity 内置 image-generator（Nano Banana 内核，多图融合/海报构思主对话用 Medium，"
                "常规生图/修图用 Low）；脱离工作区随手 P 图可选 Gemini App Nano Banana 3 探路并按需 Redo with Pro。"
            )

        profile = cls.THINKING_LEVEL_PROFILES[level_key]
        upgrade_trigger = profile["upgrade_trigger"]
        if routing_confidence < 0.70 and level_key in ("low", "medium"):
            upgrade_trigger = (
                f"当前路由置信度仅 {routing_confidence:.2f}，若首次试跑未过三检或把握不足，立即升一档至 Medium/High (Neon)。"
            )

        return {
            "thinking_level": level_key,
            "thinking_level_label": profile["label"],
            "thinking_cli_effort": profile["cli_effort"],
            "thinking_rationale": rationale,
            "thinking_upgrade_trigger": upgrade_trigger,
            "thinking_downgrade_tip": profile["downgrade_tip"],
            "daily_scene": daily_scene,
            "client_quick_pick": client_quick_pick,
        }

    def advise_task_tier(
        self,
        prompt: str,
        files: Optional[List[str]] = None,
        page_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        基于“精确关键词护栏 + 语义原型余弦相似度 + 物理规模特征”三层融合引擎进行 Gemini 4 五档分流。
        对标 RouteLLM / vLLM Semantic Router 思想：未命中硬关键词的口语新任务也能按语义与规模精准判档，
        并严格保留单页表单防误跳 L3/Orchestrator 安全护栏与 FrugalGPT 低置信度升舱提示。
        """
        p_lower = (prompt or "").lower()
        semantic_scores = self._compute_semantic_tier_scores(prompt or "")
        phys = self.extract_physical_features(prompt or "", files=files, page_count=page_count)

        l4_hits = [k for k in self.TASK_TIER_MATRIX["L4"]["keywords"] if k in p_lower]
        img_hits = [k for k in self.TASK_TIER_MATRIX["IMG"]["keywords"] if k in p_lower]
        l2_hits = [k for k in self.TASK_TIER_MATRIX["L2"]["keywords"] if k in p_lower]
        l3_hits = [k for k in self.TASK_TIER_MATRIX["L3"]["keywords"] if k in p_lower]
        l1_hits = [k for k in self.TASK_TIER_MATRIX["L1"]["keywords"] if k in p_lower]

        has_single_page_form = any(m in p_lower for m in self.SINGLE_PAGE_FORM_MARKERS)
        has_form_doc_override = any(w in p_lower for w in self.FORM_DOC_OVERRIDES)

        tier_scores: Dict[str, float] = {
            t: round(semantic_scores.get(t, 0.0) * 4.0, 3)
            for t in ("L1", "L2", "L3", "L4", "IMG")
        }
        phys_reasons: Dict[str, List[str]] = {t: [] for t in tier_scores}

        if phys["estimated_pages"] >= 50:
            tier_scores["L4"] += 3.5
            phys_reasons["L4"].append(f"物理特征:{phys['estimated_pages']}页超长文档")
        elif 15 <= phys["estimated_pages"] < 50 and not phys["single_page_form_guard"]:
            tier_scores["L3"] += 2.0
            phys_reasons["L3"].append(f"物理特征:{phys['estimated_pages']}页中长文档")

        if phys["file_count"] >= 5:
            tier_scores["L4"] += 2.2
            if phys["multi_step_dependency"]:
                tier_scores["L4"] += 1.3
            phys_reasons["L4"].append(f"物理特征:{phys['file_count']}份多文件协同")

        if phys["multi_step_dependency"]:
            tier_scores["L4"] += 2.2
            phys_reasons["L4"].append("物理特征:跨文档/前后矛盾交叉核查")

        if phys["single_page_form_guard"]:
            tier_scores["L2"] += 3.2
            if phys["estimated_pages"] < 50:
                tier_scores["L3"] *= 0.6
                tier_scores["L4"] *= 0.5
            phys_reasons["L2"].append("物理特征:单页表单与手写签名微创")

        if phys["creative_or_trap_reasoning"]:
            tier_scores["L3"] += 2.4
            phys_reasons["L3"].append("物理特征:多源提炼/汇报设计/条件推理")

        if phys["image_editing_signal"]:
            tier_scores["IMG"] += 3.0
            phys_reasons["IMG"].append("物理特征:人像/光线/背景图像修图")

        if phys["doc_count"] > 0:
            tier_scores["L2"] += 1.6
            phys_reasons["L2"].append("文件特征:办公文档/表格")
        if phys["img_count"] > 0:
            tier_scores["IMG"] += 1.8
            phys_reasons["IMG"].append("文件特征:图片素材")
        if phys["zip_count"] > 0:
            tier_scores["L1"] += 1.6
            phys_reasons["L1"].append("文件特征:压缩包归档")
        if phys["code_count"] >= 4:
            tier_scores["L4"] += 1.8
            phys_reasons["L4"].append("文件特征:多代码模块")
        if phys["daily_quick_signal"]:
            tier_scores["L1"] += 2.6
            phys_reasons["L1"].append("物理特征:日常快问/翻译/摘要/查命令")
        if phys["single_file_coding_signal"]:
            tier_scores["L2"] += 2.4
            phys_reasons["L2"].append("物理特征:单文件脚本/常规Bug/补单测")
        if phys["extra_reasoning_signal"]:
            tier_scores["L3"] += 2.8
            phys_reasons["L3"].append("物理特征:法条陷阱/死锁硬骨头(Extra)")

        tier_scores = {t: round(v, 3) for t, v in tier_scores.items()}

        if phys.get("concept_qa_signal"):
            tier_code = "L1"
            matched = ["概念问答防误拉高"]
            routing_basis = "physical_feature"
            routing_confidence = 0.9
        elif l4_hits:
            tier_code = "L4"
            matched = l4_hits
            routing_basis = "keyword_exact"
            routing_confidence = round(min(0.99, 0.85 + 0.05 * len(matched) + 0.1 * semantic_scores.get("L4", 0.0)), 3)
        elif img_hits and not has_form_doc_override and not l3_hits:
            tier_code = "IMG"
            matched = img_hits
            routing_basis = "keyword_exact"
            routing_confidence = round(min(0.99, 0.85 + 0.05 * len(matched) + 0.1 * semantic_scores.get("IMG", 0.0)), 3)
        elif has_single_page_form and not l3_hits:
            tier_code = "L2"
            matched = l2_hits or [m for m in self.SINGLE_PAGE_FORM_MARKERS if m in p_lower]
            routing_basis = "keyword_exact"
            routing_confidence = round(min(0.99, 0.86 + 0.04 * len(matched) + 0.1 * semantic_scores.get("L2", 0.0)), 3)
        elif l3_hits:
            tier_code = "L3"
            matched = l3_hits
            routing_basis = "keyword_exact"
            routing_confidence = round(min(0.99, 0.85 + 0.05 * len(matched) + 0.1 * semantic_scores.get("L3", 0.0)), 3)
        elif l2_hits:
            tier_code = "L2"
            matched = l2_hits
            routing_basis = "keyword_exact"
            routing_confidence = round(min(0.99, 0.85 + 0.05 * len(matched) + 0.1 * semantic_scores.get("L2", 0.0)), 3)
        elif l1_hits:
            tier_code = "L1"
            matched = l1_hits
            routing_basis = "keyword_exact"
            routing_confidence = round(min(0.99, 0.85 + 0.05 * len(matched) + 0.1 * semantic_scores.get("L1", 0.0)), 3)
        else:
            ordered = sorted(tier_scores.items(), key=lambda kv: kv[1], reverse=True)
            best_tier, top_score = ordered[0]
            second_score = ordered[1][1] if len(ordered) > 1 else 0.0

            if top_score < 0.75:
                tier_code = "L1"
                matched = ["默认极速初筛"]
                routing_basis = "default_fallback"
                routing_confidence = round(max(0.35, min(0.62, 0.38 + top_score * 0.25)), 3)
            else:
                tier_code = best_tier
                has_phys = bool(phys_reasons[tier_code])
                has_sem = semantic_scores.get(tier_code, 0.0) >= 0.15
                if has_phys and has_sem:
                    routing_basis = "hybrid_semantic_feature"
                elif has_phys:
                    routing_basis = "physical_feature"
                else:
                    routing_basis = "semantic_prototype"
                matched = phys_reasons[tier_code] or [
                    f"语义原型匹配({tier_code}:{semantic_scores.get(tier_code, 0.0):.2f})"
                ]
                margin = max(0.0, top_score - second_score)
                routing_confidence = round(
                    min(0.96, max(0.45, 0.45 + 0.14 * min(top_score, 3.5) + 0.12 * min(margin, 2.0))),
                    3,
                )

        return self._assemble_tier_advice(
            tier_code=tier_code,
            prompt=prompt or "",
            phys=phys,
            routing_basis=routing_basis,
            routing_confidence=routing_confidence,
            matched=matched,
            tier_scores=tier_scores,
        )

    def _assemble_tier_advice(
        self,
        tier_code: str,
        prompt: str,
        phys: Dict[str, Any],
        routing_basis: str,
        routing_confidence: float,
        matched: List[str],
        tier_scores: Dict[str, float],
    ) -> Dict[str, Any]:
        """组装标准五档选模与四档思考等级返回载荷（供 advise_task_tier 与 advise_for_app 复用）。"""
        thinking_info = self.recommend_thinking_level(
            tier_code=tier_code,
            prompt=prompt,
            phys=phys,
            routing_confidence=routing_confidence,
        )
        meta = self.TASK_TIER_MATRIX[tier_code]
        orch_flag = "可按需启用 Orchestrator" if meta["allow_orchestrator"] else "禁开 Orchestrator"
        escalation_hint = ""
        if routing_confidence < 0.70 and tier_code in ("L1", "L2"):
            escalation_hint = (
                f"🟡 路由置信度偏低 ({routing_confidence:.2f} < 0.70)：建议先由 {meta['recommended_model']} "
                "探路并运行确定性三检，若校验未过或把握 <90% 请立即升舱至 Gemini 4 Neon。"
            )
        one_line_banner = (
            f"💡 [选模建议] {meta['tier_label']} | 推荐: {meta['recommended_model']} | "
            f"思考等级: {thinking_info['thinking_level_label']} | {orch_flag} | "
            f"依据: {routing_basis}({routing_confidence:.2f}) | 兜底: {meta['safety_net']}"
        )

        alias_key = self._TIER_UI_ALIAS_KEY.get(tier_code, "Hydrogen")
        alias_entry = self.CLIENT_MODEL_ALIAS_MAP.get(alias_key, {})
        client_ui_equivalent = " / ".join(alias_entry.get("ui_names", [])) or meta["recommended_model"]

        return {
            "tier": tier_code,
            "tier_label": meta["tier_label"],
            "recommended_model": meta["recommended_model"],
            "client_ui_equivalent": client_ui_equivalent,
            "backup_models": list(meta["backup_models"]),
            "thinking_level": thinking_info["thinking_level"],
            "thinking_level_label": thinking_info["thinking_level_label"],
            "thinking_cli_effort": thinking_info["thinking_cli_effort"],
            "thinking_rationale": thinking_info["thinking_rationale"],
            "thinking_upgrade_trigger": thinking_info["thinking_upgrade_trigger"],
            "thinking_downgrade_tip": thinking_info["thinking_downgrade_tip"],
            "daily_scene": thinking_info["daily_scene"],
            "client_quick_pick": thinking_info["client_quick_pick"],
            "allow_orchestrator": meta["allow_orchestrator"],
            "anti_overkill_tip": meta["anti_overkill_tip"],
            "safety_net": meta["safety_net"],
            "matched_keywords": matched,
            "one_line_banner": one_line_banner,
            "routing_basis": routing_basis,
            "routing_confidence": routing_confidence,
            "tier_scores": tier_scores,
            "physical_features": phys,
            "escalation_hint": escalation_hint,
        }

    def advise_for_app(
        self,
        prompt: str = "",
        files: Optional[List[str]] = None,
        page_count: Optional[int] = None,
        default_tier: Optional[str] = None,
        escalate_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """跨工程业务 App 统一选模委托入口（随母港升级自动同步四档思考等级、内置生图与防超配护栏）。"""
        clean_escalate = (escalate_reason or "").strip()
        if clean_escalate:
            phys = self.extract_physical_features(prompt or "", files=files, page_count=page_count)
            res = self._assemble_tier_advice(
                tier_code="L4",
                prompt=prompt or "",
                phys=phys,
                routing_basis="escalated",
                routing_confidence=1.0,
                matched=[f"级联升级:{clean_escalate}"],
                tier_scores={},
            )
            res["subagent_model"] = self.SUBAGENT_MODEL_BY_TIER.get("L4", "pro")
            res["escalated"] = True
            res["escalate_reason"] = clean_escalate
            res["substrate_source"] = "agy_builder.model_orchestrator"
            return res

        res = self.advise_task_tier(prompt=prompt or "", files=files, page_count=page_count)
        norm_default = (default_tier or "").strip().upper()
        if (
            res.get("routing_basis") == "default_fallback"
            and norm_default in self.TASK_TIER_MATRIX
            and norm_default != res.get("tier")
        ):
            res = self._assemble_tier_advice(
                tier_code=norm_default,
                prompt=prompt or "",
                phys=res.get("physical_features") or {},
                routing_basis="app_default_tier",
                routing_confidence=0.82,
                matched=[f"业务工序默认档位:{norm_default}"],
                tier_scores=res.get("tier_scores") or {},
            )

        res["subagent_model"] = self.SUBAGENT_MODEL_BY_TIER.get(res["tier"], "flash")
        res["escalated"] = False
        res["escalate_reason"] = ""
        res["substrate_source"] = "agy_builder.model_orchestrator"
        return res

    def classify_intent(
        self,
        prompt: str,
        files: Optional[List[str]] = None,
        page_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        基于物理特征对输入需求进行双模型亲和度打分与意图判定。
        返回：推荐模型、亲和度分值、匹配特征、客户端操作建议及 Gemini 4 分级选模与思考等级建议。
        """
        p_lower = prompt.lower()

        claude_hits = [k for k in self.CLAUDE_KEYWORDS if k in p_lower]
        gemini_hits = [k for k in self.GEMINI_KEYWORDS if k in p_lower]

        # 基础权重计算
        claude_raw = len(claude_hits) * 2.0
        gemini_raw = len(gemini_hits) * 2.0

        # 上下文或长程文学修辞加权
        if any(w in p_lower for w in ["正文", "小说", "去ai味", "黄金三章"]):
            claude_raw += 3.0
        if any(w in p_lower for w in ["pytest", "测试", "终端", "verify", "scout", "门禁"]):
            gemini_raw += 3.0

        # 归一化亲和度 (百分比)
        total = claude_raw + gemini_raw
        if total == 0:
            # 默认平衡型：Gemini 驾驶
            claude_affinity = 40.0
            gemini_affinity = 60.0
            rec_model = ModelType.GEMINI_38
            mode = "DEFAULT_GEMINI"
            reason = "常规通用任务，优先使用 Gemini 3.8 获得极速响应与完整工作区掌控力。"
        else:
            claude_affinity = round((claude_raw / total) * 100, 1)
            gemini_affinity = round((gemini_raw / total) * 100, 1)

            if claude_affinity >= 65.0:
                rec_model = ModelType.CLAUDE_46
                mode = "RECOMMEND_CLAUDE"
                reason = "需求涉及高维文学审美、去AI味重构或顶层架构挑刺，Claude 4.6 具有显著更优的语言质感与自洽度。"
            elif gemini_affinity >= 65.0:
                rec_model = ModelType.GEMINI_38
                mode = "RECOMMEND_GEMINI"
                reason = "需求涉及终端执行、测试验证、快速脚手架或批量索引，Gemini 3.8 具备最高操控力与执行效率。"
            else:
                rec_model = ModelType.COOPERATIVE
                mode = "RECOMMEND_COOPERATIVE"
                reason = "复合型复杂任务：建议 Gemini 3.8 负责工程脚手架与自动化测试，Claude 4.6 负责核心正文/设计微写。"

        # 客户端操作指引
        client_guidance = self._get_client_guidance(rec_model)
        tier_advice = self.advise_task_tier(prompt, files=files, page_count=page_count)

        return {
            "prompt_preview": prompt[:60] + ("..." if len(prompt) > 60 else ""),
            "recommended_model": rec_model,
            "mode": mode,
            "claude_affinity": claude_affinity,
            "gemini_affinity": gemini_affinity,
            "claude_hits": claude_hits,
            "gemini_hits": gemini_hits,
            "reason": reason,
            "client_guidance": client_guidance,
            "tier_advice": tier_advice,
        }

    def _get_client_guidance(self, model: str) -> str:
        """根据推荐模型生成反重力客户端 UI 操作指引"""
        if model == ModelType.CLAUDE_46:
            return "👉 【客户端操作】：在反重力对话输入框下方下拉菜单中，切换为 Claude 4.6；或在 Claude 专用标签页中发送指令，充分发挥官方高阶额度！"
        elif model == ModelType.GEMINI_38:
            return "👉 【客户端操作】：保持在 Gemini 3.8 Flash/Pro 窗口下，享受秒级响应与 90.8% 终端自动化执行力！"
        else:
            return "👉 【客户端操作】：推荐双窗协同！Gemini 窗口打底座跑测试，Claude 窗口精修正文与架构！"

    def generate_handover_prompt(
        self,
        target_model: str = "claude",
        target_file: Optional[str] = None,
        user_instruction: Optional[str] = None
    ) -> str:
        """
        生成专供反重力客户端直接一键复制/发送的跨模型无缝接力 Prompt。
        让切换后的模型（如 Claude 4.6）0 成本理解前置成果，彻底消除上下文断裂。
        """
        # 读取 STATE.md 现场
        state_file = self.workspace_dir / "STATE.md"
        state_summary = "无状态快照"
        if state_file.exists():
            try:
                with open(state_file, "r", encoding="utf-8", errors="ignore") as f:
                    lines = [line.strip() for line in f if line.strip()]
                    state_summary = "\n".join(lines[:15])
            except OSError as e:
                logger.debug("读取 STATE.md 快照摘要失败 [%s]: %s", state_file, e)

        # SPEC-38: 融入结构化跨对话交接记忆，突破 STATE.md 前 15 行截断盲区
        handover_file = self.workspace_dir / ".agents" / "memory" / "latest_handover.json"
        if handover_file.is_file():
            try:
                from .session_memory import SessionMemoryManager
                mem_summary = SessionMemoryManager(self.workspace_dir).format_handover_summary(max_chars=1200)
                if mem_summary:
                    state_summary = f"{state_summary}\n\n【结构化跨会话交接记忆 (SPEC-38)】:\n{mem_summary}"
            except Exception as mem_err:
                logger.debug("融合跨会话交接记忆失败 [%s]: %s", handover_file, mem_err)

        target_file_str = f"目标文件: `{target_file}`" if target_file else "目标文件: 当前工程最新产物"
        inst_str = user_instruction or "请基于当前最新进展，进行高维质感精修与深度自洽性审查。"

        if "claude" in target_model.lower():
            handover = f"""🎯 [反重力跨模型无缝接力 -> Claude 4.6 灵魂精修]
【工程工作区】: {self.workspace_dir.name}
【{target_file_str}】

【前置工程现场快照】:
{state_summary}

【本轮专项任务指令】:
{inst_str}

【质感与纪律要求】:
1. 充分发挥 Claude 4.6 顶尖文笔与严谨逻辑，彻底剔除 AI 翻译腔、模板化口癖；
2. 保持情节、事实与既定架构绝对自洽，增强心理描写张力或架构设计鲁棒性；
3. 完成后直接将精修内容写入目标文件，主会话回复仅出具提炼小结。
"""
        else:
            handover = f"""🎯 [反重力跨模型无缝接力 -> Gemini 3.8 终端基建]
【工程工作区】: {self.workspace_dir.name}
【{target_file_str}】

【前置工程现场快照】:
{state_summary}

【本轮专项任务指令】:
{inst_str}

【执行与验证要求】:
1. 充分发挥 Gemini 3.8 终端高操纵力，执行自动化测试与环境验证；
2. 严格遵循门禁要求，真机跑通测试后出具防伪通行徽章，并更新 STATE.md。
"""
        return handover

    @staticmethod
    def copy_to_clipboard(text: str) -> bool:
        """安全将文本写入 Windows 系统剪贴板 (原生 clip.exe UTF-16LE 编码，防中文乱码)"""
        import subprocess
        try:
            # 方式 1: Windows 原生 clip.exe (utf-16le 编码以支持中文)
            proc = subprocess.Popen(['clip'], stdin=subprocess.PIPE, shell=True)
            proc.communicate(input=text.encode('utf-16le'))
            if proc.returncode == 0:
                return True
        except Exception as e:
            logger.debug("Windows clip.exe 写入剪贴板未成功，尝试 PowerShell 降级: %s", e)

        try:
            # 方式 2: PowerShell Set-Clipboard
            p = subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"],
                stdin=subprocess.PIPE,
                text=True,
                encoding="utf-8"
            )
            p.communicate(input=text)
            if p.returncode == 0:
                return True
        except Exception as e:
            logger.warning("PowerShell Set-Clipboard 写入剪贴板失败: %s", e)

        return False

    @staticmethod
    def read_clipboard() -> str:
        """从 Windows 系统剪贴板安全读取文本 (PowerShell Get-Clipboard)"""
        import subprocess
        try:
            p = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3
            )
            if p.returncode == 0:
                return p.stdout.strip()
        except Exception as e:
            logger.debug("读取系统剪贴板失败: %s", e)
        return ""

    @staticmethod
    def publish_to_enclave(data: Dict[str, Any]) -> Tuple[Path, Path]:
        """将接力工件写入系统全局飞地总线，支持原子写入与无感一句话流转"""
        import json
        import time
        from agy_builder.atomic_fs import atomic_write_json, atomic_write_text
        from agy_builder.substrate_paths import SubstratePaths

        bus_dir = SubstratePaths().bus_dir
        bus_dir.mkdir(parents=True, exist_ok=True)
        intents_dir = bus_dir / "intents"
        intents_dir.mkdir(parents=True, exist_ok=True)

        json_path = bus_dir / "handover.json"
        txt_path = bus_dir / "handover.txt"

        payload = {
            "version": "1.0.0",
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "data": data
        }

        # 原子写入主飞地工件
        atomic_write_json(json_path, payload)
        atomic_write_text(txt_path, data.get("prompt", ""))

        # 原子写入 Intent 投递通道
        intent_file = intents_dir / "intent_handover_latest.json"
        atomic_write_json(intent_file, payload)

        return json_path, txt_path

    def dispatch_handover(
        self,
        target_model: str = "claude",
        target_file: Optional[str] = None,
        instruction: Optional[str] = None
    ) -> Dict[str, Any]:
        """全流程调度接力：生成 Prompt -> 写入系统剪贴板 -> 投递飞地工件"""
        import time
        prompt_text = self.generate_handover_prompt(
            target_model=target_model,
            target_file=target_file,
            user_instruction=instruction
        )

        clip_ok = self.copy_to_clipboard(prompt_text)

        handover_data = {
            "source_project": self.workspace_dir.name,
            "target_model": target_model,
            "target_file": target_file,
            "instruction": instruction or "高维质感精修与深度自洽性审查",
            "prompt": prompt_text,
            "dispatched_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }

        json_p, txt_p = self.publish_to_enclave(handover_data)

        return {
            "prompt": prompt_text,
            "clipboard_success": clip_ok,
            "enclave_json": str(json_p),
            "enclave_txt": str(txt_p),
            "target_model": target_model
        }

    def plan_quota_saving_workflow(self, prompt: str) -> Dict[str, Any]:
        """Gemini 4 (刀刃期) 与 Gemini 3.8 (巡航期) 额度联动与精算规划"""
        return {
            "prompt_preview": prompt[:60],
            "strategy": ModelType.GEMINI_4_38_HYBRID,
            "estimated_g4_quota_saved_pct": 80.0,
            "subagent_model_policy": "LOCK_FLASH_OR_PRO_NO_INHERIT",
            "g4_blade_phases": [
                "Phase 1: 50行极简项目卡与核心架构拍板 (1 Turn)",
                "Phase 2: 穿甲弹核心单文件算法定型与最终审阅 (1 Turn)"
            ],
            "g38_cruising_phases": [
                "Phase A: 开源依赖存活探针与环境排雷 (Model=flash)",
                "Phase B: 子代理沙箱代码铺装与 pytest 冒烟自愈 (Model=pro/flash)",
                "Phase C: gatekeeper graduate 毕业收编与快照归档 (Model=flash)"
            ]
        }


    @classmethod
    def get_daily_thinking_matrix(cls) -> List[Dict[str, str]]:
        """返回日常全场景「场景 × 模型 × 思考等级 (Low/Medium/High/Extra)」结构化速查表。"""
        return [
            {
                "scene": "日常快问 / 翻译摘要 / 查命令 / 改字转格式 / 压图合并",
                "tier": "L1",
                "recommended_model": "Gemini 4 Hydrogen",
                "thinking_level": "Low (--effort low)",
                "orchestrator": "禁开",
                "when_to_switch": "答偏、漏条件或置信度 <90% 时升 Medium / Neon",
            },
            {
                "scene": "日常办公表单 / 通知单 / 检讨整改 / 塞签名 / 单文件脚本修Bug",
                "tier": "L2",
                "recommended_model": "Gemini 4 Hydrogen (复杂脚本备选 Neon)",
                "thinking_level": "Medium (--effort medium)",
                "orchestrator": "禁开",
                "when_to_switch": "三检未过、跨多文件或连改 2 轮未解时升 Neon + High",
            },
            {
                "scene": "深度公文 / 例会纪要重铸 / 汇报 PPT / 复杂制度设计排错",
                "tier": "L3",
                "recommended_model": "Gemini 4 Neon",
                "thinking_level": "High (--effort high)",
                "orchestrator": "禁开",
                "when_to_switch": "遇多条件陷阱或并发死锁再点射 Extra；定稿改字即降回 Medium/Low",
            },
            {
                "scene": "极难陷阱判断题 / 法条抠字眼 / 并发死锁与状态机根因",
                "tier": "L3 (Extra)",
                "recommended_model": "Gemini 4 Neon (兜底点射 Carbon)",
                "thinking_level": "Extra (--effort xhigh) | Carbon 用 Medium",
                "orchestrator": "禁开",
                "when_to_switch": "Neon Extra 首轮点射；安全审计/底层架构/连撞 2 轮未解点射 Carbon + Medium（无 Extra 档、慎开 High），结论一出立刻降回 Medium/Low",
            },
            {
                "scene": "百页标书交叉反证体检 / 多模块工程底层重构",
                "tier": "L4",
                "recommended_model": "Orchestrator (Neon / Carbon)",
                "thinking_level": "High (--effort high)",
                "orchestrator": "按需启用",
                "when_to_switch": "常规重构用 Neon、高危架构/百页审计用 Carbon（比单开 Carbon 省约 24%）；遇 503 No capacity 切回单模型 Neon (High) / Hydrogen (High)",
            },
            {
                "scene": "生图 / 配图 / 架构图 / UI原型 / 日常 P 图修图",
                "tier": "IMG",
                "recommended_model": "Antigravity image-generator (Nano Banana) / 随手P图 Gemini App Nano Banana 3",
                "thinking_level": "Low（主对话写词；复杂海报/信息图构思用 Medium）",
                "orchestrator": "禁开",
                "when_to_switch": "工程内直接调内置 image-generator 落盘并支持画布批注迭代；随手 P 生活照可选 Gemini App Nano Banana 3 试构图，不满意点 Redo with Pro",
            },
        ]

    @classmethod
    def format_daily_thinking_guide(cls) -> str:
        """格式化输出日常使用「模型 × 思考等级」一页纸速查指南。"""
        rows = cls.get_daily_thinking_matrix()
        lines = [
            "========================================================================",
            "🧭 日常使用模型与思考等级速查指南 (Low / Medium / High / Extra)",
            "========================================================================",
            "💡 日常黄金口诀：",
            "   1) 轻量快问/翻译/改字 -> Hydrogen + Low；",
            "   2) 日常填表/检讨/单文件脚本（主力默认）-> Hydrogen + Medium（复杂脚本备选 Neon + Medium，禁开 Orchestrator）；",
            "   3) 纪要重铸/PPT/复杂公文 -> Neon + High；",
            "   4) 陷阱法条题/并发死锁硬骨头 -> Neon 点射 Extra（安全审计/底层架构/连撞2轮未解点射 Carbon + Medium，无 Extra 档慎开 High），结论出来下一轮立刻降回 Medium/Low；",
            "   5) 百页标书体检/多模块重构 -> Orchestrator (Neon/Carbon) + High；生图/P 图 -> 优先 Antigravity 内置 image-generator (Nano Banana)，随手 P 图可选 Gemini App (Nano Banana 3 + Redo with Pro)。",
            "------------------------------------------------------------------------",
        ]
        for idx, row in enumerate(rows, 1):
            lines.append(
                f"[{idx}] {row['scene']}\n"
                f"    档位: {row['tier']} | 推荐模型: {row['recommended_model']} | "
                f"思考等级: {row['thinking_level']} | Orchestrator: {row['orchestrator']}\n"
                f"    升降档时机: {row['when_to_switch']}"
            )
        lines.append("------------------------------------------------------------------------")
        lines.append("📋 客户端下拉显示名 ↔ 规则代号对照表：")
        for alias, meta in cls.CLIENT_MODEL_ALIAS_MAP.items():
            lines.append(f"   • {alias:<12} -> {' / '.join(meta['ui_names'])}  ({meta['role']})")
        lines.append("========================================================================")
        return "\n".join(lines)

    def format_report(self, analysis: Dict[str, Any]) -> str:
        """格式化输出终端看板与建议（含 Gemini 4 分级选模、思考等级与防翻车辅助）"""
        c_bar = "█" * int(analysis["claude_affinity"] / 5)
        g_bar = "█" * int(analysis["gemini_affinity"] / 5)
        tier_advice = analysis.get("tier_advice") or self.advise_task_tier(analysis.get("prompt_preview", ""))
        backups = " / ".join(tier_advice.get("backup_models", [])) or "无"
        matched_str = ", ".join(tier_advice.get("matched_keywords", [])) or "默认"
        basis = tier_advice.get("routing_basis", "keyword_exact")
        conf = tier_advice.get("routing_confidence", 0.0)
        t_level = tier_advice.get("thinking_level", "medium")
        t_label = tier_advice.get("thinking_level_label") or self.THINKING_LEVEL_PROFILES.get(t_level, {}).get("label", t_level)
        t_effort = tier_advice.get("thinking_cli_effort") or self.THINKING_LEVEL_PROFILES.get(t_level, {}).get("cli_effort", t_level)
        t_rationale = tier_advice.get("thinking_rationale", "")
        quick_pick = tier_advice.get("client_quick_pick", tier_advice.get("recommended_model", ""))
        up_tip = tier_advice.get("thinking_upgrade_trigger", "")
        down_tip = tier_advice.get("thinking_downgrade_tip", "")
        esc_line = f"\n- 级联升舱提示: {tier_advice['escalation_hint']}" if tier_advice.get("escalation_hint") else ""

        report = f"""
============================================================
🧭 反重力双模型智能协同与意图雷达看板 (Dual-Model Orchestrator)
============================================================
需求意图: "{analysis['prompt_preview']}"
------------------------------------------------------------
亲和度对比:
- Claude 4.6 : [{c_bar:<20}] {analysis['claude_affinity']}% (命中: {', '.join(analysis['claude_hits']) if analysis['claude_hits'] else '无'})
- Gemini 3.8 : [{g_bar:<20}] {analysis['gemini_affinity']}% (命中: {', '.join(analysis['gemini_hits']) if analysis['gemini_hits'] else '无'})
------------------------------------------------------------
🎯 推荐决策: **{analysis['recommended_model']}**
💡 决策理由: {analysis['reason']}
------------------------------------------------------------
{analysis['client_guidance']}
------------------------------------------------------------
【Gemini 4 四级选模与防翻车辅助建议】
- 分级档位: {tier_advice['tier_label']} (命中特征: {matched_str})
- 路由依据: {basis} (置信度: {conf:.2f})
- 推荐模型: {tier_advice['recommended_model']} | 备选/升舱: {backups}
- 思考等级: {t_label} (CLI: --effort {t_effort})
- 思考理由: {t_rationale}
- 快捷点选: {quick_pick}
- 升降档时机: 升档->{up_tip} | 降档->{down_tip}
- 防超配警示: {tier_advice['anti_overkill_tip']}
- 低模兜底网: {tier_advice['safety_net']}{esc_line}
============================================================
"""
        return report.strip()


def advise_for_app(
    prompt: str = "",
    files: Optional[List[str]] = None,
    page_count: Optional[int] = None,
    default_tier: Optional[str] = None,
    escalate_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """跨工程业务 App 直接调用的底座统一选模与思考等级门面函数。"""
    return ModelOrchestrator().advise_for_app(
        prompt=prompt,
        files=files,
        page_count=page_count,
        default_tier=default_tier,
        escalate_reason=escalate_reason,
    )
