"""Unit tests for scripts/check_release_version.py (SPEC-41)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "check_release_version.py"
_SPEC = importlib.util.spec_from_file_location("check_release_version", SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def _write_repo(tmp_path: Path, version: str, changelog: str) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nname = "demo"\nversion = "{version}"\n',
        encoding="utf-8",
    )
    (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return tmp_path


def test_current_repo_passes_consistency_check() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    version = _MOD.extract_pyproject_version(repo_root / "pyproject.toml")
    assert version is not None
    assert _MOD.validate_release_version(repo_root, tag=f"v{version}") == []


def test_accepts_clean_prerelease_and_unreleased_heading(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        "0.6.0-beta.1",
        "# Changelog\n\n## [Unreleased]\n- wip\n\n## [0.6.0-beta.1]\n- beta\n",
    )
    assert _MOD.validate_release_version(repo, tag="v0.6.0-beta.1") == []


def test_rejects_nonstandard_prerelease_suffix(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        "0.1.0-beta.68-b191",
        "# Changelog\n\n## v0.1.0-beta.68-b191\n- messy\n",
    )
    errors = _MOD.validate_release_version(repo, tag="v0.1.0-beta.68-b191")
    assert any("Invalid SemVer" in err for err in errors)


def test_rejects_changelog_and_tag_mismatch(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        "0.5.1",
        "# Changelog\n\n## 🚀 v0.5.0 (2026-12-23)\n- old\n",
    )
    errors = _MOD.validate_release_version(repo, tag="v0.5.0")
    assert any("CHANGELOG.md top version" in err for err in errors)
    assert any("Release tag" in err for err in errors)


def test_rejects_tag_without_v_prefix(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        "0.5.0",
        "# Changelog\n\n## v0.5.0\n- ok\n",
    )
    errors = _MOD.validate_release_version(repo, tag="0.5.0")
    assert any("must start with 'v'" in err for err in errors)
