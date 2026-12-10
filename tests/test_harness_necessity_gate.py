"""SPEC-39: Antigravity 原生 Harness 必要性判别引擎、四档 Rules 门禁与反僵化测试集 (TDD 红灯先行)"""
import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from agy_builder import gatekeeper
from agy_builder.bloat_guard import BloatGuard
from agy_builder.harness_router import (
    HarnessDecision,
    HarnessNecessityGate,
    build_pre_invocation_response,
)
from agy_builder.models import RuleConfig
from agy_builder.templates_registry import AVAILABLE_MCPS, PROJECT_TEMPLATES

pytestmark = pytest.mark.slow


# ---------------------------------------------------------------------------
# 1. 陷阱负样本：误触发率必须 = 0% (Default-Off 防僵化底线)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "prompt",
    [
        "",
        "你好",
        "什么是 Swarm？",
        "解释一下 Dynamic Workflows 的原理",
        "聊聊这个架构怎么设计比较合理",
        "帮我审计一下 file_lock.py 这 50 行代码",
        "把登录按钮颜色改浅一点",
        "修一下这个拼写错误",
        "给 models.py 加一个可选字段",
        "并行帮我查下这三个文件里函数在哪",
        "聊聊从零设计视觉规范的原理",
    ],
)
def test_negative_traps_zero_false_trigger(prompt: str):
    gate = HarnessNecessityGate()
    decision = gate.evaluate(prompt)
    assert isinstance(decision, HarnessDecision)
    assert decision.action == "none", f"负样本误触发: {prompt!r} -> {decision.to_dict()}"


# ---------------------------------------------------------------------------
# 2. 正样本结构必要性命中
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "prompt",
    [
        "全仓扫描 8 个桌面工程的 hooks.json 和 STATE.md，逐个检查漂移并汇总表格",
        "批量审计这 12 个模块的安全隐患并结构化汇总",
        "扫描这8个模块并汇总",
    ],
)
def test_positive_workflow_fanout(prompt: str):
    decision = HarnessNecessityGate().evaluate(prompt)
    assert decision.action == "workflow"
    assert decision.recommended_tool == "run_workflow"


@pytest.mark.parametrize(
    "prompt",
    [
        "同时并行开发天气系统、海浪物理、环境音效三个独立模块，并且单独验货",
        "开蜂群分别重构认证、计费、通知 3 个模块",
    ],
)
def test_positive_swarm_parallel_write(prompt: str):
    decision = HarnessNecessityGate().evaluate(prompt)
    assert decision.action == "swarm"
    assert decision.recommended_skill == "agy-swarm-dispatch"


def test_positive_grill_ambiguous_requirements():
    decision = HarnessNecessityGate().evaluate(
        "我想从零做一个安全巡检系统，先别写代码，拷打对齐一下需求细节"
    )
    assert decision.action == "grill"
    assert decision.recommended_tool == "ask_question"


def test_positive_design_spec_from_scratch():
    decision = HarnessNecessityGate().evaluate(
        "从零设计一套高端球鞋发售网站和多页视觉规范，避免 AI 味"
    )
    assert decision.action == "design_spec"


@pytest.mark.parametrize(
    "prompt,expected_slash",
    [
        ("这个异步状态机并发死锁连撞两轮都没查清根因，帮我深度排查", "/boost"),
        ("计划跨多天对这数十个文件进行大迁移和全仓架构重构", "/teamwork"),
        ("把所有失败用例彻底跑通修绿，全部修完之前别中途停下来", "/goal"),
        ("主任务继续跑，顺便问一句刚才那个锁函数在哪个文件里定义？", "/btw"),
    ],
)
def test_positive_slash_hints(prompt: str, expected_slash: str):
    decision = HarnessNecessityGate().evaluate(prompt)
    assert decision.action == "slash_hint"
    assert decision.recommended_slash == expected_slash


def test_high_order_task_with_micro_word_not_dropped():
    decision = HarnessNecessityGate().evaluate("跨多天重构这几十个文件并补充注释")
    assert decision.action == "slash_hint"
    assert decision.recommended_slash == "/teamwork"


