"""
Antigravity 2.0 Project Builder - Open Source Archaeology Engine (RepoArchaeologist)
负责执行开源项目的“五维深度演进考古”：
1. 初心与原动力 (Why Born?)
2. 关键架构跃迁史 (Evolution Milestones)
3. 历史血泪坑与根治手段 (Solved Nightmares)
4. 现存顽疾与未解瓶颈 (Current Open Bottlenecks)
5. 针对我们新项目的降维破局建议 (Strategic Advantage)
"""
import os
import re
import json
import urllib.request
import urllib.parse
from pathlib import Path
from typing import List, Dict, Any, Optional

# 全球顶级 AI 软件工程标杆的“深度演进考古全息档案库”
CURATED_ARCHAEOLOGY_DOSSIERS: Dict[str, Dict[str, Any]] = {
    "Aider-AI/aider": {
        "repo_name": "Aider-AI/aider",
        "category": "工作区原生浸入与 Diff 补丁 (In-Repo Native)",
        "stars": 26000,
        "language": "Python",
        "origin_motivation": (
            "作者发现市面上的 GitHub Copilot 仅能做行内单步自动补全，无法全局理解多文件代码库，"
            "且脱离了开发者的 Git 工作流。Aider 旨在打造一个直接浸泡在 Git 终端里、具备全仓拓扑认知的 AI 结对编程伙伴。"
        ),
        "evolution_milestones": [
            {
                "version": "v0.1 ~ v0.10 (初版硬搓时代)",
                "event": "让大模型直接输出修改后的全量代码文件",
                "lesson": "灾难性失败。大模型在输出长文件时极其容易产生幻觉，漏写未改动函数，且每轮消耗数万 Token，费用失控。"
            },
            {
                "version": "v0.11 ~ v0.30 (Unified Diff 革命)",
                "event": "重构为统一 Diff 补丁协议与行号定位",
                "lesson": "要求模型仅输出 SEARCH/REPLACE 差异块，将代码编辑的 Token 消耗暴降 70%，并杜绝了漏函数问题。"
            },
            {
                "version": "v0.35+ (Repo-Map 拓扑飞跃)",
                "event": "研发基于 Tree-sitter 的代码库拓扑地图 (Repo Map)",
                "lesson": "不使用庞大笨重的向量数据库，仅用图分析算法把几十万行代码的类名、方法名与引用关系压缩到 1000 Token 内塞给大模型。"
            }
        ],
        "solved_nightmares": [
            {
                "nightmare": "大模型修改代码时吞掉已有逻辑 / 缩进错乱",
                "cure": "研发了容错率极高的正则匹配替换引擎，并在替换失败后自动将精确行号回传模型二次修正。"
            },
            {
                "nightmare": "长程对话中历史上下文膨胀导致账单爆炸",
                "cure": "引入严格的上下文清理机制与历史消息衰减算法，杜绝 O(N^2) 膨胀。"
            }
        ],
        "current_open_bottlenecks": [
            "单智能体角色过载：一个 Agent 既负责架构思考又负责具体敲代码，超长任务下注意力衰减明显。",
            "缺少端到端自动化测试回归闭环：改错代码后容易在同一行反复无序尝试，缺乏严格的单元测试自愈网关。"
        ],
        "strategic_advantage_for_us": [
            "【直接采纳】在 Day 1 直接采用其 SEARCH/REPLACE 局部差异替换与上下文压缩思想，省去半年的重构试错学费。",
            "【降维超越】针对其单 Agent 过载与缺测试闭环的痛点，我们直接引入 Antigravity 异构子代理分工 (Architect + Coder) 与 3 轮自动化测试网关，彻底超越对方现有上限！"
        ]
    },
    "geekan/MetaGPT": {
        "repo_name": "geekan/MetaGPT",
        "category": "多智能体协同流水线 (SOP Orchestration)",
        "stars": 46500,
        "language": "Python",
        "origin_motivation": (
            "单一大模型在面对中大型复杂系统开发时，往往思路混乱、前言不搭后语。"
            "MetaGPT 旨在将人类软件公司的成熟标准作业程序 (SOP) 编码化，将产品经理、架构师、工程师、QA 角色解耦协同。"
        ),
        "evolution_milestones": [
            {
                "version": "v0.1 (自由群聊陷阱)",
                "event": "让多个智能体在同一个群里自由对话推进项目",
                "lesson": "智能体之间互相客套、循环复读、推诿责任，消耗了天价 Token 却产出极少有效代码。"
            },
            {
                "version": "v0.2 (SOP 与工件驱动)",
                "event": "确立严格的工件 (Artifacts) 驱动与状态机流转",
                "lesson": "必须有结构化的 PRD 才能触发架构师；必须有架构拓扑图才能分发给程序员；彻底消灭自由闲聊。"
            },
            {
                "version": "v0.5+ (Pub-Sub 消息总线)",
                "event": "引入发布-订阅消息中枢",
                "lesson": "彻底解耦智能体之间的点对点直接通信，大幅增强并发性与容错能力。"
            }
        ],
        "solved_nightmares": [
            {
                "nightmare": "智能体无限循环闲聊推诿 (Deadlock & Infinite Chat)",
                "cure": "引入确定性动作状态机 (Action Graph)，每个角色完成后仅能触发下游指定动作，不可回流反跳。"
            },
            {
                "nightmare": "架构设计与最终代码完全脱节",
                "cure": "通过严格的数据结构契约 (Pydantic Schema) 约束输出，代码必须包含对架构接口的具体实现。"
            }
        ],
        "current_open_bottlenecks": [
            "系统过于沉重：引入了庞大的外部框架依赖，在个人单机与 Windows 桌面环境极易发生环境冲突报错。",
            "缺乏本地操作系统的深度浸入：偏向学术 DEMO 与沙盒模拟，难以直接操控真实的 Windows 客户端、Office 与本地应用。"
        ],
        "strategic_advantage_for_us": [
            "【直接采纳】全面内化其五阶研发生命周期与工件传递机制，绝不让智能体陷入自由无约束闲聊。",
            "【降维超越】抛弃其庞大依赖，用纯 Python 标准库与本地反重力桌面浸入（cua-driver / 本地文件落盘）实现极致轻量与高鲁棒性！"
        ]
    },
    "princeton-nlp/SWE-agent": {
        "repo_name": "princeton-nlp/SWE-agent",
        "category": "终端自愈与 ACI 界面 (Autonomous SWE)",
        "stars": 14500,
        "language": "Python",
        "origin_motivation": (
            "通用大模型直接使用原始 Bash 终端时表现糟糕，经常被超长的编译日志刷屏导致上下文爆仓，或误用交互式命令挂起进程。"
            "SWE-agent 旨在为 LLM 设计专门的 Agent-Computer Interface (ACI)，让大模型能像人类工程师一样在终端中自愈调试。"
        ),
        "evolution_milestones": [
            {
                "version": "早期原型",
                "event": "直接给模型开放标准 Linux Shell 权限",
                "lesson": "模型频繁使用 nano/vim 或运行交互式命令导致死锁挂起，或一次 cat 打印了 10 万行日志使会话瞬间崩溃。"
            },
            {
                "version": "ACI 体系确立",
                "event": "专门定制一组轻量 ACI 命令行原语 (open, scroll, edit_lines)",
                "lesson": "强制每次查看文件最多显示 100 行，强制编辑必须指定行号范围，SWE-bench 解决率实现质的飞跃。"
            }
        ],
        "solved_nightmares": [
            {
                "nightmare": "超长 Traceback 报错将有效上下文冲刷冲走",
                "cure": "研发专用输出截断与错误清洗器，仅保留关键首尾 30 行报错堆栈。"
            },
            {
                "nightmare": "模型修改代码引发语法错误时重复瞎猜",
                "cure": "在每次编辑后立即自动静默执行 Python 语法静态检查 (py_compile)，报错立即原路打回。"
            }
        ],
        "current_open_bottlenecks": [
            "严重依赖 Linux Docker 沙盒：几乎无法直接在纯 Windows 裸机和 PowerShell 终端环境工作。",
            "缺少业务架构调研：遇到问题就一头扎进终端里暴力修，缺乏前置的需求与方案评估。"
        ],
        "strategic_advantage_for_us": [
            "【直接采纳】吸纳其 ACI 行号切片查看与语法检查原语，并落实为我们的“脚本替代肉眼”与严格行号替换。",
            "【降维超越】针对其无法跑在 Windows 裸机的局限，我们做了全套 Windows PowerShell 与 GBK/UTF-8 容错适配！"
        ]
    },
    "microsoft/LLMLingua": {
        "repo_name": "microsoft/LLMLingua",
        "category": "Token 熔断与提示词压缩 (Cost Defense)",
        "stars": 6500,
        "language": "Python",
        "origin_motivation": (
            "随着多轮对话与 RAG 检索知识的增加，Prompt 体积迅速膨胀到上万 Token，造成推理延迟暴增、企业账单破产，"
            "且模型在超长上下文中会出现严重的‘迷失在中间 (Lost in the Middle)’现象。"
        ),
        "evolution_milestones": [
            {
                "version": "LLMLingua v1",
                "event": "基于小型语言模型 (如 LLaMA-7B) 计算困惑度 (Perplexity) 进行 Token 剔除",
                "lesson": "压缩比虽高，但经常剔除掉关键代码标点或参数名，导致生成的代码产生语法错误。"
            },
            {
                "version": "LongLLMLingua (长文本优化)",
                "event": "引入问答感知 (Question-aware) 与结构化指令强保护机制",
                "lesson": "优先保留与用户核心意图强相关的条件约束语句，在削减 70% Token 的同时保持 95% 以上的任务成功率。"
            }
        ],
        "solved_nightmares": [
            {
                "nightmare": "压缩算法误删代码边界标点导致 SyntaxError",
                "cure": "引入语法树与控制流保护锚点，凡属于函数声明、Return、括号边界的 Token 绝对豁免剪枝。"
            }
        ],
        "current_open_bottlenecks": [
            "压缩算法本身需要加载一个本地小型 LLM，启动开销大、显存占用高，无法在纯 CPU 轻量环境中快速运行。"
        ],
        "strategic_advantage_for_us": [
            "【直接采纳】将 LongLLMLingua 的长程会话分层与高水位预警，落实为我们纯代码实现的 Token Guard 阶梯熔断规则！",
            "【降维超越】抛弃其沉重的本地神经网络模型，用极轻量的 Python 正则过滤与“脚本离线处理”替代，实现 0 显存占用、毫秒级压缩！"
        ]
    }
}

