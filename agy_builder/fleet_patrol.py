"""
Fleet Patrol & Health Doctor (全域巡航医生与运行时健康管理中枢)
对标 SWE-agent、Sentry 与生产级 APM 运维中枢:
1. 全域 25 款桌面应用常态化巡航健康诊断;
2. SQLite 数据库物理完整性穿透校验 (PRAGMA integrity_check);
3. 飞地总线死信队列 (DLQ - 超过 24h 未消费工件) 扫描与告警;
4. 快照磁盘膨胀与孤儿安全箱体检;
5. 联动 CrashTelemetrySentry 崩溃黑匣子，支持崩溃自动转化为各项目 STATE.md 待办工单。
"""
from __future__ import annotations

import os
import re
import sys
import json
import time
import hashlib
import sqlite3
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Union

from agy_builder import fast_json
from agy_builder.substrate_paths import SubstratePaths
from agy_builder.telemetry_sentry import CrashTelemetrySentry
from agy_builder.templates_registry import LEGACY_GENERIC_SKILLS

logger = logging.getLogger(__name__)

_paths = SubstratePaths()

_DLQ_SKIP_EXACT_NAMES = frozenset({"handover.json", "intent_handover_latest.json"})
_DLQ_SKIP_PREFIXES = ("crash_", "ack_")

EXCLUDED_INFRA_APPS = {"项目构建器", "反重力标准空白工程模板", "AGY-OS", "agy-core"}
UNMODIFIED_LEGACY_SKILL_MD5 = {
    "generative-ui-expert": "0ff40e7f1847c6e148f09ac13b846e9a",
    "git-workflow-pro": "0006221ae3b614b998d2506c4e762e3d",
    "security-auditor": "acdfe74e0442eb7a1f591981f6d01eea",
}
SCAFFOLD_LEAK_PATHS = {"manage.py", "scripts/security_interceptor.py", "scripts/post_turn_audit.py"}
_FACADE_IMPORT_RE = re.compile(r"\b(?:import\s+agy|from\s+agy)\b")
_BUILDER_LEAK_RE = re.compile(r"^\s*(?:from\s+agy_builder\b|import\s+agy_builder\b)", re.MULTILINE)


def compute_skill_dir_md5(skill_dir: Path) -> str:
    """按相对路径确定性计算技能目录 MD5，用于区分原版旧副本与用户魔改版本"""
    h = hashlib.md5()
    for fp in sorted(skill_dir.rglob("*")):
        if fp.is_file():
            h.update(fp.relative_to(skill_dir).as_posix().encode("utf-8"))
            h.update(fp.read_bytes())
    return h.hexdigest()


def check_sqlite_integrity(db_path: Path) -> Tuple[bool, str]:
    """物理校验 SQLite 数据库完整性"""
    if not db_path.exists() or not db_path.is_file():
        return False, "文件不存在"
    conn = None
    try:
        conn = sqlite3.connect(str(db_path), timeout=5.0)
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check;")
        row = cursor.fetchone()
        res = row[0] if row else "unknown"
        return res == "ok", str(res)
    except Exception as e:
        logger.debug("SQLite 检查异常 [%s]: %s", db_path.name, e)
        return False, str(e)
    finally:
        if conn:
            try:
                conn.close()
            except Exception as e:
                logger.debug("关闭 SQLite 连接异常: %s", e)


