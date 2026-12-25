"""
Antigravity 2.0 Project Builder - Snapshot & Rollback Engine
负责工程版本的全量快照捕获、元数据管理与秒级回退
"""
import os
import stat
import json
import shutil
import time
import re
import fnmatch
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional, Union

from agy_builder.atomic_fs import atomic_write_json

logger = logging.getLogger(__name__)

CACHEDIR_TAG_SIGNATURE = b"Signature: 8a477f597d28d172789f06886806bc55"
LARGE_FILE_WARN_BYTES = 50 * 1024 * 1024   # 50 MB
LARGE_DIR_WARN_BYTES = 200 * 1024 * 1024   # 200 MB

class SnapshotManager:
    @staticmethod
    def get_snapshots_dir(project_path: str) -> Path:
        p = Path(project_path).resolve()
        legacy_dir = p / ".snapshots"
        standard_dir = p / ".agents" / ".snapshots"
        if legacy_dir.exists() and not standard_dir.exists():
            return legacy_dir
        standard_dir.mkdir(parents=True, exist_ok=True)
        return standard_dir

    @staticmethod
    def load_snapshot_ignore_patterns(project_root: Union[str, Path]) -> List[str]:
        """读取工程根目录 .snapshotignore 排除规则（注释与空行自动跳过，保留前导 / 锚定语义，跳过不支持的 ! 否定行）"""
        ignore_file = Path(project_root).resolve() / ".snapshotignore"
        if not ignore_file.is_file():
            return []
        try:
            raw_text = ignore_file.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            logger.debug("读取 .snapshotignore 失败 [%s]: %s", ignore_file, e)
            return []

        patterns: List[str] = []
        for raw_line in raw_text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("!"):
                logger.debug("暂不支持 .snapshotignore 反排除规则，已跳过: %s", line)
                continue
            line = line.replace("\\", "/")
            if line.startswith("./"):
                line = "/" + line[2:]
            while "//" in line:
                line = line.replace("//", "/")
            if line == "/":
                continue
            patterns.append(line)
        return patterns

    @staticmethod
    def _match_glob_path(path_str: str, pat_str: str) -> bool:
        """按路径段匹配通配符规则（支持 * / ? / ** 多级目录通配，大小写由调用方归一化）。"""
        p_segs = path_str.split("/")
        pat_segs = pat_str.split("/")

        def _dp(i: int, j: int) -> bool:
            if j == len(pat_segs):
                return i == len(p_segs)
            if pat_segs[j] == "**":
                return _dp(i, j + 1) or (i < len(p_segs) and _dp(i + 1, j))
            if i == len(p_segs):
                return False
            return fnmatch.fnmatchcase(p_segs[i], pat_segs[j]) and _dp(i + 1, j + 1)

        return _dp(0, 0)

    @classmethod
    def is_snapshot_ignored(cls, rel_posix: str, patterns: List[str]) -> bool:
        """判定相对路径（POSIX 格式）是否命中 .snapshotignore 规则；.snapshotignore 本身永不排除。"""
        if not patterns:
            return False
        rel = rel_posix.replace("\\", "/").strip("/")
        if not rel or rel.lower() == ".snapshotignore":
            return False

        ci = os.name == "nt"
        norm_rel = rel.lower() if ci else rel
        rel_parts = norm_rel.split("/")
        prefixes = ["/".join(rel_parts[:i]) for i in range(1, len(rel_parts) + 1)]

        for pat in patterns:
            anchored = pat.startswith("/")
            clean_pat = pat.lstrip("/").rstrip("/")
            if not clean_pat:
                continue
            norm_pat = clean_pat.lower() if ci else clean_pat
            if anchored or "/" in norm_pat:
                if any(pref == norm_pat or cls._match_glob_path(pref, norm_pat) for pref in prefixes):
                    return True
            else:
                if any(fnmatch.fnmatchcase(part, norm_pat) for part in rel_parts):
                    return True
        return False

    @staticmethod
    def is_cachedir_tagged(dir_path: Union[str, Path]) -> bool:
        """检查目录是否包含符合标准签名的 CACHEDIR.TAG 文件。"""
        tag_file = Path(dir_path) / "CACHEDIR.TAG"
        if not tag_file.is_file():
            return False
        try:
            with open(tag_file, "rb") as f:
                return f.read(len(CACHEDIR_TAG_SIGNATURE)) == CACHEDIR_TAG_SIGNATURE
        except OSError:
            return False

    @classmethod
    def _has_cachedir_ancestor(cls, path_obj: Path, project_root: Path) -> bool:
        """检查路径自身（若为目录）或其至 project_root（不含）之间的父目录是否包含 CACHEDIR.TAG。"""
        try:
            cur = path_obj.resolve()
            root_resolved = project_root.resolve()
        except OSError:
            return False
        if not cur.is_dir():
            cur = cur.parent
        while cur != root_resolved and root_resolved in cur.parents:
            if cls.is_cachedir_tagged(cur):
                return True
            cur = cur.parent
        return False

    @classmethod
    def _has_snapshot_ignored_descendant(
        cls, target_dir: Path, project_root: Path, patterns: List[str]
    ) -> bool:
        """检查目录下是否存在受 .snapshotignore 或 CACHEDIR.TAG 保护的后代路径。"""
        if not target_dir.is_dir():
            return False
        for root, dirs, files in os.walk(target_dir):
            root_path = Path(root)
            if cls.is_cachedir_tagged(root_path):
                return True
            if not patterns:
                continue
            try:
                rel_root = root_path.resolve().relative_to(project_root).as_posix()
                if rel_root in ("", "."):
                    rel_root = ""
            except ValueError:
                return False
            for dn in dirs:
                sub_rel = f"{rel_root}/{dn}" if rel_root else dn
                if cls.is_snapshot_ignored(sub_rel, patterns):
                    return True
            for fn in files:
                file_rel = f"{rel_root}/{fn}" if rel_root else fn
                if cls.is_snapshot_ignored(file_rel, patterns):
                    return True
        return False

    @classmethod
    def _prune_unprotected_dir(
        cls,
        target_dir: Path,
        project_root: Path,
        ignore_patterns: List[str],
        skip_names: Optional[set] = None,
    ) -> None:
        """清理目录内未受 .snapshotignore 或 CACHEDIR.TAG 保护的旧文件与旧子目录。"""
        if not target_dir.is_dir():
            return
        skips = skip_names or set()
        for child in list(target_dir.iterdir()):
            if child.name in skips:
                continue
            try:
                rel = child.resolve().relative_to(project_root).as_posix()
            except ValueError:
                rel = child.name
            if ignore_patterns and cls.is_snapshot_ignored(rel, ignore_patterns):
                continue
            if child.is_dir():
                if cls.is_cachedir_tagged(child):
                    continue
                if cls._has_snapshot_ignored_descendant(child, project_root, ignore_patterns):
                    cls._prune_unprotected_dir(child, project_root, ignore_patterns)
                else:
                    cls._force_rmtree(child)
            else:
                try:
                    child.unlink(missing_ok=True)
                except OSError as e:
                    logger.debug("清理旧文件失败 [%s]: %s", child, e)

    @classmethod
    def _merge_restore_dir(
        cls,
        src_dir: Path,
        dst_dir: Path,
        backup_root: Path,
        project_root: Path,
        ignore_patterns: List[str],
        skip_names: Optional[set] = None,
    ) -> None:
        """安全合并恢复目录：跳过受忽略/CACHEDIR.TAG 保护项，并处理文件↔目录同名类型切换。"""
        if dst_dir.exists() and not dst_dir.is_dir():
            dst_dir.unlink(missing_ok=True)
        dst_dir.mkdir(parents=True, exist_ok=True)

        skips = skip_names or set()
        for child in src_dir.iterdir():
            if child.name in skips:
                continue
            rel = child.relative_to(backup_root).as_posix()
            if ignore_patterns and cls.is_snapshot_ignored(rel, ignore_patterns):
                continue
            dst_child = dst_dir / child.name
            if child.is_dir():
                if cls.is_cachedir_tagged(child) or (dst_child.is_dir() and cls.is_cachedir_tagged(dst_child)):
                    continue
                if dst_child.exists() and not dst_child.is_dir():
                    dst_child.unlink(missing_ok=True)
                cls._merge_restore_dir(child, dst_child, backup_root, project_root, ignore_patterns)
            else:
                if dst_child.exists() and dst_child.is_dir():
                    if cls._has_snapshot_ignored_descendant(dst_child, project_root, ignore_patterns):
                        logger.warning("⚠️ 回退冲突跳过：工作区目录 [%s] 含受保护资产，无法覆盖为文件", rel)
                        continue
                    cls._force_rmtree(dst_child)
                dst_child.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(child, dst_child)

    @staticmethod
    def _collect_large_asset_warnings(
        backup_root: Path,
        backed_up_files: List[str],
        file_threshold_bytes: Optional[int] = None,
        dir_threshold_bytes: Optional[int] = None,
    ) -> List[str]:
        """统计已备份文件与顶层目录体积，对超阈值资产生成 .snapshotignore 建议预警。"""
        f_limit = LARGE_FILE_WARN_BYTES if file_threshold_bytes is None else file_threshold_bytes
        d_limit = LARGE_DIR_WARN_BYTES if dir_threshold_bytes is None else dir_threshold_bytes
        warnings: List[str] = []
        top_dir_sizes: Dict[str, int] = {}

        for rel_raw in backed_up_files:
            rel_posix = rel_raw.replace("\\", "/")
            fp = backup_root / rel_posix
            try:
                size_b = fp.stat().st_size if fp.is_file() else 0
            except OSError:
                continue
            if size_b >= f_limit:
                mb = size_b / (1024 * 1024)
                warnings.append(
                    f"⚠️ [快照体积预警] 单文件 [{rel_posix}] 达 {mb:.2f} MB，建议加入 .snapshotignore 避免快照膨胀"
                )
            if "/" in rel_posix:
                top_dir = rel_posix.split("/", 1)[0]
                top_dir_sizes[top_dir] = top_dir_sizes.get(top_dir, 0) + size_b

        for top_dir, total_b in sorted(top_dir_sizes.items()):
            if total_b >= d_limit:
                mb = total_b / (1024 * 1024)
                warnings.append(
                    f"⚠️ [快照体积预警] 目录 [/{top_dir}/] 总计 {mb:.2f} MB，建议加入 .snapshotignore 排除缓存/产物"
                )
        return warnings

    @staticmethod
    def is_sqlite_file(file_path: Union[str, Path]) -> bool:
        """判断指定文件是否为合法 SQLite 数据库文件 (通过扩展名及文件头 16 字节魔数判定)"""
        fp = Path(file_path)
        if not fp.is_file():
            return False
        name = fp.name.lower()
        if name.endswith(("-wal", "-shm", "-journal")):
            return False
        ext = fp.suffix.lower()
        if ext in [".db", ".sqlite", ".sqlite3"]:
            return True
        try:
            if fp.stat().st_size >= 16:
                with open(fp, "rb") as f:
                    header = f.read(16)
                    return header.startswith(b"SQLite format 3\x00")
        except OSError:
            return False
        return False

    @staticmethod
    def online_backup_sqlite(src_path: Union[str, Path], dest_path: Union[str, Path]) -> Dict[str, Any]:
        """
        使用 SQLite 原生在线备份 API (Connection.backup) 执行零锁一致性快照
        - 自动合并 WAL 预写日志，生成干净的单一数据库镜像
        - 规避 Windows WinError 32 文件并发锁定
        - 提取数据库表清单与统计元数据
        """
        import sqlite3
        s_p = Path(src_path).resolve()
        d_p = Path(dest_path).resolve()
        d_p.parent.mkdir(parents=True, exist_ok=True)
        try:
            src_conn = sqlite3.connect(f"file:{s_p.as_posix()}?mode=ro", uri=True)
            dest_conn = sqlite3.connect(str(d_p))
            with dest_conn:
                src_conn.backup(dest_conn)
            cur = dest_conn.cursor()
            tables = [row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()]
            dest_conn.close()
            src_conn.close()
            size_bytes = d_p.stat().st_size if d_p.exists() else 0
            return {
                "success": True,
                "method": "online_backup",
                "tables": tables,
                "tables_count": len(tables),
                "size_bytes": size_bytes
            }
        except Exception as e:
            logger.debug("SQLite 原生在线备份降级为二进制复制 [%s]: %s", s_p, e)
            try:
                d_p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(s_p, d_p)
                size_bytes = d_p.stat().st_size if d_p.exists() else 0
                return {
                    "success": True,
                    "method": "file_copy_fallback",
                    "tables": [],
                    "tables_count": 0,
                    "size_bytes": size_bytes
                }
            except OSError as fe:
                logger.error("SQLite 备份彻底失败 [%s]: %s", s_p, fe)
                return {
                    "success": False,
                    "error": str(fe)
                }

    @classmethod
    def create_snapshot(
        cls,
        project_path: str,
        description: str,
        trigger: str = "manual",
        retention_limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """创建当前工程的完整版本快照，支持敏感凭据脱敏与保留数量限制"""
        p = Path(project_path).resolve()
        if not p.exists():
            raise FileNotFoundError(f"项目目录不存在: {project_path}")

        snapshots_dir = cls.get_snapshots_dir(project_path)
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        snapshot_id = f"snap_{timestamp}_{int(time.time() * 1000) % 1000:03d}"
        target_snap_dir = snapshots_dir / snapshot_id
        target_snap_dir.mkdir(parents=True, exist_ok=True)

        files_backup_dir = target_snap_dir / "backup"
        files_backup_dir.mkdir(parents=True, exist_ok=True)

        # 智能动态检测需要备份的项目全量文件与目录（排除临时文件与缓存）
        EXCLUDE_ROOT_NAMES = {
            ".snapshots", ".git", ".venv", "venv", "__pycache__",
            "node_modules", ".pytest_cache", ".tmp.drivedownload", ".tmp.driveupload",
            "scratch", "archive", "dist"
        }
        SENSITIVE_EXCLUDE_EXACT = {
            ".env", ".env.local", ".env.production", ".env.development", ".env.test",
            "secrets.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "server.key"
        }
        SENSITIVE_EXTENSIONS = {".key", ".pem", ".pfx", ".p12", ".cer", ".crt", ".kdbx"}

        def is_sensitive(name: str) -> bool:
            lower = name.lower()
            # 模板示例文件 (.env.example, .env.sample 等) 不包含真实密钥，允许备份与基线追踪
            if lower in [".env.example", ".env.sample", ".env.template"] or lower.endswith(".example") or lower.endswith(".sample"):
                return False
            if name in SENSITIVE_EXCLUDE_EXACT or lower in SENSITIVE_EXCLUDE_EXACT:
                return True
            if lower.startswith(".env"):
                return True
            if any(lower.endswith(ext) for ext in SENSITIVE_EXTENSIONS):
                return True
            return False

        MEDIA_EXCLUDE_EXTENSIONS = {
            ".mp4", ".mkv", ".mov", ".avi", ".flv", ".wmv", ".iso", ".zip", ".tar.gz", ".tar",
            ".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"
        }

        ignore_patterns = cls.load_snapshot_ignore_patterns(p)

        def ignore_filter(dir_path, names):
            ignored = set()
            dir_p = Path(dir_path)
            if cls.is_cachedir_tagged(dir_p):
                return set(names)
            rel_dir = ""
            if ignore_patterns:
                try:
                    rel_dir = dir_p.resolve().relative_to(p).as_posix()
                    if rel_dir in ("", "."):
                        rel_dir = ""
                except ValueError:
                    rel_dir = ""
            for n in names:
                if n in [
                    ".snapshots", "__pycache__", ".git", ".pytest_cache",
                    "cache", "snapshots", ".orphaned_rescue", "scratch",
                    ".tmp.driveupload", ".tmp.drivedownload"
                ]:
                    ignored.add(n)
                if is_sensitive(n):
                    ignored.add(n)
                # 排除伴生的 WAL/SHM 临时文件，由 SQLite 在线备份统一整合
                if n.endswith(("-wal", "-shm", "-journal")):
                    ignored.add(n)
                # 排除超大音视频原片与压缩包，避免快照几何级撑爆磁盘
                if any(n.lower().endswith(ext) for ext in MEDIA_EXCLUDE_EXTENSIONS):
                    ignored.add(n)
                # 排除小说类已有的冗余旧备份目录以免重复膨胀
                if n == "backup" and "state" in str(dir_path):
                    ignored.add(n)
                if cls.is_cachedir_tagged(dir_p / n):
                    ignored.add(n)
                if ignore_patterns:
                    rel_item = f"{rel_dir}/{n}" if rel_dir else n
                    if cls.is_snapshot_ignored(rel_item, ignore_patterns):
                        ignored.add(n)
            return ignored

        backed_up_files = []
        sqlite_databases = []

        for src_item in p.iterdir():
            if src_item.name in EXCLUDE_ROOT_NAMES or is_sensitive(src_item.name):
                continue
            if src_item.name.endswith(("-wal", "-shm", "-journal")):
                continue
            if ignore_patterns and cls.is_snapshot_ignored(src_item.name, ignore_patterns):
                continue
            if src_item.is_dir() and cls.is_cachedir_tagged(src_item):
                continue

            dest_item = files_backup_dir / src_item.name
            if src_item.is_dir():
                shutil.copytree(src_item, dest_item, ignore=ignore_filter, dirs_exist_ok=True)
                for root, _, fnames in os.walk(dest_item):
                    for fn in fnames:
                        rel = Path(root, fn).relative_to(files_backup_dir)
                        backed_up_files.append(str(rel))
            else:
                dest_item.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_item, dest_item)
                backed_up_files.append(src_item.name)

        # 扫描并应用 SQLite 在线双模备份 (统一整合 WAL，产出干净的一致性镜像)
        for root, dirs, fnames in os.walk(p):
            root_path = Path(root)
            rel_root = os.path.relpath(root, p)
            rel_root_posix = "" if rel_root in ("", ".") else Path(rel_root).as_posix()
            if (rel_root_posix and cls.is_cachedir_tagged(root_path)) or (
                rel_root_posix and (
                    any(part in EXCLUDE_ROOT_NAMES for part in Path(rel_root_posix).parts)
                    or (ignore_patterns and cls.is_snapshot_ignored(rel_root_posix, ignore_patterns))
                )
            ):
                dirs[:] = []
                continue
            dirs[:] = [
                d for d in dirs
                if d not in EXCLUDE_ROOT_NAMES
                and not cls.is_cachedir_tagged(root_path / d)
                and not (ignore_patterns and cls.is_snapshot_ignored(f"{rel_root_posix}/{d}" if rel_root_posix else d, ignore_patterns))
            ]
            for fn in fnames:
                if is_sensitive(fn) or fn.endswith(("-wal", "-shm", "-journal")):
                    continue
                rel_posix = f"{rel_root_posix}/{fn}" if rel_root_posix else fn
                if ignore_patterns and cls.is_snapshot_ignored(rel_posix, ignore_patterns):
                    continue
                src_file = Path(root) / fn
                if cls.is_sqlite_file(src_file):
                    rel = src_file.relative_to(p)
                    dest_file = files_backup_dir / rel
                    res_backup = cls.online_backup_sqlite(src_file, dest_file)
                    if res_backup.get("success"):
                        sqlite_databases.append({
                            "path": rel.as_posix(),
                            "method": res_backup.get("method"),
                            "tables": res_backup.get("tables", []),
                            "tables_count": res_backup.get("tables_count", 0),
                            "size_bytes": res_backup.get("size_bytes", 0)
                        })
                        # 确保备份目录中不残留伴生文件
                        for ext in ["-wal", "-shm", "-journal"]:
                            companion = dest_file.with_name(dest_file.name + ext)
                            if companion.exists():
                                try:
                                    companion.unlink()
                                except OSError as oe:
                                    logger.debug("清理快照伴生文件失败: %s", oe)

        large_warnings = cls._collect_large_asset_warnings(files_backup_dir, backed_up_files)
        for lw in large_warnings:
            logger.warning("%s", lw)

        meta = {
            "snapshot_id": snapshot_id,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "description": description,
            "trigger": trigger,
            "files_count": len(backed_up_files),
            "files": backed_up_files,
            "sqlite_databases": sqlite_databases
        }
        if large_warnings:
            meta["large_asset_warnings"] = large_warnings

        # 原子写入快照元数据
        atomic_write_json(target_snap_dir / "meta.json", meta)

        # 同步写入工作区状态指纹供 auto_snapshot 变动检测使用
        try:
            state_file = snapshots_dir / ".last_state.json"
            manifest = {}
            for root, dirs, files in os.walk(p):
                root_path = Path(root)
                rel_root = os.path.relpath(root, p)
                rel_root_posix = "" if rel_root in ("", ".") else Path(rel_root).as_posix()
                if (rel_root_posix and cls.is_cachedir_tagged(root_path)) or (
                    rel_root_posix and (
                        any(part in EXCLUDE_ROOT_NAMES for part in Path(rel_root_posix).parts)
                        or (ignore_patterns and cls.is_snapshot_ignored(rel_root_posix, ignore_patterns))
                    )
                ):
                    dirs[:] = []
                    continue
                dirs[:] = [
                    d for d in dirs
                    if d not in EXCLUDE_ROOT_NAMES
                    and not cls.is_cachedir_tagged(root_path / d)
                    and not (ignore_patterns and cls.is_snapshot_ignored(f"{rel_root_posix}/{d}" if rel_root_posix else d, ignore_patterns))
                ]
                for fn in files:
                    if fn.endswith((".pyc", ".tmp", ".log", ".lock")) or is_sensitive(fn):
                        continue
                    fp = Path(root) / fn
                    rel = fp.relative_to(p).as_posix()
                    if ignore_patterns and cls.is_snapshot_ignored(rel, ignore_patterns):
                        continue
                    try:
                        manifest[rel] = int(fp.stat().st_mtime)
                    except OSError as e:
                        logger.debug("获取文件状态失败 [%s]: %s", fp, e)
            atomic_write_json(state_file, manifest)
        except OSError as e:
            logger.warning("写入快照基线清单失败 [%s]: %s", state_file, e)

        # 若设置了最大保留上限，自动淘汰超量历史快照
        if retention_limit is not None and retention_limit > 0:
            cls.prune_snapshots(project_path, keep=retention_limit)

        return meta

    @staticmethod
    def _force_rmtree(target_dir: Union[str, Path]) -> None:
        """强制递归删除目录，自动剥离 Windows 只读属性 (0o40555 / S_IREAD)，杜绝空目录壳残留"""
        def _on_rm_error(func, path, exc_info):
            try:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
                func(path)
            except OSError as e:
                logger.debug("强制剥离只读属性删除失败 [%s]: %s", path, e)
        shutil.rmtree(target_dir, onerror=_on_rm_error)

    @classmethod
    def prune_snapshots(cls, project_path: str, keep: int = 5) -> int:
        """淘汰最旧的历史快照，保留最近 keep 个快照，释放磁盘空间"""
        if keep < 1:
            keep = 1
        snapshots_dir = cls.get_snapshots_dir(project_path)
        snapshots = cls.list_snapshots(project_path)
        if len(snapshots) <= keep:
            return 0

        to_prune = snapshots[keep:]
        pruned_count = 0
        for s in to_prune:
            snap_id = s.get("snapshot_id")
            if not snap_id:
                continue
            snap_dir = snapshots_dir / snap_id
            if snap_dir.exists() and snap_dir.is_dir():
                try:
                    cls._force_rmtree(snap_dir)
                    pruned_count += 1
                except OSError as e:
                    logger.warning("清理旧快照失败 [%s]: %s", snap_dir, e)
        return pruned_count

    @classmethod
    def list_snapshots(cls, project_path: str) -> List[Dict[str, Any]]:
        """获取项目的所有历史快照列表，按时间倒序排列"""
        p = Path(project_path).resolve()
        candidate_dirs = [p / ".agents" / ".snapshots", p / ".snapshots"]
        snapshots = []
        seen_ids = set()

        for snapshots_dir in candidate_dirs:
            if not snapshots_dir.exists():
                continue
            for item in snapshots_dir.iterdir():
                if item.is_dir():
                    meta_file = None
                    if os.path.exists(item / "meta.json"):
                        meta_file = item / "meta.json"
                    elif (item / "snapshot_meta.json").exists():
                        meta_file = item / "snapshot_meta.json"

                    if meta_file:
                        try:
                            with open(meta_file, "r", encoding="utf-8") as f:
                                meta = json.load(f)
                                snap_id = meta.get("snapshot_id", item.name)
                                if snap_id not in seen_ids:
                                    meta["snapshot_id"] = snap_id
                                    snapshots.append(meta)
                                    seen_ids.add(snap_id)
                        except (json.JSONDecodeError, OSError) as e:
                            logger.warning("解析快照元数据失败 [%s]: %s", meta_file, e)
                            if item.name not in seen_ids:
                                snapshots.append({
                                    "snapshot_id": item.name,
                                    "corrupted": True,
                                    "error": str(e),
                                    "meta_file": str(meta_file)
                                })
                                seen_ids.add(item.name)
                    elif item.name.startswith("snap_") and item.name not in seen_ids:
                        snapshots.append({
                            "snapshot_id": item.name,
                            "created_at": "",
                            "description": "无元数据历史快照",
                            "corrupted": True,
                            "error": "missing meta.json"
                        })
                        seen_ids.add(item.name)

        # 倒序排列
        snapshots.sort(key=lambda x: x.get("snapshot_id", ""), reverse=True)
        return snapshots

    @classmethod
    def restore_snapshot(cls, project_path: str, snapshot_id: str) -> Dict[str, Any]:
        """将工程秒级回退至指定快照"""
        p = Path(project_path).resolve()
        snapshots_dir = cls.get_snapshots_dir(project_path)
        target_snap_dir = snapshots_dir / snapshot_id

        meta_file = None
        if (target_snap_dir / "meta.json").exists():
            meta_file = target_snap_dir / "meta.json"
        elif (target_snap_dir / "snapshot_meta.json").exists():
            meta_file = target_snap_dir / "snapshot_meta.json"

        if not target_snap_dir.exists() or meta_file is None:
            raise FileNotFoundError(f"未找到快照: {snapshot_id}")

        # 1. 回退前自动创建安全救援快照
        rescue_meta = cls.create_snapshot(project_path, f"回退操作前自动创建的安全快照 (Before Rollback to {snapshot_id})", trigger="auto_safety")

        # 2. 从快照备份覆盖文件
        files_backup_dir = target_snap_dir / "backup"
        if not files_backup_dir.exists():
            # 兼容老版本或直接放置在快照根目录的情况
            files_backup_dir = target_snap_dir

        # 收集快照备份中的所有顶层项名称
        backup_item_names = {
            item.name for item in files_backup_dir.iterdir()
            if item.name not in ["meta.json", "snapshot_meta.json", "backup", ".snapshots"]
        }

        # 安全救援当前工程中快照之外新增的孤儿文件/目录 (严禁物理硬删除！防止误杀用户小说草稿、工程图纸等数据资产)
        EXCLUDE_CLEAN = {
            ".snapshots", ".git", ".venv", "venv", "__pycache__", 
            "node_modules", ".pytest_cache", ".tmp.drivedownload", ".tmp.driveupload"
        }
        ignore_patterns = cls.load_snapshot_ignore_patterns(p)
        rescue_root = snapshots_dir / ".orphaned_rescue"
        rescue_session_dir = rescue_root / f"rescue_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # 1) 收集快照备份中的所有相对文件路径
        backup_files_rel = set()
        for root, dirs, files in os.walk(files_backup_dir):
            for fn in files:
                if fn in ["meta.json", "snapshot_meta.json"]:
                    continue
                fp = Path(root) / fn
                rel = fp.relative_to(files_backup_dir).as_posix()
                backup_files_rel.add(rel)

        # 2) 递归扫描当前工程所有文件，识别孤儿文件（受 .snapshotignore 或 CACHEDIR.TAG 排除的目录/文件绝不误搬）
        orphaned_files = []
        for root, dirs, files in os.walk(p):
            root_path = Path(root)
            rel_root = root_path.relative_to(p)
            rel_root_posix = "" if not rel_root.parts else rel_root.as_posix()
            if (rel_root_posix and cls.is_cachedir_tagged(root_path)) or any(part in EXCLUDE_CLEAN for part in rel_root.parts) or (
                ignore_patterns and rel_root_posix and cls.is_snapshot_ignored(rel_root_posix, ignore_patterns)
            ):
                dirs[:] = []
                continue
            if rel_root.parts and rel_root.parts[0] == ".agents":
                dirs[:] = []
                continue  # .agents 目录内部由后续逻辑单独处理
            dirs[:] = [
                d for d in dirs
                if d not in EXCLUDE_CLEAN
                and not (not rel_root.parts and d == ".agents")
                and not cls.is_cachedir_tagged(root_path / d)
                and not (ignore_patterns and cls.is_snapshot_ignored(f"{rel_root_posix}/{d}" if rel_root_posix else d, ignore_patterns))
            ]
            for fn in files:
                fp = Path(root) / fn
                rel = fp.relative_to(p).as_posix()
                if ignore_patterns and cls.is_snapshot_ignored(rel, ignore_patterns):
                    continue
                if rel not in backup_files_rel:
                    orphaned_files.append((fp, rel))

        rescued_records = []
        if orphaned_files:
            rescue_session_dir.mkdir(parents=True, exist_ok=True)
            for fp, rel in orphaned_files:
                dest_rescue = rescue_session_dir / Path(rel)
                dest_rescue.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.move(str(fp), str(dest_rescue))
                    size_b = dest_rescue.stat().st_size if dest_rescue.exists() else 0
                    rescued_records.append({
                        "relative_path": rel,
                        "size_bytes": size_b,
                        "rescued_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })
                    logger.info("🛡️ [防误杀安全箱] 发现深层未受管资产 [%s]，已安全转移至: %s", rel, dest_rescue)
                except Exception as e:
                    logger.warning("救援转移孤儿资产失败 [%s]: %s", fp, e)

            # 写入救援清单 meta.json
            manifest_file = rescue_session_dir / "meta.json"
            manifest_data = {
                "session_id": rescue_session_dir.name,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "restored_snapshot_id": snapshot_id,
                "rescued_count": len(rescued_records),
                "rescued_files": rescued_records
            }
            try:
                with open(manifest_file, "w", encoding="utf-8") as mf:
                    json.dump(manifest_data, mf, indent=2, ensure_ascii=False)
            except Exception as me:
                logger.warning("写入救援清单失败: %s", me)

        # 3) 清除顶层中完全属于孤儿的残余目录（其中的孤儿文件已转移；受 .snapshotignore 或 CACHEDIR.TAG 排除的绝不删除）
        for cur_item in list(p.iterdir()):
            if cur_item.name in EXCLUDE_CLEAN or cur_item.name in [".agents", "manage.py", "项目管理.bat"]:
                continue
            if ignore_patterns and cls.is_snapshot_ignored(cur_item.name, ignore_patterns):
                continue
            if cur_item.is_dir() and (
                cls.is_cachedir_tagged(cur_item)
                or cls._has_snapshot_ignored_descendant(cur_item, p, ignore_patterns)
            ):
                continue
            if cur_item.name not in backup_item_names:
                if cur_item.is_dir():
                    cls._force_rmtree(cur_item)

        for item in files_backup_dir.iterdir():
            if item.name in ["meta.json", "snapshot_meta.json", "backup", ".snapshots"]:
                continue
            if ignore_patterns and cls.is_snapshot_ignored(item.name, ignore_patterns):
                continue
            dest = p / item.name
            if item.name == ".agents":
                # 对 .agents 目录特殊处理，避免破坏 .snapshots 目录及受忽略/CACHEDIR.TAG 保护的资产
                dest.mkdir(parents=True, exist_ok=True)
                cls._prune_unprotected_dir(dest, p, ignore_patterns, skip_names={".snapshots"})
                cls._merge_restore_dir(item, dest, files_backup_dir, p, ignore_patterns, skip_names={".snapshots"})
            else:
                if item.is_dir():
                    if cls.is_cachedir_tagged(item) or (dest.is_dir() and cls.is_cachedir_tagged(dest)):
                        continue
                    if dest.exists() and not dest.is_dir():
                        dest.unlink(missing_ok=True)
                        shutil.copytree(item, dest)
                    elif dest.exists() and cls._has_snapshot_ignored_descendant(dest, p, ignore_patterns):
                        cls._prune_unprotected_dir(dest, p, ignore_patterns)
                        cls._merge_restore_dir(item, dest, files_backup_dir, p, ignore_patterns)
                    else:
                        if dest.exists():
                            cls._force_rmtree(dest)
                        shutil.copytree(item, dest)
                else:
                    if dest.exists() and dest.is_dir():
                        if cls._has_snapshot_ignored_descendant(dest, p, ignore_patterns):
                            logger.warning("⚠️ 回退冲突跳过：工作区目录 [%s] 含受保护资产，无法覆盖为文件", item.name)
                            continue
                        cls._force_rmtree(dest)
                    shutil.copy2(item, dest)

        with open(meta_file, "r", encoding="utf-8") as f:
            restored_meta = json.load(f)

        # 针对 SQLite 数据库：清理工作区可能残留的伴生 -wal / -shm / -journal 脏日志文件
        for db_entry in restored_meta.get("sqlite_databases", []):
            db_rel = db_entry.get("path")
            if db_rel:
                if ignore_patterns and cls.is_snapshot_ignored(db_rel, ignore_patterns):
                    continue
                target_db = p / db_rel
                if cls._has_cachedir_ancestor(target_db, p):
                    continue
                for ext in ["-wal", "-shm", "-journal"]:
                    dirty_wal = target_db.with_name(target_db.name + ext)
                    if dirty_wal.exists():
                        try:
                            dirty_wal.unlink()
                            logger.info("🧹 清理工作区旧 WAL 脏日志: %s", dirty_wal)
                        except OSError as we:
                            logger.debug("清理旧 WAL 失败: %s", we)

        return {
            "status": "success",
            "success": True,
            "restored_snapshot_id": snapshot_id,
            "restored_snapshot_description": restored_meta.get("description", ""),
            "safety_snapshot_id": rescue_meta["snapshot_id"]
        }

    @classmethod
    def list_rescues(cls, project_path: str) -> List[Dict[str, Any]]:
        """列出指定项目的所有孤儿资产安全救援记录"""
        p = Path(project_path).resolve()
        candidates = [
            p / ".agents" / ".snapshots" / ".orphaned_rescue",
            p / ".snapshots" / ".orphaned_rescue",
            p / ".orphaned_rescue"
        ]
        rescue_root = next((c for c in candidates if c.exists()), None)
        if not rescue_root:
            return []

        sessions = []
        for s_dir in rescue_root.iterdir():
            if s_dir.is_dir() and s_dir.name.startswith("rescue_"):
                meta_file = s_dir / "meta.json"
                if meta_file.exists():
                    try:
                        with open(meta_file, "r", encoding="utf-8") as f:
                            data = json.load(f)
                            sessions.append(data)
                            continue
                    except Exception as e:
                        logger.warning("读取救援清单失败 [%s]: %s", meta_file, e)
                # 兼容无 meta.json 时的目录扫描
                files = []
                for rf in s_dir.rglob("*"):
                    if rf.is_file() and rf.name != "meta.json":
                        files.append({
                            "relative_path": rf.relative_to(s_dir).as_posix(),
                            "size_bytes": rf.stat().st_size
                        })
                sessions.append({
                    "session_id": s_dir.name,
                    "timestamp": datetime.fromtimestamp(s_dir.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    "rescued_count": len(files),
                    "rescued_files": files
                })

        sessions.sort(key=lambda x: x.get("session_id", ""), reverse=True)
        return sessions

    @classmethod
    def restore_from_rescue(cls, project_path: str, session_id: str, relative_path: Optional[str] = None) -> Dict[str, Any]:
        """从安全救援箱中一键找回指定文件或全部资产"""
        p = Path(project_path).resolve()
        candidates = [
            p / ".agents" / ".snapshots" / ".orphaned_rescue",
            p / ".snapshots" / ".orphaned_rescue",
            p / ".orphaned_rescue"
        ]
        rescue_root = next((c for c in candidates if c.exists()), None)
        if not rescue_root:
            return {"success": False, "error": f"救援记录未找到: {session_id}"}

        session_dir = rescue_root / session_id
        if not session_dir.exists():
            return {"success": False, "error": f"救援记录未找到: {session_id}"}

        restored_files = []
        if relative_path:
            src = session_dir / Path(relative_path)
            if not src.exists() or not src.is_file():
                return {"success": False, "error": f"救援箱中不存在文件: {relative_path}"}
            dest = p / Path(relative_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            restored_files.append(relative_path)
        else:
            for rf in session_dir.rglob("*"):
                if rf.is_file() and rf.name != "meta.json":
                    rel = rf.relative_to(session_dir).as_posix()
                    dest = p / Path(rel)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(rf, dest)
                    restored_files.append(rel)

        return {
            "success": True,
            "session_id": session_id,
            "restored_count": len(restored_files),
            "restored_files": restored_files
        }

    @classmethod
    def install_rollback_armor(cls, project_path: str) -> Path:
        """为业务应用安装独立的自包含秒级回退装甲脚本 (.agents/rollback.py)"""
        p = Path(project_path).resolve()
        agents_dir = p / ".agents"
        agents_dir.mkdir(parents=True, exist_ok=True)
        rollback_script = agents_dir / "rollback.py"

        script_content = '''"""
Antigravity App Standalone Rollback Armor (反重力业务应用自包含秒级回退装甲)
为当前应用提供完全独立的快照查看、版本捕获与秒级原子回退能力。
"""
import os
import sys
import json
import shutil
import time
from pathlib import Path

# 配置 UTF-8 输出
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, OSError, ValueError) as e:
        sys.stderr.write(f"Encoding init notice: {e}\\n")

APP_ROOT = Path(__file__).resolve().parent.parent
SNAPSHOTS_DIR = APP_ROOT / ".agents" / ".snapshots"

def list_snapshots():
    if not SNAPSHOTS_DIR.exists():
        print("暂无任何安全快照记录。")
        return []
    snapshots = []
    for item in SNAPSHOTS_DIR.iterdir():
        if item.is_dir() and item.name.startswith("snap_"):
            meta_file = item / "meta.json"
            if meta_file.exists():
                try:
                    with open(meta_file, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                        snapshots.append(meta)
                except (json.JSONDecodeError, OSError) as e:
                    sys.stderr.write(f"⚠️ 解析快照元数据失败 [{meta_file}]: {e}\\n")
    snapshots.sort(key=lambda x: x.get("snapshot_id", ""), reverse=True)
    return snapshots

def is_sqlite_file(file_path):
    fp = Path(file_path)
    if not fp.is_file():
        return False
    name = fp.name.lower()
    if name.endswith(("-wal", "-shm", "-journal")):
        return False
    ext = fp.suffix.lower()
    if ext in [".db", ".sqlite", ".sqlite3"]:
        return True
    try:
        if fp.stat().st_size >= 16:
            with open(fp, "rb") as f:
                header = f.read(16)
                return header.startswith(b"SQLite format 3\\x00")
    except OSError:
        return False
    return False

def online_backup_sqlite(src_path, dest_path):
    import sqlite3
    s_p = Path(src_path).resolve()
    d_p = Path(dest_path).resolve()
    d_p.parent.mkdir(parents=True, exist_ok=True)
    try:
        src_conn = sqlite3.connect(f"file:{s_p.as_posix()}?mode=ro", uri=True)
        dest_conn = sqlite3.connect(str(d_p))
        with dest_conn:
            src_conn.backup(dest_conn)
        cur = dest_conn.cursor()
        tables = [row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()]
        dest_conn.close()
        src_conn.close()
        size_bytes = d_p.stat().st_size if d_p.exists() else 0
        return {
            "success": True,
            "method": "online_backup",
            "tables": tables,
            "tables_count": len(tables),
            "size_bytes": size_bytes
        }
    except Exception as e:
        try:
            d_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s_p, d_p)
            size_bytes = d_p.stat().st_size if d_p.exists() else 0
            return {
                "success": True,
                "method": "file_copy_fallback",
                "tables": [],
                "tables_count": 0,
                "size_bytes": size_bytes
            }
        except OSError as fe:
            return {
                "success": False,
                "error": str(fe)
            }

def create_snapshot(desc="手动安全快照"):
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    snap_id = f"snap_{timestamp}_{int(time.time() * 1000) % 1000:03d}"
    target_dir = SNAPSHOTS_DIR / snap_id
    backup_dir = target_dir / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    EXCLUDE = {".snapshots", ".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
    
    def ignore_filter(dir_path, names):
        ignored = set()
        for n in names:
            if n in [".snapshots", "__pycache__", ".git", ".pytest_cache"]:
                ignored.add(n)
            if n.lower().endswith(("-wal", "-shm", "-journal")):
                ignored.add(n)
        return ignored

    backed_files = []
    sqlite_databases = []

    for item in APP_ROOT.iterdir():
        if item.name in EXCLUDE:
            continue
        dest = backup_dir / item.name
        if item.is_dir():
            if item.name == ".agents":
                dest.mkdir(parents=True, exist_ok=True)
                for sub in item.iterdir():
                    if sub.name in [".snapshots", "__pycache__"]:
                        continue
                    sub_dest = dest / sub.name
                    if sub.is_dir():
                        shutil.copytree(sub, sub_dest, ignore=ignore_filter, dirs_exist_ok=True)
                        for root, _, fnames in os.walk(sub_dest):
                            for fn in fnames:
                                rel = Path(root, fn).relative_to(backup_dir).as_posix()
                                backed_files.append(rel)
                    else:
                        if is_sqlite_file(sub):
                            bck_info = online_backup_sqlite(sub, sub_dest)
                            rel = sub_dest.relative_to(backup_dir).as_posix()
                            sqlite_databases.append({"relative_path": rel, "tables_count": bck_info.get("tables_count", 0), "size_bytes": bck_info.get("size_bytes", 0)})
                            backed_files.append(rel)
                        else:
                            shutil.copy2(sub, sub_dest)
                            backed_files.append(sub_dest.relative_to(backup_dir).as_posix())
            else:
                shutil.copytree(item, dest, ignore=ignore_filter, dirs_exist_ok=True)
                for root, _, fnames in os.walk(dest):
                    for fn in fnames:
                        fp = Path(root) / fn
                        rel = fp.relative_to(backup_dir).as_posix()
                        backed_files.append(rel)
                        if is_sqlite_file(fp):
                            orig_fp = APP_ROOT / rel
                            if orig_fp.exists():
                                bck_info = online_backup_sqlite(orig_fp, fp)
                                sqlite_databases.append({"relative_path": rel, "tables_count": bck_info.get("tables_count", 0), "size_bytes": bck_info.get("size_bytes", 0)})
        else:
            if item.name.lower().endswith(("-wal", "-shm", "-journal")):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            if is_sqlite_file(item):
                bck_info = online_backup_sqlite(item, dest)
                sqlite_databases.append({"relative_path": item.name, "tables_count": bck_info.get("tables_count", 0), "size_bytes": bck_info.get("size_bytes", 0)})
            else:
                shutil.copy2(item, dest)
            backed_files.append(item.name)
            
    meta = {
        "snapshot_id": snap_id,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "description": desc,
        "trigger": "app_standalone",
        "files_count": len(backed_files),
        "files": backed_files,
        "sqlite_databases": sqlite_databases
    }
    with open(target_dir / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    return meta

def list_rescues():
    rescue_root = SNAPSHOTS_DIR / ".orphaned_rescue"
    if not rescue_root.exists():
        print("暂无任何孤儿资产救援记录。")
        return []
    sessions = []
    for s_dir in rescue_root.iterdir():
        if s_dir.is_dir() and s_dir.name.startswith("rescue_"):
            meta_file = s_dir / "meta.json"
            if meta_file.exists():
                try:
                    with open(meta_file, "r", encoding="utf-8") as f:
                        sessions.append(json.load(f))
                        continue
                except Exception as e:
                    print(f"解析救援清单失败: {e}", file=sys.stderr)
            files = [f.relative_to(s_dir).as_posix() for f in s_dir.rglob("*") if f.is_file() and f.name != "meta.json"]
            sessions.append({
                "session_id": s_dir.name,
                "rescued_count": len(files),
                "rescued_files": files
            })
    sessions.sort(key=lambda x: x.get("session_id", ""), reverse=True)
    return sessions

def restore_rescue(session_id, target_file=None):
    rescue_root = SNAPSHOTS_DIR / ".orphaned_rescue"
    session_dir = rescue_root / session_id
    if not session_dir.exists():
        print(f"❌ 救援记录不存在: {session_id}")
        return False
    restored = []
    if target_file:
        src = session_dir / Path(target_file)
        if not src.exists():
            print(f"❌ 救援箱中未找到文件: {target_file}")
            return False
        dest = APP_ROOT / Path(target_file)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        restored.append(target_file)
    else:
        for f in session_dir.rglob("*"):
            if f.is_file() and f.name != "meta.json":
                rel = f.relative_to(session_dir)
                dest = APP_ROOT / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest)
                restored.append(rel.as_posix())
    print(f"✅ 成功从救援箱 [{session_id}] 找回 {len(restored)} 个文件至工作区！")
    for r in restored:
        print(f"   • {r}")
    return True

def rollback(snapshot_id):
    target_dir = SNAPSHOTS_DIR / snapshot_id
    if not target_dir.exists():
        print(f"❌ 快照不存在: {snapshot_id}")
        return False
    # 1. 创建救援快照
    rescue = create_snapshot(f"回退操作前自动创建的安全快照 (Before Rollback to {snapshot_id})")
    backup_dir = target_dir / "backup"
    if not backup_dir.exists():
        backup_dir = target_dir

    # 2. 递归深度保全孤儿资产 (严禁物理硬删除！防止误杀小说草稿、业务数据)
    EXCLUDE_ORPHAN = {".snapshots", ".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
    backup_files_rel = set()
    for root, _, files in os.walk(backup_dir):
        for fn in files:
            if fn in ["meta.json", "snapshot_meta.json"]:
                continue
            fp = Path(root) / fn
            backup_files_rel.add(fp.relative_to(backup_dir).as_posix())

    orphaned = []
    for root, _, files in os.walk(APP_ROOT):
        rel_root = Path(root).relative_to(APP_ROOT)
        if any(part in EXCLUDE_ORPHAN for part in rel_root.parts):
            continue
        if rel_root.parts and rel_root.parts[0] == ".agents":
            continue
        for fn in files:
            fp = Path(root) / fn
            rel = fp.relative_to(APP_ROOT).as_posix()
            if rel not in backup_files_rel:
                orphaned.append((fp, rel))

    if orphaned:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        rescue_box = SNAPSHOTS_DIR / ".orphaned_rescue" / f"rescue_{timestamp}"
        rescue_box.mkdir(parents=True, exist_ok=True)
        rescued_records = []
        for fp, rel in orphaned:
            dest = rescue_box / Path(rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(fp), str(dest))
                rescued_records.append({
                    "relative_path": rel,
                    "size_bytes": dest.stat().st_size if dest.exists() else 0
                })
                print(f"🛡️ [防误杀安全箱] 发现深层未受管资产 [{rel}]，已安全移入救援箱")
            except Exception as e:
                print(f"转移孤儿资产失败 [{fp}]: {e}", file=sys.stderr)

        with open(rescue_box / "meta.json", "w", encoding="utf-8") as mf:
            json.dump({
                "session_id": rescue_box.name,
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "restored_snapshot_id": snapshot_id,
                "rescued_count": len(rescued_records),
                "rescued_files": rescued_records
            }, mf, indent=2, ensure_ascii=False)

    # 3. 清理残余孤儿目录并覆盖恢复
    snap_items = {item.name for item in backup_dir.iterdir() if item.name not in ["meta.json", "snapshot_meta.json"]}
    for cur_item in list(APP_ROOT.iterdir()):
        if cur_item.name in EXCLUDE_ORPHAN or cur_item.name in [".agents", "manage.py", "项目管理.bat"]:
            continue
        if cur_item.name not in snap_items and cur_item.is_dir():
            shutil.rmtree(cur_item, ignore_errors=True)
        
    for item in backup_dir.iterdir():
        if item.name in ["meta.json", "snapshot_meta.json", "backup", ".snapshots"]:
            continue
        dest = APP_ROOT / item.name
        if item.name == ".agents":
            dest.mkdir(parents=True, exist_ok=True)
            for sub in dest.iterdir():
                if sub.name != ".snapshots":
                    if sub.is_dir():
                        shutil.rmtree(sub, ignore_errors=True)
                    else:
                        try:
                            sub.unlink()
                        except OSError as e:
                            sys.stderr.write(f"⚠️ 清理文件失败 [{sub}]: {e}\\n")
            for sub in item.iterdir():
                if sub.name == ".snapshots":
                    continue
                sub_dest = dest / sub.name
                if sub.is_dir():
                    shutil.copytree(sub, sub_dest, dirs_exist_ok=True)
                else:
                    shutil.copy2(sub, sub_dest)
        else:
            if item.is_dir():
                if dest.exists():
                    shutil.rmtree(dest, ignore_errors=True)
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)

    # 4. 针对恢复的 SQLite 数据库，斩草除根清除伴生 -wal / -shm / -journal 脏日志
    for root, _, fnames in os.walk(APP_ROOT):
        rel_root = Path(root).relative_to(APP_ROOT)
        if any(part in EXCLUDE_ORPHAN for part in rel_root.parts):
            continue
        for fn in fnames:
            fp = Path(root) / fn
            if is_sqlite_file(fp):
                for sidecar_ext in ["-wal", "-shm", "-journal"]:
                    sidecar = Path(str(fp) + sidecar_ext)
                    if sidecar.exists():
                        try:
                            sidecar.unlink(missing_ok=True)
                            print(f"🧹 [WAL清理防御] 已物理斩除伴生脏日志: {sidecar.name}")
                        except OSError as e:
                            sys.stderr.write(f"清理伴生脏日志失败 [{sidecar}]: {e}\\n")

    print(f"✅ 秒级回退成功！已恢复至: {snapshot_id}")
    print(f"🛡️ 救援快照已生成: {rescue['snapshot_id']}")
    return True

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "list"
    if action == "list":
        snaps = list_snapshots()
        print(f"📋 【{APP_ROOT.name}】历史安全快照列表 (共 {len(snaps)} 个):")
        for s in snaps:
            print(f"- {s.get('snapshot_id')} | {s.get('created_at')} | {s.get('description')} ({s.get('files_count')} 文件)")
    elif action == "rollback":
        if len(sys.argv) < 3:
            print("用法: python .agents/rollback.py rollback <snapshot_id>")
        else:
            rollback(sys.argv[2])
    elif action == "create":
        desc = sys.argv[2] if len(sys.argv) > 2 else "手动安全快照"
        m = create_snapshot(desc)
        print(f"✅ 安全快照创建成功: {m['snapshot_id']}")
    elif action == "rescue":
        rescues = list_rescues()
        print(f"🛡️ 【{APP_ROOT.name}】孤儿资产安全箱记录 (共 {len(rescues)} 次救援):")
        for r in rescues:
            print(f"- [{r.get('session_id')}] 包含 {r.get('rescued_count')} 个文件")
            files = r.get("rescued_files", [])
            for f in files[:5]:
                p_str = f.get("relative_path") if isinstance(f, dict) else str(f)
                print(f"    • {p_str}")
            if len(files) > 5:
                print(f"    • ... 另有 {len(files) - 5} 个文件")
    elif action == "restore-rescue":
        if len(sys.argv) < 3:
            print("用法: python .agents/rollback.py restore-rescue <session_id> [relative_path]")
        else:
            target = sys.argv[3] if len(sys.argv) > 3 else None
            restore_rescue(sys.argv[2], target)
'''
        with open(rollback_script, "w", encoding="utf-8") as f:
            f.write(script_content)
        return rollback_script

    @classmethod
    def arm_app(cls, project_path: str, description: str = "物理基线安全快照 (Baseline Armor Arming)") -> Dict[str, Any]:
        """为目标应用创建物理基线快照并铺装独立回退装甲，同时同步 STATE.md"""
        p = Path(project_path).resolve()
        if not p.exists():
            raise FileNotFoundError(f"目标项目路径不存在: {project_path}")

        # 1. 创建基线快照
        snap_meta = cls.create_snapshot(str(p), description=description, trigger="arm_app")

        # 2. 铺装独立回退装甲脚本
        armor_path = cls.install_rollback_armor(str(p))

        # 2.5 补齐或刷新本地自主控制台 manage.py 与 项目管理.bat
        try:
            from .embedded_manager import get_manage_py_content, get_batch_script_content
            m_path = p / "manage.py"
            m_path.write_text(get_manage_py_content(), encoding="utf-8")
            b_path = p / "项目管理.bat"
            if not b_path.exists():
                b_path.write_text(get_batch_script_content(), encoding="gbk", errors="replace")
        except Exception as e_m:
            logger.debug("更新 manage.py 异常 [%s]: %s", p.name, e_m)

        # 3. 同步或补全 STATE.md（断点续存基石）
        state_file = p / "STATE.md"
        updated_state = False
        if state_file.exists():
            try:
                import re
                with open(state_file, "r", encoding="utf-8") as f:
                    content = f.read()
                
                # 替换或追加 最近安全快照
                if re.search(r"-\s*\*\*最近安全快照\*\*\s*：.*", content):
                    new_content = re.sub(
                        r"-\s*\*\*最近安全快照\*\*\s*：.*",
                        f"- **最近安全快照**：`{snap_meta['snapshot_id']}`",
                        content
                    )
                else:
                    new_content = content + f"\n- **最近安全快照**：`{snap_meta['snapshot_id']}`\n"

                with open(state_file, "w", encoding="utf-8") as f:
                    f.write(new_content)
                updated_state = True
            except OSError as e:
                logger.warning("更新业务应用 STATE.md 失败 [%s]: %s", state_file, e)
        else:
            try:
                baseline_content = f"""# 🧭 项目状态与会话交接中枢 (STATE.md)
> 🚨 **反重力客户端智能体铁律**：每次开启新会话，首轮必须静默读取本文件，并在回复开头以 50 字以内给出【现场复原快照】。

## 📌 项目基本元数据
- **工程名称**：`{p.name}`
- **当前阶段**：`活跃开发中`
- **最近安全快照**：`{snap_meta['snapshot_id']}`

---

## 🎯 当前核心推进焦点 (Active Focus)
`常规业务开发与逻辑深化`

---

## 📋 任务推进与交付看板
- [x] 装配反重力底层安全快照装甲与秒级回退
- [ ] 领域业务逻辑深度实现与自动化测试补全

---

## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)
- **门禁评级**：🟢 [VERIFIED PASS] 安全基线快照已铺装
"""
                with open(state_file, "w", encoding="utf-8") as f:
                    f.write(baseline_content)
                updated_state = True
            except OSError as e:
                logger.warning("生成业务应用基线 STATE.md 失败 [%s]: %s", state_file, e)

        # 4. 确保 .agents/rules 目录就绪并清理本地冗余 TOKEN_GUARD（由全局底座统一承载）
        rules_dir = p / ".agents" / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        tg_rule = rules_dir / "TOKEN_GUARD.md"
        if tg_rule.exists():
            try:
                tg_rule.unlink()
            except OSError as e:
                logger.warning("清理冗余本地 TOKEN_GUARD 失败 [%s]: %s", p.name, e)

        # 5. 确保 GEMINI.md 智能体协作规则就绪并注入认知溯源与底层修复母港唯一性铁律
        gemini_rule = rules_dir / "GEMINI.md"
        epistemic_block = """

## 8. 认知诚实与事实溯源铁律 (Epistemic Honesty & Sourcing Attribution Gate)
- **严禁无源断言与伪权威**: 智能体回答任何涉及业务方法论、架构模式、行业套路、量化卡点/分段指标时，严禁使用“千真万确”、“绝对规律”、“精准到每一千字”等虚假权威口吻凭空断言；
- **强制四维溯源交底**: 必须交代【来源出处】（A级官方规范/B级可复核样本/C级经验推断）、【获取路径】、【分析方法】与【证据级别】；
- **C 级推断强制警示**: 凡未经真实样本实测的启发式建议，必须强制显式打上 `【⚠️ C级推断·未经实证】` 警示标识；
"""
        substrate_gate_block = """

## 9. 业务沙箱边界与底层修复母港唯一性 (Mother Ship Exclusive Substrate Repair Gate)
- **业务沙箱只读与严禁越权**: 本工程窗口仅限于当前业务领域开发与代码演进。智能体**严禁跨目录修改全局底座 (`Desktop/AGY-OS`、`~/.gemini/`) 或其他桌面工程的代码**，杜绝“一人改坏，全家瘫痪”；
- **前置拒止与严禁代办**: 面对涉及全局底座修复、底座契约演进或跨工程依赖改动的诉求时，**必须在第一轮思考中无条件硬阻断**，严禁向用户提供“由我在本窗口代为修复底座/跨工程修改”的选项；
- **唯一修复母港通道**: 凡发现底座能力不足或底层缺陷，必须明确引导用户切换至【项目构建器】母港窗口（或通过 `agy.bus` 发送反馈工单），统一且唯一由母港在多轮自动化测试与 100% 满绿门禁下实施发布。
"""
        from agy_builder.subagent_manager import SubagentManager
        domain = SubagentManager.detect_project_domain(p)

        if gemini_rule.exists():
            try:
                g_content = gemini_rule.read_text(encoding="utf-8", errors="replace")
                updated_g = False
                if "# 项目构建器 (AGY-Builder)" in g_content:
                    g_content = SubagentManager.generate_subagent_runtime_rule(p.name, domain=domain)
                    updated_g = True
                already_inherits_global = any(
                    k in g_content
                    for k in ("AGY_OS", "通用底座总则", "母港唯一", "trigger: always_on")
                )
                if not already_inherits_global:
                    if "认知诚实与事实溯源铁律" not in g_content and "事实溯源" not in g_content:
                        g_content = g_content.rstrip() + epistemic_block
                        updated_g = True
                    if "底层修复母港唯一性" not in g_content and "Mother Ship Exclusive" not in g_content:
                        g_content = g_content.rstrip() + substrate_gate_block
                        updated_g = True
                if updated_g:
                    gemini_rule.write_text(g_content, encoding="utf-8")
                    logger.info("已为工程 [%s] 增量补齐 GEMINI.md 治理铁律", p.name)
            except Exception as e:
                logger.warning("检查补齐 GEMINI 治理门禁失败 [%s]: %s", p.name, e)
        else:
            try:
                domain_rule = SubagentManager.generate_subagent_runtime_rule(p.name, domain=domain)
                gemini_rule.write_text(domain_rule.rstrip() + epistemic_block + substrate_gate_block, encoding="utf-8")
            except OSError as e:
                logger.warning("生成 GEMINI 规则失败 [%s]: %s", p.name, e)

        # 6. 确保具备自动化测试套件 (tests/test_smoke.py)
        tests_dir = p / "tests"
        smoke_test = tests_dir / "test_smoke.py"
        if not smoke_test.exists():
            from agy_builder.smoke_generator import SmokeGenerator
            try:
                SmokeGenerator.generate_smoke_test(p)
            except Exception as e:
                logger.warning("生成冒烟测试套件失败 [%s]: %s", p.name, e)

        # 7. 检测工程私有虚拟环境 (.venv / venv) 并自动注入底座电网
        for venv_name in [".venv", "venv"]:
            venv_dir = p / venv_name
            if venv_dir.exists() and venv_dir.is_dir():
                for sp_sub in ["Lib/site-packages", "lib/site-packages"]:
                    sp_path = venv_dir / sp_sub
                    if sp_path.exists():
                        try:
                            # 依赖反转后指向当前运行态 agy-core 包父目录（兼容 editable 与 site-packages）
                            substrate_root = Path(__file__).resolve().parent.parent
                            safe_path = str(substrate_root).replace("\\", "/")
                            ascii_escaped = safe_path.encode("ascii", "backslashreplace").decode("ascii")
                            pth_content = f"import sys; (lambda p: p not in sys.path and sys.path.insert(0, p))('{ascii_escaped}')\n"
                            (sp_path / "agy_substrate.pth").write_text(pth_content, encoding="ascii")
                            logger.info("已向工程虚拟环境 [%s] 注入 ASCII-Safe 底座电网: %s", p.name, sp_path)
                        except Exception as e:
                            logger.warning("向虚拟环境注入底座电网失败 [%s]: %s", p.name, e)

        # 8. 铺装/升级独立管理控制台 manage.py 与业务版本清单初始化
        try:
            from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE, BATCH_SCRIPT_TEMPLATE
            manage_file = p / "manage.py"
            manage_file.write_text(MANAGE_PY_TEMPLATE, encoding="utf-8")

            bat_file = p / "项目管理.bat"
            if not bat_file.exists():
                bat_file.write_text(BATCH_SCRIPT_TEMPLATE, encoding="gbk", errors="replace")

            # 确保 template_manifest.json 存在且具备业务版本 app_version
            manifest_file = p / ".agents" / "template_manifest.json"
            manifest_file.parent.mkdir(parents=True, exist_ok=True)
            m_data = {}
            if manifest_file.exists():
                try:
                    with open(manifest_file, "r", encoding="utf-8") as mf:
                        m_data = json.load(mf)
                except Exception:
                    m_data = {}

            if "app_version" not in m_data or not m_data["app_version"]:
                m_data["app_version"] = "1.0.0"
            if "builder_version" not in m_data:
                m_data["builder_version"] = "2.14.0"
            m_data["last_synced_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

            with open(manifest_file, "w", encoding="utf-8") as mf:
                json.dump(m_data, mf, indent=2, ensure_ascii=False)
            logger.info("已为工程 [%s] 铺装/升级管理控制台与版本体系 (v%s)", p.name, m_data["app_version"])
        except Exception as e:
            logger.warning("铺装 manage.py 与版本体系失败 [%s]: %s", p.name, e)

        # 9. 自动识别工程领域并导出原生子代理集群 (.agents/subagents/) 与专家智囊团 (.agents/experts/)
        try:
            from agy_builder.subagent_manager import SubagentManager
            from agy_builder.expert_engine import ExpertHarmonizer
            domain = SubagentManager.detect_project_domain(p)
            sub_mgr = SubagentManager(str(p))
            sub_mgr.export_subagent_profiles(domain=domain)
            ExpertHarmonizer.harmonize_project(p)
            logger.info("已为工程 [%s] 铺装领域子代理集群与专家智囊团 (领域: %s)", p.name, domain)
        except Exception as e:
            logger.warning("铺装子代理与专家配置失败 [%s]: %s", p.name, e)

        return {
            "app_name": p.name,
            "app_path": str(p),
            "snapshot_id": snap_meta["snapshot_id"],
            "files_count": snap_meta["files_count"],
            "created_at": snap_meta["created_at"],
            "armor_path": str(armor_path),
            "updated_state": updated_state
        }

    @classmethod
    def arm_all_apps(cls, desktop_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        """全域扫描桌面业务应用，一键批量铺装基线快照与回退装甲"""
        d_path = Path(desktop_path) if desktop_path else Path.home() / "Desktop"
        results = []

        # 扫描桌面下真实存在的应用目录（排除非项目与构建器自身）
        EXCLUDE_DIRS = {"__pycache__", "新建文件夹", ".tmp"}
        
        for item in d_path.iterdir():
            if not item.is_dir() or item.name in EXCLUDE_DIRS:
                continue
            # 判断是否为合法业务工程（包含 .agents 或 tests 或 src 或 *.py 或 STATE.md 或 .git 等）
            has_state = (item / "STATE.md").exists()
            has_tests = (item / "tests").exists()
            has_agents = (item / ".agents").exists()
            has_python = any(item.glob("*.py"))
            has_markers = any((item / m).exists() for m in [".git", "package.json", "localization_engine.js", ".clinerules", ".cursorrules", "src"])
            
            if has_state or has_tests or has_agents or has_python or has_markers:
                try:
                    res = cls.arm_app(str(item), description="全域巡航基线安全快照 (Global Baseline Armor)")
                    results.append(res)
                except Exception as e:
                    results.append({
                        "app_name": item.name,
                        "app_path": str(item),
                        "error": str(e)
                    })

        return results

    @classmethod
    def audit_fleet_rescues(cls, fleet_dir: Optional[Union[str, Path]] = None, keep_limit: int = 5) -> Dict[str, Any]:
        """全域扫描桌面业务应用，巡查孤儿资产安全隔离箱与快照存储健康度"""
        if fleet_dir:
            d_path = Path(fleet_dir).resolve()
        else:
            from agy_builder.substrate_paths import SubstratePaths
            d_path = SubstratePaths().desktop_dir

        apps_report = []
        total_stranded_files = 0
        total_rescue_bytes = 0
        apps_with_rescues = 0
        apps_needing_pruning = 0

        EXCLUDE_DIRS = {"__pycache__", "新建文件夹", ".tmp"}

        if not d_path.exists():
            return {
                "fleet_dir": str(d_path),
                "total_apps_scanned": 0,
                "apps_with_rescues_count": 0,
                "total_stranded_files": 0,
                "total_rescue_bytes": 0,
                "apps_needing_pruning_count": 0,
                "summary": "目录不存在",
                "apps": []
            }

        for item in sorted(d_path.iterdir(), key=lambda x: x.name):
            if not item.is_dir() or item.name in EXCLUDE_DIRS:
                continue

            has_state = (item / "STATE.md").exists()
            has_tests = (item / "tests").exists()
            has_agents = (item / ".agents").exists()
            has_python = any(item.glob("*.py"))
            has_markers = any((item / m).exists() for m in [".git", "package.json", "localization_engine.js", ".clinerules", ".cursorrules", "src", ".orphaned_rescue", ".snapshots"])
            if not (has_state or has_tests or has_agents or has_python or has_markers):
                continue

            # 1. 扫描救援箱
            rescues = cls.list_rescues(str(item))
            app_stranded_files = []
            app_rescue_bytes = 0
            for r in rescues:
                for rf in r.get("rescued_files", []):
                    app_stranded_files.append(rf)
                    if isinstance(rf, dict):
                        app_rescue_bytes += rf.get("size_bytes", 0)

            has_rescues = len(rescues) > 0
            if has_rescues:
                apps_with_rescues += 1
                total_stranded_files += len(app_stranded_files)
                total_rescue_bytes += app_rescue_bytes

            # 2. 扫描快照存储
            snaps = cls.list_snapshots(str(item))
            snap_count = len(snaps)
            needs_pruning = snap_count > keep_limit
            if needs_pruning:
                apps_needing_pruning += 1

            snap_dir = item / ".agents" / ".snapshots"
            if not snap_dir.exists():
                snap_dir = item / ".snapshots"
            snap_bytes = 0
            if snap_dir.exists():
                for sf in snap_dir.rglob("*"):
                    if sf.is_file() and ".orphaned_rescue" not in str(sf):
                        try:
                            snap_bytes += sf.stat().st_size
                        except OSError as e:
                            logger.debug("统计快照文件大小失败 [%s]: %s", sf, e)

            apps_report.append({
                "name": item.name,
                "path": str(item),
                "has_rescues": has_rescues,
                "rescues_session_count": len(rescues),
                "rescued_files_count": len(app_stranded_files),
                "rescue_bytes": app_rescue_bytes,
                "rescue_kb": round(app_rescue_bytes / 1024, 2),
                "stranded_files": app_stranded_files,
                "snapshot_count": snap_count,
                "snapshot_bytes": snap_bytes,
                "snapshot_mb": round(snap_bytes / (1024 * 1024), 2),
                "needs_pruning": needs_pruning
            })

        summary = (
            f"扫描应用 {len(apps_report)} 款 | "
            f"存有孤儿资产应用: {apps_with_rescues} 款 (滞留文件: {total_stranded_files} 个，{round(total_rescue_bytes/1024, 2)} KB) | "
            f"建议快照清理应用: {apps_needing_pruning} 款"
        )

        return {
            "fleet_dir": str(d_path),
            "total_apps_scanned": len(apps_report),
            "apps_with_rescues_count": apps_with_rescues,
            "total_stranded_files": total_stranded_files,
            "total_rescue_bytes": total_rescue_bytes,
            "apps_needing_pruning_count": apps_needing_pruning,
            "summary": summary,
            "apps": apps_report
        }

    @classmethod
    def prune_fleet(cls, fleet_dir: Optional[Union[str, Path]] = None, keep: int = 5, dry_run: bool = False) -> Dict[str, Any]:
        """
        全域扫描业务应用，批量无损裁剪超量陈旧历史快照 (GC 巡航调度)
        - 严格保留每个应用最新的 keep 个快照
        - 绝不触碰 .orphaned_rescue 孤儿资产安全隔离箱
        - 支持 dry_run 预测模式
        """
        if keep < 1:
            keep = 1

        if fleet_dir:
            d_path = Path(fleet_dir).resolve()
        else:
            from agy_builder.substrate_paths import SubstratePaths
            d_path = SubstratePaths().desktop_dir

        EXCLUDE_DIRS = {"__pycache__", "新建文件夹", ".tmp"}
        apps_detail = []
        total_pruned_snapshots = 0
        total_freed_bytes = 0
        apps_pruned_count = 0

        if not d_path.exists():
            return {
                "fleet_dir": str(d_path),
                "total_apps_scanned": 0,
                "apps_pruned_count": 0,
                "total_pruned_snapshots": 0,
                "total_freed_bytes": 0,
                "total_freed_mb": 0.0,
                "dry_run": dry_run,
                "summary": "目录不存在",
                "apps": []
            }

        for item in sorted(d_path.iterdir(), key=lambda x: x.name):
            if not item.is_dir() or item.name in EXCLUDE_DIRS:
                continue

            has_state = (item / "STATE.md").exists()
            has_tests = (item / "tests").exists()
            has_agents = (item / ".agents").exists()
            has_python = any(item.glob("*.py"))
            has_markers = any((item / m).exists() for m in [".git", "package.json", "localization_engine.js", ".clinerules", ".cursorrules", "src", ".orphaned_rescue", ".snapshots"])
            if not (has_state or has_tests or has_agents or has_python or has_markers):
                continue

            snapshots = cls.list_snapshots(str(item))
            if len(snapshots) <= keep:
                apps_detail.append({
                    "name": item.name,
                    "path": str(item),
                    "total_snapshots": len(snapshots),
                    "pruned_count": 0,
                    "freed_bytes": 0,
                    "freed_mb": 0.0,
                    "status": "KEEP_ALL"
                })
                continue

            # 需要裁剪的陈旧快照
            to_prune = snapshots[keep:]
            app_pruned_count = 0
            app_freed_bytes = 0
            pruned_ids = []

            snapshots_candidates = [item / ".agents" / ".snapshots", item / ".snapshots"]

            for s in to_prune:
                snap_id = s.get("snapshot_id")
                if not snap_id:
                    continue

                target_snap_dir = None
                for s_dir in snapshots_candidates:
                    candidate = s_dir / snap_id
                    if candidate.exists() and candidate.is_dir():
                        target_snap_dir = candidate
                        break

                if target_snap_dir and target_snap_dir.exists():
                    snap_size = 0
                    for sf in target_snap_dir.rglob("*"):
                        if sf.is_file() and ".orphaned_rescue" not in str(sf):
                            try:
                                snap_size += sf.stat().st_size
                            except OSError as e:
                                logger.debug("计算快照文件体积失败: %s", e)

                    app_freed_bytes += snap_size
                    app_pruned_count += 1
                    pruned_ids.append(snap_id)

                    if not dry_run:
                        try:
                            cls._force_rmtree(target_snap_dir)
                        except OSError as e:
                            logger.warning("删除历史快照目录失败 [%s]: %s", target_snap_dir, e)

            if app_pruned_count > 0:
                apps_pruned_count += 1
                total_pruned_snapshots += app_pruned_count
                total_freed_bytes += app_freed_bytes

            apps_detail.append({
                "name": item.name,
                "path": str(item),
                "total_snapshots": len(snapshots),
                "remaining_snapshots": len(snapshots) - app_pruned_count,
                "pruned_count": app_pruned_count,
                "freed_bytes": app_freed_bytes,
                "freed_mb": round(app_freed_bytes / (1024 * 1024), 2),
                "pruned_ids": pruned_ids,
                "status": "PRUNED" if not dry_run else "NEEDS_PRUNING"
            })

        freed_mb = round(total_freed_bytes / (1024 * 1024), 2)
        mode_str = "[预测模式 (Dry Run)]" if dry_run else "[物理执行模式]"
        summary = (
            f"{mode_str} 扫描应用 {len(apps_detail)} 款 | "
            f"裁剪快照应用: {apps_pruned_count} 款 | "
            f"释放快照数: {total_pruned_snapshots} 个 | "
            f"释放空间: {freed_mb} MB"
        )

        return {
            "fleet_dir": str(d_path),
            "total_apps_scanned": len(apps_detail),
            "apps_pruned_count": apps_pruned_count,
            "total_pruned_snapshots": total_pruned_snapshots,
            "total_freed_bytes": total_freed_bytes,
            "total_freed_mb": freed_mb,
            "dry_run": dry_run,
            "summary": summary,
            "apps": apps_detail
        }

    TEST_TEMP_PREFIXES = (
        "agy_",
        "test_",
        "copier._main.",
        "copier._vcs.",
        "copier_sandbox_",
        "handwrite-adapter-test-",
        "sr_archive_zip_",
    )
    TEST_TMP_MARKERS = {
        "out", "tpl", ".git", ".agents", "MockWritingApp",
        "snap_1", "probe_proj", "probe_proj2", "down",
        "artifacts", "regulations",
    }

    @classmethod
    def prune_temp_test_residuals(
        cls,
        temp_dir: Optional[Union[str, Path]] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """扫描并强制清理 %TEMP% 下的历史单测残留目录（自动剥离 Windows 只读属性）"""
        import tempfile
        t_path = Path(temp_dir).resolve() if temp_dir else Path(tempfile.gettempdir()).resolve()
        if not t_path.exists() or not t_path.is_dir():
            return {"temp_dir": str(t_path), "cleaned_count": 0, "failed_count": 0, "freed_bytes": 0, "freed_mb": 0.0, "dry_run": dry_run}

        cleaned_count = 0
        failed_count = 0
        freed_bytes = 0

        for item in list(t_path.iterdir()):
            if not item.is_dir():
                continue
            name = item.name
            is_target = name.startswith(cls.TEST_TEMP_PREFIXES)
            if not is_target and len(name) == 11 and name.startswith("tmp"):
                try:
                    entries = {c.name for c in item.iterdir()}
                    if not entries or (entries & cls.TEST_TMP_MARKERS):
                        is_target = True
                except OSError as e:
                    logger.debug("跳过不可读临时目录 %s: %s", item, e)
            if not is_target:
                continue

            for sf in item.rglob("*"):
                try:
                    if sf.is_file():
                        freed_bytes += sf.stat().st_size
                except OSError as e:
                    logger.debug("统计临时文件体积跳过 %s: %s", sf, e)

            if not dry_run:
                try:
                    cls._force_rmtree(item)
                except OSError as e:
                    logger.debug("清理临时目录失败 %s: %s", item, e)
                if item.exists():
                    failed_count += 1
                else:
                    cleaned_count += 1
            else:
                cleaned_count += 1

        return {
            "temp_dir": str(t_path),
            "cleaned_count": cleaned_count,
            "failed_count": failed_count,
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
            "dry_run": dry_run,
        }



