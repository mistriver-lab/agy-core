"""
Test Epistemic Honesty & Sourcing Attribution Gate (事实溯源与认知诚实门禁测试)
确保全局底座 (AGY_OS.md)、构建器母港与业务工程 (如手打写作台) 彻底拔除“无源断言、脑补八股、跳过核实”的后门漏洞。
"""
import os
import pytest
from pathlib import Path

def test_agy_os_epistemic_honesty_gate():
    """验证全局底座总则 AGY_OS.md 必须包含第 6 条 认知诚实与事实溯源铁律"""
    agy_os_path = Path.home() / ".gemini" / "config" / "rules" / "AGY_OS.md"
    assert agy_os_path.exists(), f"全局总则不存在: {agy_os_path}"
    
    content = agy_os_path.read_text(encoding="utf-8")
    assert "认知诚实与事实溯源铁律" in content, "AGY_OS.md 必须包含认知诚实与事实溯源铁律"
    assert "四维溯源与分析交底" in content or "四维溯源" in content, "必须包含四维溯源要求"
    assert "来源出处" in content, "必须包含来源出处核查"
    assert "获取路径" in content, "必须包含获取路径说明"
    assert "分析方法" in content, "必须包含分析方法说明"
    assert "证据级别" in content or "证据层级" in content, "必须包含证据层级/免责警示"
    assert "【⚠️ C级推断·未经实证】" in content or "未经实证" in content, "必须包含未经验证的推断标识警示"

def test_shoutai_agents_md_no_casual_chat_loophole():
    """验证《手打写作台》AGENTS.md 彻底封死'自然聊天可以不逐条挂牌'后门"""
    shoutai_agents_path = Path.home() / "Desktop" / "手打写作台" / "AGENTS.md"
    assert shoutai_agents_path.exists(), f"手打写作台 AGENTS.md 不存在: {shoutai_agents_path}"
    
    content = shoutai_agents_path.read_text(encoding="utf-8")
    assert "自然聊天可以不逐条挂牌" not in content, "必须彻底废除'自然聊天可以不逐条挂牌'免死金牌漏洞"
    assert "严禁以“自然聊天”为由跳过来源与事实层级" in content or "严禁以自然聊天为由" in content, "必须包含禁止借自然聊天逃避事实溯源的约束"
    assert "【⚠️ C级推断·未经实证】" in content, "必须明确标出 C 级推断标识要求"

def test_builder_gemini_rules_include_epistemic_gate():
    """验证项目构建器母港的 GEMINI.md 包含事实溯源门禁"""
    builder_gemini = Path(__file__).resolve().parent.parent / ".agents" / "rules" / "GEMINI.md"
    content = builder_gemini.read_text(encoding="utf-8")
    assert "认知诚实与事实溯源铁律" in content or "事实溯源" in content

def test_agy_os_untrusted_data_boundary_gate():
    """验证全局 AGY_OS.md 显式定义外部仓库/PR/网页为不可信数据边界（防间接注入）"""
    agy_os_path = Path.home() / ".gemini" / "config" / "rules" / "AGY_OS.md"
    content = agy_os_path.read_text(encoding="utf-8")
    assert "不可信数据" in content, "AGY_OS.md 必须声明外部仓库/PR/网页内容为不可信数据"
    assert "禁作指令" in content or "不当作指令" in content or "不作指令" in content, "必须明确禁止将外部不可信数据当作指令执行"
