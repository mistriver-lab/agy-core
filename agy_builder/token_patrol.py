"""
AGY-OS 每日零 Token 巡检与计划任务底座 (SPEC: Token Patrol)

职责：
1. 纯确定性 Python 离线扫描近两日（昨日+今日）会话轨迹，零模型额度消耗；
2. 基于跨进程 file_lock 与日期标记 last_run.json 保证每日严格幂等执行一次；
3. 发现高危异常时自动通过 AGY-OS SysCall.SUBMIT_FEEDBACK 投递 os_feedback 工单；
4. 提供当前用户权限免 UAC 的 Windows Task Scheduler 安装/卸载/状态查询。
"""

import argparse
import base64
import importlib.util
import json
import logging
import os
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from agy_builder.file_lock import file_lock

logger = logging.getLogger("token_patrol")

if sys.platform == "win32":
    for _stream in (sys.stdout, sys.stderr):
        if _stream is not None and hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError) as exc:
                logger.debug("跳过控制台 UTF-8 重配置: %s", exc)

TASK_NAME = "AGY-TokenPatrol-Daily"
REPO_ROOT = Path(__file__).resolve().parent.parent
TOKEN_GUARD_SCRIPT = Path.home() / ".gemini" / "config" / "skills" / "token-guard" / "scripts" / "token_guard.py"
PATROL_HOME = Path(
    os.environ.get(
        "AGY_TOKEN_PATROL_HOME",
        str(Path.home() / ".gemini" / "antigravity" / "token_patrol"),
    )
)

# 异常检测阈值常量
CRITICAL_HIGH_STEPS = 200
MAIN_IMAGE_READ_WARN = 8
PROJECT_OVERSIZED_MSG_WARN = 20
LOW_CACHE_HIT_RATIO = 0.88
LOW_CACHE_HIT_MIN_TOKENS = 5_000_000
CACHE_DROP_HIGH_COUNT = 5
CACHE_DROP_MEDIUM_COUNT = 2
MODEL_SWITCH_WARN_COUNT = 5
TREND_SPIKE_MULTIPLIER = 1.5
TREND_HISTORY_WINDOW = 7
TREND_MIN_HISTORY = 3


def load_token_guard(script_path: Optional[Path] = None):
    """动态加载全局 token_guard.py 脚本模块。"""
    target = Path(script_path) if script_path else TOKEN_GUARD_SCRIPT
    if not target.is_file():
        raise FileNotFoundError(f"未找到 token_guard 脚本: {target}")
    spec = importlib.util.spec_from_file_location("agy_token_guard_patrol", str(target))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法构造 token_guard 模块加载器: {target}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_date(today: Optional[Any]) -> date:
    if today is None:
        return datetime.now().date()
    if isinstance(today, datetime):
        return today.date()
    if isinstance(today, date):
        return today
    return date.fromisoformat(str(today).strip())


def collect(tg: Any, today: Optional[Any] = None) -> List[Dict[str, Any]]:
    """仅扫描昨日与今日（基于文件修改日期）的会话轨迹，避免全量扫库耗时。"""
    today_dt = _parse_date(today)
    yesterday_str = (today_dt - timedelta(days=1)).strftime("%Y-%m-%d")
    today_str = today_dt.strftime("%Y-%m-%d")

    raw_records = list(tg.scan_sessions(target_date=yesterday_str)) + list(
        tg.scan_sessions(target_date=today_str)
    )
    deduped: List[Dict[str, Any]] = []
    seen_cids = set()
    for rec in raw_records:
        cid = rec.get("cid")
        if cid:
            if cid in seen_cids:
                continue
            seen_cids.add(cid)
        deduped.append(rec)
    return deduped


def load_history_totals(reports_dir: Path, before_date: str) -> List[int]:
    """读取最近最多 7 份历史日报 JSON 的总消耗基准（仅取早于 before_date 的日期文件）。"""
    if not reports_dir.is_dir():
        return []
    candidates = []
    for p in reports_dir.glob("*.json"):
        stem = p.stem
        if len(stem) == 10 and stem < before_date:
            candidates.append(p)
    candidates.sort(key=lambda p: p.stem, reverse=True)

    totals: List[int] = []
    for p in candidates[:TREND_HISTORY_WINDOW]:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            val = int(data.get("scope_total_tokens", 0))
            if val > 0:
                totals.append(val)
        except Exception:
            continue
    return totals


