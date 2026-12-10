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
import importlib.util
import subprocess
import tempfile
import logging
import xml.etree.ElementTree as ET
from functools import cached_property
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


def __getattr__(name: str):
    """按需懒加载兼容导出的模块级符号，避免 import agy_builder.gatekeeper 时急切加载重型依赖。"""
    if name == "SpecAuditor":
        from .spec_auditor import SpecAuditor
        return SpecAuditor
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class AGYGatekeeper:
    """反重力工程与对话生命周期硬门禁 (懒加载子引擎，实例化 < 25ms)"""

    def __init__(self, workspace_dir: Optional[Path] = None, brain_dir: Optional[Path] = None):
        self.workspace_dir = Path(workspace_dir).resolve() if workspace_dir else Path.cwd().resolve()
        self._brain_dir_override = Path(brain_dir).resolve() if brain_dir else None

    @cached_property
    def paths(self):
        from .substrate_paths import SubstratePaths
        return SubstratePaths()

    @cached_property
    def brain_dir(self) -> Path:
        if self._brain_dir_override is not None:
            return self._brain_dir_override
        return self.paths.brain_dir

    @cached_property
    def scout(self):
        from .github_scout import GitHubScout
        return GitHubScout()

    @cached_property
    def orchestrator(self):
        from .model_orchestrator import ModelOrchestrator
        return ModelOrchestrator(workspace_dir=self.workspace_dir)

    @cached_property
    def linter(self):
        from .anti_hypocrisy import AntiHypocrisyLinter
        return AntiHypocrisyLinter()

    @cached_property
    def enclave_watcher(self):
        from .enclave_watcher import EnclaveWatcher
        return EnclaveWatcher()

    @cached_property
    def doc_inspector(self):
        from .doc_inspector import DocInspector
        return DocInspector()

    @cached_property
    def doc_cataloger(self):
        from .doc_cataloger import DocCataloger
        return DocCataloger()

    @cached_property
    def epistemic_verifier(self):
        from .epistemic_verifier import EpistemicVerifier
        return EpistemicVerifier()

    @cached_property
    def spec_auditor(self):
        from .spec_auditor import SpecAuditor
        return SpecAuditor

    @cached_property
    def analyzer(self):
        from .test_impact_analyzer import TestImpactAnalyzer
        return TestImpactAnalyzer(repo_root=self.workspace_dir)

    @cached_property
    def bloat_guard(self):
        from .bloat_guard import BloatGuard
        return BloatGuard(workspace_dir=self.workspace_dir)

    @cached_property
    def flyline_organizer(self):
        from .flyline_organizer import FlylineOrganizer
        return FlylineOrganizer()

    @cached_property
    def flyline_reactor(self):
        from .flyline_reactor import FlylineReactor
        return FlylineReactor()

    @cached_property
    def incubator(self):
        from .lab_incubator import LabIncubator
        return LabIncubator(desktop_dir=self.paths.desktop_dir)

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

        from .file_lock import file_lock

        clean_focus = focus.strip()
        if clean_focus.startswith("`") and clean_focus.endswith("`") and len(clean_focus) >= 2:
            formatted_focus = clean_focus
        else:
            formatted_focus = f"`{clean_focus}`"

        lock_path = state_file.with_name(".state_compact.lock")
        with file_lock(lock_path, blocking=True, timeout=3.0, stale_seconds=15.0):
            raw_content = state_file.read_bytes().decode("utf-8", errors="replace")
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

            target_line_idx = -1
            for i in range(header_idx + 1, len(lines)):
                line = lines[i]
                stripped = line.strip()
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

            new_bytes = "".join(lines).encode("utf-8")
            tmp_path = state_file.with_name(f".{state_file.name}.{os.getpid()}.tmp")
            tmp_path.write_bytes(new_bytes)
            os.replace(tmp_path, state_file)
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
        from .snapshot_manager import SnapshotManager
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.arm_app(str(target_path), description=description)

    def arm_all_apps(self, desktop_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
        """全域批量巡航铺装基线快照与回退装甲"""
        from .snapshot_manager import SnapshotManager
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
        from .snapshot_manager import SnapshotManager
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.create_snapshot(str(target_path), description=description)

    def list_snapshots(self, target: str = "current") -> List[Dict[str, Any]]:
        """列出目标的历史快照"""
        from .snapshot_manager import SnapshotManager
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.list_snapshots(str(target_path))

    def rollback_snapshot(self, target: str = "current", snapshot_id: str = "") -> Dict[str, Any]:
        """将目标秒级回退至指定历史快照"""
        from .snapshot_manager import SnapshotManager
        target_path = self._resolve_target_dir(target)
        return SnapshotManager.restore_snapshot(str(target_path), snapshot_id=snapshot_id)

    def prune_fleet(self, fleet_dir: Optional[Union[str, Path]] = None, keep: int = 5, dry_run: bool = False) -> Dict[str, Any]:
        """全域扫描业务应用，批量无损裁剪超量陈旧历史快照 (GC 巡航调度)"""
        from .snapshot_manager import SnapshotManager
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

        from .global_hook_engine import RED_STEP_THRESHOLD, YELLOW_STEP_THRESHOLD

        suggested_action = "ready_to_act"
        if intent_triage.get("is_blocked"):
            suggested_action = "mode_c_tracer_bullet_only"
        elif session_info["step_count"] >= RED_STEP_THRESHOLD:
            suggested_action = "force_circuit_break"
        elif session_info["step_count"] >= YELLOW_STEP_THRESHOLD:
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

                def _norm_hook_node(node: Any) -> Any:
                    if isinstance(node, list):
                        return [_norm_hook_node(x) for x in node]
                    if isinstance(node, dict):
                        norm: Dict[str, Any] = {}
                        for k in ("matcher", "type", "timeout"):
                            if k in node:
                                norm[k] = node[k]
                        if "command" in node:
                            parts = str(node["command"]).strip().split()
                            norm["subcmd"] = parts[-1] if parts else ""
                        if "hooks" in node:
                            norm["hooks"] = _norm_hook_node(node["hooks"])
                        return norm
                    return node

                expected = generate_global_hooks_config(python_exe="python")["agy-global-circuit-breaker"]
                drift = _norm_hook_node(expected) != _norm_hook_node(breaker)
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
        from .snapshot_manager import SnapshotManager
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
                from .model_orchestrator import ModelOrchestrator
                orchestrator = ModelOrchestrator(workspace_dir=target_dir)
                clip_text = orchestrator.read_clipboard()
                if clip_text:
                    payload = clip_text
            except Exception as e:
                logger.debug("读取剪贴板失败: %s", e)

        if not payload:
            # 尝试从飞地总线读取 handover_response.json
            from .substrate_paths import SubstratePaths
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
            from .snapshot_manager import SnapshotManager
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
    import argparse
    from .commands import register_all, dispatch_action

    parser = argparse.ArgumentParser(description="AGY Hard Gatekeeper & Circuit Breaker CLI")
    subparsers = parser.add_subparsers(dest="action", help="Action to execute")
    reg = register_all(subparsers)
    args = parser.parse_args(argv)
    if not args.action:
        parser.print_help()
        if argv is not None:
            return 1
        sys.exit(1)

    gk = AGYGatekeeper()
    res = dispatch_action(args.action, args, gk, argv=argv, parser=parser, modules=reg["modules"])
    if res is not None:
        return res
    parser.print_help()
    if argv is not None:
        return 1
    sys.exit(1)


if __name__ == "__main__":
    main()