def test_pre_invocation_handles_non_dict_payload_safely():
    assert build_pre_invocation_response(None) == {}  # type: ignore[arg-type]
    assert build_pre_invocation_response("bad") == {}  # type: ignore[arg-type]


def test_bloat_guard_glob_bom_and_yaml_list(tmp_path: Path):
    proj = tmp_path / "glob_bom_list"
    rules_dir = proj / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "ui.md").write_text(
        "\ufeff---\ntrigger: glob\nglobs:\n  - \"*.tsx\"\n  - \"*.css\"\n---\n# UI\n",
        encoding="utf-8",
    )
    res = BloatGuard(workspace_dir=proj).check_project(proj)
    assert res["passed"] is True
    assert res["metrics"]["always_on_bytes"] == 0


# ---------------------------------------------------------------------------
# 3. PreInvocation 缓存保护与反僵化协议
# ---------------------------------------------------------------------------
def test_pre_invocation_short_circuits_on_subsequent_invocations():
    t0 = time.perf_counter()
    res = build_pre_invocation_response(
        {
            "invocationNum": 2,
            "lastUserInput": "全仓扫描 8 个桌面工程的 hooks.json 和 STATE.md，逐个检查漂移并汇总表格",
        }
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert res == {}
    assert elapsed_ms < 15.0


def test_pre_invocation_returns_empty_on_none_action():
    res = build_pre_invocation_response(
        {
            "invocationNum": 1,
            "lastUserInput": "帮我审计一下 file_lock.py 这 50 行代码",
        }
    )
    assert res == {}


def test_pre_invocation_returns_empty_in_subagent_environment():
    with patch("agy_builder.global_hook_engine.is_subagent_environment", return_value=True):
        res = build_pre_invocation_response(
            {
                "invocationNum": 1,
                "lastUserInput": "全仓扫描 8 个桌面工程的 hooks.json 和 STATE.md，逐个检查漂移并汇总表格",
            }
        )
    assert res == {}


def test_pre_invocation_payload_contract_and_anti_rigidity_wording():
    res = build_pre_invocation_response(
        {
            "invocationNum": 1,
            "lastUserInput": "这个异步状态机并发死锁连撞两轮都没查清根因，帮我深度排查",
        }
    )
    assert "injectSteps" in res
    step = res["injectSteps"][0]
    sys_msg = step["systemMessage"]["systemMessage"]
    assert any(k in sys_msg for k in ("轻量参考", "自主判断", "不强制"))
    assert "metadata" not in step["systemMessage"]
    assert "/boost" in sys_msg


# ---------------------------------------------------------------------------
# 4. Rules 4 档门禁与 BloatGuard 升级断言
# ---------------------------------------------------------------------------
def test_rule_config_supports_four_triggers_and_metadata():
    rc = RuleConfig(
        id="ui-design",
        title="UI Design",
        trigger="glob",
        content="# UI",
        description="Frontend rule",
        globs="*.tsx, *.css",
    )
    assert rc.trigger == "glob"
    assert rc.description == "Frontend rule"
    assert rc.globs == "*.tsx, *.css"


def test_bloat_guard_glob_rule_valid_and_zero_always_on_bytes(tmp_path: Path):
    proj = tmp_path / "glob_ok"
    rules_dir = proj / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "ui.md").write_text(
        "---\ntrigger: glob\nglobs: \"*.tsx, *.css\"\ndescription: \"UI\"\n---\n# UI Rules\n" + ("a" * 1200),
        encoding="utf-8",
    )
    res = BloatGuard(workspace_dir=proj).check_project(proj)
    assert res["passed"] is True
    assert res["metrics"]["always_on_bytes"] == 0


def test_bloat_guard_glob_missing_globs_fails(tmp_path: Path):
    proj = tmp_path / "glob_missing"
    rules_dir = proj / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "ui.md").write_text(
        "---\ntrigger: glob\ndescription: \"missing globs\"\n---\n# UI\n",
        encoding="utf-8",
    )
    res = BloatGuard(workspace_dir=proj).check_project(proj)
    assert res["passed"] is False
    assert any("glob" in v.lower() for v in res["violations"])


