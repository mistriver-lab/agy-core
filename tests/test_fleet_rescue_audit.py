# -*- coding: utf-8 -*-
"""
Tests for Fleet-wide Rescue Box & Snapshot Hygiene Audit (全域业务应用资产隔离与安全箱常态化监测测试)
"""
import os
import json
import pytest
import tempfile
import shutil
from pathlib import Path
from agy_builder.snapshot_manager import SnapshotManager
import agy


class TestFleetRescueAudit:
    @pytest.fixture
    def mock_fleet(self):
        tmp_dir = tempfile.mkdtemp(prefix="test_fleet_")
        fleet_root = Path(tmp_dir)

        # App 1: 有救援箱资产
        app1 = fleet_root / "手打写作台"
        app1.mkdir()
        r_session = app1 / ".orphaned_rescue" / "rescue_20261001_120000"
        (r_session / "chapters").mkdir(parents=True)
        (r_session / "chapters" / "第02章_废案.txt").write_text("珍贵正文草稿内容", encoding="utf-8")
        meta1 = {
            "session_id": "rescue_20261001_120000",
            "timestamp": "2026-10-01 12:00:00",
            "rescued_count": 1,
            "rescued_files": [{"relative_path": "chapters/第02章_废案.txt", "size_bytes": 100}]
        }
        (r_session / "meta.json").write_text(json.dumps(meta1), encoding="utf-8")

        # App 2: 拥有过多快照 (超过 5 个)
        app2 = fleet_root / "配网基建智能核验系统"
        app2.mkdir()
        snap_dir = app2 / ".snapshots"
        snap_dir.mkdir()
        for i in range(8):
            s_item = snap_dir / f"snap_{i}"
            s_item.mkdir()
            (s_item / "data.txt").write_text("x" * 1024, encoding="utf-8")
            (s_item / "snapshot_meta.json").write_text(json.dumps({"snapshot_id": f"snap_{i}"}), encoding="utf-8")

        # App 3: 干净健康的应用
        app3 = fleet_root / "文档认知中枢"
        app3.mkdir()
        snap3 = app3 / ".snapshots" / "snap_1"
        snap3.mkdir(parents=True)
        (snap3 / "snapshot_meta.json").write_text(json.dumps({"snapshot_id": "snap_1"}), encoding="utf-8")

        yield fleet_root
        if fleet_root.exists():
            shutil.rmtree(fleet_root, ignore_errors=True)

    def test_01_audit_fleet_rescues_structure(self, mock_fleet):
        report = SnapshotManager.audit_fleet_rescues(fleet_dir=mock_fleet)
        assert report["total_apps_scanned"] == 3
        assert report["apps_with_rescues_count"] == 1
        assert report["total_stranded_files"] == 1

        # 检查手打写作台的救援报告
        app1_item = next((a for a in report["apps"] if a["name"] == "手打写作台"), None)
        assert app1_item is not None
        assert app1_item["has_rescues"] is True
        assert app1_item["rescued_files_count"] == 1
        assert "chapters/第02章_废案.txt" in [f["relative_path"] for f in app1_item["stranded_files"]]

        # 检查配网基建的快照膨胀预警
        app2_item = next((a for a in report["apps"] if a["name"] == "配网基建智能核验系统"), None)
        assert app2_item is not None
        assert app2_item["snapshot_count"] == 8
        assert app2_item["needs_pruning"] is True

    def test_02_agy_top_level_api(self, mock_fleet):
        report = agy.audit_fleet_rescues(fleet_dir=mock_fleet)
        assert "summary" in report
        assert report["total_apps_scanned"] == 3
