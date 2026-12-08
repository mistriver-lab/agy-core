"""
测试驱动验证 (TDD): 检验并重现技能盲拷污染、规则宏语法偏差与物理回执门禁
"""
import pytest
import shutil
import tempfile
from pathlib import Path
from agy_builder.models import ProjectBuildConfig
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.expert_engine import ExpertHarmonizer

pytestmark = pytest.mark.slow

# 拟从 agy_builder 导入尚未实现的 SkillSanitizer
try:
    from agy_builder.skill_sanitizer import SkillSanitizer
except ImportError:
    SkillSanitizer = None

@pytest.fixture
def temp_workspace():
    tmp_dir = tempfile.mkdtemp(prefix="test_sanitizer_")
    yield Path(tmp_dir)
    shutil.rmtree(tmp_dir, ignore_errors=True)

def test_skill_contamination_detection():
    """测试当技能中包含高武残余词汇与过时字数时，必须准确判定为污染并列出冲突点"""
    assert SkillSanitizer is not None, "SkillSanitizer 模块必须存在"
    
    contaminated_skill = """---
name: novel-100-human-writing
description: 小说去AI技能
---
## 规则
1. 字数控制：严格 2,050 ~ 2,250 字。
2. 设定：成数仅限苏白内心，凡胎一至九重，操场抱团暗流。
"""
    project_context = {
        "domain": "creative",
        "genre": "chaebol_romance",
        "protagonist": "沈知念",
        "target_word_count": "2,400 ~ 2,800 字"
    }

    report = SkillSanitizer.detect_contamination(contaminated_skill, project_context)
    assert report["is_contaminated"] is True
    assert "苏白" in str(report["conflicts"])
    assert "凡胎" in str(report["conflicts"])
    assert "字数指标脱节" in str(report["conflicts"])

def test_skill_sanitizer_cleans_contamination():
    """测试清洗器能将言情技能自动重塑为符合当前工程设定且字数匹配（2,400~2,800）的纯净技能"""
    assert SkillSanitizer is not None, "SkillSanitizer 模块必须存在"

    contaminated_skill = """---
name: novel-100-human-writing
description: 小说去AI技能
---
## 规则
1. 字数控制：严格 2,050 ~ 2,250 字。
2. 设定：成数仅限苏白内心，凡胎一至九重，操场抱团暗流。
"""
    project_context = {
        "domain": "creative",
        "genre": "chaebol_romance",
        "protagonist": "沈知念",
        "target_word_count": "2,400 ~ 2,800 字"
    }

    clean_skill = SkillSanitizer.sanitize(contaminated_skill, project_context)
    assert "苏白" not in clean_skill
    assert "凡胎" not in clean_skill
    assert "2,400 ~ 2,800 字" in clean_skill
    assert "沈知念" in clean_skill or "豪门" in clean_skill

def test_generator_emits_standard_macro_inlining(temp_workspace):
    """测试 generator 生成的 GEMINI.md 必须符合 @[label](path) 标准 Markdown 链接宏语法"""
    config = ProjectBuildConfig(
        project_name="macro_test_app",
        template_id="universal-agent-starter",
        gemini_model="gemini-3.8-flash-thinking",
        output_dir=str(temp_workspace),
        auto_verify=False
    )
    generator = AntigravityProjectGenerator(config)
    res = generator.generate()
    assert res["status"] == "success"

    gemini_file = temp_workspace / "macro_test_app" / ".agents" / "rules" / "GEMINI.md"
    content = gemini_file.read_text(encoding="utf-8")
    
    # 核心断言：必须采用官方标准的 @[label](path) 链接宏语法
    assert "@[coding-style](.agents/rules/coding-style.md)" in content, "必须使用标准 @[label](path) 宏内联"
    assert "@[security](.agents/rules/security.md)" in content, "必须使用标准 @[label](path) 宏内联"
    assert "@[adaptive-model-protocol](.agents/rules/adaptive-model-protocol.md)" in content, "必须使用标准 @[label](path) 宏内联"
    # TOKEN_GUARD 已由全局底座统一承载，新工程不再生成本地 include 宏避免悬空引用
    assert "TOKEN_GUARD" not in content, "本地规则不再包含冗余 TOKEN_GUARD 内联"

def test_harmonizer_upgrades_legacy_macro_syntax(temp_workspace):
    """测试巡航治理能够将存量工程的裸 @path 升级为标准的 @[label](path) 宏语法"""
    proj_dir = temp_workspace / "legacy_macro_app"
    rdir = proj_dir / ".agents" / "rules"
    rdir.mkdir(parents=True, exist_ok=True)
    
    legacy_gemini = """---
trigger: always_on
---
# legacy_macro_app
## 1. 规则
@.agents/rules/coding-style.md
@.agents/rules/security.md
@.agents/rules/TOKEN_GUARD.md
"""
    (rdir / "GEMINI.md").write_text(legacy_gemini, encoding="utf-8")

    res = ExpertHarmonizer.harmonize_project(proj_dir)
    assert res["success"] is True

    updated_content = (rdir / "GEMINI.md").read_text(encoding="utf-8")
    assert "@[coding-style](.agents/rules/coding-style.md)" in updated_content
    assert "@[security](.agents/rules/security.md)" in updated_content
    assert "@[token-guard](.agents/rules/TOKEN_GUARD.md)" in updated_content