def scan_dead_letters(bus_dir: Optional[Path] = None, max_age_hours: int = 24) -> List[Dict[str, Any]]:
    """扫描飞地总线顶层与 intents/ 子目录中超过指定时长仍未被消费的死信工件 (DLQ)"""
    b_dir = Path(bus_dir).resolve() if bus_dir else _paths.bus_dir
    dead_letters: List[Dict[str, Any]] = []
    now = time.time()
    max_age_secs = max_age_hours * 3600

    if not b_dir.exists() or not b_dir.is_dir():
        return dead_letters

    from agy_builder.flyline_organizer import FlylineOrganizer

    scan_dirs = [b_dir]
    intents_dir = b_dir / "intents"
    if intents_dir.is_dir():
        scan_dirs.append(intents_dir)

    for s_dir in scan_dirs:
        try:
            candidates = sorted(s_dir.glob("*.json"))
        except OSError as e:
            logger.debug("列举飞地目录失败 [%s]: %s", s_dir, e)
            continue

        for f in candidates:
            fname_lower = f.name.lower()
            if (
                f.name.startswith(".")
                or fname_lower in _DLQ_SKIP_EXACT_NAMES
                or fname_lower.startswith(_DLQ_SKIP_PREFIXES)
            ):
                continue

            ts_val: Any = None
            try:
                raw_text = f.read_text(encoding="utf-8", errors="replace")
                data = json.loads(raw_text) if raw_text.strip() else None
            except (OSError, ValueError, TypeError) as e:
                logger.debug("解析飞地 JSON 失败 [%s]: %s", f.name, e)
                data = None

            if isinstance(data, dict):
                intent_str = str(data.get("intent") or "")
                if intent_str.startswith("ACK_"):
                    continue
                ts_val = data.get("timestamp") or data.get("created_at")

            try:
                st = f.stat()
                mtime = st.st_mtime
                if ts_val is not None:
                    effective_ts = FlylineOrganizer._parse_timestamp(None, ts_val, mtime)
                    ref_ts = min(effective_ts, mtime)
                else:
                    ref_ts = mtime
                age_secs = max(0.0, now - ref_ts)
                if age_secs >= max_age_secs:
                    dead_letters.append({
                        "file_name": f.name,
                        "path": str(f),
                        "age_hours": round(age_secs / 3600, 1),
                        "size_bytes": st.st_size,
                    })
            except OSError as e:
                logger.debug("扫描飞地死信状态异常 [%s]: %s", f.name, e)

    return dead_letters


def clean_dead_letters(bus_dir: Optional[Path] = None, max_age_hours: int = 24) -> int:
    """将飞地总线中超过指定时长的死信工件 (DLQ) 安全归档至 archive/"""
    dls = scan_dead_letters(bus_dir=bus_dir, max_age_hours=max_age_hours)
    if not dls:
        return 0

    b_dir = Path(bus_dir).resolve() if bus_dir else _paths.bus_dir
    from agy_builder.flyline_organizer import FlylineOrganizer

    organizer = FlylineOrganizer(bus_dir=b_dir)
    cleaned = 0
    for dl in dls:
        try:
            p = Path(dl["path"])
            if p.exists():
                organizer.archive_file(p)
                cleaned += 1
        except (OSError, FileNotFoundError) as e:
            logger.debug("归档死信工件异常 [%s]: %s", dl.get("file_name"), e)
    return cleaned


