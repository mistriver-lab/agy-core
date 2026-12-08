"""Zero-Friction Onboarding & Setup Wizard (一键新手引导与宿主环境装配向导).

借鉴成熟开源 CLI 工具（uv / pre-commit / aiguard）的交互设计：
1. 自动探测本机 Python、Git 与 AI 客户端宿主目录（~/.gemini、~/.claude、~/.cursor）；
2. 在目标项目一键装配最小护栏（STATE.md、基线快照）并立即运行一次 AST 反虚伪体检；
3. 支持 --dry-run / --yes 无头模式与已有 hooks.json 自动 .bak 备份保护。
"""
from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .anti_hypocrisy import AntiHypocrisyLinter
from .snapshot_manager import SnapshotManager

logger = logging.getLogger(__name__)


def detect_host_environment(home_dir: Optional[Path] = None) -> Dict[str, Any]:
    """探测宿主机 Python、Git 与常见 AI 编程客户端目录。"""
    home = Path(home_dir).resolve() if home_dir else Path.home().resolve()
    clients = {
        "antigravity": (home / ".gemini").is_dir(),
        "claude_code": (home / ".claude").is_dir(),
        "cursor": (home / ".cursor").is_dir(),
    }
    return {
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "python_ok": sys.version_info >= (3, 9),
        "git_available": shutil.which("git") is not None,
        "home_dir": str(home),
        "clients_detected": clients,
    }


def _default_state_template(project_name: str) -> str:
    return (
        f"# {project_name} - Session State (STATE.md)\n\n"
        "## 🎯 当前焦点\n"
        "- 已接入 AGY Core 基础护栏（快照 + AST 反虚伪体检）\n\n"
        "## 📋 待办任务\n"
        "- 无待办\n"
    )


def _default_gemini_rule_template() -> str:
    return (
        "---\n"
        "trigger: always_on\n"
        "---\n"
        "# Project Guardrails\n\n"
        "- Never swallow exceptions silently (`except: pass`).\n"
        "- Create a snapshot before major refactors (`agy-gatekeeper snapshot`).\n"
    )


class SetupWizard:
    """面向新手与跨平台用户的 30 秒开箱装配向导。"""

    @classmethod
    def run_setup(
        cls,
        target_dir: Path | str = ".",
        home_dir: Optional[Path] = None,
        dry_run: bool = False,
        install_hooks: bool = False,
    ) -> Dict[str, Any]:
        """对指定目录执行环境体检、最小护栏初始化、基线快照与代码审计。"""
        root = Path(target_dir).resolve()
        if not root.exists() or not root.is_dir():
            raise FileNotFoundError(f"目标项目目录不存在: {root}")

        env_info = detect_host_environment(home_dir=home_dir)
        actions: List[str] = []

        state_file = root / "STATE.md"
        if not state_file.exists():
            actions.append("create:STATE.md")
            if not dry_run:
                state_file.write_text(_default_state_template(root.name), encoding="utf-8")

        rule_file = root / ".agents" / "rules" / "GEMINI.md"
        if not rule_file.exists():
            actions.append("create:.agents/rules/GEMINI.md")
            if not dry_run:
                rule_file.parent.mkdir(parents=True, exist_ok=True)
                rule_file.write_text(_default_gemini_rule_template(), encoding="utf-8")

        snapshot_id: Optional[str] = None
        has_snapshot = any((root / ".agents" / ".snapshots").glob("snap_*")) or any(
            (root / ".snapshots").glob("snap_*")
        )
        if not has_snapshot:
            actions.append("create:baseline_snapshot")
            if not dry_run:
                snap_res = SnapshotManager.create_snapshot(str(root), "agy-core setup baseline")
                snapshot_id = snap_res.get("snapshot_id")

        # 立即运行一次 AST 反虚伪体检，让用户 10 秒内看到真实反馈
        violations = AntiHypocrisyLinter().scan_directory(root, exclude_tests=True)
        swallow_count = sum(1 for v in violations if v.get("violation_type") == "SILENT_EXCEPTION_SWALLOW")

        hooks_status = "skipped"
        if install_hooks:
            home = Path(env_info["home_dir"])
            hooks_cfg = home / ".gemini" / "config" / "hooks.json"
            runtime_dir = home / ".gemini" / "antigravity" / "runtime"
            shim_path = runtime_dir / "agy_hook_shim.py"
            actions.append("install:global_hook_shim")
            if not dry_run:
                if hooks_cfg.is_file():
                    backup = hooks_cfg.with_suffix(".json.bak")
                    shutil.copy2(hooks_cfg, backup)
                from datetime import datetime, timezone
                from .atomic_fs import atomic_write_text
                from .global_hook_engine import deploy_hook_shim, install_global_hooks

                deploy_hook_shim(shim_path=shim_path)
                releases_dir = runtime_dir / "releases"
                cur_file = releases_dir / "current.txt"
                if not cur_file.is_file():
                    pkg_dir = Path(__file__).resolve().parent
                    seed_ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                    seed_dir = releases_dir / seed_ts
                    seed_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(
                        pkg_dir,
                        seed_dir / "agy_builder",
                        dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                    )
                    atomic_write_text(cur_file, seed_ts)
                install_global_hooks(target_file=hooks_cfg, shim_path=shim_path)
                hooks_status = "installed"
            else:
                hooks_status = "dry_run"

        return {
            "status": "ok",
            "dry_run": dry_run,
            "target_dir": str(root),
            "environment": env_info,
            "actions": actions,
            "snapshot_id": snapshot_id,
            "audit_summary": {
                "total_violations": len(violations),
                "silent_swallows": swallow_count,
            },
            "hooks_status": hooks_status,
        }

    @staticmethod
    def render_summary(result: Dict[str, Any]) -> str:
        """渲染人类友好的双语引导报告。"""
        env = result["environment"]
        clients = [k for k, v in env["clients_detected"].items() if v]
        client_str = ", ".join(clients) if clients else "none (standalone CLI mode)"
        audit = result["audit_summary"]
        lines = [
            "=" * 64,
            "🚀 AGY Core Onboarding & Setup Summary",
            "=" * 64,
            f"Target Workspace : {result['target_dir']}",
            f"Python / Git     : Python {env['python_version']} | git={'OK' if env['git_available'] else 'MISSING'}",
            f"Detected Clients : {client_str}",
            f"Actions Taken    : {', '.join(result['actions']) if result['actions'] else 'already initialized'}",
            f"Code Health Scan : {audit['total_violations']} issues ({audit['silent_swallows']} silent except:pass)",
            f"Global Hooks     : {result['hooks_status']}",
            "-" * 64,
            "Next Steps (下一步建议):",
            "  1. Run `agy-gatekeeper audit-code` anytime to catch hidden silent exceptions.",
            "  2. Run `agy-gatekeeper fork-inspect main <branch>` to inspect forks safely.",
            "=" * 64,
        ]
        return "\n".join(lines)
