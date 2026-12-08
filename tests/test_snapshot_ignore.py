# -*- coding: utf-8 -*-
"""Tests for .snapshotignore support in SnapshotManager and standalone manage.py template."""
import importlib.util
import json
import os
import py_compile
import sys
import time
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agy_builder.snapshot_manager as snapshot_manager_mod
from agy_builder.embedded_manager import get_manage_py_content
from agy_builder.snapshot_manager import CACHEDIR_TAG_SIGNATURE, SnapshotManager


def _load_manage_module(manage_path: Path, mod_name: str):
    spec = importlib.util.spec_from_file_location(mod_name, str(manage_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_01_snapshot_manager_create_excludes_ignored_paths(tmp_path):
    """SnapshotManager.create_snapshot excludes .snapshotignore entries and keeps .snapshotignore."""
    (tmp_path / ".snapshotignore").write_text(
        "# comment\n/output/\nextracted_csg_media/\n*.bin\n/nested/cache/\n",
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('v1')\n", encoding="utf-8")
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "bid.docx").write_bytes(b"BIG_BID_CONTENT")
    (tmp_path / "extracted_csg_media").mkdir()
    (tmp_path / "extracted_csg_media" / "pic.png").write_bytes(b"PNG_DATA")
    (tmp_path / "dump.bin").write_bytes(b"RAW_BIN")
    (tmp_path / "nested" / "cache").mkdir(parents=True)
    (tmp_path / "nested" / "keep.txt").write_text("keep me", encoding="utf-8")
    (tmp_path / "nested" / "cache" / "junk.dat").write_bytes(b"JUNK")

    meta = SnapshotManager.create_snapshot(str(tmp_path), "snapshot ignore test")
    snap_dir = tmp_path / ".agents" / ".snapshots" / meta["snapshot_id"] / "backup"

    assert (snap_dir / ".snapshotignore").is_file()
    assert (snap_dir / "src" / "main.py").is_file()
    assert (snap_dir / "nested" / "keep.txt").is_file()

    assert not (snap_dir / "output").exists()
    assert not (snap_dir / "extracted_csg_media").exists()
    assert not (snap_dir / "dump.bin").exists()
    assert not (snap_dir / "nested" / "cache").exists()

    last_state = json.loads((tmp_path / ".agents" / ".snapshots" / ".last_state.json").read_text(encoding="utf-8"))
    assert "src/main.py" in last_state
    assert ".snapshotignore" in last_state
    assert "nested/keep.txt" in last_state
    assert all(not k.startswith("output/") for k in last_state)
    assert all(not k.startswith("extracted_csg_media/") for k in last_state)
    assert "dump.bin" not in last_state
    assert all(not k.startswith("nested/cache/") for k in last_state)


def test_02_snapshot_manager_restore_preserves_ignored_files(tmp_path):
    """SnapshotManager.restore_snapshot rolls back source files without deleting or rescuing ignored files."""
    (tmp_path / ".snapshotignore").write_text("/output/\n/nested/cache/\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("VERSION = 1\n", encoding="utf-8")
    (tmp_path / "nested" / "cache").mkdir(parents=True)
    (tmp_path / "nested" / "keep.txt").write_text("v1", encoding="utf-8")

    snap_v1 = SnapshotManager.create_snapshot(str(tmp_path), "v1 baseline")

    # Mutate tracked files and create/update ignored deliverables
    (tmp_path / "app.py").write_text("VERSION = 2\n", encoding="utf-8")
    (tmp_path / "nested" / "keep.txt").write_text("v2", encoding="utf-8")
    (tmp_path / "output").mkdir()
    important_doc = tmp_path / "output" / "important.docx"
    important_doc.write_bytes(b"CRITICAL_DELIVERABLE")
    nested_cached = tmp_path / "nested" / "cache" / "cached.bin"
    nested_cached.write_bytes(b"CACHED_DATA")

    res = SnapshotManager.restore_snapshot(str(tmp_path), snap_v1["snapshot_id"])
    assert res["success"] is True
    assert (tmp_path / "app.py").read_text(encoding="utf-8") == "VERSION = 1\n"
    assert (tmp_path / "nested" / "keep.txt").read_text(encoding="utf-8") == "v1"

    # Ignored files must remain intact in place and must NOT be moved to .orphaned_rescue
    assert important_doc.is_file()
    assert important_doc.read_bytes() == b"CRITICAL_DELIVERABLE"
    assert nested_cached.is_file()
    assert nested_cached.read_bytes() == b"CACHED_DATA"
    assert SnapshotManager.list_rescues(str(tmp_path)) == []


def test_03_standalone_manage_py_snapshot_ignore_and_rollback(tmp_path):
    """Generated standalone manage.py honors .snapshotignore across manifest, snapshot, auto_snapshot, and rollback."""
    manage_file = tmp_path / "manage.py"
    manage_file.write_text(get_manage_py_content(), encoding="utf-8")
    py_compile.compile(str(manage_file), doraise=True)

    (tmp_path / ".snapshotignore").write_text("/output/\nextracted_csg_media/\n*.bin\n", encoding="utf-8")
    (tmp_path / "core.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "report.docx").write_bytes(b"REPORT_V1")
    (tmp_path / "extracted_csg_media").mkdir()
    (tmp_path / "extracted_csg_media" / "img.jpg").write_bytes(b"JPG")
    (tmp_path / "blob.bin").write_bytes(b"BLOB")

    mod = _load_manage_module(manage_file, "test_standalone_manage_ignore")

    manifest = mod.get_file_manifest()
    assert "core.py" in manifest
    assert ".snapshotignore" in manifest
    assert all(not k.startswith("output/") for k in manifest)
    assert all(not k.startswith("extracted_csg_media/") for k in manifest)
    assert "blob.bin" not in manifest

    snap_v1 = mod.do_snapshot(description="v1", trigger="manual")
    snap_backup = tmp_path / ".agents" / ".snapshots" / snap_v1["snapshot_id"] / "backup"
    assert (snap_backup / "core.py").is_file()
    assert (snap_backup / ".snapshotignore").is_file()
    assert not (snap_backup / "output").exists()
    assert not (snap_backup / "extracted_csg_media").exists()
    assert not (snap_backup / "blob.bin").exists()

    # Modifying only ignored files must NOT trigger auto_snapshot
    new_report = tmp_path / "output" / "new_report.docx"
    new_report.write_bytes(b"NEW_REPORT")
    os.utime(new_report, (time.time() + 10, time.time() + 10))
    assert mod.auto_snapshot(trigger="auto_turn") is None

    # Mutate tracked file, then rollback to v1 -> core.py reverts while ignored files remain untouched
    (tmp_path / "core.py").write_text("X = 999\n", encoding="utf-8")
    rb = mod.do_rollback(snap_v1["snapshot_id"])
    assert rb["status"] == "success"
    assert (tmp_path / "core.py").read_text(encoding="utf-8") == "X = 1\n"
    assert new_report.is_file() and new_report.read_bytes() == b"NEW_REPORT"
    assert (tmp_path / "output" / "report.docx").is_file()
    assert (tmp_path / "extracted_csg_media" / "img.jpg").is_file()
    assert (tmp_path / "blob.bin").is_file()
    assert not (tmp_path / ".agents" / ".snapshots" / ".orphaned_rescue").exists()


def test_04_case_sensitivity_and_nested_glob_and_negation_rules(tmp_path):
    """Verify Windows case-insensitive paths, */cache vs **/cache globs, ! skipping, and SnapshotManager/manage.py parity."""
    manage_file = tmp_path / "manage.py"
    manage_file.write_text(get_manage_py_content(), encoding="utf-8")
    mod = _load_manage_module(manage_file, "test_manage_parity_rules")

    (tmp_path / ".snapshotignore").write_text(
        "# rules\n/Output/\n*/cache/\n**/deep_tmp/\n!output/keep.txt\n",
        encoding="utf-8",
    )

    sm_pats = SnapshotManager.load_snapshot_ignore_patterns(tmp_path)
    orig_base = mod.BASE_DIR
    try:
        mod.BASE_DIR = tmp_path
        mg_pats = mod._load_snapshot_ignore_patterns()
    finally:
        mod.BASE_DIR = orig_base

    assert sm_pats == mg_pats
    assert all(not p.startswith("!") for p in sm_pats)

    matrix = [
        ("output", True),
        ("output/a.docx", True),
        ("Output/a.docx", True),
        ("output/keep.txt", True),  # ! negation is ignored, so /Output/ still matches
        ("a/cache/x.txt", True),
        ("a/b/cache/x.txt", False),
        ("deep_tmp/z.log", True),
        ("a/deep_tmp/z.log", True),
        ("a/b/deep_tmp/z.log", True),
        ("src/main.py", False),
        (".snapshotignore", False),
    ]
    for rel, expected in matrix:
        sm_res = SnapshotManager.is_snapshot_ignored(rel, sm_pats)
        mg_res = mod._is_snapshot_ignored(rel, mg_pats)
        assert sm_res == mg_res, f"Parity mismatch on {rel}"
        assert sm_res is expected, f"Unexpected match result for {rel}: {sm_res}"


def test_05_cachedir_tag_exclusion_and_rollback_protection(tmp_path):
    """Verify valid CACHEDIR.TAG skips backup & preserves on rollback, while invalid tag is still tracked."""
    for idx, mode in enumerate(("snapshot_manager", "manage_py")):
        ws = tmp_path / f"ws_{mode}_{idx}"
        ws.mkdir()
        (ws / "app.py").write_text("V = 1\n", encoding="utf-8")
        (ws / "valid_cache").mkdir()
        (ws / "valid_cache" / "CACHEDIR.TAG").write_bytes(CACHEDIR_TAG_SIGNATURE + b"\n# valid cache\n")
        (ws / "valid_cache" / "cached.bin").write_bytes(b"CACHE_V1")
        (ws / "fake_cache").mkdir()
        (ws / "fake_cache" / "CACHEDIR.TAG").write_text("INVALID HEADER", encoding="utf-8")
        (ws / "fake_cache" / "keep.txt").write_text("FAKE_V1", encoding="utf-8")

        if mode == "snapshot_manager":
            meta = SnapshotManager.create_snapshot(str(ws), "v1")
            snap_backup = ws / ".agents" / ".snapshots" / meta["snapshot_id"] / "backup"
            assert (snap_backup / "app.py").is_file()
            assert (snap_backup / "fake_cache" / "keep.txt").is_file()
            assert not (snap_backup / "valid_cache").exists()

            (ws / "app.py").write_text("V = 2\n", encoding="utf-8")
            (ws / "fake_cache" / "keep.txt").write_text("FAKE_V2", encoding="utf-8")
            (ws / "valid_cache" / "cached.bin").write_bytes(b"CACHE_V2")

            rb = SnapshotManager.restore_snapshot(str(ws), meta["snapshot_id"])
            assert rb["success"] is True
            assert (ws / "app.py").read_text(encoding="utf-8") == "V = 1\n"
            assert (ws / "fake_cache" / "keep.txt").read_text(encoding="utf-8") == "FAKE_V1"
            assert (ws / "valid_cache" / "cached.bin").read_bytes() == b"CACHE_V2"
            assert SnapshotManager.list_rescues(str(ws)) == []
        else:
            manage_file = ws / "manage.py"
            manage_file.write_text(get_manage_py_content(), encoding="utf-8")
            mod = _load_manage_module(manage_file, f"test_manage_cachedir_{idx}")
            manifest = mod.get_file_manifest()
            assert "app.py" in manifest
            assert "fake_cache/keep.txt" in manifest
            assert all(not k.startswith("valid_cache/") for k in manifest)

            meta = mod.do_snapshot(description="v1", trigger="manual")
            snap_backup = ws / ".agents" / ".snapshots" / meta["snapshot_id"] / "backup"
            assert (snap_backup / "fake_cache" / "keep.txt").is_file()
            assert not (snap_backup / "valid_cache").exists()

            (ws / "app.py").write_text("V = 2\n", encoding="utf-8")
            (ws / "valid_cache" / "cached.bin").write_bytes(b"CACHE_V2")
            rb = mod.do_rollback(meta["snapshot_id"])
            assert rb["status"] == "success"
            assert (ws / "app.py").read_text(encoding="utf-8") == "V = 1\n"
            assert (ws / "valid_cache" / "cached.bin").read_bytes() == b"CACHE_V2"
            assert not (ws / ".agents" / ".snapshots" / ".orphaned_rescue").exists()


def test_06_rollback_protects_agents_ignored_and_handles_type_switch(tmp_path):
    """Verify .agents ignored assets survive rollback and file<->dir type switches inside protected trees do not crash."""
    for idx, mode in enumerate(("snapshot_manager", "manage_py")):
        ws = tmp_path / f"ws_type_{mode}_{idx}"
        ws.mkdir()
        (ws / ".snapshotignore").write_text("*.db\n/pkg/keep_ignored/\n", encoding="utf-8")
        (ws / ".agents" / "skills").mkdir(parents=True)
        (ws / ".agents" / "skills" / "s.md").write_text("skill v1", encoding="utf-8")
        (ws / ".agents" / "runtime.db").write_bytes(b"DB_V1")
        (ws / "pkg" / "keep_ignored").mkdir(parents=True)
        (ws / "pkg" / "keep_ignored" / "asset.bin").write_bytes(b"ASSET_V1")
        (ws / "pkg" / "to_file").write_text("WAS_FILE_V1", encoding="utf-8")
        (ws / "pkg" / "to_dir").mkdir()
        (ws / "pkg" / "to_dir" / "sub.txt").write_text("WAS_DIR_V1", encoding="utf-8")

        if mode == "snapshot_manager":
            meta = SnapshotManager.create_snapshot(str(ws), "v1")
            snap_id = meta["snapshot_id"]
        else:
            manage_file = ws / "manage.py"
            manage_file.write_text(get_manage_py_content(), encoding="utf-8")
            mod = _load_manage_module(manage_file, f"test_manage_typeswitch_{idx}")
            meta = mod.do_snapshot(description="v1", trigger="manual")
            snap_id = meta["snapshot_id"]

        # Mutate .agents ignored DB + add extra file + switch file<->dir under pkg/
        (ws / ".agents" / "runtime.db").write_bytes(b"DB_V2_LIVE")
        (ws / ".agents" / "skills" / "s.md").write_text("skill v2", encoding="utf-8")
        (ws / ".agents" / "extra.txt").write_text("temp", encoding="utf-8")
        (ws / "pkg" / "keep_ignored" / "asset.bin").write_bytes(b"ASSET_V2_LIVE")

        (ws / "pkg" / "to_file").unlink()
        (ws / "pkg" / "to_file").mkdir()
        (ws / "pkg" / "to_file" / "nested.txt").write_text("DIR_NOW", encoding="utf-8")

        (ws / "pkg" / "to_dir" / "sub.txt").unlink()
        (ws / "pkg" / "to_dir").rmdir()
        (ws / "pkg" / "to_dir").write_text("FILE_NOW", encoding="utf-8")

        if mode == "snapshot_manager":
            rb = SnapshotManager.restore_snapshot(str(ws), snap_id)
            assert rb["success"] is True
        else:
            rb = mod.do_rollback(snap_id)
            assert rb["status"] == "success"

        assert (ws / ".agents" / "runtime.db").read_bytes() == b"DB_V2_LIVE"
        assert (ws / ".agents" / "skills" / "s.md").read_text(encoding="utf-8") == "skill v1"
        assert not (ws / ".agents" / "extra.txt").exists()
        assert (ws / "pkg" / "keep_ignored" / "asset.bin").read_bytes() == b"ASSET_V2_LIVE"
        assert (ws / "pkg" / "to_file").is_file() and (ws / "pkg" / "to_file").read_text(encoding="utf-8") == "WAS_FILE_V1"
        assert (ws / "pkg" / "to_dir").is_dir() and (ws / "pkg" / "to_dir" / "sub.txt").read_text(encoding="utf-8") == "WAS_DIR_V1"


def test_07_large_asset_warnings_in_snapshot_and_manage_py(tmp_path, monkeypatch):
    """Verify SnapshotManager and manage.py warn on oversized unignored files/dirs and clear after ignoring."""
    monkeypatch.setattr(snapshot_manager_mod, "LARGE_FILE_WARN_BYTES", 100 * 1024)
    monkeypatch.setattr(snapshot_manager_mod, "LARGE_DIR_WARN_BYTES", 200 * 1024)

    ws1 = tmp_path / "ws_sm"
    ws1.mkdir()
    (ws1 / "assets").mkdir()
    (ws1 / "assets" / "big.dat").write_bytes(b"A" * (220 * 1024))

    meta1 = SnapshotManager.create_snapshot(str(ws1), "large check")
    warnings1 = meta1.get("large_asset_warnings", [])
    assert any("assets/big.dat" in w and ".snapshotignore" in w for w in warnings1)
    assert any("/assets/" in w and ".snapshotignore" in w for w in warnings1)

    (ws1 / ".snapshotignore").write_text("/assets/\n", encoding="utf-8")
    meta1_clean = SnapshotManager.create_snapshot(str(ws1), "after ignore")
    assert not meta1_clean.get("large_asset_warnings")

    ws2 = tmp_path / "ws_mg"
    ws2.mkdir()
    manage_file = ws2 / "manage.py"
    manage_file.write_text(get_manage_py_content(), encoding="utf-8")
    mod = _load_manage_module(manage_file, "test_manage_large_warn")
    monkeypatch.setattr(mod, "LARGE_FILE_WARN_BYTES", 100 * 1024)
    monkeypatch.setattr(mod, "LARGE_DIR_WARN_BYTES", 200 * 1024)

    (ws2 / "assets").mkdir()
    (ws2 / "assets" / "big.dat").write_bytes(b"B" * (220 * 1024))
    meta2 = mod.do_snapshot(description="large check", trigger="manual")
    warnings2 = meta2.get("large_asset_warnings", [])
    assert any("assets/big.dat" in w and ".snapshotignore" in w for w in warnings2)
    assert any("/assets/" in w and ".snapshotignore" in w for w in warnings2)

    (ws2 / ".snapshotignore").write_text("/assets/\n", encoding="utf-8")
    meta2_clean = mod.do_snapshot(description="after ignore", trigger="manual")
    assert not meta2_clean.get("large_asset_warnings")
