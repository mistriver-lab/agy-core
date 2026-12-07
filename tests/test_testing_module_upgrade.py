# -*- coding: utf-8 -*-
"""
TDD Red-Light Acceptance Tests for Testing Module Upgrades:
1. AST 静态导入图反向依赖发现 (TestImpactAnalyzer.build_ast_import_graph)
2. conftest.py 每用例强制 AGY_BUS_DIR 隔离（即使宿主环境已预设）
3. Gatekeeper run_smoke_verification 结构化 JUnit XML 归因与并发探测字段
4. pytest.ini 注册 slow / real_bus 自定义标记
"""
import configparser
import os
import subprocess
import sys
from pathlib import Path

from agy_builder.gatekeeper import Gatekeeper
from agy_builder.test_impact_analyzer import TestImpactAnalyzer

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_ast_import_graph_discovers_non_matching_test_names():
    """AST 静态导入图必须能发现非同名测试（无需手工维护字典）"""
    analyzer = TestImpactAnalyzer(PROJECT_ROOT)
    graph = analyzer.build_ast_import_graph()
    assert isinstance(graph, dict)
    assert len(graph) > 0

    flyline_impacted = {
        p.name for p in analyzer.analyze_impacted_tests(["agy_builder/flyline_organizer.py"])
    }
    assert "test_flyline_reactor.py" in flyline_impacted

    doc_impacted = {
        p.name for p in analyzer.analyze_impacted_tests(["agy_builder/doc_inspector.py"])
    }
    assert "test_doc_enclave_slicing.py" in doc_impacted


def test_bus_isolation_active_for_test_case():
    """验证当前测试用例运行时 AGY_BUS_DIR 已被强制隔离"""
    real_bus = (Path.home() / ".gemini" / "antigravity" / "bus").resolve()
    current_bus = Path(os.environ["AGY_BUS_DIR"]).resolve()
    assert current_bus != real_bus

    if os.environ.get("AGY_RUN_BUS_PROBE") == "1":
        polluted_bus = Path(os.environ["AGY_POLLUTED_BUS"]).resolve()
        assert current_bus != polluted_bus, (
            f"conftest 未强制隔离预设的 AGY_BUS_DIR: {current_bus}"
        )


def test_conftest_enforces_bus_isolation_even_when_env_preset(tmp_path):
    """即使宿主机预先注入 AGY_BUS_DIR，conftest 也必须为常规用例强制分配独立沙箱"""
    polluted_bus = tmp_path / "host_polluted_bus"
    polluted_bus.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["AGY_BUS_DIR"] = str(polluted_bus)
    env["AGY_POLLUTED_BUS"] = str(polluted_bus)
    env["AGY_RUN_BUS_PROBE"] = "1"

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(Path(__file__).resolve()),
            "-k",
            "test_bus_isolation_active_for_test_case",
            "-q",
        ],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    assert proc.returncode == 0, f"子进程隔离探针失败:\n{proc.stdout}\n{proc.stderr}"


def test_gatekeeper_structured_failure_breakdown_on_pass_and_fail(tmp_path):
    """验证 Gatekeeper 返回 parallel_enabled 与结构化 failure_breakdown（区分断言失败与导入/收集异常）"""
    res_ok = Gatekeeper(PROJECT_ROOT).run_smoke_verification(
        test_target="tests/test_fast_json.py"
    )
    assert res_ok["success"] is True
    assert isinstance(res_ok.get("parallel_enabled"), bool)
    assert res_ok.get("failure_breakdown") == {
        "errors": 0,
        "failures": 0,
        "failed_tests": [],
    }

    isolated_tests = tmp_path / "tests"
    isolated_tests.mkdir(parents=True, exist_ok=True)

    fail_file = isolated_tests / "test_assert_fail.py"
    fail_file.write_text("def test_boom():\n    assert 1 == 2\n", encoding="utf-8")
    res_fail = Gatekeeper(workspace_dir=tmp_path).run_smoke_verification(
        test_target="tests/test_assert_fail.py"
    )
    assert res_fail["success"] is False
    bd_fail = res_fail.get("failure_breakdown", {})
    assert bd_fail.get("failures", 0) >= 1
    assert len(bd_fail.get("failed_tests", [])) >= 1

    err_file = isolated_tests / "test_import_err.py"
    err_file.write_text(
        "import non_existent_pkg_xyz_999\n\ndef test_never():\n    assert True\n",
        encoding="utf-8",
    )
    res_err = Gatekeeper(workspace_dir=tmp_path).run_smoke_verification(
        test_target="tests/test_import_err.py"
    )
    assert res_err["success"] is False
    bd_err = res_err.get("failure_breakdown", {})
    assert bd_err.get("errors", 0) >= 1
    assert len(bd_err.get("failed_tests", [])) >= 1


