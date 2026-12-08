"""
测试 NamingScout 双轨命名与意图选词引擎 (tests/test_naming_scout.py)
"""

import json
import pytest
from agy_builder.naming_scout import NamingScout, NamingProposal
from agy_builder.gatekeeper import main as gatekeeper_main

pytestmark = pytest.mark.slow


def test_naming_scout_novel_domain():
    """测试网文剧本领域命名推理与动宾拆解。"""
    scout = NamingScout()
    proposal = scout.analyze("长篇小说批量多集短剧剧本连续切片")

    assert proposal.domain == "writing.novel"
    assert proposal.verb == "slice"
    assert proposal.noun == "script"
    assert proposal.modifier == "batch"
    assert proposal.slug == "batch-script-slicer"
    assert proposal.snake_slug == "batch_script_slicer"
    assert proposal.pascal_name == "BatchScriptSlicer"
    assert "剧本" in proposal.display_name
    assert "切片" in proposal.display_name
    assert len(proposal.triggers_zh) > 0
    assert len(proposal.triggers_en) > 0
    assert len(proposal.shortcuts) > 0


def test_naming_scout_video_domain():
    """测试多媒体视频领域高光提取命名推理。"""
    scout = NamingScout()
    proposal = scout.analyze("野外生存视频画面高光提取")

    assert proposal.domain == "media.video"
    assert proposal.verb == "extract"
    assert proposal.noun == "highlight"
    assert proposal.slug == "highlight-extractor"
    assert "高光" in proposal.display_name
    assert "提取" in proposal.display_name


def test_naming_scout_infra_cad_domain():
    """测试电网基建 CAD 拓扑审计命名推理。"""
    scout = NamingScout()
    proposal = scout.analyze("CAD施工图电网拓扑破损排查审计")

    assert proposal.domain == "infra.cad"
    assert proposal.verb == "audit"
    assert proposal.noun in ["cad", "topology"]
    assert "auditor" in proposal.slug
    assert "审计" in proposal.display_name or "排查" in proposal.display_name


def test_naming_scout_agent_system_domain():
    """测试智能体系统运维领域遥测巡检推理。"""
    scout = NamingScout()
    proposal = scout.analyze("智能体全域健康巡航与故障遥测黑匣子")

    assert proposal.domain == "system.agent"
    assert proposal.verb in ["patrol", "process"]
    assert len(proposal.all_triggers) >= 5


def test_naming_scout_pinyin_shortcut():
    """测试拼音首字母启发式生成。"""
    scout = NamingScout()
    shortcuts = scout.generate_pinyin_shortcut(["短剧剧本", "高光提取", "拓扑审计"])
    assert "djjb" in shortcuts
    assert "ggtq" in shortcuts
    assert "tpsj" in shortcuts


def test_naming_proposal_payload_generation():
    """测试子代理载荷与技能 Frontmatter 生成。"""
    scout = NamingScout()
    proposal = scout.analyze("长篇小说短剧剧本切片")

    subagent_payload = proposal.to_subagent_payload()
    assert isinstance(subagent_payload, dict)
    assert subagent_payload["name"] == proposal.slug
    assert subagent_payload["role"] == proposal.role
    assert "enable_write_tools" in subagent_payload
    assert "enable_mcp_tools" in subagent_payload

    skill_yaml = proposal.to_skill_frontmatter()
    assert skill_yaml.startswith("---\nname: ")
    assert f"name: {proposal.slug}\n" in skill_yaml
    assert "description: " in skill_yaml
    assert "---\n" in skill_yaml

    dashboard = proposal.render_dashboard()
    assert "机器标识层" in dashboard
    assert "母语呈现层" in dashboard
    assert "意图触发层" in dashboard


def test_naming_scout_general_fallback():
    """测试未知输入优雅回退到通用工具。"""
    scout = NamingScout()
    proposal = scout.analyze("未知神秘特殊任务")
    assert proposal.domain == "general.tool"
    assert proposal.slug is not None
    assert len(proposal.slug) > 0


def test_gatekeeper_cli_name_text_mode(capsys):
    """测试 gatekeeper name 命令行默认 text 输出。"""
    exit_code = gatekeeper_main(["name", "小说剧本断章切片", "--format", "text"])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "AGY-OS 双轨命名与意图选词引擎" in captured.out
    assert "机器标识层" in captured.out


def test_gatekeeper_cli_name_json_mode(capsys):
    """测试 gatekeeper name --format json 输出。"""
    exit_code = gatekeeper_main(["name", "小说剧本断章切片", "--format", "json"])
    assert exit_code == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert "identity" in data
    assert "presentation" in data
    assert "triggers" in data


def test_gatekeeper_cli_name_subagent_mode(capsys):
    """测试 gatekeeper name --format subagent 输出。"""
    exit_code = gatekeeper_main(["name", "视频高光提取", "--format", "subagent"])
    assert exit_code == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert "name" in data
    assert "role" in data
    assert "description" in data


def test_gatekeeper_cli_name_skill_mode(capsys):
    """测试 gatekeeper name --format skill 输出。"""
    exit_code = gatekeeper_main(["name", "视频高光提取", "--format", "skill"])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("---\nname: ")
