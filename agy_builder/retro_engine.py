"""
Antigravity 2.0 Project Builder - In-Use Retrospective & GitHub Benchmark Engine (RetroEngine)
核心哲学：
1. 在使用中思考 (In-Use Sensing)：捕获运行态摩擦点、重复人工作业与系统功能断层；
2. 阶段性回顾 (Phased Retrospective)：按里程碑聚合历史操作轨迹与待办工单；
3. GitHub 架构考古 (GitHub Archaeology)：对标顶级开源范式，提炼工业级抽象与落地建议。
"""
import os
import sys
import re
import json
import time
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

from .github_scout import GitHubScout, CURATED_ARCHETYPES
from .archaeologist import CURATED_ARCHAEOLOGY_DOSSIERS

logger = logging.getLogger(__name__)

class RetroEngine:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        if not self.project_path.exists():
            raise FileNotFoundError(f"项目目录不存在: {self.project_path}")
        self.scout = GitHubScout()

    def capture_gap_signal(self, gap_data: Dict[str, Any]) -> Path:
        """
        在日常使用过程中记录一次功能缺失或体验摩擦信号 (Gap Signal)
        落盘至 <project>/.agents/gap_signals.jsonl
        """
        signals_file = self.project_path / ".agents" / "gap_signals.jsonl"
        signals_file.parent.mkdir(parents=True, exist_ok=True)
        
        payload = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "category": gap_data.get("category", "通用功能缺失"),
            "title": gap_data.get("title", "未命名摩擦点"),
            "description": gap_data.get("description", ""),
            "severity": gap_data.get("severity", "MEDIUM"),
            "trigger": gap_data.get("trigger", "运行时捕获"),
            "workaround": gap_data.get("workaround", "暂无临时方案")
        }
        
        with open(signals_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            
        return signals_file

    def scan_in_use_friction(self, hours: int = 48) -> List[Dict[str, Any]]:
        """
        扫描工程内的显式痛点信号文件、会话操作轨迹与 STATE.md，
        智能归纳出 1~4 项本阶段最具代表性的系统功能缺陷或摩擦点。
        """
        gaps: List[Dict[str, Any]] = []

        # 1. 优先读取 .agents/gap_signals.jsonl
        signals_file = self.project_path / ".agents" / "gap_signals.jsonl"
        if signals_file.exists():
            try:
                with open(signals_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            data = json.loads(line)
                            gaps.append({
                                "source": "explicit_signal",
                                "title": data.get("title", "显式反馈痛点"),
                                "category": data.get("category", "功能缺失"),
                                "description": data.get("description", ""),
                                "severity": data.get("severity", "MEDIUM"),
                                "symptoms": [data.get("trigger", "用户交互摩擦")]
                            })
            except (OSError, json.JSONDecodeError) as e:
                logger.debug("读取痛点信号文件异常 [%s]: %s", signals_file, e)

        # 2. 扫描 STATE.md 中的当前焦点与待办
        state_file = self.project_path / "STATE.md"
        state_focus = ""
        pending_todos = []
        if state_file.exists():
            try:
                state_text = state_file.read_text(encoding="utf-8", errors="ignore")
                focus_m = re.search(r"## 🎯 当前核心推进焦点.*?\n`?(.*?)`?\n", state_text)
                if focus_m:
                    state_focus = focus_m.group(1).strip()
                todos_m = re.findall(r"- \[ \] \*\*(.*?)\*\*", state_text)
                pending_todos = todos_m[:3]
            except OSError as e:
                logger.debug("读取 STATE.md 异常 [%s]: %s", state_file, e)

        # 3. 扫描项目日志与近期轨迹 (transcript/logs)
        error_counts: Dict[str, int] = {}
        log_patterns = ["**/*.log", "**/transcript.jsonl", "**/walkthrough.md"]
        for pat in log_patterns:
            for lf in self.project_path.glob(pat):
                if lf.is_file() and ".snapshots" not in str(lf) and ".git" not in str(lf):
                    try:
                        content = lf.read_text(encoding="utf-8", errors="ignore")
                        if "UnicodeEncodeError" in content or "gbk" in content.lower():
                            error_counts["终端跨平台编码异常 (GBK/UTF-8)"] = error_counts.get("终端跨平台编码异常 (GBK/UTF-8)", 0) + 1
                        if "KeyError" in content or "NoneType" in content:
                            error_counts["数据契约缺失与空指针崩溃"] = error_counts.get("数据契约缺失与空指针崩溃", 0) + 1
                        if "Token" in content and ("超限" in content or "熔断" in content or "80 步" in content):
                            error_counts["长程会话上下文高水位与状态膨胀"] = error_counts.get("长程会话上下文高水位与状态膨胀", 0) + 1
                        if "timeout" in content.lower() or "connection error" in content.lower():
                            error_counts["外部依赖网络超时与重试缺失"] = error_counts.get("外部依赖网络超时与重试缺失", 0) + 1
                    except OSError as e:
                        logger.debug("读取日志文件异常 [%s]: %s", lf, e)

        for err_name, count in error_counts.items():
            gaps.append({
                "source": "log_analysis",
                "title": err_name,
                "category": "运行稳定性与容错",
                "description": f"在近期运行中捕获到 {count} 次此类异常，反映出缺少防御性封装与幂等兜底机制。",
                "severity": "HIGH" if count >= 2 else "MEDIUM",
                "symptoms": [f"近期累计触发 {count} 次"]
            })

        # 4. 若无历史日志与显式信号，基于 STATE.md 生成工程进化阶段痛点
        if not gaps:
            desc_text = state_focus or "工程处于常规开发演进阶段"
            gaps.append({
                "source": "state_inference",
                "title": "长程任务断点续存与增量状态持久化缺失",
                "category": "状态与持久化",
                "description": f"当前焦点围绕【{desc_text[:30]}...】，在多轮长会话或换窗重开时，缺乏一键式增量状态快照与断点恢复能力。",
                "severity": "MEDIUM",
                "symptoms": ["换窗冷启动需重新读取大文本", "缺少轻量增量快照契约"]
            })
            gaps.append({
                "source": "state_inference",
                "title": "缺乏端到端自动化测试回归与影响面预检",
                "category": "质量门禁与自愈",
                "description": "随着业务代码增加，局部修改容易诱发未感知的回退缺陷，缺少自动化测试分层阻断。",
                "severity": "HIGH",
                "symptoms": ["手工验证繁重", "缺少一键全域回归徽章"]
            })

        # 归一化并分配 GAP-ID
        deduped: List[Dict[str, Any]] = []
        seen_titles = set()
        for i, g in enumerate(gaps, 1):
            if g["title"] not in seen_titles:
                seen_titles.add(g["title"])
                g["gap_id"] = f"GAP-{len(deduped)+1:02d}"
                deduped.append(g)
            if len(deduped) >= 4:
                break

        return deduped

    def benchmark_against_github(self, gaps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        将痛点信号逆向抽象为底层工程原语，并联动 GitHub 工业级开源范式库与演进考古库。
        """
        benchmarked: List[Dict[str, Any]] = []

        for gap in gaps:
            title = gap["title"]
            desc = gap["description"]
            
            # 调用 GitHubScout 语义抽象引擎提取技术积木
            primitives = self.scout.extract_primitives(f"{title} {desc}")
            primary_prim = primitives[0] if primitives else {
                "primitive_id": "orchestration",
                "name": "多智能体工程流水线",
                "recommended_archetypes": ["geekan/MetaGPT"]
            }

            # 寻找对应的高星开源范式与演进档案
            matched_repo = None
            for rec_repo in primary_prim.get("recommended_archetypes", []):
                if rec_repo in CURATED_ARCHETYPES:
                    matched_repo = CURATED_ARCHETYPES[rec_repo]
                    break

            if not matched_repo:
                # 兜底范式
                matched_repo = CURATED_ARCHETYPES.get("princeton-nlp/SWE-agent") or {
                    "name": "SWE-agent",
                    "full_name": "princeton-nlp/SWE-agent",
                    "stars": 14500,
                    "category": "终端自愈与 ACI 界面",
                    "core_gems": ["终端报错实时注入形成‘运行-测试-诊断-自愈’反馈闭环"],
                    "adoptable_aspects": ["采纳自动化回归测试与 Lint 报错反向驱动修复机制"]
                }

            # 寻找历史考古档案
            dossier = CURATED_ARCHAEOLOGY_DOSSIERS.get(matched_repo.get("full_name", ""))

            benchmarked.append({
                "gap": gap,
                "primitive": primary_prim,
                "github_benchmark": {
                    "repo_name": matched_repo.get("full_name", matched_repo.get("name")),
                    "stars": matched_repo.get("stars", 0),
                    "category": matched_repo.get("category", "开源范式"),
                    "core_gems": matched_repo.get("core_gems", []),
                    "adoptable_aspects": matched_repo.get("adoptable_aspects", []),
                    "historical_cure": dossier.get("solved_nightmares", [{}])[0].get("cure", "") if dossier else ""
                }
            })

        return benchmarked

    def run_retrospective(self, hours: int = 48, save_artifact: bool = True) -> Dict[str, Any]:
        """
        执行完整的阶段复盘与 GitHub 开源对标工作流，并输出结构化结果
        """
        gaps = self.scan_in_use_friction(hours=hours)
        benchmarks = self.benchmark_against_github(gaps)

        # 读取 STATE.md 标题与焦点
        state_focus = "常规开发推进"
        state_file = self.project_path / "STATE.md"
        if state_file.exists():
            try:
                state_text = state_file.read_text(encoding="utf-8", errors="ignore")
                focus_m = re.search(r"## 🎯 当前核心推进焦点.*?\n`?(.*?)`?\n", state_text)
                if focus_m:
                    state_focus = focus_m.group(1).strip()
            except OSError as e:
                logger.debug("读取 STATE.md 异常 [%s]: %s", state_file, e)

        report_data = {
            "project_name": self.project_path.name,
            "project_path": str(self.project_path),
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "active_focus": state_focus,
            "gaps_count": len(gaps),
            "benchmarks": benchmarks
        }

        # 生成 Markdown 报告
        md_lines = [
            f"# 🧭 阶段性使用复盘与 GitHub 开源对标决策报告",
            f"> 💡 **核心哲学**：在使用中思考摩擦点，按阶段复盘系统缺陷，借鉴 GitHub 顶级开源智慧实现渐进式进化。",
            "",
            f"- **所属工程**：`{report_data['project_name']}`",
            f"- **复盘时间**：`{report_data['timestamp']}`",
            f"- **本阶段推进焦点**：`{report_data['active_focus']}`",
            f"- **捕获摩擦点数**：`{len(gaps)}` 项",
            "",
            "---",
            "",
            "## 一、 在使用中捕获的核心摩擦与功能断层",
            ""
        ]

        for item in benchmarks:
            gap = item["gap"]
            bm = item["github_benchmark"]
            prim = item["primitive"]

            badge = "🔴 [HIGH]" if gap["severity"] == "HIGH" else "🟡 [MEDIUM]"
            md_lines.append(f"### 📌 [{gap['gap_id']}] {gap['title']} {badge}")
            md_lines.append(f"- **分类**：`{gap['category']}` | **来源**：`{gap['source']}`")
            md_lines.append(f"- **痛点剖析**：{gap['description']}")
            if gap.get("symptoms"):
                md_lines.append(f"- **伴随现象**：{'；'.join(gap['symptoms'])}")
            md_lines.append("")
            md_lines.append(f"#### 🔍 GitHub 工业级开源对标")
            md_lines.append(f"- **标杆项目**：`{bm['repo_name']}` (⭐ {bm['stars']:,}) - *{bm['category']}*")
            md_lines.append(f"- **底层技术积木**：`{prim['name']}` (`{prim['primitive_id']}`)")
            if bm.get("core_gems"):
                md_lines.append(f"- **核心开源设计思想**：")
                for gem in bm["core_gems"][:2]:
                    md_lines.append(f"  • {gem}")
            if bm.get("adoptable_aspects"):
                md_lines.append(f"- **💡 建议吸收落地方案**：")
                for adopt in bm["adoptable_aspects"][:2]:
                    md_lines.append(f"  ▶ {adopt}")
            if bm.get("historical_cure"):
                md_lines.append(f"- **🛡️ 开源界历史血泪疗法**：{bm['historical_cure']}")
            md_lines.append("")
            md_lines.append("---")
            md_lines.append("")

        md_lines.append("## 二、 渐进式演进与下一步落地计划")
        md_lines.append("1. **前置 PoC 验证**：针对上述建议落地设计，优先在沙箱编写轻量脚本实测存活率；")
        md_lines.append("2. **数据契约固化**：明确状态机接口与数据输入输出 schema，严禁大改动直插主分支；")
        md_lines.append("3. **满绿门禁回归**：调用 `gatekeeper verify` 确保 100% 满绿通过后再交付。")
        md_lines.append("")

        markdown_report = "\n".join(md_lines)
        report_data["markdown_report"] = markdown_report

        if save_artifact:
            art_dir = self.project_path / "artifacts"
            art_dir.mkdir(parents=True, exist_ok=True)
            ts_slug = time.strftime("%Y%m%d_%H%M%S")
            art_file = art_dir / f"retro_benchmark_{ts_slug}.md"
            with open(art_file, "w", encoding="utf-8") as f:
                f.write(markdown_report)
            report_data["artifact_file"] = str(art_file)

        return report_data

    @staticmethod
    def render_terminal_dashboard(report_data: Dict[str, Any]) -> str:
        """格式化为精美的控制台看板"""
        lines = [
            "=" * 68,
            f"🧭 AGY-OS 阶段性使用复盘与 GitHub 开源对标看板: 《{report_data['project_name']}》",
            "=" * 68,
            f"复盘时间: {report_data['timestamp']} | 捕获痛点: {report_data['gaps_count']} 项",
            f"推进焦点: {report_data['active_focus'][:50]}...",
            "-" * 68,
            "📋 捕获摩擦点与 GitHub 开源对标:"
        ]

        for item in report_data.get("benchmarks", []):
            gap = item["gap"]
            bm = item["github_benchmark"]
            badge = "🔴" if gap["severity"] == "HIGH" else "🟡"
            lines.append(f"\n  {badge} [{gap['gap_id']}] {gap['title']}")
            lines.append(f"     痛点: {gap['description'][:65]}...")
            lines.append(f"     ⭐ GitHub 标杆: {bm['repo_name']} (⭐ {bm['stars']:,}) [{bm['category']}]")
            if bm.get("core_gems"):
                lines.append(f"     💡 开源思想: {bm['core_gems'][0]}")
            if bm.get("adoptable_aspects"):
                lines.append(f"     ▶ 建议落地: {bm['adoptable_aspects'][0]}")

        lines.append("\n" + "=" * 68)
        if report_data.get("artifact_file"):
            lines.append(f"💾 复盘报告工件已成功持久化落盘: {report_data['artifact_file']}")
            lines.append("=" * 68)

        return "\n".join(lines)
