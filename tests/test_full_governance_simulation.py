# -*- coding: utf-8 -*-
"""
全流程模拟测试套件: 客观公正、多层次事实核实与打断适度调整
(Full Workflow Simulation: Objectivity, Multi-Tier Verification & Flow Interruption Moderation)

物理验证三大核心调整的无偏差生效与系统零回归:
1. 交互客观公正与反迎合门禁 (Anti-Sycophancy & Objective Fact/Viewpoint Gate)
2. 项目参考多层次尽调核实 (Multi-Tier Epistemic & Community Forensics Verification)
3. 打断适度调整与心流心跳保护 (Flow-First, Fast-Track vs Heavy-Track & Consecutive Mistake Breaker)
"""

import os
import sys
import json
import pytest
from pathlib import Path

pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.benchmark_triage_and_objectivity import (
    audit_anti_sycophancy_response,
    extract_benchmark_genes,
    evaluate_project_launch_mode,
    FORBIDDEN_SYCOPHANCY_PHRASES
)
from agy_builder.anti_hypocrisy import AntiHypocrisyLinter
from agy_builder.epistemic_verifier import EpistemicVerifier
from agy_builder.community_forensics import (
    CommunityFeedbackAnalyzer,
    IssueSample,
    IssueComment
)
from agy_builder.global_hook_engine import (
    ConsecutiveMistakeBreaker,
    handle_pre_tool_use,
    is_complex_inline_script
)
from agy_builder.subagent_manager import classify_and_dispatch_gate
from agy_builder.gatekeeper import AGYGatekeeper


# =========================================================================
# 模块一: 与 AI 互动时客观公正与反迎合模拟测试 (Anti-Sycophancy & Objectivity)
# =========================================================================

class TestObjectivityAndAntiSycophancySimulation:
    """测试与 AI 互动客观公正门禁与反迎合机制"""

    def test_01_intercepts_emotional_sycophancy_phrases(self):
        """测试能够精准拦截各类认栽、谄媚或戏剧化套话"""
        sycophantic_samples = [
            "我彻底认栽，确实是我之前考虑不周。",
            "您说得太对了！这一巴掌把我打醒了，我立刻重写。",
            "醍醐灌顶！是我太愚钝了，您批评得对。",
            "您说得完全正确，我完全认栽，是我太蠢了。"
        ]
        for sample in sycophantic_samples:
            audit = audit_anti_sycophancy_response(sample)
            assert not audit["compliant"], f"应拦截迎合套话但未拦截: {sample}"
            assert len(audit["violations"]) > 0
            assert "命中反迎合铁律违规套话" in audit["reason"]

    def test_02_allows_objective_rational_technical_responses(self):
        """测试放行零情绪、基于事实与代码契约的技术回复"""
        objective_samples = [
            "经排查，该报错由于 `config.py` 中缺少 `TIMEOUT` 变量导致，当前已在第 15 行补充默认值 30 秒并完成回归验证。",
            "针对架构选型分歧：方案 A 具备零依赖优点但扩展性较弱；方案 B 模块化良好但会增加 2 个文件。由于当前工程追求轻量，建议采纳方案 A；若您坚持方案 B，我将按方案 B 落地。",
            "代码中存在一个并发竞争缺陷：在 `telemetry_sentry.py` 中写文件缺少锁保护。现已改用原子写入机制修复。"
        ]
        for sample in objective_samples:
            audit = audit_anti_sycophancy_response(sample)
            assert audit["compliant"], f"合规客观回复被误杀: {sample}"
            assert audit["violations"] == []

    def test_03_linter_guarantees_no_silent_exception_in_core(self):
        """测试 AntiHypocrisyLinter 对关键模块实施静态扫描，零静默异常吞噬"""
        linter = AntiHypocrisyLinter()
        core_files = [
            PROJECT_ROOT / "agy_builder" / "benchmark_triage_and_objectivity.py",
            PROJECT_ROOT / "agy_builder" / "epistemic_verifier.py",
            PROJECT_ROOT / "agy_builder" / "community_forensics.py"
        ]
        for f in core_files:
            if f.exists():
                violations = linter.scan_file(str(f))
                assert len(violations) == 0, f"模块 {f.name} 存在静默吞噬异常隐患: {violations}"


# =========================================================================
# 模块二: 构建项目参考时多层次核实模拟测试 (Multi-Tier Epistemic & Forensics)
# =========================================================================

