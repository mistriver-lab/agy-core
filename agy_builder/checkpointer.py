"""
Antigravity 2.0 Project Builder - Incremental State Checkpointer (IncrementalCheckpointer)
对标开源标杆 langchain-ai/langgraph (⭐19k) 的 Checkpointer 体系与 Aider (⭐26k) 的版本快照思想:
1. 提供基于 SQLite WAL 模式的高性能增量断点续存，支持时间旅行 (Time-Travel) 与最新断点秒级回退;
2. 彻底解决长程任务/长多轮会话中模型状态丢失、实体漂移与重开会话丢失上下文的问题;
3. 纯 Python 标准库零依赖实现，线程安全与进程安全，跨平台兼容。
"""
import os
import re
import sys
import json
import time
import uuid
import hashlib
import random
import sqlite3
import logging
from contextlib import closing
from pathlib import Path
from typing import Dict, Any, List, Optional, Union, Tuple

from .substrate_paths import SubstratePaths

logger = logging.getLogger(__name__)


def _cjk_bigram_tokens(text: str) -> str:
    if not text:
        return ""
    toks: List[str] = []
    for m in re.finditer(r"[a-z0-9_./:-]{2,}|[\u4e00-\u9fff]+", str(text).lower()):
        seg = m.group(0)
        if "\u4e00" <= seg[0] <= "\u9fff":
            toks.extend([seg] if len(seg) == 1 else [seg[i:i + 2] for i in range(len(seg) - 1)])
        else:
            toks.append(seg)
    return " ".join(dict.fromkeys(toks))


def _build_fts_expr(query: str, use_or: bool = False) -> str:
    toks = [t for t in _cjk_bigram_tokens(query).split() if t][:12]
    if not toks:
        raw = re.sub(r'["*()]+', " ", (query or "").strip()).strip()
        return f'"{raw}"' if raw else ""
    sep = " OR " if use_or else " "
    return sep.join('"' + t.replace('"', '""') + '"' for t in toks)