def test_pytest_ini_registers_slow_and_real_bus_markers():
    """验证 pytest.ini 已声明 slow 与 real_bus 标记"""
    ini_path = PROJECT_ROOT / "pytest.ini"
    parser = configparser.ConfigParser()
    parser.read(ini_path, encoding="utf-8")
    markers_raw = parser.get("pytest", "markers", fallback="")
    marker_names = {
        line.strip().split(":", 1)[0].strip()
        for line in markers_raw.splitlines()
        if line.strip()
    }
    assert "slow" in marker_names
    assert "real_bus" in marker_names


def test_gatekeeper_fast_flag_skips_slow_marked_tests(tmp_path):
    """验证 fast_only=True 跳过 @pytest.mark.slow 用例，fast_only=False 执行全量"""
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\nmarkers =\n    slow: slow integration test\n",
        encoding="utf-8",
    )
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    (tests_dir / "test_mixed_speed.py").write_text(
        "import pytest\n\n"
        "def test_fast_ok():\n    assert True\n\n"
        "@pytest.mark.slow\n"
        "def test_slow_ok():\n    assert True\n",
        encoding="utf-8",
    )

    gk = Gatekeeper(workspace_dir=tmp_path)
    res_fast = gk.run_smoke_verification(
        test_target="tests/test_mixed_speed.py", fast_only=True
    )
    assert res_fast["success"] is True
    assert res_fast["passed_count"] == 1

    res_all = gk.run_smoke_verification(
        test_target="tests/test_mixed_speed.py", fast_only=False
    )
    assert res_all["success"] is True
    assert res_all["passed_count"] == 2


def test_gatekeeper_cli_prints_failure_breakdown_on_fail(tmp_path, monkeypatch, capsys):
    """验证 gatekeeper verify CLI 失败时在终端输出结构化归因"""
    import agy_builder.gatekeeper as gatekeeper_mod

    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    (tests_dir / "test_cli_fail.py").write_text(
        "def test_fail_demo():\n    assert 1 == 2\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    code = gatekeeper_mod.main(["verify", "--target", "tests/test_cli_fail.py"])
    out = capsys.readouterr().out
    assert code != 0
    assert "结构化归因" in out
    assert "errors=" in out
    assert "failures=" in out


def test_adk_golden_trace_evaluation_pass_and_violation():
    """验证 Google ADK 风格离线 Golden Trace 黄金轨迹评测（正向合轨 + 违规捕手）"""
    from agy_builder.trajectory_evaluator import TrajectoryEvaluator

    pass_case = PROJECT_ROOT / "tests" / "fixtures" / "golden_traces" / "subagent_workflow_pass.test.json"
    res_pass = TrajectoryEvaluator.evaluate_golden_case(pass_case)
    assert res_pass["passed"] is True
    assert res_pass["healthy"] is True

    fail_case = PROJECT_ROOT / "tests" / "fixtures" / "golden_traces" / "hallucinated_receipt_fail.test.json"
    res_fail = TrajectoryEvaluator.evaluate_golden_case(fail_case)
    assert res_fail["passed"] is True
    assert res_fail["healthy"] is False
    violation_types = {v["type"] for v in res_fail.get("violations", [])}
    assert "FAKE_REVIEW_OR_RECEIPT" in violation_types

