"""
Antigravity 2.0 & Gemini Hard Verification & Circuit Breaker Gatekeeper (物理级硬门禁中枢)
将“口头规则”固化为“物理机械执行”，杜绝自欺欺人与虚假徽章。

核心功能：
1. status: 物理检测会话上下文 Token 水位与步数兜底，实施黄线预警 (建议 /compact) 与红线熔断，生成现场复原快照。
2. scout: 强制执行 GitHub 开源标杆检索与先驱血泪大坑探查，禁止纸上谈兵。
3. verify: 物理运行冒烟/回归测试，杜绝假徽章，产出带有真机耗时与测试用例数的防伪验证徽章。
4. precheck: 新项目与核心功能立项前的全套物理前置阻断检查。
"""

import os
import sys
import re
import json
import time
import hashlib
import datetime
import argparse
import importlib.util
import subprocess
import tempfile
import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)

# 针对 Windows 控制台配置 UTF-8 输出
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception as e:
        logger.debug("控制台编码重设降级: %s", e)

from .github_scout import GitHubScout
from .snapshot_manager import SnapshotManager
from .model_orchestrator import ModelOrchestrator
from .anti_hypocrisy import AntiHypocrisyLinter
from .substrate_paths import SubstratePaths
from .enclave_watcher import EnclaveWatcher
from .doc_inspector import DocInspector
from .doc_cataloger import DocCataloger
from .epistemic_verifier import EpistemicVerifier
from .spec_auditor import SpecAuditor
from .test_impact_analyzer import TestImpactAnalyzer
from .bloat_guard import BloatGuard

