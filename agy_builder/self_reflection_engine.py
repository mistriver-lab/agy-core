"""
Antigravity 2.0 Project Builder - Agentic Self-Reflection & Review Engine
负责智能体运行日志的深度认知复盘、执行偏差分析、根因定位与规则自我进化 (Self-Reflection & Self-Correction)
"""
import os
import json
import re
import time
import logging
from pathlib import Path
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class SelfReflectionEngine:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        if not self.project_path.exists():
            raise FileNotFoundError(f"项目目录不存在: {self.project_path}")

    def reflect_and_learn(self) -> Dict[str, Any]:
        """读取工程运行日志与会话轨迹，执行自我反思与认知复盘"""
        scanned_logs = []
        log_contents = []

        # 1. 扫描会话记录与运行日志
        patterns = [
            "**/*.log",
            "**/transcript.jsonl",
            "**/transcript_full.jsonl",
            "**/.gemini/logs/**/*",
            "**/walkthrough.md"
        ]

        for pat in patterns:
            for fpath in self.project_path.glob(pat):
                if fpath.is_file() and not ".snapshots" in str(fpath):
                    scanned_logs.append(str(fpath.relative_to(self.project_path)))
                    try:
                        with open(fpath, "r", encoding="utf-8", errors="ignore") as lf:
                            log_contents.append(lf.read())
                    except OSError as e:
                        logger.debug("读取工程日志内容失败 [%s]: %s", fpath, e)

        combined_text = "\n".join(log_contents)

        reflections = []
        rule_amendments = []

        # 2. 深度认知反思维度 1：Windows 终端与环境踩坑反思
        if re.search(r"(UnicodeEncodeError|gbk codec|PowerShell.*syntax|command not found|cannot be loaded because running scripts is disabled)", combined_text, re.IGNORECASE):
            reflections.append({
                "dimension": "环境与命令执行反思",
                "pain_point": "在 Windows/PowerShell 环境下运行命令曾发生编码异常或语法不兼容",
                "root_cause": "直接输出非 ASCII 字符或使用了 Linux 专属命令别名",
                "self_correction": "严格在 Python 脚本中配置 sys.stdout.reconfigure(encoding='utf-8')，优先采用跨平台 Python 标准库代替原生 Shell 复杂别名。"
            })
            rule_amendments.append("在 Windows 环境下所有终端输出与文件读写必须显式指定 UTF-8 编码，杜绝 GBK 崩溃")

        # 3. 深度认知反思维度 2：数据操作与状态一致性反思
        if re.search(r"(OperationalError|no such table|KeyError|SchemaError|NoneType|NullPointerException)", combined_text, re.IGNORECASE):
            reflections.append({
                "dimension": "数据流与异常边界反思",
                "pain_point": "曾发生表结构缺失或空指针异常导致的执行中断",
                "root_cause": "前置初始化步骤未完成或缺少防御性类型校验",
                "self_correction": "必须在所有数据操作前增加 exists() 探查与 schema_migrations 自动幂等初始化。"
            })
            rule_amendments.append("执行数据库与模型操作前必须增加前置存在性检查，支持幂等初始化")

        # 4. 深度认知反思维度 3：安全与越权防御反思
        if re.search(r"(安全拦截|security_interceptor|permission denied|AccessDenied|unauthorized)", combined_text, re.IGNORECASE):
            reflections.append({
                "dimension": "安全合规与护栏反思",
                "pain_point": "智能体曾尝试执行高风险越权操作被拦截",
                "root_cause": "生成的自动化命令粒度过大，触碰了生产安全防灾底线",
                "self_correction": "强化最小权限原则，所有批量删除/覆盖操作必须先在工件中生成差异 Diff 并向用户申请确认。"
            })
            rule_amendments.append("涉及磁盘写操作与配置修改必须遵循最小权限与预检确认机制")

        # 兜底通用反思（若无明显报错则进行架构效能反思）
        if not reflections:
            reflections.append({
                "dimension": "效能与规划反思",
                "pain_point": "当前运行平稳，但长流程规划存在进一步压缩上下文的空间",
                "root_cause": "部分可由子智能体分流的检索任务仍由主控 Agent 处理",
                "self_correction": "持续推进渐进式技能注入与 Pro/Flash 模型分级路由，保持主会话敏捷。"
            })

        # 5. 将反思成果自动内化进 GEMINI.md 与反思日志
        gemini_rule_path = self.project_path / ".agents" / "rules" / "GEMINI.md"
        if gemini_rule_path.exists() and rule_amendments:
            patch = f"\n\n## 🧠 运行日志自我反思进化规则 ({time.strftime('%Y-%m-%d %H:%M:%S')})\n"
            for ra in rule_amendments:
                patch += f"- 💡 **反思内化准则**: {ra}\n"
            with open(gemini_rule_path, "a", encoding="utf-8") as f:
                f.write(patch)

        # 记录反思历史
        reflection_log = self.project_path / ".agents" / "self_reflection_history.log"
        reflection_log.parent.mkdir(parents=True, exist_ok=True)
        log_entry = (
            f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 自我反思与复盘完成:\n"
            f"  - 扫描日志数: {len(scanned_logs)}\n"
            f"  - 提炼反思点数: {len(reflections)}\n"
            f"  - 自动内化规则数: {len(rule_amendments)}\n\n"
        )
        with open(reflection_log, "a", encoding="utf-8") as rf:
            rf.write(log_entry)

        # 生成人类可读的反思报告 Markdown
        report_md_path = self.project_path / "docs" / "self_reflection_report.md"
        report_md = f"# 🧠 智能体运行日志自我反思与复盘报告\n\n"
        report_md += f"- **复盘时间**: `{time.strftime('%Y-%m-%d %H:%M:%S')}`\n"
        report_md += f"- **已扫描运行日志数**: `{len(scanned_logs)}`\n\n"
        report_md += "## 🔍 核心反思与自我纠偏记录\n\n"
        for idx, r in enumerate(reflections, 1):
            report_md += f"### {idx}. [{r['dimension']}]\n"
            report_md += f"- ⚠️ **痛点复盘**: {r['pain_point']}\n"
            report_md += f"- 🔍 **根因定位**: {r['root_cause']}\n"
            report_md += f"- 💡 **自我修正行动**: {r['self_correction']}\n\n"
        
        if rule_amendments:
            report_md += "## 📝 已自动内化到 GEMINI.md 的自适应准则\n"
            for ra in rule_amendments:
                report_md += f"- ✦ {ra}\n"

        report_md_path.parent.mkdir(parents=True, exist_ok=True)
        with open(report_md_path, "w", encoding="utf-8") as rf:
            rf.write(report_md)

        return {
            "status": "success",
            "project_path": str(self.project_path),
            "reflected_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "scanned_logs_count": len(scanned_logs),
            "reflections_count": len(reflections),
            "reflections": reflections,
            "rule_amendments": rule_amendments,
            "report_file": str(report_md_path)
        }
