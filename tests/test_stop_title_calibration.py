"""TDD regression tests: Stop hooks must auto-calibrate English titles to Chinese."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from agy_builder.global_hook_engine import handle_stop_memory_sync


_TEST_CID = "11111111-2222-3333-4444-555555555555"


def _seed_english_session(home: Path, cid: str = _TEST_CID, prompt: str = "帮我把思考模型推荐换成Helium"):
    ann_dir = home / ".gemini" / "antigravity" / "annotations"
    ann_dir.mkdir(parents=True, exist_ok=True)
    pbtxt = ann_dir / f"{cid}.pbtxt"
    pbtxt.write_text('title:"Thinking Model Recommendations Update" last_user_view_time:{seconds:100 nanos:0}\n', encoding="utf-8")

    logs_dir = home / ".gemini" / "antigravity" / "brain" / cid / ".system_generated" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    transcript = logs_dir / "transcript.jsonl"
    transcript.write_text(
        json.dumps({"type": "USER_INPUT", "content": f"<USER_REQUEST>\n{prompt}\n</USER_REQUEST>"}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    return pbtxt, transcript


def test_global_stop_calibrates_english_title_to_chinese(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    pbtxt, transcript = _seed_english_session(home)

    res = handle_stop_memory_sync(
        {
            "terminationReason": "NO_TOOL_CALL",
            "conversationId": _TEST_CID,
            "workspacePaths": [str(ws)],
            "transcriptPath": str(transcript),
        },
        brain_dir=home / ".gemini" / "antigravity" / "brain",
        checkpoints_dir=tmp_path / "checkpoints",
    )
    assert res == {"decision": "allow"}
    content = pbtxt.read_text(encoding="utf-8")
    assert "Thinking Model Recommendations Update" not in content
    assert "思考模型" in content


def test_global_stop_preserves_existing_chinese_title(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    pbtxt, transcript = _seed_english_session(home)
    pbtxt.write_text('title:"已有的中文标题" last_user_view_time:{seconds:100 nanos:0}\n', encoding="utf-8")

    res = handle_stop_memory_sync(
        {
            "terminationReason": "NO_TOOL_CALL",
            "conversationId": _TEST_CID,
            "workspacePaths": [str(ws)],
            "transcriptPath": str(transcript),
        },
        brain_dir=home / ".gemini" / "antigravity" / "brain",
        checkpoints_dir=tmp_path / "checkpoints",
    )
    assert res == {"decision": "allow"}
    assert 'title:"已有的中文标题"' in pbtxt.read_text(encoding="utf-8")


def test_global_stop_skips_title_calibration_for_subagent(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AGY_SUBAGENT_ACTIVE", "1")
    pbtxt, transcript = _seed_english_session(home)

    res = handle_stop_memory_sync(
        {
            "terminationReason": "NO_TOOL_CALL",
            "conversationId": _TEST_CID,
            "workspacePaths": [str(ws)],
            "transcriptPath": str(transcript),
        },
        brain_dir=home / ".gemini" / "antigravity" / "brain",
        checkpoints_dir=tmp_path / "checkpoints",
    )
    assert res == {"decision": "allow"}
    assert "Thinking Model Recommendations Update" in pbtxt.read_text(encoding="utf-8")


def test_post_turn_audit_calibrates_title_on_early_return(tmp_path: Path):
    home = tmp_path / "home"
    pbtxt, transcript = _seed_english_session(home)
    script = Path(__file__).resolve().parent.parent / "scripts" / "post_turn_audit.py"
    env = os.environ.copy()
    env["USERPROFILE"] = str(home)
    env["HOME"] = str(home)
    payload = {
        "terminationReason": "NO_TOOL_CALL",
        "conversationId": _TEST_CID,
        "transcriptPath": str(transcript),
    }
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout.strip())["decision"] == "allow"
    content = pbtxt.read_text(encoding="utf-8")
    assert "Thinking Model Recommendations Update" not in content
    assert "思考模型" in content
