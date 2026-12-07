"""
Antigravity 2.0 Project Builder - NamingScout (双轨命名与意图选词引擎)

对标 GitHub 开源标杆 unbug/codelf (⭐14.5k)、kettanaito/naming-cheatsheet (⭐14.2k) 与 VS Code 三元解耦范式:
1. 机器寻址层 (Identity): 严格 ASCII kebab-case / snake_case，杜绝编码与正则报错;
2. 母语呈现层 (Presentation): 自然语言 DisplayName / 明确中文角色，零认知负担;
3. 意图检索层 (Trigger): 高密度双语触发词池 + 拼音声母简写，确保反重力 Planner 100% 精准唤醒;
4. 严格反反模式: 纯标准库实现，零外部 pip 依赖，严禁静默空异常吞噬。
"""

from dataclasses import dataclass, field
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ==============================================================================
# 1. 受控动词矩阵 (Controlled Verb Matrix - 基于 PowerShell & RESTful 动宾规约)
# ==============================================================================

CONTROLLED_VERBS: Dict[str, Dict[str, Any]] = {
    "slice": {
        "en": "slice",
        "synonyms_en": ["slice", "split", "segment", "chunk"],
        "synonyms_zh": ["切片", "切", "拆分", "分段", "拆集", "断章", "截取", "分割", "分集", "分块"],
        "default_role_verb": "切片师",
    },
    "extract": {
        "en": "extract",
        "synonyms_en": ["extract", "fetch", "mine", "harvest", "pull"],
        "synonyms_zh": ["提取", "抽取", "抓取", "获取", "抓出", "抽帧", "提炼", "挖出"],
        "default_role_verb": "提取专家",
    },
    "cut": {
        "en": "cut",
        "synonyms_en": ["cut", "clip", "trim", "crop", "prune"],
        "synonyms_zh": ["剪辑", "裁剪", "剪", "裁切", "修剪", "粗剪", "精剪"],
        "default_role_verb": "剪辑师",
    },
    "generate": {
        "en": "generate",
        "synonyms_en": ["generate", "compose", "draft", "write", "produce"],
        "synonyms_zh": ["生成", "创作", "撰写", "编写", "写出", "产出", "编排"],
        "default_role_verb": "创作师",
    },
    "build": {
        "en": "build",
        "synonyms_en": ["build", "scaffold", "construct", "compile"],
        "synonyms_zh": ["构建", "搭建", "组装", "编译", "架设", "立项"],
        "default_role_verb": "构建师",
    },
    "audit": {
        "en": "audit",
        "synonyms_en": ["audit", "inspect", "check", "examine", "review"],
        "synonyms_zh": ["审计", "检查", "审查", "排查", "自检", "把关", "查验"],
        "default_role_verb": "审计员",
    },
    "verify": {
        "en": "verify",
        "synonyms_en": ["verify", "validate", "test", "assert"],
        "synonyms_zh": ["验证", "校验", "测试", "核对", "门禁", "确证"],
        "default_role_verb": "验证员",
    },
    "dedup": {
        "en": "dedup",
        "synonyms_en": ["dedup", "filter", "cleanse", "sanitize"],
        "synonyms_zh": ["消重", "去重", "去水", "去除重复", "去噪", "过滤"],
        "default_role_verb": "消重专家",
    },
    "convert": {
        "en": "convert",
        "synonyms_en": ["convert", "transcode", "transform", "translate"],
        "synonyms_zh": ["转换", "转码", "改写", "翻译", "配音", "合成"],
        "default_role_verb": "转换师",
    },
    "deploy": {
        "en": "deploy",
        "synonyms_en": ["deploy", "publish", "release", "ship"],
        "synonyms_zh": ["部署", "发布", "上线", "交付", "投产"],
        "default_role_verb": "部署专家",
    },
    "sync": {
        "en": "sync",
        "synonyms_en": ["sync", "dispatch", "route", "relay"],
        "synonyms_zh": ["同步", "调度", "派发", "中继", "分发", "流转"],
        "default_role_verb": "调度中枢",
    },
    "patrol": {
        "en": "patrol",
        "synonyms_en": ["patrol", "monitor", "watch", "scan"],
        "synonyms_zh": ["巡检", "巡航", "监控", "巡视", "巡查", "探测"],
        "default_role_verb": "巡检医生",
    },
    "snapshot": {
        "en": "snapshot",
        "synonyms_en": ["snapshot", "backup", "archive", "freeze"],
        "synonyms_zh": ["快照", "备份", "归档", "固化", "回退", "存储"],
        "default_role_verb": "归档管理",
    },
    "summarize": {
        "en": "summarize",
        "synonyms_en": ["summarize", "reflect", "digest", "conclude"],
        "synonyms_zh": ["总结", "复盘", "盘点", "提炼", "纪要", "反思"],
        "default_role_verb": "复盘总结员",
    },
}

