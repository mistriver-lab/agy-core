"""
Tests for Fleet Retrofit & New Project Scaffolding Epistemic Governance
验证旧工程升级 (arm_app) 增量自动补齐认知诚实门禁，以及新工程生成器 (generator.py) 出厂标配 Rule 8。
"""
import pytest
import shutil
from pathlib import Path
from agy_builder.snapshot_manager import SnapshotManager
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.models import ProjectBuildConfig


pytestmark = pytest.mark.fleet
def test_arm_app_retrofits_epistemic_rule(tmp_path):
    """验证 arm_app 为旧工程平滑补齐 GEMINI.md 中的认知溯源铁律"""
    test_project = tmp_path / "mock_legacy_app"
    test_project.mkdir()
    rules_dir = test_project / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    
    # 模拟一个没有 Rule 8 的旧版 GEMINI.md
    old_gemini = rules_dir / "GEMINI.md"
    old_gemini.write_text("# 旧项目规则\n## 1. 业务逻辑\n", encoding="utf-8")
    
    res = SnapshotManager.arm_app(str(test_project), description="测试升级")
    assert res["snapshot_id"].startswith("snap_")
    
    # 验证补齐了认知诚实铁律
    updated_content = old_gemini.read_text(encoding="utf-8")
    assert "认知诚实与事实溯源铁律" in updated_content
    assert "【⚠️ C级推断·未经实证】" in updated_content

def test_new_project_scaffolding_includes_epistemic_rule(tmp_path):
    """验证新项目脚手架出厂即带 Rule 8 认知诚实与事实溯源铁律"""
    config = ProjectBuildConfig(
        project_name="fresh_armored_app",
        output_dir=str(tmp_path),
        template_id="universal-agent-starter"
    )
    generator = AntigravityProjectGenerator(config)
    report = generator.generate()
    
    scaffold_dir = tmp_path / "fresh_armored_app"
    gemini_rule = scaffold_dir / ".agents" / "rules" / "GEMINI.md"
    assert gemini_rule.exists()
    
    rule_content = gemini_rule.read_text(encoding="utf-8")
    assert "## 8. 认知诚实与事实溯源铁律" in rule_content
    assert "【⚠️ C级推断·未经实证】" in rule_content
    assert "强制四维溯源交底" in rule_content

    # 验证出厂即带回退装甲、断点续存中枢与冒烟测试套件
    assert (scaffold_dir / ".agents" / "rollback.py").exists()
    assert (scaffold_dir / "STATE.md").exists()
    assert (scaffold_dir / "pytest.ini").exists()
    assert (scaffold_dir / "tests" / "test_smoke.py").exists()


def test_arm_app_does_not_rebound_slim_gemini_md(tmp_path):
    """验证 arm_app 对已具备 frontmatter (trigger: always_on) 的精简版 GEMINI.md 不会重复塞入旧版第 8/9 节导致体积反弹"""
    test_project = tmp_path / "slim_modern_app"
    test_project.mkdir()
    rules_dir = test_project / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    slim_gemini = rules_dir / "GEMINI.md"
    original_text = (
        "---\ntrigger: always_on\n---\n"
        "# 精简业务规则\n"
        "## 0. JIT 懒加载与事件驱动唤醒\n- 按需加载。\n"
        "## 1. 核心约束\n保持精简。\n"
    )
    slim_gemini.write_text(original_text, encoding="utf-8")

    SnapshotManager.arm_app(str(test_project), description="测试防反弹")
    updated_text = slim_gemini.read_text(encoding="utf-8")
    assert updated_text == original_text
    assert "## 8. 认知诚实与事实溯源铁律" not in updated_text
    assert "## 9. 业务沙箱边界与底层修复母港唯一性" not in updated_text