class IncrementalCheckpointer:
    """
    增量断点与状态持久化管理器
    支持按 thread_id (会话/任务链路) 进行增量快照存储、检索、差异对比与历史回溯。
    """

    _INITIALIZED_DBS: set = set()
    _FTS5_STATUS: Dict[str, bool] = {}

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
        self._fts5_enabled = bool(self._FTS5_STATUS.get(db_key, False))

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
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS observations (
                            obs_id TEXT NOT NULL PRIMARY KEY,
                            workspace TEXT NOT NULL,
                            track_id TEXT NOT NULL DEFAULT 'default',
                            cid TEXT NOT NULL DEFAULT '',
                            kind TEXT NOT NULL DEFAULT 'note',
                            title TEXT NOT NULL DEFAULT '',
                            summary TEXT NOT NULL DEFAULT '',
                            content TEXT NOT NULL DEFAULT '',
                            search_tokens TEXT NOT NULL DEFAULT '',
                            files_json TEXT NOT NULL DEFAULT '[]',
                            metadata_json TEXT NOT NULL DEFAULT '{}',
                            timestamp REAL NOT NULL,
                            created_at TEXT NOT NULL
                        );
                    """)
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_obs_ws_ts ON observations(workspace, timestamp DESC);")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_obs_track_ts ON observations(workspace, track_id, timestamp DESC);")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_obs_cid_ts ON observations(cid, timestamp DESC);")
                    try:
                        conn.execute("""
                            CREATE VIRTUAL TABLE IF NOT EXISTS observations_fts USING fts5(
                                obs_id UNINDEXED, workspace UNINDEXED, track_id UNINDEXED, kind UNINDEXED,
                                title, summary, content, search_tokens, tokenize='unicode61'
                            );
                        """)
                        self._FTS5_STATUS[str(self.db_path)] = True
                    except sqlite3.OperationalError:
                        self._FTS5_STATUS[str(self.db_path)] = False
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

    def put_observations(self, items: List[Dict[str, Any]]) -> List[str]:
        if not items:
            return []
        now_ts = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        written: List[str] = []
        rows = []
        for it in items:
            ws = str(it.get("workspace") or "").strip()
            track = str(it.get("track_id") or "default").strip() or "default"
            cid = str(it.get("cid") or "").strip()
            kind = str(it.get("kind") or "note").strip()
            title = str(it.get("title") or "").strip()[:160]
            summary = str(it.get("summary") or title).strip()[:300]
            content = str(it.get("content") or summary).strip()
            obs_id = str(it.get("obs_id") or "").strip()
            if not obs_id:
                sig = f"{ws}|{track}|{kind}|{title}|{summary[:120]}"
                obs_id = "obs_" + hashlib.sha1(sig.encode("utf-8", "ignore")).hexdigest()[:12]
            toks = _cjk_bigram_tokens(f"{title} {summary} {content}")
            files_j = json.dumps(it.get("files") or [], ensure_ascii=False)
            meta_j = json.dumps(it.get("metadata") or {}, ensure_ascii=False)
            ts = float(it.get("timestamp") or now_ts)
            c_at = str(it.get("created_at") or now_str)
            rows.append((obs_id, ws, track, cid, kind, title, summary, content, toks, files_j, meta_j, ts, c_at))
            written.append(obs_id)
        for attempt in range(5):
            try:
                with closing(self._open_conn(autocommit=True)) as conn:
                    conn.execute("PRAGMA synchronous=NORMAL;")
                    conn.execute("BEGIN IMMEDIATE;")
                    try:
                        cur = conn.cursor()
                        for r in rows:
                            cur.execute(
                                "SELECT rowid, cid, content, files_json, metadata_json FROM observations WHERE obs_id = ?;",
                                (r[0],),
                            )
                            ex = cur.fetchone()
                            if ex is not None:
                                ex_rowid, ex_cid, ex_content, ex_files, ex_meta = ex
                                if (ex_cid, ex_content, ex_files, ex_meta) == (r[3], r[7], r[9], r[10]):
                                    continue
                                cur.execute(
                                    "UPDATE observations SET cid=?, content=?, search_tokens=?, files_json=?, metadata_json=? WHERE obs_id = ?;",
                                    (r[3], r[7], r[8], r[9], r[10], r[0]),
                                )
                                target_rowid = ex_rowid
                                if self._fts5_enabled:
                                    cur.execute("DELETE FROM observations_fts WHERE rowid = ?;", (target_rowid,))
                                    if cur.rowcount == 0:
                                        cur.execute("DELETE FROM observations_fts WHERE obs_id = ?;", (r[0],))
                                    cur.execute(
                                        """INSERT INTO observations_fts
                                        (rowid,obs_id,workspace,track_id,kind,title,summary,content,search_tokens)
                                        VALUES (?,?,?,?,?,?,?,?,?);""",
                                        (target_rowid, r[0], r[1], r[2], r[4], r[5], r[6], r[7], r[8]),
                                    )
                            else:
                                cur.execute(
                                    """INSERT INTO observations
                                    (obs_id,workspace,track_id,cid,kind,title,summary,content,search_tokens,files_json,metadata_json,timestamp,created_at)
                                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?);""",
                                    r,
                                )
                                if self._fts5_enabled:
                                    cur.execute(
                                        """INSERT INTO observations_fts
                                        (rowid,obs_id,workspace,track_id,kind,title,summary,content,search_tokens)
                                        VALUES (?,?,?,?,?,?,?,?,?);""",
                                        (cur.lastrowid, r[0], r[1], r[2], r[4], r[5], r[6], r[7], r[8]),
                                    )
                        conn.execute("COMMIT;")
                        return written
                    except Exception:
                        if conn.in_transaction:
                            try:
                                conn.execute("ROLLBACK;")
                            except sqlite3.Error as rb_exc:
                                logger.debug("回滚 observations 事务异常: %s", rb_exc)
                        raise
            except sqlite3.OperationalError as e:
                if self._is_retryable_lock_error(e) and attempt < 4:
                    time.sleep(0.03 * (attempt + 1))
                    continue
                logger.debug("写入 observations 异常: %s", e)
                return []
        return []

    def search_observations(self, query: str, workspace: Optional[str] = None, track_id: Optional[str] = None, kind: Optional[str] = None, limit: int = 15) -> List[Dict[str, Any]]:
        if not query or not query.strip() or not self.db_path.exists():
            return []
        lim = max(1, int(limit))
        conds, params = [], []
        if workspace:
            conds.append("o.workspace = ?"); params.append(workspace)
        if track_id:
            conds.append("o.track_id = ?"); params.append(track_id)
        if kind:
            conds.append("o.kind = ?"); params.append(kind)
        extra_where = (" AND " + " AND ".join(conds)) if conds else ""
        try:
            with closing(self._open_conn()) as conn, conn:
                cur = conn.cursor()
                rows = []
                if self._fts5_enabled:
                    for use_or in (False, True):
                        expr = _build_fts_expr(query, use_or=use_or)
                        if not expr:
                            break
                        try:
                            cur.execute(f"""SELECT o.obs_id,o.workspace,o.track_id,o.cid,o.kind,o.title,o.summary,o.created_at,o.timestamp,bm25(observations_fts) AS sc
                                FROM observations_fts f JOIN observations o ON o.obs_id = f.obs_id
                                WHERE observations_fts MATCH ?{extra_where}
                                ORDER BY sc ASC, o.timestamp DESC LIMIT ?;""", [expr, *params, lim])
                            rows = cur.fetchall()
                        except sqlite3.OperationalError:
                            rows = []
                        if rows:
                            break
                if not rows:
                    ql = query.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                    pat = f"%{ql}%"
                    cur.execute(f"""SELECT o.obs_id,o.workspace,o.track_id,o.cid,o.kind,o.title,o.summary,o.created_at,o.timestamp,0.0
                        FROM observations o WHERE (LOWER(o.title) LIKE ? ESCAPE '\\' OR LOWER(o.summary) LIKE ? ESCAPE '\\' OR LOWER(o.content) LIKE ? ESCAPE '\\'){extra_where}
                        ORDER BY o.timestamp DESC LIMIT ?;""", [pat, pat, pat, *params, lim])
                    rows = cur.fetchall()
                return [{"obs_id": r[0], "workspace": r[1], "track_id": r[2], "cid": r[3][:8], "kind": r[4], "title": r[5], "summary": r[6][:140], "created_at": r[7], "timestamp": r[8], "score": round(float(r[9] or 0.0), 4)} for r in rows]
        except sqlite3.Error as e:
            logger.debug("search_observations 异常 [%s]: %s", query, e)
            return []

    def timeline_observations(self, anchor_obs_id: Optional[str] = None, workspace: Optional[str] = None, track_id: Optional[str] = None, cid: Optional[str] = None, before: int = 3, after: int = 3, limit: int = 10) -> List[Dict[str, Any]]:
        if not self.db_path.exists():
            return []
        try:
            with closing(self._open_conn()) as conn, conn:
                cur = conn.cursor()
                if anchor_obs_id:
                    cur.execute("SELECT obs_id,workspace,track_id,cid,kind,title,summary,created_at,timestamp,rowid FROM observations WHERE obs_id = ?;", (anchor_obs_id,))
                    anc = cur.fetchone()
                    if not anc:
                        return []
                    ws, trk, ats, arid = anc[1], anc[2], anc[8], anc[9]
                    cur.execute("SELECT obs_id,workspace,track_id,cid,kind,title,summary,created_at,timestamp FROM observations WHERE workspace=? AND track_id=? AND (timestamp < ? OR (timestamp = ? AND rowid < ?)) ORDER BY timestamp DESC, rowid DESC LIMIT ?;", (ws, trk, ats, ats, arid, max(0, int(before))))
                    pre = list(reversed(cur.fetchall()))
                    cur.execute("SELECT obs_id,workspace,track_id,cid,kind,title,summary,created_at,timestamp FROM observations WHERE workspace=? AND track_id=? AND (timestamp > ? OR (timestamp = ? AND rowid > ?)) ORDER BY timestamp ASC, rowid ASC LIMIT ?;", (ws, trk, ats, ats, arid, max(0, int(after))))
                    post = cur.fetchall()
                    seq = pre + [anc] + post
                    return [{"obs_id": r[0], "workspace": r[1], "track_id": r[2], "cid": r[3][:8], "kind": r[4], "title": r[5], "summary": r[6][:140], "created_at": r[7], "timestamp": r[8], "is_anchor": r[0] == anchor_obs_id} for r in seq]
                conds, params = [], []
                if workspace:
                    conds.append("workspace = ?"); params.append(workspace)
                if track_id:
                    conds.append("track_id = ?"); params.append(track_id)
                if cid:
                    conds.append("cid LIKE ?"); params.append(f"{cid}%")
                where = (" WHERE " + " AND ".join(conds)) if conds else ""
                cur.execute(f"SELECT obs_id,workspace,track_id,cid,kind,title,summary,created_at,timestamp FROM observations{where} ORDER BY timestamp DESC LIMIT ?;", [*params, max(1, int(limit))])
                seq = list(reversed(cur.fetchall()))
                return [{"obs_id": r[0], "workspace": r[1], "track_id": r[2], "cid": r[3][:8], "kind": r[4], "title": r[5], "summary": r[6][:140], "created_at": r[7], "timestamp": r[8], "is_anchor": False} for r in seq]
        except sqlite3.Error as e:
            logger.debug("timeline_observations 异常: %s", e)
            return []

    def get_observations(self, obs_ids: List[str]) -> List[Dict[str, Any]]:
        ids = [str(x).strip() for x in (obs_ids or []) if str(x).strip()]
        if not ids or not self.db_path.exists():
            return []
        try:
            with closing(self._open_conn()) as conn, conn:
                cur = conn.cursor()
                ph = ",".join("?" for _ in ids)
                cur.execute(f"SELECT obs_id,workspace,track_id,cid,kind,title,summary,content,files_json,metadata_json,created_at,timestamp FROM observations WHERE obs_id IN ({ph});", ids)
                by_id = {r[0]: {"obs_id": r[0], "workspace": r[1], "track_id": r[2], "cid": r[3], "kind": r[4], "title": r[5], "summary": r[6], "content": r[7], "files": json.loads(r[8] or "[]"), "metadata": json.loads(r[9] or "{}"), "created_at": r[10], "timestamp": r[11]} for r in cur.fetchall()}
                return [by_id[i] for i in ids if i in by_id]
        except sqlite3.Error as e:
            logger.debug("get_observations 异常: %s", e)
            return []