# ==============================================================================
# 2. 跨领域实体词库 (Domain Entity Dictionary)
# ==============================================================================

DOMAIN_ENTITIES: Dict[str, Dict[str, Dict[str, Any]]] = {
    "writing.novel": {
        "script": {"en": "script", "zh": "短剧剧本", "synonyms": ["剧本", "分集剧本", "短剧", "剧本稿", "台本"]},
        "cliffhanger": {"en": "cliffhanger", "zh": "断章钩子", "synonyms": ["断章", "卡点", "钩子", "黄金钩子", "悬念"]},
        "novel": {"en": "novel", "zh": "小说网文", "synonyms": ["小说", "网文", "长篇小说", "原著", "文本"]},
        "character": {"en": "character", "zh": "人设立绘", "synonyms": ["人设", "角色", "人物", "立绘", "主角", "配角"]},
        "chapter": {"en": "chapter", "zh": "章节分卷", "synonyms": ["章节", "分卷", "回目", "篇章"]},
        "outline": {"en": "outline", "zh": "故事大纲", "synonyms": ["大纲", "细纲", "主线", "支线", "故事线"]},
    },
    "media.video": {
        "highlight": {"en": "highlight", "zh": "高光镜头", "synonyms": ["高光", "精彩", "精彩镜头", "打猎", "庇护所", "打斗", "看点"]},
        "scene": {"en": "scene", "zh": "视频分镜", "synonyms": ["分镜", "场景", "镜头", "分段画面", "画面"]},
        "video": {"en": "video", "zh": "视频物料", "synonyms": ["视频", "原片", "长视频", "视频流", "成片"]},
        "audio": {"en": "audio", "zh": "旁白配音", "synonyms": ["音频", "配音", "声音", "混音", "旁白", "解说", "音轨"]},
        "subtitle": {"en": "subtitle", "zh": "字幕台词", "synonyms": ["字幕", "台词", "文案", "对白", "口播"]},
        "cover": {"en": "cover", "zh": "封面海报", "synonyms": ["封面", "海报", "缩略图", "头图"]},
    },
    "infra.cad": {
        "cad": {"en": "cad", "zh": "CAD施工图", "synonyms": ["cad", "图纸", "施工图", "设计图", "工程图"]},
        "topology": {"en": "topology", "zh": "电网拓扑", "synonyms": ["拓扑", "网络拓扑", "连通性", "拓扑图", "连接关系"]},
        "grid": {"en": "grid", "zh": "配网基础设施", "synonyms": ["电网", "配网", "输电", "变电", "电缆"]},
        "transformer": {"en": "transformer", "zh": "变压器台区", "synonyms": ["变压器", "配变", "台区", "箱变"]},
        "hazard": {"en": "hazard", "zh": "工程隐患破损", "synonyms": ["隐患", "破损", "断线", "缺陷", "挂起", "违规"]},
    },
    "system.agent": {
        "subagent": {"en": "subagent", "zh": "专属子代理", "synonyms": ["子代理", "子智能体", "代理", "工匠", "执行者"]},
        "skill": {"en": "skill", "zh": "专业技能包", "synonyms": ["技能", "工具集", "插件", "功能包"]},
        "gatekeeper": {"en": "gatekeeper", "zh": "安全门禁准入", "synonyms": ["门禁", "守门员", "准入", "闸口"]},
        "telemetry": {"en": "telemetry", "zh": "故障遥测黑匣子", "synonyms": ["遥测", "黑匣子", "崩溃", "日志", "指纹", "堆栈"]},
        "enclave": {"en": "enclave", "zh": "飞地总线信使", "synonyms": ["飞地", "总线", "工件", "信使", "意图", "跨窗"]},
    },
    "general.tool": {
        "data": {"en": "data", "zh": "业务数据集", "synonyms": ["数据", "数据集", "条目", "记录"]},
        "file": {"en": "file", "zh": "文件流转", "synonyms": ["文件", "文档", "目录", "工件"]},
        "pipeline": {"en": "pipeline", "zh": "自动化流水线", "synonyms": ["流水线", "工作流", "流程", "通道"]},
    },
}

