"""AGY Gatekeeper CLI commands: hooks."""
import os
import sys
import re
import json
import time
import hashlib
import datetime
import subprocess
import tempfile
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

from ..gatekeeper import AGYGatekeeper

logger = logging.getLogger(__name__)


def register_subparsers(subparsers):
    p_hstat = subparsers.add_parser("hook-status", help="Inspect global lifecycle hooks status and circuit breaker configuration")
    p_hstat.add_argument("--json", action="store_true", help="Output status as JSON")
    p_hinst = subparsers.add_parser("hook-install", help="Deploy/update global lifecycle hooks to ~/.gemini/config/hooks.json")
    subparsers.add_parser("sync-fleet-rules", help="Sync flow rules across desktop fleet workspaces")
    subparsers.add_parser("hook-release", help="Compile, test, and atomically release agy_builder to runtime/releases")
    subparsers.add_parser("hook-rollback", help="Atomically rollback runtime/releases/current.txt to previous version")


def dispatch(action, args, gk, argv=None, parser=None):
    if action == "hook-status":
        res = gk.get_hook_status()
        if args.json:
            from ..fast_json import dumps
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
                pre_label = "🟢 已挂载 (SPEC-39/40 首步选模失配即停 + 按需拓扑路由)"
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
    elif action == "hook-install":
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
    elif action == "hook-release":
        import py_compile
        import shutil
        import subprocess
        from datetime import datetime, timezone

        root_dir = Path(__file__).resolve().parent.parent.parent
        pkg_dir = root_dir / "agy_builder"
        for py_file in sorted(pkg_dir.rglob("*.py")):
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
        from ..atomic_fs import atomic_write_text
        from ..file_lock import file_lock

        if os.environ.get("AGY_HOOK_RELEASE_RUNNING") != "1":
            from ..global_hook_engine import deploy_hook_shim, get_default_shim_path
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
                atomic_write_text(cur_file, seed_ts)

            test_env = os.environ.copy()
            test_env["AGY_HOOK_RELEASE_RUNNING"] = "1"
            candidate_tests = [
                "tests/test_global_hook_circuit_breaker.py",
                "tests/test_hook_crash_resilience.py",
                "tests/test_context_budget_breaker.py",
                "tests/test_hook_contract_shape.py",
                "tests/test_harness_necessity_gate.py",
                "tests/test_model_switch_calibration_gate.py",
            ]
            hook_tests = [t for t in candidate_tests if (root_dir / t).is_file()]
            test_res = subprocess.run(
                [sys.executable, "-m", "pytest", *hook_tests, "-q"],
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
        with file_lock(releases_dir / ".release.lock", timeout=10.0):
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
            atomic_write_text(cur_file, ts)
        if os.environ.get("AGY_HOOK_RELEASE_RUNNING") != "1":
            from ..global_hook_engine import deploy_hook_shim
            from ..model_calibration_gate import sync_calibration_registry_to_global

            deploy_hook_shim()
            if seed_reg.is_file():
                sync_calibration_registry_to_global(seed_path=seed_reg)
        print(f"✅ hook-release 成功: {ts} -> {final_dir}")
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "sync-fleet-rules":
        from ..global_hook_engine import sync_fleet_flow_rules
        res = sync_fleet_flow_rules()
        print(f"✅ 舰队规则同步完成: 更新 {res.get('updated_count', 0)} 个规则文件")
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "hook-rollback":
        releases_dir = Path.home() / ".gemini" / "antigravity" / "runtime" / "releases"
        cur_file = releases_dir / "current.txt"
        if not releases_dir.exists():
            print("❌ 尚未存在 releases 目录，无可回退版本")
            if argv is not None:
                return 1
            sys.exit(1)
        from ..atomic_fs import atomic_write_text
        from ..file_lock import file_lock
        with file_lock(releases_dir / ".release.lock", timeout=10.0):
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
            atomic_write_text(cur_file, prev_ver)
        print(f"✅ hook-rollback 成功: {current_ver} -> {prev_ver}")
        if argv is not None:
            return 0
        sys.exit(0)
    else:
        return None
    return 0
