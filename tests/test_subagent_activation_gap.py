"""
测试驱动验证 (TDD): 检验并重现反重力 2.11+ 子代理激活断层
验证目标：
1. 验证 generator.py 生成的新工程必须自带包含 define_subagent 的 Rule 0 (运行时子代理动态激活铁律)
2. 验证 expert_engine.py 的 harmonize_project 必须自愈任何缺少 Rule 0 的业务工程，彻底废除硬编码过滤
"""
import pytest
import shutil
import tempfile
from pathlib import Path
from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.expert_engine import ExpertHarmonizer

pytestmark = pytest.mark.slow

@pytest.fixture
def temp_workspace():
    tmp_dir = tempfile.mkdtemp(prefix="test_subagent_gap_")
    yield Path(tmp_dir)
    shutil.rmtree(tmp_dir, ignore_errors=True)

def test_generator_output_contains_subagent_rule_0(temp_workspace):
    """验证新生成工程的 .agents/rules/GEMINI.md 必须包含 Rule 0 与 define_subagent 指令"""
    config = ProjectBuildConfig(
        project_name="test_novel_app",
        template_id="creative-novel-writer",
        gemini_model="gemini-3.8-flash-thinking",
        output_dir=str(temp_workspace),
        auto_verify=False
    )
    generator = AntigravityProjectGenerator(config)
    res = generator.generate()
    assert res["status"] == "success"

    gemini_rule_file = temp_workspace / "test_novel_app" / ".agents" / "rules" / "GEMINI.md"
    assert gemini_rule_file.exists(), "GEMINI.md 必须被创建"
    
    content = gemini_rule_file.read_text(encoding="utf-8")
    # 核心断言：必须包含运行时动态激活铁律与 define_subagent 工具指示
    assert "define_subagent" in content, "GEMINI.md 必须包含 define_subagent 工具指示"
    assert ("运行时子代理动态激活" in content) or ("Rule 0" in content), "GEMINI.md 必须包含 Rule 0 激活铁律"

def test_harmonize_project_fixes_missing_rule_0_for_business_apps(temp_workspace):
    """验证对缺少 Rule 0 的业务项目（非构建器标题），harmonize_project 必须能自愈修复并注入 Rule 0"""
    proj_dir = temp_workspace / "my_biz_app"
    proj_dir.mkdir(parents=True, exist_ok=True)
    
    rules_dir = proj_dir / ".agents" / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    
    # 模拟旧版 business 应用的 GEMINI.md，完全没有 Rule 0
    old_rule_content = """---
trigger: always_on
---
# my_biz_app - Antigravity 2.11+ 协作总则
## 1. 业务逻辑
普通任务执行
## 2. 子代理协同
强制派发给 writer
"""
    rule_file = rules_dir / "GEMINI.md"
    rule_file.write_text(old_rule_content, encoding="utf-8")
    
    # 添加一个小说章节文件以便领域推导为 creative
    src_dir = proj_dir / "chapters"
    src_dir.mkdir(parents=True, exist_ok=True)
    (src_dir / "001章.txt").write_text("第一章 龙王回归", encoding="utf-8")

    # 执行治理
    res = ExpertHarmonizer.harmonize_project(proj_dir)
    assert res["success"] is True

    # 验证修复后的 GEMINI.md
    updated_content = rule_file.read_text(encoding="utf-8")
    assert "define_subagent" in updated_content, "治理后必须包含 define_subagent 指令"
    assert ("运行时子代理动态激活" in updated_content) or ("Rule 0" in updated_content), "治理后必须包含 Rule 0"

def test_harmonize_fleet_injects_rule_0_across_multiple_apps(temp_workspace):
    """验证批量巡航能够为多个缺少 Rule 0 的工程集体补齐 Rule 0"""
    app1 = temp_workspace / "app1_novel"
    app2 = temp_workspace / "app2_tech"
    for app in [app1, app2]:
        app.mkdir(parents=True, exist_ok=True)
        rdir = app / ".agents" / "rules"
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "GEMINI.md").write_text("# Test App\n## 1. 简介\n内容", encoding="utf-8")

    results = ExpertHarmonizer.harmonize_fleet(desktop_dir=temp_workspace)
    assert len(results) == 2
    for app in [app1, app2]:
        content = (app / ".agents" / "rules" / "GEMINI.md").read_text(encoding="utf-8")
        assert "define_subagent" in content
        assert "运行时子代理动态激活" in content

