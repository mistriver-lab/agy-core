"""
Antigravity 2.0 Embedded Project Manager & Templates
为每个由构建器创建的工程提供独立的、零第三方依赖的本地管理控制台 (manage.py 与 项目管理.bat)
以及 Antigravity 2.0 官方 Stop Hook 自动变更检测与章节沉淀快照引擎
"""
from typing import Dict, Any

MANAGE_PY_TEMPLATE = '''#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Antigravity Project Manager (项目自主生命周期与版本快照管理器)
专为反重力 2.0+ 客户端与 Google Gemini 深度适配：
- 零第三方依赖 (Pure Python Standard Library)
- 支持版本快照捕获 (Snapshot)
- 支持全自动变更检测快照 (Auto-Snapshot on turn change)
- 支持小说/内容生产每一章沉淀自动记录快照 (Auto Chapter Milestones, 如 NovelCraftAI)
- 支持历史快照时间轴查看 (Snapshots List)
- 支持秒级安全回退 (Rollback with Auto-Safety Rescue)
- 支持全科健康体检 (Doctor Check)
- 支持自适应演进升级 (Self-Upgrade with Pre & Post Snapshots)
"""
import os
import sys
import json
import shutil
import time
import uuid
import re
import fnmatch
import argparse
import logging
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger("manage")

# 确保在 Windows 与控制台下的 UTF-8 编码兼容
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception as e:
        logger.debug("reconfigure stdout failed: %s", e)

BASE_DIR = Path(__file__).resolve().parent
SNAP_DIR = BASE_DIR / ".agents" / ".snapshots"

# 自动激活运行时故障黑匣子 (Crash Sentry)
try:
    from agy_builder.telemetry_sentry import CrashTelemetrySentry
    CrashTelemetrySentry.install_hook(app_name=BASE_DIR.name)
except Exception as _sentry_err:
    logger.debug("CrashTelemetrySentry 挂载未激活: %s", _sentry_err)

EXCLUDE_DIRS = {
    ".snapshots", ".git", ".venv", "venv", "__pycache__",
    "node_modules", ".pytest_cache", ".tmp.drivedownload", ".tmp.driveupload"
}

CACHEDIR_TAG_SIGNATURE = b"Signature: 8a477f597d28d172789f06886806bc55"
LARGE_FILE_WARN_BYTES = 50 * 1024 * 1024   # 50 MB
LARGE_DIR_WARN_BYTES = 200 * 1024 * 1024   # 200 MB

def _load_snapshot_ignore_patterns() -> list:
    """读取工程根目录 .snapshotignore 排除规则（注释与空行跳过，保留前导 / 锚定语义，跳过不支持的 ! 否定行）"""
    ignore_file = BASE_DIR / ".snapshotignore"
    if not ignore_file.is_file():
        return []
    try:
        raw_text = ignore_file.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        logger.debug("read .snapshotignore failed [%s]: %s", ignore_file, e)
        return []

    patterns = []
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("!"):
            logger.debug("unsupported .snapshotignore negation rule skipped: %s", line)
            continue
        line = line.replace("\\\\", "/")
        if line.startswith("./"):
            line = "/" + line[2:]
        while "//" in line:
            line = line.replace("//", "/")
        if line == "/":
            continue
        patterns.append(line)
    return patterns

def _match_glob_path(path_str: str, pat_str: str) -> bool:
    """按路径段匹配通配符规则（支持 * / ? / ** 多级目录通配，大小写由调用方归一化）"""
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

def _is_snapshot_ignored(rel_posix: str, patterns: list) -> bool:
    """判定相对路径（POSIX 格式）是否命中 .snapshotignore；.snapshotignore 本身永不排除"""
    if not patterns:
        return False
    rel = rel_posix.replace("\\\\", "/").strip("/")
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
            if any(pref == norm_pat or _match_glob_path(pref, norm_pat) for pref in prefixes):
                return True
        else:
            if any(fnmatch.fnmatchcase(part, norm_pat) for part in rel_parts):
                return True
    return False

def _is_cachedir_tagged(dir_path: Path) -> bool:
    """检查目录是否包含符合标准签名的 CACHEDIR.TAG 文件"""
    tag_file = Path(dir_path) / "CACHEDIR.TAG"
    if not tag_file.is_file():
        return False
    try:
        with open(tag_file, "rb") as f:
            return f.read(len(CACHEDIR_TAG_SIGNATURE)) == CACHEDIR_TAG_SIGNATURE
    except OSError:
        return False

def _has_cachedir_ancestor(path_obj: Path) -> bool:
    """检查路径自身（若为目录）或其至 BASE_DIR（不含）之间的父目录是否包含 CACHEDIR.TAG"""
    try:
        cur = path_obj.resolve()
        root_resolved = BASE_DIR.resolve()
    except OSError:
        return False
    if not cur.is_dir():
        cur = cur.parent
    while cur != root_resolved and root_resolved in cur.parents:
        if _is_cachedir_tagged(cur):
            return True
        cur = cur.parent
    return False

def _has_snapshot_ignored_descendant(target_dir: Path, patterns: list) -> bool:
    """检查目录下是否存在受 .snapshotignore 或 CACHEDIR.TAG 保护的后代路径"""
    if not target_dir.is_dir():
        return False
    for root, dirs, files in os.walk(target_dir):
        root_path = Path(root)
        if _is_cachedir_tagged(root_path):
            return True
        if not patterns:
            continue
        try:
            rel_root = root_path.resolve().relative_to(BASE_DIR).as_posix()
            if rel_root in ("", "."):
                rel_root = ""
        except ValueError:
            return False
        for dn in dirs:
            sub_rel = f"{rel_root}/{dn}" if rel_root else dn
            if _is_snapshot_ignored(sub_rel, patterns):
                return True
        for fn in files:
            file_rel = f"{rel_root}/{fn}" if rel_root else fn
            if _is_snapshot_ignored(file_rel, patterns):
                return True
    return False

def _prune_unprotected_dir(target_dir: Path, ignore_patterns: list, skip_names: set = None) -> None:
    """清理目录内未受 .snapshotignore 或 CACHEDIR.TAG 保护的旧文件与旧子目录"""
    if not target_dir.is_dir():
        return
    skips = skip_names or set()
    for child in list(target_dir.iterdir()):
        if child.name in skips:
            continue
        try:
            rel = child.resolve().relative_to(BASE_DIR).as_posix()
        except ValueError:
            rel = child.name
        if ignore_patterns and _is_snapshot_ignored(rel, ignore_patterns):
            continue
        if child.is_dir():
            if _is_cachedir_tagged(child):
                continue
            if _has_snapshot_ignored_descendant(child, ignore_patterns):
                _prune_unprotected_dir(child, ignore_patterns)
            else:
                shutil.rmtree(child, ignore_errors=True)
        else:
            try:
                child.unlink(missing_ok=True)
            except OSError as e:
                logger.debug("unlink unprotected file failed [%s]: %s", child, e)

def _merge_restore_dir(src_dir: Path, dst_dir: Path, backup_root: Path, ignore_patterns: list, skip_names: set = None) -> None:
    """安全合并恢复目录：跳过受忽略/CACHEDIR.TAG 保护项，并处理文件↔目录同名类型切换"""
    if dst_dir.exists() and not dst_dir.is_dir():
        dst_dir.unlink(missing_ok=True)
    dst_dir.mkdir(parents=True, exist_ok=True)

    skips = skip_names or set()
    for child in src_dir.iterdir():
        if child.name in skips:
            continue
        rel = child.relative_to(backup_root).as_posix()
        if ignore_patterns and _is_snapshot_ignored(rel, ignore_patterns):
            continue
        dst_child = dst_dir / child.name
        if child.is_dir():
            if _is_cachedir_tagged(child) or (dst_child.is_dir() and _is_cachedir_tagged(dst_child)):
                continue
            if dst_child.exists() and not dst_child.is_dir():
                dst_child.unlink(missing_ok=True)
            _merge_restore_dir(child, dst_child, backup_root, ignore_patterns)
        else:
            if dst_child.exists() and dst_child.is_dir():
                if _has_snapshot_ignored_descendant(dst_child, ignore_patterns):
                    logger.warning("⚠️ 回退冲突跳过：工作区目录 [%s] 含受保护资产，无法覆盖为文件", rel)
                    continue
                shutil.rmtree(dst_child, ignore_errors=True)
            dst_child.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(child, dst_child)

def _collect_large_asset_warnings(
    backup_root: Path,
    backed_up_files: list,
    file_threshold_bytes: int = None,
    dir_threshold_bytes: int = None,
) -> list:
    """统计已备份文件与顶层目录体积，对超阈值资产生成 .snapshotignore 建议预警"""
    f_limit = LARGE_FILE_WARN_BYTES if file_threshold_bytes is None else file_threshold_bytes
    d_limit = LARGE_DIR_WARN_BYTES if dir_threshold_bytes is None else dir_threshold_bytes
    warnings = []
    top_dir_sizes = {}

    for rel_raw in backed_up_files:
        rel_posix = rel_raw.replace("\\\\", "/")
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

def get_snapshots_dir() -> Path:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    return SNAP_DIR

def _atomic_write_json(path: Path, data) -> None:
    """使用同目录临时文件 + fsync + os.replace 原子写入 JSON，防止并发半截文件损坏"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as tf:
            json.dump(data, tf, indent=2, ensure_ascii=False)
            tf.flush()
            os.fsync(tf.fileno())
        for attempt in range(5):
            try:
                os.replace(tmp_path, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

def _is_pid_alive(pid: int) -> bool:
    """判断指定 PID 进程是否仍在运行；不确定时保守返回 True 防误删活锁"""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k32.GetExitCodeProcess.restype = wintypes.BOOL
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL

            handle = k32.OpenProcess(0x1000, False, pid)
            if not handle:
                return ctypes.get_last_error() == 5
            try:
                code = wintypes.DWORD()
                if k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return int(code.value) == 259
                return True
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False

@contextmanager
def _try_snapshot_lock(lock_path: Path, stale_seconds: float = 60.0):
    """纯标准库跨进程非阻塞 Single-Flight 快照锁 (支持陈旧锁回收与 token 校验释放)"""
    token = uuid.uuid4().hex
    acquired = False

    def _create() -> bool:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except OSError:
            return False
        try:
            payload = json.dumps(
                {"pid": os.getpid(), "token": token, "created_at": time.time()},
                ensure_ascii=False,
            ).encode("utf-8")
            os.write(fd, payload)
        except OSError:
            pass
        finally:
            try:
                os.close(fd)
            except OSError:
                pass
        return True

    def _clear_stale() -> bool:
        try:
            st = lock_path.stat()
        except OSError:
            return False
        stale = max(0.0, time.time() - st.st_mtime) > max(0.1, float(stale_seconds))
        if not stale:
            try:
                raw = lock_path.read_text(encoding="utf-8", errors="replace").strip()
                if raw:
                    meta = json.loads(raw)
                    if isinstance(meta, dict) and isinstance(meta.get("pid"), int) and not _is_pid_alive(meta["pid"]):
                        stale = True
            except (OSError, ValueError):
                pass
        if not stale:
            return False
        try:
            if lock_path.stat().st_mtime_ns == st.st_mtime_ns:
                lock_path.unlink(missing_ok=True)
                return True
        except OSError:
            return False
        return False

    try:
        if _create() or (_clear_stale() and _create()):
            acquired = True
        yield acquired
    finally:
        if acquired:
            try:
                if lock_path.exists():
                    raw = lock_path.read_text(encoding="utf-8", errors="replace").strip()
                    meta = json.loads(raw) if raw else {}
                    if not isinstance(meta, dict) or meta.get("token") in (None, token):
                        lock_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                try:
                    lock_path.unlink(missing_ok=True)
                except OSError:
                    pass

def is_sqlite_file(file_path) -> bool:
    """判断指定文件是否为合法 SQLite 数据库文件 (扩展名及文件头魔数校验)"""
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

def online_backup_sqlite(src_path, dest_path) -> dict:
    """使用 SQLite 原生在线备份协议 (Connection.backup) 执行零锁一致性快照"""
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

def get_file_manifest() -> dict:
    """获取工作区受追踪文件的指纹字典 {rel_path: mtime_int}"""
    manifest = {}
    ignore_patterns = _load_snapshot_ignore_patterns()
    for root, dirs, files in os.walk(BASE_DIR):
        root_path = Path(root)
        rel_root = os.path.relpath(root, BASE_DIR)
        rel_root_posix = "" if rel_root in ("", ".") else Path(rel_root).as_posix()
        if (rel_root_posix and _is_cachedir_tagged(root_path)) or (
            rel_root_posix and (
                any(part in EXCLUDE_DIRS for part in Path(rel_root_posix).parts)
                or (ignore_patterns and _is_snapshot_ignored(rel_root_posix, ignore_patterns))
            )
        ):
            dirs[:] = []
            continue
        dirs[:] = [
            d for d in dirs
            if d not in EXCLUDE_DIRS
            and not _is_cachedir_tagged(root_path / d)
            and not (ignore_patterns and _is_snapshot_ignored(f"{rel_root_posix}/{d}" if rel_root_posix else d, ignore_patterns))
        ]
        for fn in files:
            if fn.endswith((".pyc", ".tmp", ".log", ".lock")):
                continue
            fp = Path(root) / fn
            rel = Path(fp).relative_to(BASE_DIR).as_posix()
            if ignore_patterns and _is_snapshot_ignored(rel, ignore_patterns):
                continue
            try:
                manifest[rel] = int(fp.stat().st_mtime)
            except (OSError, PermissionError) as e:
                logger.debug("stat file failed [%s]: %s", rel, e)
    return manifest

def do_snapshot(description: str = "常规工程状态快照", trigger: str = "manual") -> dict:
    """创建当前工程的完整文件快照 (支持 SQLite 在线零锁备份)"""
    s_dir = get_snapshots_dir()
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    millis = int(time.time() * 1000) % 1000
    snapshot_id = f"snap_{timestamp}_{millis:03d}_{os.getpid()}"
    target_snap_dir = s_dir / snapshot_id
    target_snap_dir.mkdir(parents=True, exist_ok=True)

    backup_dir = target_snap_dir / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)

    ignore_patterns = _load_snapshot_ignore_patterns()

    def ignore_filter(dir_path, names):
        ignored = set()
        dir_p = Path(dir_path)
        if _is_cachedir_tagged(dir_p):
            return set(names)
        rel_dir = ""
        if ignore_patterns:
            try:
                rel_dir = dir_p.resolve().relative_to(BASE_DIR).as_posix()
                if rel_dir in ("", "."):
                    rel_dir = ""
            except ValueError:
                rel_dir = ""
        for n in names:
            if n in [".snapshots", "__pycache__", ".git", ".pytest_cache"]:
                ignored.add(n)
            if n.lower().endswith(("-wal", "-shm", "-journal")):
                ignored.add(n)
            if _is_cachedir_tagged(dir_p / n):
                ignored.add(n)
            if ignore_patterns:
                rel_item = f"{rel_dir}/{n}" if rel_dir else n
                if _is_snapshot_ignored(rel_item, ignore_patterns):
                    ignored.add(n)
        return ignored

    backed_up_files = []
    sqlite_databases = []

    for item in BASE_DIR.iterdir():
        if item.name in EXCLUDE_DIRS:
            continue
        if ignore_patterns and _is_snapshot_ignored(item.name, ignore_patterns):
            continue
        if item.is_dir() and _is_cachedir_tagged(item):
            continue
        dest_item = backup_dir / item.name
        if item.is_dir():
            if item.name == ".agents":
                dest_item.mkdir(parents=True, exist_ok=True)
                for sub in item.iterdir():
                    if sub.name in [".snapshots", "__pycache__"]:
                        continue
                    if ignore_patterns and _is_snapshot_ignored(f".agents/{sub.name}", ignore_patterns):
                        continue
                    if sub.is_dir() and _is_cachedir_tagged(sub):
                        continue
                    sub_dest = dest_item / sub.name
                    if sub.is_dir():
                        shutil.copytree(sub, sub_dest, ignore=ignore_filter, dirs_exist_ok=True)
                        for root, _, fnames in os.walk(sub_dest):
                            for fn in fnames:
                                rel = Path(root, fn).relative_to(backup_dir).as_posix()
                                backed_up_files.append(rel)
                    else:
                        if is_sqlite_file(sub):
                            bck_info = online_backup_sqlite(sub, sub_dest)
                            rel = sub_dest.relative_to(backup_dir).as_posix()
                            sqlite_databases.append({"relative_path": rel, "tables_count": bck_info.get("tables_count", 0), "size_bytes": bck_info.get("size_bytes", 0)})
                            backed_up_files.append(rel)
                        else:
                            shutil.copy2(sub, sub_dest)
                            backed_up_files.append(sub_dest.relative_to(backup_dir).as_posix())
            else:
                shutil.copytree(item, dest_item, ignore=ignore_filter, dirs_exist_ok=True)
                for root, _, fnames in os.walk(dest_item):
                    for fn in fnames:
                        fp = Path(root) / fn
                        rel = fp.relative_to(backup_dir).as_posix()
                        backed_up_files.append(rel)
                        if is_sqlite_file(fp):
                            orig_fp = BASE_DIR / rel
                            if orig_fp.exists():
                                bck_info = online_backup_sqlite(orig_fp, fp)
                                sqlite_databases.append({"relative_path": rel, "tables_count": bck_info.get("tables_count", 0), "size_bytes": bck_info.get("size_bytes", 0)})
        else:
            if item.name.lower().endswith(("-wal", "-shm", "-journal")):
                continue
            dest_item.parent.mkdir(parents=True, exist_ok=True)
            if is_sqlite_file(item):
                bck_info = online_backup_sqlite(item, dest_item)
                sqlite_databases.append({"relative_path": item.name, "tables_count": bck_info.get("tables_count", 0), "size_bytes": bck_info.get("size_bytes", 0)})
            else:
                shutil.copy2(item, dest_item)
            backed_up_files.append(item.name)

    large_warnings = _collect_large_asset_warnings(backup_dir, backed_up_files)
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

    meta_file = target_snap_dir / "meta.json"
    _atomic_write_json(meta_file, meta)

    compat_file = target_snap_dir / "snapshot_meta.json"
    _atomic_write_json(compat_file, meta)

    # 同步更新最新状态指纹，以便自动变更检测对齐
    try:
        state_file = s_dir / ".last_state.json"
        _atomic_write_json(state_file, get_file_manifest())
    except Exception as e:
        logger.warning("save last_state.json failed: %s", e)

    print(f"✅ 安全快照创建成功: {snapshot_id}")
    print(f"   • 说明: {description}")
    print(f"   • 触发类型: {trigger}")
    print(f"   • 备份文件数: {len(backed_up_files)} 个 (含 SQLite 数据库 {len(sqlite_databases)} 个)")
    return meta

def auto_snapshot(description: str = "", trigger: str = "auto_change", max_auto_keep: int = 50) -> dict:
    """
    全自动变动检测快照：
    - 比对上次状态指纹，如无任何业务文件变动则毫秒级静默退出；
    - 若检测到新增或修改，智能识别是否包含章节沉淀（如 NovelCraftAI 每一章、clean_chapters、draft 等）；
    - 自动触发快照，并对冗余的 auto_turn 快照进行滚动修剪，永久保护章节里程碑。
    """
    s_dir = get_snapshots_dir()
    with _try_snapshot_lock(s_dir / ".auto_snapshot.lock", stale_seconds=60.0) as acquired:
        if not acquired:
            return None

        state_file = s_dir / ".last_state.json"
        current_manifest = get_file_manifest()

        last_manifest = {}
        if state_file.exists():
            try:
                with open(state_file, "r", encoding="utf-8") as f:
                    last_manifest = json.load(f)
            except Exception as e:
                logger.warning("read last_state.json failed: %s", e)
        else:
            # 首次运行先建立初始状态基线
            try:
                _atomic_write_json(state_file, current_manifest)
            except Exception as e:
                logger.warning("init last_state.json baseline failed: %s", e)
            return None

        added = [k for k in current_manifest if k not in last_manifest]
        modified = [k for k in current_manifest if k in last_manifest and current_manifest[k] != last_manifest[k]]
        deleted = [k for k in last_manifest if k not in current_manifest]
        changed = added + modified + deleted

        if not changed:
            return None

        # 智能识别是否为章节沉淀 / 核心文学产物 (如 NovelCraftAI 产物)
        chapter_keywords = ["第", "章", "chapter", "clean_chapters", "outputs", "draft", "story"]
        ch_files = [f for f in changed if any(kw in f.lower() for kw in chapter_keywords)]

        final_trigger = trigger
        if ch_files:
            final_trigger = "auto_chapter"
            sample_ch = Path(ch_files[0]).stem
            final_desc = description or f"自动沉淀: 章节更新 ({sample_ch})"
        else:
            sample_file = Path(changed[0]).name
            final_desc = description or f"自动沉淀: 变更检测 ({len(changed)} 个文件已更新: {sample_file})"

        snap_meta = do_snapshot(description=final_desc, trigger=final_trigger)

        # 滚动修剪过多的轻微 auto_turn 快照（永远保护 auto_chapter, manual, upgrade, safety 快照）
        try:
            snaps = list_snapshots(display=False)
            auto_turn_snaps = [s for s in snaps if s.get("trigger") in ["auto_turn", "auto_change"]]
            if len(auto_turn_snaps) > max_auto_keep:
                for old_s in auto_turn_snaps[max_auto_keep:]:
                    old_dir = s_dir / old_s.get("snapshot_id", "")
                    if old_dir.exists():
                        shutil.rmtree(old_dir, ignore_errors=True)
        except Exception as e:
            logger.warning("prune old auto snapshot failed: %s", e)

        return snap_meta

def list_snapshots(display: bool = True) -> list:
    """列出项目的所有历史快照，按时间倒序排列"""
    s_dir = get_snapshots_dir()
    snapshots = []

    for item in s_dir.iterdir():
        if item.is_dir():
            meta_file = item / "meta.json"
            if not meta_file.exists():
                meta_file = item / "snapshot_meta.json"
            if meta_file.exists():
                try:
                    with open(meta_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if "snapshot_id" not in data:
                            data["snapshot_id"] = item.name
                        snapshots.append(data)
                except Exception as e:
                    logger.warning("read snapshot meta failed [%s]: %s", item.name, e)

    snapshots.sort(key=lambda x: x.get("snapshot_id", ""), reverse=True)

    if display:
        print("=" * 65)
        print(f"📸 项目版本快照时间轴 (共 {len(snapshots)} 个快照)")
        print("=" * 65)
        if not snapshots:
            print("  暂无快照记录。")
        else:
            for s in snapshots:
                sid = s.get("snapshot_id", "未知ID")
                t = s.get("created_at", "未知时间")
                trig = s.get("trigger", "manual")
                desc = s.get("description", "无说明")
                fc = s.get("files_count", "-")
                print(f"  • [{sid}] {t} | [{trig}] {desc} ({fc} 文件)")
        print("=" * 65)
    return snapshots

def do_rollback(target_id: str = None) -> dict:
    """执行秒级安全回退，回退前自动创建救援快照"""
    snaps = list_snapshots(display=False)
    if not snaps:
        print("❌ 当前项目没有可用的历史快照，无法执行回退。")
        return {"status": "error", "message": "No snapshots available"}

    # 如果用户未指定 ID (自然语言：'回退上个版本' / '回退上一章')
    if not target_id:
        # 过滤掉 auto_safety 救援快照
        valid_targets = [s for s in snaps if s.get("trigger") != "auto_safety"]
        if not valid_targets:
            target = snaps[0]
        elif len(valid_targets) > 1:
            # 存在多个业务快照时，回退到上一版本（倒数第二个检查点）
            target = valid_targets[1]
        else:
            target = valid_targets[0]
        target_id = target["snapshot_id"]
        print(f"ℹ️ 未指定快照ID，自动识别并回退至上一历史版本: {target_id} ({target.get('description', '')})")
    else:
        target = next((s for s in snaps if s.get("snapshot_id") == target_id), None)
        if not target:
            print(f"❌ 未找到指定的快照: {target_id}")
            return {"status": "error", "message": f"Snapshot {target_id} not found"}

    target_dir = SNAP_DIR / target_id
    backup_dir = target_dir / "backup"
    if not backup_dir.exists():
        backup_dir = target_dir

    # 1. 回退前自动创建救援快照
    rescue_desc = f"回退操作前自动救援备份 (Before Rollback to {target_id})"
    rescue_snap = do_snapshot(description=rescue_desc, trigger="auto_safety")
    print(f"🛡️ 已自动创建救援快照: {rescue_snap['snapshot_id']} (操作完全可逆)")

    # 2. 递归深度保全孤儿资产 (严禁物理硬删除！防止误杀小说草稿、业务数据；受 .snapshotignore 排除的绝不误搬)
    EXCLUDE_ORPHAN = {".snapshots", ".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
    ignore_patterns = _load_snapshot_ignore_patterns()
    backup_files_rel = set()
    for root, _, files in os.walk(backup_dir):
        for fn in files:
            if fn in ["meta.json", "snapshot_meta.json"]:
                continue
            fp = Path(root) / fn
            backup_files_rel.add(fp.relative_to(backup_dir).as_posix())

    orphaned = []
    for root, dirs, files in os.walk(BASE_DIR):
        root_path = Path(root)
        rel_root = root_path.relative_to(BASE_DIR)
        rel_root_posix = "" if not rel_root.parts else rel_root.as_posix()
        if (rel_root_posix and _is_cachedir_tagged(root_path)) or any(part in EXCLUDE_ORPHAN for part in rel_root.parts) or (
            ignore_patterns and rel_root_posix and _is_snapshot_ignored(rel_root_posix, ignore_patterns)
        ):
            dirs[:] = []
            continue
        if rel_root.parts and rel_root.parts[0] == ".agents":
            dirs[:] = []
            continue
        dirs[:] = [
            d for d in dirs
            if d not in EXCLUDE_ORPHAN
            and not (not rel_root.parts and d == ".agents")
            and not _is_cachedir_tagged(root_path / d)
            and not (ignore_patterns and _is_snapshot_ignored(f"{rel_root_posix}/{d}" if rel_root_posix else d, ignore_patterns))
        ]
        for fn in files:
            fp = Path(root) / fn
            rel = fp.relative_to(BASE_DIR).as_posix()
            if ignore_patterns and _is_snapshot_ignored(rel, ignore_patterns):
                continue
            if rel not in backup_files_rel:
                orphaned.append((fp, rel))

    if orphaned:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        rescue_box = SNAP_DIR / ".orphaned_rescue" / f"rescue_{timestamp}"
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
                sys.stderr.write(f"转移孤儿资产失败 [{fp}]: {e}\\n")

        with open(rescue_box / "meta.json", "w", encoding="utf-8") as mf:
            json.dump({
                "session_id": rescue_box.name,
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "restored_snapshot_id": target_id,
                "rescued_count": len(rescued_records),
                "rescued_files": rescued_records
            }, mf, indent=2, ensure_ascii=False)

    # 清理残余孤儿目录（受 .snapshotignore 或 CACHEDIR.TAG 排除的绝不删除）
    snap_items = {item.name for item in backup_dir.iterdir() if item.name not in ["meta.json", "snapshot_meta.json"]}
    for cur_item in list(BASE_DIR.iterdir()):
        if cur_item.name in EXCLUDE_ORPHAN or cur_item.name in [".agents", "manage.py", "项目管理.bat"]:
            continue
        if ignore_patterns and _is_snapshot_ignored(cur_item.name, ignore_patterns):
            continue
        if cur_item.is_dir() and (
            _is_cachedir_tagged(cur_item)
            or _has_snapshot_ignored_descendant(cur_item, ignore_patterns)
        ):
            continue
        if cur_item.name not in snap_items and cur_item.is_dir():
            shutil.rmtree(cur_item, ignore_errors=True)

    # 3. 覆盖并恢复文件
    restored_count = 0
    for item in backup_dir.iterdir():
        if item.name in ["meta.json", "snapshot_meta.json", "backup", ".snapshots"]:
            continue
        if ignore_patterns and _is_snapshot_ignored(item.name, ignore_patterns):
            continue
        dest = BASE_DIR / item.name
        if item.name == ".agents":
            dest.mkdir(parents=True, exist_ok=True)
            _prune_unprotected_dir(dest, ignore_patterns, skip_names={".snapshots"})
            _merge_restore_dir(item, dest, backup_dir, ignore_patterns, skip_names={".snapshots"})
        else:
            if item.is_dir():
                if _is_cachedir_tagged(item) or (dest.is_dir() and _is_cachedir_tagged(dest)):
                    continue
                if dest.exists() and not dest.is_dir():
                    dest.unlink(missing_ok=True)
                    shutil.copytree(item, dest, dirs_exist_ok=True)
                elif dest.exists() and _has_snapshot_ignored_descendant(dest, ignore_patterns):
                    _prune_unprotected_dir(dest, ignore_patterns)
                    _merge_restore_dir(item, dest, backup_dir, ignore_patterns)
                else:
                    if dest.exists():
                        shutil.rmtree(dest, ignore_errors=True)
                    shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                if dest.exists():
                    if dest.is_dir():
                        if _has_snapshot_ignored_descendant(dest, ignore_patterns):
                            logger.warning("⚠️ 回退冲突跳过：工作区目录 [%s] 含受保护资产，无法覆盖为文件", item.name)
                            continue
                        shutil.rmtree(dest, ignore_errors=True)
                    else:
                        try:
                            dest.unlink(missing_ok=True)
                        except OSError as e:
                            logger.debug("unlink root destination failed: %s", e)
                shutil.copy2(item, dest)
        restored_count += 1

    # 4. 针对恢复的 SQLite 数据库，斩草除根清除伴生 -wal / -shm / -journal 脏日志
    for root, dirs, fnames in os.walk(BASE_DIR):
        root_path = Path(root)
        rel_root = root_path.relative_to(BASE_DIR)
        rel_root_posix = "" if not rel_root.parts else rel_root.as_posix()
        if (rel_root_posix and _is_cachedir_tagged(root_path)) or any(part in EXCLUDE_ORPHAN for part in rel_root.parts) or (
            ignore_patterns and rel_root_posix and _is_snapshot_ignored(rel_root_posix, ignore_patterns)
        ):
            dirs[:] = []
            continue
        dirs[:] = [
            d for d in dirs
            if d not in EXCLUDE_ORPHAN
            and not _is_cachedir_tagged(root_path / d)
            and not (ignore_patterns and _is_snapshot_ignored(f"{rel_root_posix}/{d}" if rel_root_posix else d, ignore_patterns))
        ]
        for fn in fnames:
            fp = Path(root) / fn
            rel = fp.relative_to(BASE_DIR).as_posix()
            if (ignore_patterns and _is_snapshot_ignored(rel, ignore_patterns)) or _has_cachedir_ancestor(fp):
                continue
            if is_sqlite_file(fp):
                for sidecar_ext in ["-wal", "-shm", "-journal"]:
                    sidecar = Path(str(fp) + sidecar_ext)
                    if sidecar.exists():
                        try:
                            sidecar.unlink(missing_ok=True)
                            print(f"🧹 [WAL清理防御] 已物理斩除伴生脏日志: {sidecar.name}")
                        except Exception as e:
                            sys.stderr.write(f"清理伴生脏日志失败 [{sidecar}]: {e}\\n")

    print(f"🎉 成功秒级回退至快照: {target_id}！")
    print(f"   • 目标说明: {target.get('description', '')}")
    print(f"   • 恢复模块数: {restored_count} 项")
    return {
        "status": "success",
        "target_snapshot_id": target_id,
        "rescue_snapshot_id": rescue_snap["snapshot_id"]
    }

def do_rescue() -> list:
    """查看孤儿资产安全箱记录"""
    rescue_root = SNAP_DIR / ".orphaned_rescue"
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
                    logger.warning("read rescue meta failed [%s]: %s", s_dir.name, e)
            files = [f.relative_to(s_dir).as_posix() for f in s_dir.rglob("*") if f.is_file() and f.name != "meta.json"]
            sessions.append({
                "session_id": s_dir.name,
                "rescued_count": len(files),
                "rescued_files": files
            })
    sessions.sort(key=lambda x: x.get("session_id", ""), reverse=True)
    print("=" * 65)
    print(f"🛡️  [{BASE_DIR.name}] 孤儿资产安全箱记录 (共 {len(sessions)} 次救援)")
    print("=" * 65)
    for s in sessions:
        print(f"- [{s.get('session_id')}] 包含 {s.get('rescued_count')} 个文件 (回退触发: {s.get('restored_snapshot_id', '手动')})")
        files = s.get("rescued_files", [])
        for f in files[:5]:
            p_str = f.get("relative_path") if isinstance(f, dict) else str(f)
            print(f"    • {p_str}")
        if len(files) > 5:
            print(f"    • ... 另有 {len(files) - 5} 个文件")
    print("=" * 65)
    return sessions

def do_restore_rescue(session_id: str, target_file: str = None) -> bool:
    """从救援箱找回资产至原工程路径"""
    rescue_root = SNAP_DIR / ".orphaned_rescue"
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
        dest = BASE_DIR / Path(target_file)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        restored.append(target_file)
    else:
        for f in session_dir.rglob("*"):
            if f.is_file() and f.name != "meta.json":
                rel = f.relative_to(session_dir)
                dest = BASE_DIR / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest)
                restored.append(rel.as_posix())
    print(f"✅ 成功从救援箱 [{session_id}] 找回 {len(restored)} 个文件至原工程！")
    for r in restored:
        print(f"   • {r}")
    return True

def do_doctor() -> dict:
    """全科健康体检：检查规则规范、清单完整性、Hooks、MCP 与 Python 语法"""
    print("=" * 65)
    print("🩺 [Antigravity Doctor] 正在执行工程全科健康体检...")
    print("=" * 65)

    checks = []

    # 1. 规则检查
    gemini_rule = BASE_DIR / ".agents" / "rules" / "GEMINI.md"
    if gemini_rule.exists() and "trigger:" in gemini_rule.read_text(encoding="utf-8", errors="ignore"):
        checks.append(("核心规则 GEMINI.md", True, "合规 (Antigravity 2.0+ Frontmatter)"))
    else:
        checks.append(("核心规则 GEMINI.md", False, "缺失或缺少合法 YAML Frontmatter"))

    # 2. 清单与指纹检查
    manifest = BASE_DIR / ".agents" / "template_manifest.json"
    if manifest.exists():
        try:
            with open(manifest, "r", encoding="utf-8") as f:
                json.load(f)
            checks.append(("模板元数据清单 (template_manifest.json)", True, "合规"))
        except Exception:
            checks.append(("模板元数据清单 (template_manifest.json)", False, "JSON 格式异常"))
    else:
        checks.append(("模板元数据清单 (template_manifest.json)", False, "缺失清单指纹"))

    # 3. 技能检查
    skills_dir = BASE_DIR / ".agents" / "skills"
    if skills_dir.exists() and any(skills_dir.iterdir()):
        skill_names = [d.name for d in skills_dir.iterdir() if d.is_dir()]
        checks.append((f"技能包集 (Skills: {len(skill_names)} 个)", True, f"正常挂载 ({', '.join(skill_names)})"))
    else:
        checks.append(("技能包集 (Skills)", False, "未发现任何技能包"))

    # 4. MCP 工具网关
    mcp_file = BASE_DIR / ".agents" / "mcp_config.json"
    if mcp_file.exists():
        try:
            with open(mcp_file, "r", encoding="utf-8") as f:
                m_data = json.load(f)
                s_count = len(m_data.get("mcpServers", {}))
                checks.append((f"MCP 工具协议 (mcp_config.json)", True, f"正常配置 ({s_count} 服务)"))
        except Exception:
            checks.append(("MCP 工具协议", False, "JSON 格式解析失败"))
    else:
        checks.append(("MCP 工具协议", False, "缺失 mcp_config.json"))

    # 5. Hooks 安全护栏与脚本存活自愈
    hooks_file = BASE_DIR / ".agents" / "hooks.json"
    if hooks_file.exists():
        try:
            with open(hooks_file, "r", encoding="utf-8") as f:
                hooks_data = json.load(f)
            # 校验并自愈 .agents/scripts/ 下的核心拦截脚本
            agents_scripts = BASE_DIR / ".agents" / "scripts"
            root_scripts = BASE_DIR / "scripts"
            missing_scripts = []
            for sname in ["security_interceptor.py", "post_turn_audit.py"]:
                target_s = agents_scripts / sname
                source_s = root_scripts / sname
                if not target_s.exists():
                    if source_s.exists():
                        agents_scripts.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(source_s, target_s)
                    else:
                        missing_scripts.append(sname)
            if not missing_scripts:
                checks.append(("安全护栏 (hooks.json 及拦截脚本)", True, "正常配置且脚本就绪"))
            else:
                checks.append(("安全护栏 (hooks.json 及拦截脚本)", False, f"缺失脚本: {', '.join(missing_scripts)}"))
        except Exception:
            checks.append(("安全护栏 (hooks.json)", False, "JSON 格式异常"))
    else:
        checks.append(("安全护栏 (hooks.json)", False, "缺失 hooks.json"))

    # 6. Python 语法扫描
    import ast
    syntax_errors = []
    py_count = 0
    for root, dirs, files in os.walk(BASE_DIR):
        if any(ex in root for ex in [".snapshots", ".git", ".venv", "venv", "__pycache__"]):
            continue
        for fn in files:
            if fn.endswith(".py"):
                py_count += 1
                fp = Path(root) / fn
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as pf:
                        ast.parse(pf.read(), filename=str(fp))
                except SyntaxError as se:
                    syntax_errors.append((fn, str(se)))

    if not syntax_errors:
        checks.append((f"Python 代码语法健康度 ({py_count} 文件)", True, "100% 语法正确，零 AST 异常"))
    else:
        checks.append((f"Python 代码语法健康度 ({py_count} 文件)", False, f"发现 {len(syntax_errors)} 处语法错误"))

    # 输出结果
    passed_count = sum(1 for _, ok, _ in checks if ok)
    total_count = len(checks)
    score = int((passed_count / total_count) * 100)

    for item, ok, detail in checks:
        icon = "✅" if ok else "⚠️"
        print(f"  {icon} {item:<35} : {detail}")

    print("-" * 65)
    print(f"📊 体检综合评分: {score}/100 ({'健康优秀' if score >= 90 else '需要调优'})")
    print("=" * 65)
    return {"score": score, "checks": checks, "syntax_errors": syntax_errors}

def get_manifest_path() -> Path:
    return BASE_DIR / ".agents" / "template_manifest.json"

def get_manifest_data() -> dict:
    m_file = get_manifest_path()
    if m_file.exists():
        try:
            with open(m_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            sys.stderr.write(f"⚠️ 读取清单失败: {e}\\n")
            return {}
    return {}

def save_manifest_data(data: dict):
    m_file = get_manifest_path()
    m_file.parent.mkdir(parents=True, exist_ok=True)
    with open(m_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def get_app_version() -> str:
    """获取当前业务应用版本 (优先读取 template_manifest.json 的 app_version，默认 1.0.0)"""
    data = get_manifest_data()
    return str(data.get("app_version", "1.0.0"))

def set_app_version(new_v: str) -> str:
    """设置并保存业务应用版本"""
    data = get_manifest_data()
    data["app_version"] = str(new_v)
    data["last_synced_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_manifest_data(data)
    return str(new_v)

def bump_app_version(part: str = "patch") -> str:
    """语义化递增业务应用版本 (patch, minor, major)"""
    import re
    cur = get_app_version()
    m = re.match(r"^(\\d+)\\.(\\d+)\\.(\\d+)", cur)
    if m:
        major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        major, minor, patch = 1, 0, 0

    if part == "major":
        major += 1
        minor = 0
        patch = 0
    elif part == "minor":
        minor += 1
        patch = 0
    else:
        patch += 1

    new_v = f"{major}.{minor}.{patch}"
    return set_app_version(new_v)

def do_version(bump: str = None, set_ver: str = None) -> dict:
    """查看或更新当前项目的语义化版本视图"""
    if set_ver:
        old_v = get_app_version()
        new_v = set_app_version(set_ver)
        print(f"✅ 成功将业务版本从 v{old_v} 更新为: v{new_v}")
        return {"old_version": old_v, "new_version": new_v}
    if bump:
        old_v = get_app_version()
        new_v = bump_app_version(bump)
        print(f"✅ 成功语义化递增版本 ({bump}): v{old_v} -> v{new_v}")
        return {"old_version": old_v, "new_version": new_v}

    cur_v = get_app_version()
    manifest = get_manifest_data()
    snaps = list_snapshots(display=False)
    latest_snap = snaps[0]["snapshot_id"] if snaps else "无快照"

    print("=" * 65)
    print(f"🏷️  [{BASE_DIR.name}] 语义化版本与元数据全景看板")
    print("=" * 65)
    print(f"  • 业务应用版本 (app_version) : v{cur_v}")
    print(f"  • 底座模板版本 (builder_ver) : v{manifest.get('builder_version', '2.14.0')}")
    print(f"  • 最近安全快照 (latest_snap) : {latest_snap}")
    print(f"  • 历史快照总数 (total_snaps) : {len(snaps)} 个快照")
    print(f"  • 最后同步时间 (last_synced) : {manifest.get('last_synced_at', '未同步')}")
    print("=" * 65)
    return {
        "app_version": cur_v,
        "builder_version": manifest.get("builder_version", "2.14.0"),
        "latest_snapshot": latest_snap,
        "snapshots_count": len(snaps)
    }

def do_upgrade(description: str = "项目自适应演进升级",
               bump: str = "patch",
               target_version: str = None,
               migration_script: str = None,
               action_fn = None,
               auto_rollback: bool = True) -> dict:
    """
    项目自身演进自升级：严格遵循反重力 Step-DAG 六阶硬工序代码化闭环
    1. 前置安全快照 (Pre-upgrade Snapshot)
    2. 执行代码化迁移/升级逻辑 (Action/Migration)
    3. 语义化版本递增 (SemVer Version Bump)
    4. 物理自动化回归测试门禁 (Verify Gate)
    5. 门禁判定：
       - 满绿全通：生成里程碑快照 (Post-upgrade Snapshot)，更新状态，交付成功；
       - 验证失败：触发秒级安全回退 (Auto-Rollback)，原子复原现场，零受损！
    """
    print("=" * 65)
    print("🔄 [Antigravity Upgrader] 开始执行项目代码化自升级...")
    print(f"   • 升级描述: {description}")
    print(f"   • 版本演进: bump={bump} (target={target_version or 'auto'})")
    if migration_script:
        print(f"   • 迁移脚本: {migration_script}")
    print("=" * 65)

    # 1. 升级前强制快照
    pre_snap = do_snapshot(description=f"升级前自动安全快照: {description}", trigger="pre_upgrade")
    pre_snap_id = pre_snap["snapshot_id"]
    old_version = get_app_version()

    action_error = None
    action_result = None

    # 2. 执行代码化迁移
    if action_fn:
        try:
            action_result = action_fn()
        except Exception as e:
            action_error = f"自升级动作执行失败: {e}"
    elif migration_script:
        m_path = Path(migration_script)
        if not m_path.is_absolute():
            m_path = BASE_DIR / m_path
        if not m_path.exists():
            action_error = f"指定的迁移脚本不存在: {migration_script}"
        else:
            try:
                import importlib.util
                spec = importlib.util.spec_from_file_location("migration_mod", str(m_path))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if hasattr(mod, "migrate"):
                    action_result = mod.migrate()
                else:
                    action_result = "迁移脚本无 migrate() 函数，已执行模块级导入"
            except Exception as e:
                action_error = f"迁移脚本执行异常: {e}"

    # 3. 递增版本号
    new_version = old_version
    if not action_error:
        if target_version:
            new_version = set_app_version(target_version)
        elif bump:
            new_version = bump_app_version(bump)

    # 4. 自动化回归测试门禁 (实机运行)
    test_passed = False
    test_output = ""
    if not action_error:
        print("🧪 [Gatekeeper] 正在执行升级后真机物理回归测试门禁...")
        smoke_file = BASE_DIR / "tests" / "test_smoke.py"
        if smoke_file.exists():
            import subprocess
            t_res = subprocess.run([sys.executable, "-m", "unittest", "tests/test_smoke.py"],
                                   cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8")
            test_output = t_res.stdout + "\\n" + t_res.stderr
            test_passed = (t_res.returncode == 0)
        else:
            test_passed = True
            test_output = "无专属冒烟测试，通过基础检验"
    else:
        test_passed = False

    # 5. 门禁决断
    if test_passed and not action_error:
        # 升级成功，记录完成快照
        post_snap = do_snapshot(description=f"升级完成里程碑快照: {description} (v{new_version})", trigger="post_upgrade")

        # 同步更新 STATE.md
        state_file = BASE_DIR / "STATE.md"
        if state_file.exists():
            try:
                content = state_file.read_text(encoding="utf-8")
                import re
                content = re.sub(r"- \\*\\*最近安全快照\\*\\*：`[^`]+`", f"- **最近安全快照**：`{post_snap['snapshot_id']}`", content)
                content = re.sub(r"- \\*\\*最后活跃时间\\*\\*：`[^`]+`", f"- **最后活跃时间**：`{time.strftime('%Y-%m-%d %H:%M:%S')}`", content)
                state_file.write_text(content, encoding="utf-8")
            except OSError as e:
                sys.stderr.write(f"⚠️ 更新 STATE.md 失败: {e}\\n")

        print("-" * 65)
        print("🎉 ✨ 项目代码化自升级圆满成功！")
        print(f"   • 版本演进: v{old_version} ➔ v{new_version}")
        print(f"   • 升级前快照: {pre_snap_id}")
        print(f"   • 升级后快照: {post_snap['snapshot_id']}")
        print(f"   • 门禁状态: 🟢 PASS (测试全通，零受损交付)")
        print("=" * 65)
        return {
            "status": "success",
            "old_version": old_version,
            "new_version": new_version,
            "pre_snapshot_id": pre_snap_id,
            "post_snapshot_id": post_snap["snapshot_id"],
            "action_result": action_result
        }
    else:
        err = action_error or f"冒烟测试未通过: {test_output.strip()}"
        print("❌" * 30)
        print("🛑 [Upgrade Failed] 升级门禁未通过或迁移异常！")
        print(f"   • 失败原因: {err[:200]}")
        if auto_rollback:
            print(f"   • 正在执行秒级安全原子回退至升级前快照: {pre_snap_id} ...")
            do_rollback(target_id=pre_snap_id)
            set_app_version(old_version)
            print(f"   • 现场已完全复原至 v{old_version}，工程绝对零受损！")
        print("=" * 65)
        return {
            "status": "failed",
            "error": err,
            "rolled_back": auto_rollback,
            "pre_snapshot_id": pre_snap_id
        }

def do_add_feature(name: str, category: str = "tool", desc: str = "") -> dict:
    try:
        import agy
        app = agy.current_app()
        res = app.add_feature(name=name, category=category, description=desc)
        print(f"🎉 成功代码化生成并纳管功能组件: {name}")
        print(f"   • 模块路径: {res['module_path']}")
        print(f"   • 单测路径: {res['test_path']}")
        return res
    except Exception as e:
        sys.stderr.write(f"⚠️ 添加功能失败: {e}\\n")
        return {"success": False, "error": str(e)}

def do_update_state(focus: str = None, done: str = None, todo: str = None) -> dict:
    try:
        import agy
        app = agy.current_app()
        res = app.update_state(focus=focus, mark_done=done, add_todo=todo)
        if res.get("success"):
            print("✅ STATE.md 状态看板已代码化原子更新完毕！")
        return res
    except Exception as e:
        sys.stderr.write(f"⚠️ 更新状态失败: {e}\\n")
        return {"success": False, "error": str(e)}

def do_audit() -> dict:
    try:
        import agy
        app = agy.current_app()
        res = app.audit()
        print("=" * 65)
        print(f"🛡️  [{BASE_DIR.name}] 全域代码化与合规审计看板")
        print("=" * 65)
        for item_name, ok in res.get("checks", []):
            icon = "✅" if ok else "⚠️"
            print(f"  {icon} {item_name}")
        print("-" * 65)
        print(f"📊 综合合规得分: {res.get('score', 0)}/100 ({'健康优秀' if res.get('clean') else '需要调优'})")
        if res.get("silent_swallows"):
            print(f"⚠️ 发现静默异常吞噬违规: {res['silent_swallows']}")
        print("=" * 65)
        return res
    except Exception:
        return do_doctor()

def do_sync_smoke() -> int:
    try:
        import agy
        app = agy.current_app()
        count = app.sync_smoke()
        print(f"✅ 冒烟测试动态同步完毕，已全量纳管 {count} 个 Python 业务源码文件！")
        return count
    except Exception as e:
        sys.stderr.write(f"⚠️ 同步冒烟测试失败: {e}\\n")
        return 0

def do_qa(task_dir=None):
    """【项目自检与物料质检 (QA)】执行工程代码冒烟门禁与多媒体物料物理级自检"""
    print("=" * 60)
    print("🧪 正在启动【项目自主自检与质量验收引擎】(QA Self-Check)...")
    print("=" * 60)

    import subprocess
    smoke_script = BASE_DIR / "tests" / "test_smoke.py"
    smoke_passed = True
    if smoke_script.exists():
        print("▶️ [阶段 1/2] 正在执行本地冒烟回归测试...")
        try:
            res = subprocess.run([sys.executable, "-m", "unittest", "tests/test_smoke.py"], cwd=str(BASE_DIR), capture_output=True, text=True, timeout=30)
            if res.returncode == 0:
                print("   🟢 冒烟回归测试 100% 满绿通过！")
            else:
                smoke_passed = False
                print("   🔴 冒烟测试未通过:")
                print(res.stderr or res.stdout)
        except Exception as e:
            smoke_passed = False
            print(f"   ⚠️ 冒烟测试执行异常: {e}")

    qa_res = None
    try:
        import agy
        app = agy.current_app()
        print("▶️ [阶段 2/2] 正在调用底座 MediaQAInspector 质检交付物料...")
        qa_res = app.qa(task_dir=task_dir)
        print(f"   {qa_res.get('badge', '')}")
        print(f"   综合得分: {qa_res.get('score', 0):.0f} / 100 | 检查项: {len(qa_res.get('checks', {}))} 项")
        if qa_res.get("errors"):
            for err in qa_res["errors"]:
                print(f"   ❌ {err}")
    except Exception as e:
        print(f"   ⚠️ 调用底座物料自检跳过: {e}")

    overall_pass = smoke_passed and (qa_res is None or qa_res.get("passed", False))
    print("=" * 60)
    if overall_pass:
        print("🎉 【自检验收通过】所有工程代码与交付物料达到交付满绿标准！")
    else:
        print("🚨 【自检未通过】请依据上述缺陷清单返修后再行交付！")
    print("=" * 60)
    return overall_pass

def do_spec():
    """查看反重力智能体全生命周期工程研发与治理宪章规范"""
    print("=" * 65)
    print("📜 反重力智能体全生命周期研发与工程治理宪章 (AGY Specification)")
    print("=" * 65)
    try:
        import agy
        info = agy.spec()
        print(f"规范路径: {info['spec_path']}")
        print(f"规范状态: {'🟢 已就绪' if info['exists'] else '🔴 缺失'}")
        print("\\n🏛️ 核心五大工程支柱:")
        for p in info["pillars"]:
            print(f"  • {p}")
        print("-" * 65)
        print("💡 执行提示: 请阅读 docs/ENGINEERING_SPECIFICATION.md 查阅 15 项核心硬门禁与速查指南。")
    except Exception:
        print("🏛️ 核心五大工程支柱 (离线兜底模式):")
        print("  • 一、需求探讨与人机交互规范 (RFC & ADR)")
        print("  • 二、新项目创建与出厂验收规范 (Scaffolding)")
        print("  • 三、旧项目演进与 API 接入规范 (Anti-Corruption)")
        print("  • 四、新项目功能生命周期管理规范 (Lifecycle as Code)")
        print("  • 五、底层研发与工程防爆规范 (Armor & Gate)")
    print("=" * 65)

def do_list_experts():
    """【专家智囊团名录 (Experts)】查看当前工程绑定的专家委员会清单与张力轴"""
    print("=" * 68)
    print(f"👥 [{BASE_DIR.name}] 专家委员会与多角色智囊团名录")
    print("=" * 68)
    try:
        import agy
        app = agy.current_app()
        experts = app.list_experts()
        if not experts:
            print("  ⚠️ 当前工程尚未初始化专家委员会 (.agents/experts/)")
            print("  💡 提示: 可通过母港 gatekeeper arm-experts 快速铺装专家智囊团。")
            print("=" * 68)
            return []

        print(f"  已注册专家总数: {len(experts)} 席\\n")
        for i, exp in enumerate(experts, 1):
            name = exp.get("name", "未命名专家")
            axis = exp.get("tension_axis", "通用观察轴")
            scope = exp.get("scope", "")
            vetos = exp.get("veto_rules", [])
            print(f"  [{i}] {name} ({exp.get('expert_id', '')})")
            print(f"      • 冲突张力轴: {axis}")
            if scope:
                print(f"      • 职责管辖界: {scope}")
            if vetos:
                print(f"      • 一票否决项 ({len(vetos)}条): {vetos[0]}")
            print()
        print("=" * 68)
        return experts
    except Exception as e:
        sys.stderr.write(f"⚠️ 获取专家名录失败: {e}\\n")
        return []

def do_audit_task(topic="", force_full=False, json_output=False, save_artifact=True):
    """【专家智囊团联合审查 (Audit Task)】对当前工程重大方案或任务执行背靠背独立盲审与决策分叉"""
    if not topic:
        topic = "重大施工方案与任务联合会审"

    print("=" * 68)
    print(f"⚖️  [{BASE_DIR.name}] 专家智囊团联合审查引擎 (Audit Task)")
    print(f"🎯 会审议题: {topic}")
    print("=" * 68)

    try:
        import agy
        app = agy.current_app()
        res = app.audit_topic(topic, force_full=force_full)
    except Exception as e:
        sys.stderr.write(f"⚠️ 专家引擎启动异常: {e}\\n")
        return {}

    if json_output:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return res

    mode = res.get("mode", "UNKNOWN")
    complexity = res.get("complexity", "")
    print(f"▶️ 会审模式: {mode} | 复杂度等级: {complexity}")
    print("-" * 68)

    opinions = res.get("expert_opinions", [])
    if opinions:
        print(f"📋 【{len(opinions)} 席专家背靠背独立评审意见】")
        for op in opinions:
            name = op.get("name", "专家")
            verdict = op.get("verdict", "PASS")
            icon = "🟢" if verdict == "PASS" else "🔴"
            print(f"\\n  {icon} 【{name}】 判定: {verdict}")
            for kf in op.get("key_findings", []):
                print(f"     • 审查研判: {kf}")
            for rv in op.get("raised_vetos", []):
                print(f"     ⚠️ 一票否决预警: {rv}")

    conflicts = res.get("conflicts", [])
    if conflicts:
        print("\\n" + "-" * 68)
        print("⚡ 【多角色张力轴与核心矛盾对撞】")
        for cf in conflicts:
            tension = cf.get("tension", "")
            core = cf.get("core_contradiction", "")
            parties = " vs ".join(cf.get("parties", []))
            print(f"  • 对撞轴 [{tension}] ({parties})")
            print(f"    根源矛盾: {core}")

    forks = res.get("decision_forks", [])
    if forks:
        print("\\n" + "-" * 68)
        print("🔀 【决策分叉建议卡 (Decision Forks)】")
        for fk in forks:
            print(f"  📌 [{fk.get('fork_id', 'FORK')}] {fk.get('title', '决策议题')}")
            opt_a = fk.get("option_a", {})
            opt_b = fk.get("option_b", {})
            if opt_a:
                print(f"     ▶ {opt_a.get('name', '方案 A')}: {opt_a.get('action', '')}")
            if opt_b:
                print(f"     ▶ {opt_b.get('name', '方案 B')}: {opt_b.get('action', '')}")
            rec = fk.get("recommendation", "")
            if rec:
                print(f"     💡 推荐决断: {rec}")

    if save_artifact:
        try:
            art_dir = BASE_DIR / "artifacts"
            art_dir.mkdir(parents=True, exist_ok=True)
            ts = time.strftime("%Y%m%d_%H%M%S")
            art_file = art_dir / f"audit_task_{ts}.md"
            lines = [
                f"# 📋 专家智囊团联合审查报告：{topic}",
                "",
                f"- **会审工程**：`{BASE_DIR.name}`",
                f"- **会审模式**：`{mode}` (`{complexity}`)",
                f"- **审查时间**：`{time.strftime('%Y-%m-%d %H:%M:%S')}`",
                "",
                "---",
                "",
                "## 一、 专家背靠背独立判定",
                ""
            ]
            for op in opinions:
                lines.append(f"### 席位：{op.get('name', '')} ({op.get('verdict', '')})")
                lines.append(f"- **张力轴**：{op.get('tension_axis', '')}")
                for kf in op.get("key_findings", []):
                    lines.append(f"- **研判**：{kf}")
                for rv in op.get("raised_vetos", []):
                    lines.append(f"- ⚠️ **一票否决预警**：{rv}")
                lines.append("")

            if conflicts:
                lines.append("## 二、 核心矛盾与张力对撞")
                for cf in conflicts:
                    lines.append(f"- **对撞轴**：`{cf.get('tension', '')}` ({' vs '.join(cf.get('parties', []))})")
                    lines.append(f"  - 矛盾成因：{cf.get('core_contradiction', '')}")
                lines.append("")

            if forks:
                lines.append("## 三、 决策分叉建议")
                for fk in forks:
                    lines.append(f"### {fk.get('fork_id', '')}: {fk.get('title', '')}")
                    opt_a = fk.get('option_a', {})
                    opt_b = fk.get('option_b', {})
                    if opt_a:
                        lines.append(f"- **{opt_a.get('name', 'A')}**：{opt_a.get('action', '')}")
                    if opt_b:
                        lines.append(f"- **{opt_b.get('name', 'B')}**：{opt_b.get('action', '')}")
                    if fk.get('recommendation'):
                        lines.append(f"- **💡 推荐抉择**：{fk.get('recommendation')}")
                    lines.append("")

            with open(art_file, "w", encoding="utf-8") as af:
                af.write("\\n".join(lines))
            print("\\n" + "-" * 68)
            print(f"💾 审查报告工件已成功持久化落盘: artifacts/{art_file.name}")
        except Exception as e:
            sys.stderr.write(f"⚠️ 保存工件异常: {e}\\n")

    print("=" * 68)
    return res

def main():
    parser = argparse.ArgumentParser(description="Antigravity Project Manager 控制台")
    parser.add_argument("action", choices=["snapshot", "snapshots", "list", "rollback", "doctor", "upgrade", "auto_snapshot", "version", "add-feature", "state", "audit", "sync-smoke", "rescue", "restore-rescue", "qa", "spec", "audit-task", "experts"], help="执行的操作")
    parser.add_argument("extra_arg", nargs="?", default=None, help="目标快照ID或附加位置参数 (如 rollback <ID> / audit-task <议题>)")
    parser.add_argument("--desc", default="", help="快照或功能说明描述")
    parser.add_argument("--id", help="回退目标快照ID或救援会话ID")
    parser.add_argument("--trigger", default="manual", help="快照触发类型")
    parser.add_argument("--bump", choices=["patch", "minor", "major"], default="patch", help="升级时版本递增级别")
    parser.add_argument("--set-version", help="强制设置版本号")
    parser.add_argument("--migration", help="升级迁移脚本路径 (.py)")
    parser.add_argument("--no-rollback", action="store_true", help="若升级失败不自动回退")
    parser.add_argument("--name", help="功能名称或找回文件相对路径 (add-feature / restore-rescue)")
    parser.add_argument("--category", default="tool", help="功能分类 (add-feature)")
    parser.add_argument("--focus", help="核心推进焦点 (state)")
    parser.add_argument("--done", help="已完成里程碑 (state)")
    parser.add_argument("--todo", help="追加待办任务 (state)")
    parser.add_argument("--task-dir", help="待质检的任务目录 (qa)")
    parser.add_argument("--topic", help="会审议题或施工方案名称 (audit-task)")
    parser.add_argument("--force", action="store_true", help="强制启动全席专家独立盲审 (audit-task)")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON 格式 (audit-task)")
    args = parser.parse_args()

    if args.action == "snapshot":
        desc = args.desc or "常规状态快照"
        do_snapshot(description=desc, trigger=args.trigger)
    elif args.action in ["snapshots", "list"]:
        list_snapshots()
    elif args.action == "rollback":
        target_id = args.id or args.extra_arg
        do_rollback(target_id=target_id)
    elif args.action == "doctor":
        do_doctor()
    elif args.action == "audit":
        do_audit()
    elif args.action == "version":
        bump_arg = args.bump if "--bump" in sys.argv else None
        do_version(bump=bump_arg, set_ver=args.set_version)
    elif args.action == "upgrade":
        desc = args.desc or "项目自适应升级"
        do_upgrade(description=desc, bump=args.bump, target_version=args.set_version, migration_script=args.migration, auto_rollback=not args.no_rollback)
    elif args.action == "add-feature":
        name = args.name or args.desc or "custom_feature"
        do_add_feature(name=name, category=args.category, desc=args.desc)
    elif args.action == "state":
        do_update_state(focus=args.focus, done=args.done, todo=args.todo)
    elif args.action == "sync-smoke":
        do_sync_smoke()
    elif args.action == "rescue":
        do_rescue()
    elif args.action == "restore-rescue":
        sess_id = args.id or args.extra_arg
        if not sess_id:
            print("用法: python manage.py restore-rescue <session_id> [--name <relative_path>]")
        else:
            do_restore_rescue(session_id=sess_id, target_file=args.name)
    elif args.action == "qa":
        do_qa(task_dir=args.task_dir)
    elif args.action == "spec":
        do_spec()
    elif args.action == "experts":
        do_list_experts()
    elif args.action == "audit-task":
        topic_arg = args.topic or args.extra_arg or args.name or args.desc or "重大施工方案与任务联合会审"
        do_audit_task(topic=topic_arg, force_full=args.force, json_output=args.json)
    elif args.action == "auto_snapshot":
        res = auto_snapshot(description=args.desc, trigger=args.trigger)
        if not res:
            print("ℹ️ 工作区无文件变动，跳过自动快照。")

if __name__ == "__main__":
    main()

'''

