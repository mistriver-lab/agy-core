# -*- coding: utf-8 -*-
"""
验证跨工程继承标准规约（陷阱6与六阶工序）及新项目通用模板 Rule 11 的物理注入与生效测试
"""
import os
import pytest
from pathlib import Path
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.models import ProjectBuildConfig

def test_cross_project_inheritance_spec_content():
    """验证规约文档是否真实写入陷阱6与六阶工序"""
    spec_path = Path("docs/specs/cross_project_inheritance_and_derivation_standard.md")
    assert spec_path.exists(), "规约文档必须存在"
    content = spec_path.read_text(encoding="utf-8")
    
    # 验证陷阱 6 关键词
    assert "### 陷阱 6：纸面规约无门禁陷阱 (The Paper Spec & No-Gate Illusion)" in content
    assert "任何未被物理代码硬门禁包裹的规约，在长程执行中等同于未定义" in content
    assert "上层明确规约意图，底层必须 100% 编译为可执行的 Python 校验代码与物理硬门禁" in content
    
    # 验证陷阱 7 关键词
    assert "### 陷阱 7：空心化骨架与大模型自由放水陷阱 (The Hollow Skeleton & Macro-Prompting Trap)" in content
    assert "严禁任何单次 > 400 字的无约束长程扩写" in content
    assert "所有长章节必须强制以 22~30 个微段落插槽" in content
    
    # 验证七阶工序
    assert "基于旧工程孵化新工程的“七阶标准工序” (The 7-Stage Cloning SOP)" in content
    assert "Stage 4" in content
    assert "规约代码化与物理门禁装配" in content
    assert "Stage 5" in content
    assert "高熵母题库与微段落插槽装配" in content
    assert "tools/*_validator.py" in content

def test_universal_starter_scaffolding_rule11(tmp_path):
    """
    真实触发项目构建器脚手架生成器，在独立沙箱中创建 universal-agent-starter 工程，
    并物理检验生成的 .agents/rules/GEMINI.md 是否确实包含 Rule 11
    """
    proj_name = "test_verified_agent_proj"
    config = ProjectBuildConfig(
        project_name=proj_name,
        template_id="universal-agent-starter",
        output_dir=str(tmp_path),
        auto_verify=False  # 沙箱测试仅验证骨架与规则注入
    )
    generator = AntigravityProjectGenerator(config)
    res = generator.generate()
    
    assert res["status"] == "success"
    project_root = tmp_path / proj_name
    assert project_root.exists()
    
    # 物理定位并读取生成的 GEMINI.md
    gemini_rule_file = project_root / ".agents" / "rules" / "GEMINI.md"
    assert gemini_rule_file.exists(), "新工程必须生成 .agents/rules/GEMINI.md"
    
    rule_content = gemini_rule_file.read_text(encoding="utf-8")
    
    # 物理断言 Rule 11 是否真实存在
    assert "## 11. 核心业务流程代码化与物理硬门禁铁律 (Executable Workflow & Hard Gate Gate)" in rule_content
    assert "严禁纸面规约独走" in rule_content
    assert "工序必须代码化" in rule_content
    assert "质检必须门禁化" in rule_content
    assert "tools/*.py" in rule_content
    assert "Fail-Fast 物理阻断" in rule_content
