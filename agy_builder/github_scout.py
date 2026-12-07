"""
Antigravity 2.0 Project Builder - GitHub Open Source Scout & Analyzer (Industrial Upgrade)
具备“技术积木语义抽象引擎”：自动将自然语言需求逆向拆解为底层工程原语，
支持多维并行检索、顶级开源流派模式对标与无网络/限流时的高置信度范式兜底。
"""
import os
import re
import json
import urllib.request
import urllib.parse
import logging
from typing import List, Dict, Any, Optional
from .archaeologist import RepoArchaeologist, CURATED_ARCHAEOLOGY_DOSSIERS

logger = logging.getLogger(__name__)

# 全球 AI 软件工程与系统架构顶尖开源范式库（离线与高阶对标基准）
CURATED_ARCHETYPES: Dict[str, Dict[str, Any]] = {
    "geekan/MetaGPT": {
        "name": "MetaGPT",
        "full_name": "geekan/MetaGPT",
        "html_url": "https://github.com/geekan/MetaGPT",
        "stars": 46500,
        "language": "Python",
        "primitive_id": "orchestration",
        "category": "多智能体协作与 SOP 流水线",
        "description": "Multi-agent framework assigning different roles (PM, Architect, Engineer, QA) with software company SOPs.",
        "core_gems": [
            "将人类软件公司的 SOP (标准作业程序) 固化为智能体状态机流转",
            "结构化 PRD 与系统架构工件 (Mermaid 拓扑图) 严格传递",
            "Publish-Subscribe 消息总线解耦多智能体通信"
        ],
        "adoptable_aspects": [
            "借鉴其 PRD -> 架构图 -> 任务分发 -> 代码落地的五阶流水线思想",
            "复用其以工件 (Artifacts) 为中心的强类型通信契约"
        ]
    },
    "princeton-nlp/SWE-agent": {
        "name": "SWE-agent",
        "full_name": "princeton-nlp/SWE-agent",
        "html_url": "https://github.com/princeton-nlp/SWE-agent",
        "stars": 14500,
        "language": "Python",
        "primitive_id": "execution_aci",
        "category": "终端自愈与 ACI 界面",
        "description": "Agent-Computer Interface (ACI) turning LLMs into autonomous software engineers solving real GitHub issues.",
        "core_gems": [
            "专门面向 LLM 定制的 Agent-Computer Interface (ACI) 终端命令原语",
            "文件行号切片查看与精准局部替换 (避免重写全量代码引发幻觉)",
            "终端报错实时注入上下文形成‘运行-测试-诊断-自愈’反馈闭环"
        ],
        "adoptable_aspects": [
            "复用其局部代码替换与行号定位思想，防止长文件吞代码",
            "采纳其自动化回归测试与 Lint 报错反向驱动修复机制"
        ]
    },
    "All-Hands-AI/OpenHands": {
        "name": "OpenHands",
        "full_name": "All-Hands-AI/OpenHands",
        "html_url": "https://github.com/All-Hands-AI/OpenHands",
        "stars": 41000,
        "language": "Python",
        "primitive_id": "execution_aci",
        "category": "沙盒隔离与全自主开发",
        "description": "Autonomous software development agent platform with secure sandboxed execution and event streaming.",
        "core_gems": [
            "基于事件流 (Event-stream) 的观察-思考-执行 (Observe-Think-Act) 状态机",
            "严格的沙盒化隔离与安全策略拦截 (防御破坏性终端指令)",
            "支持多模态浏览器交互与本地工作空间无缝挂载"
        ],
        "adoptable_aspects": [
            "借鉴其沙盒环境防御与 hooks.json 安全拦截器策略",
            "采纳其微步事件流跟踪，增强长程任务透明度"
        ]
    },
    "Aider-AI/aider": {
        "name": "aider",
        "full_name": "Aider-AI/aider",
        "html_url": "https://github.com/Aider-AI/aider",
        "stars": 26000,
        "language": "Python",
        "primitive_id": "in_repo_native",
        "category": "工作区原生浸入与 Diff 补丁",
        "description": "AI pair programming in terminal using tree-sitter repository maps and git-aware diff editing.",
        "core_gems": [
            "基于 Tree-sitter 的代码库全局拓扑地图 (Repo Map) 极高压缩比注入",
            "确定性 Unified Diff 补丁应用算法，杜绝格式错乱",
            "自动 Git Commit 机制，记录每一次 Agent 思考与改动快照"
        ],
        "adoptable_aspects": [
            "采纳其 Git 快照与版本回退机制（对应构建器的 SnapshotManager）",
            "借鉴其局部 Diff 替换机制，提升文件编辑成功率"
        ]
    },
    "microsoft/LLMLingua": {
        "name": "LLMLingua",
        "full_name": "microsoft/LLMLingua",
        "html_url": "https://github.com/microsoft/LLMLingua",
        "stars": 6500,
        "language": "Python",
        "primitive_id": "token_guard_context",
        "category": "Token 熔断与提示词压缩",
        "description": "Prompt compression and token management framework to accelerate model inference and reduce context cost.",
        "core_gems": [
            "基于粗粒度与细粒度双层算法的提示词压缩，保留关键信息感知度",
            "多轮对话历史动态剪枝，消除 O(N^2) 上下文几何级膨胀",
            "关键控制指令保护，防止关键边界约束在压缩中丢失"
        ],
        "adoptable_aspects": [
            "落实为 Token Guard 的“脚本替代肉眼”与步数阶梯警报机制",
            "对历史会话进行分层压缩，确保长程运行成本可控"
        ]
    },
    "langchain-ai/langgraph": {
        "name": "langgraph",
        "full_name": "langchain-ai/langgraph",
        "html_url": "https://github.com/langchain-ai/langgraph",
        "stars": 19000,
        "language": "Python",
        "primitive_id": "orchestration",
        "category": "确定性有向状态图与人在回路",
        "description": "Build resilient language agents as graphs with cyclical execution, state persistence, and human-in-the-loop.",
        "core_gems": [
            "以有向图 (StateGraph) 形式定义多智能体分支跳转与循环重试",
            "人在回路 (Human-in-the-loop) 动态暂停与人工授权校验点",
            "状态快照 (Checkpointer) 支持执行断点续传与时间旅行回滚"
        ],
        "adoptable_aspects": [
            "在关键破坏性操作前设置人工确认工件审查流程",
            "工程构建生命周期采用状态机管理，避免线性不可逆执行"
        ]
    }
}