class FleetPatrol:
    """全域巡航医生"""

    def __init__(self, fleet_dir: Optional[Path] = None):
        if fleet_dir:
            self.fleet_dir = Path(fleet_dir).resolve()
        else:
            self.fleet_dir = Path.home() / "Desktop"

    def patrol(
        self,
        auto_register_todo: bool = False,
        snapshot_size_limit_mb: int = 500
    ) -> Dict[str, Any]:
        """
        执行全域深度巡航体检
        返回健康报告大表
        """
        all_crashes = CrashTelemetrySentry.list_crashes(unresolved_only=True)
        crash_by_app: Dict[str, List[Dict[str, Any]]] = {}
        for c in all_crashes:
            app_n = c.get("app_name", "unknown")
            crash_by_app.setdefault(app_n, []).append(c)

        dead_letters = scan_dead_letters(bus_dir=_paths.bus_dir, max_age_hours=24)

        apps_report = []
        issues_summary = []
        total_apps = 0
        healthy_count = 0
        warning_count = 0
        crash_count = 0

        if self.fleet_dir.exists() and self.fleet_dir.is_dir():
            for app_dir in sorted(self.fleet_dir.iterdir()):
                if not app_dir.is_dir() or app_dir.name.startswith("."):
                    continue

                # 仅将包含反重力特征或代码的目录视作应用
                has_agy = (
                    (app_dir / "STATE.md").exists()
                    or (app_dir / ".agents").exists()
                    or (app_dir / "manage.py").exists()
                    or any(app_dir.glob("*.py"))
                )
                if not has_agy:
                    continue

                total_apps += 1
                app_name = app_dir.name
                app_issues = []

                # 1. 检查崩溃记录
                app_crashes = crash_by_app.get(app_name, [])
                if app_crashes:
                    app_issues.append({
                        "level": "CRASH",
                        "type": "unresolved_crashes",
                        "detail": f"存在 {len(app_crashes)} 个未解决的运行时崩溃 (最近: {app_crashes[0].get('exc_type')})"
                    })

                # 2. 检查 SQLite 数据库完整性
                sqlite_corruptions = []
                for db_file in app_dir.glob("**/*.db"):
                    if any(p in EXCLUDE_PATTERNS for p in db_file.parts):
                        continue
                    ok, msg = check_sqlite_integrity(db_file)
                    if not ok:
                        sqlite_corruptions.append(f"{db_file.name}: {msg}")

                if sqlite_corruptions:
                    app_issues.append({
                        "level": "WARNING",
                        "type": "sqlite_corrupt",
                        "detail": f"发现损坏的 SQLite 数据库: {', '.join(sqlite_corruptions)}"
                    })

                # 3. 检查快照磁盘空间
                snap_dir = app_dir / ".agents" / ".snapshots"
                snap_mb = 0.0
                if snap_dir.exists():
                    try:
                        total_bytes = sum(f.stat().st_size for f in snap_dir.glob("**/*") if f.is_file())
                        snap_mb = total_bytes / (1024 * 1024)
                    except OSError as e:
                        logger.debug("读取快照磁盘体积异常: %s", e)

                if snap_mb > snapshot_size_limit_mb:
                    app_issues.append({
                        "level": "WARNING",
                        "type": "snapshot_bloat",
                        "detail": f"快照占用过大: {snap_mb:.1f}MB (超过警戒线 {snapshot_size_limit_mb}MB)"
                    })

                # 4. 检查子代理与规则一致性 (Subagent-Rule Drift)
                sub_dir = app_dir / ".agents" / "subagents"
                if sub_dir.exists() and any(sub_dir.glob("*.json")):
                    gemini_file = app_dir / ".agents" / "rules" / "GEMINI.md"
                    if not gemini_file.exists():
                        app_issues.append({
                            "level": "WARNING",
                            "type": "subagent_rule_drift",
                            "detail": "已配置子代理但缺失 .agents/rules/GEMINI.md 规则文件"
                        })
                    else:
                        try:
                            g_content = gemini_file.read_text(encoding="utf-8", errors="replace")
                            is_modern_jit = ("JIT" in g_content or "极速启动" in g_content)
                            pos_r0 = g_content.find("0.")
                            pos_r1_match = re.search(r"^##\s*.*?1\.", g_content, re.MULTILINE)
                            is_r0_top = (pos_r0 != -1 and (pos_r1_match is None or pos_r0 < pos_r1_match.start()))
                            if not is_modern_jit or not is_r0_top:
                                app_issues.append({
                                    "level": "WARNING",
                                    "type": "subagent_rule_drift",
                                    "detail": "子代理规则发生漂移: 缺少现代 JIT 懒加载 Rule 0 或 Rule 0 被移位未置顶"
                                })
                        except OSError as e:
                            logger.debug("读取 GEMINI.md 异常: %s", e)

                # 5. 检查 STATE.md 行数与臃肿度 (State Bloat)
                state_file = app_dir / "STATE.md"
                if state_file.exists():
                    try:
                        line_count = len(state_file.read_text(encoding="utf-8", errors="replace").splitlines())
                        if line_count > 80:
                            app_issues.append({
                                "level": "WARNING",
                                "type": "state_bloat",
                                "detail": f"STATE.md 过于臃肿 ({line_count} 行 > 80 行警戒线)，建议执行 compact-state"
                            })
                    except OSError as e:
                        logger.debug("读取 STATE.md 异常: %s", e)

                # 计算该应用健康评级
                if any(i["level"] == "CRASH" for i in app_issues):
                    app_status = "CRASH"
                    crash_count += 1
                elif any(i["level"] == "WARNING" for i in app_issues):
                    app_status = "WARNING"
                    warning_count += 1
                else:
                    app_status = "HEALTHY"
                    healthy_count += 1

                # 4. 自动转化为待办工单 (Bug-to-STATE)
                if auto_register_todo and app_crashes:
                    self._register_crashes_to_state(app_dir, app_crashes)

                apps_report.append({
                    "app_name": app_name,
                    "status": app_status,
                    "issues": app_issues,
                    "crashes_count": len(app_crashes),
                    "snapshot_size_mb": round(snap_mb, 1)
                })

                if app_issues:
                    issues_summary.append({
                        "app_name": app_name,
                        "issues": app_issues
                    })

        report = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "summary": {
                "total_apps": total_apps,
                "healthy_apps": healthy_count,
                "warning_apps": warning_count,
                "crash_apps": crash_count,
                "dead_letters_count": len(dead_letters),
                "unresolved_crashes_count": len(all_crashes)
            },
            "dead_letters": dead_letters,
            "apps_report": apps_report,
            "issues_summary": issues_summary
        }
        return report

    def _register_crashes_to_state(self, app_dir: Path, crashes: List[Dict[str, Any]]) -> int:
        """将未解决的严重崩溃以待办事项形式自动写入对应工程 STATE.md"""
        state_file = app_dir / "STATE.md"
        if not state_file.exists():
            return 0

        try:
            content = state_file.read_text(encoding="utf-8")
        except OSError as e:
            logger.debug("读取 STATE.md 失败: %s", e)
            return 0

        added = 0
        for c in crashes:
            fp = c.get("fingerprint", "")
            if not fp or f"指纹: {fp}" in content:
                continue  # 已登记过，防重复

            exc_type = c.get("exc_type", "RuntimeError")
            loc = c.get("location", "unknown")
            cnt = c.get("occurrences", 1)
            todo_line = f"- [ ] 🚨 【运行时故障自愈】{exc_type} in {loc} (指纹: {fp}, 发生 {cnt} 次)\n"

            # 插入到待办看板末尾
            if "### ⏳ 后续演进探索与待办" in content:
                parts = content.split("### ⏳ 后续演进探索与待办", 1)
                content = parts[0] + "### ⏳ 后续演进探索与待办\n" + todo_line + parts[1]
                added += 1
            elif "## 📋 任务推进与交付看板" in content:
                parts = content.split("## 📋 任务推进与交付看板", 1)
                content = parts[0] + "## 📋 任务推进与交付看板\n\n### ⏳ 运行时异常自愈\n" + todo_line + parts[1]
                added += 1

        if added > 0:
            try:
                state_file.write_text(content, encoding="utf-8")
                logger.debug("已将 %d 项崩溃自动登记至 %s STATE.md", added, app_dir.name)
            except OSError as e:
                logger.debug("写入 STATE.md 失败: %s", e)

        return added