def detect_anomalies(
    records: List[Dict[str, Any]],
    history_totals: Optional[List[int]] = None,
) -> List[Dict[str, Any]]:
    """按既定规则检测单会话与项目级 Token 浪费/底座缺陷异常。"""
    anomalies: List[Dict[str, Any]] = []
    proj_agg: Dict[str, Dict[str, int]] = {}
    scope_total = 0

    for r in records:
        proj = str(r.get("project") or "未知/通用")
        cid = str(r.get("cid") or "")
        level = str(r.get("level") or "")
        active_steps = int(r.get("active_steps", r.get("steps", 0)) or 0)
        main_imgs = int(r.get("main_image_reads", 0) or 0)
        oversized = int(r.get("oversized_agent_msgs", 0) or 0)
        act_in = int(r.get("actual_input_tokens", 0) or 0)
        act_cache = int(r.get("actual_cache_read_tokens", 0) or 0)
        inj = r.get("injection_waste") or {}

        scope_total += act_in + act_cache

        p_entry = proj_agg.setdefault(
            proj, {"oversized": 0, "act_in": 0, "act_cache": 0}
        )
        p_entry["oversized"] += oversized
        p_entry["act_in"] += act_in
        p_entry["act_cache"] += act_cache

        if level == "CRITICAL":
            sev = "high" if active_steps >= CRITICAL_HIGH_STEPS else "medium"
            anomalies.append({
                "severity": sev,
                "kind": "critical_session",
                "project": proj,
                "cid": cid,
                "detail": f"会话 [{cid[:8]}] 处于 CRITICAL 水位（活跃步数 {active_steps}，估算 {round(int(r.get('total_tokens', 0)) / 1_000_000, 2)}M）",
                "action": "更新 STATE.md 后执行 /compact 或开启新窗口接力",
            })

        if main_imgs >= MAIN_IMAGE_READ_WARN:
            anomalies.append({
                "severity": "medium",
                "kind": "high_image_reads",
                "project": proj,
                "cid": cid,
                "detail": f"会话 [{cid[:8]}] 主线程直读图片达 {main_imgs} 张（阈值 >= {MAIN_IMAGE_READ_WARN}）",
                "action": "改用 Python 脚本或 flash 子代理读图",
            })

        stop_blocks = int((inj.get("stop_block") or {}).get("n", 0) or 0)
        if stop_blocks > 0:
            anomalies.append({
                "severity": "high",
                "kind": "stop_block",
                "project": proj,
                "cid": cid,
                "detail": f"会话 [{cid[:8]}] 触发 Stop 门禁拦截 {stop_blocks} 次（疑似底座门禁缺陷）",
                "action": "排查 Stop 门禁日志与 scripts/post_turn_audit.py",
            })

        cache_drops = int(r.get("cache_drop_events", 0) or 0)
        if cache_drops >= CACHE_DROP_MEDIUM_COUNT:
            fresh_m = round(int(r.get("cache_drop_fresh_tokens", 0) or 0) / 1_000_000, 2)
            sev = "high" if cache_drops >= CACHE_DROP_HIGH_COUNT else "medium"
            anomalies.append({
                "severity": sev,
                "kind": "cache_drop_regression",
                "project": proj,
                "cid": cid,
                "detail": f"会话 [{cid[:8]}] 发生 {cache_drops} 次前缀缓存归零冷读（累计全价重算 {fresh_m}M）",
                "action": "缩小单窗步数至 100~150 步、禁长会话中途切模、关闭 AI Credit Overages",
            })

        m_switches = int(r.get("model_switches", 0) or 0)
        if m_switches >= MODEL_SWITCH_WARN_COUNT:
            anomalies.append({
                "severity": "medium",
                "kind": "frequent_model_switch",
                "project": proj,
                "cid": cid,
                "detail": f"会话 [{cid[:8]}] 中途切换模型 {m_switches} 次（击穿前缀缓存）",
                "action": "同一长会话保持模型锁定，换档位请新开窗口",
            })

    for proj, pv in proj_agg.items():
        if pv["oversized"] >= PROJECT_OVERSIZED_MSG_WARN:
            anomalies.append({
                "severity": "medium",
                "kind": "oversized_agent_msgs",
                "project": proj,
                "cid": "",
                "detail": f"项目 {proj} 子代理/后台超长回传(>600字)累计 {pv['oversized']} 条",
                "action": "约束子代理正文落盘，消息回传 <= 300 汉字",
            })
        denom = pv["act_in"] + pv["act_cache"]
        if denom > LOW_CACHE_HIT_MIN_TOKENS:
            hit_ratio = pv["act_cache"] / denom
            if hit_ratio < LOW_CACHE_HIT_RATIO:
                anomalies.append({
                    "severity": "medium",
                    "kind": "low_cache_hit",
                    "project": proj,
                    "cid": "",
                    "detail": f"项目 {proj} 缓存命中率偏低 {round(hit_ratio * 100, 1)}%（基准基数 {round(denom / 1_000_000, 2)}M）",
                    "action": "控制回合间隔 <60s，避免在长会话中途切换模型",
                })

    hist = [int(x) for x in (history_totals or []) if int(x) > 0]
    if len(hist) >= TREND_MIN_HISTORY:
        med = statistics.median(hist[:TREND_HISTORY_WINDOW])
        if med > 0 and scope_total > TREND_SPIKE_MULTIPLIER * med:
            anomalies.append({
                "severity": "high",
                "kind": "usage_spike",
                "project": "全域",
                "cid": "",
                "detail": (
                    f"近两日实测总消耗 {round(scope_total / 1_000_000, 2)}M 超过"
                    f"历史中位数 {round(med / 1_000_000, 2)}M 的 {TREND_SPIKE_MULTIPLIER} 倍"
                ),
                "action": "重点复核高消耗会话与超长回传来源，及时换窗止血",
            })

    sev_rank = {"high": 0, "medium": 1, "low": 2}
    anomalies.sort(key=lambda a: (sev_rank.get(a.get("severity", "low"), 9), a.get("kind", "")))
    return anomalies


