"""SPEC-40: 个性化与专业化双速选模校准引擎及严重失配即停门禁测试集 (TDD 红灯先行)"""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from agy_builder import gatekeeper
from agy_builder.model_calibration_gate import (
    ModelSwitchDecision,
    ModelSwitchGate,
    build_model_switch_pre_invocation,
    parse_current_model,
)
from agy_builder.model_orchestrator import ModelOrchestrator, ModelType


# ---------------------------------------------------------------------------
# 1. 严重能力不足即停 (stop_upgrade)
# ---------------------------------------------------------------------------
def test_severe_underpowered_stops_for_l4_tender_audit():
    gate = ModelSwitchGate()
    res = gate.evaluate(
        "帮我做这四个百页标书的跨册交叉反证审计",
        current_model="Gemini 4 Hydrogen (Low)",
        workspace_name="四个标书",
    )
    assert isinstance(res, ModelSwitchDecision)
    assert res.should_stop is True
    assert res.decision == "stop_upgrade"
    assert res.recommended_tier == "L4"


def test_severe_underpowered_stops_for_l3_deadlock():
    gate = ModelSwitchGate()
    res = gate.evaluate(
        "排查这个跨线程状态机并发死锁根因",
        current_model="gemini-4-hydrogen-low",
    )
    assert res.should_stop is True
    assert res.decision == "stop_upgrade"
    assert res.recommended_tier == "L3"


# ---------------------------------------------------------------------------
# 2. 严重浪费额度即停 (stop_downgrade)
# ---------------------------------------------------------------------------
def test_severe_overkill_carbon_on_typo_fix_stops():
    gate = ModelSwitchGate()
    res = gate.evaluate(
        "把这份文档里两个错别字改一下",
        current_model="Gemini 4 Carbon (High)",
    )
    assert res.should_stop is True
    assert res.decision == "stop_downgrade"
    assert res.recommended_tier == "L1"


def test_severe_overkill_orchestrator_on_single_page_notice_stops():
    gate = ModelSwitchGate()
    res = gate.evaluate(
        "按模板生成一张违章处罚通知单并塞入签字图片",
        current_model="Orchestrator (Neon)",
    )
    assert res.should_stop is True
    assert res.decision == "stop_downgrade"
    assert res.recommended_tier == "L2"


# ---------------------------------------------------------------------------
# 3. 轻度偏差与严格模式分流 (severe_only vs strict)
# ---------------------------------------------------------------------------
def test_mild_mismatch_advisory_vs_strict_mode():
    gate = ModelSwitchGate()
    prompt = "编写一个单文件Python脚本批量清洗Excel"
    res_soft = gate.evaluate(prompt, current_model="Gemini 4 Neon (Medium)", mode="severe_only")
    assert res_soft.should_stop is False
    assert res_soft.decision == "advisory"

    res_strict = gate.evaluate(prompt, current_model="Gemini 4 Neon (Medium)", mode="strict")
    assert res_strict.should_stop is True
    assert res_strict.decision == "stop_downgrade"


# ---------------------------------------------------------------------------
# 4. 准确匹配零打扰 (proceed)
# ---------------------------------------------------------------------------
def test_accurate_match_proceeds_silently():
    gate = ModelSwitchGate()
    res = gate.evaluate(
        "按模板填表塞签名生成安全教育卡",
        current_model="Gemini 4 Hydrogen (Medium)",
        workspace_name="办公文档工坊",
    )
    assert res.should_stop is False
    assert res.decision == "proceed"


# ---------------------------------------------------------------------------
# 5. "auto" / 空模型名防误杀
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("raw_model", ["auto", "", "   ", None])
def test_auto_or_empty_model_never_stops(raw_model):
    parsed = parse_current_model(raw_model or "")
    assert parsed.is_known is False

    res = ModelSwitchGate().evaluate(
        "帮我做这四个百页标书的跨册交叉反证审计",
        current_model=raw_model or "",
    )
    assert res.should_stop is False
    assert res.current_model_unknown is True
    assert res.decision == "advisory"