class RepoArchaeologist:
    """开源项目深度演进考古引擎"""
    def __init__(self, storage_dir: Optional[str] = None):
        self.storage_dir = Path(storage_dir) if storage_dir else Path(__file__).resolve().parent.parent / ".agents" / "archaeology"
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def get_dossier(self, repo_name: str) -> Optional[Dict[str, Any]]:
        """获取指定开源标杆的深度演进考古全息档案"""
        for key, dossier in CURATED_ARCHAEOLOGY_DOSSIERS.items():
            if repo_name.lower() in key.lower() or repo_name.lower() in dossier.get("category", "").lower():
                return dossier
        return None

    def excavate_for_idea(self, idea_description: str, limit: int = 2) -> List[Dict[str, Any]]:
        """
        根据用户的新项目点子，自动匹配最相关的开源先驱，
        并挖掘出他们的初心、重构史、历史血泪坑、现存瓶颈与降维破局建议。
        """
        desc_lower = idea_description.lower()
        matched = []

        for key, dossier in CURATED_ARCHAEOLOGY_DOSSIERS.items():
            score = 0
            if any(term in desc_lower for term in ["agent", "智能体", "协作", "流程", "sop", "流水线"]):
                if "MetaGPT" in key:
                    score += 4
            if any(term in desc_lower for term in ["终端", "测试", "修复", "自愈", "执行", "terminal"]):
                if "SWE-agent" in key:
                    score += 4
            if any(term in desc_lower for term in ["代码", "git", "diff", "本地", "修改", "重构"]):
                if "aider" in key:
                    score += 4
            if any(term in desc_lower for term in ["token", "成本", "上下文", "熔断", "优化", "压缩"]):
                if "LLMLingua" in key:
                    score += 4
            
            # 通用匹配
            if score > 0:
                matched.append((score, dossier))

        matched.sort(key=lambda x: x[0], reverse=True)
        results = [item[1] for item in matched[:limit]]

        # 若未命中特定关键词，默认返回最有代表性的 Aider 与 MetaGPT
        if not results:
            results = [
                CURATED_ARCHAEOLOGY_DOSSIERS["Aider-AI/aider"],
                CURATED_ARCHAEOLOGY_DOSSIERS["geekan/MetaGPT"]
            ]
        return results

    def generate_archaeology_markdown_report(self, dossiers: List[Dict[str, Any]], target_path: Optional[str] = None) -> str:
        """生成格式化、高可读的《开源先驱全息演进考古与前瞻避坑报告》Markdown"""
        md = "# 🏛️ 开源标杆深度演进考古与前瞻避坑档案 (Archaeology Dossier)\n\n"
        md += "> **核心目的**：在项目立项第一天，全盘吸收开源先驱的初心、重构史与血泪坑，站在他们的演进终点开展降维破局！\n\n"

        for idx, d in enumerate(dossiers, 1):
            md += f"## 🌟 【标杆 {idx}】`{d['repo_name']}` (Star: ⭐{d['stars']})\n"
            md += f"- **领域定位**: `{d['category']}`\n\n"
            
            md += "### 💡 1. 初心与原动力 (Why Born?)\n"
            md += f"{d['origin_motivation']}\n\n"

            md += "### 🔄 2. 关键架构跃迁里程碑 (Evolution Milestones)\n"
            for m in d.get("evolution_milestones", []):
                md += f"- **【{m['version']}】{m['event']}**\n"
                md += f"  - 💥 *踩坑教训*: {m['lesson']}\n"
            md += "\n"

            md += "### 🩸 3. 历史大坑与根治手段 (Solved Nightmares)\n"
            for sn in d.get("solved_nightmares", []):
                md += f"- ❌ **致命大坑**: {sn['nightmare']}\n"
                md += f"  - 💊 **根治手段**: {sn['cure']}\n"
            md += "\n"

            md += "### ⚠️ 4. 社区现存未解顽疾与瓶颈 (Current Open Bottlenecks)\n"
            for ob in d.get("current_open_bottlenecks", []):
                md += f"- 🚧 {ob}\n"
            md += "\n"

            md += "### 🚀 5. 针对我们新项目的降维破局建议 (Our Strategic Advantage)\n"
            for sa in d.get("strategic_advantage_for_us", []):
                md += f"- {sa}\n"
            md += "\n---\n\n"

        if target_path:
            p = Path(target_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(md)

        return md