@pytest.mark.parametrize("bad_trigger", ["alwaysOn", "modelDecision", "invalid_mode"])
def test_bloat_guard_invalid_camel_or_unknown_trigger_fails(tmp_path: Path, bad_trigger: str):
    proj = tmp_path / f"bad_{bad_trigger}"
    rules_dir = proj / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "bad.md").write_text(
        f"---\ntrigger: {bad_trigger}\n---\n# Bad\n",
        encoding="utf-8",
    )
    res = BloatGuard(workspace_dir=proj).check_project(proj)
    assert res["passed"] is False


def test_bloat_guard_single_rule_over_24kb_fails(tmp_path: Path):
    proj = tmp_path / "rule_24kb"
    rules_dir = proj / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "huge.md").write_text(
        "---\ntrigger: manual\n---\n" + ("x" * 24050),
        encoding="utf-8",
    )
    res = BloatGuard(workspace_dir=proj).check_project(proj)
    assert res["passed"] is False


# ---------------------------------------------------------------------------
# 5. CLI 与 Stitch 选装注册表断言
# ---------------------------------------------------------------------------
def test_gatekeeper_cli_harness_eval(capsys):
    rc = gatekeeper.main(["harness-eval", "全仓扫描 8 个工程的漂移并汇总"])
    assert rc == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["action"] == "workflow"
    assert data["recommended_tool"] == "run_workflow"


def test_stitch_mcp_registered_but_opt_in_only():
    assert "stitch" in AVAILABLE_MCPS
    starter = PROJECT_TEMPLATES["universal-agent-starter"]
    assert "stitch" not in starter.default_mcp


# ---------------------------------------------------------------------------
# 6. Z 轴网页外脑分流路由 (web_offload)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "prompt",
    [
        "帮我把这份 60 页招标规范 PDF 预拆解并提取结构化清单",
        "翻一下前 30 章旧稿核对伏笔时间线，并做一下卡文反转脑暴",
        "先别改代码，帮我做一次全局架构体检与评级",
    ],
)
def test_positive_web_offload_routing(prompt: str):
    decision = HarnessNecessityGate().evaluate(prompt)
    assert decision.action == "web_offload"
    assert decision.recommended_tool == "agy-web-mcp"
    res = build_pre_invocation_response({"invocationNum": 1, "lastUserInput": prompt})
    assert "injectSteps" in res
    sys_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "接外脑球" in sys_msg
    assert any(k in sys_msg for k in ("自主判断", "不强制"))


@pytest.mark.parametrize(
    "prompt",
    [
        "帮我通读一下整个项目，看看架构哪里别扭，先别动代码",
        "这几个模块之间来回调用我理不清了，帮我顺一遍链路找找根因",
        "帮我把前面写的大纲和设定集都核对一遍，看看有没有前后矛盾吃书的地方",
        "先别急着写代码，帮我把这两套方案的利弊和改动面盘清楚",
        "这堆日志太长了，帮我过一遍拎出重点和问题清单",
    ],
)
def test_positive_web_offload_colloquial_routing(prompt: str):
    decision = HarnessNecessityGate().evaluate(prompt)
    assert decision.action == "web_offload", f"口语化外脑分流漏判: {prompt!r} -> {decision.to_dict()}"
    assert decision.recommended_tool == "agy-web-mcp"


@pytest.mark.parametrize(
    "prompt",
    [
        "接外脑球",
        "收外脑方案",
        "按外脑刚给的补丁落地",
        "把这几个文件里的拼写错误修一下",
        "查一下这几个文件里 config 在哪定义",
        "聊聊整个项目架构应该怎么演进",
        "帮我看看这个报错怎么修",
    ],
)
def test_web_offload_negative_receive_and_micro(prompt: str):
    decision = HarnessNecessityGate().evaluate(prompt)
    assert decision.action == "none", f"外脑分流误触发: {prompt!r} -> {decision.to_dict()}"