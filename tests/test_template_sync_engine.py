# -*- coding: utf-8 -*-
"""
SPEC-27 TemplateSyncEngine 专项单元测试套件
验证:
1. Copier 核心可用性与环境探测
2. 母版模板自动装配 (copier.yaml, answers_jinja, git tag)
3. 存量工程自动纳管 (adopt_project)
4. 端到端增量同步 (私有业务文件零损坏 + 上游新规则无损合入)
5. 冲突探测与 Dry-run 预演
"""
import os
import sys
import shutil
import tempfile
import subprocess
from pathlib import Path
import pytest

pytestmark = pytest.mark.slow

from agy_builder.template_sync_engine import (
    TemplateSyncEngine,
    STANDARD_COPIER_YAML,
    ANSWERS_FILENAME,
    ANSWERS_JINJA_FILENAME
)
from agy_builder.gatekeeper import AGYGatekeeper


@pytest.fixture
def sandbox_env():
    """提供沙箱环境，自动清理临时目录"""
    tmp_dir = Path(tempfile.mkdtemp(prefix="agy_test_template_sync_"))
    template_dir = tmp_dir / "mock_template"
    template_dir.mkdir(parents=True, exist_ok=True)
    
    # 初始化母版初始结构
    (template_dir / ".agents" / "rules").mkdir(parents=True, exist_ok=True)
    (template_dir / ".agents" / "rules" / "GEMINI.md").write_text(
        "# Base Rule\n- Rule 1: Always verify.\n", encoding="utf-8"
    )
    (template_dir / "README.md").write_text("# Project Template\nDefault Readme", encoding="utf-8")
    
    # 模拟下游业务工程 (包含历史已派生的 GEMINI.md 与私有业务计算逻辑)
    downstream_dir = tmp_dir / "mock_downstream"
    downstream_dir.mkdir(parents=True, exist_ok=True)
    (downstream_dir / ".agents" / "rules").mkdir(parents=True, exist_ok=True)
    (downstream_dir / ".agents" / "rules" / "GEMINI.md").write_text(
        "# Base Rule\n- Rule 1: Always verify.\n", encoding="utf-8"
    )
    (downstream_dir / "src").mkdir(parents=True, exist_ok=True)
    (downstream_dir / "src" / "business_calc.py").write_text(
        "def compute_profit():\n    return 4200000\n", encoding="utf-8"
    )

    yield {
        "root": tmp_dir,
        "template": template_dir,
        "downstream": downstream_dir
    }

    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_copier_installed():
    """测试 Copier 库在当前 Python 环境下可用"""
    assert TemplateSyncEngine.is_copier_installed() is True


def test_ensure_template_ready(sandbox_env):
    """测试母版模板自动装配 (注入配置文件与 Git 锚点)"""
    engine = TemplateSyncEngine(template_path=sandbox_env["template"])
    res = engine.ensure_template_ready(auto_commit=True)
    
    assert res["success"] is True
    assert (sandbox_env["template"] / "copier.yaml").exists()
    assert (sandbox_env["template"] / ANSWERS_JINJA_FILENAME).exists()
    assert (sandbox_env["template"] / ".git").exists()
    
    # 验证 git tag 是否包含 v1.0.0
    code, out = TemplateSyncEngine._run_git_cmd(sandbox_env["template"], ["tag"])
    assert code == 0
    assert "v1.0.0" in out


def test_adopt_project(sandbox_env):
    """测试存量工程自动纳管 (写入演进基线)"""
    engine = TemplateSyncEngine(template_path=sandbox_env["template"])
    engine.ensure_template_ready(auto_commit=True)

    downstream = sandbox_env["downstream"]
    assert engine.is_adopted(downstream) is False

    res = engine.adopt_project(downstream, project_name="MyTestApp")
    assert res["success"] is True
    assert engine.is_adopted(downstream) is True
    
    answers_file = downstream / ANSWERS_FILENAME
    assert answers_file.exists()
    content = answers_file.read_text(encoding="utf-8")
    assert "project_name: MyTestApp" in content


def test_sync_project_end_to_end(sandbox_env):
    """
    端到端实测：
    1. 模板创建 v1.0.0
    2. 下游纳管并植入私有核心业务代码
    3. 模板升级至 v1.1.0 (新增 Rule 999 与全新安全文件)
    4. 执行增量同步
    5. 断言：私有业务 100% 完好，上游新规 100% 合入，前置快照已捕获
    """
    engine = TemplateSyncEngine(template_path=sandbox_env["template"])
    engine.ensure_template_ready(auto_commit=True)

    downstream = sandbox_env["downstream"]
    # 下游纳管
    engine.adopt_project(downstream, project_name="DownstreamCore")
    
    # 记录下游私有业务代码的 MD5
    calc_file = downstream / "src" / "business_calc.py"
    original_calc_content = calc_file.read_text(encoding="utf-8")

    # 上游模板版本升级: 在 GEMINI.md 增加新规，并新增 SECURITY.md
    gemini_file = sandbox_env["template"] / ".agents" / "rules" / "GEMINI.md"
    gemini_file.write_text(
        "# Base Rule\n- Rule 1: Always verify.\n- Rule 999: Copier Incremental Sync Verified.\n",
        encoding="utf-8"
    )
    (sandbox_env["template"] / ".agents" / "rules" / "SECURITY.md").write_text(
        "# Security Armor Standard\nZero Intrusion\n", encoding="utf-8"
    )
    
    # 提交上游改动并打新 tag v1.1.0
    TemplateSyncEngine._run_git_cmd(sandbox_env["template"], ["add", "-A"])
    TemplateSyncEngine._run_git_cmd(sandbox_env["template"], ["commit", "-m", "feat: upgrade rules to v1.1.0"])
    TemplateSyncEngine._run_git_cmd(sandbox_env["template"], ["tag", "v1.1.0"])

    # 执行下游增量同步
    sync_res = engine.sync_project(downstream, dry_run=False, run_smoke=False)
    assert sync_res["success"] is True
    assert sync_res["conflicts_count"] == 0
    assert sync_res["snapshot_id"] is not None

    # 断言 1: 私有业务代码零损坏
    assert calc_file.exists()
    assert calc_file.read_text(encoding="utf-8") == original_calc_content

    # 断言 2: 上游新规则成功合入下游
    downstream_gemini = downstream / ".agents" / "rules" / "GEMINI.md"
    assert downstream_gemini.exists()
    assert "Rule 999: Copier Incremental Sync Verified" in downstream_gemini.read_text(encoding="utf-8")

    # 断言 3: 新增文件成功同步
    downstream_sec = downstream / ".agents" / "rules" / "SECURITY.md"
    assert downstream_sec.exists()
    assert "Zero Intrusion" in downstream_sec.read_text(encoding="utf-8")


def test_gatekeeper_cli_sync_template_dry_run(sandbox_env):
    """测试 gatekeeper sync-template CLI dry-run 模式"""
    gk = AGYGatekeeper(workspace_dir=sandbox_env["downstream"])
    engine = TemplateSyncEngine(template_path=sandbox_env["template"])
    engine.ensure_template_ready(auto_commit=True)
    engine.adopt_project(sandbox_env["downstream"])

    res = gk.sync_template(
        target=str(sandbox_env["downstream"]),
        template=str(sandbox_env["template"]),
        dry_run=True,
        run_smoke=False
    )
    assert res["success"] is True
    assert res["dry_run"] is True