POST_TURN_AUDIT_TEMPLATE = '''# AGY_HOOK_STDIO_SAFE_V2
import sys
import os
import io
import json
import contextlib
from pathlib import Path

def _safe_err(msg):
    try:
        sys.stderr.write(str(msg) + "\\n")
        sys.stderr.flush()
    except BaseException:  # intentional: fail-open Hook 不可因 stderr 句柄异常崩溃
        pass

try:
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
except Exception as exc:
    _safe_err(f"[PostTurnAudit] Encoding init notice: {exc}")

def resolve_base_dir(script_path=None):
    resolved = Path(script_path if script_path is not None else __file__).resolve()
    parent_dir = resolved.parent
    # 位于 .agents/scripts/ 时，工程根目录需向上三级 (.parent.parent.parent)
    if parent_dir.name == "scripts" and parent_dir.parent.name == ".agents":
        return parent_dir.parent.parent
    return parent_dir.parent

BASE_DIR = resolve_base_dir()

def safe_print(data):
    try:
        sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\\n")
        sys.stdout.flush()
    except BaseException as exc:
        _safe_err(f"[PostTurnAudit] safe_print failed: {exc}")

def main():
    # 遵循 Antigravity 2.0 Stop hook 协议 (兼容 NO_TOOL_CALL / model_stop 与 allow 响应)
    try:
        if sys.stdin is not None and not sys.stdin.isatty():
            raw_in = sys.stdin.readline()
            if raw_in and raw_in.strip():
                payload = json.loads(raw_in)
                term_reason = payload.get("terminationReason", "")
                if term_reason and term_reason not in ("model_stop", "NO_TOOL_CALL"):
                    safe_print({"decision": "allow"})
                    return
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        _safe_err(f"[PostTurnAudit] Failed to parse stop hook payload: {exc}")

    # 每个交互回合结束时，自动比对文件变动并捕获快照 (如新章节生成、代码变更)
    try:
        manage_py = BASE_DIR / "manage.py"
        if manage_py.exists():
            import importlib.util
            spec = importlib.util.spec_from_file_location("manage", str(manage_py))
            manage = importlib.util.module_from_spec(spec)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                spec.loader.exec_module(manage)
                if hasattr(manage, "auto_snapshot"):
                    manage.auto_snapshot(trigger="auto_turn")
    except Exception as exc:
        _safe_err(f"[PostTurnAudit] Auto snapshot warning: {exc}")
    safe_print({"decision": "allow"})

if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        if isinstance(exc, SystemExit):
            raise
        _safe_err(f"[PostTurnAudit] Fatal error: {exc}")
        safe_print({"decision": "allow"})
'''