# 常见汉字声母映射 (轻量拼音生成器，无需外部 pip 包)
PINYIN_INITIALS_MAP: Dict[str, str] = {
    "小": "x", "说": "s", "短": "d", "剧": "j", "本": "b", "切": "q", "片": "p", "断": "d", "章": "z",
    "分": "f", "集": "j", "卡": "k", "点": "d", "钩": "g", "子": "z", "高": "g", "光": "g",
    "视": "s", "频": "p", "提": "t", "取": "q", "剪": "j", "辑": "j", "消": "x", "重": "c",
    "去": "q", "生": "s", "成": "c", "创": "c", "作": "z", "审": "s", "计": "j", "查": "c",
    "验": "y", "证": "z", "拓": "t", "扑": "p", "图": "t", "纸": "z", "电": "d", "网": "w",
    "隐": "y", "患": "h", "变": "b", "压": "y", "器": "q", "代": "d", "理": "l",
    "技": "j", "能": "n", "门": "m", "禁": "j", "遥": "y", "测": "c", "巡": "x", "检": "j",
    "航": "h", "快": "k", "照": "z", "备": "b", "份": "f", "归": "g", "档": "d", "总": "z",
    "结": "j", "复": "f", "盘": "p", "部": "b", "署": "s", "发": "f", "布": "b", "配": "p",
    "音": "y", "旁": "p", "白": "b", "台": "t", "词": "c", "封": "f", "面": "m", "海": "h",
    "报": "b", "大": "d", "纲": "g", "人": "r", "设": "s", "立": "l", "绘": "h", "流": "l",
    "水": "s", "线": "x", "工": "g", "程": "c", "建": "j", "安": "a", "全": "q",
    "抓": "z", "抽": "c", "打": "d", "猎": "l", "连": "l", "接": "j", "破": "p", "损": "s",
}


# ==============================================================================
# 3. 命名建议载荷规约 (NamingProposal Data Model)
# ==============================================================================

@dataclass
class NamingProposal:
    """双轨命名与意图选词产物，无缝衔接反重力 2.0 机器层与用户呈现层。"""
    query: str
    domain: str
    verb: str
    noun: str
    modifier: str
    slug: str
    snake_slug: str
    pascal_name: str
    display_name: str
    role: str
    triggers_zh: List[str]
    triggers_en: List[str]
    shortcuts: List[str]
    all_triggers: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.all_triggers:
            combined = list(dict.fromkeys(self.triggers_zh + self.triggers_en + self.shortcuts))
            self.all_triggers = combined

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "domain": self.domain,
            "verb": self.verb,
            "noun": self.noun,
            "modifier": self.modifier,
            "identity": {
                "slug": self.slug,
                "snake_slug": self.snake_slug,
                "pascal_name": self.pascal_name,
            },
            "presentation": {
                "display_name": self.display_name,
                "role": self.role,
            },
            "triggers": {
                "zh": self.triggers_zh,
                "en": self.triggers_en,
                "shortcuts": self.shortcuts,
                "all": self.all_triggers,
            },
        }

    def to_subagent_payload(
        self,
        model: str = "inherit",
        enable_write: bool = True,
        enable_mcp: bool = True,
        enable_subagents: bool = False,
    ) -> Dict[str, Any]:
        """导出可直接传入 define_subagent 工具的字典结构。"""
        desc_triggers = ", ".join(self.all_triggers[:8])
        return {
            "name": self.slug,
            "role": self.role,
            "model": model,
            "description": f"[{self.display_name}] 专用于{self.role}。触发关键词: {desc_triggers}.",
            "system_prompt": f"你是一名精通业务的{self.role}。遵循反重力工程规范与防伪满绿门禁，专注完成领域内高精工序。",
            "enable_write_tools": enable_write,
            "enable_mcp_tools": enable_mcp,
            "enable_subagent_tools": enable_subagents,
        }

    def to_skill_frontmatter(self) -> str:
        """导出符合反重力 SKILL.md 规范的 YAML 描述头。"""
        triggers_str = ", ".join(self.all_triggers[:8])
        return (
            f"---\n"
            f"name: {self.slug}\n"
            f"description: {self.display_name} - {self.role}。Use when the user asks for {triggers_str}.\n"
            f"---\n"
        )

    def render_dashboard(self) -> str:
        """生成富文本终端大盘显示。"""
        lines = []
        lines.append("=" * 65)
        lines.append(f"🏷️  AGY-OS 双轨命名与意图选词引擎: 《{self.query}》")
        lines.append("=" * 65)
        lines.append(f"所属领域: {self.domain} | 动宾结构: Action({self.verb}) + Entity({self.noun})")
        if self.modifier:
            lines.append(f"修饰限定: Modifier({self.modifier})")
        lines.append("-" * 65)
        lines.append(f"🤖 [机器标识层 - Identity]")
        lines.append(f"   • 标准 Slug (kebab-case) : {self.slug}")
        lines.append(f"   • 模块标识 (snake_case)  : {self.snake_slug}")
        lines.append(f"   • 类名定义 (PascalCase)  : {self.pascal_name}")
        lines.append("-" * 65)
        lines.append(f"👥 [母语呈现层 - Presentation]")
        lines.append(f"   • 中文显示名 (DisplayName): {self.display_name}")
        lines.append(f"   • 专属角色名 (Role)       : {self.role}")
        lines.append("-" * 65)
        lines.append(f"🎯 [意图触发层 - Trigger Matrix]")
        lines.append(f"   • 中文意图词 ({len(self.triggers_zh)} 项): {', '.join(self.triggers_zh)}")
        lines.append(f"   • 英文检索词 ({len(self.triggers_en)} 项): {', '.join(self.triggers_en)}")
        lines.append(f"   • 快捷声母词 ({len(self.shortcuts)} 项): {', '.join(self.shortcuts)}")
        lines.append("=" * 65)
        lines.append("💡 [开箱即用 Subagent 定义载荷]:")
        lines.append(json.dumps(self.to_subagent_payload(), ensure_ascii=False, indent=2))
        lines.append("=" * 65)
        return "\n".join(lines)


