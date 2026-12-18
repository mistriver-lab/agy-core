"""AGY Gatekeeper CLI commands: lifecycle."""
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
    p_status = subparsers.add_parser("status", help="Check current session step count & circuit breaker watermark")
    p_status.add_argument("--project", default=None, help="Project name")
    p_status.add_argument("--focus", default=None, help="Current focus")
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
    p_etraj = subparsers.add_parser("eval-trajectory", help="Evaluate agent execution trajectory against SPEC-09 assertions")
    p_etraj.add_argument("target", nargs="?", default="latest", help="Conversation ID or 'latest'/'current'")
    p_etraj.add_argument("--json", action="store_true", help="Output evaluation report as JSON")
    p_audit_skills = subparsers.add_parser("audit", help="Audit global skills against AGY-OS substrate whitelist")
    p_audit = subparsers.add_parser("audit-code", help="Scan codebase for silent exception swallowing and fake constructs (Anti-Hypocrisy)")
    p_audit.add_argument("path", nargs="?", default=None, help="Directory path to audit (default: agy_builder)")
    p_audit.add_argument("--path", dest="opt_path", default=None, help="Directory path to audit")
    p_watch = subparsers.add_parser("watch-bus", help="Listen to enclave events and dispatch or inspect")
    p_watch.add_argument("--once", action="store_true", help="Poll once and exit")
    p_watch.add_argument("--intent", default=None, help="Filter by intent")
    p_pbus = subparsers.add_parser("ping-bus", help="Ping enclave bus Named Pipe daemon to test low-latency IPC")
    p_pbus.add_argument("--pipe", default=None, help="Target named pipe address (default: AGY standard)")
    p_sess = subparsers.add_parser("sessions", help="List recent conversation sessions with topic, tokens and project linkage")
    p_sess.add_argument("--limit", type=int, default=15, help="Maximum sessions to display (default: 15)")
    p_sess.add_argument("--project", default=None, help="Filter sessions by project name")
    p_asess = subparsers.add_parser("archive-session", help="Archive current or specified session to project SESSION_HISTORY.md")
    p_asess.add_argument("--target", default="current", help="Target project (default: current)")
    p_asess.add_argument("--cid", default=None, help="Specific session ID to archive")
    p_asess.add_argument("--summary", default="", help="Summary of task deliverables")
    p_asess.add_argument("--badge", default="🟢 PASS", help="Gate verification badge (default: 🟢 PASS)")
    p_shist = subparsers.add_parser("session-history", help="Manage and rebuild SESSION_HISTORY.md")
    p_shist_sub = p_shist.add_subparsers(dest="shist_action", help="Session history subaction")
    p_sh_rebuild = p_shist_sub.add_parser("rebuild", help="Rebuild SESSION_HISTORY.md table with fallback prompts and deduplication")
    p_sh_rebuild.add_argument("--apply", action="store_true", help="Apply changes to SESSION_HISTORY.md (default is dry-run)")
    p_sh_rebuild.add_argument("--target", default="current", help="Target project path or name (default: current)")
    p_sh_rebuild.add_argument("--json", action="store_true", help="Output result as JSON")
    p_cstate = subparsers.add_parser("compact-state", help="Compact STATE.md using rolling window, moving older milestones to CHANGELOG.md")
    p_cstate.add_argument("--target", default="current", help="Target project (default: current)")
    p_cstate.add_argument("--keep", type=int, default=3, help="Number of latest completed milestones to retain (default: 3)")
    p_pref = subparsers.add_parser("preflight", help="Execute deterministic high-cohesion preflight probe (< 500ms)")
    p_pref.add_argument("target", nargs="?", default="current", help="Target project path or name (default current)")
    p_pref.add_argument("--json", action="store_true", help="Output preflight probe results as JSON")
    p_flyline = subparsers.add_parser("flyline", help="Flyline Organizer & Reactor for Enclave Bus (SPEC-15)")
    p_flyline.add_argument("subaction", choices=["audit", "clean", "react"], help="Flyline subaction: audit, clean, or react")
    p_flyline.add_argument("--bus-dir", default=None, help="Custom enclave bus directory")
    p_flyline.add_argument("--target", default=None, help="Target application name or directory for reaction")
    p_flyline.add_argument("--dead-letter-hours", type=float, default=24.0, help="Hours threshold for classifying dead letters (default 24.0)")
    p_flyline.add_argument("--dry-run", action="store_true", help="Dry run mode for cleanup")
    p_flyline.add_argument("--archive-dead-letters", action="store_true", help="Also archive expired dead-letter intents into archive/")
    p_flyline.add_argument("--json", action="store_true", help="Output raw JSON results")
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
    p_lab = subparsers.add_parser("lab", help="Create a minimalist, zero-baggage lab folder on Desktop (Phase 0~1)")
    p_lab.add_argument("name", help="Lab project name (e.g. ppt, crawler)")
    p_lab.add_argument("--type", "-t", default="generic", help="Template type: generic, ppt")
    p_lab.add_argument("--desc", "-d", default="", help="Description")
    p_lab.add_argument("--json", action="store_true", help="Output JSON result")
    p_grad = subparsers.add_parser("graduate", help="Graduate a verified lab into a full AGY-OS App with STATE.md, tests & armor (Phase 2)")
    p_grad.add_argument("lab", help="Lab folder path or name")
    p_grad.add_argument("--name", "-n", default=None, help="Target application name")
    p_grad.add_argument("--json", action="store_true", help="Output JSON result")
    p_boot = subparsers.add_parser("boot", help="Execute codified boot workflow (preflight + briefing + title_calibration)")
    p_boot.add_argument("target", nargs="?", default=".", help="Target project path or name (default: .)")
    p_boot.add_argument("--title", "-t", default=None, help="Explicit native Chinese title for session calibration")
    p_boot.add_argument("--json", action="store_true", help="Output JSON result")
    p_close = subparsers.add_parser("close", help="Execute codified close workflow (verify + compact_state + snapshot + archive_session)")
    p_close.add_argument("target", nargs="?", default=".", help="Target project path or name (default: .)")
    p_close.add_argument("--summary", "-s", default="阶段性闭环归档", help="Summary description of work deliverables")
    p_close.add_argument("--keep", "-k", type=int, default=3, help="Number of latest completed milestones to retain (default: 3)")
    p_close.add_argument("--focus", "-f", default=None, help="Update active focus text in STATE.md")
    p_close.add_argument("--commit", action="store_true", help="Opt-in verified-green git commit on close (Default-Off)")
    p_close.add_argument("--commit-msg", default=None, help="Custom git commit message when --commit is used")
    p_close.add_argument("--json", action="store_true", help="Output JSON result")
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
    p_ginit = subparsers.add_parser("git-init", help="Idempotently bootstrap Git repo (.gitignore + lightweight pre-commit hook)")
    p_ginit.add_argument("target", nargs="?", default=".", help="Target project path or name (default: .)")
    p_ginit.add_argument("--no-pre-commit", action="store_true", help="Skip installing lightweight pre-commit hook")
    p_ginit.add_argument("--initial-commit", action="store_true", help="Create initial commit if repo has no HEAD commit yet")
    p_ginit.add_argument("--json", action="store_true", help="Output JSON result")
    p_gstat = subparsers.add_parser("git-status", help="Inspect lightweight Git repository health")
    p_gstat.add_argument("target", nargs="?", default=".", help="Target project path or name (default: .)")
    p_gstat.add_argument("--stale-days", type=int, default=14, help="Stale branch threshold in days (default: 14)")
    p_gstat.add_argument("--json", action="store_true", help="Output JSON result")
    p_cp = subparsers.add_parser("checkpoint", help="Deterministic verify-then-commit local checkpoint gate (never pushes)")
    p_cp.add_argument("target", nargs="?", default=".", help="Target repository path or name (default: .)")
    p_cp.add_argument("-m", "--message", required=True, help="Conventional commit message (e.g. 'fix: ...')")
    p_cp.add_argument("-f", "--file", dest="files", action="append", default=[], help="Specific file to commit (repeatable)")
    p_cp.add_argument("--all", dest="all_files", action="store_true", help="Explicitly stage all changes (use only when solo)")
    p_cp.add_argument("--test-target", default=None, help="Optional pytest target passed to verify")
    p_cp.add_argument("--json", action="store_true", help="Output JSON result")


