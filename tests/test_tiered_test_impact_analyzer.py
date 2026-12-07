"""
Tests for Tiered Test Impact Analyzer (智能分层测试影响面分析器测试)
验证自适应门禁与受影响测试智能发现算法
"""
import sys
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.test_impact_analyzer import TestImpactAnalyzer


def test_rule_change_impacts_epistemic_gate():
    """验证修改 GEMINI.md 规则文件时，必须精准波及 test_epistemic_sourcing_gate.py"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)
    changed = [".agents/rules/GEMINI.md"]
    impacted = analyzer.analyze_impacted_tests(changed)
    impacted_names = [p.name for p in impacted]

    assert "test_epistemic_sourcing_gate.py" in impacted_names
    assert "test_anti_hypocrisy_linter.py" in impacted_names


def test_core_gatekeeper_change_impact():
    """验证修改 gatekeeper.py 时，波及 gatekeeper 相关测试"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)
    changed = ["agy_builder/gatekeeper.py"]
    impacted = analyzer.analyze_impacted_tests(changed)
    impacted_names = [p.name for p in impacted]

    assert "test_gatekeeper.py" in impacted_names
    assert "test_specification_audit.py" in impacted_names


def test_test_file_self_impact():
    """验证直接修改测试文件本身时，直接纳入受影响集"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)
    changed = ["tests/test_smoke.py"]
    impacted = analyzer.analyze_impacted_tests(changed)
    impacted_names = [p.name for p in impacted]

    assert "test_smoke.py" in impacted_names


def test_heuristic_stem_mapping():
    """验证启发式同名映射：agy_builder/expert_engine.py 映射到 test_expert_engine.py"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)
    changed = ["agy_builder/expert_engine.py"]
    impacted = analyzer.analyze_impacted_tests(changed)
    impacted_names = [p.name for p in impacted]

    assert "test_expert_engine.py" in impacted_names


def test_build_test_suite_modes():
    """验证三种测试套件构建模式: quick / adaptive / full"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)

    # 1. quick 模式
    quick_files, meta_quick = analyzer.build_test_suite_files(mode="quick")
    assert len(quick_files) == 1
    assert quick_files[0].name == "test_smoke.py"
    assert meta_quick["mode"] == "quick"

    # 2. full 模式
    full_files, meta_full = analyzer.build_test_suite_files(mode="full")
    assert len(full_files) >= 60  # 当前工程有 67 套测试
    assert meta_full["mode"] == "full"

    # 3. adaptive 模式 (无改动时保底 smoke，有改动时复合)
    adaptive_files, meta_adaptive = analyzer.build_test_suite_files(mode="adaptive")
    assert len(adaptive_files) >= 1
    assert any(p.name == "test_smoke.py" for p in adaptive_files)
    assert meta_adaptive["mode"] == "adaptive"


def test_subagent_and_quota_guard_impact_no_premature_truncation():
    """验证同时修改多个核心模块时，adaptive 模式支持同时装载 >= 8 套受波及测试而不被 6 套硬截断"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)
    changed = [
        "agy_builder/subagent_manager.py",
        "agy_builder/model_orchestrator.py",
        "agy_builder/lab_incubator.py",
        "agy_builder/lean_gates.py",
        "agy_builder/test_impact_analyzer.py",
    ]
    impacted = analyzer.analyze_impacted_tests(changed)
    impacted_names = {p.name for p in impacted}

    assert "test_gemini4_quota_guard.py" in impacted_names
    assert "test_subagents.py" in impacted_names
    assert "test_lab_and_graduation.py" in impacted_names
    assert "test_lean_gates.py" in impacted_names
    assert "test_tiered_test_impact_analyzer.py" in impacted_names

    suite_files, meta = analyzer.build_test_suite_files(mode="adaptive", changed_files=changed)
    suite_names = {p.name for p in suite_files}
    assert len(suite_files) >= 8
    assert "test_tiered_test_impact_analyzer.py" in suite_names
    assert meta["capped"] is False


def test_unified_multi_dimension_auto_test_execution():
    """验证单进程内同时自动启动【自适应单测并表 + 规范合规审计 + 三轮架构门禁】零冲突联检"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)
    report = analyzer.run_unified_verification_gates(
        changed_files=["agy_builder/subagent_manager.py", "agy_builder/lab_incubator.py"]
    )
    assert report["all_passed"] is True
    assert report["spec_audit"]["score"] == 100
    assert report["multi_round_orchestrator"]["total_passed"] is True
    assert len(report["adaptive_suite_files"]) >= 5


def test_embedded_upgrader_and_audit_static_impact_map():
    """验证修改 embedded_manager / upgrader / post_turn_audit 时精准命中对应专项测试"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)

    emb_names = {p.name for p in analyzer.analyze_impacted_tests(["agy_builder/embedded_manager.py"])}
    assert {
        "test_project_lifecycle_embedded.py",
        "test_embedded_sqlite_rollback.py",
        "test_manage_py_audit_task.py",
    }.issubset(emb_names)

    upg_names = {p.name for p in analyzer.analyze_impacted_tests(["agy_builder/upgrader.py"])}
    assert {
        "test_project_lifecycle_embedded.py",
        "test_v2_11_upgrade.py",
        "test_v2_0_hooks_and_plugins.py",
    }.issubset(upg_names)

    audit_names = {p.name for p in analyzer.analyze_impacted_tests([".agents/scripts/post_turn_audit.py"])}
    assert {
        "test_automated_verification_pipeline.py",
        "test_cross_session_memory_sync.py",
    }.issubset(audit_names)