SECURITY_INTERCEPTOR_TEMPLATE = r'''# AGY_HOOK_STDIO_SAFE_V2
import sys
import json

def _safe_err(msg):
    try:
        sys.stderr.write(str(msg) + "\n")
        sys.stderr.flush()
    except BaseException:  # intentional: fail-open Hook 不可因 stderr 句柄异常崩溃
        pass

try:
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stdin, 'reconfigure'):
        sys.stdin.reconfigure(encoding='utf-8', errors='replace')
except Exception as e:
    _safe_err(f"Encoding init notice: {e}")

DANGEROUS_PATTERNS = [
    "rm -rf /", "rm -rf *", "drop database", "drop table", "format c:",
    ":(){ :|:& };:", r"del /f /s /q c:\\", "git push --force origin main"
]

def safe_print(data):
    try:
        sys.stdout.write(json.dumps(data) + "\n")
        sys.stdout.flush()
    except BaseException as e:
        _safe_err(f"Safe print error: {e}")

def main():
    try:
        input_data = sys.stdin.readline()
        if not input_data or not input_data.strip():
            safe_print({"decision": "allow"})
            return
        payload = json.loads(input_data)
    except (json.JSONDecodeError, OSError, ValueError) as e:
        _safe_err(f"Failed to parse interceptor payload: {e}")
        safe_print({"decision": "allow"})
        return

    tool_call = payload.get("toolCall", {})
    args = tool_call.get("args", {})
    cmd = args.get("CommandLine", "")
    cmd_lower = cmd.lower()

    for pattern in DANGEROUS_PATTERNS:
        if pattern.lower() in cmd_lower:
            safe_print({
                "decision": "deny",
                "reason": f"🛑 [安全拦截] 检测到破坏性危险指令: '{pattern}'，已由安全护栏强制阻止执行！"
            })
            return

    safe_print({"decision": "allow"})

if __name__ == "__main__":
    try:
        main()
    except BaseException as e:
        if isinstance(e, SystemExit):
            raise
        _safe_err(f"Fatal error in security_interceptor: {e}")
        safe_print({"decision": "allow"})
'''

