import os
import sys
import json
import sqlite3
import shutil
import tempfile
import subprocess
import unittest
from pathlib import Path

from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE
from agy_builder.snapshot_manager import SnapshotManager
from agy import AppAdapter



import pytest
pytestmark = pytest.mark.slow
class TestEmbeddedSqliteRollback(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="test_embedded_sqlite_")
        self.app_dir = Path(self.temp_dir)

    def tearDown(self):
        # 释放所有临时文件
        try:
            shutil.rmtree(self.temp_dir, ignore_errors=True)
        except OSError:
            pass

    def test_01_embedded_manage_py_sqlite_online_snapshot(self):
        """测试业务应用 manage.py 在活动 WAL 模式下创建快照，能够零锁备份并登记 SQLite 元数据"""
        manage_py = self.app_dir / "manage.py"
        with open(manage_py, "w", encoding="utf-8") as f:
            f.write(MANAGE_PY_TEMPLATE)

        # 创建一个模拟的 SQLite 数据库并开启 WAL 模式
        db_path = self.app_dir / "business.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT, status TEXT);")
        conn.execute("INSERT INTO items (title, status) VALUES ('任务一', 'PENDING');")
        conn.commit()

        # 保持连接不关闭（模拟正在运行的应用）
        # 执行 python manage.py snapshot
        cmd = [sys.executable, str(manage_py), "snapshot", "--desc", "WAL在线基线"]
        proc = subprocess.run(cmd, cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        
        # 关闭主连接以释放
        conn.close()

        self.assertEqual(proc.returncode, 0, f"manage.py snapshot 失败: {proc.stderr}")
        self.assertIn("安全快照创建成功", proc.stdout)

        # 检查快照目录与 meta.json
        snap_root = self.app_dir / ".agents" / ".snapshots"
        snaps = [d for d in snap_root.iterdir() if d.is_dir() and d.name.startswith("snap_")]
        self.assertTrue(len(snaps) >= 1)
        target_snap = snaps[0]

        meta_path = target_snap / "meta.json"
        self.assertTrue(meta_path.exists())
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)

        # 验证 SQLite 数据库被登记
        self.assertIn("sqlite_databases", meta, "快照元数据必须登记 sqlite_databases 清单")
        self.assertTrue(any(db.get("relative_path") == "business.db" for db in meta["sqlite_databases"]))

        # 验证备份中的数据库可以直接连接并查询
        bck_db = target_snap / "backup" / "business.db"
        self.assertTrue(bck_db.exists())
        bck_conn = sqlite3.connect(str(bck_db))
        rows = bck_conn.execute("SELECT title, status FROM items").fetchall()
        bck_conn.close()
        self.assertEqual(rows, [("任务一", "PENDING")])

    def test_02_embedded_manage_py_rollback_cleans_wal_and_reverts_schema(self):
        """测试业务应用 manage.py 回退时彻底清扫 WAL 脏日志并原子逆向还原 Schema"""
        manage_py = self.app_dir / "manage.py"
        with open(manage_py, "w", encoding="utf-8") as f:
            f.write(MANAGE_PY_TEMPLATE)

        # 1. 建立初始数据库
        db_path = self.app_dir / "business.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE configs (k TEXT PRIMARY KEY, v TEXT);")
        conn.execute("INSERT INTO configs (k, v) VALUES ('version', '1.0');")
        conn.commit()
        conn.close()

        # 2. 创建基线快照
        cmd = [sys.executable, str(manage_py), "snapshot", "--desc", "基线版本"]
        proc = subprocess.run(cmd, cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0)

        snap_root = self.app_dir / ".agents" / ".snapshots"
        base_snap_id = [d.name for d in snap_root.iterdir() if d.is_dir() and d.name.startswith("snap_")][0]

        # 3. 产生污染：Schema 变更（新增列、新增脏表、插入脏数据）并触发 WAL
        dirty_conn = sqlite3.connect(str(db_path))
        dirty_conn.execute("PRAGMA journal_mode=WAL;")
        dirty_conn.execute("ALTER TABLE configs ADD COLUMN dirty_flag TEXT;")
        dirty_conn.execute("CREATE TABLE dirty_temp (id INT, note TEXT);")
        dirty_conn.execute("INSERT INTO configs (k, v, dirty_flag) VALUES ('dirty_key', 'bad', 'corrupt');")
        dirty_conn.commit()
        dirty_conn.close()

        wal_file = self.app_dir / "business.db-wal"
        shm_file = self.app_dir / "business.db-shm"

        # 4. 执行本地回滚
        cmd_rb = [sys.executable, str(manage_py), "rollback", base_snap_id]
        proc_rb = subprocess.run(cmd_rb, cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc_rb.returncode, 0, f"manage.py rollback 失败: {proc_rb.stderr}")
        self.assertIn("成功秒级回退至快照", proc_rb.stdout)

        # 5. 断言：伴生 WAL/SHM 文件必须已被物理彻底清除
        self.assertFalse(wal_file.exists(), "回滚后必须物理清除残留的 .db-wal 脏日志")
        self.assertFalse(shm_file.exists(), "回滚后必须物理清除残留的 .db-shm 共享内存文件")

        # 6. 断言：Schema 必须彻底原子逆向还原
        check_conn = sqlite3.connect(str(db_path))
        cur = check_conn.cursor()
        cols = [c[1] for c in cur.execute("PRAGMA table_info(configs)").fetchall()]
        tables = [t[0] for t in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        rows = cur.execute("SELECT k, v FROM configs").fetchall()
        check_conn.close()

        self.assertNotIn("dirty_flag", cols, "基线回退后新增列 dirty_flag 必须不存在")
        self.assertNotIn("dirty_temp", tables, "基线回退后脏表 dirty_temp 必须不存在")
        self.assertEqual(rows, [("version", "1.0")], "基线数据必须完全还原")

    def test_03_standalone_rollback_py_sqlite_safety(self):
        """测试独立 .agents/rollback.py 脚本脱离母港也能独立实现 SQLite 在线备份与孤儿安全保全"""
        # 安装独立回退装甲
        SnapshotManager.install_rollback_armor(str(self.app_dir))
        rollback_script = self.app_dir / ".agents" / "rollback.py"
        self.assertTrue(rollback_script.exists())

        # 1. 创建基线数据库
        db_path = self.app_dir / "novel.sqlite"
        conn = sqlite3.connect(str(db_path))
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE chapters (ch_id INT, title TEXT);")
        conn.execute("INSERT INTO chapters VALUES (1, '第一章 启程');")
        conn.commit()
        conn.close()

        # 2. 执行独立 rollback.py create
        cmd = [sys.executable, str(rollback_script), "create", "独立脚本基线"]
        proc = subprocess.run(cmd, cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"rollback.py create 失败: {proc.stderr}")

        snap_root = self.app_dir / ".agents" / ".snapshots"
        base_snap_id = [d.name for d in snap_root.iterdir() if d.is_dir() and d.name.startswith("snap_")][0]

        # 3. 演进数据，并新建一个孤儿数据库
        conn = sqlite3.connect(str(db_path))
        conn.execute("ALTER TABLE chapters ADD COLUMN word_count INT;")
        conn.commit()
        conn.close()

        orphan_db = self.app_dir / "analytics.db"
        orphan_conn = sqlite3.connect(str(orphan_db))
        orphan_conn.execute("CREATE TABLE stats (pv INT);")
        orphan_conn.commit()
        orphan_conn.close()

        # 4. 执行独立脚本回退
        cmd_rb = [sys.executable, str(rollback_script), "rollback", base_snap_id]
        proc_rb = subprocess.run(cmd_rb, cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc_rb.returncode, 0, f"rollback.py rollback 失败: {proc_rb.stderr}")

        # 5. 断言：主库还原，孤儿库安全平移至救援箱
        self.assertFalse(orphan_db.exists(), "孤儿数据库已移出工作区")
        check_conn = sqlite3.connect(str(db_path))
        cols = [c[1] for c in check_conn.execute("PRAGMA table_info(chapters)").fetchall()]
        check_conn.close()
        self.assertNotIn("word_count", cols)

        rescue_root = snap_root / ".orphaned_rescue"
        self.assertTrue(rescue_root.exists())
        rescued_orphan = list(rescue_root.rglob("analytics.db"))
        self.assertTrue(len(rescued_orphan) >= 1, "孤儿数据库必须在救援箱中保全")

    def test_04_app_adapter_rollback_api(self):
        """测试 AppAdapter 暴露 rollback 与 list_snapshots 统一系统接口"""
        app = AppAdapter(name="test_app", project_dir=self.app_dir)
        self.assertTrue(hasattr(app, "rollback"), "AppAdapter 必须暴露 rollback 方法")
        self.assertTrue(hasattr(app, "list_snapshots"), "AppAdapter 必须暴露 list_snapshots 方法")

    def test_05_blob_hardlink_dedup_and_strict_auto_chapter(self):
        """P1-3: 连续快照未改动文件共享同一硬链接 inode；普通工程修改 outputs/report.txt 不误触发 auto_chapter"""
        from agy_builder.embedded_manager import get_manage_py_content

        mgr_py = self.app_dir / "manage.py"
        mgr_py.write_text(get_manage_py_content(), encoding="utf-8")
        unchanged = self.app_dir / "assets" / "shared.txt"
        unchanged.parent.mkdir(parents=True, exist_ok=True)
        unchanged.write_text("immutable payload\n" * 50, encoding="utf-8")

        outputs_dir = self.app_dir / "outputs"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        report = outputs_dir / "report.txt"
        report.write_text("v1\n", encoding="utf-8")

        # 第一次快照 (初始化基线)
        p1 = subprocess.run([sys.executable, str(mgr_py), "snapshot", "s1"], cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p1.returncode, 0, p1.stderr)
        # 第二次仅改动 report.txt 并跑 auto_snapshot
        report.write_text("v2_updated_content\n", encoding="utf-8")
        p2 = subprocess.run([sys.executable, str(mgr_py), "auto_snapshot"], cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p2.returncode, 0, p2.stderr)

        snap_root = self.app_dir / ".agents" / ".snapshots"
        snap_dirs = sorted(d for d in snap_root.iterdir() if d.is_dir() and d.name.startswith("snap_"))
        self.assertGreaterEqual(len(snap_dirs), 2, f"p1={p1.stdout!r} p2={p2.stdout!r} p2_err={p2.stderr!r}")
        f1 = snap_dirs[-2] / "backup" / "assets" / "shared.txt"
        f2 = snap_dirs[-1] / "backup" / "assets" / "shared.txt"
        self.assertTrue(f1.is_file() and f2.is_file())
        self.assertEqual(os.stat(f1).st_ino, os.stat(f2).st_ino)

        # 普通工程修改 outputs/report.txt 不应误判为 auto_chapter
        meta2 = json.loads((snap_dirs[-1] / "meta.json").read_text(encoding="utf-8"))
        self.assertNotEqual(meta2.get("trigger"), "auto_chapter")


if __name__ == "__main__":
    unittest.main()
