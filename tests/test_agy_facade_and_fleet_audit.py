"""
AGY 门面契约、防冗余通用技能注入与只读舰队对齐体检测试套件
"""
import io
import inspect
import json
import os
import stat
from contextlib import redirect_stdout
from pathlib import Path

import agy
from agy_builder import gatekeeper
from agy_builder.fleet_patrol import audit_fleet_alignment
from agy_builder.templates_registry import AVAILABLE_SKILLS, LEGACY_GENERIC_SKILLS, PROJECT_TEMPLATES
from agy_builder.upgrader import ProjectUpgrader



import pytest
pytestmark = pytest.mark.fleet
def test_agy_facade_backward_compatible_contract():
    """锁死 agy 顶层公开 API 出口与核心函数参数签名，防止重构破坏下游项目"""
    required_exports = {
        "advise_for_app",
        "audit_fleet_alignment",
        "bus",
        "snapshot",
        "rollback",
        "verify",
        "verify_claims",
        "enable_crash_sentry",
        "MediaQAInspector",
        "convert_doc_to_markdown",
        "inspect_doc",
        "sync_memory",
        "recall_memory",
        "search_memory",
    }
    exported = set(agy.__all__)
    missing = required_exports - exported
    assert not missing, f"agy.__all__ 缺少核心公开导出: {missing}"
    for name in required_exports:
        assert hasattr(agy, name), f"agy 缺少属性: {name}"

    advise_params = list(inspect.signature(agy.advise_for_app).parameters.keys())
    assert advise_params == ["prompt", "files", "page_count", "default_tier", "escalate_reason"]

    audit_params = list(inspect.signature(agy.audit_fleet_alignment).parameters.keys())
    assert audit_params == ["fleet_dir"]

    advice = agy.advise_for_app("帮我改一个错别字")
    assert isinstance(advice, dict)
    assert advice.get("tier")
    assert advice.get("thinking_level")


def test_templates_and_upgrader_exclude_legacy_generic_skills(tmp_path):
    """验证模板默认技能与升级器不再向业务项目复制过时通用技能副本"""
    legacy_set = set(LEGACY_GENERIC_SKILLS)
    for tpl_id, tpl in PROJECT_TEMPLATES.items():
        overlap = legacy_set & set(tpl.default_skills)
        assert not overlap, f"模板 {tpl_id} 仍包含过时通用技能: {overlap}"

    app_dir = tmp_path / "demo_upgrade_app"
    app_dir.mkdir()
    (app_dir / ".agents" / "rules").mkdir(parents=True)
    (app_dir / ".agents" / "rules" / "GEMINI.md").write_text("# Demo\n", encoding="utf-8")

    upgrader = ProjectUpgrader(str(app_dir))
    res = upgrader.upgrade_to_gemini_3_8()
    assert res["status"] == "success"

    skills_dir = app_dir / ".agents" / "skills"
    existing_skills = {p.name for p in skills_dir.iterdir() if p.is_dir()} if skills_dir.exists() else set()
    assert not (legacy_set & existing_skills), f"升级器误注入了过时通用技能: {legacy_set & existing_skills}"


def _snapshot_tree(root: Path):
    return sorted(
        (str(p.relative_to(root)), p.stat().st_mtime_ns)
        for p in root.rglob("*")
    )


