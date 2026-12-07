"""
Antigravity 2.0 Project Builder - Runtime Log Analyzer & Diagnostic Engine
负责深度扫描目标工程的运行记录、会话轨迹 (Transcripts) 与错误日志，输出升级建议
"""
import os
import json
import re
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from .templates_registry import AVAILABLE_SKILLS, AVAILABLE_MCPS

logger = logging.getLogger(__name__)

class LogAnalyzer:
    def __init__(self, project_path: str, brain_dir: Optional[Path] = None):
        self.project_path = Path(project_path).resolve()
        if brain_dir:
            self.brain_dir = Path(brain_dir).resolve()
        else:
            self.brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"

    @staticmethod
    def sanitize_and_truncate_traceback(text: str, max_head_lines: int = 15, max_tail_lines: int = 15) -> str:
        """
        SWE-agent 启示：Traceback 智能裁剪器
        仅针对包含 Traceback 异常堆栈的超长报错进行首尾裁剪，避免冗余堆栈冲刷上下文；
        普通日志与会话记录保留完整语义。
        """
        if "Traceback (most recent call last):" not in text and "Traceback:" not in text and "SyntaxError" not in text:
            return text

        lines = text.splitlines()
        if len(lines) <= (max_head_lines + max_tail_lines):
            return text
        omitted_count = len(lines) - (max_head_lines + max_tail_lines)
        truncated = lines[:max_head_lines] + [f"\n... [SWE-agent 启示：已截断中间 {omitted_count} 行冗余堆栈，保留首尾关键因果] ...\n"] + lines[-max_tail_lines:]
        return "\n".join(truncated)

    def _read_and_filter_log_file(self, file_path: Path, max_chars: int = 150000) -> str:
        """流式读取日志并过滤关键错误信息，避免超大日志撑爆内存"""
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as lf:
                content = lf.read(max_chars)
                return self.sanitize_and_truncate_traceback(content)
        except Exception:
            return ""

    def analyze(self) -> Dict[str, Any]:
        """扫描项目运行记录与结构健康度，输出诊断报告"""
        if not self.project_path.exists():
            raise FileNotFoundError(f"项目目录不存在: {self.project_path}")

        issues = []
        suggested_skills = set()
        suggested_mcps = set()
        suggested_rules = []
        scanned_files = []

        # 1. 检查基础反重力规范文件是否存在
        agents_dir = self.project_path / ".agents"
        gemini_rule_path = agents_dir / "rules" / "GEMINI.md"
        mcp_path = agents_dir / "mcp_config.json"
        hooks_path = agents_dir / "hooks.json"

        existing_skills = set()
        if (agents_dir / "skills").exists():
            existing_skills = {d.name for d in (agents_dir / "skills").iterdir() if d.is_dir()}

        existing_mcps = set()
        if mcp_path.exists():
            try:
                with open(mcp_path, "r", encoding="utf-8") as f:
                    mcp_json = json.load(f)
                    existing_mcps = set(mcp_json.get("mcpServers", {}).keys())
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("解析 mcp_config.json 失败 [%s]: %s", mcp_path, e)
                issues.append({
                    "level": "HIGH",
                    "category": "语法损坏",
                    "title": "mcp_config.json 格式破损",
                    "description": f"无法正确解析 MCP 网关配置: {str(e)}",
                    "solution": "修复 JSON 语法或使用构建器重置标准骨架"
                })

        if not gemini_rule_path.exists():
            issues.append({
                "level": "HIGH",
                "category": "规范缺失",
                "title": "缺失 GEMINI.md 核心准则",
                "description": "未发现 .agents/rules/GEMINI.md，智能体可能缺乏全局行为约束与思考模式引导。",
                "solution": "自动注入 Gemini 2.0/3.0 深度思考与工件输出准则"
            })
            suggested_rules.append("强制开启 planning_mode 并规范 Mermaid 与 KaTeX 工件渲染")

        # 检查是否包含已废弃的 workflows
        workflows_dir = agents_dir / "workflows"
        if workflows_dir.exists():
            legacy_wfs = list(workflows_dir.glob("*.md"))
            if legacy_wfs:
                issues.append({
                    "level": "MEDIUM",
                    "category": "机制废弃",
                    "title": f"检测到 {len(legacy_wfs)} 个已废弃的 Legacy Workflows",
                    "description": "反重力 2.0 官方已废弃 .agents/workflows 机制，推荐全面迁移为支持 Slash 命令与多文件能力的 Skills。",
                    "solution": "使用构建器一键将 workflows/*.md 迁移至 skills/<name>/SKILL.md 并备份原文件"
                })

        # 检查 hooks.json 是否为 Antigravity 2.0 官方规范
        if hooks_path.exists():
            try:
                hooks_data = json.loads(hooks_path.read_text(encoding="utf-8"))
                is_v2 = any(isinstance(v, dict) and any(k in v for k in ["PreToolUse", "PostToolUse", "Stop"]) for v in hooks_data.values())
                if not is_v2 and "hooks" in hooks_data:
                    issues.append({
                        "level": "HIGH",
                        "category": "协议断层",
                        "title": "hooks.json 仍在使用非标旧格式",
                        "description": "检测到 hooks.json 采用旧版 preToolExecution，反重力 2.0 无法识别，需升级至 PreToolUse/PostToolUse 官方 JSON 协议。",
                        "solution": "一键升级为 Antigravity 2.0 官方 Hooks 标准"
                    })
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("解析 hooks.json 失败 [%s]: %s", hooks_path, e)
                issues.append({
                    "level": "HIGH",
                    "category": "语法损坏",
                    "title": "hooks.json 格式破损",
                    "description": f"无法正确解析官方钩子配置: {str(e)}",
                    "solution": "修复 JSON 语法错误"
                })

        # 检查是否缺失子代理集群
        subagents_dir = agents_dir / "subagents"
        existing_subagents = []
        if subagents_dir.exists():
            existing_subagents = [f.name for f in subagents_dir.glob("*.json")]

        if len(existing_subagents) < 5:
            issues.append({
                "level": "MEDIUM",
                "category": "多智能体架构升级",
                "title": "老旧项目未装配反重力 2.0 子代理 (Subagents) 集群",
                "description": f"检测到当前项目仅有 {len(existing_subagents)} 个子代理配置，尚未装配专职子代理（架构师、调研员、全栈开发、QA审计、文档员、UI交互专家）。",
                "solution": "一键注入专职子代理集群配置与 Subagent-First 优先调度规则"
            })
            suggested_rules.append("强制开启 Subagent-First 子代理优先协作策略，将跨目录检索与批量单测分流给 Flash 子代理")

        # 2. 搜索并深度分析日志文件与会话轨迹
        log_patterns = [
            "**/*.log",
            "**/transcript.jsonl",
            "**/transcript_full.jsonl",
            "**/.gemini/antigravity/transcript*.jsonl",
            "**/.gemini/logs/**/*",
            "**/walkthrough.md",
            "**/implementation_plan.md"
        ]

        found_log_contents = []
        for pat in log_patterns:
            for fpath in self.project_path.glob(pat):
                if fpath.is_file() and not ".snapshots" in str(fpath):
                    scanned_files.append(str(fpath.relative_to(self.project_path)))
                    log_text = self._read_and_filter_log_file(fpath)
                    if log_text:
                        found_log_contents.append(log_text)

        # 核心增强：物理穿透宿主 brain 目录，检索关联当前工程的会话轨迹
        if hasattr(self, 'brain_dir') and self.brain_dir and self.brain_dir.exists():
            proj_name = self.project_path.name
            proj_path_str = str(self.project_path).lower().replace("\\", "/")
            try:
                for conv_dir in self.brain_dir.iterdir():
                    if not conv_dir.is_dir():
                        continue
                    t_file = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
                    if not t_file.exists():
                        t_file = conv_dir / ".system_generated" / "logs" / "transcript_full.jsonl"
                    if t_file.exists():
                        # 检查会话前 50 行是否关联当前工程
                        is_related = False
                        try:
                            with open(t_file, "r", encoding="utf-8", errors="ignore") as tf:
                                for _ in range(50):
                                    line = tf.readline()
                                    if not line:
                                        break
                                    line_lower = line.lower().replace("\\", "/")
                                    p_low = proj_name.lower()
                                    if proj_path_str in line_lower or f"/{p_low}/" in line_lower or f"\\{p_low}\\" in line_lower or f"/{p_low}\"" in line_lower:
                                        is_related = True
                                        break
                        except OSError as e:
                            logger.debug("读取轨迹文件前部失败 [%s]: %s", t_file, e)

                        if is_related:
                            rel_name = f"brain://{conv_dir.name[:8]}/transcript.jsonl"
                            scanned_files.append(rel_name)
                            log_text = self._read_and_filter_log_file(t_file)
                            if log_text:
                                found_log_contents.append(log_text)
            except OSError as e:
                logger.debug("扫描宿主 brain 目录失败 [%s]: %s", self.brain_dir, e)

        combined_logs = "\n".join(found_log_contents)

        # 3. 智能模式识别：检测工具报错与需求模式
        # (A) 数据库 / SQL 报错与操作
        if re.search(r"(sqlite3|database|sql|sqlite\.OperationalError|no such table|SELECT\s+.*\s+FROM)", combined_logs, re.IGNORECASE):
            if "sqlite" not in existing_mcps:
                issues.append({
                    "level": "MEDIUM",
                    "category": "工具链瓶颈",
                    "title": "检测到频繁数据库操作但未配置 SQLite MCP",
                    "description": "日志中出现 SQL 或数据库相关执行记录，配置 SQLite MCP 可赋予智能体直接读取表结构与执行安全查询的能力。",
                    "solution": "接入 sqlite MCP 服务"
                })
                suggested_mcps.add("sqlite")

        # (B) 浏览器自动化与 Web 抓取报错
        if re.search(r"(puppeteer|playwright|selenium|browser|http\s*403|fetch\s*failed|blocked\s*by\s*cors|scrape)", combined_logs, re.IGNORECASE):
            if "puppeteer" not in existing_mcps:
                issues.append({
                    "level": "MEDIUM",
                    "category": "工具链瓶颈",
                    "title": "检测到网页抓取/UI自动化需求但缺少 Browser MCP",
                    "description": "智能体曾尝试访问外部网页或执行端到端测试，建议集成 Puppeteer 浏览器自动化网关。",
                    "solution": "接入 puppeteer MCP 服务"
                })
                suggested_mcps.add("puppeteer")

        # (C) 视频、图像与多模态创作
        if re.search(r"(storyboard|video|veo|midjourney|prompt.*shot|分镜|运镜|渲染)", combined_logs, re.IGNORECASE):
            if "antigravity-video-studio" not in existing_skills:
                issues.append({
                    "level": "LOW",
                    "category": "技能推荐",
                    "title": "检测到多模态创作记录，推荐集成视频工坊技能",
                    "description": "工程中包含视频分镜或多模态运镜指令，集成反重力视频工坊可自动化调度首帧与渲染流。",
                    "solution": "安装 antigravity-video-studio Skill"
                })
                suggested_skills.add("antigravity-video-studio")

        # (D) 数据清洗与分析
        if re.search(r"(dataframe|pandas|polars|etl|data\s*cleaning|matplotlib|seaborn)", combined_logs, re.IGNORECASE):
            if "data-intelligence-ops" not in existing_skills:
                issues.append({
                    "level": "LOW",
                    "category": "技能推荐",
                    "title": "检测到数据分析特征，推荐集成数据智能清洗技能",
                    "description": "日志中包含数据处理与表格清洗行为，集成该技能可提供自动化数据质量评估报表。",
                    "solution": "安装 data-intelligence-ops Skill"
                })
                suggested_skills.add("data-intelligence-ops")

        # (E) Git 与版本协作
        if re.search(r"(git\s*push|merge\s*conflict|commit\s*message|git\s*error)", combined_logs, re.IGNORECASE):
            if "git-workflow-pro" not in existing_skills:
                suggested_skills.add("git-workflow-pro")

        # (F) 安全拦截历史
        if re.search(r"(安全拦截|security_interceptor|danger|drop\s*table|rm\s*-rf)", combined_logs, re.IGNORECASE):
            issues.append({
                "level": "HIGH",
                "category": "安全风控",
                "title": "曾触发高危指令安全拦截",
                "description": "日志显示曾有破坏性指令被拦截，建议强化 security.md 与 security-auditor 技能规则。",
                "solution": "更新安全审计规则"
            })

        # (G) 子代理 (Subagents) 协同与执行防火墙检测
        subagents_used = bool(re.search(r"(invoke_subagent|define_subagent|manage_subagents|Subagents)", combined_logs, re.IGNORECASE))
        has_monologue_review = bool(re.search(r"(\[PASS\]|\[FAIL\]|审查报告|质检结论|四层制衡)", combined_logs) and not re.search(r"(invoke_subagent.*gatekeeper|tools/gatekeeper\.py|gatekeeper\.py)", combined_logs))
        has_premature_jumping = bool(re.search(r"(自检.*chapter-.*\.md.*开始|自检.*write_to_file.*chapters)", combined_logs, re.DOTALL))

        if not subagents_used and len(combined_logs) > 3000:
            issues.append({
                "level": "HIGH",
                "category": "多智能体架构断层",
                "title": "检测到子代理调用旁路（主线程自导自演）",
                "description": "会话中执行了繁重开发/审查任务，但 0 次调用 invoke_subagent，主线程一人分饰多角，破坏了‘审作隔离’与上下文防污染底线。",
                "solution": "在 .agents/rules/GEMINI.md 中注入子代理执行防火墙与强制 invoke_subagent 规则"
            })
            suggested_rules.append("强制开启子代理执行防火墙，核心创作与质检任务必须通过 invoke_subagent 独立派发")

        if has_monologue_review:
            issues.append({
                "level": "HIGH",
                "category": "质检有效性风险",
                "title": "检测到伪造审查（口头脑补评审）",
                "description": "日志显示主智能体在未运行质检工具或未派发审查子代理的情况下直接输出 [PASS]/[FAIL] 审查结论，存在自审自赦严重风险。",
                "solution": "注入 gatekeeper 强制调用硬锁与独立盲审协议"
            })

        if has_premature_jumping:
            issues.append({
                "level": "HIGH",
                "category": "工序控制风险",
                "title": "检测到工序抢跑与跳步违规",
                "description": "智能体在预演或自检阶段提前生成了正文文件，破坏了人机协作停顿闸口与确认控制流。",
                "solution": "注入状态机防抢跑闸口 (Workflow Gate)"
            })

        # 4. 计算健康得分
        base_score = 100
        for iss in issues:
            if iss["level"] == "HIGH":
                base_score -= 20
            elif iss["level"] == "MEDIUM":
                base_score -= 10
            elif iss["level"] == "LOW":
                base_score -= 5
        health_score = max(30, min(100, base_score))

        return {
            "project_path": str(self.project_path),
            "health_score": health_score,
            "scanned_files_count": len(scanned_files),
            "scanned_files": scanned_files[:15],
            "existing_skills": list(existing_skills),
            "existing_mcps": list(existing_mcps),
            "issues": issues,
            "suggested_skills": list(suggested_skills),
            "suggested_mcps": list(suggested_mcps),
            "suggested_rules": suggested_rules
        }