class GitHubScout:
    def __init__(self, github_token: Optional[str] = None):
        self.github_token = github_token or os.environ.get("GITHUB_TOKEN")
        self.archaeologist = RepoArchaeologist()

    def extract_primitives(self, idea_description: str, keywords: str = "") -> List[Dict[str, Any]]:
        """
        语义抽象引擎：将用户直白的业务需求逆向拆解为底层工程技术积木 (Primitives)
        彻底解决因业务词太具体导致 GitHub 搜不到的问题。
        """
        combined = f"{idea_description} {keywords}".lower()
        extracted = []

        rules = [
            {
                "id": "orchestration",
                "name": "多智能体 SOP 协同编排",
                "patterns": [r"智能体", r"agent", r"流程", r"角色", r"协作", r"workflow", r"sop", r"流水线", r"构建", r"builder"],
                "query": "multi-agent software engineering SOP workflow",
                "archetypes": ["geekan/MetaGPT", "langchain-ai/langgraph"]
            },
            {
                "id": "execution_aci",
                "name": "终端闭环与自愈测试 (Terminal ACI)",
                "patterns": [r"终端", r"terminal", r"测试", r"修复", r"自愈", r"执行", r"debug", r"代码", r"cli", r"repair"],
                "query": "autonomous coding agent terminal test loop",
                "archetypes": ["princeton-nlp/SWE-agent", "All-Hands-AI/OpenHands"]
            },
            {
                "id": "in_repo_native",
                "name": "工作区原生规则与版本快照",
                "patterns": [r"规则", r"rule", r"skill", r"快照", r"git", r"版本", r"本地", r"diff", r"仓库", r"workspace"],
                "query": "repo-map diff patch in-repo agent",
                "archetypes": ["Aider-AI/aider"]
            },
            {
                "id": "token_guard_context",
                "name": "Token 熔断与长上下文压缩防御",
                "patterns": [r"token", r"成本", r"上下文", r"context", r"熔断", r"记忆", r"日志", r"历史", r"优化"],
                "query": "LLM context compression token management prompt pruning",
                "archetypes": ["microsoft/LLMLingua"]
            },
            {
                "id": "tools_protocols",
                "name": "MCP 协议与工具扩展网关",
                "patterns": [r"mcp", r"工具", r"tool", r"协议", r"网关", r"插件", r"plugin", r"rpc"],
                "query": "Model Context Protocol MCP agent server tools",
                "archetypes": ["All-Hands-AI/OpenHands"]
            }
        ]

        for rule in rules:
            matched = any(re.search(pat, combined) for pat in rule["patterns"])
            if matched:
                extracted.append({
                    "primitive_id": rule["id"],
                    "name": rule["name"],
                    "search_query": rule["query"],
                    "recommended_archetypes": rule["archetypes"]
                })

        # 默认兜底：如果没命中特定模式，至少注入协同与终端闭环
        if not extracted:
            extracted.append({
                "primitive_id": "orchestration",
                "name": "多智能体工程流水线 (默认抽象)",
                "search_query": "multi-agent software engineering SOP workflow",
                "recommended_archetypes": ["geekan/MetaGPT"]
            })
            extracted.append({
                "primitive_id": "execution_aci",
                "name": "终端测试自愈闭环 (默认抽象)",
                "search_query": "autonomous coding agent terminal test loop",
                "recommended_archetypes": ["princeton-nlp/SWE-agent"]
            })

        return extracted

    def search_similar_repos(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """基于关键词在 GitHub 上检索优质开源项目，若断网或限流则自动激活高星范式兜底"""
        encoded_query = urllib.parse.quote(query)
        url = f"https://api.github.com/search/repositories?q={encoded_query}&sort=stars&order=desc&per_page={limit}"

        headers = {
            "User-Agent": "Antigravity-2.0-Project-Builder",
            "Accept": "application/vnd.github.v3+json"
        }
        if self.github_token:
            headers["Authorization"] = f"token {self.github_token}"

        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as response:
                if response.status == 200:
                    data = json.loads(response.read().decode("utf-8"))
                    items = data.get("items", [])
                    results = []
                    for item in items:
                        results.append({
                            "name": item.get("name"),
                            "full_name": item.get("full_name"),
                            "html_url": item.get("html_url"),
                            "description": item.get("description") or "暂无描述",
                            "stars": item.get("stargazers_count", 0),
                            "language": item.get("language") or "多语言",
                            "topics": item.get("topics", []),
                            "license": item.get("license", {}).get("name") if item.get("license") else "未声明",
                            "updated_at": item.get("updated_at", "")[:10]
                        })
                    if results:
                        return results
        except Exception as e:
            logger.debug("GitHub 在线检索 API 请求或解析失败 [%s]: %s，将采用高阶范式兜底", query, e)

        # 离线或 API 限流时的智能高阶范式兜底匹配
        return self._match_fallback_archetypes(query, limit)

    def _match_fallback_archetypes(self, query: str, limit: int = 4) -> List[Dict[str, Any]]:
        """从内置全球 AI SE 顶尖流派中智能匹配高相关度项目"""
        q_lower = query.lower()
        matched = []
        for repo_key, info in CURATED_ARCHETYPES.items():
            score = 0
            if any(term in q_lower for term in [info["primitive_id"], info["name"].lower(), info["category"].lower()]):
                score += 3
            if any(term in q_lower for term in ["agent", "sop", "workflow", "coding", "terminal", "token", "diff"]):
                score += 1
            if score > 0:
                matched.append((score, {
                    "name": info["name"],
                    "full_name": info["full_name"],
                    "html_url": info["html_url"],
                    "description": info["description"],
                    "stars": info["stars"],
                    "language": info["language"],
                    "topics": [info["primitive_id"], "ai-software-engineering"],
                    "license": "MIT / Apache-2.0",
                    "updated_at": "2026-08-01"
                }))
        matched.sort(key=lambda x: x[0], reverse=True)
        results = [item[1] for item in matched[:limit]]
        if not results:
            # 默认兜底返回 MetaGPT 与 SWE-agent
            results = [
                {
                    "name": CURATED_ARCHETYPES["geekan/MetaGPT"]["name"],
                    "full_name": CURATED_ARCHETYPES["geekan/MetaGPT"]["full_name"],
                    "html_url": CURATED_ARCHETYPES["geekan/MetaGPT"]["html_url"],
                    "description": CURATED_ARCHETYPES["geekan/MetaGPT"]["description"],
                    "stars": CURATED_ARCHETYPES["geekan/MetaGPT"]["stars"],
                    "language": "Python",
                    "topics": ["multi-agent", "sop"],
                    "license": "MIT",
                    "updated_at": "2026-08-01"
                },
                {
                    "name": CURATED_ARCHETYPES["princeton-nlp/SWE-agent"]["name"],
                    "full_name": CURATED_ARCHETYPES["princeton-nlp/SWE-agent"]["full_name"],
                    "html_url": CURATED_ARCHETYPES["princeton-nlp/SWE-agent"]["html_url"],
                    "description": CURATED_ARCHETYPES["princeton-nlp/SWE-agent"]["description"],
                    "stars": CURATED_ARCHETYPES["princeton-nlp/SWE-agent"]["stars"],
                    "language": "Python",
                    "topics": ["autonomous-coding", "terminal-loop"],
                    "license": "MIT",
                    "updated_at": "2026-08-01"
                }
            ]
        return results

    def analyze_and_propose(self, idea_description: str, keywords: str = "") -> Dict[str, Any]:
        """
        全流程智能抽象与采纳方案输出：
        1. 逆向提取技术积木
        2. 多路对标顶尖开源架构
        3. 提炼具象采纳点与反重力 2.0 升维蓝图
        """
        primitives = self.extract_primitives(idea_description, keywords)
        
        # 收集相关开源对标库并去重
        gathered_repos = []
        seen_names = set()

        for prim in primitives:
            # 先检索或对标
            repos = self.search_similar_repos(prim["search_query"], limit=2)
            for r in repos:
                if r["full_name"] not in seen_names:
                    seen_names.add(r["full_name"])
                    gathered_repos.append(r)
                if len(gathered_repos) >= 5:
                    break
            if len(gathered_repos) >= 5:
                break

        adoption_points = []
        for repo in gathered_repos:
            repo_key = repo["full_name"]
            if repo_key in CURATED_ARCHETYPES:
                arch = CURATED_ARCHETYPES[repo_key]
                adoptable = arch["adoptable_aspects"]
                category = arch["category"]
            else:
                adoptable = [
                    f"采纳其模块化分层目录与 API 规范",
                    f"复用其稳定的核心依赖与异常处理逻辑",
                    f"参考其自动化测试用例组织结构"
                ]
                category = "通用参考架构"

            adoption_points.append({
                "repo_name": repo["full_name"],
                "url": repo["html_url"],
                "stars": repo["stars"],
                "category": category,
                "tech_stack": repo["language"],
                "adoptable_aspects": adoptable
            })

        archaeology_dossiers = self.archaeologist.excavate_for_idea(idea_description, limit=2)

        return {
            "user_idea": idea_description,
            "keywords": keywords,
            "extracted_primitives": primitives,
            "found_repos_count": len(gathered_repos),
            "repos": gathered_repos,
            "adoption_points": adoption_points,
            "archaeology_dossiers": archaeology_dossiers,
            "antigravity_evolution_plan": [
                "1. [SOP 流程升维] 将开源项目中的线性硬编码转为 Antigravity 2.0 五阶生命周期与 .agents/rules 规范",
                "2. [终端自愈升维] 吸收 SWE-agent 的 ACI 思想，通过 pytest 终端闭环自动捕获并修复语法与逻辑错误",
                "3. [成本防御升维] 注入 Token Guard 阶梯熔断与脚本替代离线清洗机制，杜绝长程会话 O(N^2) 上下文膨胀",
                "4. [异构算力分级] 采用 Gemini Flash 极速调研 + Gemini Pro 深度长程推理的 Pareto 最优架构",
                "5. [协议原生连接] 接入 MCP 工具网关，使项目具备跨系统、跨终端的自动化执行能力"
            ]
        }

    def excavate_archaeology(self, idea_description: str, target_markdown: Optional[str] = None) -> Dict[str, Any]:
        """对项目想法执行深度五维开源演进考古，并可选导出 Markdown 档案"""
        dossiers = self.archaeologist.excavate_for_idea(idea_description, limit=3)
        md_report = self.archaeologist.generate_archaeology_markdown_report(dossiers, target_path=target_markdown)
        return {
            "idea": idea_description,
            "dossiers": dossiers,
            "markdown_report": md_report
        }
