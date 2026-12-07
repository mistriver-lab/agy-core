"""
Antigravity 2.0 Project Builder - GitHub Open Source Knowledge Base & Memory (Industrial Upgrade)
持久化固化、记忆与复用从全球顶级 AI 软件工程 (AI SE) 与系统开源项目中提炼的精华架构、设计模式与避坑宝典。
"""
import os
import json
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

DEFAULT_AI_SE_KNOWLEDGE_GEMS: List[Dict[str, Any]] = [
    {
        "repo_name": "geekan/MetaGPT",
        "category": "多智能体协同流水线 (SOP)",
        "primitive_id": "orchestration",
        "stars": 46500,
        "core_gems": [
            "将人类软件公司的 SOP (标准作业程序) 固化为智能体状态机流转",
            "严格依赖结构化 PRD、系统架构图与任务拆解工件 (Artifacts) 逐级传递",
            "发布-订阅 (Pub-Sub) 消息总线解耦多角色协同通信"
        ],
        "pitfalls_avoided": [
            "避免单智能体端到端生成时出现的指令遗忘与注意力漂移",
            "避免无状态自由闲聊导致的 Token 严重浪费"
        ],
        "recommended_for": ["universal-agent-starter", "five-stage-pipeline"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "princeton-nlp/SWE-agent",
        "category": "终端自愈与 ACI 界面 (Autonomous SWE)",
        "primitive_id": "execution_aci",
        "stars": 14500,
        "core_gems": [
            "专门面向 LLM 设计的 Agent-Computer Interface (ACI) 终端命令与返回裁剪",
            "基于文件行号切片查看与精准局部替换 (避免重写全量代码引发语法灾难)",
            "实时将终端报错/测试失败信息反向注入上下文，形成自愈反馈闭环"
        ],
        "pitfalls_avoided": [
            "避免重写整个大文件造成上下文爆仓或漏掉已有方法",
            "避免盲目重复执行同一失败命令导致的无限死循环"
        ],
        "recommended_for": ["terminal-bench", "auto-repair-engine"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "Aider-AI/aider",
        "category": "工作区原生浸入与 Diff 补丁 (In-Repo Native)",
        "primitive_id": "in_repo_native",
        "stars": 26000,
        "core_gems": [
            "基于 Tree-sitter 提取代码库拓扑地图 (Repo Map)，以极高压缩比塞入上下文",
            "高鲁棒性统一 Diff 补丁语法，毫秒级应用局部变更",
            "自动 Git 变更快照与 Commit 追踪，随时支持原子级回滚"
        ],
        "pitfalls_avoided": [
            "避免无脑将全仓库文件灌入 Prompt 导致几轮就消耗几十万 Token",
            "避免修改代码时误删未修改函数的实现细节"
        ],
        "recommended_for": ["agent-workspace", "diff-manager"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "All-Hands-AI/OpenHands",
        "category": "沙盒安全与事件驱动开发 (Sandbox Execution)",
        "primitive_id": "execution_aci",
        "stars": 41000,
        "core_gems": [
            "基于事件流 (Event-stream) 的观察-思考-行动 (Observe-Think-Act) 状态机",
            "宿主环境与命令执行的沙盒化安全隔离及危险命令预拦截",
            "结合终端反馈与多模态快照进行多轮验证"
        ],
        "pitfalls_avoided": [
            "避免 LLM 误执行 rm -rf / DROP TABLE 等破坏性致命指令",
            "避免异步执行状态不同步引发的脏状态残留"
        ],
        "recommended_for": ["secure-sandbox", "autonomous-coder"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "microsoft/LLMLingua",
        "category": "Token 熔断与长上下文压缩防御 (Cost Guard)",
        "primitive_id": "token_guard_context",
        "stars": 6500,
        "core_gems": [
            "双层感知压缩算法，在保留 90%+ 语义的前提下削减 50%-80% Token 消耗",
            "脚本离线数据清洗替代肉眼全文本遍历",
            "多轮对话历史阶梯警报与高水位主动熔断换窗机制"
        ],
        "pitfalls_avoided": [
            "彻底遏制长程会话 O(N^2) 底层上下文几何膨胀",
            "避免模型在超长无用历史中产生‘迷失在中间 (Lost in the Middle)’的幻觉"
        ],
        "recommended_for": ["token-guard", "long-context-agent"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "langchain-ai/langgraph",
        "category": "确定性有向状态图与人在回路 (StateGraph)",
        "primitive_id": "orchestration",
        "stars": 19000,
        "core_gems": [
            "以有向状态图 (StateGraph) 严格控制智能体路由、循环重试与收敛条件",
            "人在回路 (Human-in-the-loop) 动态暂停与工件交互确认点",
            "完整的状态持久化检查点 (Checkpointer) 支持执行时间旅行回放"
        ],
        "pitfalls_avoided": [
            "避免不可控的纯自主 Agent 陷入逻辑游荡死循环",
            "避免关键重大决策未经人类确认擅自执行"
        ],
        "recommended_for": ["agentic-workflow", "human-in-the-loop"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "modelcontextprotocol/servers",
        "category": "MCP 工具集成与网关协议 (Tooling Protocol)",
        "primitive_id": "tools_protocols",
        "stars": 18000,
        "core_gems": [
            "统一遵循 JSON-RPC 2.0 协议暴露受控的工具集与资源",
            "使用 Stdio 与 SSE 两种通信管道实现客户端与外部工具解耦",
            "严格的沙箱与受限文件系统路径边界控制"
        ],
        "pitfalls_avoided": [
            "避免为每个新工具重复造不同的 API 轮子",
            "避免工具执行逻辑与主控逻辑强耦合导致系统崩溃"
        ],
        "recommended_for": ["universal-agent-starter", "mcp-tools"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "tiangolo/fastapi",
        "category": "现代异步后端架构 (Backend API)",
        "primitive_id": "web_api",
        "stars": 82000,
        "core_gems": [
            "采用 Lifespan Context Manager 管理应用生命周期与资源释放",
            "使用 Pydantic v2 BaseModel 实现强类型入参出参校验与自动 OpenAPI 文档生成",
            "依赖注入系统 (Depends) 降低模块间耦合度"
        ],
        "pitfalls_avoided": [
            "避免无类型标注造成的隐式类型转换运行时异常",
            "避免全局变量污染和未释放的连接池泄露"
        ],
        "recommended_for": ["fullstack-web", "api-designer"],
        "learned_at": "2026-09-01"
    },
    {
        "repo_name": "INK-Q/agy-fast",
        "category": "Antigravity 低延迟与上下文卫生治理 (Latency & Context Hygiene)",
        "primitive_id": "token_guard_context",
        "stars": None,
        "core_gems": [
            "多语言符号行号大纲先行 + 本地白名单 read_file 精准切片，避免大文件盲读膨胀上下文",
            "长程会话隔离多模态截图至子代理，规避 KV-Cache 引发的 3~7 倍 TTFT 悬崖",
            "控制相邻轮次间隔 <60 秒保鲜 Prompt Cache，减少单工具碎片轮次降低 TTFT 固定税"
        ],
        "pitfalls_avoided": [
            "避免在 >180k 上下文中直接连读多张截图造成每轮首字等待暴增至 40~97 秒",
            "避免盲目整文件读取导致上下文体积膨胀与缓存频繁失效"
        ],
        "recommended_for": ["token-guard", "doc-inspector", "session-prober"],
        "learned_at": "2026-11-20"
    }
]

class GitHubKnowledgeBase:
    def __init__(self, storage_path: Optional[str] = None):
        if storage_path:
            self.storage_file = Path(storage_path)
        else:
            self.storage_file = Path(__file__).resolve().parent.parent / ".agents" / "knowledge" / "github_best_practices.json"
        self.storage_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.storage_file.exists():
            self._init_default_knowledge()
        else:
            # 自动升级补全经典流派，确保已有数据也能无损扩展
            self._ensure_ai_se_pillars()

    def _init_default_knowledge(self):
        """初始化预置的全球顶级 AI SE 开源项目精华库"""
        with open(self.storage_file, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_AI_SE_KNOWLEDGE_GEMS, f, indent=2, ensure_ascii=False)

    def _ensure_ai_se_pillars(self):
        """确保知识库中始终包含完整的 AI SE 核心流派"""
        current = self.load_knowledge()
        existing_names = {k.get("repo_name") for k in current}
        updated = False
        for pillar in DEFAULT_AI_SE_KNOWLEDGE_GEMS:
            if pillar["repo_name"] not in existing_names:
                current.append(pillar)
                updated = True
        if updated:
            with open(self.storage_file, "w", encoding="utf-8") as f:
                json.dump(current, f, indent=2, ensure_ascii=False)

    def load_knowledge(self) -> List[Dict[str, Any]]:
        """读取沉淀的开源项目精华知识库"""
        if not self.storage_file.exists():
            self._init_default_knowledge()
        try:
            with open(self.storage_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def find_by_primitive(self, primitive_id: str) -> List[Dict[str, Any]]:
        """依据技术积木 ID 检索匹配的开源项目范式"""
        knowledge = self.load_knowledge()
        return [k for k in knowledge if k.get("primitive_id") == primitive_id]

    def get_pitfalls_avoidance(self, repo_or_category: str) -> List[str]:
        """获取指定开源项目或领域的经典避坑指南"""
        knowledge = self.load_knowledge()
        target = repo_or_category.lower()
        pitfalls = []
        for k in knowledge:
            if target in k.get("repo_name", "").lower() or target in k.get("category", "").lower():
                pitfalls.extend(k.get("pitfalls_avoided", []))
        return pitfalls

    def remember_repo_gems(self, repo_name: str, category: str, gems: List[str], recommended_for: List[str] = None, pitfalls: List[str] = None):
        """将新调研到的 GitHub 优秀项目亮点持久化记忆至知识库"""
        knowledge = self.load_knowledge()
        
        existing = next((k for k in knowledge if k.get("repo_name") == repo_name), None)
        if existing:
            current_gems = list(dict.fromkeys(existing.get("core_gems", []) + gems))
            existing["core_gems"] = current_gems
            if pitfalls:
                current_pitfalls = list(dict.fromkeys(existing.get("pitfalls_avoided", []) + pitfalls))
                existing["pitfalls_avoided"] = current_pitfalls
            existing["learned_at"] = time.strftime("%Y-%m-%d")
        else:
            knowledge.append({
                "repo_name": repo_name,
                "category": category,
                "core_gems": gems,
                "pitfalls_avoided": pitfalls or [],
                "recommended_for": recommended_for or [],
                "learned_at": time.strftime("%Y-%m-%d")
            })

        with open(self.storage_file, "w", encoding="utf-8") as f:
            json.dump(knowledge, f, indent=2, ensure_ascii=False)

    def export_markdown_report(self, target_path: str):
        """将沉淀的知识库导出为高可视化 Markdown 架构与避坑报告"""
        knowledge = self.load_knowledge()
        md = "# 📚 全球 AI 软件工程 (AI SE) 顶级开源项目架构与避坑知识库\n\n"
        md += "> 本工程已深度沉淀全球公认的 AI 原生工程架构范式与真实落地经验：\n\n"

        for k in knowledge:
            stars_badge = f"⭐ {k.get('stars', 'N/A')}" if k.get('stars') else ""
            md += f"## 🌟 [{k.get('repo_name')}] `{stars_badge}`\n"
            md += f"- **领域与分类**: `{k.get('category')}`\n"
            md += f"- **沉淀时间**: `{k.get('learned_at')}`\n"
            md += f"- **核心架构模式 (Core Gems)**:\n"
            for g in k.get("core_gems", []):
                md += f"  - 💡 {g}\n"
            if k.get("pitfalls_avoided"):
                md += f"- **规避的致命缺陷 (Pitfalls Avoided)**:\n"
                for p in k.get("pitfalls_avoided", []):
                    md += f"  - 🛡️ {p}\n"
            md += "\n"

        target = Path(target_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(md)