def _summarize_projects(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    projects: Dict[str, Dict[str, Any]] = {}
    for r in records:
        p = str(r.get("project") or "未知/通用")
        pe = projects.setdefault(
            p,
            {
                "convs": 0,
                "actual_in": 0,
                "actual_cache": 0,
                "actual_out": 0,
                "critical": 0,
                "oversized_agent_msgs": 0,
            },
        )
        pe["convs"] += 1
        pe["actual_in"] += int(r.get("actual_input_tokens", 0) or 0)
        pe["actual_cache"] += int(r.get("actual_cache_read_tokens", 0) or 0)
        pe["actual_out"] += int(r.get("actual_output_tokens", 0) or 0)
        pe["oversized_agent_msgs"] += int(r.get("oversized_agent_msgs", 0) or 0)
        if r.get("level") == "CRITICAL":
            pe["critical"] += 1
    return projects


def render_markdown(
    today_str: str,
    records: List[Dict[str, Any]],
    anomalies: List[Dict[str, Any]],
    scope_total: int,
) -> str:
    projects = _summarize_projects(records)
    n_high = sum(1 for a in anomalies if a.get("severity") == "high")
    n_med = sum(1 for a in anomalies if a.get("severity") == "medium")

    lines = [
        f"# Token 日巡检 {today_str}",
        "",
        f"- 扫描窗口: 昨日 + 今日 | 会话数: {len(records)} | 实测总输入(含缓存): {round(scope_total / 1_000_000, 2)}M | 告警: 高危 {n_high} / 中危 {n_med}",
        "",
        "## 各项目实测消耗概览",
        "",
        "| 项目 | 会话 | 新输入 (M) | 缓存读取 (M) | 输出 (k) | 缓存命中率 | CRITICAL |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    if not projects:
        lines.append("| (近两日无活跃会话) | 0 | 0.0 | 0.0 | 0.0 | - | 0 |")
    else:
        for p, pv in sorted(
            projects.items(),
            key=lambda kv: kv[1]["actual_in"] + kv[1]["actual_cache"],
            reverse=True,
        ):
            denom = pv["actual_in"] + pv["actual_cache"]
            hit_str = f"{round(pv['actual_cache'] * 100 / denom, 1)}%" if denom > 0 else "-"
            lines.append(
                f"| {p} | {pv['convs']} | {round(pv['actual_in'] / 1_000_000, 2)} | "
                f"{round(pv['actual_cache'] / 1_000_000, 2)} | {round(pv['actual_out'] / 1000, 1)} | "
                f"{hit_str} | {pv['critical']} |"
            )

    lines.extend(["", "## 异常与治理建议", ""])
    if not anomalies:
        lines.append("- 🟢 未触发高危或中危阈值告警。")
    else:
        for a in anomalies:
            badge = "🚨 [HIGH]" if a.get("severity") == "high" else "🟡 [MEDIUM]"
            lines.append(f"- {badge} `{a.get('project')}`: {a.get('detail')} → 建议: {a.get('action')}")

    lines.extend([
        "",
        "---",
        "数据源: 本机 brain transcript (B级样本)；回放/估算项为上限【C级推断】",
        "",
    ])
    return "\n".join(lines)


def _append_log(log_path: Path, message: str) -> None:
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path, "a", encoding="utf-8") as fp:
            fp.write(f"[{ts}] {message}\n")
    except OSError as exc:
        logger.warning("写入巡检日志失败 (%s): %s", log_path, exc)


def submit_alert(summary: Dict[str, Any]) -> Dict[str, Any]:
    """发现高危异常时自动投递 os_feedback 工单至 AGY-OS 飞地总线。"""
    anomalies = summary.get("anomalies") or []
    highs = [a for a in anomalies if a.get("severity") == "high"]
    if not highs:
        return {"status": "skipped", "reason": "no_high_anomalies"}

    date_str = summary.get("date", "")
    report_path = summary.get("report_md", "")
    bullets = "; ".join(f"{a.get('project')}:{a.get('detail')}" for a in highs[:4])
    detail = f"日报: {report_path} | 高危摘要: {bullets}"[:600]

    try:
        agy_os_root = Path.home() / "Desktop" / "AGY-OS"
        if str(agy_os_root) not in sys.path:
            sys.path.insert(0, str(agy_os_root))
        from agy_os.kernel import AGYKernel, SysCall

        kernel = AGYKernel(root_dir=agy_os_root)
        return kernel.syscall(
            SysCall.SUBMIT_FEEDBACK,
            app_name="token-patrol",
            title=f"[Token日巡检] {date_str} 发现 {len(highs)} 项高危",
            detail=detail,
            feedback_type="bug_report",
        )
    except Exception as e:
        _append_log(PATROL_HOME / "patrol.log", f"submit_alert_error: {e}")
        return {"status": "error", "message": str(e)}


def _read_marker(marker_path: Path) -> Dict[str, Any]:
    if not marker_path.is_file():
        return {}
    try:
        data = json.loads(marker_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_marker(marker_path: Path, payload: Dict[str, Any]) -> None:
    marker_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = marker_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, marker_path)


def run(
    force: bool = False,
    today: Optional[Any] = None,
    tg: Any = None,
    submit: Optional[Callable[[Dict[str, Any]], Any]] = submit_alert,
) -> Dict[str, Any]:
    """执行每日一次幂等巡检，返回包含 status 的结构化结果。"""
    today_dt = _parse_date(today)
    today_str = today_dt.strftime("%Y-%m-%d")

    home = Path(PATROL_HOME)
    reports_dir = home / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    lock_path = home / "run.lock"
    marker_path = home / "last_run.json"
    log_path = home / "patrol.log"

    with file_lock(lock_path, blocking=False, stale_seconds=900.0) as acquired:
        if not acquired:
            _append_log(log_path, f"status=skipped_locked date={today_str}")
            return {"status": "skipped_locked", "date": today_str}

        marker = _read_marker(marker_path)
        if not force and marker.get("date") == today_str and marker.get("status") == "ok":
            _append_log(log_path, f"status=skipped_already_done date={today_str}")
            return {"status": "skipped_already_done", "date": today_str}

        try:
            tg_mod = tg if tg is not None else load_token_guard()
            records = collect(tg_mod, today_dt)
            history_totals = load_history_totals(reports_dir, today_str)
            anomalies = detect_anomalies(records, history_totals)
            scope_total = sum(
                int(r.get("actual_input_tokens", 0) or 0)
                + int(r.get("actual_cache_read_tokens", 0) or 0)
                for r in records
            )

            report_json = reports_dir / f"{today_str}.json"
            report_md = reports_dir / f"{today_str}.md"
            latest_md = home / "LATEST.md"

            json_payload = {
                "date": today_str,
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "session_count": len(records),
                "scope_total_tokens": scope_total,
                "projects": _summarize_projects(records),
                "anomalies": anomalies,
                "records": [
                    {
                        "cid": r.get("cid"),
                        "project": r.get("project"),
                        "level": r.get("level"),
                        "active_steps": r.get("active_steps"),
                        "total_tokens": r.get("total_tokens"),
                        "actual_input_tokens": r.get("actual_input_tokens", 0),
                        "actual_cache_read_tokens": r.get("actual_cache_read_tokens", 0),
                        "actual_output_tokens": r.get("actual_output_tokens", 0),
                        "oversized_agent_msgs": r.get("oversized_agent_msgs", 0),
                    }
                    for r in records
                ],
            }
            md_text = render_markdown(today_str, records, anomalies, scope_total)
            report_json.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")
            report_md.write_text(md_text, encoding="utf-8")
            latest_md.write_text(md_text, encoding="utf-8")

            n_high = sum(1 for a in anomalies if a.get("severity") == "high")
            summary = {
                "status": "ok",
                "date": today_str,
                "session_count": len(records),
                "scope_total_tokens": scope_total,
                "anomalies": anomalies,
                "high_count": n_high,
                "report_md": str(report_md),
                "report_json": str(report_json),
                "latest_md": str(latest_md),
            }
            if n_high > 0 and submit is not None:
                try:
                    summary["alert_result"] = submit(summary)
                except Exception as exc:
                    summary["alert_error"] = str(exc)
                    _append_log(log_path, f"submit_callback_error date={today_str} err={exc}")

            _write_marker(
                marker_path,
                {
                    "date": today_str,
                    "status": "ok",
                    "finished_at": datetime.now().isoformat(timespec="seconds"),
                    "session_count": len(records),
                    "high_count": n_high,
                },
            )
            _append_log(
                log_path,
                f"status=ok date={today_str} sessions={len(records)} anomalies={len(anomalies)} high={n_high}",
            )
            return summary
        except Exception as exc:
            _write_marker(
                marker_path,
                {
                    "date": today_str,
                    "status": "failed",
                    "finished_at": datetime.now().isoformat(timespec="seconds"),
                    "error": str(exc),
                },
            )
            _append_log(log_path, f"status=failed date={today_str} err={exc}")
            return {"status": "failed", "date": today_str, "error": str(exc)}


def _resolve_pythonw() -> str:
    exe = Path(sys.executable)
    candidate = exe.with_name("pythonw.exe")
    if candidate.is_file():
        return str(candidate)
    return str(exe)


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def build_register_script(time_str: str = "09:30") -> str:
    """生成当前用户免 UAC 注册 Windows 计划任务的 PowerShell 脚本。"""
    pythonw_exe = _resolve_pythonw()
    workdir = str(REPO_ROOT)
    desc = "AGY-OS 每日零Token巡检（每日一次幂等，错过开机自动补跑）"
    return "\n".join([
        f"$action = New-ScheduledTaskAction -Execute {_ps_quote(pythonw_exe)} -Argument {_ps_quote('-m agy_builder.token_patrol run')} -WorkingDirectory {_ps_quote(workdir)}",
        f"$t1 = New-ScheduledTaskTrigger -Daily -At {_ps_quote(time_str)}",
        "$t2 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME",
        "$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)",
        f"Register-ScheduledTask -TaskName {_ps_quote(TASK_NAME)} -Action $action -Trigger @($t1, $t2) -Settings $settings -Force -Description {_ps_quote(desc)} | Out-Null",
        f"Write-Output ('REGISTERED:' + {_ps_quote(TASK_NAME)})",
    ])


def _run_powershell(script: str) -> subprocess.CompletedProcess:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="AGY-OS 每日零 Token 巡检调度器")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="执行每日巡检（幂等每日一次）")
    p_run.add_argument("--force", action="store_true", help="强制忽略今日已成功标记重新执行")

    p_inst = sub.add_parser("install", help="安装/更新 Windows 计划任务")
    p_inst.add_argument("--time", default="09:30", help="每日触发时间 HH:MM（默认 09:30）")
    p_inst.add_argument("--print-only", action="store_true", help="仅打印 PowerShell 脚本不执行")

    sub.add_parser("uninstall", help="卸载 Windows 计划任务")
    sub.add_parser("status", help="查看最近运行状态、日报路径与计划任务状态")

    args = parser.parse_args(argv)

    if args.command == "run":
        res = run(force=args.force)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1 if res.get("status") == "failed" else 0

    if args.command == "install":
        script = build_register_script(time_str=args.time)
        if args.print_only:
            print(script)
            return 0
        proc = _run_powershell(script)
        if proc.stdout:
            print(proc.stdout.strip())
        if proc.stderr:
            print(proc.stderr.strip(), file=sys.stderr)
        return proc.returncode

    if args.command == "uninstall":
        proc = _run_powershell(f"Unregister-ScheduledTask -TaskName {_ps_quote(TASK_NAME)} -Confirm:$false")
        if proc.stdout:
            print(proc.stdout.strip())
        if proc.stderr:
            print(proc.stderr.strip(), file=sys.stderr)
        return proc.returncode

    if args.command == "status":
        home = Path(PATROL_HOME)
        marker = _read_marker(home / "last_run.json")
        latest_md = home / "LATEST.md"
        sch_proc = subprocess.run(
            ["schtasks", "/query", "/tn", TASK_NAME, "/fo", "LIST"],
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        print(json.dumps({
            "patrol_home": str(home),
            "last_run": marker,
            "latest_md": str(latest_md),
            "latest_md_exists": latest_md.is_file(),
            "task_query_returncode": sch_proc.returncode,
            "task_query_output": (sch_proc.stdout or sch_proc.stderr).strip(),
        }, ensure_ascii=False, indent=2))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
