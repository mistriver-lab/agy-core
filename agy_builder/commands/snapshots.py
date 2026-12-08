"""AGY Gatekeeper CLI commands: snapshots."""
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
    p_snap = subparsers.add_parser("snapshot", help="Create physical baseline snapshot for project or AGY substrate")
    p_snap.add_argument("--target", default="current", help="Snapshot target (current, os, config, or app name)")
    p_snap.add_argument("description", nargs="?", default="手动安全快照", help="Snapshot description")
    p_snaps = subparsers.add_parser("snapshots", help="List all history snapshots for target")
    p_snaps.add_argument("--target", default="current", help="Target (current, os, config, or app name)")
    p_roll = subparsers.add_parser("rollback", help="Atomic rollback to specified snapshot ID")
    p_roll.add_argument("snapshot_id", help="Target snapshot ID")
    p_roll.add_argument("--target", default="current", help="Target (current, os, config, or app name)")
    p_prune = subparsers.add_parser("prune-snapshots", help="Prune older snapshots and keep recent N snapshots")
    p_prune.add_argument("--keep", type=int, default=5, help="Number of recent snapshots to keep (default: 5)")
    p_prune.add_argument("--target", default="current", help="Target app or current")
    p_rlist = subparsers.add_parser("rescue-list", help="List all rescued orphaned assets preserved during rollbacks")
    p_rlist.add_argument("--target", default="current", help="Target project (current, os, or project path)")
    p_rrestore = subparsers.add_parser("rescue-restore", help="Restore orphaned asset from rescue box back to project")
    p_rrestore.add_argument("--id", required=True, help="Rescue session ID (e.g. rescue_20261002_235500)")
    p_rrestore.add_argument("--file", default=None, help="Relative path of file to restore (if omitted, restores all)")
    p_rrestore.add_argument("--target", default="current", help="Target project (current, os, or project path)")
    p_arescues = subparsers.add_parser("audit-rescues", help="Fleet-wide audit of orphaned rescue boxes and snapshot disk storage")
    p_arescues.add_argument("--fleet-dir", default=None, help="Fleet directory to audit (default: Desktop)")
    p_arescues.add_argument("--keep", type=int, default=5, help="Snapshot retention threshold (default: 5)")
    p_pfleet = subparsers.add_parser("prune-fleet", help="Batch prune stale historical snapshots across all desktop apps")
    p_pfleet.add_argument("--fleet-dir", default=None, help="Fleet directory to prune (default: Desktop)")
    p_pfleet.add_argument("--keep", type=int, default=5, help="Number of latest snapshots to preserve per app (default: 5)")
    p_pfleet.add_argument("--dry-run", action="store_true", help="Simulate pruning and report reclaimed space without deleting")


def dispatch(action, args, gk, argv=None, parser=None):
    if action == "snapshot":
        print(f"📸 正在为目标 [{args.target}] 创建物理安全快照: '{args.description}' ...")
        res = gk.create_snapshot(target=args.target, description=args.description)
        print("=" * 60)
        print(f"✅ 快照捕获成功！")
        print(f"快照 ID: {res.get('snapshot_id')}")
        print(f"备份文件数: {res.get('files_count')} 个")
        print(f"创建时间: {res.get('created_at')}")
        print("=" * 60)
        sys.exit(0)
    elif action == "snapshots":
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
    elif action == "rollback":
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
    elif action == "prune-snapshots":
        target_path = gk._resolve_target_dir(args.target)
        res = AGYGatekeeper.prune_snapshots(str(target_path), keep=args.keep)
        print("=" * 60)
        print(f"🧹 快照磁盘清理完成: {res['target']}")
        print(f"保留最新快照: {res['kept']} 个 | 释放/删除旧快照: {res['pruned_count']} 个")
        print("=" * 60)
        sys.exit(0)
    elif action == "rescue-list":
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
    elif action == "rescue-restore":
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
    elif action == "audit-rescues":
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
    elif action == "prune-fleet":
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
    else:
        return None
    return 0
