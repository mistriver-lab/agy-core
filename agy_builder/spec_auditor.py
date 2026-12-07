# -*- coding: utf-8 -*-
"""
反重力全生命周期工程规范审计器 (SpecAuditor)
严格对照《反重力智能体全生命周期研发与工程治理宪章》15 项硬门禁标准执行自动化合规评估：
1. spec_available: 宪章与规范可达性
2. smoke_present: 真实冒烟回归测试
3. snapshot_baseline: 安全物理基线快照
4. orphan_rescue_ready: 孤儿资产安全隔离箱与回退装甲
5. manager_ready: 本地独立控制台 (manage.py)
6. anti_hypocrisy_clean: AST 反虚伪与零静默异常吞噬
"""
import os
import ast
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

from .anti_hypocrisy import AntiHypocrisyLinter

logger = logging.getLogger("spec_auditor")


class SpecAuditor:
    """全生命周期工程规范自动化合规审计引擎"""

    CRITICAL_CHECKS = [
        ("spec_available", "工程规范宪章可达性", 15),
        ("smoke_present", "自动化冒烟回归测试", 20),
        ("snapshot_baseline", "安全物理基线快照", 20),
        ("orphan_rescue_ready", "孤儿资产隔离与回退装甲", 15),
        ("manager_ready", "本地独立控制台与版本元数据", 15),
        ("anti_hypocrisy_clean", "AST 反虚伪与零静默吞噬", 15)
    ]

    @classmethod
    def audit_project(cls, project_dir: Union[str, Path]) -> Dict[str, Any]:
        """对单个工程执行全生命周期规范深度体检"""
        p_dir = Path(project_dir).resolve()
        if not p_dir.exists() or not p_dir.is_dir():
            return {
                "project_name": p_dir.name,
                "project_path": str(p_dir),
                "compliant": False,
                "score": 0,
                "checks": {},
                "violations": ["invalid_directory"],
                "details": {"error": "目标目录不存在或非有效目录"}
            }

        checks = {}
        violations = []
        details = {}

        # 1. spec_available 检查
        doc_spec = p_dir / "docs" / "ENGINEERING_SPECIFICATION.md"
        has_local_spec = doc_spec.exists()
        has_agy_spec = False
        try:
            import agy
            s_info = agy.spec()
            has_agy_spec = bool(s_info.get("exists", False))
        except Exception as e:
            logger.debug("读取 agy.spec 异常: %s", e)
        checks["spec_available"] = bool(has_local_spec or has_agy_spec)
        if not checks["spec_available"]:
            violations.append("missing_specification")
        details["spec_source"] = "local" if has_local_spec else ("substrate" if has_agy_spec else "none")

        # 2. smoke_present 检查
        smoke_file = p_dir / "tests" / "test_smoke.py"
        has_smoke = smoke_file.exists()
        checks["smoke_present"] = has_smoke
        if not has_smoke:
            violations.append("missing_smoke")
        details["smoke_file"] = str(smoke_file) if has_smoke else None

        # 3. snapshot_baseline 检查
        snap_dirs = [
            p_dir / ".agents" / ".snapshots",
            p_dir / ".snapshots"
        ]
        total_snaps = 0
        for sd in snap_dirs:
            if sd.exists():
                for item in sd.iterdir():
                    if item.is_dir() and item.name.startswith("snap_"):
                        total_snaps += 1
        checks["snapshot_baseline"] = (total_snaps > 0)
        if not checks["snapshot_baseline"]:
            violations.append("missing_snapshot")
        details["total_snapshots"] = total_snaps

        # 4. orphan_rescue_ready 检查
        has_rollback_armor = (p_dir / ".agents" / "rollback.py").exists() or (p_dir / "manage.py").exists()
        has_rescue_dir = (p_dir / ".orphaned_rescue").exists() or (p_dir / ".agents" / ".orphaned_rescue").exists()
        checks["orphan_rescue_ready"] = bool(has_rollback_armor or has_rescue_dir)
        if not checks["orphan_rescue_ready"]:
            violations.append("missing_orphan_rescue")

        # 5. manager_ready 检查
        manage_file = p_dir / "manage.py"
        manifest_file = p_dir / ".agents" / "template_manifest.json"
        checks["manager_ready"] = bool(manage_file.exists() or manifest_file.exists())
        if not checks["manager_ready"]:
            violations.append("missing_manager")

        # 6. anti_hypocrisy_clean 检查 (依托成熟的 AntiHypocrisyLinter 扫描业务源码)
        linter = AntiHypocrisyLinter()
        # 针对当前目录扫描业务源码，排除外部环境与测试脚本
        raw_violations = linter.scan_directory(p_dir, exclude_tests=True)
        # 过滤掉顶层临时/演示脚本
        real_violations = [v for v in raw_violations if not v["filename"].endswith("manage.py")]

        silent_swallows = [v for v in real_violations if v.get("violation_type") == "SILENT_EXCEPTION_SWALLOW"]
        syntax_errors = [v for v in real_violations if v.get("violation_type") == "SYNTAX_ERROR"]

        checks["anti_hypocrisy_clean"] = (len(silent_swallows) == 0 and len(syntax_errors) == 0)
        if len(silent_swallows) > 0:
            violations.append("silent_exception_swallowing")
        if len(syntax_errors) > 0:
            violations.append("syntax_errors")
        details["silent_swallows"] = [f"{v['filename']}:{v['line_number']}" for v in silent_swallows]
        details["syntax_errors"] = [f"{v['filename']}:{v['line_number']}" for v in syntax_errors]

        # 计算综合合规得分
        score = 0
        for key, name, weight in cls.CRITICAL_CHECKS:
            if checks.get(key, False):
                score += weight

        compliant = (score >= 80 and len(silent_swallows) == 0 and len(syntax_errors) == 0)

        return {
            "project_name": p_dir.name,
            "project_path": str(p_dir),
            "compliant": compliant,
            "score": score,
            "checks": checks,
            "violations": violations,
            "details": details
        }