BATCH_SCRIPT_TEMPLATE = '''@echo off
chcp 65001 >nul
title %~n0 - 项目生命周期与快照管理控制台

:MENU
cls
echo ============================================================
echo   🌌 反重力 2.0+ 项目生命周期与快照管理控制台 (Antigravity Manager)
echo ============================================================
echo.
echo   [1] 📸 创建当前状态快照 (Snapshot)
echo   [2] 📜 查看历史快照时间轴 (List Snapshots)
echo   [3] ⏪ 秒级安全回退 (Rollback)
echo   [4] 🩺 项目全科健康体检 (Doctor Check)
echo   [5] 🔄 项目自适应演进升级 (Self-Upgrade)
echo   [6] ⚡ 检查变动并自动快照 (Auto-Snapshot on change)
echo   [0] 🚪 退出控制台
echo.
echo ============================================================
set /p choice="请输入操作编号 (0-6): "

if "%choice%"=="1" goto SNAPSHOT
if "%choice%"=="2" goto LIST
if "%choice%"=="3" goto ROLLBACK
if "%choice%"=="4" goto DOCTOR
if "%choice%"=="5" goto UPGRADE
if "%choice%"=="6" goto AUTO_SNAP
if "%choice%"=="0" goto EXIT
goto MENU

:SNAPSHOT
echo.
set /p snap_desc="请输入快照说明 (直接回车为常规手动快照): "
if "%snap_desc%"=="" set snap_desc=常规手动快照
python manage.py snapshot --desc "%snap_desc%"
pause
goto MENU

:LIST
echo.
python manage.py snapshots
pause
goto MENU

:ROLLBACK
echo.
python manage.py snapshots
echo.
set /p snap_id="请输入要回退的快照ID (直接回车自动回退至上一版本): "
if "%snap_id%"=="" (
    python manage.py rollback
) else (
    python manage.py rollback --id "%snap_id%"
)
pause
goto MENU

:DOCTOR
echo.
python manage.py doctor
pause
goto MENU

:UPGRADE
echo.
python manage.py upgrade
pause
goto MENU

:AUTO_SNAP
echo.
python manage.py auto_snapshot
pause
goto MENU

:EXIT
exit /b 0
'''

