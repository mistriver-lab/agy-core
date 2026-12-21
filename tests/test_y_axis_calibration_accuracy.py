"""Y 轴双速选模校准引擎精度与边界回归单测。"""
from __future__ import annotations

import json
from pathlib import Path

from agy_builder.model_calibration_gate import (
    ModelSwitchGate,
    build_model_switch_pre_invocation,
    parse_current_model,
    sync_calibration_registry_to_global,
)
from agy_builder.model_orchestrator import ModelOrchestrator


def _empty_registry(tmp_path: Path) -> Path:
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"schema_version": "1.0.0", "entries": []}), encoding="utf-8")
    return reg


def test_heavy_refactor_with_trailing_test_not_downgraded_to_l1(tmp_path: Path):
    gate = ModelSwitchGate(registry_path=_empty_registry(tmp_path))
    dec = gate.evaluate(
        "重构光流插帧 fallback 逻辑并排查缓冲池死锁，改完跑下测试并更新 STATE.md",
        current_model="Gemini 4 Hydrogen (Low)",
    )
    assert dec.recommended_tier == "L3"
    assert dec.decision == "stop_upgrade"
    assert dec.should_stop is True


def test_english_debug_and_code_files_recognized():
    orch = ModelOrchestrator()
    adv = orch.advise_task_tier(
        "Fix the race condition in MetalVideoEnhancer.swift and VTOpticalFlowEngine.swift"
    )
    assert adv["tier"] == "L3"
    assert adv["thinking_level"] == "extra"
    assert adv["physical_features"]["code_count"] >= 2


def test_concept_qa_not_overestimated_by_l3_keywords():
    orch = ModelOrchestrator()
    adv = orch.advise_task_tier("解释一下什么是并发死锁和状态机，举个简单例子")
    assert adv["tier"] == "L1"
    assert adv["thinking_level"] == "low"


def test_arch_design_with_diagram_stays_l3():
    orch = ModelOrchestrator()
    adv = orch.advise_task_tier("做系统架构设计并画一张架构图")
    assert adv["tier"] == "L3"


def test_parse_current_model_boundaries_and_flash_pro():
    p_slow = parse_current_model("Gemini 4 Neon (Workflow)")
    assert p_slow.thinking_level == "medium"
    p_flash = parse_current_model("Gemini 4 Flash (Pro Plan)")
    assert p_flash.family == "helium_or_flash"
    assert p_flash.rank == 2
    p_helium = parse_current_model("Gemini Helium (Medium)")
    assert p_helium.is_known is True
    assert p_helium.family == "helium_or_flash"
    assert p_helium.thinking_level == "medium"
    assert p_helium.rank == 2


def test_same_rank_thinking_gap_triggers_advisory(tmp_path: Path):
    gate = ModelSwitchGate(registry_path=_empty_registry(tmp_path))
    dec = gate.evaluate(
        "排查跨线程并发死锁与竞态条件根因",
        current_model="Gemini 4 Neon (Medium)",
    )
    assert dec.recommended_tier == "L3"
    assert dec.recommended_thinking_level == "extra"
    assert dec.decision == "advisory"
    assert "思考档" in dec.stop_message


def test_established_session_suppresses_closing_downgrade_but_keeps_upgrade(tmp_path: Path):
    reg = _empty_registry(tmp_path)
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text('{"source": "MODEL", "text": "done"}\n', encoding="utf-8")

    closing_res = build_model_switch_pre_invocation(
        {
            "invocationNum": 1,
            "lastUserInput": "看下日志，跑下测试",
            "modelName": "Gemini 4 Neon (High)",
            "transcriptPath": str(transcript),
        },
        registry_path=reg,
    )
    assert closing_res == {}

    upgrade_res = build_model_switch_pre_invocation(
        {
            "invocationNum": 1,
            "lastUserInput": "帮我深度审查这套网关的架构设计",
            "modelName": "Gemini 4 Hydrogen (Medium)",
            "transcriptPath": str(transcript),
        },
        registry_path=reg,
    )
    assert "injectSteps" in upgrade_res


def test_sync_registry_keeps_same_day_empirical_entry(tmp_path: Path):
    seed = tmp_path / "seed.json"
    glob = tmp_path / "global.json"
    seed.write_text(
        json.dumps({
            "entries": [{
                "task_id": "t1", "tier": "L1", "updated_at": "2026-12-18",
                "source_level": "A_official", "keywords": ["abc"],
            }]
        }),
        encoding="utf-8",
    )
    glob.write_text(
        json.dumps({
            "entries": [{
                "task_id": "t1", "tier": "L3", "updated_at": "2026-12-18",
                "source_level": "A_personal_empirical", "keywords": ["abc"],
            }]
        }),
        encoding="utf-8",
    )
    sync_calibration_registry_to_global(seed_path=seed, global_path=glob)
    merged = json.loads(glob.read_text(encoding="utf-8"))["entries"][0]
    assert merged["tier"] == "L3"