# ==============================================================================
# 4. 命名侦察兵中枢引擎 (NamingScout Engine)
# ==============================================================================

class NamingScout:
    """双轨命名与意图选词推理引擎。"""

    def __init__(self) -> None:
        self.verbs = CONTROLLED_VERBS
        self.domains = DOMAIN_ENTITIES

    def detect_domain(self, query: str) -> str:
        """基于关键词词频与特征自动推导归属领域。"""
        lowered = query.lower()
        domain_scores: Dict[str, int] = {
            "writing.novel": 0,
            "media.video": 0,
            "infra.cad": 0,
            "system.agent": 0,
            "general.tool": 0,
        }

        for domain, entities in self.domains.items():
            for entity_key, meta in entities.items():
                for syn in meta["synonyms"]:
                    if syn in lowered:
                        domain_scores[domain] += 2
                if meta["en"] in lowered:
                    domain_scores[domain] += 2

        # 领域强特征词加权
        if any(w in lowered for w in ["小说", "网文", "剧本", "断章", "章节", "人设", "大纲"]):
            domain_scores["writing.novel"] += 5
        if any(w in lowered for w in ["视频", "原片", "分镜", "剪辑", "高光", "配音", "字幕", "海报"]):
            domain_scores["media.video"] += 5
        if any(w in lowered for w in ["cad", "施工图", "电网", "拓扑", "变压器", "断线", "隐患"]):
            domain_scores["infra.cad"] += 5
        if any(w in lowered for w in ["子代理", "智能体", "技能", "门禁", "遥测", "飞地", "巡检", "黑匣子"]):
            domain_scores["system.agent"] += 5

        best_domain = max(domain_scores, key=domain_scores.get)
        if domain_scores[best_domain] == 0:
            return "general.tool"
        return best_domain

    def extract_verb(self, query: str) -> Tuple[str, str, str]:
        """
        提取受控动词。
        返回: (canonical_verb, matched_text, default_role_verb)
        """
        lowered = query.lower()
        for canonical, meta in self.verbs.items():
            for syn in meta["synonyms_zh"]:
                if syn in query:
                    return canonical, syn, meta["default_role_verb"]
            for syn in meta["synonyms_en"]:
                if syn in lowered:
                    return canonical, syn, meta["default_role_verb"]
        # 默认回退到通用动作
        return "process", "处理", "处理专家"

    def extract_entity(self, query: str, domain: str) -> Tuple[str, str, str, str]:
        """
        提取核心实体与修饰词。
        返回: (canonical_noun, modifier, noun_zh, matched_syn)
        """
        lowered = query.lower()
        entities = self.domains.get(domain, self.domains["general.tool"])

        # 匹配实体
        matched_noun = ""
        matched_noun_zh = ""
        matched_syn = ""

        for key, meta in entities.items():
            for syn in meta["synonyms"]:
                if syn in query:
                    matched_noun = meta["en"]
                    matched_noun_zh = meta["zh"]
                    matched_syn = syn
                    break
            if matched_noun:
                break

        if not matched_noun:
            matched_noun = "item"
            matched_noun_zh = "业务实体"
            matched_syn = "实体"

        # 提取修饰语 (Modifier)
        modifier = ""
        modifiers_dict = {
            "batch": ["批量", "连续", "多集", "大批量", "自动"],
            "cliffhanger": ["卡点", "钩子", "悬念", "黄金钩子"],
            "highlight": ["高光", "精彩", "精选"],
            "topology": ["拓扑", "连通"],
            "telemetry": ["遥测", "黑匣子"],
        }
        for mod_key, mod_syns in modifiers_dict.items():
            if any(ms in query for ms in mod_syns):
                if mod_key != matched_noun:
                    modifier = mod_key
                    break

        return matched_noun, modifier, matched_noun_zh, matched_syn

    def generate_pinyin_shortcut(self, phrases: List[str]) -> List[str]:
        """根据短语中常见汉字生成拼音首字母缩写。"""
        shortcuts = []
        for phrase in phrases:
            initials = []
            for char in phrase:
                if char in PINYIN_INITIALS_MAP:
                    initials.append(PINYIN_INITIALS_MAP[char])
                elif re.match(r"[a-zA-Z]", char):
                    initials.append(char.lower())
            if len(initials) >= 2:
                sc = "".join(initials)
                if sc not in shortcuts:
                    shortcuts.append(sc)
        return shortcuts

    def analyze(
        self,
        query: str,
        domain: Optional[str] = None,
        role_type: str = "subagent",
    ) -> NamingProposal:
        """
        对自然语言意图执行端到端双轨命名推理。
        """
        clean_query = query.strip()
        actual_domain = domain if domain else self.detect_domain(clean_query)
        verb, verb_match, role_verb = self.extract_verb(clean_query)
        noun, modifier, noun_zh, noun_match = self.extract_entity(clean_query, actual_domain)

        # 1. 组装机器层 Identity Slug (kebab-case)
        slug_parts = []
        if modifier and modifier not in [noun, verb]:
            slug_parts.append(modifier)
        slug_parts.append(noun)
        
        # 动词名词化后缀 (如 slice -> slicer, extract -> extractor, audit -> auditor)
        agent_suffixes = {
            "slice": "slicer",
            "extract": "extractor",
            "cut": "cutter",
            "generate": "generator",
            "build": "builder",
            "audit": "auditor",
            "verify": "verifier",
            "dedup": "deduper",
            "convert": "converter",
            "deploy": "deployer",
            "sync": "orchestrator",
            "patrol": "patroller",
            "snapshot": "archiver",
            "summarize": "summarizer",
            "process": "processor",
        }
        role_suffix = agent_suffixes.get(verb, f"{verb}er")
        slug_parts.append(role_suffix)

        raw_slug = "-".join(slug_parts)
        # 净化 slug，确保绝对满足 ^[a-zA-Z0-9_.-]+$ 契约
        slug = re.sub(r"[^a-zA-Z0-9_-]", "", raw_slug.lower())
        snake_slug = slug.replace("-", "_")
        pascal_name = "".join(part.capitalize() for part in slug.split("-"))

        # 2. 组装母语层 Presentation
        role_title = f"{noun_zh}{role_verb}"
        display_name = f"{noun_zh}{role_verb}"

        # 3. 组装触发词矩阵 Trigger Matrix
        triggers_zh: List[str] = []
        if noun_match and verb_match:
            triggers_zh.append(f"{noun_match}{verb_match}")
            triggers_zh.append(f"{verb_match}{noun_match}")
        triggers_zh.extend([noun_match, verb_match])
        # 补充领域高频词
        domain_entities = self.domains.get(actual_domain, {})
        for ent_k, ent_v in domain_entities.items():
            if ent_k == noun:
                triggers_zh.extend(ent_v["synonyms"][:3])

        triggers_zh = list(dict.fromkeys([t for t in triggers_zh if t]))

        # 英文触发词
        triggers_en: List[str] = [slug, f"{noun}-{verb}", f"{verb}-{noun}"]
        if verb in self.verbs:
            triggers_en.extend(self.verbs[verb]["synonyms_en"][:2])

        # 拼音简写
        shortcuts = self.generate_pinyin_shortcut(triggers_zh[:4])
        # 补充英文首字母
        en_short = "".join(part[0] for part in slug.split("-") if part)
        if en_short and en_short not in shortcuts:
            shortcuts.append(en_short)

        proposal = NamingProposal(
            query=clean_query,
            domain=actual_domain,
            verb=verb,
            noun=noun,
            modifier=modifier,
            slug=slug,
            snake_slug=snake_slug,
            pascal_name=pascal_name,
            display_name=display_name,
            role=role_title,
            triggers_zh=triggers_zh[:6],
            triggers_en=triggers_en[:5],
            shortcuts=shortcuts[:4],
        )

        return proposal
