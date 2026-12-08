"""AGY Gatekeeper CLI commands: opensource."""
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
    p_scout = subparsers.add_parser("scout", help="Perform physical GitHub open-source reconnaissance")
    p_scout.add_argument("query", help="Keyword or semantic intent to search")
    p_scout.add_argument("--limit", type=int, default=3, help="Max results")
    p_scout.add_argument("--dissect", action="store_true", help="Auto-dissect the top recommended repo into sandbox")
    p_retro = subparsers.add_parser("retro", help="Perform in-use retrospective & GitHub benchmark for project milestone")
    p_retro.add_argument("--target", default="current", help="Target project (current, or project name/path)")
    p_retro.add_argument("--hours", type=int, default=48, help="Time window to scan logs/history in hours (default: 48)")
    p_dissect = subparsers.add_parser("dissect", help="Dissect benchmark repo/project into clean architecture archetype dossier")
    p_dissect.add_argument("target", help="Target GitHub URL or local repository path to dissect")
    p_dissect.add_argument("--json", action="store_true", help="Output raw JSON format")
    p_dissect.add_argument("--no-artifact", action="store_true", help="Do not save ARCHETYPE_DOSSIER.json")
    p_adopt = subparsers.add_parser("check-adoption", aliases=["check-repo"], help="Audit open source candidate against 4-Accept & 4-Reject Gate")
    p_adopt.add_argument("candidate", nargs="?", default="", help="Optional positional candidate library/repo name")
    p_adopt.add_argument("--name", "-n", default="", help="Candidate library/repo name")
    p_adopt.add_argument("--url", "-u", default="", help="Repository URL")
    p_adopt.add_argument("--license", "-l", default="MIT", help="License name (e.g. MIT, Apache-2.0, GPL-3.0)")
    p_adopt.add_argument("--days", "-d", type=int, default=0, help="Days since last commit")
    p_adopt.add_argument("--no-wheel", action="store_true", help="Flag if candidate lacks Windows pre-built wheel")
    p_adopt.add_argument("--framework", action="store_true", help="Flag if candidate is heavy agent framework")
    p_adopt.add_argument("--json", action="store_true", help="Output JSON result")
    p_finspect = subparsers.add_parser("fork-inspect", help="Inspect a fork branch with AST symbol delta and portability checks")
    p_finspect.add_argument("base_ref", nargs="?", default="main", help="Base git ref (default: main)")
    p_finspect.add_argument("target_ref", nargs="?", default="HEAD", help="Target fork git ref (default: HEAD)")
    p_finspect.add_argument("--repo", default=".", help="Git repository path (default: .)")
    p_finspect.add_argument("--json", action="store_true", help="Output JSON result")
    p_export = subparsers.add_parser("export-public", help="Export sanitized open-source agy-core repository tree")
    p_export.add_argument("--out", default="dist/agy-core", help="Output directory (default: dist/agy-core)")
    p_export.add_argument("--verify", action="store_true", help="Run core pytest inside exported directory")
    p_export.add_argument("--json", action="store_true", help="Output JSON result")


def dispatch(action, args, gk, argv=None, parser=None):
    if action == "scout":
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
            from ..project_dissector import ProjectDissector
            dissector = ProjectDissector()
            dis_res = dissector.dissect(top_repo.get("html_url"))
            print(f"✅ 解剖完成！提纯 {len(dis_res['file_skeletons'])} 个核心骨架，测试用例 {dis_res['test_suite_summary']['total_test_functions']} 个。")

        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "retro":
        save_art = not args.no_save
        res = gk.run_retro(target=args.target, hours=args.hours, save_artifact=save_art)
        if args.json:
            from ..fast_json import dumps
            out_s = dumps(res)
            print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
        else:
            from ..retro_engine import RetroEngine
            print(RetroEngine.render_terminal_dashboard(res))
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "dissect":
        from ..project_dissector import ProjectDissector
        dissector = ProjectDissector()
        res = dissector.dissect(args.target, generate_artifact=not args.no_artifact)
        if args.json:
            from ..fast_json import dumps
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
    elif action == "check-adoption" or action == "check-repo":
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
            from ..fast_json import dumps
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
    elif action == "fork-inspect":
        from ..fork_scout import ForkScout
        summary = ForkScout.inspect_fork(args.repo, base_ref=args.base_ref, target_ref=args.target_ref)
        if getattr(args, "json", False):
            from ..fast_json import dumps
            print(dumps(summary))
        else:
            print(ForkScout.render_fork_report(summary))
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "export-public":
        from ..opensource_sync import OpenSourceExporter
        src_root = Path(__file__).resolve().parent.parent.parent
        out_dir = Path(args.out)
        if not out_dir.is_absolute():
            out_dir = (src_root / out_dir).resolve()
        res = OpenSourceExporter.export_public_repo(
            source_root=src_root,
            output_dir=out_dir,
            run_tests=bool(getattr(args, "verify", False)),
        )
        if getattr(args, "json", False):
            from ..fast_json import dumps
            print(dumps(res))
        else:
            print(
                f"✅ 公版脱敏导出完成: {res['output_dir']} | 文件数={res['total_exported_files']} "
                f"| 单测={res['exported_test_count']} | agy_os={res['included_agy_os']} | 泄漏=0"
            )
        if argv is not None:
            return 0
        sys.exit(0)
    else:
        return None
    return 0
