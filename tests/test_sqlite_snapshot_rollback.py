# -*- coding: utf-8 -*-

import pytest
pytestmark = pytest.mark.slow
"""
本地 SQLite 状态数据库与代码文件双模快照协同回退自动化测试
严格遵循实证先行 (先红后绿 TDD 铁律)：
1. 验证在活动连接与 WAL 模式下执行快照，零文件锁死，数据页一致性 100%；
2. 验证 Schema 演进（新增表、ALTER 增列、增改数据）在回滚至基线快照时，数据库状态与代码协同原子还原；
3. 验证清除伴生 -wal/-shm 脏日志，杜绝逆向脏重放；
4. 验证回退时后建的孤儿数据库安全保全至 .orphaned_rescue，零资产损失。
"""
import unittest
import tempfile
import shutil
import sqlite3
import json
from pathlib import Path
from agy_builder.snapshot_manager import SnapshotManager


class TestSQLiteSnapshotRollback(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_sqlite_snap_")
        self.p = Path(self.test_dir)

        # 初始化代码与数据目录
        (self.p / "src").mkdir(parents=True, exist_ok=True)
        (self.p / "data").mkdir(parents=True, exist_ok=True)
        (self.p / "STATE.md").write_text("# 状态", encoding="utf-8")
        (self.p / "src" / "app.py").write_text("VERSION = '1.0.0'", encoding="utf-8")

        self.db_path = self.p / "data" / "app.db"

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_sqlite_online_backup_under_active_connection_and_wal(self):
        """测试活动连接与 WAL 模式下的在线安全快照：无锁死冲突，备份库可独立直接打开查询"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("CREATE TABLE config (key TEXT PRIMARY KEY, val TEXT);")
        cursor.execute("INSERT INTO config VALUES ('theme', 'dark'), ('lang', 'zh_CN');")
        conn.commit()

        # 保持连接不关闭，模拟服务常驻运行场景
        meta = SnapshotManager.create_snapshot(str(self.p), "v1 初始状态 (含活动 WAL 数据库)")
        snap_id = meta["snapshot_id"]

        # 断言元数据记录了 sqlite_databases 结构化字段
        self.assertIn("sqlite_databases", meta, "快照元数据必须记录识别到的 SQLite 数据库清单")
        db_entries = [d for d in meta["sqlite_databases"] if "app.db" in d["path"]]
        self.assertEqual(len(db_entries), 1)

        # 关闭连接以便验证快照镜像
        conn.close()

        # 验证快照目录内的备份数据库完好且可直接连接
        snap_db = self.p / ".agents" / ".snapshots" / snap_id / "backup" / "data" / "app.db"
        if not snap_db.exists():
            snap_db = self.p / ".snapshots" / snap_id / "backup" / "data" / "app.db"
        self.assertTrue(snap_db.exists(), "快照备份目录内必须存在独立的 app.db")

        # 连接快照数据库进行数据一致性断言
        snap_conn = sqlite3.connect(str(snap_db))
        rows = snap_conn.cursor().execute("SELECT key, val FROM config ORDER BY key").fetchall()
        snap_conn.close()
        self.assertEqual(rows, [("lang", "zh_CN"), ("theme", "dark")])

    def test_02_sqlite_schema_evolution_and_atomic_rollback(self):
        """测试数据库 Schema 演进（增表、改列、写数据）在代码回退时原子协同还原"""
        # 1. 建立 v1 数据库状态
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()
        c.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT);")
        c.execute("INSERT INTO users VALUES (1, 'Alice');")
        conn.commit()
        conn.close()

        snap_v1 = SnapshotManager.create_snapshot(str(self.p), "v1 基线快照")
        snap_v1_id = snap_v1["snapshot_id"]

        # 2. 模拟 v2 业务演进：修改代码，同时执行破坏性数据库迁移 (新增字段与新增独立表)
        (self.p / "src" / "app.py").write_text("VERSION = '2.0.0'\n# 新特性代码", encoding="utf-8")
        conn_v2 = sqlite3.connect(str(self.db_path))
        c2 = conn_v2.cursor()
        c2.execute("PRAGMA journal_mode=WAL;")
        c2.execute("ALTER TABLE users ADD COLUMN phone TEXT;")
        c2.execute("INSERT INTO users VALUES (2, 'Bob', '13800000000');")
        c2.execute("CREATE TABLE orders (order_id INTEGER PRIMARY KEY, amount REAL);")
        c2.execute("INSERT INTO orders VALUES (101, 99.5);")
        conn_v2.commit()
        conn_v2.close()

        # 验证当前 v2 状态确实已被改变
        check_conn = sqlite3.connect(str(self.db_path))
        columns_v2 = [col[1] for col in check_conn.cursor().execute("PRAGMA table_info(users)").fetchall()]
        self.assertIn("phone", columns_v2)
        check_conn.close()

        # 3. 执行原子回退至 snap_v1
        rollback_res = SnapshotManager.restore_snapshot(str(self.p), snap_v1_id)
        self.assertTrue(rollback_res.get("success", False))

        # 4. 核心断言：代码文件复原为 1.0.0
        app_code = (self.p / "src" / "app.py").read_text(encoding="utf-8")
        self.assertEqual(app_code, "VERSION = '1.0.0'")

        # 5. 【核心深水区断言】：数据库 Schema 与数据必须 100% 还原为 v1！
        reverted_conn = sqlite3.connect(str(self.db_path))
        cur = reverted_conn.cursor()

        # users 表必须没有 phone 字段
        reverted_columns = [col[1] for col in cur.execute("PRAGMA table_info(users)").fetchall()]
        self.assertNotIn("phone", reverted_columns, "回退后 users 表中 phone 字段必须消失")
        self.assertEqual(reverted_columns, ["id", "name"])

        # users 表数据必须只有 Alice
        user_rows = cur.execute("SELECT id, name FROM users").fetchall()
        self.assertEqual(user_rows, [(1, "Alice")], "回退后 users 表数据必须还原为 v1 初始行")

        # orders 表必须彻底不存在
        tables = [t[0] for t in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        self.assertNotIn("orders", tables, "回退后 v2 新增的 orders 表必须彻底不存在")
        reverted_conn.close()

        # 伴生的 -wal 和 -shm 临时文件必须被清理，防止脏重放
        wal_file = self.p / "data" / "app.db-wal"
        shm_file = self.p / "data" / "app.db-shm"
        self.assertFalse(wal_file.exists(), "回退后残留的 app.db-wal 必须被清理")
        self.assertFalse(shm_file.exists(), "回退后残留的 app.db-shm 必须被清理")

    def test_03_orphan_database_rescued_without_data_loss(self):
        """测试快照后新建的孤儿数据库在回退时自动转移至 .orphaned_rescue，严禁硬删除"""
        # 1. 建立 v1 基线快照 (只有 app.db)
        conn = sqlite3.connect(str(self.db_path))
        conn.cursor().execute("CREATE TABLE t1 (id INT);")
        conn.commit()
        conn.close()

        snap_v1 = SnapshotManager.create_snapshot(str(self.p), "v1 基线快照")
        snap_v1_id = snap_v1["snapshot_id"]

        # 2. 模拟 v2 运行新增了一个独立的分析库 analytics.db
        analytics_db = self.p / "data" / "analytics.db"
        a_conn = sqlite3.connect(str(analytics_db))
        a_conn.cursor().executescript("CREATE TABLE stats (metric TEXT); INSERT INTO stats VALUES ('cpu');")
        a_conn.commit()
        a_conn.close()

        # 3. 执行回退至 v1
        SnapshotManager.restore_snapshot(str(self.p), snap_v1_id)

        # 4. analytics.db 必须从工作区移除，但绝不能物理丢失，必须安全保全在 .orphaned_rescue！
        self.assertFalse(analytics_db.exists(), "孤儿数据库应从工作区移除")

        rescues = SnapshotManager.list_rescues(str(self.p))
        self.assertGreater(len(rescues), 0, "必须记录孤儿资产救援会话")

        # 从救援箱中一键找回
        restore_res = SnapshotManager.restore_from_rescue(str(self.p), rescues[0]["session_id"], "data/analytics.db")
        self.assertTrue(restore_res.get("success", False))
        self.assertTrue(analytics_db.exists(), "成功从救援箱完整找回 analytics.db")

        # 验证找回的数据完好
        res_conn = sqlite3.connect(str(analytics_db))
        row = res_conn.cursor().execute("SELECT metric FROM stats").fetchone()
        res_conn.close()
        self.assertEqual(row, ("cpu",))


if __name__ == "__main__":
    unittest.main()