def test_audit_fleet_alignment_readonly_and_cli(tmp_path):
    """验证 fleet-audit 精准识别穿透引用、原版旧技能与魔改保护、venv 断链且绝对只读"""
    fleet_root = tmp_path / "fleet"
    fleet_root.mkdir()

    # 1. 完全对齐项目（脚手架引用、注释提及 agy_builder 与魔改版 generative-ui-expert 均不判漂移）
    aligned = fleet_root / "aligned_app"
    (aligned / ".agents" / "rules").mkdir(parents=True)
    (aligned / ".agents" / "rules" / "GEMINI.md").write_text("# 领域大脑\nline2\n", encoding="utf-8")
    (aligned / ".agents" / "skills" / "domain-helper").mkdir(parents=True)
    (aligned / ".agents" / "skills" / "domain-helper" / "SKILL.md").write_text("# Helper\n", encoding="utf-8")
    (aligned / ".agents" / "skills" / "generative-ui-expert").mkdir(parents=True)
    (aligned / ".agents" / "skills" / "generative-ui-expert" / "SKILL.md").write_text(
        "# 业务魔改版 Generative UI\n专属定制内容\n", encoding="utf-8"
    )
    (aligned / "STATE.md").write_text("# STATE\n", encoding="utf-8")
    (aligned / "src").mkdir()
    (aligned / "src" / "worker.py").write_text(
        "# 非 import 注释提及 agy_builder 不算穿透\nimport agy\n", encoding="utf-8"
    )
    (aligned / "manage.py").write_text("from agy_builder.telemetry_sentry import CrashTelemetrySentry\n", encoding="utf-8")
    (aligned / "scripts").mkdir()
    (aligned / "scripts" / "security_interceptor.py").write_text(
        "from agy_builder.dispatch_interceptor import evaluate_tool_call\n", encoding="utf-8"
    )

    # 2. 漂移项目（业务代码穿透 agy_builder + 混入未定制原版旧通用技能 security-auditor）
    drifted = fleet_root / "drifted_app"
    (drifted / ".agents" / "skills" / "security-auditor").mkdir(parents=True)
    raw_sec_md = AVAILABLE_SKILLS["security-auditor"].files["SKILL.md"].replace("\r\n", "\n").replace("\n", "\r\n")
    (drifted / ".agents" / "skills" / "security-auditor" / "SKILL.md").write_bytes(raw_sec_md.encode("utf-8"))
    (drifted / "STATE.md").write_text("# STATE\n", encoding="utf-8")
    (drifted / "scripts").mkdir()
    (drifted / "scripts" / "helper.py").write_text(
        "from agy_builder.model_orchestrator import advise_for_app\n", encoding="utf-8"
    )

    # 3. .venv 缺 agy_substrate.pth 项目
    broken_venv = fleet_root / "broken_venv_app"
    (broken_venv / ".agents" / "rules").mkdir(parents=True)
    (broken_venv / ".agents" / "rules" / "GEMINI.md").write_text("# App\n", encoding="utf-8")
    (broken_venv / ".venv" / "Lib" / "site-packages").mkdir(parents=True)
    (broken_venv / "STATE.md").write_text("# STATE\n", encoding="utf-8")

    # 4. 应被排除的基建目录与非反重力普通目录
    infra = fleet_root / "项目构建器"
    (infra / ".agents").mkdir(parents=True)
    plain = fleet_root / "plain_folder"
    plain.mkdir()

    before = _snapshot_tree(fleet_root)

    report = agy.audit_fleet_alignment(fleet_root)
    assert report["summary"]["total_apps"] == 3
    assert report["summary"]["aligned_apps"] == 1
    assert report["summary"]["drift_apps"] == 2
    assert report["summary"]["business_leak_apps"] == 1
    assert report["summary"]["legacy_skill_apps"] == 1
    assert report["summary"]["venv_broken_apps"] == 1

    by_name = {item["app_name"]: item for item in report["apps"]}
    assert by_name["aligned_app"]["status"] == "aligned"
    assert by_name["aligned_app"]["private_skills"] == ["domain-helper", "generative-ui-expert"]
    assert by_name["aligned_app"]["legacy_generic_skills"] == []
    assert by_name["aligned_app"]["agy_facade_files"] == ["src/worker.py"]
    assert set(by_name["aligned_app"]["scaffold_leaks"]) == {"manage.py", "scripts/security_interceptor.py"}
    assert by_name["aligned_app"]["business_leaks"] == []

    assert by_name["drifted_app"]["status"] == "drift"
    assert by_name["drifted_app"]["business_leaks"] == ["scripts/helper.py"]
    assert by_name["drifted_app"]["legacy_generic_skills"] == ["security-auditor"]
    assert set(by_name["drifted_app"]["drift_reasons"]) == {
        "business_agy_builder_leak",
        "legacy_generic_skills_present",
    }

    assert by_name["broken_venv_app"]["status"] == "drift"
    assert by_name["broken_venv_app"]["has_venv"] is True
    assert by_name["broken_venv_app"]["venv_has_agy_pth"] is False
    assert "venv_missing_agy_pth" in by_name["broken_venv_app"]["drift_reasons"]

    # CLI 验证 (--json)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = gatekeeper.main(["fleet-audit", "--dir", str(fleet_root), "--json"])
    assert rc == 0
    cli_report = json.loads(buf.getvalue())
    assert cli_report["summary"] == report["summary"]

    # 确认绝对只读，未改动任何文件或时间戳
    after = _snapshot_tree(fleet_root)
    assert before == after

    # 5. 验证安全清理器：删原版旧副本 + 打前置快照 + 物理保留魔改版 generative-ui-expert
    prune_aligned = ProjectUpgrader(str(aligned)).prune_unmodified_legacy_skills()
    assert prune_aligned["removed"] == []
    assert prune_aligned["preserved_customized"] == ["generative-ui-expert"]
    assert (aligned / ".agents" / "skills" / "generative-ui-expert" / "SKILL.md").exists()

    # 模拟 Windows 只读属性位目录与文件，验证 _rmtree_readonly_safe 能无报错清理
    ro_skill_dir = drifted / ".agents" / "skills" / "security-auditor"
    os.chmod(ro_skill_dir / "SKILL.md", stat.S_IREAD)
    os.chmod(ro_skill_dir, stat.S_IREAD)
    prune_drifted = ProjectUpgrader(str(drifted)).prune_unmodified_legacy_skills()
    assert prune_drifted["removed"] == ["security-auditor"]
    assert prune_drifted["snapshot_id"]
    assert not ro_skill_dir.exists()
