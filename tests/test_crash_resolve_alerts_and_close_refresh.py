"""Tests for crash resolve/reopen tracking, preflight/SessionStart health alerts, and close_workflow active-time refresh."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agy_builder.gatekeeper as gatekeeper_mod
from agy_builder.flyline_organizer import collect_health_alerts, scan_stagnant_intents
from agy_builder.gatekeeper import AGYGatekeeper
from agy_builder.global_hook_engine import handle_session_start
from agy_builder.state_manager import StateManager
from agy_builder.telemetry_sentry import CrashTelemetrySentry


def _trigger_crash(app_name: str = "DemoApp", msg: str = "boom") -> str:
    try:
        raise OSError(22, msg)
    except OSError:
        t, v, tb = sys.exc_info()
        p = CrashTelemetrySentry.capture_exception(t, v, tb, app_name=app_name)
    return json.loads(p.read_text(encoding="utf-8"))["fingerprint"]


def test_crash_resolve_and_reopened_lifecycle(tmp_path, monkeypatch, capsys):
    telemetry_dir = tmp_path / "telemetry"
    telemetry_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("agy_builder.telemetry_sentry.get_telemetry_dir", lambda: telemetry_dir)

    fp = _trigger_crash("配网基建智能核验系统", "Invalid argument")
    assert len(CrashTelemetrySentry.list_crashes(unresolved_only=True)) == 1

    # Prefix resolve works and sets resolved metadata
    resolved = CrashTelemetrySentry.resolve_crash(fp[:6], note="V2 stdio 加固已同步")
    assert resolved is not None
    assert resolved["resolved"] is True
    assert resolved["resolution_note"] == "V2 stdio 加固已同步"
    assert resolved["resolved_at"]
    assert CrashTelemetrySentry.list_crashes(unresolved_only=True) == []
    assert len(CrashTelemetrySentry.list_crashes(unresolved_only=False)) == 1

    # Missing fingerprint returns None
    assert CrashTelemetrySentry.resolve_crash("nonexistent_fp") is None

    # Re-capturing same fingerprint marks reopened=True and increments reopened_count
    fp2 = _trigger_crash("配网基建智能核验系统", "Invalid argument")
    assert fp2 == fp
    active = CrashTelemetrySentry.list_crashes(unresolved_only=True)
    assert len(active) == 1
    assert active[0]["resolved"] is False
    assert active[0]["reopened"] is True
    assert active[0]["reopened_count"] == 1
    assert active[0]["occurrences"] == 2
    assert active[0]["last_reopened_at"]

    # CLI listing shows reopened tag and CLI --resolve resolves again
    ret_list = gatekeeper_mod.main(["crashes", "--all"])
    assert ret_list == 0
    out_list = capsys.readouterr().out
    assert "复发 x1" in out_list

    ret_res = gatekeeper_mod.main(["crashes", "--resolve", fp, "--note", "二次闭环"])
    assert ret_res == 0
    out_res = capsys.readouterr().out
    assert "已将崩溃指纹" in out_res
    assert CrashTelemetrySentry.list_crashes(unresolved_only=True) == []


def test_scan_stagnant_intents_filters_test_residues_and_fresh_files(tmp_path):
    bus_dir = tmp_path / "bus"
    intents_dir = bus_dir / "intents"
    cache_dir = bus_dir / "cache" / "doc_slices" / "slice_test_1"
    intents_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    now = time.time()
    old_ts = now - 80 * 3600
    fresh_ts = now - 10 * 3600

    # 1. Real stagnant >72h intent inside bus/intents
    real_intent = intents_dir / "intent_real_stale.json"
    real_intent.write_text(
        json.dumps(
            {
                "intent_id": "intent_real_stale",
                "sender_app": "配网基建智能核验系统",
                "target_app": "办公文档工坊",
                "contract": "generic.artifact",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    os.utime(real_intent, (old_ts, old_ts))

    # 2. Fresh <72h intent
    fresh_intent = intents_dir / "intent_fresh.json"
    fresh_intent.write_text(
        json.dumps({"intent": "FRESH_TASK", "sender_app": "A", "target_app": "B"}),
        encoding="utf-8",
    )
    os.utime(fresh_intent, (fresh_ts, fresh_ts))

    # 3. Handover / ACK / Crash files should be ignored even if >72h
    for name, content in [
        ("intent_handover_latest.json", {"intent": "HANDOVER"}),
        ("ack_123_sample.json", {"intent": "ACK_SAMPLE"}),
        ("crash_abc123.json", {"intent": "SHOULD_IGNORE"}),
    ]:
        p = intents_dir / name
        p.write_text(json.dumps(content), encoding="utf-8")
        os.utime(p, (old_ts, old_ts))

    # 4. Test residues (app_doc_slice_ready, sender=test_writer, manifest pointing to Temp/test_slice_)
    res1 = bus_dir / "1793_app_doc_slice_ready.json"
    res1.write_text(json.dumps({"intent": "doc.slice_ready", "caller": "app"}), encoding="utf-8")
    os.utime(res1, (old_ts, old_ts))

    res2 = intents_dir / "intent_old_writer.json"
    res2.write_text(json.dumps({"contract": "doc.slice_ready", "sender_app": "test_writer"}), encoding="utf-8")
    os.utime(res2, (old_ts, old_ts))

    manifest = cache_dir / "manifest.json"
    manifest.write_text(
        json.dumps({"file_path": r"C:\Temp\test_slice_xyz\honglou.txt"}),
        encoding="utf-8",
    )
    res3 = intents_dir / "intent_manifest_test.json"
    res3.write_text(
        json.dumps(
            {
                "contract": "doc.slice_ready",
                "sender_app": "手打写作台",
                "payload": {"manifest_path": str(manifest)},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    os.utime(res3, (old_ts, old_ts))

    stagnant = scan_stagnant_intents(bus_dir=bus_dir, threshold_hours=72.0)
    assert len(stagnant) == 1
    assert stagnant[0]["filename"] == "intent_real_stale.json"
    assert stagnant[0]["sender"] == "配网基建智能核验系统"
    assert stagnant[0]["target"] == "办公文档工坊"
    assert stagnant[0]["age_hours"] >= 79.0


def test_preflight_and_session_start_surface_health_alerts(tmp_path, monkeypatch, capsys):
    ws = tmp_path / "办公文档工坊"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "STATE.md").write_text(
        "# STATE.md\n"
        "## 🎯 当前核心推进焦点 (Active Focus)\n"
        "`日常排版联调`\n",
        encoding="utf-8",
    )

    bus_dir = tmp_path / "bus"
    telemetry_dir = bus_dir / "telemetry"
    intents_dir = bus_dir / "intents"
    telemetry_dir.mkdir(parents=True, exist_ok=True)
    intents_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr("agy_builder.telemetry_sentry.get_telemetry_dir", lambda: telemetry_dir)
    monkeypatch.setattr("agy_builder.flyline_organizer.SubstratePaths.bus_dir", property(lambda self: bus_dir))

    _trigger_crash("办公文档工坊", "broken pipe")
    stale_file = intents_dir / "intent_stale_doc.json"
    stale_file.write_text(
        json.dumps(
            {
                "contract": "generic.artifact",
                "sender_app": "配网基建智能核验系统",
                "target_app": "办公文档工坊",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    old_ts = time.time() - 96 * 3600
    os.utime(stale_file, (old_ts, old_ts))

    alerts = collect_health_alerts(project_name=ws.name, bus_dir=bus_dir, stale_intent_hours=72.0)
    assert alerts["unresolved_crashes_count"] == 1
    assert alerts["app_crashes_count"] == 1
    assert alerts["stagnant_intents_72h_count"] == 1

    # Preflight API + CLI output
    gk = AGYGatekeeper(workspace_dir=str(ws), brain_dir=str(tmp_path / "brain"))
    pf = gk.preflight(target=str(ws))
    assert pf["health_alerts"]["unresolved_crashes_count"] == 1
    assert pf["health_alerts"]["stagnant_intents_72h_count"] == 1

    ret_pf = gatekeeper_mod.main(["preflight", str(ws)])
    assert ret_pf == 0
    out_pf = capsys.readouterr().out
    assert "故障告警" in out_pf
    assert "飞地积压" in out_pf

    # SessionStart hook briefing
    sess_res = handle_session_start({"workspacePaths": [str(ws)]})
    sys_msg = sess_res["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert len(sys_msg) <= 2400
    assert "未决崩溃告警" in sys_msg
    assert "飞地72h积压告警" in sys_msg

    # Fault tolerance: alert collector raising must never break SessionStart
    with patch("agy_builder.flyline_organizer.collect_health_alerts", side_effect=RuntimeError("boom")):
        sess_res_fallback = handle_session_start({"workspacePaths": [str(ws)]})
    assert "injectSteps" in sess_res_fallback


def test_close_workflow_refreshes_last_active_and_preserves_line_endings(tmp_path):
    for label, nl in [("crlf", "\r\n"), ("lf", "\n")]:
        proj = tmp_path / f"proj_{label}"
        (proj / "tests").mkdir(parents=True, exist_ok=True)
        (proj / "tests" / "test_smoke.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

        state_file = proj / "STATE.md"
        old_time = "2020-01-01 00:00:00"
        content = nl.join(
            [
                "# 🧭 项目状态与会话交接中枢 (STATE.md)",
                "## 📌 项目基本元数据",
                f"- **工程名称**：`{proj.name}` | **当前阶段**：`开发中`",
                f"- **最后活跃时间**：`{old_time}` | **最近安全快照**：`基线 abc`",
                "",
                "## 🎯 当前核心推进焦点 (Active Focus)",
                "`验证活跃时间刷新`",
                "",
                "## 📋 任务推进与交付看板",
                "### ✅ 已达成里程碑",
                "- [x] 里程碑 1",
                "- [x] 里程碑 2",
                "",
                "## 🧪 最近一次自动化门禁状态",
                f"- **校验时间**：`{old_time}`",
                "",
            ]
        )
        state_file.write_bytes(content.encode("utf-8"))

        gk = AGYGatekeeper(workspace_dir=str(proj), brain_dir=str(tmp_path / "brain"))
        res = gk.close_workflow(target=str(proj), summary="测试刷新活跃时间", keep_recent=2)
        assert res["verify_passed"] is True
        assert res["last_active_refreshed"] is True

        raw_bytes = state_file.read_bytes()
        if nl == "\r\n":
            assert b"\r\n" in raw_bytes
            assert b"\n" not in raw_bytes.replace(b"\r\n", b"")
        else:
            assert b"\r" not in raw_bytes

        updated = raw_bytes.decode("utf-8")
        assert old_time not in updated
        assert "基线 abc" in updated

    assert StateManager.refresh_last_active(tmp_path / "missing" / "STATE.md") is False