# ---------------------------------------------------------------------------
# 6. 个人 6 大桌面任务域识别与三源证据标注
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "workspace_name,prompt,expected_domain",
    [
        ("ipa开发", "排查这个 iOS ipa 重签名闪退与 Entitlements 配置问题", "mobile_ipa_build"),
        ("手打写作台", "对第12章网文正文进行降维去AI味重写", "creative_writing_de_ai"),
        ("minigame-merge-lab", "优化合并小游戏的碰撞消除核心状态逻辑与关卡脚本", "minigame_miniprogram"),
        ("办公文档工坊", "按范本生成一份安全管理协议与单页通知单", "office_form_micro"),
        ("四个标书", "执行这批百页招标文件与技术规范书的跨册交叉反证体检", "tender_audit_compliance"),
        ("汉化", "批量翻译并本地化这批英文菜单字符串资源", "localization_media_ops"),
    ],
)
def test_personal_six_domains_identified_with_evidence(workspace_name: str, prompt: str, expected_domain: str):
    res = ModelSwitchGate().evaluate(prompt, current_model="auto", workspace_name=workspace_name)
    assert res.domain_profile == expected_domain
    assert len(res.evidence_sources) >= 1
    assert any(s.get("source_level") in ("A_official", "B_pro_feedback", "A_personal_empirical") for s in res.evidence_sources)


def test_micro_edit_inside_heavy_workspace_not_inflated_by_workspace_name():
    res = ModelSwitchGate().evaluate(
        "把这份文档里两个错别字改一下",
        current_model="Gemini 4 Carbon (High)",
        workspace_name="四个标书",
    )
    assert res.recommended_tier == "L1"
    assert res.should_stop is True
    assert res.decision == "stop_downgrade"


# ---------------------------------------------------------------------------
# 7. 未知新任务快速调研标记 + 原子入库飞轮 + 速度门禁
# ---------------------------------------------------------------------------
def test_unknown_new_task_fast_research_and_atomic_record(tmp_path: Path):
    reg_file = tmp_path / "registry.json"
    gate = ModelSwitchGate(registry_path=reg_file)

    prompt = "用 CUDA 编写自定义 FP8 矩阵乘内核并调优共享内存 bank conflict"
    res1 = gate.evaluate(prompt, current_model="Gemini 4 Neon (High)")
    assert res1.elapsed_ms < 20.0
    assert res1.should_stop is False
    assert res1.needs_fast_research is True
    assert bool(res1.fast_research_query.strip())

    gate.record_calibration_entry(
        task_id="cuda_fp8_kernel",
        domain_profile="gpu_kernel_optimization",
        keywords=["cuda", "fp8", "矩阵乘内核", "bank conflict"],
        tier="L3",
        recommended_model=ModelType.G4_NEON_HIGH,
        thinking_level="extra",
        allow_orchestrator=False,
        source_level="B_pro_feedback",
        evidence="实测 CUDA shared memory bank conflict 排查需高深度推理，Neon High/Extra 最佳",
    )

    res2 = gate.evaluate(prompt, current_model="Gemini 4 Neon (High)")
    assert res2.needs_fast_research is False
    assert res2.domain_profile == "gpu_kernel_optimization"
    assert res2.recommended_tier == "L3"
    assert res2.elapsed_ms < 20.0


def test_record_calibration_entry_rejects_missing_evidence_or_bad_source(tmp_path: Path):
    gate = ModelSwitchGate(registry_path=tmp_path / "registry.json")
    with pytest.raises(ValueError):
        gate.record_calibration_entry(
            task_id="bad_src",
            domain_profile="test",
            keywords=["foo"],
            tier="L2",
            recommended_model=ModelType.G4_HYDROGEN_MED,
            thinking_level="medium",
            source_level="C_guess",
            evidence="有来源",
        )
    with pytest.raises(ValueError):
        gate.record_calibration_entry(
            task_id="empty_ev",
            domain_profile="test",
            keywords=["foo"],
            tier="L2",
            recommended_model=ModelType.G4_HYDROGEN_MED,
            thinking_level="medium",
            source_level="A_official",
            evidence="   ",
        )