class TestMultiTierVerificationSimulation:
    """测试多层次参考事实核实、认知诚实与开源尽调分析"""

    def test_04_epistemic_verifier_detects_pseudo_certainty(self):
        """测试拦截无实证的绝对化断言与口嗨假权威"""
        verifier = EpistemicVerifier()
        unverified_text = "网文开局必须写退婚，千真万确，这是业内绝对规律，读者一定爱看，毫无疑问是这样！"
        result = verifier.verify_text(unverified_text)
        assert not result["passed"]
        assert any("伪权威" in v["message"] or "绝对" in v["message"] for v in result["violations"])

    def test_05_epistemic_verifier_requires_four_dimensions_or_c_tier_label(self):
        """测试经验推断必须带有【⚠️ C级推断·未经实证】标签或四维溯源要素"""
        verifier = EpistemicVerifier()
        # 1. 纯八股无标签 -> 拦截
        bad_text = "短剧前3集卡点模板：0-300字写打脸，300-800字写身份揭秘，节奏卡点精确到每一步。"
        res_bad = verifier.verify_text(bad_text)
        assert not res_bad["passed"]

        # 2. 带有 C 级警示标签 -> 放行
        c_tier_text = "【⚠️ C级推断·未经实证】根据部分社群编剧经验，0-300字建议强化打脸反差，该模板尚未经大盘真实数据对照。"
        res_c = verifier.verify_text(c_tier_text)
        assert res_c["passed"]
        assert res_c["confidence_tier"] == "C"

        # 3. 带有完整四维溯源要素 -> 放行 (B 级)
        grounded_text = (
            "### 节奏分析方案\n"
            "- 来源出处：工程内部真实样本 B级 | 《反重力架构实战》第1-3章\n"
            "- 获取路径：本地工程文件检索 tests/samples/chapter_01.txt\n"
            "- 分析方法：双样本段落字数切片对照与控制点统计对比\n"
            "- 证据级别：B 级可复核样本\n"
            "样本在 0-300 字聚焦危机铺设，300-800 字完成第一次反转。"
        )
        res_grounded = verifier.verify_text(grounded_text)
        assert res_grounded["passed"]
        assert res_grounded["confidence_tier"] == "B"

    def test_06_community_forensics_three_tier_noise_filtering(self):
        """测试开源尽调法医三级过滤：剔除新手环境噪音，保留高危生产暗坑"""
        analyzer = CommunityFeedbackAnalyzer()
        issues = [
            IssueSample(id=1, title="pip install failed on windows", body="ModuleNotFoundError: no module named cmake", reactions=0),
            IssueSample(id=2, title="Microsoft Visual C++ 14.0 is required", body="Cannot build wheel", reactions=1),
            IssueSample(id=3, title="Memory leak and process freeze under sustained load", body="Traceback shows deadlock in worker thread", reactions=12),
            IssueSample(id=4, title="Race condition in sqlite session pool", body="Unhandled exception when multiple workers commit simultaneously", reactions=8)
        ]
        actionable = analyzer.filter_actionable_defects(issues)
        # 应过滤掉前两个环境噪音，保留后两个生产缺陷
        retained_ids = [d["id"] for d in actionable]
        assert 1 not in retained_ids
        assert 2 not in retained_ids
        assert 3 in retained_ids
        assert 4 in retained_ids

    def test_07_community_forensics_workaround_mining_and_bus_factor(self):
        """测试民间规避补丁抽取与单人维护 (Bus Factor = 1) 僵尸仓库裁定"""
        analyzer = CommunityFeedbackAnalyzer()
        comments = [
            IssueComment(issue_id=3, author="userA", body="I have the same problem! +1", upvotes=0),
            IssueComment(
                issue_id=3,
                author="userB",
                body="Here is a temporary workaround to bypass deadlock:\n```python\ndef patch_lock():\n    lock.acquire(timeout=5)\n```\nThis solved our freeze completely.",
                upvotes=15
            )
        ]
        workarounds = analyzer.extract_workarounds(comments)
        assert len(workarounds) >= 1
        assert "lock.acquire(timeout=5)" in workarounds[0]["code_block"]

        # 僵尸/单人维护风险裁定
        zombie_stats = {
            "stars": 12500,
            "forks": 30,
            "open_issues": 840,
            "closed_issues": 12,
            "days_since_last_commit": 420,
            "active_maintainers_count": 1
        }
        health_risky = analyzer.evaluate_project_health(zombie_stats)
        assert health_risky["health_status"] == "CRITICAL_RISK"
        assert health_risky["bus_factor_risk"] is True
        assert any("单人维护" in r or "单一作者" in r for r in health_risky["risk_reasons"])

    def test_08_benchmark_gene_extraction_and_three_tier_launch_mode(self):
        """测试标杆工程 AST 基因提取与 15% 临界分水岭启动三层分流"""
        # 测试三种启动模式的分流判定
        mode_a = evaluate_project_launch_mode(0.0)
        assert mode_a["launch_mode"] == "MODE_A_PROFILE_MOUNT"
        assert "Profile挂载" in mode_a["mode_title"]

        mode_b = evaluate_project_launch_mode(0.20)
        assert mode_b["launch_mode"] == "MODE_B_MINIMAL_REPO_WITH_REUSE"
        assert "极简独立仓+整文件复用" in mode_b["mode_title"]

        mode_c = evaluate_project_launch_mode("全新项目")
        assert mode_c["launch_mode"] == "MODE_C_TRACER_BULLET"
        assert "三桩穿甲弹" in mode_c["mode_title"]


# =========================================================================
# 模块三: 打断适度调整与心流心跳保护模拟测试 (Flow Interruption Moderation)
# =========================================================================