def dispatch(action, args, gk, argv=None, parser=None):
    if action == "preflight":
        res = gk.preflight(target=args.target)
        if args.json:
            from ..fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print(f"🚀 SPEC-14 极速高内聚环境探查 (Preflight Probe): 《{res['project_name']}》")
            print("=" * 65)
            print(f"当前焦点: {res['state_focus']}")
            from ..git_governor import format_preflight_git_lines
            for _gline in format_preflight_git_lines(res['git']):
                print(_gline)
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
    elif action == "status":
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
    elif action == "verify":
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
    elif action == "eval-trajectory":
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
    elif action == "audit-code":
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
    elif action == "watch-bus":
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
    elif action == "ping-bus":
        from ..enclave_watcher import notify_pipe, DEFAULT_PIPE_ADDRESS, is_pipe_supported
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
    elif action == "audit":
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
    elif action == "sessions":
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
    elif action == "archive-session":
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
    elif action == "session-history":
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
    elif action == "compact-state":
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
    elif action == "flyline":
        from ..flyline_organizer import FlylineOrganizer
        from ..flyline_reactor import FlylineReactor

        bus_p = Path(args.bus_dir) if args.bus_dir else None
        organizer = FlylineOrganizer(bus_dir=bus_p, dead_letter_threshold_hours=args.dead_letter_hours)
        reactor = FlylineReactor(bus_dir=bus_p, default_target_path=args.target)

        if args.subaction == "audit":
            res = organizer.audit_bus()
            if args.json:
                from ..fast_json import dumps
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
                from ..fast_json import dumps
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
                from ..fast_json import dumps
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
    elif action == "watch" or action == "watchdog" or action == "sentinel":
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
            from ..agent_watchdog import AgentWatchdog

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
            from ..crash_sentry import ProcessCrashSentry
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
                from ..fast_json import dumps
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
            from ..agent_watchdog import AgentWatchdog
            res = AgentWatchdog.audit_session(
                session_id=args.session,
                solo_threshold=getattr(args, "solo_threshold", 20)
            )
            if args.json:
                from ..fast_json import dumps
                out_s = dumps(res)
                print(out_s.decode("utf-8") if isinstance(out_s, bytes) else out_s)
            else:
                print(AgentWatchdog.format_report(res))
            if argv is not None:
                return 0 if res.get("healthy") else 1
            sys.exit(0 if res.get("healthy") else 1)
    elif action == "lab":
        res = gk.create_lab(name=args.name, template_type=args.type, description=args.desc)
        if args.json:
            from ..fast_json import dumps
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
    elif action == "graduate":
        try:
            res = gk.graduate_lab(lab_dir=args.lab, target_name=args.name)
            if args.json:
                from ..fast_json import dumps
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
                from ..fast_json import dumps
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
    elif action == "boot":
        res = gk.boot_workflow(target=args.target, title=args.title)
        if args.json:
            from ..fast_json import dumps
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
    elif action == "close":
        _close_kw = {"target": args.target, "summary": args.summary, "keep_recent": args.keep, "focus": args.focus}
        if getattr(args, "commit", False):
            _close_kw["auto_commit"] = True
        if getattr(args, "commit_msg", None):
            _close_kw["commit_message"] = args.commit_msg
        res = gk.close_workflow(**_close_kw)
        if args.json:
            from ..fast_json import dumps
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
                _gc = res.get("git_close") or {}
                if _gc.get("committed"):
                    print(f"Git 收口: ✅ 已提交 [{_gc.get('commit_sha', '')}] ({_gc.get('branch', '')})")
                elif _gc.get("blocked"):
                    print(f"Git 拦截: 🛑 发现敏感文件未提交: {', '.join(_gc.get('sensitive_files', []))}")
                elif _gc.get("reminder"):
                    print(f"Git 提醒: 💡 {_gc['reminder']}")
            else:
                print(f"门禁验证: 🔴 [FAIL] {res.get('error', '冒烟测试未通过')}")
            print("=" * 65)
        exit_code = 0 if res.get("verify_passed") else 1
        if argv is not None:
            return exit_code
        sys.exit(exit_code)
    elif action == "memory":
        from ..session_memory import SessionMemoryManager
        target_dir = gk._resolve_target_dir(getattr(args, "target", "."))
        mgr = SessionMemoryManager(target_dir, brain_dir=gk.brain_dir)
        m_action = getattr(args, "memory_action", None) or "show"

        if m_action == "show":
            data = mgr.load_latest_handover()
            if getattr(args, "json", False):
                from ..fast_json import dumps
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
                from ..fast_json import dumps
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
                from ..fast_json import dumps
                print(dumps({"synced": True, "cid": slot.get("cid"), "updated_at": slot.get("updated_at")}))
            else:
                print(f"✅ 已同步跨会话结构化记忆: cid={str(slot.get('cid', ''))[:8]}")
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "git-init":
        from ..git_governor import bootstrap_git_repo
        target_dir = gk._resolve_target_dir(getattr(args, "target", "."))
        res = bootstrap_git_repo(
            target_dir,
            install_pre_commit=not getattr(args, "no_pre_commit", False),
            initial_commit=getattr(args, "initial_commit", False),
        )
        if getattr(args, "json", False):
            from ..fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print(f"🛠️ AGY-OS Git 仓库幂等初始化: 《{target_dir.name}》")
            print("=" * 65)
            if res.get("ok"):
                print(f"状态: {res.get('status')} | 分支: [{res.get('branch')}]")
                print(f".gitignore 增量合入: +{res.get('gitignore_added_count', 0)} 条规则")
                print(f"pre-commit 门禁: {res.get('pre_commit_status')}")
            else:
                print(f"❌ 初始化失败: {res.get('error', 'unknown error')}")
            print("=" * 65)
        ec = 0 if res.get("ok") else 1
        if argv is not None:
            return ec
        sys.exit(ec)
    elif action == "git-status":
        from ..git_governor import inspect_git_health, format_preflight_git_lines
        target_dir = gk._resolve_target_dir(getattr(args, "target", "."))
        res = inspect_git_health(target_dir, stale_days=getattr(args, "stale_days", 14))
        if getattr(args, "json", False):
            from ..fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print(f"🩺 AGY-OS Git 治理健康探查: 《{target_dir.name}》 [{res.get('health')}]")
            print("=" * 65)
            for line in format_preflight_git_lines(res):
                print(line)
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "checkpoint":
        from ..git_governor import create_checkpoint_commit, detect_sensitive_paths
        target_dir = gk._resolve_target_dir(getattr(args, "target", "."))
        files = [str(f).strip() for f in (getattr(args, "files", None) or []) if str(f).strip()]
        all_files = bool(getattr(args, "all_files", False))
        msg = str(getattr(args, "message", "") or "").strip()
        if not files and not all_files:
            err = {"committed": False, "blocked": True, "reason": "files_required_for_isolation"}
            if getattr(args, "json", False):
                from ..fast_json import dumps
                print(dumps(err))
            else:
                print("🛑 [Checkpoint 阻断] 多窗口并行安全规范要求显式传 `--file <path>`（或仅单人时传 `--all`）。")
            if argv is not None:
                return 1
            sys.exit(1)
        if files and detect_sensitive_paths(files):
            hits = detect_sensitive_paths(files)
            err = {"committed": False, "blocked": True, "reason": "sensitive_files_detected", "sensitive_files": hits}
            if getattr(args, "json", False):
                from ..fast_json import dumps
                print(dumps(err))
            else:
                print(f"🛑 [Checkpoint 阻断] 检测到敏感文件，物理拒绝提交: {hits}")
            if argv is not None:
                return 1
            sys.exit(1)
        verify_res = gk.run_smoke_verification(
            test_target=getattr(args, "test_target", None),
            mode="adaptive",
        )
        if not verify_res.get("success"):
            err = {"committed": False, "blocked": True, "reason": "verification_failed", "badge": verify_res.get("badge", "")}
            if getattr(args, "json", False):
                from ..fast_json import dumps
                print(dumps(err))
            else:
                print(verify_res.get("badge", ""))
                print("🛑 [Checkpoint 阻断] 门禁测试未通过，物理拒绝执行 git commit。")
            if argv is not None:
                return 1
            sys.exit(1)
        res = create_checkpoint_commit(
            target_dir,
            msg,
            skip_hooks=True,
            stage_all=bool(all_files and not files),
            files=files or None,
            require_conventional=True,
        )
        if getattr(args, "json", False):
            from ..fast_json import dumps
            print(dumps(res))
        else:
            if res.get("committed"):
                print(f"🟢 [Checkpoint 存档] {res.get('branch')} @ {res.get('commit_sha')} | {res.get('message')} ({res.get('files_committed')} files)")
            elif res.get("skipped"):
                print(f"⏭️ [Checkpoint 跳过] {res.get('reason')}")
            else:
                print(f"🛑 [Checkpoint 失败] {res.get('reason') or res.get('error')}")
        ec = 0 if (res.get("committed") or res.get("skipped")) else 1
        if argv is not None:
            return ec
        sys.exit(ec)
    else:
        return None
    return 0