# ---------------------------------------------------------------------------
# 8. PreInvocation Hook 契约与缓存保护
# ---------------------------------------------------------------------------
def test_pre_invocation_hook_cache_and_subagent_protection():
    assert build_model_switch_pre_invocation(
        {
            "invocationNum": 2,
            "modelName": "Gemini 4 Carbon (High)",
            "lastUserInput": "把这份文档里两个错别字改一下",
        }
    ) == {}

    with patch("agy_builder.global_hook_engine.is_subagent_environment", return_value=True):
        assert build_model_switch_pre_invocation(
            {
                "invocationNum": 1,
                "modelName": "Gemini 4 Carbon (High)",
                "lastUserInput": "把这份文档里两个错别字改一下",
            }
        ) == {}


def test_pre_invocation_hook_advises_without_terminating_on_severe_mismatch():
    res = build_model_switch_pre_invocation(
        {
            "invocationNum": 1,
            "modelName": "Gemini 4 Carbon (High)",
            "lastUserInput": "把这份文档里两个错别字改一下",
        }
    )
    assert res.get("terminationBehavior") != "terminate"
    sys_msg_obj = res["injectSteps"][0]["systemMessage"]
    assert "metadata" not in sys_msg_obj
    assert "errorMessage" not in res["injectSteps"][0]
    msg = sys_msg_obj["systemMessage"]
    assert "Hydrogen" in msg
    assert "由您决定" in msg or "由用户决定" in msg
    assert "不中断" in msg