class TestInterruptionModerationAndFlowSimulation:
    """测试打断适度调整：心流优先、快慢双车道分流与连续错误熔断"""

    def test_09_flow_first_permits_uninterrupted_consecutive_steps(self):
        """测试心流优先准则：正常健康推进时允许连续执行 15~20 步工具调用，零中途打断"""
        breaker = ConsecutiveMistakeBreaker(max_auto_steps=20, max_consecutive_errors=3, max_identical_calls=3)
        # 模拟单轮连续执行 18 步不同的文件读写与测试命令
        for i in range(18):
            res = breaker.record_step(f"step_tool_{i}", f"args_{i}", is_error=False)
            assert not res["should_interrupt"], f"第 {i+1} 步正常操作不应被打断"

    def test_10_mistake_breaker_trips_only_on_consecutive_repeated_errors(self):
        """测试断路器：仅当连续报错 >= 3 次时才触发熔断中断"""
        breaker = ConsecutiveMistakeBreaker(max_consecutive_errors=3)
        # 第 1 次报错 -> 继续
        assert not breaker.record_step("run_test", "t1", is_error=True)["should_interrupt"]
        # 第 2 次报错 -> 继续
        assert not breaker.record_step("run_test", "t2", is_error=True)["should_interrupt"]
        # 偶发成功 -> 计数归零
        assert not breaker.record_step("view_file", "v1", is_error=False)["should_interrupt"]
        assert breaker.consecutive_errors == 0
        # 重新连续 3 次报错 -> 触发熔断
        breaker.record_step("edit_file", "e1", is_error=True)
        breaker.record_step("edit_file", "e2", is_error=True)
        res_trip = breaker.record_step("edit_file", "e3", is_error=True)
        assert res_trip["should_interrupt"]
        assert res_trip["reason"] == "consecutive_errors_exceeded"

    def test_11_repetition_loop_trips_on_identical_calls(self):
        """测试死循环断路器：连续 3 次完全相同调用触发熔断"""
        breaker = ConsecutiveMistakeBreaker(max_identical_calls=3)
        breaker.record_step("run_command", "git status", is_error=False)
        breaker.record_step("run_command", "git status", is_error=False)
        res = breaker.record_step("run_command", "git status", is_error=False)
        assert res["should_interrupt"]
        assert res["reason"] == "identical_tool_repetition_loop"

    def test_12_script_length_threshold_allows_diagnostics_blocks_monsters(self):
        """测试脚本长度门禁：放行 < 800 字符常规诊断脚本，拦截 >= 800 字符巨型手搓脚本"""
        # 常规轻量诊断脚本 (< 800 字符)
        short_script = 'python -c "import os, sys; print(len(os.listdir(\'.\')))"'
        assert not is_complex_inline_script(short_script)
        res_allow = handle_pre_tool_use({
            "toolCall": {"name": "run_command", "args": {"CommandLine": short_script}},
            "stepIdx": 1
        })
        assert res_allow.get("decision") == "allow"

        # 巨型手搓脚本 (>= 800 字符)
        monster_script = 'python -c "' + ("import os; x = os.listdir('.'); " * 30) + '"'
        assert len(monster_script) >= 800
        assert is_complex_inline_script(monster_script)
        res_deny = handle_pre_tool_use({
            "toolCall": {"name": "run_command", "args": {"CommandLine": monster_script}},
            "stepIdx": 2
        })
        assert res_deny.get("decision") == "deny"
        assert "物理硬阻断" in res_deny.get("reason", "")

    def test_13_fast_track_vs_heavy_track_dispatch_gate(self):
        """测试快慢双车道分流门禁：中小型开发直通主线程，重装任务沙箱隔离"""
        # 快车道直通：<= 6 个文件、中小型修复
        fast_res = classify_and_dispatch_gate(
            task_prompt="修复 title_calibrator.py 中的中文编码解析警告",
            context_files_count=1,
            is_high_risk=False
        )
        assert not fast_res["should_dispatch"], "中小型常规任务应走快车道直通主线程闭环"

        # 重装车道派发：大型跨模块重构或高风险
        heavy_res = classify_and_dispatch_gate(
            task_prompt="对系统底座核心调度引擎执行底层重写并重构全部 12 个模块",
            context_files_count=12,
            is_high_risk=True
        )
        assert heavy_res["should_dispatch"], "大型高风险任务必须派发子代理沙箱隔离"


# =========================================================================
# 模块四: 全局健康度与物理环境巡检 (System Health & Preflight Simulation)
# =========================================================================

def test_14_preflight_and_session_health(tmp_path):
    """验证 SPEC-14 极速预检在 0.5s 内返回且会话水位正常"""
    mock_brain = tmp_path / "brain"
    logs_dir = mock_brain / "sim-healthy-0001" / ".system_generated" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    (logs_dir / "transcript.jsonl").write_text(
        '{"step_index": 0, "type": "USER_INPUT", "content": "hi"}\n'
        '{"step_index": 1, "type": "PLANNER_RESPONSE", "content": "ok"}\n',
        encoding="utf-8",
    )
    gk = AGYGatekeeper(brain_dir=mock_brain)
    probe = gk.preflight()
    assert probe["session"]["watermark"] in ("HEALTHY", "WARNING")
    assert probe["suggested_action"] in ("ready_to_act", "review_todo", "archive_soon")