EXCLUDE_PATTERNS = {".git", ".snapshots", "venv", ".venv", "node_modules", "__pycache__"}


def patrol(
    fleet_dir: Optional[Path] = None,
    auto_register_todo: bool = False
) -> Dict[str, Any]:
    """模块便捷入口"""
    doctor = FleetPatrol(fleet_dir=fleet_dir)
    return doctor.patrol(auto_register_todo=auto_register_todo)


def _check_venv_agy_pth(app_dir: Path) -> Tuple[bool, Optional[bool]]:
    """检查工程是否存在独立虚拟环境及是否已挂载 agy_substrate.pth（只读）"""
    venv_dirs = [app_dir / name for name in (".venv", "venv") if (app_dir / name).is_dir()]
    if not venv_dirs:
        return False, None
    for vdir in venv_dirs:
        if (vdir / "Lib" / "site-packages" / "agy_substrate.pth").is_file():
            return True, True
        if any(vdir.glob("lib/*/site-packages/agy_substrate.pth")):
            return True, True
    return True, False


def _scan_app_python_imports(app_dir: Path) -> Tuple[int, List[str], List[str], List[str], List[str]]:
    """只读扫描工程内业务 Python 文件的 agy 门面调用与 agy_builder 穿透情况"""
    skip_dirs = EXCLUDE_PATTERNS | {"dist", "build"}
    py_count = 0
    agy_facade_files: List[str] = []
    agy_builder_leaks: List[str] = []
    business_leaks: List[str] = []
    scaffold_leaks: List[str] = []

    for root, dirs, files in os.walk(app_dir):
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs)
        for fn in sorted(files):
            if not fn.endswith(".py"):
                continue
            py_count += 1
            fp = Path(root) / fn
            rel_posix = fp.relative_to(app_dir).as_posix()
            try:
                txt = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if _FACADE_IMPORT_RE.search(txt):
                agy_facade_files.append(rel_posix)
            if _BUILDER_LEAK_RE.search(txt):
                agy_builder_leaks.append(rel_posix)
                if rel_posix in SCAFFOLD_LEAK_PATHS or rel_posix.startswith("tests/"):
                    scaffold_leaks.append(rel_posix)
                else:
                    business_leaks.append(rel_posix)

    return py_count, agy_facade_files, agy_builder_leaks, business_leaks, scaffold_leaks