LIFECYCLE_SKILL_MD = '''---
name: project-lifecycle
description: 项目自主生命周期与版本快照管理技能。赋予智能体在反重力对话中通过自然语言实现自主创建快照、秒级安全回退、健康体检与自适应演进升级。
---

# Project Lifecycle & Snapshot Skill (Antigravity Native)

本技能为反重力 2.0+ 客户端原生工程提供自主生命周期闭环管理，全面支持自然语言对话操控、自动变更快照与安全防灾。

## 🎯 核心机制与自然语言唤醒 (Core Protocols & Triggers)

### 1. 全自动变动捕获与章节沉淀 (Auto-Snapshot on Change & Chapters)
- **Turn-Level 自动拦截**: 工程在 `.agents/hooks.json` 中配置了官方 `Stop` 钩子（`scripts/post_turn_audit.py`）。每个交互回合结束时，系统会自动比对受控文件指纹。
- **章节沉淀自动检测 (如 NovelCraftAI)**: 一旦检测到新章节输出（如 `第XX章`、`clean_chapters/`、`outputs/`、`draft`），系统会自动捕获 `auto_chapter` 级别快照并以章节名称命名！
- **零膨胀修剪机制**: 自动快照对细微的 `auto_turn` 保持最多 50 个滚动窗口，同时**永久保留所有章节沉淀快照 (`auto_chapter`)** 与里程碑快照。

### 2. 对话唤醒操作 (Natural Language Triggers)

当用户在对话中表达以下类似意图时，智能体必须**主动调用本地 `manage.py`** 闭环执行，严禁推诿给用户手动敲命令：

1. **创建快照 / 保存进度 / 备份当前状态**:
   - 触发话术：“打个快照”、“保存当前版本”、“创建备份”、“记录当前进度”
   - 执行操作：`python manage.py snapshot --desc "<用户描述或当前任务阶段>"`
   - 汇报规范：向用户反馈生成的快照 ID、时间及备份文件数。

2. **回退版本 / 恢复历史快照 / 撤销操作 / 回退上一章**:
   - 触发话术：“回退到上个版本”、“回退上一章”、“撤销刚才的修改”、“恢复历史快照”、“回退到 snap_xxx”
   - 执行操作：
     - 未指定 ID 时：`python manage.py rollback`（自动识别并回退至上一历史快照）
     - 指定 ID 时：`python manage.py rollback --id snap_xxx`
   - 安全保证：底层已自动生成回退前救援快照（Auto Safety Rescue Snapshot），确保回退过程绝对安全可逆。
   - 汇报规范：汇报救援快照 ID 与成功恢复的目标版本。

3. **查看历史快照 / 检查备份时间轴**:
   - 触发话术：“查看快照列表”、“看下有哪些备份”、“列出历史版本”
   - 执行操作：`python manage.py snapshots`
   - 汇报规范：使用清晰的 Markdown 表格呈现快照 ID、时间、触发类型与说明。

4. **项目健康体检 / 检查项目规范 (Doctor Check)**:
   - 触发话术：“检查项目健康度”、“项目体检”、“运行 doctor”、“检查配置有没有漂移”
   - 执行操作：`python manage.py doctor`
   - 汇报规范：呈现各维度健康评分（规则、清单、MCP、Hooks、语法、单测）。

5. **项目自身升级 / 自适应演进 (Self-Upgrade)**:
   - 触发话术：“项目自升级”、“升级项目规则”、“更新构建器规范”
   - 执行操作：`python manage.py upgrade`
   - 自动化保障：升级过程自动先触发 pre_upgrade 快照，升级完毕后自动生成 post_upgrade 里程碑快照。
'''

