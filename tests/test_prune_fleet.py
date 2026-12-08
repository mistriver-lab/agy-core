# -*- coding: utf-8 -*-

import pytest
pytestmark = pytest.mark.fleet
"""
全域快照无损裁剪调度与 GC 巡航自动化测试 (Fleet Snapshot Pruning & GC Orchestrator)
严格遵循实证先行 (先红后绿 TDD 铁律)：
1. 验证 dry_run 预测模式绝不物理删除任何文件，并准确预估清理快照数与释放空间；
2. 验证真实执行只清理超过 keep 阈值的陈旧快照，严格保留最新的 keep 个快照；
3. 验证严禁触碰任何 .orphaned_rescue 孤儿资产安全隔离箱；
4. 验证顶层系统 API agy.prune_fleet 与 Gatekeeper CLI 门禁闭环。
"""
import os
import stat
import unittest
import tempfile
import shutil
import json
import time
from pathlib import Path
from agy_builder.snapshot_manager import SnapshotManager
import agy


class TestPruneFleet(unittest.TestCase):
    def setUp(self):
        self.test_fleet_dir = tempfile.mkdtemp(prefix="test_fleet_prune_")
        self.fleet_path = Path(self.test_fleet_dir)

        # 构造 3 个模拟业务应用
        self.app_a = self.fleet_path / "AppA_Novel"
        self.app_b = self.fleet_path / "AppB_Tool"
        self.app_c = self.fleet_path / "AppC_Complex"

        for app in [self.app_a, self.app_b, self.app_c]:
            app.mkdir(parents=True, exist_ok=True)
            (app / "STATE.md").write_text("# 状态", encoding="utf-8")
            (app / "main.py").write_text("print('hello')", encoding="utf-8")

        # 为 AppA 生成 6 个历史快照 (keep=3 时应裁剪 3 个)
        for i in range(1, 7):
            snap = SnapshotManager.create_snapshot(str(self.app_a), f"AppA 历史快照 {i}")
            # 微量 sleep 确保快照时间戳严格递增
            time.sleep(0.01)

        # 为 AppB 生成 2 个历史快照 (keep=3 时无需裁剪)
        for i in range(1, 3):
            SnapshotManager.create_snapshot(str(self.app_b), f"AppB 历史快照 {i}")
            time.sleep(0.01)

        # 为 AppC 生成 5 个历史快照，并且注入珍贵的 .orphaned_rescue 孤儿资产
        for i in range(1, 6):
            SnapshotManager.create_snapshot(str(self.app_c), f"AppC 历史快照 {i}")
            time.sleep(0.01)

        # 模拟 AppC 救援箱内有作者手打的小说草稿
        rescue_session = self.app_c / ".agents" / ".snapshots" / ".orphaned_rescue" / "rescue_20261008_000000"
        rescue_session.mkdir(parents=True, exist_ok=True)
        self.precious_draft = rescue_session / "第99章_至关重要草稿.txt"
        self.precious_draft.write_text("绝不可被删除的核心创作资产内容", encoding="utf-8")
        (rescue_session / "meta.json").write_text(json.dumps({
            "session_id": "rescue_20261008_000000",
            "rescued_count": 1,
            "rescued_files": ["第99章_至关重要草稿.txt"]
        }), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.test_fleet_dir, ignore_errors=True)

    def test_01_dry_run_mode_does_not_delete_anything(self):
        """测试 dry_run 预测模式：只计算并返回预测报表，绝不物理删除任何快照"""
        res = SnapshotManager.prune_fleet(fleet_dir=self.fleet_path, keep=3, dry_run=True)

        self.assertTrue(res.get("dry_run", False))
        self.assertEqual(res.get("total_apps_scanned"), 3)
        # AppA(6个，需裁3个) + AppC(5个，需裁2个) = 需裁 5 个快照
        self.assertEqual(res.get("total_pruned_snapshots"), 5)
        self.assertGreater(res.get("total_freed_bytes", 0), 0)

        # 核心断言：物理目录快照数量绝未减少
        snaps_a = SnapshotManager.list_snapshots(str(self.app_a))
        self.assertEqual(len(snaps_a), 6, "dry_run 模式下 AppA 快照绝不可减少")

        snaps_c = SnapshotManager.list_snapshots(str(self.app_c))
        self.assertEqual(len(snaps_c), 5, "dry_run 模式下 AppC 快照绝不可减少")

        # 核心断言：救援箱完好无损
        self.assertTrue(self.precious_draft.exists())

    def test_02_real_prune_keeps_latest_and_protects_orphaned_rescue(self):
        """测试真实执行裁剪：保留最新 keep 个快照，且绝对不碰 .orphaned_rescue"""
        res = SnapshotManager.prune_fleet(fleet_dir=self.fleet_path, keep=3, dry_run=False)

        self.assertFalse(res.get("dry_run", True))
        self.assertEqual(res.get("total_pruned_snapshots"), 5)
        self.assertGreater(res.get("total_freed_bytes", 0), 0)

        # 核心断言：AppA 严格只剩最新的 3 个快照
        snaps_a = SnapshotManager.list_snapshots(str(self.app_a))
        self.assertEqual(len(snaps_a), 3, "AppA 快照必须被精准裁剪至保留 3 个")
        # 验证保留的是最新的 4, 5, 6
        descs_a = [s.get("description") for s in snaps_a]
        self.assertIn("AppA 历史快照 6", descs_a)
        self.assertIn("AppA 历史快照 5", descs_a)
        self.assertIn("AppA 历史快照 4", descs_a)
        self.assertNotIn("AppA 历史快照 1", descs_a)

        # AppB 原本只有 2 个，必须未被触碰
        snaps_b = SnapshotManager.list_snapshots(str(self.app_b))
        self.assertEqual(len(snaps_b), 2)

        # AppC 严格只剩最新的 3 个快照
        snaps_c = SnapshotManager.list_snapshots(str(self.app_c))
        self.assertEqual(len(snaps_c), 3)

        # 【铁律断言】救援箱与草稿资产 100% 存活！
        self.assertTrue(self.precious_draft.exists(), "全域裁剪严禁破坏 .orphaned_rescue 孤儿资产")
        self.assertEqual(self.precious_draft.read_text(encoding="utf-8"), "绝不可被删除的核心创作资产内容")

    def test_03_top_level_agy_and_gatekeeper_integration(self):
        """测试顶层系统 API agy.prune_fleet 与 Gatekeeper 类调用完整打通"""
        from agy_builder.gatekeeper import AGYGatekeeper

        gk = AGYGatekeeper(workspace_dir=self.fleet_path)
        gk_res = gk.prune_fleet(fleet_dir=self.fleet_path, keep=3, dry_run=True)
        self.assertEqual(gk_res.get("total_pruned_snapshots"), 5)

        # 测试顶层 agy 暴露
        agy_res = agy.prune_fleet(fleet_dir=str(self.fleet_path), keep=3, dry_run=True)
        self.assertEqual(agy_res.get("total_pruned_snapshots"), 5)

    def test_04_prune_readonly_snapshot_directories_and_files(self):
        """测试只读快照目录与文件剥离：模拟 Windows 0o40555 只读属性，必须彻底清除无空壳残留"""
        def _mark_readonly_tree(snap_dir: Path) -> None:
            for root, dirs, files in os.walk(snap_dir, topdown=False):
                for fn in files:
                    os.chmod(Path(root) / fn, stat.S_IREAD)
                for dn in dirs:
                    os.chmod(Path(root) / dn, stat.S_IREAD)
            os.chmod(snap_dir, stat.S_IREAD)

        snaps_dir_a = self.app_a / ".agents" / ".snapshots"
        old_snaps_a = sorted(d for d in snaps_dir_a.iterdir() if d.is_dir() and d.name.startswith("snap_"))[:3]
        self.assertEqual(len(old_snaps_a), 3)
        for d in old_snaps_a:
            _mark_readonly_tree(d)

        snaps_dir_b = self.app_b / ".agents" / ".snapshots"
        old_snaps_b = sorted(d for d in snaps_dir_b.iterdir() if d.is_dir() and d.name.startswith("snap_"))[:1]
        self.assertEqual(len(old_snaps_b), 1)
        for d in old_snaps_b:
            _mark_readonly_tree(d)

        SnapshotManager.prune_fleet(fleet_dir=self.fleet_path, keep=3, dry_run=False)
        SnapshotManager.prune_snapshots(str(self.app_b), keep=1)

        self.assertEqual(len(SnapshotManager.list_snapshots(str(self.app_a))), 3)
        phys_dirs_a = [d for d in snaps_dir_a.iterdir() if d.is_dir() and d.name.startswith("snap_")]
        self.assertEqual(len(phys_dirs_a), 3, f"AppA 存在只读快照空壳残留: {[d.name for d in phys_dirs_a]}")

        self.assertEqual(len(SnapshotManager.list_snapshots(str(self.app_b))), 1)
        phys_dirs_b = [d for d in snaps_dir_b.iterdir() if d.is_dir() and d.name.startswith("snap_")]
        self.assertEqual(len(phys_dirs_b), 1, f"AppB 存在只读快照空壳残留: {[d.name for d in phys_dirs_b]}")

    def test_05_prune_temp_test_residuals_with_readonly_files(self):
        """测试清理 %TEMP% 历史单测残留（含只读 .git / 快照文件）且绝不误删无关目录"""
        fake_temp = self.fleet_path / "fake_temp"
        fake_temp.mkdir(parents=True, exist_ok=True)

        # 1. 带只读文件的 agy_* 目录
        d_agy = fake_temp / "agy_lifecycle_mock"
        ro_git = d_agy / "demo" / ".git" / "objects" / "01"
        ro_git.mkdir(parents=True, exist_ok=True)
        ro_file_1 = ro_git / "abcdef"
        ro_file_1.write_text("git obj", encoding="utf-8")
        os.chmod(ro_file_1, stat.S_IREAD)

        # 2. 带只读文件的 test_* 目录
        d_test = fake_temp / "test_doc_mock"
        d_test.mkdir(parents=True, exist_ok=True)
        ro_file_2 = d_test / "manifest.json"
        ro_file_2.write_text("{}", encoding="utf-8")
        os.chmod(ro_file_2, stat.S_IREAD)

        # 3. 带单测特征标记的 tmp* 目录 (长度 11 且含 .git)
        d_tmp = fake_temp / "tmp12345678"
        (d_tmp / ".git").mkdir(parents=True, exist_ok=True)
        (d_tmp / ".git" / "HEAD").write_text("ref: refs/heads/master", encoding="utf-8")

        # 4. 无关用户目录 (必须保留)
        d_user = fake_temp / "normal_user_dir"
        d_user.mkdir(parents=True, exist_ok=True)
        (d_user / "keep.txt").write_text("important", encoding="utf-8")

        # 先 dry_run 预测
        dry_res = SnapshotManager.prune_temp_test_residuals(temp_dir=fake_temp, dry_run=True)
        self.assertEqual(dry_res["cleaned_count"], 3)
        self.assertEqual(dry_res["failed_count"], 0)
        self.assertTrue(d_agy.exists())
        self.assertTrue(d_test.exists())
        self.assertTrue(d_tmp.exists())
        self.assertTrue(d_user.exists())

        # 再真实执行清理
        real_res = SnapshotManager.prune_temp_test_residuals(temp_dir=fake_temp, dry_run=False)
        self.assertEqual(real_res["cleaned_count"], 3)
        self.assertEqual(real_res["failed_count"], 0)
        self.assertGreater(real_res["freed_bytes"], 0)
        self.assertFalse(d_agy.exists())
        self.assertFalse(d_test.exists())
        self.assertFalse(d_tmp.exists())
        self.assertTrue(d_user.exists())


if __name__ == "__main__":
    unittest.main()