def _inspect_single_app_alignment(app_dir: Path) -> Dict[str, Any]:
    """对单个业务工程执行只读底座对齐与外挂槽位体检"""
    py_count, agy_facade_files, agy_builder_leaks, business_leaks, scaffold_leaks = (
        _scan_app_python_imports(app_dir)
    )

    skills_dir = app_dir / ".agents" / "skills"
    private_skills: List[str] = []
    legacy_generic_skills: List[str] = []
    if skills_dir.is_dir():
        for sd in sorted(skills_dir.iterdir()):
            if not sd.is_dir():
                continue
            if sd.name in LEGACY_GENERIC_SKILLS:
                expected_md5 = UNMODIFIED_LEGACY_SKILL_MD5.get(sd.name)
                if expected_md5 and compute_skill_dir_md5(sd) == expected_md5:
                    legacy_generic_skills.append(sd.name)
                else:
                    private_skills.append(sd.name)
            elif sd.name != "project-lifecycle":
                private_skills.append(sd.name)

    has_venv, venv_has_agy_pth = _check_venv_agy_pth(app_dir)
    has_state_md = (app_dir / "STATE.md").is_file()

    gemini_rule = app_dir / ".agents" / "rules" / "GEMINI.md"
    gemini_rule_lines = 0
    if gemini_rule.is_file():
        try:
            gemini_rule_lines = len(gemini_rule.read_text(encoding="utf-8", errors="ignore").splitlines())
        except OSError:
            gemini_rule_lines = 0

    drift_reasons: List[str] = []
    if business_leaks:
        drift_reasons.append("business_agy_builder_leak")
    if legacy_generic_skills:
        drift_reasons.append("legacy_generic_skills_present")
    if has_venv and not venv_has_agy_pth:
        drift_reasons.append("venv_missing_agy_pth")
    if not has_state_md:
        drift_reasons.append("missing_state_md")

    return {
        "app_name": app_dir.name,
        "app_path": str(app_dir),
        "status": "aligned" if not drift_reasons else "drift",
        "drift_reasons": drift_reasons,
        "py_files_count": py_count,
        "agy_facade_files": agy_facade_files,
        "agy_builder_leaks": agy_builder_leaks,
        "business_leaks": business_leaks,
        "scaffold_leaks": scaffold_leaks,
        "private_skills": private_skills,
        "legacy_generic_skills": legacy_generic_skills,
        "has_venv": has_venv,
        "venv_has_agy_pth": venv_has_agy_pth,
        "has_state_md": has_state_md,
        "gemini_rule_lines": gemini_rule_lines,
    }


def audit_fleet_alignment(fleet_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """只读巡检桌面业务工程的底座 API 对齐度、外挂纯洁度与虚拟环境连通性"""
    target_dir = Path(fleet_dir).resolve() if fleet_dir else _paths.desktop_dir
    apps: List[Dict[str, Any]] = []

    if target_dir.exists() and target_dir.is_dir():
        for child in sorted(target_dir.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if child.name in EXCLUDED_INFRA_APPS:
                continue
            if not (child / ".agents").is_dir():
                continue
            apps.append(_inspect_single_app_alignment(child))

    aligned_apps = sum(1 for a in apps if a["status"] == "aligned")
    drift_apps = len(apps) - aligned_apps
    business_leak_apps = sum(1 for a in apps if a["business_leaks"])
    legacy_skill_apps = sum(1 for a in apps if a["legacy_generic_skills"])
    venv_broken_apps = sum(1 for a in apps if a["has_venv"] and not a["venv_has_agy_pth"])

    return {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fleet_dir": str(target_dir),
        "summary": {
            "total_apps": len(apps),
            "aligned_apps": aligned_apps,
            "drift_apps": drift_apps,
            "business_leak_apps": business_leak_apps,
            "legacy_skill_apps": legacy_skill_apps,
            "venv_broken_apps": venv_broken_apps,
        },
        "apps": apps,
    }