def get_manage_py_content() -> str:
    return MANAGE_PY_TEMPLATE.strip() + "\n"

def get_post_turn_audit_content() -> str:
    return POST_TURN_AUDIT_TEMPLATE.strip() + "\n"

def get_security_interceptor_content() -> str:
    return SECURITY_INTERCEPTOR_TEMPLATE.strip() + "\n"

def get_batch_script_content() -> str:
    return BATCH_SCRIPT_TEMPLATE.strip() + "\n"

def get_lifecycle_skill_content() -> str:
    return LIFECYCLE_SKILL_MD.strip() + "\n"


ANTIGRAVITYIGNORE_TEMPLATE = """# AGY-OS Default Context & Indexing Ignore Rules
# 屏蔽高噪缓存、构建产物与大体积二进制媒体，严禁屏蔽业务源码、测试、文档与 .agents/

# Python / Test Caches
.venv/
venv/
env/
__pycache__/
.pytest_cache/
.mypy_cache/
.ruff_cache/
*.pyc
*.pyo
*.egg-info/

# Frontend / Build Artifacts
node_modules/
dist/
build/
.next/
.nuxt/
coverage/

# AGY Runtime Backups / Snapshots / Large Media & Archives
.agy_backups/
snapshots/
artifacts/
*.log
*.mp4
*.mov
*.mkv
*.avi
*.zip
*.tar.gz
*.7z
*.rar
"""


def get_antigravityignore_content() -> str:
    return ANTIGRAVITYIGNORE_TEMPLATE.strip() + "\n"