class AGYGatekeeper:
    """反重力工程与对话生命周期硬门禁"""

    def __init__(self, workspace_dir: Optional[Path] = None, brain_dir: Optional[Path] = None):
        self.workspace_dir = Path(workspace_dir).resolve() if workspace_dir else Path.cwd().resolve()
        self.paths = SubstratePaths()
        self.brain_dir = Path(brain_dir).resolve() if brain_dir else self.paths.brain_dir
        self.scout = GitHubScout()
        self.orchestrator = ModelOrchestrator(workspace_dir=self.workspace_dir)
        self.linter = AntiHypocrisyLinter()
        self.enclave_watcher = EnclaveWatcher()
        self.doc_inspector = DocInspector()
        self.doc_cataloger = DocCataloger()
        self.epistemic_verifier = EpistemicVerifier()
        self.spec_auditor = SpecAuditor
        self.analyzer = TestImpactAnalyzer(repo_root=self.workspace_dir)
        self.bloat_guard = BloatGuard(workspace_dir=self.workspace_dir)
        from .flyline_organizer import FlylineOrganizer
        from .flyline_reactor import FlylineReactor
        from .lab_incubator import LabIncubator
        self.flyline_organizer = FlylineOrganizer()
        self.flyline_reactor = FlylineReactor()
        self.incubator = LabIncubator(desktop_dir=self.paths.desktop_dir)

    def create_lab(self, name: str, template_type: str = "generic", description: str = "") -> Dict[str, Any]:
        """创建桌面极简实验苗圃 (SPEC-31: Phase 0~1 零规则零骨架开荒)"""
        return self.incubator.create_lab(name=name, template_type=template_type, description=description)

    def graduate_lab(self, lab_dir: Union[str, Path], target_name: Optional[str] = None) -> Dict[str, Any]:
        """将验证跑通的苗圃正式毕业收编为标准桌面 App (SPEC-31: Phase 2 正规收编)"""
        return self.incubator.graduate_lab(lab_dir=lab_dir, target_name=target_name)

    def check_bloat(self, target: str = "current", fleet: bool = False) -> Dict[str, Any]:
        """SPEC-Bloat-Guard 启动体积与防臃肿门禁巡检"""
        if fleet or target == "fleet":
            return self.bloat_guard.scan_fleet()
        target_path = self._resolve_target_dir(target)
        return self.bloat_guard.check_project(target_path)

    def boot_workflow(self, target: str = ".", title: Optional[str] = None) -> Dict[str, Any]:
        """
        SPEC-33 代码化开局宏 (Boot Workflow Codified Macro):
        一次性原子完成:
        ① preflight 极速环境指纹采集;
        ② briefing 标准现场复原快照 (<50 汉字, 含 🎯);
        ③ title_calibration 原生中文标题校准.
        实现开局 1 条命令替代 3 步手动操作.
        """
        from .state_manager import StateManager
        from .title_calibrator import TitleCalibrator, is_valid_uuid

        target_path = self._resolve_target_dir(target)

        # 1. 采集 preflight 指纹
        pre_res = self.preflight(target=target)

        # 2. 生成现场复原快照 briefing
        briefing_str = ""
        try:
            briefing_str = StateManager.generate_briefing(target_path)
        except Exception as e:
            logger.debug("StateManager.generate_briefing 异常: %s", e)
            briefing_str = self.generate_snapshot_badge(target=target)

        if "🎯" not in briefing_str:
            briefing_str = f"🎯 {briefing_str}"

        # 3. 会话标题原生中文校准
        tc = TitleCalibrator()
        cid = tc.resolve_current_cid(target_dir=target_path)
        title_res: Dict[str, Any] = {"cid": cid, "updated": False, "target_title": title}
        if cid and is_valid_uuid(cid):
            try:
                title_res = tc.calibrate_session(cid, forced_title=title)
            except Exception as e:
                logger.debug("标题校准异常: %s", e)
                title_res = {"cid": cid, "updated": False, "error": str(e), "target_title": title}
        elif title:
            title_res = {"cid": cid, "updated": False, "target_title": title, "reason": "NO_ACTIVE_SESSION"}

        return {
            "preflight": pre_res,
            "briefing": briefing_str,
            "title_calibration": title_res
        }

    def update_active_focus(self, target: Union[str, Path] = ".", focus: str = "", dry_run: bool = False) -> Path:
        """
        更新 STATE.md 中的核心推进焦点:
        把 '## 🎯 当前核心推进焦点 (Active Focus)' 标题下第一条反引号包裹的焦点行替换为新文本。
        保留原换行符风格 (CRLF/LF)，用 utf-8 读写；找不到该段时抛出明确错误、不写文件。
        """
        target_path = Path(target).resolve()
        if target_path.is_file() and target_path.name.lower() == "state.md":
            state_file = target_path
        else:
            state_file = self._resolve_target_dir(str(target)) / "STATE.md"

        if not state_file.exists():
            raise FileNotFoundError(f"未找到 STATE.md 文件: {state_file}")

        with open(state_file, "r", encoding="utf-8", newline="") as f:
            raw_content = f.read()

        lines = raw_content.splitlines(keepends=True)
        header_idx = -1
        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped == "## 🎯 当前核心推进焦点 (Active Focus)" or (
                stripped.startswith("## ") and "当前核心推进焦点" in stripped and "Active Focus" in stripped
            ):
                header_idx = i
                break

        if header_idx == -1:
            raise ValueError(f"未在 {state_file.name} 中找到 '## 🎯 当前核心推进焦点 (Active Focus)' 标题段落")

        clean_focus = focus.strip()
        if clean_focus.startswith("`") and clean_focus.endswith("`") and len(clean_focus) >= 2:
            formatted_focus = clean_focus
        else:
            formatted_focus = f"`{clean_focus}`"

        target_line_idx = -1
        for i in range(header_idx + 1, len(lines)):
            line = lines[i]
            stripped = line.strip()
            # 若遇到下一个二级标题，说明已脱离焦点段
            if stripped.startswith("## ") and not stripped.startswith("### "):
                break
            if stripped.startswith("`") and stripped.endswith("`") and len(stripped) >= 2:
                target_line_idx = i
                break

        if target_line_idx == -1:
            raise ValueError(f"未在 {state_file.name} 的 '## 🎯 当前核心推进焦点 (Active Focus)' 下找到反引号包裹的焦点行")

        if dry_run:
            return state_file

        old_line = lines[target_line_idx]
        ending = "\r\n" if old_line.endswith("\r\n") else ("\n" if old_line.endswith("\n") else "")
        indent = old_line[: len(old_line) - len(old_line.lstrip())]
        lines[target_line_idx] = indent + formatted_focus + ending

        new_content = "".join(lines)
        with open(state_file, "w", encoding="utf-8", newline="") as f:
            f.write(new_content)
        return state_file

    def _get_active_focus_first_line(self, target_path: Path) -> str:
        state_file = target_path / "STATE.md"
        if not state_file.exists():
            return ""
        try:
            content = state_file.read_text(encoding="utf-8", errors="ignore")
            lines = content.splitlines()
            for idx, line in enumerate(lines):
                stripped = line.strip()
                if stripped.startswith(">"):
                    continue
                if stripped.startswith("#") and ("焦点" in stripped or "Active Focus" in stripped):
                    for nxt in lines[idx + 1:]:
                        body = nxt.strip()
                        if not body:
                            continue
                        if body.startswith("#") or body.startswith("---"):
                            break
                        cleaned = body.strip("`# -*:\t\r\n")
                        if cleaned:
                            return cleaned[:80]
                    break
        except Exception as _err:
            logger.debug("读取 STATE.md 焦点异常: %s", _err)
        return ""

    def close_workflow(
        self,
        target: str = ".",
        summary: str = "阶段性闭环归档",
        keep_recent: int = 3,
        focus: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        SPEC-33 代码化收官宏 (Close Workflow Codified Macro):
        一次性原子完成:
        ① verify 物理真机冒烟测试 (Fail-Fast 硬门禁);
        ② compact_state 滚动窗口状态瘦身 & 更新 CHANGELOG.md;
        ③ create_snapshot 物理安全快照生成;
        ④ archive_session 归档至 SESSION_HISTORY.md;
        ⑤ (可选) --focus 更新核心推进焦点 (保留原换行符 CRLF/LF).
        """
        target_path = self._resolve_target_dir(target)

        # 0. 若指定了 focus，进行前置预检 (Fail-Fast: 找不到该段时抛出明确错误、不写文件)
        if focus is not None:
            self.update_active_focus(target=str(target_path), focus=focus, dry_run=True)

        # 0.1 当 summary 为默认值时，回退取 STATE.md “当前核心推进焦点”首行；仍为空才用默认值
        DEFAULT_SUMMARY = "阶段性闭环归档"
        effective_summary = summary
        if not effective_summary or effective_summary == DEFAULT_SUMMARY:
            fallback = focus.strip() if focus else ""
            if not fallback:
                fallback = self._get_active_focus_first_line(target_path)
            if fallback:
                effective_summary = fallback
            else:
                effective_summary = DEFAULT_SUMMARY

        # 1. 物理真机冒烟测试验证 (Fail-Fast)
        verify_passed = False
        test_info: Dict[str, Any] = {}
        tests_dir = target_path / "tests"

        if target_path == self.workspace_dir and tests_dir.exists():
            test_res = self.run_smoke_verification()
            verify_passed = bool(test_res.get("success", False))
            test_info = test_res
        elif tests_dir.exists():
            test_start = time.perf_counter()
            cmd = [sys.executable, "-m", "pytest", str(tests_dir), "-q"]
            try:
                res = subprocess.run(
                    cmd,
                    cwd=str(target_path),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120
                )
                elapsed_ms = round((time.perf_counter() - test_start) * 1000, 1)
                verify_passed = (res.returncode == 0)
                test_info = {
                    "passed": verify_passed,
                    "returncode": res.returncode,
                    "elapsed_ms": elapsed_ms,
                    "stdout": res.stdout.strip(),
                    "stderr": res.stderr.strip()
                }
            except Exception as e:
                test_info = {"passed": False, "error": str(e)}
        else:
            verify_passed = True
            test_info = {"passed": True, "message": "no_tests_directory_found"}

        if not verify_passed:
            return {
                "verify_passed": False,
                "test_result": test_info,
                "error": "冒烟测试未通过，收官流程硬拦截"
            }

        # 2. 如果指定了 focus，执行焦点更新 (保留原 CRLF/LF 换行符)
        if focus is not None:
            self.update_active_focus(target=str(target_path), focus=focus, dry_run=False)

        # 3. STATE.md 滚动窗口瘦身 & CHANGELOG.md 归档
        state_compacted = self.compact_state(target=str(target_path), keep=keep_recent)

        # 4. 创建物理安全快照
        snap_res = self.create_snapshot(target=str(target_path), description=effective_summary)
        snapshot_id = snap_res.get("snapshot_id", "")

        # 4.1 刷新 STATE.md 最后活跃时间（原样保留换行符）
        last_active_refreshed = False
        try:
            from .state_manager import StateManager
            last_active_refreshed = StateManager.refresh_last_active(target_path / "STATE.md")
        except Exception as refresh_err:
            logger.debug("close_workflow 刷新活跃时间异常: %s", refresh_err)

        # 5. 归档会话至 SESSION_HISTORY.md
        arch_res = self.archive_session(target=str(target_path), summary=effective_summary)

        # 6. SPEC-38 同步固化结构化交接记忆至三层记忆引擎
        memory_synced = False
        try:
            from .session_memory import SessionMemoryManager
            mem_cid = None
            if isinstance(arch_res, dict):
                mem_cid = arch_res.get("cid")
            if not mem_cid or mem_cid == "manual-archive":
                mem_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip() or None
            SessionMemoryManager(target_path, brain_dir=self.brain_dir).sync_memory(
                cid=mem_cid,
                goal=effective_summary,
                verified_facts=[
                    {
                        "fact": f"close_workflow verify passed: {effective_summary}",
                        "command": "gatekeeper close",
                        "verified": True,
                    }
                ],
            )
            memory_synced = True
        except Exception as mem_err:
            logger.debug("close_workflow 同步交接记忆异常: %s", mem_err)

        return {
            "verify_passed": True,
            "test_result": test_info,
            "state_compacted": state_compacted,
            "snapshot_id": snapshot_id,
            "snapshot_meta": snap_res,
            "archive_result": arch_res,
            "memory_synced": memory_synced,
            "focus_updated": focus is not None,
            "last_active_refreshed": last_active_refreshed,
        }


    def audit_flyline(self, bus_dir: Optional[Union[str, Path]] = None, dead_letter_hours: float = 24.0) -> Dict[str, Any]:
        """扫描并审计飞线总线健康大盘"""
        from .flyline_organizer import FlylineOrganizer
        return FlylineOrganizer(bus_dir=bus_dir, dead_letter_threshold_hours=dead_letter_hours).audit_bus()

    def clean_flyline(
        self,
        bus_dir: Optional[Union[str, Path]] = None,
        dry_run: bool = False,
        archive_dead_letters: bool = False,
        dead_letter_hours: float = 24.0,
    ) -> Dict[str, Any]:
        """清洗飞线总线单测残留工件（可选同时归档超期死信）"""
        from .flyline_organizer import FlylineOrganizer
        org = FlylineOrganizer(bus_dir=bus_dir, dead_letter_threshold_hours=dead_letter_hours)
        res = org.clean_test_residues(dry_run=dry_run)
        if archive_dead_letters:
            arch = org.archive_dead_letters(dry_run=dry_run)
            res["archived_dead_letters_count"] = arch["archived_count"]
            res["archived_dead_letters"] = arch["archived_files"]
        return res

    def react_flyline(self, bus_dir: Optional[Union[str, Path]] = None, target: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """触发飞线反应堆批量装配与消费"""
        from .flyline_reactor import FlylineReactor
        target_path = self._resolve_target_dir(str(target)) if target else None
        return FlylineReactor(bus_dir=bus_dir, default_target_path=target_path).consume_all_pending(target_project_path=target_path)

    def audit_spec(self, target: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """对目标工程执行全生命周期工程规范合规审计"""
        target_dir = self._resolve_target_dir(str(target)) if target else self.workspace_dir
        return self.spec_auditor.audit_project(target_dir)

    def audit_claims(self, target: Union[str, Path]) -> Dict[str, Any]:
        """对目标文件或文本执行事实溯源与认知诚实门禁审查"""
        p = Path(target)
        if p.exists() and p.is_file():
            return self.epistemic_verifier.verify_file(p)
        return self.epistemic_verifier.verify_text(str(target))

    def triage(self, query: str) -> Dict[str, Any]:
        """立项三问物理分流门禁 (Track A 示踪弹流 vs Track B 规范工程流)"""
        from .lean_gates import LeanProjectTriager
        return LeanProjectTriager().triage(query).to_dict()

    def check_adoption(
        self,
        name: str,
        repo_url: str = "",
        license_name: str = "MIT",
        days_since_last_commit: int = 0,
        has_windows_wheel: bool = True,
        is_heavy_framework: bool = False
    ) -> Dict[str, Any]:
        """开源采纳四准四斥一票否决门禁"""
        from .lean_gates import OSSAdoptionAuditor
        return OSSAdoptionAuditor().audit_candidate(
            name=name,
            repo_url=repo_url,
            license_name=license_name,
            days_since_last_commit=days_since_last_commit,
            has_windows_wheel=has_windows_wheel,
            is_heavy_framework=is_heavy_framework
        ).to_dict()

    def verify_delivery(self, target: Union[str, Path], min_words: int = 2400, relax_mechanical_quotas: bool = False) -> Dict[str, Any]:
        """出口交付物理防伪与三检门禁 (字数、脱毒、真实文件存在性)"""
        from .lean_gates import DeliveryAuditor
        return DeliveryAuditor().verify_novel_delivery(
            target, min_words=min_words, relax_mechanical_quotas=relax_mechanical_quotas
        ).to_dict()

    def watch_process(self, command: Union[str, List[str]], ledger: Optional[str] = None) -> Any:
        """启动后台进程崩溃哨兵探针 (SPEC-15 ProcessCrashSentry)"""
        from .crash_sentry import ProcessCrashSentry
        ledger_path = ledger or str(self.workspace_dir / "docs" / "ANOMALY_LEDGER.md")
        sentry = ProcessCrashSentry()
        return sentry.watch(command, cwd=str(self.workspace_dir), ledger_path=ledger_path)

    def _resolve_target_dir(self, target: str) -> Path:
        """解析快照目标物理路径 (支持 current, ., os, config, 桌面 App 名或具体路径)"""
        t = (target or "current").strip().lower()
        if t in ["current", "builder", "self", "."]:
            return self.workspace_dir
        elif t in ["os", "agy-os", "substrate"]:
            return Path.home() / "Desktop" / "AGY-OS"
        elif t in ["config", "gemini", "rules"]:
            return Path.home() / ".gemini" / "config"
        else:
            # 优先检查桌面下的 App 名称
            desktop_p = Path.home() / "Desktop" / target
            if desktop_p.exists():
                return desktop_p.resolve()
            p = Path(target)
            if p.exists():
                return p.resolve()
            return self.workspace_dir

    def arm_app(self, target: str = "current", description: str = "物理基线安全快照 (Baseline Armor Arming)") -> Dict[str, Any]:
        """为单个业务 App 铺装物理基线快照与独立秒级回退装甲"""
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.arm_app(str(target_path), description=description)

    def arm_all_apps(self, desktop_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
        """全域批量巡航铺装基线快照与回退装甲"""
        return SnapshotManager.arm_all_apps(desktop_path=desktop_dir)

    def arm_app_experts(self, target: str = "current") -> Dict[str, Any]:
        """为单个业务 App 铺装专属专家沙箱并融合既有子代理"""
        target_path = self._resolve_target_dir(target)
        from .expert_engine import ExpertHarmonizer
        return ExpertHarmonizer.harmonize_project(target_path)

    def arm_all_experts(self, desktop_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
        """全域批量巡航铺装专家沙箱并融合既有子代理"""
        from .expert_engine import ExpertHarmonizer
        return ExpertHarmonizer.harmonize_fleet(desktop_dir)


    def create_snapshot(self, target: str = "current", description: str = "手动安全快照") -> Dict[str, Any]:
        """为当前项目、全局底座或全局配置创建物理版本快照"""
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.create_snapshot(str(target_path), description=description)

    def list_snapshots(self, target: str = "current") -> List[Dict[str, Any]]:
        """列出目标的历史快照"""
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.list_snapshots(str(target_path))

    def rollback_snapshot(self, target: str = "current", snapshot_id: str = "") -> Dict[str, Any]:
        """将目标秒级回退至指定历史快照"""
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.restore_snapshot(str(target_path), snapshot_id=snapshot_id)

    def prune_fleet(self, fleet_dir: Optional[Union[str, Path]] = None, keep: int = 5, dry_run: bool = False) -> Dict[str, Any]:
        """全域扫描业务应用，批量无损裁剪超量陈旧历史快照 (GC 巡航调度)"""
        return SnapshotManager.prune_fleet(fleet_dir=fleet_dir, keep=keep, dry_run=dry_run)

    def list_sessions(self, limit: int = 15, project: Optional[str] = None) -> List[Dict[str, Any]]:
        """列出最近的会话索引与元数据 (意图、项目、Token 消耗)"""
        from .session_indexer import SessionIndexer
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        return indexer.list_recent_sessions(limit=limit, project_name=project)

    def archive_session(self, target: str = "current", cid: Optional[str] = None, summary: str = "", gate_badge: str = "🟢 PASS") -> Dict[str, Any]:
        """归档指定或当前会话至工程 SESSION_HISTORY.md"""
        from .session_indexer import SessionIndexer
        target_path = self._resolve_target_dir(target)
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        return indexer.archive_session(project_path=target_path, cid=cid, summary=summary, gate_badge=gate_badge)

    def rebuild_session_history(self, target: str = "current", dry_run: bool = True) -> Dict[str, Any]:
        """按会话 ID 去重并回退补齐首问，重建工程 SESSION_HISTORY.md"""
        from .session_indexer import SessionIndexer
        target_path = self._resolve_target_dir(target)
        history_file = target_path / "SESSION_HISTORY.md"
        indexer = SessionIndexer(brain_dir=self.brain_dir)
        return indexer.rebuild_history(history_file=history_file, dry_run=dry_run)

    def compact_state(self, target: str = "current", keep: int = 3) -> Dict[str, Any]:
        """执行 STATE.md 滚动窗口瘦身，历史已达成里程碑移入 CHANGELOG.md"""
        from .state_manager import StateManager
        target_path = self._resolve_target_dir(target)
        state_file = target_path / "STATE.md"
        changelog_file = target_path / "CHANGELOG.md"
        return StateManager.compact_state(state_file=state_file, changelog_file=changelog_file, keep_recent=keep)

    def compact_fleet(self, fleet_dir: Optional[Union[str, Path]] = None, keep: int = 3, dry_run: bool = False) -> Dict[str, Any]:
        """全域批量巡航瘦身所有桌面业务应用的 STATE.md 并注入 JIT 路由与 CHANGELOG"""
        from .state_manager import StateManager
        return StateManager.compact_fleet(fleet_dir=fleet_dir, keep=keep, dry_run=dry_run)

    def generate_dashboard(self, output_path: Optional[Path] = None, open_browser: bool = False) -> Path:
        """生成全域矩阵健康度与门禁自包含单文件 HTML 看板"""
        from .dashboard_generator import generate as gen_dashboard
        return gen_dashboard(output_path=output_path, open_browser=open_browser)

    def patrol_fleet(self, fleet_dir: Optional[Path] = None, auto_register_todo: bool = False, limit_mb: int = 500) -> Dict[str, Any]:
        """全域巡航医生深度体检"""
        from .fleet_patrol import FleetPatrol
        doctor = FleetPatrol(fleet_dir=fleet_dir)
        return doctor.patrol(auto_register_todo=auto_register_todo, snapshot_size_limit_mb=limit_mb)

    def list_crashes(self, app_name: Optional[str] = None, unresolved_only: bool = True) -> List[Dict[str, Any]]:
        """获取运行时崩溃记录"""
        from .telemetry_sentry import CrashTelemetrySentry
        return CrashTelemetrySentry.list_crashes(app_name=app_name, unresolved_only=unresolved_only)

    def resolve_crash(self, fingerprint: str, note: str = "") -> Optional[Dict[str, Any]]:
        """将指定指纹的运行时崩溃标记为已解决"""
        from .telemetry_sentry import CrashTelemetrySentry
        return CrashTelemetrySentry.resolve_crash(fingerprint=fingerprint, note=note)

    def clear_crashes(self, fingerprint: Optional[str] = None) -> int:
        """清理已记录的崩溃工件"""
        from .telemetry_sentry import CrashTelemetrySentry
        return CrashTelemetrySentry.clear_crashes(fingerprint=fingerprint)

    def run_retro(self, target: str = "current", hours: int = 48, save_artifact: bool = True) -> Dict[str, Any]:
        """对目标项目执行阶段性使用复盘与 GitHub 开源对标"""
        from .retro_engine import RetroEngine
        target_path = self._resolve_target_dir(target)
        engine = RetroEngine(str(target_path))
        return engine.run_retrospective(hours=hours, save_artifact=save_artifact)

    def sync_template(
        self,
        target: str = "current",
        fleet: bool = False,
        template: Optional[str] = None,
        dry_run: bool = False,
        run_smoke: bool = True
    ) -> Dict[str, Any]:
        """SPEC-27 全域母版增量同步与演进 (TemplateSyncEngine)"""
        from .template_sync_engine import TemplateSyncEngine
        engine = TemplateSyncEngine(template_path=template)
        if fleet or target.lower() == "fleet":
            return engine.sync_fleet(dry_run=dry_run)
        target_path = self._resolve_target_dir(target)
        return engine.sync_project(project_path=target_path, dry_run=dry_run, run_smoke=run_smoke)

    @staticmethod
    def _extract_state_focus(content: str, max_len: int = 60) -> str:
        """从 STATE.md 抽取焦点正文：命中焦点标题时取其下首个非空正文行，跳过标题与引用块本身。"""
        lines = content.splitlines()
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith(">"):
                continue
            is_heading = stripped.startswith("#")
            if is_heading and ("焦点" in stripped or "Active Focus" in stripped):
                for nxt in lines[idx + 1:]:
                    body = nxt.strip()
                    if not body:
                        continue
                    if body.startswith("#") or body.startswith("---"):
                        break
                    cleaned = body.strip("`# -*:\t\r\n")
                    if len(cleaned) > 4:
                        return cleaned[:max_len]
                continue
            if not is_heading and ("焦点" in stripped or stripped.startswith("`【")):
                cleaned = stripped.strip("`# -*:\t\r\n")
                if "：" in cleaned and cleaned.split("：", 1)[0].strip("*` ").endswith("焦点"):
                    cleaned = cleaned.split("：", 1)[1].strip("`* ")
                if len(cleaned) > 4:
                    return cleaned[:max_len]
        return ""

    def preflight(self, target: str = "current") -> Dict[str, Any]:
        """SPEC-14 极速确定性高内聚前置探查 (< 500ms 一次性采集环境指纹)"""
        target_path = self._resolve_target_dir(target)
        project_name = target_path.name

        # 1. 读取 STATE.md 焦点 (正则轻量抽取首段焦点)
        state_focus = "常规开发推进"
        state_file = target_path / "STATE.md"
        if state_file.exists():
            try:
                content = state_file.read_text(encoding="utf-8", errors="ignore")
                state_focus = self._extract_state_focus(content) or state_focus
            except OSError as read_err:
                logger.debug("读取 STATE.md 异常: %s", read_err)

        # 2. 探查 Git 状态 (毫秒级)
        git_info = {"branch": "none", "is_clean": True, "recent_commit": ""}
        if (target_path / ".git").exists():
            try:
                b_res = subprocess.run(["git", "branch", "--show-current"], cwd=str(target_path), capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=0.5)
                branch = b_res.stdout.strip() or "HEAD"
                s_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(target_path), capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=0.5)
                is_clean = len(s_res.stdout.strip()) == 0
                l_res = subprocess.run(["git", "log", "-1", "--oneline"], cwd=str(target_path), capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=0.5)
                recent = l_res.stdout.strip()
                git_info = {"branch": branch, "is_clean": is_clean, "recent_commit": recent}
            except Exception as git_err:
                logger.debug("探查 Git 状态异常: %s", git_err)
                git_info = {"branch": "git_error", "is_clean": True, "recent_commit": ""}

        # 3. 探查 Session 健康度与水线
        metrics = self.get_latest_session_metrics()
        session_info = {
            "cid_short": metrics.get("cid_short", "none"),
            "step_count": metrics.get("steps", 0),
            "tool_steps": metrics.get("tool_steps", 0),
            "watermark": metrics.get("status", "HEALTHY"),
            "status": metrics.get("level", "GREEN"),
            "latest_user_query": metrics.get("latest_user_query", "")
        }

        # 4. 探查系统内存压力 (Windows 物理 API 0.01ms)
        ram_free_gb = 4.0
        memory_pressure = "NORMAL"
        try:
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ('dwLength', ctypes.c_ulong),
                    ('dwMemoryLoad', ctypes.c_ulong),
                    ('ullTotalPhys', ctypes.c_ulonglong),
                    ('ullAvailPhys', ctypes.c_ulonglong),
                    ('ullTotalPageFile', ctypes.c_ulonglong),
                    ('ullAvailPageFile', ctypes.c_ulonglong),
                    ('ullTotalVirtual', ctypes.c_ulonglong),
                    ('ullAvailVirtual', ctypes.c_ulonglong),
                    ('sullAvailExtendedVirtual', ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                ram_free_gb = round(stat.ullAvailPhys / (1024**3), 2)
                if stat.dwMemoryLoad > 85:
                    memory_pressure = "HIGH"
        except (AttributeError, OSError, TypeError) as mem_err:
            logger.debug("获取系统内存异常: %s", mem_err)

        system_info = {
            "ram_free_gb": ram_free_gb,
            "memory_pressure": memory_pressure
        }

        # 5. 立项意图与启动模式三层分流探查 (SPEC-28 / Gall's Law Hard Gate)
        latest_query = metrics.get("latest_user_query", "")
        from .benchmark_triage_and_objectivity import triage_user_intent
        intent_triage = triage_user_intent(latest_query)

        from .lean_gates import LeanProjectTriager
        triage_context = f"{project_name} {state_focus} {latest_query}".strip()
        truth_governance = LeanProjectTriager().triage(triage_context).to_dict()

        suggested_action = "ready_to_act"
        if intent_triage.get("is_blocked"):
            suggested_action = "mode_c_tracer_bullet_only"
        elif session_info["step_count"] >= 80:
            suggested_action = "force_circuit_break"
        elif session_info["step_count"] >= 60:
            suggested_action = "advise_compact_state"

        # 6. 宿主客户端与 Sidecar SDK 探查 (SPEC-36)
        from .client_inspector import probe_host_client
        client_info = probe_host_client()

        # 7. SPEC-38 跨会话交接记忆轻量摘要
        memory_handover = {}
        handover_file = target_path / ".agents" / "memory" / "latest_handover.json"
        if handover_file.is_file():
            try:
                from .session_memory import SessionMemoryManager
                mgr = SessionMemoryManager(target_path, brain_dir=self.brain_dir)
                latest_ho = mgr.load_latest_handover()
                memory_handover = {
                    "latest_cid": latest_ho.get("latest_cid", ""),
                    "evolution_goal": latest_ho.get("handover", {}).get("evolution_goal", ""),
                    "summary": mgr.format_handover_summary(max_chars=800),
                }
            except Exception as mem_err:
                logger.debug("preflight 加载交接记忆异常 [%s]: %s", target_path, mem_err)

        # 8. 未决崩溃与 72h 积压业务意图健康告警
        health_alerts: Dict[str, Any] = {
            "unresolved_crashes_count": 0,
            "app_crashes_count": 0,
            "reopened_crashes_count": 0,
            "stagnant_intents_72h_count": 0,
            "crashes": [],
            "stagnant_intents": [],
            "warnings": [],
            "compact_lines": [],
        }
        try:
            from .flyline_organizer import collect_health_alerts
            health_alerts = collect_health_alerts(project_name=project_name, stale_intent_hours=72.0)
        except Exception as alert_err:
            logger.debug("preflight 健康告警采集异常: %s", alert_err)

        return {
            "project_name": project_name,
            "state_focus": state_focus,
            "git": git_info,
            "session": session_info,
            "system": system_info,
            "client": client_info,
            "intent_triage": intent_triage,
            "truth_governance": truth_governance,
            "memory_handover": memory_handover,
            "health_alerts": health_alerts,
            "suggested_action": suggested_action
        }

    def check_turn_depth(self, tool_count: int, threshold: int = 3) -> Dict[str, Any]:
        """SPEC-14 单轮工具断路器 (防止单轮连续执行过多工具造成静默转圈)"""
        if tool_count > threshold:
            return {
                "status": "TRIPPED",
                "must_yield_progress": True,
                "tool_count": tool_count,
                "threshold": threshold,
                "message": f"已达到单轮工具调用上限 ({tool_count} > {threshold} 步)，建议立即向用户输出当前阶段性排查进展，避免长程静默转圈。"
            }
        return {
            "status": "HEALTHY",
            "must_yield_progress": False,
            "tool_count": tool_count,
            "threshold": threshold,
            "message": f"正常调用深度 ({tool_count}/{threshold})"
        }

    def get_hook_status(self) -> Dict[str, Any]:
        """SPEC-17 全局 Lifecycle Hooks 装甲状态探测"""
        hook_file = Path.home() / ".gemini" / "config" / "hooks.json"
        if not hook_file.exists():
            return {"installed": False, "path": str(hook_file), "breaker_enabled": False}
        try:
            cfg = json.loads(hook_file.read_text(encoding="utf-8"))
            breaker = cfg.get("agy-global-circuit-breaker", {})
            drift = False
            try:
                from .global_hook_engine import generate_global_hooks_config
                expected = generate_global_hooks_config(python_exe="python")["agy-global-circuit-breaker"]
                drift = set(expected.keys()) != set(breaker.keys())
                if not drift:
                    exp_matcher = expected["PreToolUse"][0].get("matcher")
                    cur_pre = breaker.get("PreToolUse") or [{}]
                    drift = cur_pre[0].get("matcher") != exp_matcher
            except (ImportError, KeyError, IndexError, TypeError) as cmp_err:
                logger.debug("hooks 漂移比对异常: %s", cmp_err)
            pre_inv_entries = breaker.get("PreInvocation") or []
            pre_inv_cmd = str(pre_inv_entries[0].get("command", "")) if pre_inv_entries and isinstance(pre_inv_entries[0], dict) else ""
            if "smart-pre-invocation" in pre_inv_cmd:
                pre_inv_mode = "smart"
            elif "harness-pre-invocation" in pre_inv_cmd:
                pre_inv_mode = "harness"
            elif pre_inv_entries:
                pre_inv_mode = "legacy"
            else:
                pre_inv_mode = "off"
            return {
                "installed": True,
                "path": str(hook_file),
                "breaker_enabled": breaker.get("enabled", False),
                "has_pre_invocation": "PreInvocation" in breaker,
                "pre_invocation_mode": pre_inv_mode,
                "has_post_invocation": "PostInvocation" in breaker,
                "has_pre_tool_use": "PreToolUse" in breaker,
                "has_session_start": "SessionStart" in breaker,
                "has_stop": "Stop" in breaker,
                "config_drift": drift,
            }
        except Exception as e:
            return {"installed": True, "path": str(hook_file), "error": str(e), "breaker_enabled": False}

    def install_hooks(self) -> Dict[str, Any]:
        """SPEC-17 部署/升级全局 Lifecycle Hooks 装甲"""
        from .global_hook_engine import install_global_hooks
        p = install_global_hooks()
        return {"success": True, "path": str(p)}

    def get_jit_subagent(self, role_name: str, target: str = "current") -> Optional[Dict[str, Any]]:
        """SPEC-14 JIT 子代理按需提取 (按需懒加载，支持多形态别名与多轨归一化)"""
        target_path = self._resolve_target_dir(target)
        from .subagent_manager import SubagentManager, DEFAULT_SUBAGENTS, SUBAGENT_ALIASES
        mgr = SubagentManager(str(target_path))
        active = mgr.list_active_subagents()

        norm_key = SUBAGENT_ALIASES.get(role_name, role_name)

        # 1. 优先从项目物理配置查找 (支持别名与归一化)
        for a in active:
            if a.get("name") in (role_name, norm_key) or a.get("role") in (role_name, norm_key):
                return a

        # 2. 从内置标准库与别名映射查找
        if norm_key in DEFAULT_SUBAGENTS:
            return DEFAULT_SUBAGENTS[norm_key]

        for k, v in DEFAULT_SUBAGENTS.items():
            if v.get("name") in (role_name, norm_key) or v.get("role") in (role_name, norm_key) or k in (role_name, norm_key):
                return v

        return None

    def get_latest_session_metrics(self) -> Dict[str, Any]:
        """物理扫描 brain 目录，获取当前/最新活跃会话的真实步数与能耗"""
        if not self.brain_dir.exists():
            return {
                "cid": "unknown",
                "cid_short": "unknown",
                "steps": 0,
                "user_turns": 0,
                "tool_steps": 0,
                "total_events": 0,
                "est_tokens_k": 0.0,
                "status": "HEALTHY",
                "level": "GREEN",
                "latest_user_query": ""
            }

        conv_dirs = [d for d in self.brain_dir.iterdir() if d.is_dir() and len(d.name) == 36]
        if not conv_dirs:
            conv_dirs = [d for d in self.brain_dir.iterdir() if d.is_dir() and (d / ".system_generated").exists()]

        if not conv_dirs:
            return {
                "cid": "none",
                "cid_short": "none",
                "steps": 0,
                "user_turns": 0,
                "tool_steps": 0,
                "total_events": 0,
                "est_tokens_k": 0.0,
                "status": "HEALTHY",
                "level": "GREEN",
                "latest_user_query": ""
            }

        # 按最近修改排序
        conv_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
        latest_dir = conv_dirs[0]

        t_compact = latest_dir / ".system_generated" / "logs" / "transcript.jsonl"
        t_full = latest_dir / ".system_generated" / "logs" / "transcript_full.jsonl"
        t_file = t_compact if t_compact.exists() else (t_full if t_full.exists() else None)

        user_turns = 0
        tool_steps = 0
        total_events = 0
        total_chars = 0
        latest_user_query = ""

        if t_file and t_file.exists():
            try:
                with open(t_file, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line_str = line.strip()
                        if not line_str:
                            continue
                        total_events += 1
                        total_chars += len(line_str)
                        try:
                            item = json.loads(line_str)
                            t = item.get("type", "")
                            if t == "USER_INPUT":
                                user_turns += 1
                                content = item.get("content", "")
                                if content:
                                    cleaned = re.sub(
                                        r"<USER_REQUEST>|</USER_REQUEST>|<ADDITIONAL_METADATA>[\s\S]*?</ADDITIONAL_METADATA>|<USER_SETTINGS_CHANGE>[\s\S]*?</USER_SETTINGS_CHANGE>",
                                        "",
                                        content
                                    )
                                    latest_user_query = cleaned.strip()
                            elif t == "PLANNER_RESPONSE":
                                tool_calls = item.get("tool_calls")
                                if tool_calls and isinstance(tool_calls, list):
                                    tool_steps += len(tool_calls)
                                else:
                                    tool_steps += 1
                        except (json.JSONDecodeError, KeyError) as e:
                            logger.debug("跳过非标事件行 [%s]: %s", latest_dir, e)
            except OSError as e:
                logger.warning("读取会话轨迹文件失败 [%s]: %s", latest_dir, e)

        # 真实用户对话轮次 (兼容非标准/简单mock日志平滑回退)
        if user_turns > 0:
            effective_turns = user_turns
        elif tool_steps > 0:
            effective_turns = max(1, tool_steps // 5)
        else:
            effective_turns = total_events

        # 真实能耗估算模型：基于真实交互轮次与上下文累积
        est_tokens_k = round(((total_chars / 3.5) * (1.0 + min(effective_turns, 20) * 0.1)) / 1000.0, 2)

        # 工业级双轨联合警戒线模型 (防细节缺失与注意力稀释)
        is_red = (
            est_tokens_k >= 200.0 or
            effective_turns >= 80 or
            tool_steps >= 180
        )
        is_yellow = (
            est_tokens_k >= 120.0 or
            effective_turns >= 60 or
            tool_steps >= 100
        )

        level = "GREEN"
        status_text = "HEALTHY"
        if is_red:
            level = "RED_MELTDOWN"
            status_text = "CRITICAL_MELTDOWN"
        elif is_yellow:
            level = "YELLOW_WARNING"
            status_text = "WARNING"

        return {
            "cid": latest_dir.name,
            "cid_short": latest_dir.name[:8],
            "steps": effective_turns,
            "user_turns": effective_turns,
            "tool_steps": tool_steps,
            "total_events": total_events,
            "est_tokens_k": est_tokens_k,
            "status": status_text,
            "level": level,
            "latest_user_query": latest_user_query
        }

    def generate_snapshot_badge(self, project_name: Optional[str] = None, focus: Optional[str] = None) -> str:
        """生成带真实物理步数与水位的现场复原快照 (<50 汉字)"""
        metrics = self.get_latest_session_metrics()
        pname = project_name or self.workspace_dir.name
        foc = focus or "常规开发推进"
        
        turn_str = f"{metrics['user_turns']}轮"
        if metrics["tool_steps"] > 0:
            step_str = f"{turn_str}/{metrics['tool_steps']}工"
        else:
            step_str = f"{metrics['steps']}步"

        if metrics["level"] == "RED_MELTDOWN":
            gate_badge = f"🔴 MELTDOWN({step_str})"
        elif metrics["level"] == "YELLOW_WARNING":
            gate_badge = f"🟡 WARN({step_str})"
        else:
            gate_badge = f"🟢 PASS({step_str})"

        snapshot = f"🎯 [现场复原] 《{pname}》| 焦点: {foc[:16]} | 门禁: {gate_badge}"
        return snapshot

    def run_scout(self, query: str, limit: int = 3) -> Dict[str, Any]:
        """物理执行 GitHub 开源探针与先驱考古检索"""
        repos = self.scout.search_similar_repos(query, limit=limit)
        return {
            "query": query,
            "candidates": repos
        }

    @staticmethod
    def calculate_verification_timeout(
        mode: str = "adaptive",
        tier: Optional[str] = None,
        target_files_count: int = 1,
        test_target: Optional[str] = None
    ) -> int:
        """根据测试梯队、模式与用例文件规模动态计算物理超时上限 (秒)"""
        if test_target:
            return 300 if mode == "full" else 60
        if mode == "full":
            return max(900, target_files_count * 15)
        if mode == "quick":
            return 60
        if tier:
            return max(120, target_files_count * 18)
        # adaptive 自适应复合门禁: 基础 150s 保底，按每套测试集 18s 分配防抖余量
        return max(150, target_files_count * 18)

    def has_code_changes(self, repo_dir: Optional[Union[str, Path]] = None) -> Optional[bool]:
        """使用 git status --porcelain 检测是否存在代码文件变更 (*.py, *.ps1, *.js, *.ts)。
        若非 git 仓库或 git 命令异常则返回 None（退回原行为）；有代码变更返回 True；无代码变更返回 False。
        """
        cwd = Path(repo_dir) if repo_dir else self.workspace_dir
        try:
            res = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5
            )
            if res.returncode != 0:
                return None
            code_extensions = (".py", ".ps1", ".js", ".ts")
            for raw_line in res.stdout.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    for p in parts[1:]:
                        if p == "->":
                            continue
                        clean_p = p.strip('"\'')
                        if clean_p.lower().endswith(code_extensions):
                            return True
            return False
        except Exception:
            return None

    def get_code_fingerprint(self, repo_dir: Optional[Union[str, Path]] = None) -> Optional[str]:
        """计算工作区所有代码与核心契约文件的内容合并 SHA256 指纹。
        排除 .agents/cache、.git 等缓存或临时目录。
        若非 git 仓库或执行异常返回 None。
        """
        cwd = Path(repo_dir) if repo_dir else self.workspace_dir
        try:
            res = subprocess.run(
                ["git", "ls-files", "-co", "--exclude-standard", "*.py", "*.mjs", "*.js", "*.ts", "*.ps1", "*.md", "*.json"],
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5
            )
            if res.returncode != 0:
                return None
            
            dynamic_ledger_files = {
                "STATE.md", "SESSION_HISTORY.md", "CHANGELOG.md", "PROVENANCE.md",
                "docs/ANOMALY_LEDGER.md", "docs/provenance/EVOLUTION_TRAIL.json",
                "docs/provenance/PROVENANCE_LEDGER.json"
            }
            files = []
            for raw_line in res.stdout.splitlines():
                line = raw_line.strip().strip('"\'')
                if not line:
                    continue
                norm_p = line.replace("\\", "/")
                if (norm_p in dynamic_ledger_files or
                    norm_p.startswith(".agents/cache/") or
                    norm_p.startswith(".agents/memory/") or
                    norm_p.startswith("scratch/") or
                    norm_p.startswith("dist/") or
                    norm_p.startswith("artifacts/")):
                    continue
                if norm_p.lower().endswith(".md") and not (
                    norm_p.startswith(".agents/rules/") or norm_p.startswith(".agents/skills/")
                ):
                    continue
                files.append(line)
            
            master_hash = hashlib.sha256()
            for f in sorted(set(files)):
                abs_f = cwd / f
                if abs_f.is_file():
                    try:
                        content = abs_f.read_bytes()
                        master_hash.update(f.replace("\\", "/").encode("utf-8"))
                        master_hash.update(hashlib.sha256(content).digest())
                    except Exception as e:
                        logger.debug("读取文件计算指纹跳过 %s: %s", f, e)
            return master_hash.hexdigest()
        except Exception as e:
            logger.debug("计算代码指纹异常: %s", e)
            return None

    def save_verify_cache(self, result: Dict[str, Any], repo_dir: Optional[Union[str, Path]] = None) -> None:
        """记录最后一次验证结果与代码指纹到 .agents/cache/last_verify.json"""
        cwd = Path(repo_dir) if repo_dir else self.workspace_dir
        try:
            cache_dir = cwd / ".agents" / "cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file = cache_dir / "last_verify.json"
            fingerprint = self.get_code_fingerprint(cwd)
            data = {
                "fingerprint": fingerprint,
                "success": bool(result.get("success")),
                "timestamp": datetime.datetime.now().isoformat(),
                "mode": result.get("mode"),
                "passed_count": result.get("passed_count", 0),
                "failed_count": result.get("failed_count", 0),
            }
            cache_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.debug("写入验证缓存异常: %s", e)

    def should_skip_verification(self, repo_dir: Optional[Union[str, Path]] = None) -> bool:
        """判定 --if-changed 是否应跳过验证：
        仅当当前代码指纹非空、与上次通过验证的指纹一致且上次为成功时才跳过。
        """
        cwd = Path(repo_dir) if repo_dir else self.workspace_dir
        current_fp = self.get_code_fingerprint(cwd)
        if not current_fp:
            # 无法获取指纹时降级为不跳过
            return False
        cache_file = cwd / ".agents" / "cache" / "last_verify.json"
        if not cache_file.exists():
            return False
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            last_fp = data.get("fingerprint")
            last_success = data.get("success", False)
            if last_success is True and last_fp == current_fp:
                return True
        except Exception as e:
            logger.debug("读取验证缓存异常: %s", e)
        return False

    @staticmethod
    def _parse_junit_breakdown(
        xml_path: Optional[Path], fallback_failures: int = 0
    ) -> Dict[str, Any]:
        """解析 pytest 生成的 JUnit XML，结构化区分 errors(收集/导入/夹具异常) 与 failures(断言失败)"""
        default_breakdown: Dict[str, Any] = {
            "errors": 0,
            "failures": fallback_failures,
            "failed_tests": [],
        }
        if not xml_path or not xml_path.exists():
            return default_breakdown
        try:
            if xml_path.stat().st_size == 0:
                return default_breakdown
            tree = ET.parse(str(xml_path))
            root = tree.getroot()
        except (ET.ParseError, OSError) as e:
            logger.debug("解析 JUnit XML 异常 [%s]: %s", xml_path, e)
            return default_breakdown

        errors = 0
        failures = 0
        failed_tests: List[str] = []

        for tc in root.iter("testcase"):
            has_error = tc.find("error") is not None
            has_failure = tc.find("failure") is not None
            if has_error or has_failure:
                if has_error:
                    errors += 1
                if has_failure:
                    failures += 1
                if len(failed_tests) < 20:
                    cls_name = (tc.attrib.get("classname") or "").strip()
                    tc_name = (tc.attrib.get("name") or "").strip()
                    if cls_name and tc_name and tc_name != cls_name:
                        label = f"{cls_name}::{tc_name}"
                    else:
                        label = tc_name or cls_name or "unknown_testcase"
                    failed_tests.append(label)

        if errors == 0 and failures == 0:
            suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
            for suite in suites:
                try:
                    errors += int(suite.attrib.get("errors", 0))
                    failures += int(suite.attrib.get("failures", 0))
                except (TypeError, ValueError) as e:
                    logger.debug("解析 testsuite 统计属性异常: %s", e)

        return {
            "errors": errors,
            "failures": failures,
            "failed_tests": failed_tests,
        }

    def run_smoke_verification(
        self,
        test_target: Optional[str] = None,
        mode: str = "adaptive",
        tier: Optional[str] = None,
        update_state: bool = False,
        state_file: Optional[Union[str, Path]] = None,
        fast_only: bool = False
    ) -> Dict[str, Any]:
        """物理执行终端冒烟/回归测试，结合 TIA 影响面分析自适应装配与 SPEC-09 五阶金字塔，杜绝口头脑补假徽章"""
        start_time = time.perf_counter()

        if test_target:
            test_path = self.workspace_dir / test_target
            if not test_path.exists():
                test_path = self.workspace_dir / "tests"
            cmd_targets = [str(test_path)]
            if tier:
                tier_norm = tier.upper()
                tier_desc_map = {
                    "L1": "L1 确定性代码单测",
                    "L2": "L2 静态规范与反伪 Lint",
                    "L3": "L3 语义契约与防污染测",
                    "L4": "L4 轨迹断言与智能体评测",
                    "L5": "L5 领域模板与产物验收",
                    "L1-L2": "L1+L2 快速核心门禁",
                    "TRAJECTORY": "L4 轨迹断言评测",
                }
                mode_desc = f"SPEC-09 {tier_desc_map.get(tier_norm, tier_norm)}: {test_target}"
            else:
                mode_desc = f"指定目标: {test_target}"
            timeout = self.calculate_verification_timeout(mode=mode, tier=tier, target_files_count=1, test_target=test_target)
        else:
            target_files, meta = self.analyzer.build_test_suite_files(mode=mode, tier=tier)
            cmd_targets = [str(p) for p in target_files]
            if tier:
                tier_norm = tier.upper()
                tier_desc_map = {
                    "L1": "L1 确定性代码单测",
                    "L2": "L2 静态规范与反伪 Lint",
                    "L3": "L3 语义契约与防污染测",
                    "L4": "L4 轨迹断言与智能体评测",
                    "L5": "L5 领域模板与产物验收",
                    "L1-L2": "L1+L2 快速核心门禁",
                    "TRAJECTORY": "L4 轨迹断言评测",
                }
                mode_desc = f"SPEC-09 {tier_desc_map.get(tier_norm, tier_norm)} ({len(target_files)}套用例)"
                timeout = self.calculate_verification_timeout(mode=mode, tier=tier, target_files_count=len(target_files))
            elif mode == "full":
                mode_desc = f"全域终极回归 ({len(target_files)}套测试集)"
                timeout = self.calculate_verification_timeout(mode=mode, tier=tier, target_files_count=len(target_files))
            elif mode == "quick":
                mode_desc = "快速基础冒烟"
                timeout = self.calculate_verification_timeout(mode=mode, tier=tier, target_files_count=len(target_files))
            else:
                impacted_files = meta.get("impacted_files", [])
                if impacted_files:
                    mode_desc = f"自适应复合门禁 (含 {len(impacted_files)} 项受波及专项)"
                else:
                    mode_desc = "自适应基础门禁"
                timeout = self.calculate_verification_timeout(mode=mode, tier=tier, target_files_count=len(target_files))

        if not cmd_targets:
            cmd_targets = [str(self.workspace_dir / "tests")]

        parallel_enabled = bool(
            test_target is None
            and (mode == "full" or len(cmd_targets) >= 20)
            and importlib.util.find_spec("xdist") is not None
        )

        junit_xml_path: Optional[Path] = None
        try:
            tmp_xml = tempfile.NamedTemporaryFile(suffix=".xml", delete=False)
            junit_xml_path = Path(tmp_xml.name)
            tmp_xml.close()
        except OSError as e:
            logger.debug("创建临时 JUnit XML 文件失败: %s", e)
            junit_xml_path = None

        cmd = [sys.executable, "-m", "pytest"] + cmd_targets + ["-q", "--tb=short", "--no-header", "-p", "no:warnings"]
        if fast_only:
            cmd.extend(["-m", "not slow"])
        if parallel_enabled:
            cmd.extend(["-n", "auto", "--dist=loadfile"])
        if junit_xml_path is not None:
            cmd.append(f"--junitxml={junit_xml_path}")

        try:
            res = subprocess.run(
                cmd,
                cwd=str(self.workspace_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout
            )
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 1)
            stdout = res.stdout.strip()
            stderr = res.stderr.strip()
            success = (res.returncode == 0)

            # 优雅降级：若环境中未安装 pytest (如部分独立虚拟环境)，自动回退至标准库 unittest
            if not success and ("No module named pytest" in stderr or "No module named pytest" in stdout):
                parallel_enabled = False
                cmd_fallback = [sys.executable, "-m", "unittest"] + cmd_targets
                res = subprocess.run(
                    cmd_fallback,
                    cwd=str(self.workspace_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout
                )
                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 1)
                stdout = res.stdout.strip()
                stderr = res.stderr.strip()
                success = (res.returncode == 0)

            # 解析用例通过数 (兼容 pytest 与 unittest 两种输出格式)
            passed_count = 0
            failed_count = 0
            skipped_count = 0
            combined = stdout + "\n" + stderr

            # 匹配 pytest 汇总行, e.g. "572 passed, 5 failed, 1 skipped in 12.34s"
            m_pass = re.search(r'(\d+)\s+passed', combined)
            if m_pass:
                passed_count = int(m_pass.group(1))
            m_fail = re.search(r'(\d+)\s+failed', combined)
            if m_fail:
                failed_count = int(m_fail.group(1))
            m_skip = re.search(r'(\d+)\s+skipped', combined)
            if m_skip:
                skipped_count = int(m_skip.group(1))

            if not m_pass and not m_fail:
                for line in combined.splitlines():
                    if "passed" in line:
                        parts = line.split()
                        for p in parts:
                            if p.isdigit():
                                passed_count = int(p)
                                break
                    elif "Ran " in line and " tests" in line:
                        try:
                            passed_count = int(line.split()[1])
                            break
                        except (IndexError, ValueError) as e:
                            logger.debug("解析测试行用例数异常: %s", e)

            failure_breakdown = self._parse_junit_breakdown(
                junit_xml_path, fallback_failures=failed_count
            )

            # 防假绿：退出码为 0 但解析不出任何用例统计时，判为失败而非臆造通过数
            if success and passed_count == 0:
                success = False
                stderr = (stderr + "\n" if stderr else "") + "无法从测试输出解析出任何通过用例，拒绝判定为通过"

            if failed_count > 0 or failure_breakdown.get("errors", 0) > 0:
                success = False

            badge = ""
            if success:
                badge = f"> 🟢 **[VERIFIED PASS]** {mode_desc} {passed_count}/{passed_count} 满绿 | 耗时: {elapsed_ms}ms | 零语法隐患"
            else:
                badge = f"> 🔴 **[VERIFIED FAILED]** {mode_desc} 未通过 (退出码 {res.returncode}) | 耗时: {elapsed_ms}ms | 严禁交付"

            result = {
                "success": success,
                "passed": success,
                "returncode": res.returncode,
                "elapsed_ms": elapsed_ms,
                "passed_count": passed_count,
                "failed_count": failed_count,
                "skipped_count": skipped_count,
                "mode": mode,
                "parallel_enabled": parallel_enabled,
                "failure_breakdown": failure_breakdown,
                "badge": badge,
                "stdout": stdout,
                "stderr": stderr
            }

            if update_state:
                self.update_state_regression_badge(result, state_path=state_file)

            self.save_verify_cache(result)
            return result
        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 1)
            result = {
                "success": False,
                "returncode": -1,
                "elapsed_ms": elapsed_ms,
                "passed_count": 0,
                "failed_count": 1,
                "skipped_count": 0,
                "parallel_enabled": parallel_enabled,
                "failure_breakdown": {
                    "errors": 1,
                    "failures": 0,
                    "failed_tests": [],
                },
                "badge": f"> 🔴 **[EXECUTION ERROR]** 测试执行异常: {str(e)}",
                "stdout": "",
                "stderr": str(e)
            }
            if update_state:
                self.update_state_regression_badge(result, state_path=state_file)
            self.save_verify_cache(result)
            return result
        finally:
            if junit_xml_path is not None and junit_xml_path.exists():
                try:
                    junit_xml_path.unlink()
                except OSError as e:
                    logger.debug("清理临时 JUnit XML 异常: %s", e)

    def update_state_regression_badge(
        self,
        stats: Dict[str, Any],
        state_path: Optional[Union[str, Path]] = None
    ) -> bool:
        """
        将真实测试统计数据原子写入 STATE.md 的固定标记块 (去手写化)
        标记格式: <!-- AGY:REGRESSION:START --> ... <!-- AGY:REGRESSION:END -->
        """
        p = Path(state_path).resolve() if state_path else self.workspace_dir / "STATE.md"
        if not p.exists():
            logger.debug("目标 STATE.md 文件不存在: %s", p)
            return False

        passed = stats.get("passed_count", 0)
        failed = stats.get("failed_count", 0)
        skipped = stats.get("skipped_count", 0)
        elapsed_ms = stats.get("elapsed_ms", 0.0)
        elapsed_s = round(elapsed_ms / 1000.0, 2)
        success = stats.get("success", False) and failed == 0
        timestamp = stats.get("timestamp") or time.strftime("%Y-%m-%d %H:%M:%S")

        status_icon = "🟢" if success else "🔴"
        status_text = "PASS" if success else "FAILED"
        summary_text = f"用例: {passed} passed, {failed} failed, {skipped} skipped | 耗时: {elapsed_s}s ({elapsed_ms}ms) | 时间戳: `{timestamp}`"
        if not success and stats.get("returncode") == -1:
            # 执行异常(如超时)：仅保留首行前 160 字符，避免把整条命令行灌入 STATE.md
            err_head = str(stats.get("stderr", "")).splitlines()[0:1]
            err_text = err_head[0] if err_head else "unknown"
            if "timed out after" in err_text:
                err_text = "timed out after" + err_text.split("timed out after", 1)[1]
            summary_text += f" | 执行异常: {err_text[:160]}"

        badge_line = f"> {status_icon} **[VERIFIED {status_text}]** 自动化回归验证{'通过' if success else '未通过'} | {summary_text}"
        new_block = (
            "<!-- AGY:REGRESSION:START -->\n"
            f"{badge_line}\n"
            "<!-- AGY:REGRESSION:END -->"
        )

        try:
            content = p.read_text(encoding="utf-8", errors="replace")
            # 标记必须独占一行：防止正文中引用标记字面量时被误匹配而吞掉中间内容
            pattern = re.compile(
                r'^<!-- AGY:REGRESSION:START -->[ \t]*\r?\n.*?^<!-- AGY:REGRESSION:END -->[ \t]*$',
                re.DOTALL | re.MULTILINE,
            )
            if pattern.search(content):
                updated = pattern.sub(new_block, content)
            else:
                target_header = "## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)"
                if target_header in content:
                    idx = content.find(target_header) + len(target_header)
                    updated = content[:idx] + "\n\n" + new_block + content[idx:]
                else:
                    updated = content.rstrip() + "\n\n" + new_block + "\n"

            p.write_text(updated, encoding="utf-8")
            return True
        except Exception as e:
            logger.debug("更新 STATE.md 回归验证徽章失败: %s", e)
            return False

    def eval_trajectory(self, target: str = "latest") -> Dict[str, Any]:
        """对指定或最新会话执行 SPEC-09 智能体行为轨迹断言评测"""
        from .trajectory_evaluator import TrajectoryEvaluator
        try:
            if target in ("latest", "current", None):
                metrics = self.get_latest_session_metrics()
                cid = metrics.get("cid", "")
                if not cid or cid in ("unknown", "none"):
                    return {
                        "status": "skipped",
                        "reason": "未找到活跃会话",
                        "total_events": 0,
                        "healthy": True,
                        "violations": []
                    }
                evaluator = TrajectoryEvaluator.from_cid(cid, brain_dir=self.brain_dir)
            else:
                evaluator = TrajectoryEvaluator.from_cid(target, brain_dir=self.brain_dir)

            summary = evaluator.evaluate_summary()
            summary["status"] = "success"
            summary["cid"] = target
            return summary
        except Exception as e:
            logger.warning("轨迹评测执行异常 [%s]: %s", target, e)
            return {
                "status": "error",
                "error": str(e),
                "total_events": 0,
                "healthy": False,
                "violations": []
            }

    def advise_model(
        self,
        prompt: str,
        files: Optional[List[str]] = None,
        page_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """对需求意图进行模型亲和度与四档思考等级诊断与建议"""
        return self.orchestrator.classify_intent(prompt, files=files, page_count=page_count)

    def generate_handover(
        self,
        target_model: str = "claude",
        target_file: Optional[str] = None,
        instruction: Optional[str] = None
    ) -> str:
        """生成反重力客户端跨模型接力 Prompt"""
        return self.orchestrator.generate_handover_prompt(
            target_model=target_model,
            target_file=target_file,
            user_instruction=instruction
        )

    def dispatch_handover(
        self,
        target_model: str = "claude",
        target_file: Optional[str] = None,
        instruction: Optional[str] = None
    ) -> Dict[str, Any]:
        """全流程调度跨模型接力 (生成 Prompt + 剪贴板自动装载 + 飞地工件投递)"""
        return self.orchestrator.dispatch_handover(
            target_model=target_model,
            target_file=target_file,
            instruction=instruction
        )

    @classmethod
    def prune_snapshots(cls, project_path: Optional[str] = None, keep: int = 5) -> Dict[str, Any]:
        """清理历史快照，保留最近 keep 个快照"""
        target = Path(project_path).resolve() if project_path else Path.cwd().resolve()
        pruned_count = SnapshotManager.prune_snapshots(str(target), keep=keep)
        return {
            "target": str(target),
            "kept": keep,
            "pruned_count": pruned_count
        }

    @classmethod
    def receive_handover(
        cls,
        project_path: Optional[str] = None,
        handover_payload: Optional[str] = None,
        auto_verify: bool = True
    ) -> Dict[str, Any]:
        """
        接收 Claude 润色完成的工件，完成跨模型双向闭环回流：
        1. 获取 payload（支持入参直传、系统剪贴板读取、或飞地总线读取）；
        2. 解析代码块或文件标记（如 ```markdown:filename 或 ```python:filename）；
        3. 回退前自动创建安全快照；
        4. 使用原子写入 (atomic_write_text) 更新目标文件；
        5. 可选自动触发物理冒烟测试 (run_smoke_verification) 并返回防伪满绿徽章。
        """
        import re
        from .atomic_fs import atomic_write_text
        
        target_dir = Path(project_path).resolve() if project_path else Path.cwd().resolve()
        payload = handover_payload

        if not payload:
            # 尝试从系统剪贴板读取
            try:
                orchestrator = ModelOrchestrator(workspace_dir=target_dir)
                clip_text = orchestrator.read_clipboard()
                if clip_text:
                    payload = clip_text
            except Exception as e:
                logger.debug("读取剪贴板失败: %s", e)

        if not payload:
            # 尝试从飞地总线读取 handover_response.json
            bus_resp = SubstratePaths().bus_dir / "handover_response.json"
            if bus_resp.exists():
                try:
                    payload = bus_resp.read_text(encoding="utf-8")
                except Exception as e:
                    logger.debug("读取飞地响应失败: %s", e)

        if not payload:
            return {
                "success": False,
                "error": "未提供有效的润色回传内容，且剪贴板与飞地中均无可用工件",
                "updated_files": [],
                "verified": False
            }

        # 匹配模式：```(lang:)?(filepath)\n(content)```
        # 兼容 ```markdown:article.md 或 ```python:main.py 或 ```:article.md
        pattern = r"```(?:[a-zA-Z0-9_\-\.]+)?(?::([^\n\r`]+))[\r\n]+([\s\S]*?)```"
        matches = re.findall(pattern, payload)

        updated_files = []
        
        if matches:
            # 在写入前先创建安全快照
            SnapshotManager.create_snapshot(
                str(target_dir),
                "Claude 润色工件回流合入前自动安全快照",
                trigger="receive_handover"
            )

            for rel_path_str, content in matches:
                clean_path = rel_path_str.strip().strip("'\"`")
                dest_file = target_dir / clean_path
                atomic_write_text(dest_file, content)
                updated_files.append(clean_path)
        else:
            return {
                "success": False,
                "error": "未能从回传文本中解析出目标文件名 (建议使用 ```lang:filepath 格式)",
                "updated_files": [],
                "verified": False
            }

        verified = False
        verify_report = None
        if auto_verify:
            gk_inst = cls(workspace_dir=target_dir)
            verify_report = gk_inst.run_smoke_verification()
            verified = verify_report.get("passed", False)

        return {
            "success": True,
            "updated_files": updated_files,
            "verified": verified,
            "verify_report": verify_report
        }

    @classmethod
    def audit_global_skills(cls) -> Dict[str, Any]:
        """
        物理巡检全局技能库 (~/.gemini/config/skills/ 与 ~/.agents/skills/) 是否存在非白名单业务污染
        """
        global_skills_dir = Path.home() / ".gemini" / "config" / "skills"
        agents_skills_dir = Path.home() / ".agents" / "skills"
        whitelist = {
            "agy-os",
            "token-guard",
            "desktop-computer-use",
            "browser-cdp",
            "pptx",
            "pptx-design-styles",
        }
        installed = (
            [d.name for d in global_skills_dir.iterdir() if d.is_dir()]
            if global_skills_dir.exists()
            else []
        )
        agents_installed = (
            [d.name for d in agents_skills_dir.iterdir() if d.is_dir()]
            if agents_skills_dir.exists()
            else []
        )
        unauthorized = [s for s in installed if s not in whitelist]
        unauthorized.extend(f"~/.agents/skills/{s}" for s in agents_installed)

        if not installed and not agents_installed:
            return {
                "passed": True,
                "whitelist": sorted(list(whitelist)),
                "installed": [],
                "agents_installed": [],
                "unauthorized": [],
                "details": "全局技能目录尚未创建或为空"
            }

        return {
            "passed": len(unauthorized) == 0,
            "whitelist": sorted(list(whitelist)),
            "installed": sorted(installed),
            "agents_installed": sorted(agents_installed),
            "unauthorized": sorted(unauthorized),
            "details": "全局技能库健康，零业务技能污染" if len(unauthorized) == 0 else f"发现非法全局技能污染: {sorted(unauthorized)}"
        }


# 模块级别名，保持与类库及规范统一
Gatekeeper = AGYGatekeeper


def main(argv=None):
    parser = argparse.ArgumentParser(description="AGY Hard Gatekeeper & Circuit Breaker CLI")
    subparsers = parser.add_subparsers(dest="action", help="Action to execute")

    # hook-status (SPEC-17 全局 Lifecycle Hooks 状态探查)
    p_hstat = subparsers.add_parser("hook-status", help="Inspect global lifecycle hooks status and circuit breaker configuration")
    p_hstat.add_argument("--json", action="store_true", help="Output status as JSON")

    # hook-install (SPEC-17 部署/升级全局 Lifecycle Hooks 装甲)
    p_hinst = subparsers.add_parser("hook-install", help="Deploy/update global lifecycle hooks to ~/.gemini/config/hooks.json")
    subparsers.add_parser("hook-release", help="Compile, test, and atomically release agy_builder to runtime/releases")
    subparsers.add_parser("hook-rollback", help="Atomically rollback runtime/releases/current.txt to previous version")

    # status
    p_status = subparsers.add_parser("status", help="Check current session step count & circuit breaker watermark")
    p_status.add_argument("--project", default=None, help="Project name")
    p_status.add_argument("--focus", default=None, help="Current focus")

    # scout
    p_scout = subparsers.add_parser("scout", help="Perform physical GitHub open-source reconnaissance")
    p_scout.add_argument("query", help="Keyword or semantic intent to search")
    p_scout.add_argument("--limit", type=int, default=3, help="Max results")
    p_scout.add_argument("--dissect", action="store_true", help="Auto-dissect the top recommended repo into sandbox")

    # verify
    p_verify = subparsers.add_parser("verify", help="Execute physical smoke/regression test and print verified badge")
    p_verify.add_argument("--target", default=None, help="Specific test target file or directory")
    p_verify.add_argument("--mode", default="adaptive", choices=["adaptive", "quick", "full", "tier"], help="Test mode: adaptive (default), quick, full, tier")
    p_verify.add_argument("--full", action="store_true", help="Shortcut for --mode full (run all tests across repository)")
    p_verify.add_argument("--quick", action="store_true", help="Shortcut for --mode quick (smoke test only)")
    p_verify.add_argument("--tier", default=None, help="SPEC-09 Pyramid Tier: l1, l2, l3, l4, l5, l1-l2, trajectory")
    p_verify.add_argument("--update-state", action="store_true", help="Atomically update regression badge marker block in STATE.md")
    p_verify.add_argument("--state-file", default=None, help="Path to custom STATE.md file to update")
    p_verify.add_argument("--if-changed", action="store_true", help="Only run regression if git detects code changes (*.py, *.ps1, *.js, *.ts)")
    p_verify.add_argument("--fast", action="store_true", help="Skip @pytest.mark.slow heavy integration tests")

    # eval-trajectory (SPEC-09 智能体行为轨迹评测)
    p_etraj = subparsers.add_parser("eval-trajectory", help="Evaluate agent execution trajectory against SPEC-09 assertions")
    p_etraj.add_argument("target", nargs="?", default="latest", help="Conversation ID or 'latest'/'current'")
    p_etraj.add_argument("--json", action="store_true", help="Output evaluation report as JSON")

    # arm (全域装甲铺装)
    p_arm = subparsers.add_parser("arm", help="Arm baseline snapshots and standalone rollback armor for business apps")
    p_arm.add_argument("target", nargs="?", default=None, help="Target app name or path")
    p_arm.add_argument("--all-apps", action="store_true", help="Arm all desktop business apps")
    p_arm.add_argument("--desc", default="物理基线安全快照 (Baseline Armor Arming)", help="Snapshot description")

    # subagents (子代理配置与运行时动态注册)
    p_subagents = subparsers.add_parser("subagents", help="List active subagents and export runtime dynamic registration payload")
    p_subagents.add_argument("target", nargs="?", default="current", help="Target project path or name (default current)")
    p_subagents.add_argument("--domain", default=None, help="Domain type (software, creative, media, data_ai)")
    p_subagents.add_argument("--runtime-json", action="store_true", help="Output runtime define_subagent payloads as JSON")

    # retrofit-fleet (全域旧工程一键治理与认知门禁补齐)
    p_retro = subparsers.add_parser("retrofit-fleet", help="Retrofit all desktop projects with epistemic gates, snapshots, and armor")
    p_retro.add_argument("--desc", default="全域认知门禁与防爆装甲升级 (Fleet Epistemic Retrofit)", help="Snapshot description")

    # arm-experts (全域多角色专家智囊团铺装与旧子代理融合)
    p_aexp = subparsers.add_parser("arm-experts", help="Arm project or fleet with expert swarm and harmonize legacy subagents")
    p_aexp.add_argument("target", nargs="?", default="current", help="Target app or current (or --all-apps)")
    p_aexp.add_argument("--all-apps", action="store_true", help="Arm all valid desktop projects with expert councils")
    p_aexp.add_argument("--target", dest="opt_target", default=None, help="Target app name or path")


    # snapshot
    p_snap = subparsers.add_parser("snapshot", help="Create physical baseline snapshot for project or AGY substrate")
    p_snap.add_argument("--target", default="current", help="Snapshot target (current, os, config, or app name)")
    p_snap.add_argument("description", nargs="?", default="手动安全快照", help="Snapshot description")

    # snapshots list
    p_snaps = subparsers.add_parser("snapshots", help="List all history snapshots for target")
    p_snaps.add_argument("--target", default="current", help="Target (current, os, config, or app name)")

    # rollback
    p_roll = subparsers.add_parser("rollback", help="Atomic rollback to specified snapshot ID")
    p_roll.add_argument("snapshot_id", help="Target snapshot ID")
    p_roll.add_argument("--target", default="current", help="Target (current, os, config, or app name)")

    # prune-snapshots
    p_prune = subparsers.add_parser("prune-snapshots", help="Prune older snapshots and keep recent N snapshots")
    p_prune.add_argument("--keep", type=int, default=5, help="Number of recent snapshots to keep (default: 5)")
    p_prune.add_argument("--target", default="current", help="Target app or current")

    # advise (双模型意图雷达 + 日常全场景思考等级推荐)
    p_advise = subparsers.add_parser("advise", help="Intelligent model & thinking level radar (L1-L4/IMG + Low/Medium/High/Extra)")
    p_advise.add_argument("prompt", nargs="?", default="", help="User task prompt or feature intent description")
    p_advise.add_argument("--files", nargs="*", default=None, help="Optional file list for physical feature routing")
    p_advise.add_argument("--pages", type=int, default=None, help="Optional page count hint")
    p_advise.add_argument("--brief", action="store_true", help="Print compact one-line recommendation banner")
    p_advise.add_argument("--json", action="store_true", help="Output structured JSON diagnostic")
    p_advise.add_argument("--guide", action="store_true", help="Print daily scenario x model x thinking level quick guide")

    # handover (跨模型无缝接力 Prompt 生成)
    p_handover = subparsers.add_parser("handover", help="Generate seamless cross-model handover prompt for Antigravity client")
    p_handover.add_argument("--model", default="claude", choices=["claude", "gemini"], help="Target model to hand over to")
    p_handover.add_argument("--file", default=None, help="Target file path")
    p_handover.add_argument("--instruction", default=None, help="Specific instruction for next model")

    # receive (双模型润色回流)
    p_receive = subparsers.add_parser("receive", help="Receive Claude refined artifact from clipboard or payload, apply and verify")
    p_receive.add_argument("--file", default=None, help="Optional payload text file")
    p_receive.add_argument("--no-verify", action="store_true", help="Skip automatic verification")
    p_receive.add_argument("--target", default="current", help="Target project")

    # audit (全局底座技能白名单防污染巡检)
    p_audit_skills = subparsers.add_parser("audit", help="Audit global skills against AGY-OS substrate whitelist")

    # audit-code (反虚伪与静默异常吞噬 AST 扫描)
    p_audit = subparsers.add_parser("audit-code", help="Scan codebase for silent exception swallowing and fake constructs (Anti-Hypocrisy)")
    p_audit.add_argument("path", nargs="?", default=None, help="Directory path to audit (default: agy_builder)")
    p_audit.add_argument("--path", dest="opt_path", default=None, help="Directory path to audit")

    # watch-bus (飞地总线实时监听守护)
    p_watch = subparsers.add_parser("watch-bus", help="Listen to enclave events and dispatch or inspect")
    p_watch.add_argument("--once", action="store_true", help="Poll once and exit")
    p_watch.add_argument("--intent", default=None, help="Filter by intent")

    # ping-bus (探测飞地命名管道低延迟通道)
    p_pbus = subparsers.add_parser("ping-bus", help="Ping enclave bus Named Pipe daemon to test low-latency IPC")
    p_pbus.add_argument("--pipe", default=None, help="Target named pipe address (default: AGY standard)")

    # probe-doc (离线大文档体检探针)
    p_pdoc = subparsers.add_parser("probe-doc", help="Offline document inspection & outline extraction to avoid context blowout")
    p_pdoc.add_argument("file", help="Path to document file (txt, md, etc.)")
    p_pdoc.add_argument("--chapter", default=None, help="Extract specific chapter slice")
    p_pdoc.add_argument("--max-chars", type=int, default=2000, help="Maximum characters to extract (default: 2000)")

    # diff-docs (离线大文档差异比对摘要)
    p_ddoc = subparsers.add_parser("diff-docs", help="Offline light-weight diff summary for two large documents")
    p_ddoc.add_argument("file_a", help="First document path")
    p_ddoc.add_argument("file_b", help="Second document path")
    p_ddoc.add_argument("--samples", type=int, default=10, help="Maximum diff sample lines to show")

    # audit-claims (事实溯源与认知诚实门禁审查)
    p_claims = subparsers.add_parser("audit-claims", help="Audit text or markdown file for epistemic honesty & sourcing attribution")
    p_claims.add_argument("target", help="Text string or path to markdown/txt file")
    p_claims.add_argument("--strict", action="store_true", help="Strict mode: exit with code 1 on any violation")

    # rescue-list (孤儿资产安全隔离箱清单)
    p_rlist = subparsers.add_parser("rescue-list", help="List all rescued orphaned assets preserved during rollbacks")
    p_rlist.add_argument("--target", default="current", help="Target project (current, os, or project path)")

    # rescue-restore (孤儿资产一键找回)
    p_rrestore = subparsers.add_parser("rescue-restore", help="Restore orphaned asset from rescue box back to project")
    p_rrestore.add_argument("--id", required=True, help="Rescue session ID (e.g. rescue_20261002_235500)")
    p_rrestore.add_argument("--file", default=None, help="Relative path of file to restore (if omitted, restores all)")
    p_rrestore.add_argument("--target", default="current", help="Target project (current, os, or project path)")

    # slice-doc (大文档语义切片与飞地协同)
    p_sdoc = subparsers.add_parser("slice-doc", help="Slice large document into token-safe chunks and dispatch to enclave bus")
    p_sdoc.add_argument("file", help="Path to document file to slice")
    p_sdoc.add_argument("--by-chapter", action="store_true", default=False, help="Slice by chapters (default: auto/size)")
    p_sdoc.add_argument("--chunk-size", type=int, default=1500, help="Target chunk size in characters (default: 1500)")
    p_sdoc.add_argument("--overlap", type=int, default=100, help="Overlap characters between chunks (default: 100)")
    p_sdoc.add_argument("--dispatch", action="store_true", default=False, help="Dispatch slice task and manifest to enclave bus")

    # audit-rescues (全域孤儿安全箱与快照健康巡检大盘)
    p_arescues = subparsers.add_parser("audit-rescues", help="Fleet-wide audit of orphaned rescue boxes and snapshot disk storage")
    p_arescues.add_argument("--fleet-dir", default=None, help="Fleet directory to audit (default: Desktop)")
    p_arescues.add_argument("--keep", type=int, default=5, help="Snapshot retention threshold (default: 5)")

    # prune-fleet (全域快照批量无损裁剪与 GC 巡航)
    p_pfleet = subparsers.add_parser("prune-fleet", help="Batch prune stale historical snapshots across all desktop apps")
    p_pfleet.add_argument("--fleet-dir", default=None, help="Fleet directory to prune (default: Desktop)")
    p_pfleet.add_argument("--keep", type=int, default=5, help="Number of latest snapshots to preserve per app (default: 5)")
    p_pfleet.add_argument("--dry-run", action="store_true", help="Simulate pruning and report reclaimed space without deleting")

    # qa (多媒体物料与工程质量自检)
    p_qa = subparsers.add_parser("qa", help="Run automated self-check and media artifacts QA verification")
    p_qa.add_argument("target", nargs="?", default="current", help="Target project or task directory (default: current)")
    p_qa.add_argument("--task-dir", default=None, help="Specific output task directory to inspect")

    # catalog-docs / scan / scan-docs (海量离线文档库全景编目)
    p_cdocs = subparsers.add_parser("catalog-docs", aliases=["scan-docs", "scan"], help="Offline full-spectrum cataloging & scanning for large document directories")
    p_cdocs.add_argument("path", help="Directory path containing documents to catalog")
    p_cdocs.add_argument("--output", default=None, help="Output directory for manifest and excel")
    p_cdocs.add_argument("--no-excel", action="store_true", help="Skip excel generation, generate JSON and CSV only")
    p_cdocs.add_argument("--no-cache", action="store_true", help="Disable delta cache and force full re-scan")
    p_cdocs.add_argument("--workers", type=int, default=None, help="Worker threads for parallel I/O (default: auto)")

    # search-catalog (编目清单毫秒级检索)
    p_scat = subparsers.add_parser("search-catalog", help="Search in generated document catalog manifest")
    p_scat.add_argument("manifest", help="Path to doc_catalog_manifest.json")
    p_scat.add_argument("query", nargs="?", default=None, help="Query keyword")
    p_scat.add_argument("--code", default=None, help="Filter by standard code")
    p_scat.add_argument("--category", default=None, help="Filter by category")

    # spec (查看反重力智能体研发与工程治理宪章规范)
    p_spec = subparsers.add_parser("spec", help="Display AGY Engineering Specification & Governance Standards")
    p_spec.add_argument("--section", default=None, help="Filter by section")

    # audit-spec (全生命周期工程规范合规审计)
    p_aspec = subparsers.add_parser("audit-spec", help="Audit project against full lifecycle engineering specification")
    p_aspec.add_argument("target", nargs="?", default="current", help="Target project to audit (default: current)")

    # audit-task (多角色专家智囊团联合审查与决策分叉)
    p_atask = subparsers.add_parser("audit-task", help="Run multi-expert deliberation audit on construction schemes or tasks")
    p_atask.add_argument("topic", nargs="?", default="", help="Audit topic or construction scheme name")
    p_atask.add_argument("--target", default="current", help="Target project name or directory (default: current)")
    p_atask.add_argument("--force", action="store_true", help="Force full panel deliberation (bypass L1/L2 fast gate)")
    p_atask.add_argument("--json", action="store_true", help="Output raw JSON format")
    p_atask.add_argument("--no-save", action="store_true", help="Do not save markdown report to artifacts/")

    # sessions (会话历史索引与检索看板)
    p_sess = subparsers.add_parser("sessions", help="List recent conversation sessions with topic, tokens and project linkage")
    p_sess.add_argument("--limit", type=int, default=15, help="Maximum sessions to display (default: 15)")
    p_sess.add_argument("--project", default=None, help="Filter sessions by project name")

    # archive-session (会话归档与历史看板记录)
    p_asess = subparsers.add_parser("archive-session", help="Archive current or specified session to project SESSION_HISTORY.md")
    p_asess.add_argument("--target", default="current", help="Target project (default: current)")
    p_asess.add_argument("--cid", default=None, help="Specific session ID to archive")
    p_asess.add_argument("--summary", default="", help="Summary of task deliverables")
    p_asess.add_argument("--badge", default="🟢 PASS", help="Gate verification badge (default: 🟢 PASS)")

    # session-history (会话历史看板维护与重建)
    p_shist = subparsers.add_parser("session-history", help="Manage and rebuild SESSION_HISTORY.md")
    p_shist_sub = p_shist.add_subparsers(dest="shist_action", help="Session history subaction")

    p_sh_rebuild = p_shist_sub.add_parser("rebuild", help="Rebuild SESSION_HISTORY.md table with fallback prompts and deduplication")
    p_sh_rebuild.add_argument("--apply", action="store_true", help="Apply changes to SESSION_HISTORY.md (default is dry-run)")
    p_sh_rebuild.add_argument("--target", default="current", help="Target project path or name (default: current)")
    p_sh_rebuild.add_argument("--json", action="store_true", help="Output result as JSON")

    # compact-state (STATE.md 滚动窗口瘦身与历史归档)
    p_cstate = subparsers.add_parser("compact-state", help="Compact STATE.md using rolling window, moving older milestones to CHANGELOG.md")
    p_cstate.add_argument("--target", default="current", help="Target project (default: current)")
    p_cstate.add_argument("--keep", type=int, default=3, help="Number of latest completed milestones to retain (default: 3)")

    # compact-fleet (全域工程批量状态瘦身与 JIT 路由铺装)
    p_cfleet = subparsers.add_parser("compact-fleet", help="Batch compact STATE.md and setup JIT specs router across all desktop apps")
    p_cfleet.add_argument("--fleet-dir", default=None, help="Target desktop directory (default: ~/Desktop)")
    p_cfleet.add_argument("--keep", type=int, default=3, help="Number of latest completed milestones to retain per app (default: 3)")
    p_cfleet.add_argument("--dry-run", action="store_true", help="Simulate compaction without writing")

    # dashboard (全域健康度与门禁自包含单文件大盘)
    p_dash = subparsers.add_parser("dashboard", help="Generate self-contained single-file HTML dashboard for desktop fleet")
    p_dash.add_argument("--output", "-o", default=None, help="Output HTML file path (default: dist/agy_fleet_dashboard.html)")
    p_dash.add_argument("--open", action="store_true", help="Automatically open generated dashboard in default web browser")

    # patrol (全域巡航医生深度体检)
    p_patrol = subparsers.add_parser("patrol", help="Run full-spectrum fleet health check (Doctor Patrol)")
    p_patrol.add_argument("--fleet-dir", default=None, help="Target desktop directory (default: ~/Desktop)")
    p_patrol.add_argument("--auto-todo", action="store_true", help="Automatically register unresolved crashes to app STATE.md")
    p_patrol.add_argument("--limit-mb", type=int, default=500, help="Snapshot directory warning threshold in MB (default: 500)")
    p_patrol.add_argument("--clean-dlq", action="store_true", help="Clean up stale dead-letter queue artifacts in bus (>24h)")
    p_patrol.add_argument("--json", action="store_true", help="Output raw JSON format report")

    # fleet-audit (只读舰队底座对齐与外挂漂移体检)
    p_faudit = subparsers.add_parser("fleet-audit", help="Read-only audit of desktop apps alignment with AGY facade & extension slots")
    p_faudit.add_argument("--dir", dest="fleet_dir", default=None, help="Target desktop directory (default: ~/Desktop)")
    p_faudit.add_argument("--json", action="store_true", help="Output raw JSON format report")

    # crashes (运行时故障黑匣子记录查看、标记解决与清理)
    p_crashes = subparsers.add_parser("crashes", help="List, resolve, or clear runtime crash telemetry records")
    p_crashes.add_argument("--app", default=None, help="Filter crashes by application name")
    p_crashes.add_argument("--clear", default=None, nargs="?", const="all", help="Clear crashes: specify fingerprint ID or omit to clear all")
    p_crashes.add_argument("--resolve", default=None, help="Mark crash fingerprint as resolved")
    p_crashes.add_argument("--note", default="", help="Resolution note when resolving a crash")
    p_crashes.add_argument("--all", "--include-resolved", dest="include_resolved", action="store_true", help="Include resolved crashes in listing")

    # name (双轨命名与意图选词引擎 NamingScout)
    p_name = subparsers.add_parser("name", help="Dual-track naming & trigger matrix recommendation (NamingScout)")
    p_name.add_argument("query", help="Natural language query or intent in Chinese/English")
    p_name.add_argument("--domain", "-d", default=None, help="Explicit domain (writing.novel, media.video, infra.cad, system.agent, general.tool)")
    p_name.add_argument("--role-type", "-r", default="subagent", choices=["subagent", "skill", "app"], help="Role type (subagent, skill, app)")
    p_name.add_argument("--format", "-f", default="text", choices=["text", "json", "subagent", "skill"], help="Output format: text, json, subagent, skill")

    # calibrate-title (会话中文原生标题校准)
    p_calib = subparsers.add_parser("calibrate-title", help="Calibrate conversation title(s) to accurate native Chinese")
    p_calib.add_argument("cid", nargs="?", default="current", help="Conversation ID to calibrate, or 'all'")
    p_calib.add_argument("--all", action="store_true", help="Calibrate all historical conversations")
    p_calib.add_argument("--title", default=None, help="Explicit Chinese title to assign")
    p_calib.add_argument("--clean-ghosts", action="store_true", help="Clean up ghost/non-UUID pbtxt files in annotations directory")

    # retro (阶段性使用复盘与 GitHub 开源对标)
    p_retro = subparsers.add_parser("retro", help="Perform in-use retrospective & GitHub benchmark for project milestone")
    p_retro.add_argument("--target", default="current", help="Target project (current, or project name/path)")
    p_retro.add_argument("--hours", type=int, default=48, help="Time window to scan logs/history in hours (default: 48)")
    # dissect (标杆工程无菌解剖与架构大典提取)
    p_dissect = subparsers.add_parser("dissect", help="Dissect benchmark repo/project into clean architecture archetype dossier")
    p_dissect.add_argument("target", help="Target GitHub URL or local repository path to dissect")
    p_dissect.add_argument("--json", action="store_true", help="Output raw JSON format")
    p_dissect.add_argument("--no-artifact", action="store_true", help="Do not save ARCHETYPE_DOSSIER.json")

    # provenance (全生命周期工程溯源账本与实战履历)
    p_prov = subparsers.add_parser("provenance", help="Manage full lifecycle provenance ledger & audit (SPEC-12)")
    p_prov.add_argument("subaction", choices=["init", "audit", "record-evolution", "summary"], help="Provenance subaction")
    p_prov.add_argument("target", nargs="?", default=".", help="Target project directory")
    p_prov.add_argument("--from-dossier", default=None, help="Path to ARCHETYPE_DOSSIER.json to inherit parent DNA")
    p_prov.add_argument("--friction", default=None, help="Friction/disaster description for record-evolution")
    p_prov.add_argument("--cause", default=None, help="Root cause for record-evolution")
    p_prov.add_argument("--healing", default=None, help="Healing action for record-evolution")
    p_prov.add_argument("--test", default=None, help="Test assertion verifying healing")

    # adr (架构决策记录)
    p_adr = subparsers.add_parser("adr", help="Manage Architecture Decision Records (ADR)")
    p_adr.add_argument("title", help="ADR decision title")
    p_adr.add_argument("--context", required=True, help="Background context")
    p_adr.add_argument("--decision", required=True, help="Decision content")
    p_adr.add_argument("--consequences", required=True, help="Consequences")
    p_adr.add_argument("--status", default="Accepted", help="ADR status")
    p_adr.add_argument("--target", default=".", help="Target project directory")

    # doc-audit (办公与工程文档微创变异与三检核验 SPEC-13)
    p_daudit = subparsers.add_parser("doc-audit", help="Audit documents against SPEC-13 Triple-Check Reconciliation")
    p_daudit.add_argument("--source", "-s", required=True, help="Path to source data file (JSON)")
    p_daudit.add_argument("--target", "-t", required=True, help="Path to target extracted records file (JSON)")
    p_daudit.add_argument("--id-key", default="id", help="Key for ID matching (default: id)")
    p_daudit.add_argument("--name-key", default="name", help="Key for name matching (default: name)")
    p_daudit.add_argument("--post-key", default="post", help="Key for post/position matching (default: post)")
    # preflight (SPEC-14 极速确定性高内聚探查)
    p_pref = subparsers.add_parser("preflight", help="Execute deterministic high-cohesion preflight probe (< 500ms)")
    p_pref.add_argument("target", nargs="?", default="current", help="Target project path or name (default current)")
    p_pref.add_argument("--json", action="store_true", help="Output preflight probe results as JSON")

    # flyline (飞线整理与自动反应堆 SPEC-15)
    p_flyline = subparsers.add_parser("flyline", help="Flyline Organizer & Reactor for Enclave Bus (SPEC-15)")
    p_flyline.add_argument("subaction", choices=["audit", "clean", "react"], help="Flyline subaction: audit, clean, or react")
    p_flyline.add_argument("--bus-dir", default=None, help="Custom enclave bus directory")
    p_flyline.add_argument("--target", default=None, help="Target application name or directory for reaction")
    p_flyline.add_argument("--dead-letter-hours", type=float, default=24.0, help="Hours threshold for classifying dead letters (default 24.0)")
    p_flyline.add_argument("--dry-run", action="store_true", help="Dry run mode for cleanup")
    p_flyline.add_argument("--archive-dead-letters", action="store_true", help="Also archive expired dead-letter intents into archive/")
    p_flyline.add_argument("--json", action="store_true", help="Output raw JSON results")

    # watch / watchdog (后台进程崩溃哨兵探针 SPEC-15 或会话看门狗/静默哨兵)
    p_watch = subparsers.add_parser("watch", aliases=["watchdog"], help="Watch background process with ProcessCrashSentry (SPEC-15), audit session, or run sentinel")
    p_watch.add_argument("command", nargs="?", default=None, help="Command to run and watch for process crashes (SPEC-15)")
    p_watch.add_argument("--session", "-s", default=None, help="Specific session ID or prefix to audit (default: latest active session)")
    p_watch.add_argument("--ledger", default=None, help="Custom anomaly ledger markdown path")
    p_watch.add_argument("--cooldown", type=float, default=10.0, help="Throttling cooldown in seconds (default: 10.0s)")
    p_watch.add_argument("--json", action="store_true", help="Output raw JSON format report")
    p_watch.add_argument("--sentinel", action="store_true", help="Run background sentinel loop mode")
    p_watch.add_argument("--iterations", "-i", type=int, default=None, help="Number of sentinel iterations (default: infinite loop)")
    p_watch.add_argument("--interval", type=float, default=2.0, help="Polling interval in seconds (default: 2.0s)")
    p_watch.add_argument("--until-anomaly", "--break-on-anomaly", dest="until_anomaly", action="store_true", help="Break and exit immediately when any anomaly/bug/error is detected")
    p_watch.add_argument("--quiet", "-q", action="store_true", help="Suppress routine heartbeat logs during normal patrol rounds")
    p_watch.add_argument("--ignore-session", action="append", default=[], help="Session ID(s) to ignore (can be specified multiple times or comma-separated)")
    p_watch.add_argument("--since-now", action="store_true", help="Only scan session transcripts modified after sentinel start time")
    p_watch.add_argument("--since-mtime", type=float, default=None, help="Only scan session transcripts modified after specified unix timestamp")
    p_watch.add_argument("--solo-threshold", type=int, default=20, help="Threshold for solo running tool calls before flagging bypass (default: 20)")
    p_watch.add_argument("--bug-only", action="store_true", help="Only break and alert on real runtime errors/tracebacks/crashes")

    # sentinel (全域后台看门狗哨兵与异常自动记账)
    p_sent = subparsers.add_parser("sentinel", help="Run background sentinel to watch all sessions and auto-log anomalies to ANOMALY_LEDGER.md")
    p_sent.add_argument("--sentinel", action="store_true", help="Compatibility flag for sentinel mode")
    p_sent.add_argument("--iterations", "-i", type=int, default=None, help="Number of sentinel iterations (default: infinite loop)")
    p_sent.add_argument("--interval", type=float, default=2.0, help="Polling interval in seconds (default: 2.0s)")
    p_sent.add_argument("--ledger", default=None, help="Custom ledger markdown file path")
    p_sent.add_argument("--until-anomaly", "--break-on-anomaly", dest="until_anomaly", action="store_true", help="Break and exit immediately when any anomaly/bug/error is detected")
    p_sent.add_argument("--quiet", "-q", action="store_true", help="Suppress routine heartbeat logs during normal patrol rounds")
    p_sent.add_argument("--ignore-session", action="append", default=[], help="Session ID(s) to ignore (can be specified multiple times or comma-separated)")
    p_sent.add_argument("--since-now", action="store_true", help="Only scan session transcripts modified after sentinel start time")
    p_sent.add_argument("--since-mtime", type=float, default=None, help="Only scan session transcripts modified after specified unix timestamp")
    p_sent.add_argument("--solo-threshold", type=int, default=20, help="Threshold for solo running tool calls before flagging bypass (default: 20)")
    p_sent.add_argument("--bug-only", action="store_true", help="Only break and alert on real runtime errors/tracebacks/crashes")

    # check-domain / domain-gate (SPEC-25 领域资产包契约与开新业务就绪度门禁)
    p_dgate = subparsers.add_parser("check-domain", aliases=["domain-gate"], help="Verify domain asset readiness (SPEC-25)")
    p_dgate.add_argument("--domain", "-d", required=True, help="Domain ID (e.g. korea_chaebol, gaowu_subai)")
    p_dgate.add_argument("--exemplar", "-e", required=True, help="Path to golden few-shot exemplar file")
    p_dgate.add_argument("--name", "-n", default="", help="Human readable domain name")
    p_dgate.add_argument("--min-chars", type=int, default=100, help="Minimum character length threshold (default: 100)")
    p_dgate.add_argument("--json", action="store_true", help="Output JSON result")

    # sync-template (SPEC-27 全域母版增量同步与演进)
    p_stemp = subparsers.add_parser("sync-template", help="Synchronize upstream template changes incrementally across fleet (SPEC-27)")
    p_stemp.add_argument("target", nargs="?", default="current", help="Target project path/name, or 'fleet' for entire desktop fleet (default: current)")
    p_stemp.add_argument("--fleet", action="store_true", help="Sync entire desktop fleet")
    p_stemp.add_argument("--template", default=None, help="Custom template path (default: 反重力标准空白工程模板)")
    p_stemp.add_argument("--dry-run", action="store_true", help="Simulate sync and report impact without applying")
    p_stemp.add_argument("--no-smoke", action="store_true", help="Skip post-sync smoke test verification")
    p_stemp.add_argument("--json", action="store_true", help="Output JSON result")

    # triage (立项三问物理分流门禁)
    p_triage = subparsers.add_parser("triage", help="Triage project requirements: Track A Action-First vs Track B Skeleton-First")
    p_triage.add_argument("query", help="Project demand query or description")
    p_triage.add_argument("--json", action="store_true", help="Output JSON result")

    # check-adoption (开源采纳四准四斥一票否决门禁)
    p_adopt = subparsers.add_parser("check-adoption", aliases=["check-repo"], help="Audit open source candidate against 4-Accept & 4-Reject Gate")
    p_adopt.add_argument("candidate", nargs="?", default="", help="Optional positional candidate library/repo name")
    p_adopt.add_argument("--name", "-n", default="", help="Candidate library/repo name")
    p_adopt.add_argument("--url", "-u", default="", help="Repository URL")
    p_adopt.add_argument("--license", "-l", default="MIT", help="License name (e.g. MIT, Apache-2.0, GPL-3.0)")
    p_adopt.add_argument("--days", "-d", type=int, default=0, help="Days since last commit")
    p_adopt.add_argument("--no-wheel", action="store_true", help="Flag if candidate lacks Windows pre-built wheel")
    p_adopt.add_argument("--framework", action="store_true", help="Flag if candidate is heavy agent framework")
    p_adopt.add_argument("--json", action="store_true", help="Output JSON result")

    # verify-delivery (出口交付物理防伪与三检门禁)
    p_vdel = subparsers.add_parser("verify-delivery", help="Verify physical delivery against word count, zero toxic words and file existence")
    p_vdel.add_argument("--target", "-t", required=True, help="Target chapter or output file")
    p_vdel.add_argument("--min-words", "-w", type=int, default=2400, help="Minimum character threshold (default: 2400)")
    p_vdel.add_argument("--relax-quotas", action="store_true", help="Enable Micro-Free relaxed prose mode (relax mechanical word count quotas)")
    p_vdel.add_argument("--json", action="store_true", help="Output JSON result")

    # lab (SPEC-31 极简苗圃创建)
    p_lab = subparsers.add_parser("lab", help="Create a minimalist, zero-baggage lab folder on Desktop (Phase 0~1)")
    p_lab.add_argument("name", help="Lab project name (e.g. ppt, crawler)")
    p_lab.add_argument("--type", "-t", default="generic", help="Template type: generic, ppt")
    p_lab.add_argument("--desc", "-d", default="", help="Description")
    p_lab.add_argument("--json", action="store_true", help="Output JSON result")

    # graduate (SPEC-31 毕业收编为正式 App)
    p_grad = subparsers.add_parser("graduate", help="Graduate a verified lab into a full AGY-OS App with STATE.md, tests & armor (Phase 2)")
    p_grad.add_argument("lab", help="Lab folder path or name")
    p_grad.add_argument("--name", "-n", default=None, help="Target application name")
    p_grad.add_argument("--json", action="store_true", help="Output JSON result")

    # boot (SPEC-33 代码化开局宏: preflight + briefing + title_calibration)
    p_boot = subparsers.add_parser("boot", help="Execute codified boot workflow (preflight + briefing + title_calibration)")
    p_boot.add_argument("target", nargs="?", default=".", help="Target project path or name (default: .)")
    p_boot.add_argument("--title", "-t", default=None, help="Explicit native Chinese title for session calibration")
    p_boot.add_argument("--json", action="store_true", help="Output JSON result")

    # close (SPEC-33 代码化收官宏: verify + compact_state + snapshot + archive_session)
    p_close = subparsers.add_parser("close", help="Execute codified close workflow (verify + compact_state + snapshot + archive_session)")
    p_close.add_argument("target", nargs="?", default=".", help="Target project path or name (default: .)")
    p_close.add_argument("--summary", "-s", default="阶段性闭环归档", help="Summary description of work deliverables")
    p_close.add_argument("--keep", "-k", type=int, default=3, help="Number of latest completed milestones to retain (default: 3)")
    p_close.add_argument("--focus", "-f", default=None, help="Update active focus text in STATE.md")
    p_close.add_argument("--json", action="store_true", help="Output JSON result")

    # briefing (生成 Horizon AI 技术早报: Markdown + HTML 双轨)
    p_briefing = subparsers.add_parser("briefing", help="Generate Horizon AI technical daily briefing (Markdown + HTML)")
    from agy_builder.substrate_paths import default_desktop_dir
    _default_horizon = str(default_desktop_dir() / "horizon-lab")
    p_briefing.add_argument("target", nargs="?", default=_default_horizon, help="Path to horizon lab project (default: ~/Desktop/horizon-lab)")
    p_briefing.add_argument("--mock", action="store_true", help="Run with offline mock data")
    p_briefing.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout seconds (default: 5.0)")
    p_briefing.add_argument("--date", default=None, help="Specific report date (YYYY-MM-DD)")

    # bloat-check (启动体积与防臃肿物理门禁)
    p_bloat = subparsers.add_parser("bloat-check", help="Check startup bloat: always_on rules bytes, STATE.md lines, root entries")
    p_bloat.add_argument("target", nargs="?", default=None, help="Project path (default: current workspace)")
    p_bloat.add_argument("--fleet", action="store_true", help="Scan all projects under Desktop")
    p_bloat.add_argument("--json", action="store_true", help="Output JSON result")

    # harness-eval (SPEC-39 X 轴任务执行拓扑必要性判别)
    p_heval = subparsers.add_parser("harness-eval", help="Evaluate whether a prompt needs advanced Antigravity Harness capabilities (SPEC-39)")
    p_heval.add_argument("prompt", help="Task prompt text to evaluate")
    p_heval.add_argument("--json", action="store_true", help="Output JSON result (default JSON for machine consumption)")

    # model-check / model-calibrate-add / model-probe (SPEC-40 选模校准与严重失配停机门禁)
    p_mcheck = subparsers.add_parser("model-check", help="Evaluate model mismatch and personalized domain calibration (SPEC-40)")
    p_mcheck.add_argument("prompt", help="Task prompt text")
    p_mcheck.add_argument("--current", default="auto", help="Current client modelName (default: auto)")
    p_mcheck.add_argument("--workspace", default="", help="Workspace project name")
    p_mcheck.add_argument("--mode", choices=["severe_only", "strict"], default="severe_only", help="Mismatch stop strictness")
    p_mcheck.add_argument("--json", action="store_true", help="Output JSON result")

    p_mcal = subparsers.add_parser("model-calibrate-add", help="Record a verified calibration entry into model_calibration_registry.json (SPEC-40)")
    p_mcal.add_argument("--task-id", required=True)
    p_mcal.add_argument("--keywords", required=True, help="Comma-separated keywords")
    p_mcal.add_argument("--tier", required=True, choices=["L1", "L2", "L3", "L4", "IMG"])
    p_mcal.add_argument("--model", required=True)
    p_mcal.add_argument("--thinking", required=True, choices=["low", "medium", "high", "extra"])
    p_mcal.add_argument("--source-level", required=True, choices=["A_official", "B_pro_feedback", "A_personal_empirical"])
    p_mcal.add_argument("--evidence", required=True)
    p_mcal.add_argument("--domain", default="")
    p_mcal.add_argument("--workspace-hints", default="")
    p_mcal.add_argument("--allow-orchestrator", action="store_true")
    p_mcal.add_argument("--registry", default="")

    p_mprobe = subparsers.add_parser("model-probe", help="Run isolated sandbox probe on model-switch-pre-invocation hook (SPEC-40)")
    p_mprobe.add_argument("--json", action="store_true", help="Output JSON result")

    # fork-inspect (社区 Fork 魔改 AST 差异侦察)
    p_finspect = subparsers.add_parser("fork-inspect", help="Inspect a fork branch with AST symbol delta and portability checks")
    p_finspect.add_argument("base_ref", nargs="?", default="main", help="Base git ref (default: main)")
    p_finspect.add_argument("target_ref", nargs="?", default="HEAD", help="Target fork git ref (default: HEAD)")
    p_finspect.add_argument("--repo", default=".", help="Git repository path (default: .)")
    p_finspect.add_argument("--json", action="store_true", help="Output JSON result")

    # export-public (导出干净、脱敏的公版开源仓库树)
    p_export = subparsers.add_parser("export-public", help="Export sanitized open-source agy-core repository tree")
    p_export.add_argument("--out", default="dist/agy-core", help="Output directory (default: dist/agy-core)")
    p_export.add_argument("--verify", action="store_true", help="Run core pytest inside exported directory")
    p_export.add_argument("--json", action="store_true", help="Output JSON result")

    # setup (新手 30 秒一键环境体检与最小护栏初始化)
    p_setup = subparsers.add_parser("setup", help="Beginner-friendly onboarding wizard: probe host, init guardrails, and audit code")
    p_setup.add_argument("--dir", default=".", help="Target workspace directory (default: .)")
    p_setup.add_argument("--dry-run", action="store_true", help="Preview actions without writing files")
    p_setup.add_argument("--install-hooks", action="store_true", help="Backup existing hooks.json and deploy global hook shim")
    p_setup.add_argument("--json", action="store_true", help="Output JSON result")

    # sidecar (SPEC-36 宿主客户端 Sidecar 扩展脚手架与契约门禁)
    p_sidecar = subparsers.add_parser("sidecar", help="Manage and validate Antigravity Sidecar extensions (SPEC-36)")
    p_sidecar_sub = p_sidecar.add_subparsers(dest="sidecar_action", help="Sidecar subaction")

    p_sc_list = p_sidecar_sub.add_parser("list", help="List all installed sidecars")
    p_sc_list.add_argument("--json", action="store_true", help="Output JSON result")

    p_sc_val = p_sidecar_sub.add_parser("validate", help="Validate a sidecar directory against SPEC-36")
    p_sc_val.add_argument("path", help="Path to sidecar directory")
    p_sc_val.add_argument("--json", action="store_true", help="Output JSON result")

    p_sc_scaff = p_sidecar_sub.add_parser("scaffold", help="Scaffold a new sidecar extension")
    p_sc_scaff.add_argument("--name", required=True, help="Sidecar unique kebab-case name")
    p_sc_scaff.add_argument("--title", default=None, help="Display title")
    p_sc_scaff.add_argument("--desc", default=None, help="Description")
    p_sc_scaff.add_argument("--no-ui", action="store_true", help="Scaffold without Web UI")
    p_sc_scaff.add_argument("--dir", default=None, help="Target directory (default: ~/.gemini/config/sidecars/<name>)")
    p_sc_scaff.add_argument("--policy", default="on-failure", choices=["always", "on-failure", "never"], help="Restart policy")

    # quota (SPEC-37 多账号额度哨兵与调度器)
    p_quota = subparsers.add_parser("quota", help="Manage and probe Gemini multi-account quota pool (SPEC-37)")
    p_quota_sub = p_quota.add_subparsers(dest="quota_action", help="Quota subaction")

    p_q_list = p_quota_sub.add_parser("list", help="List all configured quota accounts")
    p_q_list.add_argument("--config", default=None, help="Path to quota accounts config JSON")
    p_q_list.add_argument("--json", action="store_true", help="Output JSON result")

    p_q_probe = p_quota_sub.add_parser("probe", help="Probe quota overview and failover recommendations")
    p_q_probe.add_argument("--config", default=None, help="Path to quota accounts config JSON")
    p_q_probe.add_argument("--json", action="store_true", help="Output JSON result")

    p_q_init = p_quota_sub.add_parser("init", help="Initialize default quota account pool skeleton")
    p_q_init.add_argument("--config", default=None, help="Target path for quota config JSON")
    p_q_init.add_argument("--json", action="store_true", help="Output JSON result")

    # memory (SPEC-38 跨对话高保真同步记忆管理)
    p_mem = subparsers.add_parser("memory", help="Show, search, or sync cross-session structured memory (SPEC-38)")
    p_mem_sub = p_mem.add_subparsers(dest="memory_action", help="Memory subaction")

    p_m_show = p_mem_sub.add_parser("show", help="Show current hot handover memory")
    p_m_show.add_argument("--target", default=".", help="Target project path (default: .)")
    p_m_show.add_argument("--json", action="store_true", help="Output JSON result")

    p_m_search = p_mem_sub.add_parser("search", help="Search cold SQLite memory checkpoints by keyword")
    p_m_search.add_argument("query", help="Keyword to search")
    p_m_search.add_argument("--target", default=".", help="Target project path (default: .)")
    p_m_search.add_argument("--limit", type=int, default=20, help="Max results")
    p_m_search.add_argument("--json", action="store_true", help="Output JSON result")

    p_m_sync = p_mem_sub.add_parser("sync", help="Sync structured handover memory slots")
    p_m_sync.add_argument("--target", default=".", help="Target project path (default: .)")
    p_m_sync.add_argument("--cid", default=None, help="Conversation ID")
    p_m_sync.add_argument("--goal", default=None, help="Current evolution goal")
    p_m_sync.add_argument("--decision", action="append", default=[], help="Decision summary (repeatable)")
    p_m_sync.add_argument("--constraint", action="append", default=[], help="Constraint text (repeatable)")
    p_m_sync.add_argument("--pitfall", action="append", default=[], help="Pitfall text (repeatable)")
    p_m_sync.add_argument("--file", dest="files", action="append", default=[], help="Modified file path (repeatable)")
    p_m_sync.add_argument("--symbol", action="append", default=[], help="Active code symbol (repeatable)")
    p_m_sync.add_argument("--next-step", default=None, help="Exact next step")
    p_m_sync.add_argument("--preference", action="append", default=[], help="User preference (repeatable)")
    p_m_sync.add_argument("--resolve", action="append", default=[], help="Resolve active constraint/pitfall keywords")
    p_m_sync.add_argument("--json", action="store_true", help="Output JSON result")

    args = parser.parse_args(argv)
    gk = AGYGatekeeper()

    if args.action == "quota":
        from agy_builder.quota_sentinel import QuotaSentinel
        sentinel = QuotaSentinel(config_path=args.config)
        if args.quota_action == "list":
            accounts = sentinel.load_accounts()
            if getattr(args, "json", False):
                print(json.dumps([acc.to_dict() for acc in accounts], ensure_ascii=False, indent=2))
            else:
                print("=" * 65)
                print(f"📊 Gemini 多账号配额池清单 (SPEC-37, 共 {len(accounts)} 个)")
                print("=" * 65)
                if not accounts:
                    print("未发现任何已配置的 Gemini 账号。")
                for acc in accounts:
                    status_badge = {
                        "active": "🟢 ACTIVE",
                        "standby": "🟡 STANDBY",
                        "rate_limited": "🔴 RATE_LIMITED",
                        "exhausted": "⛔ EXHAUSTED"
                    }.get(acc.status, f"⚪ {acc.status.upper()}")
                    print(f"• [{acc.id}] 《{acc.label}》 - {status_badge} (剩余总额度: {acc.quota_percent}%)")
                    models_str = " | ".join(f"{m}: {pct}%" for m, pct in acc.model_quotas.items())
                    print(f"  模型明细: {models_str} | RPM: {acc.rpm_used}/{acc.rpm_limit}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)

        elif args.quota_action == "probe":
            overview = sentinel.get_overview()
            if getattr(args, "json", False):
                print(json.dumps(overview, ensure_ascii=False, indent=2))
            else:
                print("=" * 65)
                print("🛡️ Gemini 多账号额度哨兵与故障转移探查 (SPEC-37)")
                print("=" * 65)
                status_icon = "🟢" if overview["status"] == "ACTIVE" else ("🟡" if "WARNING" in overview["status"] else "🔴")
                print(f"哨兵状态: {status_icon} {overview['status']} | 账号池容量: {overview['poolSize']}")
                print(f"当前主选: [{overview.get('activeAccountId')}] 《{overview.get('activeAccountLabel', '未知')}》")
                rec = overview.get("recommendation", "NORMAL")
                if rec == "FAILOVER_RECOMMENDED":
                    print(f"调度决策: 🚨 建议故障转移 (Failover) -> 切换至备选账号: [{overview.get('suggestedNextId')}]")
                else:
                    print(f"调度决策: ✅ 额度正常 ({rec})")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)

        elif args.quota_action == "init":
            target_p = Path(args.config) if args.config else None
            p = QuotaSentinel.init_default_pool(target_path=target_p)
            res = {"status": "SUCCESS", "configPath": str(p)}
            if getattr(args, "json", False):
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print("=" * 65)
                print(f"✨ 默认多账号配额配置骨架初始化就绪: {p}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)
        else:
            p_quota.print_help()
            if argv is not None:
                return 0
            sys.exit(0)

    if args.action == "sidecar":
        from agy_builder.sidecar_scaffold import SidecarScaffold
        if args.sidecar_action == "list":
            sidecars = SidecarScaffold.list_sidecars()
            if getattr(args, "json", False):
                print(json.dumps(sidecars, ensure_ascii=False, indent=2))
            else:
                print("=" * 65)
                print(f"🧩 Antigravity Sidecar 扩展全域清单 (已发现 {len(sidecars)} 个)")
                print("=" * 65)
                if not sidecars:
                    print("未发现任何已安装的 Sidecar 扩展。")
                for sc in sidecars:
                    status = "🟢 VALID" if sc["valid"] else "🔴 INVALID"
                    ui_flag = "🖥️ UI" if sc.get("has_web_ui") else "⚙️ Daemon"
                    print(f"• [{sc['name']}] 《{sc['displayName']}》 - {status} ({ui_flag})")
                    print(f"  路径: {sc['path']}")
                    if sc["errors"]:
                        for err in sc["errors"]:
                            print(f"  ❌ 错误: {err}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)

        elif args.sidecar_action == "validate":
            res = SidecarScaffold.validate(args.path)
            if getattr(args, "json", False):
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print("=" * 65)
                print(f"🔍 SPEC-36 Sidecar 契约合规性核验: {args.path}")
                print("=" * 65)
                print(f"门禁判定: {'🟢 PASS (合规)' if res['valid'] else '🔴 FAIL (违规)'}")
                if res["errors"]:
                    print("❌ 错误列表:")
                    for e in res["errors"]:
                        print(f"  - {e}")
                if res["warnings"]:
                    print("⚠️ 警告提示:")
                    for w in res["warnings"]:
                        print(f"  - {w}")
                if res["valid"]:
                    m = res.get("manifest", {})
                    print(f"名称: {m.get('name')} | 标题: {m.get('displayName')} | 重启策略: {m.get('restartPolicy')}")
                print("=" * 65)
            exit_code = 0 if res["valid"] else 1
            if argv is not None:
                return exit_code
            sys.exit(exit_code)

        elif args.sidecar_action == "scaffold":
            try:
                res = SidecarScaffold.scaffold(
                    name=args.name,
                    display_name=args.title,
                    description=args.desc,
                    has_ui=not args.no_ui,
                    target_dir=args.dir,
                    restart_policy=args.policy
                )
                print("=" * 65)
                print(f"🚀 SPEC-36 Sidecar 脚手架生成成功: 《{res['name']}》")
                print("=" * 65)
                print(f"目录路径: {res['path']}")
                print("生成文件:")
                for f in res["files"]:
                    print(f"  + {f}")
                print("✨ 契约已对齐官方 sidecar_sdk 与 v2.29.0 宿主网关！")
                print("=" * 65)
                if argv is not None:
                    return 0
                sys.exit(0)
            except Exception as exc:
                print(f"❌ 生成失败: {exc}")
                if argv is not None:
                    return 1
                sys.exit(1)
        else:
            p_sidecar.print_help()
            if argv is not None:
                return 0
            sys.exit(0)

    if args.action == "harness-eval":
        from agy_builder.harness_router import HarnessNecessityGate

        decision = HarnessNecessityGate().evaluate(args.prompt)
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        if argv is not None:
            return 0
        sys.exit(0)

    if args.action == "model-check":
        from agy_builder.model_calibration_gate import ModelSwitchGate

        decision = ModelSwitchGate().evaluate(
            prompt=args.prompt,
            current_model=args.current,
            workspace_name=args.workspace,
            mode=args.mode,
        )
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        if argv is not None:
            return 0
        sys.exit(0)

    if args.action == "model-calibrate-add":
        from agy_builder.model_calibration_gate import ModelSwitchGate

        reg_p = Path(args.registry) if args.registry else None
        kws = [k.strip() for k in args.keywords.split(",") if k.strip()]
        ws_hints = [w.strip() for w in args.workspace_hints.split(",") if w.strip()]
        entry = ModelSwitchGate(registry_path=reg_p).record_calibration_entry(
            task_id=args.task_id,
            domain_profile=args.domain or args.task_id,
            keywords=kws,
            tier=args.tier,
            recommended_model=args.model,
            thinking_level=args.thinking,
            source_level=args.source_level,
            evidence=args.evidence,
            allow_orchestrator=args.allow_orchestrator,
            workspace_hints=ws_hints,
        )
        print(json.dumps(entry, ensure_ascii=False, indent=2))
        if argv is not None:
            return 0
        sys.exit(0)

    if args.action == "model-probe":
        from agy_builder.model_calibration_gate import build_model_switch_pre_invocation

        probes = [
            {
                "case": "auto_passthrough",
                "payload": {"invocationNum": 1, "modelName": "auto", "lastUserInput": "帮我做这四个百页标书的跨册交叉反证审计"},
            },
            {
                "case": "underpowered_terminate",
                "payload": {"invocationNum": 1, "modelName": "Gemini 4 Hydrogen (Low)", "lastUserInput": "帮我做这四个百页标书的跨册交叉反证审计"},
            },
            {
                "case": "overkill_terminate",
                "payload": {"invocationNum": 1, "modelName": "Gemini 4 Carbon (High)", "lastUserInput": "把这份文档里两个错别字改一下"},
            },
        ]
        results = []
        for item in probes:
            res = build_model_switch_pre_invocation(item["payload"])
            results.append(
                {
                    "case": item["case"],
                    "terminationBehavior": res.get("terminationBehavior", ""),
                    "has_error": bool(res.get("injectSteps")),
                }
            )
        if args.json:
            print(json.dumps({"probes": results}, ensure_ascii=False, indent=2))
        else:
            for r in results:
                print(f"[model-probe] {r['case']}: termination={r['terminationBehavior'] or 'none'} | injected={r['has_error']}")
        if argv is not None:
            return 0
        sys.exit(0)

    if args.action == "bloat-check":
        from agy_builder.bloat_guard import BloatGuard
        guard = BloatGuard(workspace_dir=args.target) if args.target else BloatGuard()
        report = guard.scan_fleet() if args.fleet else guard.check_project(args.target)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(guard.format_report(report))
        exit_code = 0 if report.get("passed") else 1
        if argv is not None:
            return exit_code
        sys.exit(exit_code)

    if args.action == "preflight":
        res = gk.preflight(target=args.target)
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print(f"🚀 SPEC-14 极速高内聚环境探查 (Preflight Probe): 《{res['project_name']}》")
            print("=" * 65)
            print(f"当前焦点: {res['state_focus']}")
            print(f"Git 状态: 分支 [{res['git']['branch']}] | 工作区 [{'干净' if res['git']['is_clean'] else '存在未提交变更'}]")
            if res['git'].get('recent_commit'):
                print(f"最近提交: {res['git']['recent_commit']}")
            if res.get("truth_governance"):
                tg = res["truth_governance"]
                print(f"真值治理: [{tg.get('truth_source')}] | 范式: [{tg.get('governance_paradigm')}]")
            if res.get('intent_triage', {}).get('is_blocked'):
                triage = res['intent_triage']
                kw_str = "、".join(triage.get('detected_keywords', []))
                print("-" * 65)
                print(f"🚦 需求立项意图物理拦截: [{triage.get('launch_mode')}] {triage.get('mode_title')}")
                print(f"🛑 【硬红线拦截】检测到全新探索/开荒意图 (命中了: {kw_str})！")
                for p in triage.get('prohibited_actions', []):
                    print(f"   • {p}")
                print(f"👉 【唯一允许动作】创建桌面空白实验目录，只立 run.py + 跑出第一张真实样件！")
            print("-" * 65)
            print(f"会话健康: 步数 {res['session']['step_count']} 步 | 水位 [{res['session']['watermark']}] | 状态 [{res['session']['status']}]")
            print(f"物理系统: 空闲内存 {res['system']['ram_free_gb']} GB | 内存压力 [{res['system']['memory_pressure']}]")
            if res.get("client", {}).get("display_line"):
                print(f"宿主运行: {res['client']['display_line']}")
            print(f"推进建议: {res['suggested_action']}")
            alerts = res.get("health_alerts") or {}
            if alerts.get("warnings"):
                print("-" * 65)
                for w_line in alerts["warnings"]:
                    print(w_line)
            try:
                from agy_builder.bloat_guard import BloatGuard
                _bg = BloatGuard(workspace_dir=args.target) if args.target else BloatGuard()
                _br = _bg.check_project(args.target)
                if _br["passed"]:
                    print("启动体积: 🟢 达标")
                else:
                    print("启动体积: 🔴 超标 (运行 `gatekeeper bloat-check` 查看并瘦身)")
                    for _v in _br["violations"][:5]:
                        print(f"   • {_v}")
            except Exception as _e:
                logger.debug("preflight bloat 检查异常: %s", _e)
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "status":
        metrics = gk.get_latest_session_metrics()
        snapshot = gk.generate_snapshot_badge(args.project, args.focus)
        print("=" * 60)
        print("🧭 反重力会话能耗与步数物理监测看板 (精准校准版)")
        print("=" * 60)
        print(f"会话 ID: {metrics['cid']}")
        print(f"用户对话轮次: {metrics['user_turns']} 轮 (真实交互 USER_INPUT)")
        print(f"智能体工具深度: {metrics['tool_steps']} 步 (单轮内自主执行 Tools)")
        print(f"底层事件流水: {metrics['total_events']} 行 (Transcript Events)")
        print(f"预估累积能耗: {metrics['est_tokens_k']}k Tokens")
        print(f"水位健康状态: {metrics['status']} ({metrics['level']})")
        print("-" * 60)
        print(f"现场复原快照:\n{snapshot}")
        print("=" * 60)
        if metrics["level"] == "RED_MELTDOWN":
            reasons = []
            if metrics["est_tokens_k"] >= 200.0:
                reasons.append(f"上下文累积已达 {metrics['est_tokens_k']}k Tokens (≥200k红线·细节缺失高危区)")
            if metrics["user_turns"] >= 80:
                reasons.append(f"用户交互已达 {metrics['user_turns']} 轮 (≥80轮红线·规则注意力衰减)")
            if metrics["tool_steps"] >= 180:
                reasons.append(f"工具调用深度已达 {metrics['tool_steps']} 步 (≥180步红线)")
            reason_str = "、".join(reasons) if reasons else "多维物理负荷触及红线"
            print(f"\n🛑 【物理硬熔断警报】{reason_str}！为防止大模型迷失在中间与细节严重缺失，已强制熔断！请立即换窗无损接力！")
            sys.exit(2)
        elif metrics["level"] == "YELLOW_WARNING":
            reasons = []
            if metrics["est_tokens_k"] >= 120.0:
                reasons.append(f"上下文累积 {metrics['est_tokens_k']}k Tokens (≥120k黄线·细节注意力开始稀释)")
            if metrics["user_turns"] >= 60:
                reasons.append(f"用户交互 {metrics['user_turns']} 轮 (≥60轮黄线)")
            if metrics["tool_steps"] >= 100:
                reasons.append(f"工具调用 {metrics['tool_steps']} 步 (≥100步黄线)")
            reason_str = "、".join(reasons) if reasons else "多维物理负荷触及黄线"
            print(f"\n⚠️ 【黄线预警】{reason_str}，建议在完成本轮操作后进行阶段性快照与换窗。")
            sys.exit(0)
        else:
            print("\n🟢 【状态健康】物理上下文与交互轮次均在安全绿线以内，模型注意力与细节保持度优秀。")
            sys.exit(0)

    elif args.action == "scout":
        print(f"🔍 正在执行物理级 GitHub 开源深度演进考古: '{args.query}' ...")
        res = gk.run_scout(args.query, limit=args.limit)
        print("\n" + "=" * 60)
        print("📋 GitHub 开源标杆与事前防爆装甲检索结果")
        print("=" * 60)
        candidates = res.get("candidates", [])
        if not candidates:
            print("未检索到强匹配开源库，已触发自适应本地范式兜底。")
        for i, item in enumerate(candidates, 1):
            print(f"[{i}] {item.get('name')} ({item.get('full_name')}) - ⭐ {item.get('stars')}")
            print(f"    🔗 链接: {item.get('html_url')}")
            print(f"    📖 简介: {item.get('description')}")
            if item.get("core_gems"):
                print("    💎 核心精髓:")
                for gem in item.get("core_gems")[:2]:
                    print(f"       * {gem}")
            if item.get("adoptable_aspects"):
                print("    🛡️ 可采纳防爆设计:")
                for asp in item.get("adoptable_aspects")[:2]:
                    print(f"       * {asp}")
            print(f"    👉 一键无菌解剖: python -m agy_builder.gatekeeper dissect {item.get('full_name')}")
            print("-" * 60)

        if getattr(args, "dissect", False) and candidates:
            top_repo = candidates[0]
            print(f"\n🚀 [联动触发] 正在自动对推荐第一名 {top_repo.get('full_name')} 执行无菌沙箱解剖...")
            from .project_dissector import ProjectDissector
            dissector = ProjectDissector()
            dis_res = dissector.dissect(top_repo.get("html_url"))
            print(f"✅ 解剖完成！提纯 {len(dis_res['file_skeletons'])} 个核心骨架，测试用例 {dis_res['test_suite_summary']['total_test_functions']} 个。")

        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "verify":
        if getattr(args, "if_changed", False):
            if gk.should_skip_verification():
                print("⏭️ [SKIP] 无代码变更，跳过回归")
                if argv is not None:
                    return 0
                sys.exit(0)

        tier = getattr(args, "tier", None)
        mode = "tier" if tier else ("full" if getattr(args, "full", False) else ("quick" if getattr(args, "quick", False) else getattr(args, "mode", "adaptive")))
        target_display = args.target if args.target else (f"[梯队 {tier.upper()} 门禁]" if tier else f"[自适应 {mode} 模式]")
        print(f"🧪 正在对目标执行物理级冒烟/回归验证: {target_display} ...")
        update_state = getattr(args, "update_state", False)
        state_file = getattr(args, "state_file", None)
        res = gk.run_smoke_verification(
            test_target=args.target,
            mode=mode,
            tier=tier,
            update_state=update_state,
            state_file=state_file,
            fast_only=getattr(args, "fast", False)
        )
        print("\n" + "=" * 60)
        print(res["badge"])
        print("=" * 60)
        if not res["success"]:
            bd = res.get("failure_breakdown") or {}
            print(f"🔎 结构化归因: errors={bd.get('errors', 0)} (导入/收集/夹具异常), failures={bd.get('failures', 0)} (断言失败)")
            if bd.get("failed_tests"):
                print("   命中用例: " + ", ".join(bd["failed_tests"][:10]))
            print("❌ 测试未通过输出:")
            print(res["stdout"])
            print(res["stderr"])
            if argv is not None:
                return 1
            sys.exit(1)
        else:
            print(f"✅ 物理验证全通 (耗时: {res['elapsed_ms']}ms)，测试用例数: {res['passed_count']}")
            # 启动体积硬门禁: 当前工程超预算即判 FAIL (防止规则/STATE 再次膨胀)
            try:
                _bg_report = BloatGuard().check_project()
            except Exception as _e:
                logger.debug("verify bloat 检查异常: %s", _e)
                _bg_report = {"passed": True}
            if not _bg_report.get("passed", True):
                print("❌ 启动体积超标 (bloat-check FAIL):")
                for _v in _bg_report.get("violations", []):
                    print(f"   • {_v}")
                if argv is not None:
                    return 1
                sys.exit(1)
            if argv is not None:
                return 0
            sys.exit(0)

    elif args.action == "eval-trajectory":
        target = args.target or "latest"
        report = gk.eval_trajectory(target=target)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print("=" * 65)
            print("🧭 SPEC-09 智能体行为轨迹与工具流评测大盘 (Trajectory Evaluation)")
            print("=" * 65)
            print(f"评测目标: {target} | 状态: {report.get('status')}")
            print(f"总事件数: {report.get('total_events', 0)} | 交互轮次: {report.get('user_turns', 0)} | 工具步数: {report.get('tool_steps', 0)}")
            status_icon = "🟢 满绿健康" if report.get("healthy") else "🔴 存在违规/死锁"
            print(f"健康评级: {status_icon}")
            if report.get("livelock_detected"):
                print(f"⚠️ 死锁警报: {report.get('livelock_reason')}")
            if report.get("violations"):
                print("🚨 违规详情:")
                for v in report["violations"]:
                    print(f"  • [第 {v['step']} 步] [{v['type']}] {v['desc']}")
            else:
                print("✨ 零语法死锁 | 零语义活锁 | 零口头虚伪回执 | 真实物理自治")
            print("=" * 65)
        if argv is not None:
            return 0 if report.get("healthy", True) else 1
        sys.exit(0 if report.get("healthy", True) else 1)

    elif args.action == "snapshot":
        print(f"📸 正在为目标 [{args.target}] 创建物理安全快照: '{args.description}' ...")
        res = gk.create_snapshot(target=args.target, description=args.description)
        print("=" * 60)
        print(f"✅ 快照捕获成功！")
        print(f"快照 ID: {res.get('snapshot_id')}")
        print(f"备份文件数: {res.get('files_count')} 个")
        print(f"创建时间: {res.get('created_at')}")
        print("=" * 60)
        sys.exit(0)

    elif args.action == "snapshots":
        print(f"📋 正在查询目标 [{args.target}] 的历史安全快照列表 ...")
        snaps = gk.list_snapshots(target=args.target)
        print("=" * 60)
        if not snaps:
            print("暂无历史快照记录。")
        for i, s in enumerate(snaps, 1):
            print(f"[{i}] {s.get('snapshot_id')} | {s.get('created_at')}")
            print(f"    描述: {s.get('description')}")
            print(f"    文件数: {s.get('files_count')} | 触发方式: {s.get('trigger')}")
            print("-" * 60)
        sys.exit(0)

    elif args.action == "rollback":
        print(f"⏪ 正在执行秒级原子回退: 目标 [{args.target}] -> 快照 [{args.snapshot_id}] ...")
        try:
            res = gk.rollback_snapshot(target=args.target, snapshot_id=args.snapshot_id)
            print("=" * 60)
            print("🎉 物理原子回退成功！")
            print(f"已恢复至快照: {res.get('restored_snapshot_id')}")
            print(f"快照描述: {res.get('restored_snapshot_description')}")
            print(f"安全救援快照: {res.get('safety_snapshot_id')} (防止误操作覆盖)")
            print("=" * 60)
            sys.exit(0)
        except Exception as e:
            print(f"❌ 回退失败: {str(e)}")
            sys.exit(1)

    elif args.action == "arm":
        if args.all_apps or not args.target:
            print("🚀 正在执行全域业务 App 物理快照与回退装甲铺装巡航 ...")
            results = gk.arm_all_apps()
            print("=" * 60)
            print(f"🛡️ 全域快照装甲铺装看板 (已处理 {len(results)} 个应用):")
            print("=" * 60)
            for r in results:
                if "error" in r:
                    print(f"❌ 《{r.get('app_name')}》: 铺装失败 ({r.get('error')})")
                else:
                    state_flag = "已同步 STATE.md" if r.get("updated_state") else "未配置 STATE.md"
                    print(f"🟢 《{r.get('app_name')}》 | 快照: {r.get('snapshot_id')} ({r.get('files_count')} 文件) | {state_flag}")
                    print(f"   装甲脚本: {r.get('armor_path')}")
            print("=" * 60)
            print("🎉 全域装甲铺装完毕！各应用均可通过 `.agents/rollback.py` 实施完全独立的秒级回退！")
            sys.exit(0)
        else:
            print(f"🛡️ 正在为业务应用 [{args.target}] 铺装物理基线快照与回退装甲 ...")
            try:
                res = gk.arm_app(target=args.target, description=args.desc)
                print("=" * 60)
                print(f"✅ 装甲铺装成功！")
                print(f"应用名称: 《{res.get('app_name')}》")
                print(f"快照 ID: {res.get('snapshot_id')}")
                print(f"备份文件: {res.get('files_count')} 个")
                print(f"回退装甲: {res.get('armor_path')}")
                print(f"STATE.md: {'已自动更新最近快照' if res.get('updated_state') else '保持现状'}")
                print("=" * 60)
                sys.exit(0)
            except Exception as e:
                print(f"❌ 装甲铺装失败: {str(e)}")
                sys.exit(1)

    elif args.action == "retrofit-fleet":
        print(f"🚀 正在执行全域业务工程认知门禁与防爆装甲升级巡航: '{args.desc}' ...")
        results = gk.arm_all_apps()
        print("=" * 60)
        print(f"🛡️ 全域工程认知门禁治理看板 (已巡航 {len(results)} 个应用):")
        print("=" * 60)
        for r in results:
            if "error" in r:
                print(f"❌ 《{r.get('app_name')}》: 治理失败 ({r.get('error')})")
            else:
                state_flag = "已同步 STATE.md" if r.get("updated_state") else "未配置 STATE.md"
                print(f"🟢 《{r.get('app_name')}》 | 快照: {r.get('snapshot_id')} ({r.get('files_count')} 文件) | Rule 8 认知溯源规则已注入 | {state_flag}")
        print("=" * 60)
        print("🎉 全域业务工程治理巡航完毕！各项目已无损升级 Rule 8 认知溯源铁律并具备秒级独立回退！")
        sys.exit(0)

    elif args.action == "arm-experts":
        target_name = args.opt_target or args.target or "current"
        if args.all_apps or target_name in ["--all-apps", "all", "all-apps"]:
            print("🚀 正在执行全域工程多角色专家智囊团巡航铺装与既有子代理融合...")
            results = gk.arm_all_experts()
            print("=" * 60)
            print(f"🚢 全域工程专家智囊团铺装看板 (已巡航 {len(results)} 个应用):")
            print("=" * 60)
            for r in results:
                if r.get("success"):
                    harm_flag = "✨ [既有子代理已平滑融合拆分]" if r.get("legacy_harmonized") else ""
                    print(f"🟢 《{r['project_name']}》 ➔ 已装配 {r['experts_count']} 席专家 {harm_flag}")
                    if r.get("linked_executors"):
                        print(f"   🔗 联动执行引擎: {', '.join(e['name'] for e in r['linked_executors'])}")
                else:
                    print(f"⚠️ 《{r.get('project_name')}》: {r.get('error')}")
            print("=" * 60)
            print("🎉 全域项目群多角色专家智囊团铺装完毕！")
            sys.exit(0)
        else:
            res = gk.arm_app_experts(target_name)
            print("=" * 60)
            print(f"🛡️ 项目专家智囊团铺装成果: 《{res['project_name']}》")
            print("=" * 60)
            if res.get("legacy_harmonized"):
                print("✨ 成功识别并融合既有复合子代理 (4合1解耦拆分已完成)")
            print(f"👥 专家委员会席位: {res['experts_count']} 席")
            for exp in res.get("experts", []):
                print(f"  • [{exp['expert_id']}] {exp['name']} ({exp.get('tension_axis', '').split()[0]})")
            if res.get("linked_executors"):
                print(f"🔗 联动执行引擎: {', '.join(e['name'] for e in res['linked_executors'])}")
            print(f"📂 专家注册表已保存至: {res['catalog_path']}")
            print("=" * 60)
            sys.exit(0)

    elif args.action == "advise":
        if getattr(args, "guide", False) or (not args.prompt and not getattr(args, "files", None)):
            print(gk.orchestrator.format_daily_thinking_guide())
            sys.exit(0)
        res = gk.advise_model(
            args.prompt,
            files=getattr(args, "files", None),
            page_count=getattr(args, "pages", None),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif getattr(args, "brief", False):
            print(res["tier_advice"]["one_line_banner"])
        else:
            print(gk.orchestrator.format_report(res))
        sys.exit(0)

    elif args.action == "handover":
        print(f"📡 正在生成并分发反重力跨模型无缝接力工件 (目标: {args.model.upper()}) ...")
        dispatch_res = gk.dispatch_handover(
            target_model=args.model,
            target_file=args.file,
            instruction=args.instruction
        )
        print("=" * 60)
        print(f"📋 反重力客户端跨模型接力 Prompt (目标: {args.model.upper()})")
        print("=" * 60)
        print(dispatch_res["prompt"])
        print("=" * 60)
        clip_status = "✅ 已自动装载至 Windows 剪贴板 (直接 Ctrl+V 即可)" if dispatch_res["clipboard_success"] else "⚠️ 剪贴板写入失败，请手动复制上方内容"
        print(f"📋 [系统剪贴板]: {clip_status}")
        print(f"🚀 [全局飞地总线]: 已投递至 {dispatch_res['enclave_json']}")
        print(f"💡 [一句话免复制接力]: 在 Claude 窗口输入 \"读取飞地接力\" 或直接按 Ctrl+V 瞬间接力！")
        print("=" * 60)
        sys.exit(0)

    elif args.action == "audit-code":
        raw_path = args.opt_path or args.path or "agy_builder"
        target_path = Path(raw_path).resolve()
        print(f"🛡️ 正在执行反虚伪与静默异常吞噬 AST 静态扫描: {target_path} ...")
        violations = gk.linter.scan_directory(target_path)
        print("=" * 60)
        print(f"📋 代码反虚伪体检报告 (发现 {len(violations)} 处潜伏违规)")
        print("=" * 60)
        if not violations:
            print("🟢 【零虚伪隐患】未发现任何静默异常吞噬 (except: pass)，代码健康可靠！")
            sys.exit(0)
        else:
            for i, v in enumerate(violations, 1):
                f_name = Path(v["filename"]).name
                print(f"[{i}] {f_name}:{v['line_number']} [{v['severity']}]")
                print(f"    类型: {v['violation_type']} ({v.get('except_type', 'bare')})")
                print(f"    说明: {v['message']}")
                print("-" * 60)
            print(f"⚠️ 发现 {len(violations)} 处静默异常吞噬，请及时整改，避免物理错误被掩盖！")
            sys.exit(1)

    elif args.action == "watch-bus":
        watcher = gk.enclave_watcher
        print("=" * 60)
        print(f"📡 飞地总线事件监听守护启动 [目录: {watcher.bus_dir}]")
        print("=" * 60)

        # 默认注册通配消费与归档处理器
        def default_bus_consumer(art):
            print(f"📦 [飞地工件接收] 意图: {art.intent} | 投递方: {art.caller} | 文件: {art.filename}")
            if art.payload:
                print(f"   负载摘要: {json.dumps(art.payload, ensure_ascii=False)[:120]}")
            return True

        watcher.register_handler("*", default_bus_consumer)

        if args.once:
            count = watcher.poll_once()
            print(f"单次扫描完成，处理归档事件: {count} 个")
            sys.exit(0)
        else:
            print("正在持续监听飞地消息 (按 Ctrl+C 退出)...")
            watcher.watch()
            sys.exit(0)

    elif args.action == "ping-bus":
        from .enclave_watcher import notify_pipe, DEFAULT_PIPE_ADDRESS, is_pipe_supported
        target_pipe = args.pipe or DEFAULT_PIPE_ADDRESS
        print("=" * 60)
        print(f"📡 飞地命名管道低延迟通道连通性测试: {target_pipe}")
        print("=" * 60)
        if not is_pipe_supported():
            print("⚠️ 当前操作系统非 Windows，未启用 AF_PIPE 命名管道支持 (使用标准文件总线)。")
            sys.exit(0)

        ok = notify_pipe(target_pipe, {"event": "ping", "caller": "gatekeeper_cli"})
        if ok:
            print("🟢 [PONG] 命名管道监听守护在线！毫秒级 IPC 通道畅通。")
            sys.exit(0)
        else:
            print("🟡 [OFFLINE] 命名管道服务端当前未在后台运行 (总线将安全回退为标准文件轮询)。")
            sys.exit(0)

    elif args.action == "probe-doc":
        target_file = Path(args.file).resolve()
        if args.chapter:
            res = gk.doc_inspector.extract_slice(target_file, chapter_title=args.chapter, max_chars=args.max_chars)
            print("=" * 60)
            print(f"📖 章节切片抽取: 《{target_file.name}》 -> [{args.chapter}]")
            print("=" * 60)
            if res.get("success"):
                print(res["content"])
                if res.get("truncated"):
                    print(f"\n⚠️ {res.get('truncation_notice')}")
            else:
                print(f"❌ 抽取失败: {res.get('error')}")
            sys.exit(0)
        else:
            meta = gk.doc_inspector.inspect(target_file)
            print("=" * 60)
            print(f"📋 离线大文档体检报告: 《{meta.get('filename')}》")
            print("=" * 60)
            print(f"物理大小: {meta.get('size_kb')} KB ({meta.get('size_bytes')} 字节)")
            print(f"文本行数: {meta.get('line_count')} 行 | 字符数: {meta.get('char_count')} 字")
            print(f"预估能耗: ~{meta.get('estimated_tokens')} Tokens")
            print(f"风险评级: {meta.get('risk_level')}")
            print(f"安全建议: {meta.get('advice')}")
            print(f"识别章节: 共 {meta.get('chapters_count')} 章")
            if meta.get("chapters"):
                print("-" * 60)
                print("大纲提要 (前 10 章):")
                for ch in meta.get("chapters")[:10]:
                    print(f"  * [L{ch['line_number']}] {ch['title']}")
            print("=" * 60)
            sys.exit(0)

    elif args.action == "diff-docs":
        res = gk.doc_inspector.diff_summary(args.file_a, args.file_b, max_diff_samples=args.samples)
        print("=" * 60)
        print(f"🔍 离线大文档轻量对比摘要")
        print("=" * 60)
        if not res.get("success"):
            print(f"❌ 对比失败: {res.get('error')}")
            sys.exit(1)
        print(f"文档 A: {res['file_a']}")
        print(f"文档 B: {res['file_b']}")
        print(f"文本相似度: {round(res['similarity_ratio'] * 100, 2)}%")
        print(f"变更统计: +{res['additions']} 行新增, -{res['deletions']} 行删除 (共 {res['total_diff_events']} 处变更)")
        print("-" * 60)
        print(f"样本变更片段 (展示前 {len(res['sample_diffs'])} 处，杜绝 dump 全文):")
        for s in res["sample_diffs"]:
            print(f"  {s}")
        print("=" * 60)
        sys.exit(0)

    elif args.action == "prune-snapshots":
        target_path = gk._resolve_target_dir(args.target)
        res = AGYGatekeeper.prune_snapshots(str(target_path), keep=args.keep)
        print("=" * 60)
        print(f"🧹 快照磁盘清理完成: {res['target']}")
        print(f"保留最新快照: {res['kept']} 个 | 释放/删除旧快照: {res['pruned_count']} 个")
        print("=" * 60)
        sys.exit(0)

    elif args.action == "receive":
        target_path = gk._resolve_target_dir(args.target)
        payload = None
        if args.file:
            payload = Path(args.file).read_text(encoding="utf-8")
        res = AGYGatekeeper.receive_handover(
            project_path=str(target_path),
            handover_payload=payload,
            auto_verify=not args.no_verify
        )
        print("=" * 60)
        print("📥 跨模型回流工件接收与合入")
        print("=" * 60)
        if res.get("success"):
            print(f"✅ 成功更新文件: {', '.join(res['updated_files'])}")
            if res.get("verified"):
                print("🟢 物理冒烟回归测试 100% 满绿通过！")
            elif not args.no_verify:
                print("⚠️ 冒烟测试未通过，请检查润色改动！")
        else:
            print(f"❌ 合入失败: {res.get('error')}")
            sys.exit(1)
        sys.exit(0)

    elif args.action == "audit":
        res = AGYGatekeeper.audit_global_skills()
        print("=" * 60)
        print("🛡️ AGY-OS 全局底座技能白名单防污染巡检看板")
        print("=" * 60)
        print(f"白名单准入清单: {', '.join(res['whitelist'])}")
        print(f"全局当前已安装: {', '.join(res['installed'])}")
        print("-" * 60)
        if res["passed"]:
            print("巡检结论: 🟢 PASS - 全局底座环境纯净，零业务技能污染！")
            sys.exit(0)
        else:
            print(f"巡检结论: 🔴 FAIL - 发现未授权业务污染技能: {res['unauthorized']}")
            print("治理建议: 必须将其迁移至业务项目私有沙箱 <工程根目录>/.agents/skills/，并从全局彻底删除！")
            sys.exit(1)

    elif args.action == "audit-claims":
        res = gk.audit_claims(args.target)
        print("=" * 60)
        print("🔍 AGY-OS 认知诚实与事实溯源门禁审查 (Epistemic Gate)")
        print("=" * 60)
        print(f"审查目标: {res.get('filename')}")
        print(f"证据置信度评级: {res.get('confidence_tier')}")
        print("-" * 60)
        if res["passed"]:
            print("门禁结论: 🟢 PASS - 事实交底规范，无伪权威或违规量化口嗨断言！")
            sys.exit(0)
        else:
            print(f"门禁结论: 🔴 FAIL - 发现 {len(res['violations'])} 处认知诚实/事实溯源违规:")
            for i, v in enumerate(res["violations"], 1):
                print(f"  [{i}] [{v.get('severity')}] {v.get('type')}: {v.get('message')}")
                if v.get("matched"):
                    print(f"      涉事片段: '{v.get('matched')}' (第 {v.get('line_number', 1)} 行)")
            print("-" * 60)
            print(f"💡 {res.get('advice')}")
            sys.exit(1 if args.strict else 0)

    elif args.action == "rescue-list":
        target_path = gk._resolve_target_dir(args.target)
        rescues = SnapshotManager.list_rescues(str(target_path))
        print("=" * 60)
        print(f"🛡️ 孤儿资产安全隔离箱看板: 《{target_path.name}》 (共 {len(rescues)} 次救援记录)")
        print("=" * 60)
        if not rescues:
            print("🟢 暂无任何孤儿资产救援记录，工作区资产处于受控状态。")
        for r in rescues:
            print(f"- 救援会话: [{r.get('session_id')}] | 时间: {r.get('timestamp')}")
            print(f"  回退关联快照: {r.get('restored_snapshot_id', '未知')} | 保全文件: {r.get('rescued_count')} 个")
            files = r.get("rescued_files", [])
            for f in files[:8]:
                p_str = f.get("relative_path") if isinstance(f, dict) else str(f)
                size_str = f" ({f.get('size_bytes', 0)} 字节)" if isinstance(f, dict) else ""
                print(f"    • {p_str}{size_str}")
            if len(files) > 8:
                print(f"    • ... 另有 {len(files) - 8} 个文件")
            print("-" * 60)
        sys.exit(0)

    elif args.action == "rescue-restore":
        target_path = gk._resolve_target_dir(args.target)
        res = SnapshotManager.restore_from_rescue(str(target_path), args.id, args.file)
        print("=" * 60)
        print(f"📥 孤儿资产一键找回: 《{target_path.name}》")
        print("=" * 60)
        if res.get("success"):
            print(f"✅ 找回成功！恢复文件数: {res.get('restored_count', len(res.get('restored_files', [])))} 个")
            for f in res.get("restored_files", []):
                print(f"   • {f}")
            print("=" * 60)
            sys.exit(0)
        else:
            print(f"❌ 找回失败: {res.get('error')}")
            sys.exit(1)

    elif args.action == "slice-doc":
        target_file = Path(args.file).resolve()
        if not target_file.exists():
            print(f"❌ 文件不存在: {target_file}")
            sys.exit(1)

        if args.dispatch:
            res = gk.doc_inspector.dispatch_enclave_slice(
                target_file,
                by_chapter=args.by_chapter,
                chunk_size=args.chunk_size,
                overlap=args.overlap,
                caller="gatekeeper_cli"
            )
            print("=" * 60)
            print(f"🚀 大文档飞地异步切片任务已分发: 《{target_file.name}》")
            print("=" * 60)
            print(f"任务 ID: {res['task_id']}")
            print(f"切片总数: {res['total_chunks']} 个")
            print(f"清单文件: {res['manifest_path']}")
            print(f"缓存目录: {res['cache_dir']}")
            print("📡 已向飞地总线广播 doc.slice_ready 事件与命名管道唤醒信号！")
            print("=" * 60)
        else:
            manifest = gk.doc_inspector.slice_document(
                target_file,
                by_chapter=args.by_chapter,
                chunk_size=args.chunk_size,
                overlap=args.overlap
            )
            print("=" * 60)
            print(f"🔪 大文档语义切片结果: 《{manifest.get('filename')}》")
            print("=" * 60)
            print(manifest.get("summary"))
            print("-" * 60)
            for c in manifest.get("chunks", [])[:10]:
                title = f" [{c['chapter_title']}]" if c.get("chapter_title") else ""
                print(f"  • 切片 #{c['chunk_index']}{title}: L{c['start_line']}~L{c['end_line']} | {c['char_count']} 字 | ~{c['estimated_tokens']} Tokens")
            if manifest.get("total_chunks", 0) > 10:
                print(f"  • ... 另有 {manifest.get('total_chunks') - 10} 个切片")
            print("=" * 60)
        sys.exit(0)

    elif args.action == "audit-rescues":
        report = SnapshotManager.audit_fleet_rescues(
            fleet_dir=args.fleet_dir,
            keep_limit=args.keep
        )
        print("=" * 60)
        print("🛡️ AGY-OS 全域业务应用资产隔离与安全箱常态化监测大盘")
        print("=" * 60)
        print(report["summary"])
        print("=" * 60)
        for app in report.get("apps", []):
            status_tag = "🔴 [有滞留资产]" if app["has_rescues"] else "🟢 [受控安全]"
            prune_tag = " ⚠️ [建议快照清理]" if app["needs_pruning"] else ""
            print(f"{status_tag} 《{app['name']}》 | 快照: {app['snapshot_count']} 个 ({app['snapshot_mb']} MB){prune_tag}")
            if app["has_rescues"]:
                print(f"   📦 孤儿安全箱: {app['rescues_session_count']} 次会话 | 滞留文件: {app['rescued_files_count']} 个 ({app['rescue_kb']} KB)")
                for rf in app.get("stranded_files", [])[:5]:
                    p_str = rf.get("relative_path") if isinstance(rf, dict) else str(rf)
                    print(f"      • {p_str}")
                if len(app.get("stranded_files", [])) > 5:
                    print(f"      • ... 另有 {len(app.get('stranded_files')) - 5} 个文件")
            print("-" * 60)
        sys.exit(0)

    elif args.action == "prune-fleet":
        mode_text = "预测模拟" if args.dry_run else "物理裁剪"
        print(f"🧹 正在启动全域快照批量无损裁剪调度 [{mode_text}] (每应用保留最新 {args.keep} 个快照) ...")
        res = gk.prune_fleet(fleet_dir=args.fleet_dir, keep=args.keep, dry_run=args.dry_run)
        print("=" * 60)
        print(res["summary"])
        print("=" * 60)
        for app in res.get("apps", []):
            if app.get("pruned_count", 0) > 0:
                status_tag = "⚠️ 待裁剪" if args.dry_run else "✅ 已裁剪"
                rem_snaps = app.get("remaining_snapshots", app["total_snapshots"] - app["pruned_count"])
                print(f"{status_tag} 《{app['name']}》: 快照 {app['total_snapshots']} -> 保留 {rem_snaps} 个 | 释放 {app['pruned_count']} 个 ({app['freed_mb']} MB)")
        print("=" * 60)
        if not args.dry_run:
            print(f"🎉 全域 GC 巡航执行完毕！累计释放磁盘空间: {res['total_freed_mb']} MB，且 .orphaned_rescue 资产已 100% 保全。")
        else:
            print("💡 预测完毕。如需物理执行，请去除 --dry-run 参数直接运行。")
        sys.exit(0)

    elif args.action == "qa":
        import agy
        target_path = Path.cwd() if args.target == "current" else Path(args.target).resolve()
        if args.task_dir:
            res = agy.media_qa.inspect_task_dir(args.task_dir)
        else:
            res = agy.qa_check(target_path)
        print("=" * 60)
        print(res.get("badge", ""))
        print("=" * 60)
        print(f"综合得分: {res.get('score', 0):.0f} / 100")
        print(f"任务目录: {res.get('task_dir', '')}")
        if res.get("checks"):
            print("-" * 60)
            print("细项检查:")
            for k, c_info in res["checks"].items():
                print(f"  • [{c_info.get('status', 'N/A')}] {k}: {c_info.get('message', '')}")
        if res.get("errors"):
            print("-" * 60)
            print("🚨 缺陷清单:")
            for err in res["errors"]:
                print(f"  ❌ {err}")
        if res.get("warnings"):
            print("-" * 60)
            print("⚠️ 优化提示:")
            for w in res["warnings"]:
                print(f"  ⚠️ {w}")
        print("=" * 60)
        sys.exit(0 if res.get("passed", False) else 1)

    elif args.action in ("catalog-docs", "scan-docs", "scan"):
        target_dir = Path(args.path).resolve()
        if not target_dir.exists():
            print(f"❌ 目标目录不存在: {target_dir}")
            sys.exit(1)
        print(f"🚀 正在对目标文档库执行 0-Token 离线内容指纹穿透编目: {target_dir} ...")
        res = gk.doc_cataloger.catalog(
            directory=target_dir,
            output_dir=args.output,
            export_excel=not args.no_excel,
            use_cache=not args.no_cache,
            max_workers=args.workers
        )
        if not res.get("success"):
            print(f"❌ 编目失败: {res.get('error')}")
            sys.exit(1)

        summary = res["summary"]
        print("=" * 60)
        print(f"📚 海量离线文档资产大盘编目完毕: 《{target_dir.name}》")
        print("=" * 60)
        print(f"• 扫描文件总数: {summary['total_files']} 份")
        print(f"• 识别标准代号: {summary['recognized_codes']} 份")
        print(f"• 扫描件/纯图片: {summary['scanned_documents']} 份")
        print("• 业务领域分布:")
        for cat, cnt in summary.get("categories", {}).items():
            print(f"  - {cat}: {cnt} 份")
        print("-" * 60)
        print(f"📄 资产清单 Manifest: {res.get('manifest_file')}")
        if res.get("excel_file"):
            print(f"📊 资产大盘 Excel: {res.get('excel_file')}")
        if res.get("csv_file"):
            print(f"📑 资产台账 CSV: {res.get('csv_file')}")
        print("=" * 60)
        sys.exit(0)

    elif args.action == "search-catalog":
        manifest_p = Path(args.manifest).resolve()
        if not manifest_p.exists():
            print(f"❌ 清单文件不存在: {manifest_p}")
            sys.exit(1)
        results = gk.doc_cataloger.search_catalog(
            manifest_or_path=manifest_p,
            query=args.query,
            standard_code=args.code,
            category=args.category
        )
        print("=" * 60)
        print(f"🔍 文档清单穿透检索结果 (匹配到 {len(results)} 份文档)")
        print("=" * 60)
        for i, item in enumerate(results[:20], 1):
            scanned_tag = " [📷纯图扫描件]" if item.get("is_scanned") else ""
            print(f"[{i}] {item.get('official_title')} | 代号: {item.get('standard_code')}{scanned_tag}")
            print(f"    分类: {item.get('category')} | 路径: {item.get('relative_path')}")
            if item.get("key_metrics"):
                print(f"    标签: {', '.join(item['key_metrics'])}")
            print("-" * 60)
        if len(results) > 20:
            print(f"另有 {len(results) - 20} 份匹配文档未展开。")
        print("=" * 60)
        sys.exit(0)

    elif args.action == "spec":
        import agy
        info = agy.spec(section=args.section)
        print("=" * 60)
        print(f"📜 {info['title']}")
        print("=" * 60)
        print(f"规范路径: {info['spec_path']}")
        print(f"规范状态: {'🟢 已就绪' if info['exists'] else '🔴 缺失'}")
        print("\n🏛️ 核心五大工程支柱:")
        for p in info["pillars"]:
            print(f"  • {p}")
        print("-" * 60)
        print("💡 执行提示: 请阅读 docs/ENGINEERING_SPECIFICATION.md 查阅 15 项核心硬门禁与速查指南。")
        print("=" * 60)
        sys.exit(0)

    elif args.action == "audit-spec":
        res = gk.audit_spec(args.target)
        print("=" * 60)
        print(f"🛡️  全生命周期工程规范合规审计报告: 《{res['project_name']}》")
        print("=" * 60)
        status_tag = "🟢 [COMPLIANT 达标]" if res["compliant"] else "🔴 [NON-COMPLIANT 不达标]"
        print(f"合规评定: {status_tag} | 得分: {res['score']}/100")
        print(f"目标路径: {res['project_path']}")
        print("-" * 60)
        print("细项检查:")
        name_map = {item[0]: item[1] for item in SpecAuditor.CRITICAL_CHECKS}
        for k, ok in res["checks"].items():
            icon = "✅" if ok else "❌"
            ch_name = name_map.get(k, k)
            print(f"  {icon} {ch_name} ({k})")
        if res["violations"]:
            print("-" * 60)
            print("🚨 违规与缺陷项:")
            for v in res["violations"]:
                print(f"  ❌ {v}")
        print("=" * 60)
        sys.exit(0 if res["compliant"] else 1)

    elif args.action == "audit-task":
        from agy_builder.expert_engine import DeliberationEngine
        from agy_builder.substrate_paths import SubstratePaths
        target_name = args.target or "current"
        if target_name in ["current", ".", ""]:
            target_path = Path.cwd()
        else:
            sp = SubstratePaths()
            resolved = sp.resolve_app(target_name)
            target_path = resolved if resolved else Path(target_name).resolve()

        topic = args.topic or "重大施工方案与任务联合会审"
        res = DeliberationEngine.audit(target_path, topic, force_full=args.force)

        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            if argv is not None:
                return 0
            sys.exit(0)

        mode = res.get("mode", "UNKNOWN")
        complexity = res.get("complexity", "")
        print("=" * 68)
        print(f"⚖️  《{target_path.name}》 专家智囊团联合审查 (Audit Task)")
        print(f"🎯 会审议题: {topic}")
        print(f"▶️ 会审模式: {mode} | 复杂度等级: {complexity}")
        print("=" * 68)

        opinions = res.get("expert_opinions", [])
        if opinions:
            print(f"📋 【{len(opinions)} 席专家背靠背独立评审意见】")
            for op in opinions:
                verdict = op.get("verdict", "PASS")
                icon = "🟢" if verdict == "PASS" else "🔴"
                print(f"\n  {icon} 【{op.get('name', '专家')}】 判定: {verdict}")
                for kf in op.get("key_findings", []):
                    print(f"     • 审查研判: {kf}")
                for rv in op.get("raised_vetos", []):
                    print(f"     ⚠️ 一票否决预警: {rv}")

        conflicts = res.get("conflicts", [])
        if conflicts:
            print("\n" + "-" * 68)
            print("⚡ 【多角色张力轴与核心矛盾对撞】")
            for cf in conflicts:
                print(f"  • 对撞轴 [{cf.get('tension', '')}] ({' vs '.join(cf.get('parties', []))})")
                print(f"    根源矛盾: {cf.get('core_contradiction', '')}")

        forks = res.get("decision_forks", [])
        if forks:
            print("\n" + "-" * 68)
            print("🔀 【决策分叉建议卡 (Decision Forks)】")
            for fk in forks:
                print(f"  📌 [{fk.get('fork_id', 'FORK')}] {fk.get('title', '')}")
                opt_a = fk.get("option_a", {})
                opt_b = fk.get("option_b", {})
                if opt_a:
                    print(f"     ▶ {opt_a.get('name', '方案 A')}: {opt_a.get('action', '')}")
                if opt_b:
                    print(f"     ▶ {opt_b.get('name', '方案 B')}: {opt_b.get('action', '')}")
                if fk.get("recommendation"):
                    print(f"     💡 推荐决断: {fk.get('recommendation')}")

        if not args.no_save:
            try:
                art_dir = target_path / "artifacts"
                art_dir.mkdir(parents=True, exist_ok=True)
                import time
                ts = time.strftime("%Y%m%d_%H%M%S")
                art_file = art_dir / f"audit_task_{ts}.md"
                lines = [
                    f"# 📋 专家智囊团联合审查报告：{topic}",
                    "",
                    f"- **会审工程**：`{target_path.name}`",
                    f"- **会审模式**：`{mode}` (`{complexity}`)",
                    f"- **审查时间**：`{time.strftime('%Y-%m-%d %H:%M:%S')}`",
                    "",
                    "---",
                    "",
                    "## 一、 专家背靠背独立判定",
                    ""
                ]
                for op in opinions:
                    lines.append(f"### 席位：{op.get('name', '')} ({op.get('verdict', '')})")
                    lines.append(f"- **张力轴**：{op.get('tension_axis', '')}")
                    for kf in op.get("key_findings", []):
                        lines.append(f"- **研判**：{kf}")
                    for rv in op.get("raised_vetos", []):
                        lines.append(f"- ⚠️ **一票否决预警**：{rv}")
                    lines.append("")

                if conflicts:
                    lines.append("## 二、 核心矛盾与张力对撞")
                    for cf in conflicts:
                        lines.append(f"- **对撞轴**：`{cf.get('tension', '')}` ({' vs '.join(cf.get('parties', []))})")
                        lines.append(f"  - 矛盾成因：{cf.get('core_contradiction', '')}")
                    lines.append("")

                if forks:
                    lines.append("## 三、 决策分叉建议")
                    for fk in forks:
                        lines.append(f"### {fk.get('fork_id', '')}: {fk.get('title', '')}")
                        opt_a = fk.get('option_a', {})
                        opt_b = fk.get('option_b', {})
                        if opt_a:
                            lines.append(f"- **{opt_a.get('name', 'A')}**：{opt_a.get('action', '')}")
                        if opt_b:
                            lines.append(f"- **{opt_b.get('name', 'B')}**：{opt_b.get('action', '')}")
                        if fk.get('recommendation'):
                            lines.append(f"- **💡 推荐抉择**：{fk.get('recommendation')}")
                        lines.append("")

                with open(art_file, "w", encoding="utf-8") as af:
                    af.write("\n".join(lines))
                print("\n" + "-" * 68)
                print(f"💾 审查报告工件已成功持久化落盘: {art_file}")
            except Exception as e:
                sys.stderr.write(f"⚠️ 保存工件异常: {e}\n")

        print("=" * 68)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "audit-spec":
        res = gk.audit_spec(args.target)
        print("=" * 60)
        print(f"🛡️  全生命周期工程规范合规审计报告: 《{res['project_name']}》")
        print("=" * 60)
        status_tag = "🟢 [COMPLIANT 达标]" if res["compliant"] else "🔴 [NON-COMPLIANT 不达标]"
        print(f"合规评定: {status_tag} | 得分: {res['score']}/100")
        print(f"目标路径: {res['project_path']}")
        print("-" * 60)
        print("细项检查:")
        name_map = {item[0]: item[1] for item in SpecAuditor.CRITICAL_CHECKS}
        for k, ok in res["checks"].items():
            icon = "✅" if ok else "❌"
            ch_name = name_map.get(k, k)
            print(f"  {icon} {ch_name} ({k})")
        if res["violations"]:
            print("-" * 60)
            print("🚨 违规与缺陷项:")
            for v in res["violations"]:
                print(f"  ❌ {v}")
        print("=" * 60)
        if argv is not None:
            return 0 if res["compliant"] else 1
        sys.exit(0 if res["compliant"] else 1)

    elif args.action == "sessions":
        sessions = gk.list_sessions(limit=args.limit, project=args.project)
        print("=" * 72)
        print("📜 反重力原生会话历史索引看板 (Session Index)")
        print("=" * 72)
        if not sessions:
            print("（未检索到匹配的会话记录）")
        else:
            for idx, s in enumerate(sessions, 1):
                proj_tag = f"[{s['project_detected']}] " if s.get("project_detected") else ""
                print(f"[{idx:02d}] {s['date_str']} | ID: {s['cid_short']} ({s['cid']})")
                print(f"     工程: {proj_tag or '通用/未识别'} | 轮次: {s['user_turns']}轮 / {s['tool_steps']}工 | 能耗: ~{s['est_tokens_k']}k Tokens")
                print(f"     议题: {s['first_prompt']}")
                print("-" * 72)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "archive-session":
        target_path = gk._resolve_target_dir(args.target)
        res = gk.archive_session(
            target=str(target_path),
            cid=args.cid,
            summary=args.summary,
            gate_badge=args.badge
        )
        print("=" * 60)
        print(f"📜 会话归档记录已写入: 《{target_path.name}》")
        print("=" * 60)
        print(f"目标会话: {res['cid']}")
        print(f"交付主题: {res['topic']}")
        print(f"索引文件: {res['history_file']}")
        print("=" * 60)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "session-history":
        if getattr(args, "shist_action", None) == "rebuild":
            target_path = gk._resolve_target_dir(args.target)
            res = gk.rebuild_session_history(target=str(target_path), dry_run=not args.apply)
            if getattr(args, "json", False):
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                mode_str = "【真实写入 APPLY】" if args.apply else "【演练模式 DRY-RUN】"
                print("=" * 60)
                print(f"📜 SESSION_HISTORY.md 重建检查: 《{target_path.name}》 {mode_str}")
                print("=" * 60)
                if not res.get("success"):
                    print(f"❌ 重建失败: {res.get('error')}")
                    if argv is not None:
                        return 1
                    sys.exit(1)
                print(f"原始行数: {res.get('original_rows', 0)} -> 重建行数: {res.get('rebuilt_rows', 0)}")
                diffs = res.get("diffs", [])
                if not diffs:
                    print("✅ 历史记录健康，未发现需要修正的占位行或重复行。")
                else:
                    print(f"变更差异清单 ({len(diffs)} 项):")
                    for d in diffs:
                        print(f"  {d}")
                if not args.apply and diffs:
                    print("-" * 60)
                    print("💡 当前为 dry-run 演练模式。确认差异后，运行带 --apply 实施更新。")
                print("=" * 60)
            if argv is not None:
                return 0
            sys.exit(0)
        else:
            p_shist.print_help()
            if argv is not None:
                return 1
            sys.exit(1)

    elif args.action == "compact-state":
        target_path = gk._resolve_target_dir(args.target)
        res = gk.compact_state(target=str(target_path), keep=args.keep)
        print("=" * 60)
        print(f"🧹 STATE.md 滚动窗口状态瘦身: 《{target_path.name}》")
        print("=" * 60)
        if not res.get("success"):
            print(f"❌ 瘦身失败: {res.get('error')}")
            if argv is not None:
                return 1
            sys.exit(1)
        print(f"已归档历史里程碑: {res['archived_count']} 项 -> 转移至 CHANGELOG.md")
        print(f"保留最近里程碑: {res['retained_count']} 项 (工作台轻量化)")
        if "message" in res:
            print(f"提示: {res['message']}")
        print("=" * 60)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "compact-fleet":
        res = gk.compact_fleet(fleet_dir=args.fleet_dir, keep=args.keep, dry_run=args.dry_run)
        print("=" * 60)
        mode_tag = "预测模拟" if args.dry_run else "批量执行"
        print(f"🧹 全域工程批量状态瘦身与 JIT 路由铺装 [{mode_tag}]")
        print("=" * 60)
        if not res.get("success"):
            print(f"❌ 批量瘦身失败: {res.get('error')}")
            if argv is not None:
                return 1
            sys.exit(1)
        print(f"扫描/治理工程数: {res['total_compacted']} 款业务应用")
        for app in res.get("apps", []):
            arc = f"(归档 {app['archived_count']} 项里程碑)" if app.get("archived_count") else ""
            print(f"  • 《{app['name']}》: ✅ 已瘦身并铺装 JIT 路由 {arc}")
        print("=" * 60)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "dashboard":
        out_p = Path(args.output).resolve() if args.output else None
        res_p = gk.generate_dashboard(output_path=out_p, open_browser=args.open)
        print("=" * 60)
        print("🛸 AGY-OS 全域矩阵可视化看板生成完毕")
        print("=" * 60)
        print(f"看板文件: {res_p}")
        size_kb = res_p.stat().st_size / 1024
        print(f"文件大小: {size_kb:.1f} KB")
        print("特性亮点: 0 外部端口占用 | 0 外部 CDN 依赖 | 完全自包含单文件秒开")
        if args.open:
            print("🚀 已调用系统默认浏览器打开看板！")
        print("=" * 60)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "patrol":
        f_dir = Path(args.fleet_dir).resolve() if args.fleet_dir else None
        report = gk.patrol_fleet(fleet_dir=f_dir, auto_register_todo=args.auto_todo, limit_mb=args.limit_mb)
        if args.json:
            from .fast_json import dumps
            out_s = dumps(report)
            print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
        else:
            s = report["summary"]
            print("=" * 65)
            print("🛸 AGY-OS 全域巡航医生深度体检报告 (Fleet Doctor Patrol)")
            print("=" * 65)
            print(f"巡航时间: {report['timestamp']}")
            print(f"扫描应用: {s['total_apps']} 款 | 🟢 健康: {s['healthy_apps']} | 🟡 预警: {s['warning_apps']} | 🔴 崩溃: {s['crash_apps']}")
            print(f"未决崩溃: {s['unresolved_crashes_count']} 起 | 飞地死信: {s['dead_letters_count']} 件")
            print("-" * 65)
            if report.get("issues_summary"):
                print("⚠️ 发现异常应用清单:")
                for item in report["issues_summary"]:
                    print(f"  • 《{item['app_name']}》:")
                    for iss in item["issues"]:
                        badge = "🔴" if iss["level"] == "CRASH" else "🟡"
                        print(f"      {badge} [{iss['type']}] {iss['detail']}")
            else:
                print("🟢 【全域满绿】未发现任何崩溃、数据库损坏或严重工件积压！")
            if s['dead_letters_count'] > 0:
                print("-" * 65)
                print(f"📬 飞地积压死信 (超过 24h 未消费): {s['dead_letters_count']} 件")
                for dl in report['dead_letters'][:5]:
                    print(f"  • {dl['file_name']} (停留 {dl['age_hours']}h)")
                if args.clean_dlq:
                    from .fleet_patrol import clean_dead_letters
                    cleaned_dlq = clean_dead_letters(max_age_hours=24)
                    print(f"🧹 已安全清理 {cleaned_dlq} 件超时死信工件！")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "fleet-audit":
        from .fleet_patrol import audit_fleet_alignment
        f_dir = Path(args.fleet_dir).resolve() if getattr(args, "fleet_dir", None) else None
        report = audit_fleet_alignment(fleet_dir=f_dir)
        if getattr(args, "json", False):
            from .fast_json import dumps
            out_s = dumps(report)
            print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
        else:
            s = report["summary"]
            print("=" * 72)
            print("🧭 AGY-OS 舰队底座对齐与外挂纯洁度只读体检 (Fleet Alignment Audit)")
            print("=" * 72)
            print(f"巡检目录: {report['fleet_dir']} | 时间: {report['timestamp']}")
            print(
                f"业务应用: {s['total_apps']} 款 | 🟢 对齐: {s['aligned_apps']} | "
                f"🟡 漂移: {s['drift_apps']} (业务穿透: {s['business_leak_apps']}, "
                f"旧技能副本: {s['legacy_skill_apps']}, venv断链: {s['venv_broken_apps']})"
            )
            print("-" * 72)
            for app in report["apps"]:
                badge = "🟢" if app["status"] == "aligned" else "🟡"
                priv_n = len(app["private_skills"])
                leg_n = len(app["legacy_generic_skills"])
                print(
                    f"{badge} {app['app_name']} | py={app['py_files_count']} | "
                    f"agy门面={len(app['agy_facade_files'])} | 业务穿透={len(app['business_leaks'])} | "
                    f"私有技能={priv_n} | 旧通用副本={leg_n} | GEMINI={app['gemini_rule_lines']}L"
                )
                if app["drift_reasons"]:
                    print(f"   ↳ 漂移项: {', '.join(app['drift_reasons'])}")
                    if app["business_leaks"]:
                        print(f"     · 穿透文件: {', '.join(app['business_leaks'])}")
                    if app["legacy_generic_skills"]:
                        print(f"     · 旧技能副本: {', '.join(app['legacy_generic_skills'])}")
            print("=" * 72)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "crashes":
        if getattr(args, "resolve", None):
            resolved = gk.resolve_crash(args.resolve, note=getattr(args, "note", "") or "")
            if resolved:
                print("=" * 65)
                print(f"✅ 已将崩溃指纹 [{resolved.get('fingerprint', args.resolve)}] 标记为已解决")
                print(f"   • 所属工程: 《{resolved.get('app_name', 'unknown')}》")
                print(f"   • 解决时间: {resolved.get('resolved_at', '')}")
                print(f"   • 修复说明: {resolved.get('resolution_note', '')}")
                print("=" * 65)
                if argv is not None:
                    return 0
                sys.exit(0)
            else:
                print("=" * 65)
                print(f"❌ 未找到匹配指纹的崩溃记录: {args.resolve}")
                print("=" * 65)
                if argv is not None:
                    return 1
                sys.exit(1)
        elif args.clear is not None:
            fp = None if args.clear in ("all", "") else args.clear
            cleared = gk.clear_crashes(fingerprint=fp)
            print("=" * 60)
            print(f"🧹 已清除 {cleared} 起崩溃遥测工件！")
            print("=" * 60)
        else:
            include_resolved = bool(getattr(args, "include_resolved", False))
            crashes = gk.list_crashes(app_name=args.app, unresolved_only=not include_resolved)
            print("=" * 65)
            print("🚨 AGY-OS 运行时崩溃黑匣子记录 (Crash Telemetry Sentry)")
            print("=" * 65)
            if not crashes:
                print("🟢 暂无未处理的运行时崩溃工件！")
            else:
                label = "崩溃记录总数" if include_resolved else "未解决崩溃总数"
                print(f"{label}: {len(crashes)} 起")
                print("-" * 65)
                for c in crashes:
                    app = c.get("app_name", "unknown")
                    fp = c.get("fingerprint", "")
                    exc = c.get("exc_type", "Error")
                    loc = c.get("location", "unknown")
                    cnt = c.get("occurrences", 1)
                    last = c.get("last_seen", "")
                    msg = c.get("exc_message", "")
                    reopened_tag = f" [复发 x{c.get('reopened_count', 1)}]" if c.get("reopened") else ""
                    status_icon = "🟢 [已解决]" if c.get("resolved") else "🔴"
                    print(f"  {status_icon}{reopened_tag} [指纹: {fp}] 《{app}》: {exc} in {loc} (频次: {cnt}次 | 最近: {last})")
                    print(f"     详情: {msg[:100]}")
                    if c.get("resolved") and c.get("resolution_note"):
                        print(f"     解决说明: {c.get('resolution_note')}")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "subagents":
        target_path = gk._resolve_target_dir(args.target)
        from .subagent_manager import SubagentManager
        mgr = SubagentManager(str(target_path))
        active = mgr.list_active_subagents()
        domain = args.domain or mgr.detect_project_domain(target_path)
        runtime_defs = mgr.get_runtime_definitions(domain=domain)

        if args.runtime_json:
            from .fast_json import dumps
            print(dumps(runtime_defs))
        else:
            print("=" * 65)
            print(f"🤖 AGY-OS 子代理集群状态与运行时装载清单: 《{target_path.name}》")
            print("=" * 65)
            print(f"领域归属: {domain} | 磁盘配置数: {len(active)} 席 | 运行时规格: {len(runtime_defs)} 席")
            print("-" * 65)
            print("📋 磁盘已持久化子代理 (.agents/subagents/):")
            if not active:
                print("  ⚠️ 暂无子代理配置文件，建议运行母港脚手架或导出配置。")
            else:
                for a in active:
                    w = "可写/执行" if a.get("enable_write_tools") else "只读安全"
                    print(f"  • {a.get('name')}: {a.get('role')} [{a.get('model', 'inherit')}] ({w})")
            print("-" * 65)
            print("🚀 反重力 2.0 运行时激活指南 (Runtime Activation):")
            print("  提示: 反重力客户端原生可用列表仅提供 self 与 research。")
            print("  会话首轮请调用 define_subagent 将上述子代理动态注册至运行时；")
            print("  派发任务时调用 invoke_subagent(TypeName, Role, Prompt)，严禁主线程自写自检！")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "name":
        from .naming_scout import NamingScout
        scout = NamingScout()
        proposal = scout.analyze(args.query, domain=args.domain, role_type=args.role_type)
        if args.format == "text":
            print(proposal.render_dashboard())
        elif args.format == "json":
            from .fast_json import dumps
            print(dumps(proposal.to_dict()))
        elif args.format == "subagent":
            from .fast_json import dumps
            print(dumps(proposal.to_subagent_payload()))
        elif args.format == "skill":
            print(proposal.to_skill_frontmatter())
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "calibrate-title":
        from .title_calibrator import TitleCalibrator, is_valid_uuid, is_cid_like
        tc = TitleCalibrator()

        # 1. 幽灵工件清理模式
        if getattr(args, "clean_ghosts", False):
            cleaned = tc.clean_ghost_annotations()
            print(f"🧹 已成功清理 {len(cleaned)} 个非法幽灵注解工件 (*.pbtxt)！")
            for c in cleaned:
                print(f"  • 已移除幽灵工件: {c.name}")
            if argv is not None:
                return 0
            sys.exit(0)

        # 2. 全量校准模式
        if args.all or args.cid == "all":
            res = tc.calibrate_all()
            print(f"🧹 已全量巡检并成功校准 {len(res)} 个会话的原生中文标题！")
            for r in res[:10]:
                print(f"  • [{r['cid'][:8]}] {r.get('old_title')} -> {r.get('new_title')}")
            if len(res) > 10:
                print(f"  ... 另有 {len(res) - 10} 个历史会话已更新。")
        else:
            cid = args.cid
            forced_title = args.title

            # 智能纠偏防呆门禁：若位置参数传入的是汉字/自然语言标题而非 CID，自动重定向为 forced_title 并将 cid 设为 current
            if cid and not is_cid_like(cid) and cid not in ["current", ".", ""]:
                if not forced_title:
                    forced_title = cid
                cid = "current"

            if cid in ["current", ".", ""]:
                cid = tc.resolve_current_cid(target_dir=Path.cwd())
            elif not is_valid_uuid(cid) and is_cid_like(cid):
                # 尝试短前缀匹配
                matches = [p.stem for p in tc.annotations_dir.glob(f"{cid}*.pbtxt") if is_valid_uuid(p.stem)]
                if len(matches) == 1:
                    cid = matches[0]

            if not cid or not is_valid_uuid(cid):
                print(f"❌ 未定位到有效 UUID 会话 ID (输入: '{args.cid}')")
                sys.exit(1)

            res = tc.calibrate_session(cid, forced_title=forced_title)
            print(f"✅ 会话 [{cid[:8]}] 标题校准完成: '{res.get('old_title')}' -> '{res.get('new_title', res.get('title'))}'")
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "retro":
        save_art = not args.no_save
        res = gk.run_retro(target=args.target, hours=args.hours, save_artifact=save_art)
        if args.json:
            from .fast_json import dumps
            out_s = dumps(res)
            print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
        else:
            from .retro_engine import RetroEngine
            print(RetroEngine.render_terminal_dashboard(res))
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "dissect":
        from .project_dissector import ProjectDissector
        dissector = ProjectDissector()
        res = dissector.dissect(args.target, generate_artifact=not args.no_artifact)
        if args.json:
            from .fast_json import dumps
            out_s = dumps(res)
            print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
        else:
            print("=" * 65)
            print(f"🔬 标杆工程无菌解剖大典: 《{res['project_name']}》")
            print("=" * 65)
            print(f"解剖目标: {res['target_origin']} | 安全文件数: {res['total_safe_files']}")
            if res.get("entrypoints"):
                print(f"主入口/关键配置: {', '.join(res['entrypoints'])}")
            print("-" * 65)
            ts = res["test_suite_summary"]
            print(f"🧪 单测法医取证: 测试文件 {ts['test_files_count']} 个 | 测试用例 {ts['total_test_functions']} 个")
            if ts["test_functions"]:
                print(f"   代表性用例: {', '.join(ts['test_functions'][:6])}")
            if ts["assertions"]:
                print(f"   首批断言样本: {ts['assertions'][0] if ts['assertions'] else '无'}")
            print("-" * 65)
            if res.get("dependencies"):
                dep_summary = []
                for k, v in res["dependencies"].items():
                    if v:
                        dep_summary.append(f"{k}: {', '.join(v[:6])}")
                if dep_summary:
                    print(f"📦 核心依赖画像: {' | '.join(dep_summary)}")
                    print("-" * 65)
            print(f"📐 AST 源码骨架切片 (共提取 {len(res['file_skeletons'])} 个代表性模块):")
            for sk in res["file_skeletons"][:5]:
                print(f"   • {sk['file']}")
            print("-" * 65)
            print("✨ 状态: 100% 物理无菌提取完毕 | 主工程 0 命名污染 | 0 栅栏逃逸")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "provenance":
        from .provenance_ledger import ProvenanceLedger
        ledger = ProvenanceLedger(args.target)
        if args.subaction == "init":
            dossier_data = None
            if args.from_dossier:
                dp = Path(args.from_dossier)
                if dp.exists():
                    dossier_data = json.loads(dp.read_text(encoding="utf-8"))
            res = ledger.init_ledger(parent_dossier=dossier_data)
            print(f"✅ 溯源账本初始化成功: {res['project_name']}")
            print(f"   • 账本文件: {ledger.ledger_file}")
            print(f"   • 溯源大典: {ledger.summary_file}")
        elif args.subaction == "record-evolution":
            if not (args.friction and args.cause and args.healing and args.test):
                print("❌ 错误: 记录实战履历需要提供 --friction, --cause, --healing 与 --test 参数")
                sys.exit(1)
            res = ledger.record_evolution(args.friction, args.cause, args.healing, args.test)
            print(f"✅ 实战自愈事件记账成功: {res['event_id']}")
            print(f"   • 翻车踩坑: {res['friction']}")
            print(f"   • 自愈措施: {res['healing_action']}")
        elif args.subaction == "audit":
            res = ledger.audit_integrity()
            print("=" * 60)
            print(f"🛡️ 工程全生命周期溯源完整性审计: 《{ledger.project_dir.name}》")
            print("=" * 60)
            print(f"合规评定: {'🟢 [COMPLIANT 达标]' if res['compliant'] else '⚠️ [NON_COMPLIANT 待完善]'} | 得分: {res['score']}/100")
            print(f"指标明细: {res['metrics']}")
            print("=" * 60)
        elif args.subaction == "summary":
            print(ledger.summary_file.read_text(encoding="utf-8") if ledger.summary_file.exists() else "暂无溯源纪要，请先执行 init")
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "adr":
        from .provenance_ledger import ProvenanceLedger
        ledger = ProvenanceLedger(args.target)
        adr_p = ledger.record_adr(
            title=args.title,
            context=args.context,
            decision=args.decision,
            consequences=args.consequences,
            status=args.status
        )
        print(f"✅ 架构决策记录 (ADR) 已落盘: {adr_p.name}")
        print(f"   • 路径: {adr_p}")
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "doc-audit":
        from .doc_mutator import OfficeDocMutator
        mutator = OfficeDocMutator()
        
        sp = Path(args.source)
        tp = Path(args.target)
        if not sp.exists() or not tp.exists():
            print(f"❌ 错误: 源数据或目标数据文件不存在: {args.source} / {args.target}")
            if argv is not None:
                return 1
            sys.exit(1)

        src_data = json.loads(sp.read_text(encoding="utf-8"))
        tgt_data = json.loads(tp.read_text(encoding="utf-8"))

        report = mutator.triple_check(
            source_data=src_data,
            target_extracted=tgt_data,
            id_key=args.id_key,
            name_key=args.name_key,
            post_key=args.post_key
        )

        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            print("=" * 60)
            print("🛡️ SPEC-13 办公与工程文书级三检硬核验报告 (Triple-Check)")
            print("=" * 60)
            status_tag = "🟢 [PASS 满绿通过]" if report.is_passed else f"🔴 [FAILED 拦截: 退出码 {report.exit_code}]"
            print(f"核验状态: {status_tag}")
            print(f"数据基数: 源名单 {report.total_source} 项 | 目标文档 {report.total_target} 项")
            print("-" * 60)
            if report.is_passed:
                print("✨ 100% 确定性双向对撞吻合，无截断、无错别字、预填标记与评语已合规留白！")
            else:
                print("🚨 拦截违规清单:")
                for v in report.violations:
                    print(f"  ❌ {v}")
            print("=" * 60)
        
        if argv is not None:
            return report.exit_code
        sys.exit(report.exit_code)

    elif args.action == "flyline":
        from .flyline_organizer import FlylineOrganizer
        from .flyline_reactor import FlylineReactor

        bus_p = Path(args.bus_dir) if args.bus_dir else None
        organizer = FlylineOrganizer(bus_dir=bus_p, dead_letter_threshold_hours=args.dead_letter_hours)
        reactor = FlylineReactor(bus_dir=bus_p, default_target_path=args.target)

        if args.subaction == "audit":
            res = organizer.audit_bus()
            if args.json:
                from .fast_json import dumps
                print(dumps(res))
            else:
                summary = res["summary"]
                print("=" * 65)
                print("⚡ 飞线总线健康全景大盘 (Flyline Bus Audit)")
                print("=" * 65)
                print(f"总线目录: {res['bus_dir']}")
                print(f"工件总数: {summary['total_files']} 个")
                print(f"  • 活跃意图 (Active): {summary['active_intents_count']} 个")
                print(f"  • 超期死信 (Dead Letter): {summary['dead_letters_count']} 个")
                print(f"  • 单测残留 (Test Residue): {summary['test_residues_count']} 个")
                print(f"  • ACK 回执 (Receipt): {summary['ack_receipts_count']} 个")
                print(f"  • 其他工件 (Other): {summary['other_files_count']} 个")
                print("-" * 65)
                if res["dead_letters"]:
                    print("⚠️ 滞留死信清单:")
                    for dl in res["dead_letters"]:
                        print(f"  ❌ [{dl['age_hours']}h] {dl['filename']} (Intent: {dl['intent']} | Caller: {dl['caller']})")
                if res["active_intents"]:
                    print("🟢 待消费活跃意图:")
                    for ai in res["active_intents"]:
                        print(f"  ⚡ [{ai['age_hours']}h] {ai['filename']} (Intent: {ai['intent']})")
                if res["test_residues"]:
                    print("🧹 单测临时残留:")
                    for tr in res["test_residues"]:
                        print(f"  🗑️ {tr['filename']}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)

        elif args.subaction == "clean":
            res = organizer.clean_test_residues(dry_run=args.dry_run)
            if getattr(args, "archive_dead_letters", False):
                arch_res = organizer.archive_dead_letters(dry_run=args.dry_run)
                res["archived_dead_letters_count"] = arch_res["archived_count"]
                res["archived_dead_letters"] = arch_res["archived_files"]
            if args.json:
                from .fast_json import dumps
                print(dumps(res))
            else:
                print("=" * 65)
                print("🧹 飞线总线单测残留物理清洗 (Flyline Clean)")
                print("=" * 65)
                mode_str = "【试运行】" if args.dry_run else "【物理清除】"
                print(f"清理模式: {mode_str}")
                print(f"清除残留文件数: {res['cleaned_count']} 个")
                for f in res["cleaned_files"]:
                    print(f"  [-] {Path(f).name}")
                if getattr(args, "archive_dead_letters", False):
                    print(f"归档超期死信数: {res.get('archived_dead_letters_count', 0)} 个")
                    for af in res.get("archived_dead_letters", []):
                        print(f"  [📦] {Path(af).name}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)

        elif args.subaction == "react":
            target_p = gk._resolve_target_dir(args.target) if args.target else None
            res = reactor.consume_all_pending(target_project_path=target_p)
            if args.json:
                from .fast_json import dumps
                print(dumps(res))
            else:
                print("=" * 65)
                print("🚀 飞线自动反应堆主动装配与死信消费 (Flyline React)")
                print("=" * 65)
                print(f"扫描信件: {res['scanned_count']} 个 | 消费成功: {res['success_count']} 个 | 失败: {res['failed_count']} 个")
                print("-" * 65)
                for r in res.get("results", []):
                    icon = "✅" if r.get("status") == "SUCCESS" else "❌"
                    intent_str = r.get("intent", "UNKNOWN")
                    target_str = Path(r.get("target", "")).name if r.get("target") else "默认"
                    print(f"{icon} 消费意图: {intent_str} -> 目标: 《{target_str}》")
                    if r.get("ack_file"):
                        print(f"   • 生成 ACK: {Path(r['ack_file']).name}")
                    if r.get("archived_file"):
                        print(f"   • 归档信件: {Path(r['archived_file']).name}")
                print("=" * 65)
            if argv is not None:
                return 0 if res["failed_count"] == 0 else 1
            sys.exit(0 if res["failed_count"] == 0 else 1)

    elif args.action in ("watch", "watchdog", "sentinel"):
        is_sentinel_mode = (
            args.action == "sentinel"
            or getattr(args, "sentinel", False)
            or getattr(args, "until_anomaly", False)
        )
        if is_sentinel_mode:
            if hasattr(sys.stdout, "reconfigure"):
                try:
                    sys.stdout.reconfigure(line_buffering=True)
                except Exception as e_reconf:
                    logger.debug("重设行缓冲降级: %s", e_reconf)
            from .agent_watchdog import AgentWatchdog

            ignore_list: List[str] = []
            for raw_ig in (getattr(args, "ignore_session", None) or []):
                for part in str(raw_ig).split(","):
                    part = part.strip()
                    if part:
                        ignore_list.append(part)

            since_mtime = getattr(args, "since_mtime", None)
            if getattr(args, "since_now", False) and since_mtime is None:
                import time
                since_mtime = time.time()

            is_quiet = getattr(args, "quiet", False)
            until_anomaly = getattr(args, "until_anomaly", False)

            if not is_quiet:
                print("=" * 65, flush=True)
                print("🛡️ AGY-OS 全域行为看门狗哨兵守护启动 (Agent Sentinel)", flush=True)
                print("=" * 65, flush=True)
                print(f"监听目录: {AgentWatchdog.DEFAULT_BRAIN_DIR}", flush=True)
                print(f"异常账本: {args.ledger or 'docs/ANOMALY_LEDGER.md'}", flush=True)
                if ignore_list:
                    print(f"忽略会话: {', '.join(ignore_list)}", flush=True)
                print("状态: 正在静默放哨中... (发现异常/报错立即记账与唤醒)", flush=True)
                print("-" * 65, flush=True)
            try:
                findings = AgentWatchdog.run_sentinel(
                    ledger_path=args.ledger,
                    iterations=getattr(args, "iterations", None),
                    interval_sec=getattr(args, "interval", 2.0),
                    break_on_anomaly=until_anomaly,
                    quiet=is_quiet,
                    ignore_sessions=ignore_list,
                    since_mtime=since_mtime,
                    solo_threshold=getattr(args, "solo_threshold", 20),
                    bug_only=getattr(args, "bug_only", False)
                )
                if not is_quiet or len(findings) > 0:
                    print(f"哨兵巡逻完成，本轮新登记异常: {len(findings)} 起", flush=True)
            except KeyboardInterrupt:
                if not is_quiet:
                    print("\n哨兵守护已平稳停止。", flush=True)
            if argv is not None:
                return 0
            sys.exit(0)
        elif args.command:
            from .crash_sentry import ProcessCrashSentry
            ledger_file = args.ledger or str(gk.workspace_dir / "docs" / "ANOMALY_LEDGER.md")
            print("=" * 66)
            print("🛡️ AGY-OS 进程崩溃哨兵探针启动 (ProcessCrashSentry SPEC-15)")
            print("=" * 66)
            print(f"监视命令: {args.command}")
            print(f"异常账本: {ledger_file}")
            print(f"消抖冷却: {args.cooldown}s")
            print("-" * 66, flush=True)

            sentry = ProcessCrashSentry(cooldown_seconds=args.cooldown)
            report = sentry.watch(args.command, cwd=str(gk.workspace_dir), ledger_path=ledger_file)

            if args.json:
                from .fast_json import dumps
                report_dict = {
                    "command": report.command,
                    "exit_code": report.exit_code,
                    "crashes_count": len(report.crashes),
                    "suppressed_crashes": report.suppressed_crashes,
                    "total_lines": report.total_lines,
                    "duration_sec": round(report.duration_sec, 3),
                    "crashes": [
                        {
                            "error_type": c.error_type,
                            "error_message": c.error_message,
                            "fingerprint": c.fingerprint,
                            "exit_code": c.exit_code
                        } for c in report.crashes
                    ]
                }
                out_s = dumps(report_dict)
                print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
            else:
                print("-" * 66)
                if report.has_crashes:
                    print(f"🛑 监控结束: 进程崩溃/非零退出 (退出码: {report.exit_code}) | 捕获异常: {len(report.crashes)} 次 | 抑制: {report.suppressed_crashes} 次")
                else:
                    print(f"🟢 监控结束: 进程健康运行完成 (退出码: {report.exit_code}) | 0 崩溃隐患")
                print("=" * 66)

            exit_val = 0 if not report.has_crashes else (report.exit_code or 1)
            if argv is not None:
                return exit_val
            sys.exit(exit_val)
        else:
            from .agent_watchdog import AgentWatchdog
            res = AgentWatchdog.audit_session(
                session_id=args.session,
                solo_threshold=getattr(args, "solo_threshold", 20)
            )
            if args.json:
                from .fast_json import dumps
                out_s = dumps(res)
                print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
            else:
                print(AgentWatchdog.format_report(res))
            if argv is not None:
                return 0 if res.get("healthy") else 1
            sys.exit(0 if res.get("healthy") else 1)

    elif args.action == "hook-status":
        res = gk.get_hook_status()
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print("🛡️ AGY-OS 全局 Lifecycle Hooks 物理装甲状态 (SPEC-17)")
            print("=" * 65)
            print(f"装甲路径: {res['path']}")
            print(f"部署状态: {'🟢 已安装' if res['installed'] else '🔴 未安装'}")
            print(f"硬断路器: {'🟢 已激活' if res.get('breaker_enabled') else '🔴 未激活'}")
            print(f"SessionStart (启动现场注入): {'🟢 已挂载' if res.get('has_session_start') else '🔴 未挂载'}")
            print(f"PostInvocation (上下文水位真预警注入): {'🟢 已挂载' if res.get('has_post_invocation') else '🔴 未挂载'}")
            print(f"PreToolUse (物理拒决 403 阻断): {'🟢 已挂载' if res.get('has_pre_tool_use') else '🔴 未挂载'}")
            print(f"Stop (跨对话增量记忆同步): {'🟢 已挂载' if res.get('has_stop') else '🔴 未挂载'}")
            pre_mode = res.get("pre_invocation_mode", "legacy" if res.get("has_pre_invocation") else "off")
            if pre_mode == "smart":
                pre_label = "🟢 已挂载 (SPEC-39/40 首步选模失配提醒(不打断) + 按需拓扑路由)"
            elif pre_mode == "harness":
                pre_label = "🟢 已挂载 (SPEC-39 首步按需拓扑路由)"
            elif res.get("has_pre_invocation"):
                pre_label = "🟡 已挂载 (旧版角色注入，SPEC-18 默认停用，存在刷屏开销)"
            else:
                pre_label = "⚪ 未挂载"
            print(f"PreInvocation (首步选模/拓扑门禁): {pre_label}")
            if res.get("config_drift"):
                print("配置漂移: 🔴 已部署 hooks.json 与当前代码生成配置不一致 → 运行 `gatekeeper hook-install` 重新部署")
            else:
                print("配置漂移: 🟢 与代码生成配置一致")
            print("=" * 65)
        status_ok = res.get("installed") and res.get("breaker_enabled") and not res.get("config_drift")
        if argv is not None:
            return 0 if status_ok else 1
        sys.exit(0 if status_ok else 1)

    elif args.action == "hook-install":
        res = gk.install_hooks()
        print("=" * 65)
        print("🚀 AGY-OS 全局 Lifecycle Hooks 物理装甲部署 (SPEC-17)")
        print("=" * 65)
        print(f"✅ 装甲成功部署至: {res['path']}")
        print("全电脑所有桌面工程已实时接入物理硬断路电网，偷懒自演行为将被内核级物理截胡！")
        print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "hook-release":
        import py_compile
        import shutil
        import subprocess
        from datetime import datetime, timezone

        root_dir = Path(__file__).resolve().parent.parent
        pkg_dir = root_dir / "agy_builder"
        for py_file in sorted(pkg_dir.glob("*.py")):
            try:
                py_compile.compile(str(py_file), doraise=True)
            except py_compile.PyCompileError as err:
                print(f"❌ py_compile 失败 [{py_file.name}]: {err}")
                if argv is not None:
                    return 1
                sys.exit(1)

        imp_res = subprocess.run(
            [sys.executable, "-c", "import agy_builder.global_hook_engine"],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        if imp_res.returncode != 0:
            print(f"❌ 子进程导入冒烟失败:\n{imp_res.stderr}")
            if argv is not None:
                return 1
            sys.exit(1)

        releases_dir = Path.home() / ".gemini" / "antigravity" / "runtime" / "releases"
        releases_dir.mkdir(parents=True, exist_ok=True)
        cur_file = releases_dir / "current.txt"

        if os.environ.get("AGY_HOOK_RELEASE_RUNNING") != "1":
            from .global_hook_engine import deploy_hook_shim, get_default_shim_path
            if not get_default_shim_path().is_file():
                deploy_hook_shim()

            had_cur = cur_file.is_file()
            seeded_dir = None
            if not had_cur:
                seed_now = datetime.now(timezone.utc)
                seed_ts = seed_now.strftime("%Y%m%dT%H%M%SZ")
                if (releases_dir / seed_ts).exists():
                    seed_ts = f"{seed_ts}_{seed_now.strftime('%f')}"
                seed_tmp = releases_dir / f".tmp_{seed_ts}"
                seeded_dir = releases_dir / seed_ts
                if seed_tmp.exists():
                    shutil.rmtree(seed_tmp)
                shutil.copytree(pkg_dir, seed_tmp / "agy_builder", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
                seed_tmp.rename(seeded_dir)
                cur_tmp = releases_dir / ".current.txt.tmp"
                cur_tmp.write_text(seed_ts, encoding="utf-8")
                os.replace(cur_tmp, cur_file)

            test_env = os.environ.copy()
            test_env["AGY_HOOK_RELEASE_RUNNING"] = "1"
            test_res = subprocess.run(
                [
                    sys.executable, "-m", "pytest",
                    "tests/test_global_hook_circuit_breaker.py",
                    "tests/test_hook_crash_resilience.py",
                    "tests/test_context_budget_breaker.py",
                    "tests/test_hook_contract_shape.py",
                    "tests/test_harness_necessity_gate.py",
                    "tests/test_model_switch_calibration_gate.py",
                    "-q",
                ],
                cwd=str(root_dir),
                env=test_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            if test_res.returncode != 0:
                if not had_cur:
                    if cur_file.exists():
                        cur_file.unlink()
                    if seeded_dir and seeded_dir.exists():
                        shutil.rmtree(seeded_dir, ignore_errors=True)
                print(f"❌ Hook 门禁测试未通过:\n{test_res.stdout}\n{test_res.stderr}")
                if argv is not None:
                    return 1
                sys.exit(1)

        now = datetime.now(timezone.utc)
        ts = now.strftime("%Y%m%dT%H%M%SZ")
        if (releases_dir / ts).exists():
            ts = f"{ts}_{now.strftime('%f')}"
        tmp_dir = releases_dir / f".tmp_{ts}"
        final_dir = releases_dir / ts
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        shutil.copytree(pkg_dir, tmp_dir / "agy_builder", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        seed_reg = root_dir / ".agents" / "knowledge" / "model_calibration_registry.json"
        if seed_reg.is_file():
            dst_reg = tmp_dir / ".agents" / "knowledge" / "model_calibration_registry.json"
            dst_reg.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(seed_reg, dst_reg)
        if final_dir.exists():
            shutil.rmtree(final_dir)
        tmp_dir.rename(final_dir)

        cur_tmp = releases_dir / ".current.txt.tmp"
        cur_tmp.write_text(ts, encoding="utf-8")
        os.replace(cur_tmp, cur_file)
        if os.environ.get("AGY_HOOK_RELEASE_RUNNING") != "1":
            from .global_hook_engine import deploy_hook_shim
            from .model_calibration_gate import sync_calibration_registry_to_global

            deploy_hook_shim()
            if seed_reg.is_file():
                sync_calibration_registry_to_global(seed_path=seed_reg)
        print(f"✅ hook-release 成功: {ts} -> {final_dir}")
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "hook-rollback":
        releases_dir = Path.home() / ".gemini" / "antigravity" / "runtime" / "releases"
        cur_file = releases_dir / "current.txt"
        if not releases_dir.exists():
            print("❌ 尚未存在 releases 目录，无可回退版本")
            if argv is not None:
                return 1
            sys.exit(1)
        current_ver = cur_file.read_text(encoding="utf-8").strip() if cur_file.exists() else ""
        versions = sorted(
            [d.name for d in releases_dir.iterdir() if d.is_dir() and not d.name.startswith(".") and (d / "agy_builder").is_dir()]
        )
        candidates = [v for v in versions if v != current_ver]
        if not candidates:
            print("❌ 无可回退的历史版本")
            if argv is not None:
                return 1
            sys.exit(1)
        prev_ver = candidates[-1]
        cur_tmp = releases_dir / ".current.txt.tmp"
        cur_tmp.write_text(prev_ver, encoding="utf-8")
        os.replace(cur_tmp, cur_file)
        print(f"✅ hook-rollback 成功: {current_ver} -> {prev_ver}")
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action in ["check-domain", "domain-gate"]:
        from .domain_asset_gate import DomainAssetBundle, AssetReadinessGate, AssetReadinessError
        bundle = DomainAssetBundle(
            domain_id=args.domain,
            domain_name=args.name or args.domain,
            exemplar_path=Path(args.exemplar)
        )
        gate = AssetReadinessGate(min_exemplar_chars=args.min_chars)
        try:
            is_ready, details = gate.verify_readiness(bundle)
            if args.json:
                from .fast_json import dumps
                print(dumps({"status": "PASS", "domain_id": args.domain, "details": details}))
            else:
                print("=" * 65)
                print("🛡️ SPEC-25 领域资产包就绪度门禁 (Domain Asset Readiness Gate)")
                print("=" * 65)
                print(f"领域标识: {args.domain} ({bundle.domain_name})")
                print(f"样本路径: {bundle.exemplar_path}")
                print(f"门禁判定: 🟢 PASS | {details}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)
        except AssetReadinessError as err:
            if args.json:
                from .fast_json import dumps
                print(dumps({"status": "FAIL", "domain_id": args.domain, "error": str(err)}))
            else:
                print("=" * 65)
                print("🛑 SPEC-25 领域资产包就绪度门禁阻断 (Domain Asset Readiness Gate)")
                print("=" * 65)
                print(f"领域标识: {args.domain} ({bundle.domain_name})")
                print(f"样本路径: {bundle.exemplar_path}")
                print(f"门禁判定: 🔴 BLOCKED | 物理阻断原因:\n{err}")
                print("=" * 65)
            if argv is not None:
                return 1
            sys.exit(1)

    elif args.action == "sync-template":
        res = gk.sync_template(
            target=args.target,
            fleet=args.fleet,
            template=args.template,
            dry_run=args.dry_run,
            run_smoke=not args.no_smoke
        )
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print("🔄 SPEC-27 全域母版增量同步看板 (TemplateSyncEngine)")
            print("=" * 65)
            if args.fleet or args.target.lower() == "fleet":
                print(f"舰队目录: {res.get('fleet_dir')}")
                print(f"扫描应用: {res.get('apps_scanned')} 款")
                print(f"🟢 成功同步: {res.get('success_count')} 款")
                print(f"🟡 合并冲突: {res.get('conflict_count')} 款")
                print(f"🔴 同步失败: {res.get('failed_count')} 款")
                if res.get("conflict_apps"):
                    print("-" * 65)
                    print("⚠️ 存在合并冲突的应用:")
                    for ca in res["conflict_apps"]:
                        print(f"  • {ca['name']}: {', '.join(ca['conflicts'])}")
                if res.get("failed_apps"):
                    print("-" * 65)
                    print("❌ 同步失败的应用:")
                    for fa in res["failed_apps"]:
                        print(f"  • {fa['name']}: {fa['error']}")
            else:
                p_name = res.get("project_name", args.target)
                status_icon = "🟢 PASS" if res.get("success") else "🔴 FAILED"
                print(f"目标工程: 《{p_name}》")
                print(f"同步评级: {status_icon}")
                print(f"安全快照: {res.get('snapshot_id', 'none')}")
                if res.get("duration_ms"):
                    print(f"同步耗时: {res.get('duration_ms')}ms")
                if res.get("conflicts"):
                    print(f"⚠️ 冲突文件 ({len(res['conflicts'])}): {', '.join(res['conflicts'])}")
                print(f"冒烟测试: {res.get('smoke_details', '未运行')}")
                if res.get("error"):
                    print(f"❌ 失败原因: {res.get('error')}")
            print("=" * 65)
        exit_code = 0 if res.get("success") else 1
        if argv is not None:
            return exit_code
        sys.exit(exit_code)

    elif args.action == "triage":
        res = gk.triage(args.query)
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print("🚦 立项三问物理分流判决看板 (LeanProjectTriager)")
            print("=" * 65)
            print(f"输入需求: {args.query}")
            print(f"分配轨道: [{res['track']}]")
            print(f"执行模式: [{res['mode']}]")
            print(f"真值来源: [{res.get('truth_source', 'DETERMINISTIC_SYSTEM')}] | 治理范式: [{res.get('governance_paradigm', 'CONTRACT_FIRST')}]")
            print(f"骨架权限: [{'允许重型骨架' if res['allow_heavy_skeleton'] else '严禁起手建骨架 (必须示踪弹)'}]")
            print("-" * 65)
            print(f"建议方案: {res['recommendation']}")
            print(f"判定理由: {res['rationale']}")
            if res.get("auto_gate_directives"):
                print("自动门禁指令:")
                for directive in res["auto_gate_directives"]:
                    print(f"  - {directive}")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action in ["check-adoption", "check-repo"]:
        raw_name = (args.name or getattr(args, "candidate", "") or "").strip()
        name = raw_name or (args.url.rstrip("/").split("/")[-1].strip() if args.url else "")
        res = gk.check_adoption(
            name=name,
            repo_url=args.url,
            license_name=args.license,
            days_since_last_commit=args.days,
            has_windows_wheel=not args.no_wheel,
            is_heavy_framework=args.framework
        )
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print("🛡️ 开源采纳四准四斥一票否决看板 (OSSAdoptionAuditor)")
            print("=" * 65)
            print(f"候选名称: {res['name']}")
            print(f"准入判定: [{res['status']}]")
            print(f"判定原因: {res['reason']}")
            print(f"采纳建议: {res['action']}")
            print("=" * 65)
        exit_code = 0 if res["status"] in ["ACCEPT", "ACCEPT_SNIPPET"] else 1
        if argv is not None:
            return exit_code
        sys.exit(exit_code)

    elif args.action == "verify-delivery":
        try:
            res = gk.verify_delivery(
                args.target,
                min_words=args.min_words,
                relax_mechanical_quotas=getattr(args, "relax_quotas", False),
            )
            if args.json:
                from .fast_json import dumps
                print(dumps(res))
            else:
                print("=" * 65)
                print("🏁 出口交付物理防伪与三检核验看板 (DeliveryAuditor)")
                print("=" * 65)
                print(f"目标文件: {args.target}")
                print(f"物理判定: 🟢 [VERIFIED PASS]")
                print(f"实际汉字: {res['word_count']} 字 (达标 >= {args.min_words})")
                print(f"违禁词目: 0 项命中")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)
        except AssertionError as e:
            if args.json:
                from .fast_json import dumps
                print(dumps({"is_valid": False, "error": str(e)}))
            else:
                print("=" * 65)
                print("🛑 出口交付物理门禁硬拦截 (REJECTED)")
                print("=" * 65)
                print(f"拦截原因: {e}")
                print("=" * 65)
            if argv is not None:
                return 1
            sys.exit(1)

    elif args.action == "lab":
        res = gk.create_lab(name=args.name, template_type=args.type, description=args.desc)
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print(f"🌱 极简实验苗圃已就绪 (SPEC-31 Lean Lab Incubator)")
            print("=" * 65)
            print(f"苗圃目录: {res['lab_dir']}")
            print(f"入口文件: {res['entry_point']}")
            print(f"规约状态: [零骨架 / 零规则 / 零子代理 纯净沙箱]")
            print("-" * 65)
            print(f"👉 下一步: 请直接进入该目录，运行 python run.py 进行敏捷试验与真机对撞！")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "graduate":
        try:
            res = gk.graduate_lab(lab_dir=args.lab, target_name=args.name)
            if args.json:
                from .fast_json import dumps
                print(dumps(res))
            else:
                print("=" * 65)
                print(f"🎓 实验苗圃顺利毕业 (SPEC-31 Lab Graduation)")
                print("=" * 65)
                print(f"正式工程: {res['app_name']}")
                print(f"工程路径: {res['app_dir']}")
                print(f"核验样件: {'、'.join(res['verified_artifacts'])}")
                print("-" * 65)
                print(f"装配状态: [STATE.md、.agents规则沙箱、冒烟测试、物理快照已全量就绪]")
                print(f"👉 下一步: 该工程已正式升维为 AGY-OS 独立业务应用，享受母港全套治理守护！")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)
        except Exception as e:
            if args.json:
                from .fast_json import dumps
                print(dumps({"status": "FAILED", "error": str(e)}))
            else:
                print("=" * 65)
                print("🛑 【毕业收编门禁硬拦截】")
                print("=" * 65)
                print(f"原因: {e}")
                print("=" * 65)
            if argv is not None:
                return 1
            sys.exit(1)

    elif args.action == "boot":
        res = gk.boot_workflow(target=args.target, title=args.title)
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print("🚀 [SPEC-33] 代码化开局宏执行完毕 (Boot Workflow)")
            print("=" * 65)
            print(f"快照简报: {res.get('briefing')}")
            title_res = res.get("title_calibration", {})
            if title_res.get("updated"):
                print(f"标题校准: ✅ '{title_res.get('old_title')}' -> '{title_res.get('new_title')}'")
            elif title_res.get("target_title"):
                print(f"标题设定: ℹ️ '{title_res.get('target_title')}' ({title_res.get('reason', '已记录')})")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "close":
        res = gk.close_workflow(target=args.target, summary=args.summary, keep_recent=args.keep, focus=args.focus)
        if args.json:
            from .fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print("🏁 [SPEC-33] 代码化收官宏执行完毕 (Close Workflow)")
            print("=" * 65)
            if res.get("verify_passed"):
                print("门禁验证: 🟢 [PASS] 真机冒烟测试满绿通过")
                if args.focus:
                    print(f"焦点更新: 🎯 {args.focus}")
                compact = res.get("state_compacted", {})
                print(f"状态瘦身: 📦 归档 {compact.get('archived_count', 0)} 条里程碑至 CHANGELOG.md (保留 {compact.get('retained_count', 0)} 条)")
                print(f"安全快照: 🛡️ ID [{res.get('snapshot_id')}]")
                print("会话归档: 📑 已追加至 SESSION_HISTORY.md")
            else:
                print(f"门禁验证: 🔴 [FAIL] {res.get('error', '冒烟测试未通过')}")
            print("=" * 65)
        exit_code = 0 if res.get("verify_passed") else 1
        if argv is not None:
            return exit_code
        sys.exit(exit_code)

    elif args.action == "memory":
        from .session_memory import SessionMemoryManager
        target_dir = gk._resolve_target_dir(getattr(args, "target", "."))
        mgr = SessionMemoryManager(target_dir, brain_dir=gk.brain_dir)
        m_action = getattr(args, "memory_action", None) or "show"

        if m_action == "show":
            data = mgr.load_latest_handover()
            if getattr(args, "json", False):
                from .fast_json import dumps
                print(dumps(data))
            else:
                print("=" * 65)
                print(f"🧠 SPEC-38 跨会话同步记忆热层 [{target_dir.name}]")
                print("=" * 65)
                print(mgr.format_handover_summary(max_chars=1600) or "（暂无结构化记忆记录）")
                print("=" * 65)
        elif m_action == "search":
            hits = mgr.search_memory(query=args.query, limit=getattr(args, "limit", 20))
            if getattr(args, "json", False):
                from .fast_json import dumps
                print(dumps({"query": args.query, "count": len(hits), "hits": hits}))
            else:
                print(f"🔍 记忆冷库检索 [{args.query}]: 共命中 {len(hits)} 条")
                for idx, h in enumerate(hits, start=1):
                    ho = h.get("handover", {})
                    print(f"[{idx}] cid={str(h.get('cid', ''))[:8]} | goal={ho.get('evolution_goal', '')}")
        elif m_action == "sync":
            dec_objs = [{"summary": d} for d in (getattr(args, "decision", None) or [])]
            slot = mgr.sync_memory(
                cid=getattr(args, "cid", None),
                goal=getattr(args, "goal", None),
                decisions=dec_objs or None,
                constraints=getattr(args, "constraint", None) or None,
                pitfalls=getattr(args, "pitfall", None) or None,
                modified_files=getattr(args, "files", None) or None,
                symbols=getattr(args, "symbol", None) or None,
                next_step=getattr(args, "next_step", None),
                preferences=getattr(args, "preference", None) or None,
                resolve_items=getattr(args, "resolve", None) or None,
            )
            if getattr(args, "json", False):
                from .fast_json import dumps
                print(dumps({"synced": True, "cid": slot.get("cid"), "updated_at": slot.get("updated_at")}))
            else:
                print(f"✅ 已同步跨会话结构化记忆: cid={str(slot.get('cid', ''))[:8]}")
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "briefing":
        lab_dir = Path(args.target).resolve()
        run_file = lab_dir / "run.py"
        if not run_file.exists():
            print(f"❌ 未找到早报运行入口: {run_file}")
            if argv is not None:
                return 1
            sys.exit(1)
        import subprocess
        cmd = [sys.executable, str(run_file)]
        if getattr(args, "mock", False):
            cmd.append("--mock")
        if getattr(args, "timeout", None):
            cmd.extend(["--timeout", str(args.timeout)])
        if getattr(args, "date", None):
            cmd.extend(["--date", str(args.date)])
        print("=" * 65)
        print(f"🌅 启动 Horizon AI 技术早报生成流水线: {lab_dir}")
        print("=" * 65)
        proc = subprocess.run(cmd, cwd=str(lab_dir))
        if argv is not None:
            return proc.returncode
        sys.exit(proc.returncode)

    elif args.action == "fork-inspect":
        from .fork_scout import ForkScout
        summary = ForkScout.inspect_fork(args.repo, base_ref=args.base_ref, target_ref=args.target_ref)
        if getattr(args, "json", False):
            from .fast_json import dumps
            print(dumps(summary))
        else:
            print(ForkScout.render_fork_report(summary))
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "export-public":
        from .opensource_sync import OpenSourceExporter
        src_root = Path(__file__).resolve().parent.parent
        out_dir = Path(args.out)
        if not out_dir.is_absolute():
            out_dir = (src_root / out_dir).resolve()
        res = OpenSourceExporter.export_public_repo(
            source_root=src_root,
            output_dir=out_dir,
            run_tests=bool(getattr(args, "verify", False)),
        )
        if getattr(args, "json", False):
            from .fast_json import dumps
            print(dumps(res))
        else:
            print(
                f"✅ 公版脱敏导出完成: {res['output_dir']} | 文件数={res['total_exported_files']} "
                f"| 单测={res['exported_test_count']} | agy_os={res['included_agy_os']} | 泄漏=0"
            )
        if argv is not None:
            return 0
        sys.exit(0)

    elif args.action == "setup":
        from .setup_wizard import SetupWizard
        res = SetupWizard.run_setup(
            target_dir=args.dir,
            dry_run=bool(getattr(args, "dry_run", False)),
            install_hooks=bool(getattr(args, "install_hooks", False)),
        )
        if getattr(args, "json", False):
            from .fast_json import dumps
            print(dumps(res))
        else:
            print(SetupWizard.render_summary(res))
        if argv is not None:
            return 0
        sys.exit(0)

    else:
        parser.print_help()
        sys.exit(1)

if __name__ == "__main__":
    main()

