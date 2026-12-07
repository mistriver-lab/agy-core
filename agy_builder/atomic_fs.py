"""
Atomic File System Operations & Windows Concurrency Guard
提供高并发安全、原子性替换与防 WinError 32 文件排他占用的文件写入工具
"""
import os
import sys
import json
import time
import uuid
import logging
from pathlib import Path
from typing import Any, Union, Optional

logger = logging.getLogger("agy_builder.atomic_fs")


def atomic_write_text(
    filepath: Union[str, Path],
    content: str,
    encoding: str = "utf-8",
    max_retries: int = 5,
    retry_delay: float = 0.05
) -> Path:
    """
    原子写入文本文件：
    1. 先写入同目录下的隐藏随机临时文件；
    2. 执行 flush & fsync 确保落盘；
    3. 调用 os.replace 进行原子替换；
    4. 针对 Windows 进程并发占用 (WinError 32)，提供指数退避重试保护。
    """
    target = Path(filepath).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    temp_name = f".tmp_{target.name}_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    temp_path = target.parent / temp_name

    try:
        with open(temp_path, "w", encoding=encoding) as f:
            f.write(content)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError as e:
                logger.debug("底层设备不支持 fsync 落盘: %s", e)

        # 原子替换与重试保护
        for attempt in range(max_retries):
            try:
                os.replace(temp_path, target)
                return target
            except PermissionError as pe:
                if attempt == max_retries - 1:
                    logger.error("原子替换文件失败 (已耗尽重试次数) [%s]: %s", target, pe)
                    raise
                time.sleep(retry_delay * (2 ** attempt))
            except OSError as oe:
                if attempt == max_retries - 1:
                    raise
                time.sleep(retry_delay)

        return target
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError as e:
                logger.debug("清理临时文件失败 [%s]: %s", temp_path, e)


def atomic_write_json(
    filepath: Union[str, Path],
    data: Any,
    indent: int = 2,
    ensure_ascii: bool = False,
    encoding: str = "utf-8",
    max_retries: int = 5
) -> Path:
    """原子写入 JSON 文件"""
    serialized = json.dumps(data, indent=indent, ensure_ascii=ensure_ascii)
    return atomic_write_text(
        filepath=filepath,
        content=serialized,
        encoding=encoding,
        max_retries=max_retries
    )


def safe_read_text(
    filepath: Union[str, Path],
    encoding: str = "utf-8",
    max_retries: int = 5,
    retry_delay: float = 0.05
) -> str:
    """带重试保护的安全文本读取，防范并发写入微秒级争用"""
    target = Path(filepath).resolve()
    for attempt in range(max_retries):
        try:
            return target.read_text(encoding=encoding)
        except PermissionError:
            if attempt == max_retries - 1:
                raise
            time.sleep(retry_delay * (2 ** attempt))
        except OSError:
            if attempt == max_retries - 1:
                raise
            time.sleep(retry_delay)
    return ""


def safe_read_json(filepath: Union[str, Path], max_retries: int = 5) -> Any:
    """带重试保护的安全 JSON 读取"""
    content = safe_read_text(filepath, max_retries=max_retries)
    return json.loads(content)
