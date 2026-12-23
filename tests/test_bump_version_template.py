"""Unit tests for universal SPEC-41 bump_version_template.py and release workflow template."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_SCRIPT = REPO_ROOT / "agy_builder" / "templates" / "bump_version_template.py"
WORKFLOW_TEMPLATE = REPO_ROOT / "agy_builder" / "templates" / "release_on_tag_workflow.yml"

_SPEC = importlib.util.spec_from_file_location("bump_version_template", TEMPLATE_SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)


def test_semver_parse_and_reject_build_suffix() -> None:
    v = _MOD.SemVer.parse("v0.5.0-beta.2")
    assert (v.major, v.minor, v.patch, v.pre_label, v.pre_num) == (0, 5, 0, "beta", 2)
    assert v.core == "0.5.0"
    assert v.is_prerelease is True
    with pytest.raises(ValueError):
        _MOD.SemVer.parse("0.1.0-beta.68-b191")


def test_commit_classification_and_next_version_rules() -> None:
    assert _MOD.determine_bump_from_commits([("docs: update", ""), ("test: add", "")]) == "none"
    assert _MOD.determine_bump_from_commits([("fix(core): race", ""), ("chore: lint", "")]) == "patch"
    assert _MOD.determine_bump_from_commits([("feat: add cli", ""), ("fix: typo", "")]) == "minor"
    assert _MOD.determine_bump_from_commits([("feat!: drop v1", "")]) == "major"
    assert _MOD.determine_bump_from_commits([("refactor: api", "BREAKING CHANGE: schema")]) == "major"

    cur_beta = _MOD.SemVer.parse("0.1.0-beta.7")
    assert str(_MOD.compute_next_version(cur_beta, "graduate")) == "0.1.0"
    assert str(_MOD.compute_next_version(cur_beta, "patch", prerelease="beta")) == "0.1.0-beta.8"
    assert str(_MOD.compute_next_version(_MOD.SemVer.parse("0.5.0"), "major")) == "0.6.0"
    assert str(_MOD.compute_next_version(_MOD.SemVer.parse("0.5.0"), "major", promote_major_from_zero=True)) == "1.0.0"


def test_read_and_write_pyproject_package_json_and_version_file(tmp_path: Path) -> None:
    # pyproject.toml
    py_repo = tmp_path / "py_repo"
    py_repo.mkdir()
    pyproject = py_repo / "pyproject.toml"
    pyproject.write_text('[project]\nname = "demo"\nversion = "0.5.0"\n', encoding="utf-8")
    assert _MOD.detect_version_file(py_repo) == pyproject
    assert _MOD.read_version_from_file(pyproject) == "0.5.0"
    _MOD.write_version_to_file(pyproject, "0.6.0")
    assert _MOD.read_version_from_file(pyproject) == "0.6.0"

    # package.json
    node_repo = tmp_path / "node_repo"
    node_repo.mkdir()
    pkg = node_repo / "package.json"
    pkg.write_text('{\n  "name": "demo",\n  "version": "1.2.3"\n}\n', encoding="utf-8")
    assert _MOD.detect_version_file(node_repo) == pkg
    _MOD.write_version_to_file(pkg, "1.3.0")
    assert _MOD.read_version_from_file(pkg) == "1.3.0"

    # plain VERSION + XcodeGen project.yml
    ios_repo = tmp_path / "ios_repo"
    ios_repo.mkdir()
    ver_file = ios_repo / "VERSION"
    ver_file.write_text("0.2.0-beta.1\n", encoding="utf-8")
    proj = ios_repo / "project.yml"
    proj.write_text(
        'targets:\n  DemoApp:\n    settings:\n      base:\n        MARKETING_VERSION: "0.1.0"\n',
        encoding="utf-8",
    )
    assert _MOD.detect_version_file(ios_repo) == ver_file
    _MOD.write_version_to_file(ver_file, "0.2.0")
    assert _MOD.read_version_from_file(ver_file) == "0.2.0"
    assert _MOD.sync_project_yml_marketing_version(proj, "DemoApp", "0.2.0") is True
    assert 'MARKETING_VERSION: "0.2.0"' in proj.read_text(encoding="utf-8")


def test_templates_contain_no_private_app_hardcoding() -> None:
    script_text = TEMPLATE_SCRIPT.read_text(encoding="utf-8").lower()
    workflow_text = WORKFLOW_TEMPLATE.read_text(encoding="utf-8").lower()
    for forbidden in ("glassmpv", "glassmusic", "cineplayer", "pg-tune"):
        assert forbidden not in script_text
        assert forbidden not in workflow_text
    assert "--generate-notes" in workflow_text
    assert "--prerelease" in workflow_text
