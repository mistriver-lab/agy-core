# -*- coding: utf-8 -*-

import pytest
pytestmark = pytest.mark.fleet
"""Tests for safe manage.py synchronization across mother port and fleet apps."""
import hashlib
import py_compile
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agy_builder.upgrader as upgrader_mod
from agy_builder.embedded_manager import get_manage_py_content
from agy_builder.upgrader import ProjectUpgrader


def _norm_lf(text: str) -> str:
    return text.replace("\r\n", "\n").strip()


def _norm_md5(text: str) -> str:
    return hashlib.md5(_norm_lf(text).encode("utf-8")).hexdigest()


def test_01_sync_manage_py_updates_stock_legacy_and_compiles(tmp_path, monkeypatch):
    """Verify dry-run preview, atomic update, py_compile, and idempotency for legacy manage.py."""
    legacy_text = "#!/usr/bin/env python\nprint('legacy manage.py')\n"
    legacy_md5 = _norm_md5(legacy_text)
    monkeypatch.setattr(
        upgrader_mod,
        "STOCK_LEGACY_MANAGE_PY_MD5S",
        frozenset({legacy_md5}),
        raising=False,
    )

    manage_file = tmp_path / "manage.py"
    manage_file.write_text(legacy_text, encoding="utf-8")

    upgrader = ProjectUpgrader(str(tmp_path))

    preview = upgrader.sync_manage_py(dry_run=True)
    assert preview["status"] == "would_update"
    assert manage_file.read_text(encoding="utf-8") == legacy_text

    res = upgrader.sync_manage_py(dry_run=False)
    assert res["status"] == "updated"
    updated_text = manage_file.read_text(encoding="utf-8")
    assert _norm_lf(updated_text) == _norm_lf(get_manage_py_content())
    assert "msvcrt.locking" in updated_text and "fcntl.flock" in updated_text
    assert "_atomic_write_json" in updated_text
    py_compile.compile(str(manage_file), doraise=True)

    again = upgrader.sync_manage_py(dry_run=False)
    assert again["status"] == "already_up_to_date"


def test_02_sync_manage_py_protects_customized_file(tmp_path):
    """Verify customized manage.py outside the stock legacy whitelist is never overwritten."""
    custom_text = (
        "#!/usr/bin/env python\n"
        "EXCLUDE_DIRS = {'output', '.snapshots'}\n"
        "def custom_qa():\n"
        "    return True\n"
    )
    manage_file = tmp_path / "manage.py"
    manage_file.write_bytes(custom_text.encode("utf-8"))
    original_bytes = manage_file.read_bytes()

    res = ProjectUpgrader(str(tmp_path)).sync_manage_py(dry_run=False)
    assert res["status"] == "skipped_custom"
    assert manage_file.read_bytes() == original_bytes


def test_03_sync_desktop_manage_py_batch_and_exclusions(tmp_path, monkeypatch):
    """Verify batch sync updates stock apps, skips custom apps, and excludes AGY-OS."""
    legacy_text = "#!/usr/bin/env python\n# stock legacy placeholder\n"
    legacy_md5 = _norm_md5(legacy_text)
    monkeypatch.setattr(
        upgrader_mod,
        "STOCK_LEGACY_MANAGE_PY_MD5S",
        frozenset({legacy_md5}),
        raising=False,
    )

    fake_desktop = tmp_path / "Desktop"
    fake_desktop.mkdir()

    stock_app = fake_desktop / "StockApp"
    stock_app.mkdir()
    (stock_app / "manage.py").write_text(legacy_text, encoding="utf-8")

    custom_app = fake_desktop / "CustomApp"
    custom_app.mkdir()
    custom_bytes = b"#!/usr/bin/env python\nEXCLUDE_DIRS = {'output'}\n"
    (custom_app / "manage.py").write_bytes(custom_bytes)

    agy_os = fake_desktop / "AGY-OS"
    agy_os.mkdir()
    agy_os_bytes = legacy_text.encode("utf-8")
    (agy_os / "manage.py").write_bytes(agy_os_bytes)

    no_manage = fake_desktop / "NoManageApp"
    no_manage.mkdir()

    summary = ProjectUpgrader.sync_desktop_manage_py(
        desktop_path=str(fake_desktop),
        include_mother_port=False,
    )

    assert summary["failed_count"] == 0
    assert summary["updated_count"] == 1
    assert any(item["project_name"] == "StockApp" for item in summary["updated_projects"])
    assert _norm_lf((stock_app / "manage.py").read_text(encoding="utf-8")) == _norm_lf(get_manage_py_content())

    assert (custom_app / "manage.py").read_bytes() == custom_bytes
    assert any(
        item["project_name"] == "CustomApp" and item["reason"] == "skipped_custom"
        for item in summary["skipped_projects"]
    )
    assert (agy_os / "manage.py").read_bytes() == agy_os_bytes


def test_04_mother_port_manage_py_is_synced_with_template():
    """Verify mother port root manage.py matches MANAGE_PY_TEMPLATE with O_EXCL lock."""
    root_manage = (PROJECT_ROOT / "manage.py").read_text(encoding="utf-8")
    assert _norm_lf(root_manage) == _norm_lf(get_manage_py_content())
    assert "msvcrt.locking" in root_manage and "fcntl.flock" in root_manage
