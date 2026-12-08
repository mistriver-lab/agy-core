"""AGY Gatekeeper CLI commands: fleet."""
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
    p_arm = subparsers.add_parser("arm", help="Arm baseline snapshots and standalone rollback armor for business apps")
    p_arm.add_argument("target", nargs="?", default=None, help="Target app name or path")
    p_arm.add_argument("--all-apps", action="store_true", help="Arm all desktop business apps")
    p_arm.add_argument("--desc", default="物理基线安全快照 (Baseline Armor Arming)", help="Snapshot description")
    p_subagents = subparsers.add_parser("subagents", help="List active subagents and export runtime dynamic registration payload")
    p_subagents.add_argument("target", nargs="?", default="current", help="Target project path or name (default current)")
    p_subagents.add_argument("--domain", default=None, help="Domain type (software, creative, media, data_ai)")
    p_subagents.add_argument("--runtime-json", action="store_true", help="Output runtime define_subagent payloads as JSON")
    p_retro = subparsers.add_parser("retrofit-fleet", help="Retrofit all desktop projects with epistemic gates, snapshots, and armor")
    p_retro.add_argument("--desc", default="全域认知门禁与防爆装甲升级 (Fleet Epistemic Retrofit)", help="Snapshot description")
    p_aexp = subparsers.add_parser("arm-experts", help="Arm project or fleet with expert swarm and harmonize legacy subagents")
    p_aexp.add_argument("target", nargs="?", default="current", help="Target app or current (or --all-apps)")
    p_aexp.add_argument("--all-apps", action="store_true", help="Arm all valid desktop projects with expert councils")
    p_aexp.add_argument("--target", dest="opt_target", default=None, help="Target app name or path")
    p_cfleet = subparsers.add_parser("compact-fleet", help="Batch compact STATE.md and setup JIT specs router across all desktop apps")
    p_cfleet.add_argument("--fleet-dir", default=None, help="Target desktop directory (default: ~/Desktop)")
    p_cfleet.add_argument("--keep", type=int, default=3, help="Number of latest completed milestones to retain per app (default: 3)")
    p_cfleet.add_argument("--dry-run", action="store_true", help="Simulate compaction without writing")
    p_dash = subparsers.add_parser("dashboard", help="Generate self-contained single-file HTML dashboard for desktop fleet")
    p_dash.add_argument("--output", "-o", default=None, help="Output HTML file path (default: dist/agy_fleet_dashboard.html)")
    p_dash.add_argument("--open", action="store_true", help="Automatically open generated dashboard in default web browser")
    p_patrol = subparsers.add_parser("patrol", help="Run full-spectrum fleet health check (Doctor Patrol)")
    p_patrol.add_argument("--fleet-dir", default=None, help="Target desktop directory (default: ~/Desktop)")
    p_patrol.add_argument("--auto-todo", action="store_true", help="Automatically register unresolved crashes to app STATE.md")
    p_patrol.add_argument("--limit-mb", type=int, default=500, help="Snapshot directory warning threshold in MB (default: 500)")
    p_patrol.add_argument("--clean-dlq", action="store_true", help="Clean up stale dead-letter queue artifacts in bus (>24h)")
    p_patrol.add_argument("--json", action="store_true", help="Output raw JSON format report")
    p_faudit = subparsers.add_parser("fleet-audit", help="Read-only audit of desktop apps alignment with AGY facade & extension slots")
    p_faudit.add_argument("--dir", dest="fleet_dir", default=None, help="Target desktop directory (default: ~/Desktop)")
    p_faudit.add_argument("--json", action="store_true", help="Output raw JSON format report")
    p_crashes = subparsers.add_parser("crashes", help="List, resolve, or clear runtime crash telemetry records")
    p_crashes.add_argument("--app", default=None, help="Filter crashes by application name")
    p_crashes.add_argument("--clear", default=None, nargs="?", const="all", help="Clear crashes: specify fingerprint ID or omit to clear all")
    p_crashes.add_argument("--resolve", default=None, help="Mark crash fingerprint as resolved")
    p_crashes.add_argument("--note", default="", help="Resolution note when resolving a crash")
    p_crashes.add_argument("--all", "--include-resolved", dest="include_resolved", action="store_true", help="Include resolved crashes in listing")
    p_stemp = subparsers.add_parser("sync-template", help="Synchronize upstream template changes incrementally across fleet (SPEC-27)")
    p_stemp.add_argument("target", nargs="?", default="current", help="Target project path/name, or 'fleet' for entire desktop fleet (default: current)")
    p_stemp.add_argument("--fleet", action="store_true", help="Sync entire desktop fleet")
    p_stemp.add_argument("--template", default=None, help="Custom template path (default: 反重力标准空白工程模板)")
    p_stemp.add_argument("--dry-run", action="store_true", help="Simulate sync and report impact without applying")
    p_stemp.add_argument("--no-smoke", action="store_true", help="Skip post-sync smoke test verification")
    p_stemp.add_argument("--json", action="store_true", help="Output JSON result")
    p_bloat = subparsers.add_parser("bloat-check", help="Check startup bloat: always_on rules bytes, STATE.md lines, root entries")
    p_bloat.add_argument("target", nargs="?", default=None, help="Project path (default: current workspace)")
    p_bloat.add_argument("--fleet", action="store_true", help="Scan all projects under Desktop")
    p_bloat.add_argument("--json", action="store_true", help="Output JSON result")


def dispatch(action, args, gk, argv=None, parser=None):
    if action == "bloat-check":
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
    elif action == "arm":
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
    elif action == "retrofit-fleet":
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
    elif action == "arm-experts":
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
    elif action == "compact-fleet":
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
    elif action == "dashboard":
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
    elif action == "patrol":
        f_dir = Path(args.fleet_dir).resolve() if args.fleet_dir else None
        report = gk.patrol_fleet(fleet_dir=f_dir, auto_register_todo=args.auto_todo, limit_mb=args.limit_mb)
        if args.json:
            from ..fast_json import dumps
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
                    from ..fleet_patrol import clean_dead_letters
                    cleaned_dlq = clean_dead_letters(max_age_hours=24)
                    print(f"🧹 已安全清理 {cleaned_dlq} 件超时死信工件！")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "fleet-audit":
        from ..fleet_patrol import audit_fleet_alignment
        f_dir = Path(args.fleet_dir).resolve() if getattr(args, "fleet_dir", None) else None
        report = audit_fleet_alignment(fleet_dir=f_dir)
        if getattr(args, "json", False):
            from ..fast_json import dumps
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
    elif action == "crashes":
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
    elif action == "subagents":
        target_path = gk._resolve_target_dir(args.target)
        from ..subagent_manager import SubagentManager
        mgr = SubagentManager(str(target_path))
        active = mgr.list_active_subagents()
        domain = args.domain or mgr.detect_project_domain(target_path)
        runtime_defs = mgr.get_runtime_definitions(domain=domain)

        if args.runtime_json:
            from ..fast_json import dumps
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
    elif action == "sync-template":
        res = gk.sync_template(
            target=args.target,
            fleet=args.fleet,
            template=args.template,
            dry_run=args.dry_run,
            run_smoke=not args.no_smoke
        )
        if args.json:
            from ..fast_json import dumps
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
    else:
        return None
    return 0