# ---------------------------------------------------------------------------
# 9. CLI 与官方漂移修复断言
# ---------------------------------------------------------------------------
def test_gatekeeper_cli_model_check_and_probe(capsys):
    rc = gatekeeper.main(
        [
            "model-check",
            "把这份文档里两个错别字改一下",
            "--current",
            "Gemini 4 Carbon (High)",
            "--json",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["decision"] == "stop_downgrade"
    assert data["should_stop"] is True

    rc_probe = gatekeeper.main(["model-probe"])
    assert rc_probe == 0


def test_official_model_drift_fixed_and_backward_compatible():
    assert hasattr(ModelType, "CLAUDE_46")
    assert hasattr(ModelType, "CLAUDE_SONNET_55")
    assert hasattr(ModelType, "CLAUDE_OPUS_55")
    assert hasattr(ModelType, "G4_HYDROGEN_EXTRA")

    alias_map = ModelOrchestrator.get_client_model_alias_map()
    neon_names = " ".join(alias_map["Neon"]["ui_names"])
    carbon_names = " ".join(alias_map["Carbon"]["ui_names"])
    hydrogen_names = " ".join(alias_map["Hydrogen"]["ui_names"])
    assert "Claude Sonnet 5.5" in neon_names
    assert "Claude Opus 5.5" in carbon_names
    assert "Extra" in hydrogen_names


# ---------------------------------------------------------------------------
# 10. 防误杀、合并 smart-pre-invocation 与全局持久化同步回归
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("ack_input", ["", "   ", "来吧", "继续", "好的。", "ok", "yes"])
def test_empty_or_continuation_ack_never_triggers_pre_invocation(ack_input: str):
    from agy_builder.global_hook_engine import handle_smart_pre_invocation

    payload = {
        "invocationNum": 1,
        "modelName": "Gemini 4 Carbon (High)",
        "lastUserInput": ack_input,
    }
    assert build_model_switch_pre_invocation(payload) == {}
    assert handle_smart_pre_invocation(payload) == {}


def test_smart_pre_invocation_combines_spec40_and_spec39():
    from agy_builder.global_hook_engine import handle_smart_pre_invocation

    # 1. 严重失配改为非阻断强提醒，不返回 terminate，且保留 injectSteps
    res_stop = handle_smart_pre_invocation(
        {
            "invocationNum": 1,
            "modelName": "Gemini 4 Carbon (High)",
            "lastUserInput": "把这份文档里两个错别字改一下",
        }
    )
    assert res_stop.get("terminationBehavior") != "terminate"
    assert len(res_stop.get("injectSteps", [])) >= 1
    assert "Hydrogen" in res_stop["injectSteps"][0]["systemMessage"]["systemMessage"]

    # 2. 模型合适 + 命中蜂群结构门槛 -> 输出 SPEC-39 轻量拓扑提示
    res_swarm = handle_smart_pre_invocation(
        {
            "invocationNum": 1,
            "modelName": "Orchestrator (Neon / Carbon)",
            "lastUserInput": "请用蜂群模式并行开发认证模块、计费模块、通知模块并各自验货",
        }
    )
    steps = res_swarm.get("injectSteps", [])
    assert len(steps) >= 1
    assert any("swarm" in json.dumps(s, ensure_ascii=False).lower() for s in steps)

    # 3. invocationNum > 1 -> 毫秒级返回 {}
    assert (
        handle_smart_pre_invocation(
            {
                "invocationNum": 2,
                "modelName": "Gemini 4 Carbon (High)",
                "lastUserInput": "把这份文档里两个错别字改一下",
            }
        )
        == {}
    )


def test_global_registry_sync_preserves_custom_entries_and_works_without_seed(tmp_path: Path, monkeypatch):
    from agy_builder import model_calibration_gate as mcg

    fake_home = tmp_path / "fake_home"
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.setenv("HOME", str(fake_home))

    seed_file = Path(__file__).resolve().parent.parent / ".agents" / "knowledge" / "model_calibration_registry.json"
    global_file = mcg.get_global_registry_path()
    synced = mcg.sync_calibration_registry_to_global(seed_path=seed_file, global_path=global_file)
    assert synced == global_file
    assert global_file.is_file()

    # 动态新增用户词条
    gate = ModelSwitchGate()
    gate.record_calibration_entry(
        task_id="custom_user_domain",
        domain_profile="custom_user_domain",
        keywords=["定制量子仿真"],
        tier="L4",
        recommended_model="Orchestrator (Neon / Carbon)",
        thinking_level="high",
        allow_orchestrator=True,
        source_level="B_pro_feedback",
        evidence="用户动态校准实盘记录",
    )

    # 二次同步种子时必须保留用户动态新增的词条
    mcg.sync_calibration_registry_to_global(seed_path=seed_file, global_path=global_file)
    data = json.loads(global_file.read_text(encoding="utf-8"))
    task_ids = {e["task_id"] for e in data["entries"]}
    assert "custom_user_domain" in task_ids
    assert "mobile_ipa_build" in task_ids

    # 模拟处于没有 .agents/knowledge 的发布目录时，默认 ModelSwitchGate 仍可读取全局持久化账本命中 ipa开发
    monkeypatch.setattr(mcg, "get_seed_registry_path", lambda: tmp_path / "nonexistent" / "registry.json")
    res_ipa = ModelSwitchGate().evaluate(
        "排查这个 iOS ipa 重签名闪退",
        current_model="Gemini 4 Hydrogen (Low)",
        workspace_name="ipa开发",
    )
    assert res_ipa.domain_profile == "mobile_ipa_build"
    assert res_ipa.should_stop is True
    assert res_ipa.decision == "stop_upgrade"


@pytest.mark.parametrize(
    "workspace_name,prompt,current_model",
    [
        ("配网基建智能核验系统", "图太远了应该题图一块出重复也没事", "gemini-4-hydrogen-low"),
        ("配网基建智能核验系统", "这道题为什么选B不选C", "gemini-4-hydrogen-medium"),
        ("项目构建器", "报错了，帮我看看怎么回事", "gemini-4-hydrogen-low"),
        ("汉化", "先帮我分析一下整体思路", "Gemini 4 Carbon (High)"),
        ("汉化", "先帮我分析一下整体思路", "Orchestrator (Neon / Carbon)"),
    ],
)
def test_workspace_fallback_never_terminates_generic_chat(workspace_name: str, prompt: str, current_model: str):
    """回归测试 (e14e4a9c): 未命中任务关键词时，禁止仅凭工作区兜底推断触发硬停机误杀。"""
    res = ModelSwitchGate().evaluate(
        prompt=prompt,
        current_model=current_model,
        workspace_name=workspace_name,
    )
    assert res.should_stop is False
    assert res.decision in ("proceed", "advisory")

    hook_res = build_model_switch_pre_invocation(
        {
            "invocationNum": 1,
            "modelName": current_model,
            "lastUserInput": prompt,
            "workspacePaths": [f"C:/Users/alice/Desktop/{workspace_name}"],
        }
    )
    assert hook_res.get("terminationBehavior") != "terminate"


def test_established_session_never_terminates_mid_conversation(tmp_path: Path):
    """方案A回归：老会话中途（已有 PLANNER_RESPONSE）不再触发 terminate 硬停机，且工作区兜底静默。"""
    established_log = tmp_path / "established_transcript.jsonl"
    established_log.write_text(
        json.dumps({"step_index": 0, "type": "USER_INPUT", "source": "USER_EXPLICIT"}) + "\n"
        + json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "source": "MODEL"}) + "\n",
        encoding="utf-8",
    )

    # 1. 老会话中途即使命中严重失配词，也降级为非阻断提示而非 terminate
    res_mid_severe = build_model_switch_pre_invocation(
        {
            "invocationNum": 1,
            "modelName": "Gemini 4 Carbon (High)",
            "lastUserInput": "把这份文档里两个错别字改一下",
            "transcriptPath": str(established_log),
        }
    )
    assert res_mid_severe.get("terminationBehavior") != "terminate"
    assert "injectSteps" in res_mid_severe
    assert "metadata" not in res_mid_severe["injectSteps"][0]["systemMessage"]
    assert "免停机放行" in res_mid_severe["injectSteps"][0]["systemMessage"]["systemMessage"]

    # 2. 老会话中途工作区兜底普通对话直接静默 {}
    res_mid_fallback = build_model_switch_pre_invocation(
        {
            "invocationNum": 1,
            "modelName": "gemini-4-hydrogen-low",
            "lastUserInput": "图太远了应该题图一块出重复也没事",
            "workspacePaths": ["C:/Users/alice/Desktop/配网基建智能核验系统"],
            "transcriptPath": str(established_log),
        }
    )
    assert res_mid_fallback == {}

    # 3. 新会话首轮（尚未有 PLANNER_RESPONSE）严重失配也只做纯提醒不打断，不触发 terminate
    fresh_log = tmp_path / "fresh_transcript.jsonl"
    fresh_log.write_text(
        json.dumps({"step_index": 0, "type": "USER_INPUT", "source": "USER_EXPLICIT"}) + "\n",
        encoding="utf-8",
    )
    res_fresh_severe = build_model_switch_pre_invocation(
        {
            "invocationNum": 1,
            "modelName": "Gemini 4 Carbon (High)",
            "lastUserInput": "把这份文档里两个错别字改一下",
            "transcriptPath": str(fresh_log),
        }
    )
    assert res_fresh_severe.get("terminationBehavior") != "terminate"
    assert "injectSteps" in res_fresh_severe
    assert "metadata" not in res_fresh_severe["injectSteps"][0]["systemMessage"]
    assert "不中断" in res_fresh_severe["injectSteps"][0]["systemMessage"]["systemMessage"]


def test_ipa_dev_never_interrupted_only_advised():
    """回归：ipa开发等连续长任务工作区，即使用低档位跑高阶任务也只提醒不打断，换不换由人决定。"""
    from agy_builder.global_hook_engine import handle_smart_pre_invocation

    payload = {
        "invocationNum": 1,
        "modelName": "Gemini 4 Hydrogen (Low)",
        "lastUserInput": "排查这个 iOS ipa 重签名闪退并一气呵成打包修复",
        "workspacePaths": ["C:/Users/alice/Desktop/ipa开发"],
    }
    for fn in (build_model_switch_pre_invocation, handle_smart_pre_invocation):
        res = fn(payload)
        assert res.get("terminationBehavior") != "terminate"
        steps = res.get("injectSteps", [])
        assert len(steps) >= 1
        sys_msg_obj = steps[0]["systemMessage"]
        assert "metadata" not in sys_msg_obj
        msg = sys_msg_obj["systemMessage"]
        assert "Neon" in msg
        assert "由您决定" in msg
