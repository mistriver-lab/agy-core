"""
Antigravity 2.0 Project Builder - Incremental State Checkpointer (IncrementalCheckpointer)
对标开源标杆 langchain-ai/langgraph (⭐19k) 的 Checkpointer 体系与 Aider (⭐26k) 的版本快照思想:
1. 提供基于 SQLite WAL 模式的高性能增量断点续存，支持时间旅行 (Time-Travel) 与最新断点秒级回退;
2. 彻底解决长程任务/长多轮会话中模型状态丢失、实体漂移与重开会话丢失上下文的问题;
3. 纯 Python 标准库零依赖实现，线程安全与进程安全，跨平台兼容。
"""
import os
import sys
import json
import time
import uuid
import random
import sqlite3
import logging
from contextlib import closing
from pathlib import Path
from typing import Dict, Any, List, Optional, Union, Tuple

from .substrate_paths import SubstratePaths

logger = logging.getLogger(__name__)

class IncrementalCheckpointer:
    """
    增量断点与状态持久化管理器
    支持按 thread_id (会话/任务链路) 进行增量快照存储、检索、差异对比与历史回溯。
    """

    _INITIALIZED_DBS: set = set()

    def __init__(self, storage_dir: Optional[Union[str, Path]] = None, db_name: str = "checkpoints.sqlite"):
        if storage_dir:
            self.storage_dir = Path(storage_dir).resolve()
        else:
            self.storage_dir = SubstratePaths().checkpoints_dir

        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.storage_dir / db_name
        db_key = str(self.db_path)
        if not (db_key in self._INITIALIZED_DBS and self.db_path.exists() and self.db_path.stat().st_size > 0):
            self._init_db()
            self._INITIALIZED_DBS.add(db_key)

    def _open_conn(self, *, autocommit: bool = False) -> sqlite3.Connection:
        """创建带 5s 超时与 busy_timeout 的 SQLite 连接；写事务可选 autocommit=True 配合 BEGIN IMMEDIATE"""
        kwargs: Dict[str, Any] = {"timeout": 5.0}
        if autocommit:
            kwargs["isolation_level"] = None
        conn = sqlite3.connect(str(self.db_path), **kwargs)
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    @staticmethod
    def _is_retryable_lock_error(exc: sqlite3.OperationalError) -> bool:
        msg = str(exc).lower()
        return ("locked" in msg) or ("busy" in msg)

    def _init_db(self) -> None:
        """初始化 SQLite 数据库结构并启用 WAL 模式"""
        max_attempts = 5
        for attempt in range(max_attempts):
            try:
                with closing(self._open_conn()) as conn, conn:
                    conn.execute("PRAGMA journal_mode=WAL;")
                    conn.execute("PRAGMA synchronous=NORMAL;")
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS checkpoints (
                            thread_id TEXT NOT NULL,
                            checkpoint_id TEXT NOT NULL PRIMARY KEY,
                            parent_id TEXT,
                            step INTEGER NOT NULL DEFAULT 0,
                            timestamp REAL NOT NULL,
                            created_at TEXT NOT NULL,
                            state_json TEXT NOT NULL,
                            metadata_json TEXT NOT NULL
                        );
                    """)
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_thread_step ON checkpoints(thread_id, step);")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_thread_ts ON checkpoints(thread_id, timestamp);")
                return
            except sqlite3.OperationalError as e:
                if self._is_retryable_lock_error(e) and attempt < max_attempts - 1:
                    time.sleep(0.03 * (attempt + 1) + random.uniform(0.0, 0.02))
                    continue
                logger.error("初始化断点持久化数据库失败 [%s]: %s", self.db_path, e)
                raise
            except sqlite3.Error as e:
                logger.error("初始化断点持久化数据库失败 [%s]: %s", self.db_path, e)
                raise

    def put(
        self,
        thread_id: str,
        state: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        parent_id: Optional[str] = None
    ) -> str:
        """
        保存一次增量状态检查点
        :param thread_id: 会话 ID 或任务链路标识 (例如 "novel_vol2_arc3" 或 session_id)
        :param state: 需要持久化的强类型状态字典 (如角色设定、已埋伏笔、实体属性表)
        :param metadata: 快照元数据 (如阶段名称、操作者、变更说明)
        :param parent_id: 前序断点 ID，若为空则自动链接至该 thread 的最新断点
        :return: 生成的唯一 checkpoint_id
        """
        now_ts = time.time()
        created_str = time.strftime("%Y-%m-%d %H:%M:%S")
        nonce = uuid.uuid4().hex[:8]
        cp_id = f"cp_{int(now_ts)}_{nonce}"

        meta = metadata or {}
        meta_json = json.dumps(meta, ensure_ascii=False)
        state_json = json.dumps(state, ensure_ascii=False)

        max_attempts = 5
        for attempt in range(max_attempts):
            try:
                with closing(self._open_conn(autocommit=True)) as conn:
                    conn.execute("PRAGMA synchronous=NORMAL;")
                    conn.execute("BEGIN IMMEDIATE;")
                    try:
                        # 在显式写锁内读取当前 thread 的最新步数与前序断点，防止并发写入同 step
                        cursor = conn.cursor()
                        cursor.execute(
                            "SELECT checkpoint_id, step FROM checkpoints WHERE thread_id = ? ORDER BY step DESC, timestamp DESC LIMIT 1;",
                            (thread_id,)
                        )
                        row = cursor.fetchone()
                        last_cp_id, last_step = (row[0], row[1]) if row else (None, -1)

                        resolved_parent = parent_id if parent_id is not None else last_cp_id
                        next_step = last_step + 1

                        cursor.execute(
                            """
                            INSERT INTO checkpoints (
                                thread_id, checkpoint_id, parent_id, step, timestamp, created_at, state_json, metadata_json
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                            """,
                            (thread_id, cp_id, resolved_parent, next_step, now_ts, created_str, state_json, meta_json)
                        )
                        conn.execute("COMMIT;")
                        return cp_id
                    except Exception:
                        if conn.in_transaction:
                            try:
                                conn.execute("ROLLBACK;")
                            except sqlite3.Error:  # intentional: rollback cleanup before re-raising original error
                                pass
                        raise
            except sqlite3.OperationalError as e:
                if self._is_retryable_lock_error(e) and attempt < max_attempts - 1:
                    time.sleep(0.03 * (attempt + 1) + random.uniform(0.0, 0.02))
                    continue
                logger.error("写入检查点异常 [%s -> %s]: %s", thread_id, cp_id, e)
                raise
            except sqlite3.Error as e:
                logger.error("写入检查点异常 [%s -> %s]: %s", thread_id, cp_id, e)
                raise

    def get(self, thread_id: str, checkpoint_id: str = "latest") -> Optional[Dict[str, Any]]:
        """
        检索指定 thread 的检查点完整状态
        :param thread_id: 会话/链路标识
        :param checkpoint_id: 断点 ID，传入 "latest" 则获取最新快照
        :return: 包含 state 与 metadata 的字典，若不存在则返回 None
        """
        try:
            with closing(self._open_conn()) as conn, conn:
                cursor = conn.cursor()
                if checkpoint_id == "latest":
                    cursor.execute(
                        """
                        SELECT checkpoint_id, parent_id, step, timestamp, created_at, state_json, metadata_json
                        FROM checkpoints
                        WHERE thread_id = ?
                        ORDER BY step DESC, timestamp DESC
                        LIMIT 1;
                        """,
                        (thread_id,)
                    )
                else:
                    cursor.execute(
                        """
                        SELECT checkpoint_id, parent_id, step, timestamp, created_at, state_json, metadata_json
                        FROM checkpoints
                        WHERE thread_id = ? AND checkpoint_id = ?;
                        """,
                        (thread_id, checkpoint_id)
                    )
                row = cursor.fetchone()
                if not row:
                    return None

                return {
                    "thread_id": thread_id,
                    "checkpoint_id": row[0],
                    "parent_id": row[1],
                    "step": row[2],
                    "timestamp": row[3],
                    "created_at": row[4],
                    "state": json.loads(row[5]),
                    "metadata": json.loads(row[6])
                }
        except sqlite3.Error as e:
            logger.debug("读取检查点失败 [%s, %s]: %s", thread_id, checkpoint_id, e)
            return None

    def list_history(self, thread_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """列出某个任务链路的时间旅行历史断点清单 (倒序排列)"""
        try:
            with closing(self._open_conn()) as conn, conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT checkpoint_id, parent_id, step, timestamp, created_at, metadata_json
                    FROM checkpoints
                    WHERE thread_id = ?
                    ORDER BY step DESC, timestamp DESC
                    LIMIT ?;
                    """,
                    (thread_id, limit)
                )
                rows = cursor.fetchall()
                results = []
                for r in rows:
                    results.append({
                        "checkpoint_id": r[0],
                        "parent_id": r[1],
                        "step": r[2],
                        "timestamp": r[3],
                        "created_at": r[4],
                        "metadata": json.loads(r[5])
                    })
                return results
        except sqlite3.Error as e:
            logger.debug("查询检查点历史失败 [%s]: %s", thread_id, e)
            return []

    def diff(self, thread_id: str, cp_a_id: str, cp_b_id: str) -> Dict[str, Any]:
        """计算两个检查点之间的状态字段增删改差异 (Diff)"""
        a = self.get(thread_id, cp_a_id)
        b = self.get(thread_id, cp_b_id)
        if not a or not b:
            return {"error": "指定的断点不存在"}

        state_a = a.get("state", {})
        state_b = b.get("state", {})

        added = {k: state_b[k] for k in state_b if k not in state_a}
        removed = {k: state_a[k] for k in state_a if k not in state_b}
        changed = {
            k: {"from": state_a[k], "to": state_b[k]}
            for k in state_a
            if k in state_b and state_a[k] != state_b[k]
        }

        return {
            "thread_id": thread_id,
            "cp_a": cp_a_id,
            "cp_b": cp_b_id,
            "added_keys": added,
            "removed_keys": removed,
            "changed_keys": changed
        }

    def prune(self, thread_id: str, keep: int = 10) -> int:
        """修剪旧断点，保留最近 keep 个断点"""
        max_attempts = 5
        for attempt in range(max_attempts):
            try:
                with closing(self._open_conn(autocommit=True)) as conn:
                    conn.execute("BEGIN IMMEDIATE;")
                    try:
                        cursor = conn.cursor()
                        cursor.execute(
                            """
                            SELECT checkpoint_id FROM checkpoints
                            WHERE thread_id = ?
                            ORDER BY step DESC, timestamp DESC
                            LIMIT -1 OFFSET ?;
                            """,
                            (thread_id, keep)
                        )
                        stale_ids = [r[0] for r in cursor.fetchall()]
                        if not stale_ids:
                            conn.execute("COMMIT;")
                            return 0

                        placeholders = ",".join("?" for _ in stale_ids)
                        cursor.execute(
                            f"DELETE FROM checkpoints WHERE thread_id = ? AND checkpoint_id IN ({placeholders});",
                            [thread_id] + stale_ids
                        )
                        conn.execute("COMMIT;")
                        return len(stale_ids)
                    except Exception:
                        if conn.in_transaction:
                            try:
                                conn.execute("ROLLBACK;")
                            except sqlite3.Error:  # intentional: rollback cleanup before re-raising original error
                                pass
                        raise
            except sqlite3.OperationalError as e:
                if self._is_retryable_lock_error(e) and attempt < max_attempts - 1:
                    time.sleep(0.03 * (attempt + 1) + random.uniform(0.0, 0.02))
                    continue
                logger.debug("修剪断点失败 [%s]: %s", thread_id, e)
                return 0
            except sqlite3.Error as e:
                logger.debug("修剪断点失败 [%s]: %s", thread_id, e)
                return 0
        return 0

    def search(
        self,
        query: str,
        thread_prefix: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """按关键词毫秒级检索历史冷库检查点（大小写不敏感匹配 state_json 与 metadata_json）。"""
        if not query or not self.db_path.exists():
            return []
        q_lower = query.lower()
        escaped_q = q_lower.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like_pat = f"%{escaped_q}%"
        hits: List[Dict[str, Any]] = []
        try:
            with closing(self._open_conn()) as conn, conn:
                cursor = conn.cursor()
                if thread_prefix:
                    esc_prefix = thread_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                    cursor.execute(
                        """
                        SELECT thread_id, checkpoint_id, step, timestamp, created_at, state_json, metadata_json
                        FROM checkpoints
                        WHERE thread_id LIKE ? ESCAPE '\\'
                          AND (LOWER(state_json) LIKE ? ESCAPE '\\' OR LOWER(metadata_json) LIKE ? ESCAPE '\\')
                        ORDER BY timestamp DESC, step DESC
                        LIMIT ?;
                        """,
                        (f"{esc_prefix}%", like_pat, like_pat, max(1, int(limit))),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT thread_id, checkpoint_id, step, timestamp, created_at, state_json, metadata_json
                        FROM checkpoints
                        WHERE (LOWER(state_json) LIKE ? ESCAPE '\\' OR LOWER(metadata_json) LIKE ? ESCAPE '\\')
                        ORDER BY timestamp DESC, step DESC
                        LIMIT ?;
                        """,
                        (like_pat, like_pat, max(1, int(limit))),
                    )
                for row in cursor.fetchall():
                    state_str = row[5] or ""
                    meta_str = row[6] or ""
                    hits.append(
                        {
                            "thread_id": row[0],
                            "checkpoint_id": row[1],
                            "step": row[2],
                            "timestamp": row[3],
                            "created_at": row[4],
                            "state": json.loads(state_str),
                            "metadata": json.loads(meta_str),
                        }
                    )
            return hits
        except sqlite3.Error as e:
            logger.debug("检索检查点失败 [%s]: %s", query, e)
            return []
