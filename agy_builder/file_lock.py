"""
AGY-OS 跨进程轻量文件锁基座 (纯 Python 标准库, Windows + POSIX 兼容).

设计目标:
1. 原子建锁: 基于 os.open(O_CREAT | O_EXCL | O_WRONLY) 创建锁文件，写入 pid/token/created_at；
2. 陈旧锁自愈: 锁文件超过 stale_seconds 或持有 PID 已退出时自动回收，防强杀残留死锁；
3. 双模互斥:
   - blocking=True: 带抖动退避等待，保护 read-modify-write 共享状态合并；
   - blocking=False: Single-Flight 非阻塞试锁，防重型 Hook/快照多实例叠罗汉；
4. Fail-Open 释放: 仅释放本实例持有的 token 锁文件，清理异常绝不外溢。
"""
from __future__ import annotations

import json
import os
import random
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Union

_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_ACCESS_DENIED = 5


def is_pid_alive(pid: int) -> bool:
    """判断指定 PID 进程是否仍在运行；不确定时安全返回 True 避免误删活锁。"""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True

    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL

            handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                err = ctypes.get_last_error()
                return err == _ERROR_ACCESS_DENIED
            try:
                exit_code = wintypes.DWORD()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return int(exit_code.value) == _STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # intentional: 探测系统 API 异常时保守视为存活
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


def _read_lock_meta(lock_path: Path) -> Optional[dict]:
    """轻量读取锁文件元数据；读失败或尚在落盘中返回 None。"""
    try:
        raw = lock_path.read_text(encoding="utf-8", errors="replace").strip()
        if not raw:
            return None
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _try_clear_stale_lock(lock_path: Path, stale_seconds: float) -> bool:
    """若锁已超时或持锁进程已死亡，尝试安全回收锁文件；成功清除返回 True。"""
    try:
        st = lock_path.stat()
    except OSError:
        return False

    now = time.time()
    age = max(0.0, now - st.st_mtime)
    stale = age > max(0.1, float(stale_seconds))

    meta = _read_lock_meta(lock_path)
    if not stale and meta is not None:
        pid = meta.get("pid")
        if isinstance(pid, int) and not is_pid_alive(pid):
            stale = True

    if not stale:
        return False

    try:
        # 二次核对 inode/mtime，缩小检测与删除之间的窗口
        st_again = lock_path.stat()
        if st_again.st_mtime_ns != st.st_mtime_ns:
            return False
        lock_path.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _try_create_lock(lock_path: Path, token: str) -> bool:
    """原子创建排他锁文件并写入持锁元数据。"""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        fd = os.open(str(lock_path), flags, 0o600)
    except FileExistsError:
        return False
    except OSError:
        return False

    try:
        payload = json.dumps(
            {
                "pid": os.getpid(),
                "token": token,
                "created_at": time.time(),
            },
            ensure_ascii=False,
        ).encode("utf-8")
        os.write(fd, payload)
    except OSError:  # intentional: lock metadata write is best-effort after atomic O_EXCL acquire
        pass
    finally:
        try:
            os.close(fd)
        except OSError:  # intentional: best-effort fd cleanup
            pass
    return True


def _release_lock(lock_path: Path, token: str) -> None:
    """仅当锁仍由本实例 token 持有时释放，防止误删超时后的新持锁者锁文件。"""
    try:
        if not lock_path.exists():
            return
        meta = _read_lock_meta(lock_path)
        if meta is not None and meta.get("token") not in (None, token):
            return
        lock_path.unlink(missing_ok=True)
    except OSError:  # intentional: Fail-Open 释放锁异常绝不外溢
        return


@contextmanager
def file_lock(
    lock_path: Union[Path, str],
    *,
    blocking: bool = True,
    timeout: float = 1.5,
    stale_seconds: float = 30.0,
    poll_interval: float = 0.02,
) -> Iterator[bool]:
    """
    跨进程文件锁上下文管理器。

    - blocking=True: 在 timeout 秒内轮询抢锁，yield True/False。
    - blocking=False: 仅非阻塞试抢一次（遇到死锁清理后补试一次），yield True/False。
    """
    path = Path(lock_path)
    token = uuid.uuid4().hex
    acquired = False

    try:
        if _try_create_lock(path, token):
            acquired = True
        elif _try_clear_stale_lock(path, stale_seconds) and _try_create_lock(path, token):
            acquired = True
        elif blocking and timeout > 0:
            deadline = time.monotonic() + float(timeout)
            base_sleep = max(0.005, float(poll_interval))
            while time.monotonic() < deadline:
                sleep_s = min(base_sleep * (0.5 + random.random()), max(0.001, deadline - time.monotonic()))
                time.sleep(sleep_s)
                if _try_create_lock(path, token):
                    acquired = True
                    break
                if _try_clear_stale_lock(path, stale_seconds) and _try_create_lock(path, token):
                    acquired = True
                    break

        yield acquired
    finally:
        if acquired:
            _release_lock(path, token)
