"""TDD tests for deterministic gatekeeper checkpoint (verify-then-commit with file isolation)."""
from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

from agy_builder.git_governor import create_checkpoint_commit
from agy_builder.commands import lifecycle


def _init_temp_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True, capture_output=True)
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "b.py").write_text("y = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "chore: init"], cwd=repo, check=True, capture_output=True)
    return repo


def test_checkpoint_commit_isolates_specified_files(tmp_path: Path):
    repo = _init_temp_repo(tmp_path)
    (repo / "a.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")

    res = create_checkpoint_commit(
        repo,
        "fix: update a only",
        files=["a.py"],
        require_conventional=True,
    )
    assert res["committed"] is True
    assert res["commit_sha"]

    # b.py must remain dirty in working tree (not swept into commit)
    st = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True, check=True)
    assert "b.py" in st.stdout
    assert "a.py" not in st.stdout


def test_checkpoint_commit_blocks_non_conventional_message(tmp_path: Path):
    repo = _init_temp_repo(tmp_path)
    (repo / "a.py").write_text("x = 2\n", encoding="utf-8")

    res = create_checkpoint_commit(
        repo,
        "update something",
        files=["a.py"],
        require_conventional=True,
    )
    assert res["committed"] is False
    assert res["blocked"] is True
    assert res["reason"] == "invalid_commit_message"


def test_checkpoint_commit_blocks_sensitive_files(tmp_path: Path):
    repo = _init_temp_repo(tmp_path)
    (repo / ".env").write_text("SECRET=123\n", encoding="utf-8")

    res = create_checkpoint_commit(
        repo,
        "chore: add env",
        files=[".env"],
        require_conventional=True,
    )
    assert res["committed"] is False
    assert res["blocked"] is True
    assert res["reason"] == "sensitive_files_detected"


def test_cli_checkpoint_aborts_when_verify_fails(tmp_path: Path):
    repo = _init_temp_repo(tmp_path)
    (repo / "a.py").write_text("x = 2\n", encoding="utf-8")

    fake_gk = MagicMock()
    fake_gk._resolve_target_dir.return_value = repo
    fake_gk.run_smoke_verification.return_value = {"success": False, "badge": "FAIL"}

    args = MagicMock(
        message="fix: should not commit on red",
        files=["a.py"],
        all_files=False,
        target=None,
        json=True,
    )
    rc = lifecycle.dispatch("checkpoint", args, fake_gk, argv=["checkpoint"])
    assert rc == 1
    st = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True, check=True)
    assert "a.py" in st.stdout
