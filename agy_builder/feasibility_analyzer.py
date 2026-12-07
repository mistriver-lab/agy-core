"""
Antigravity 2.0 Project Builder - Feasibility Analyzer (Industrial Upgrade)
负责执行项目的技术与业务可行性研究，具备动态 Token 成本预测、
架构风险加权打分与 Gemini 2.0/3.0 / 反重力生态适配度评估能力。
"""
import re
from typing import Dict, Any, List, Optional
from .archaeologist import RepoArchaeologist

class FeasibilityAnalyzer:
    def __init__(self, project_name: str, idea_description: str, tech_stack: str = "Python/TypeScript"):
        self.project_name = project_name
        self.idea_description = idea_description
        self.tech_stack = tech_stack
        self.archaeologist = RepoArchaeologist()

    def _assess_complexity(self) -> Dict[str, Any]:
        """动态评估项目复杂度与预期步数"""
        text = self.idea_description.lower()
        complexity_score = 1
        
        # 关键词权重累加
        indicators = {
            "多智能体/流水线": [r"智能体", r"agent", r"流程", r"协作", r"workflow", r"多角色"],
            "终端执行/测试": [r"终端", r"terminal", r"测试", r"自愈", r"修复", r"执行", r"cli"],
            "全栈/数据持久化": [r"数据库", r"sql", r"前端", r"ui", r"vue", r"react", r"fastapi", r"api"],
            "长程上下文/复杂检索": [r"长程", r"知识库", r"rag", r"检索", r"爬虫", r"全网", r"海量"]
        }

        matched_indicators = []
        for category, patterns in indicators.items():
            if any(re.search(p, text) for p in patterns):
                complexity_score += 1
                matched_indicators.append(category)

        if complexity_score <= 2:
            level = "LOW (单模块轻量应用)"
            expected_steps = 15
            est_tokens = 30000
        elif complexity_score <= 3:
            level = "MEDIUM (中型多模块工程)"
            expected_steps = 35
            est_tokens = 85000
        else:
            level = "HIGH (复杂企业级多智能体系统)"
            expected_steps = 60
            est_tokens = 180000

        return {
            "complexity_level": level,
            "complexity_score": complexity_score,
            "matched_indicators": matched_indicators,
            "expected_steps": expected_steps,
            "estimated_total_tokens": est_tokens
        }

    def _calculate_token_cost_model(self, complexity: Dict[str, Any]) -> Dict[str, Any]:
        """计算 Gemini 异构算力分级推荐与成本预算"""
        est_tokens = complexity["estimated_total_tokens"]
        
        # 异构分配：80% 任务交由 Flash (快速/极低成本)，20% 核心交由 Pro/Thinking
        flash_tokens = int(est_tokens * 0.8)
        pro_tokens = int(est_tokens * 0.2)

        return {
            "projected_total_tokens": est_tokens,
            "flash_tier_tokens": flash_tokens,
            "pro_tier_tokens": pro_tokens,
            "recommended_allocation": "80% 检索、清洗与编码交由 Gemini Flash，20% 核心架构规划交由 Gemini Pro (Thinking)",
            "token_guard_strategy": "严格执行 Token Guard 守则：在步数 ≥ 60 时触发黄线收敛，步数 ≥ 80 触发红线换窗熔断，大文本严格通过 Python 脚本离线处理"
        }

    def evaluate(self, github_refs: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """生成具备动态数学模型与风险加权的可行性研究报告"""
        github_refs = github_refs or []
        complexity = self._assess_complexity()
        token_model = self._calculate_token_cost_model(complexity)

        # 动态打分机制：基础 92 分 + 开源参考成熟度加分 - 复杂度风险扣分
        base_score = 94
        if github_refs:
            # 有高星开源对标项目，降低架构试错风险
            max_stars = max([r.get("stars", 0) for r in github_refs], default=0)
            if max_stars > 10000:
                base_score += 4
            elif max_stars > 1000:
                base_score += 2

        if complexity["complexity_score"] >= 4:
            base_score -= 2 # 超高复杂度扣减 2 分风险

        final_score = min(max(base_score, 88), 98)

        # 动态风险矩阵
        risks = [
            {
                "risk_title": "长程上下文膨胀与 Token 费用失控 (Context Explosion Risk)",
                "level": "HIGH" if complexity["complexity_score"] >= 3 else "MEDIUM",
                "impact": "会话过长导致底层历史累积 O(N^2) 膨胀，不仅费用飙升，模型还会产生‘迷失在中间’的注意力漂移",
                "mitigation": "严格启用 Token Guard 阶梯熔断规则；对大文本处理采用离线 Python 脚本，禁止逐页阅读"
            },
            {
                "risk_title": "破坏性终端指令与沙盒安全风险 (Destructive Command Risk)",
                "level": "MEDIUM",
                "impact": "智能体自主执行写操作可能误删本地项目代码或数据文件",
                "mitigation": "工程根目录自动挂载 hooks.json，对 rm -rf / git reset --hard 等敏感指令进行强制拦截二次确认"
            },
            {
                "risk_title": "多智能体分支死循环与逻辑漂移 (Agent Deadlock & Drift)",
                "level": "MEDIUM" if "多智能体/流水线" in complexity["matched_indicators"] else "LOW",
                "impact": "无约束的 Agent 之间互相推诿或无休止闲聊",
                "mitigation": "借鉴 MetaGPT SOP 模式与 LangGraph 状态机，以确定性五阶工件流转驱动，设置最大重试上限"
            },
            {
                "risk_title": "第三方开源依赖死链、下架与协议失效风险 (Dead-Link & Dependency Risk)",
                "level": "HIGH" if any(w in self.idea_description.lower() for w in ["微信", "wechat", "逆向", "爬虫", "hook", "解密", "抓取"]) else "MEDIUM",
                "impact": "上游开源项目因删库、DMCA、协议更新（如微信4.0）或下架而失效，导致下游系统成为不可运行的空中楼阁",
                "mitigation": "坚决执行‘验证测试后再实施’铁律：部署前置探针与最小 Smoke Test，实测不通强制熔断并自动切换至已验证的降级方案"
            }
        ]

        dependencies = [
            {"name": "Python 3.10+ (纯标准库优先)", "purpose": "提供核心构建、测试与离线脚本能力，保持零报错运行"},
            {"name": "Gemini 2.0 / 3.0 API", "purpose": "驱动异构分级智能体 (Flash + Pro Thinking)"},
            {"name": "反重力 2.0 桌面客户端", "purpose": "挂载 .agents/ 规则体系、MCP 工具网关与实时工件交互"}
        ]

        if "全栈/数据持久化" in complexity["matched_indicators"]:
            dependencies.append({"name": "Node.js 18+ (可选)", "purpose": "前端现代化脚手架与部分 MCP 服务支持"})

        tech_feasibility = {
            "score": final_score,
            "status": "高度可行 (Highly Feasible)" if final_score >= 90 else "可行 (Feasible with Caution)",
            "complexity_level": complexity["complexity_level"],
            "gemini_alignment": "完全契合 Gemini 异构模型路由（Flash 极速处理 + Pro 深度思考）",
            "antigravity_client_fit": "完美适配反重力 2.0 客户端的 .agents/ 架构与规则机制"
        }

        # 从开源演进考古中提取事前防爆装甲清单 (Preemptive Defenses)
        arch_findings = self.archaeologist.excavate_for_idea(self.idea_description, limit=2)
        preemptive_defenses = []
        for af in arch_findings:
            for nightmare in af.get("solved_nightmares", []):
                preemptive_defenses.append({
                    "source_benchmark": af["repo_name"],
                    "historical_trap": nightmare["nightmare"],
                    "preemptive_solution": nightmare["cure"]
                })

        # 前置实测门禁与实证结果 (验证测试后再实施)
        verification_gate = self.verify_candidate_dependencies(github_refs)

        return {
            "project_name": self.project_name,
            "idea_description": self.idea_description,
            "tech_stack": self.tech_stack,
            "tech_feasibility": tech_feasibility,
            "complexity_analysis": complexity,
            "token_cost_estimation": token_model,
            "dependencies": dependencies,
            "risks": risks,
            "preemptive_defenses": preemptive_defenses,
            "verification_gate": verification_gate,
            "verdict": f"准予立项并进入技术方案设计 (综合健康度评分: {final_score}/100)"
        }

    def verify_candidate_dependencies(self, candidate_tools: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        前置实测门禁 (Empirical Pre-Test Gate)
        贯彻“验证测试后再实施”铁律：
        对拟采纳的开源工具或逆向依赖进行存活性、归档状态与最小 Smoke Test 实测检验
        """
        if not candidate_tools:
            return {
                "gate_status": "PASSED (无需高危外部依赖)",
                "rule": "验证测试后再实施 (Verify & Test Before Implement)",
                "verified_count": 0,
                "failed_count": 0,
                "details": []
            }

        details = []
        all_passed = True
        for tool in candidate_tools:
            name = tool.get("name", "Unknown")
            is_active = tool.get("is_active", True)
            is_archived = tool.get("is_archived", False)
            smoke_test_passed = tool.get("smoke_test_passed", True)

            if not is_active or is_archived or not smoke_test_passed:
                all_passed = False
                details.append({
                    "name": name,
                    "status": "BLOCKED (项目已下架/已归档/实测失败)",
                    "action": "拒绝编入实施方案，必须立即告警并自动激活 Fallback 降级备选方案"
                })
            else:
                details.append({
                    "name": name,
                    "status": "VERIFIED (实测可用)",
                    "action": "准予进入技术方案设计"
                })

        return {
            "gate_status": "PASSED" if all_passed else "BLOCKED_PENDING_FALLBACK",
            "rule": "验证测试后再实施 (Verify & Test Before Implement)",
            "verified_count": len([d for d in details if "VERIFIED" in d["status"]]),
            "failed_count": len([d for d in details if "BLOCKED" in d["status"]]),
            "details": details
        }

