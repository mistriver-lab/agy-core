"""
Runtime Crash Sentry (运行时故障黑匣子与指纹聚合器)
借鉴 Sentry (⭐39.5k)、AgentOps (⭐3.2k) 与 Pydantic Logfire:
1. 毫秒级拦截未捕获异常 (sys.excepthook) 与显式异常捕获;
2. 异常类型与调用栈指纹哈希去重 (Error Fingerprinting);
3. SWE-agent 式超长堆栈首尾智能裁剪，拒绝冗余刷屏;
4. 飞地遥测原子落盘 (~/.gemini/antigravity/bus/telemetry/) 与 fast_json 透明加速。
"""
from __future__ import annotations

import os
import sys
import time
import hashlib
import logging
import traceback
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from agy_builder import fast_json
from agy_builder.substrate_paths import SubstratePaths

logger = logging.getLogger(__name__)

_paths = SubstratePaths()


def get_telemetry_dir() -> Path:
    """获取系统级飞地遥测目录"""
    t_dir = _paths.bus_dir / "telemetry"
    t_dir.mkdir(parents=True, exist_ok=True)
    return t_dir


def sanitize_traceback(tb_text: str, max_head: int = 15, max_tail: int = 15) -> str:
    """对超长堆栈进行智能裁剪"""
    if "Traceback (most recent call last):" not in tb_text and "Traceback:" not in tb_text:
        return tb_text

    lines = tb_text.splitlines()
    if len(lines) <= (max_head + max_tail):
        return tb_text
    omitted = len(lines) - (max_head + max_tail)
    truncated = (
        lines[:max_head]
        + [f"\n... [Sentry/SWE-agent 智能裁剪：已截断中间 {omitted} 行冗余堆栈] ...\n"]
        + lines[-max_tail:]
    )
    return "\n".join(truncated)


def compute_fingerprint(exc_type: Any, exc_value: Any, tb: Any) -> str:
    """
    计算异常调用栈指纹 (12 位 SHA256 哈希)
    基于: 异常类名 + 最内层发生错误的源文件名 + 行号
    """
    type_name = getattr(exc_type, "__name__", str(exc_type))
    tb_extract = traceback.extract_tb(tb) if tb else []
    if tb_extract:
        last_frame = tb_extract[-1]
        raw_key = f"{type_name}:{Path(last_frame.filename).name}:{last_frame.lineno}"
    else:
        raw_key = f"{type_name}:{str(exc_value)}"
    return hashlib.sha256(raw_key.encode("utf-8", errors="replace")).hexdigest()[:12]


class CrashTelemetrySentry:
    """运行时故障黑匣子中枢"""

    _original_excepthook = None
    _installed = False

    @classmethod
    def install_hook(cls, app_name: str = "app") -> None:
        """注册全局未捕获异常钩子 (sys.excepthook)"""
        if cls._installed:
            return

        cls._original_excepthook = sys.excepthook

        def custom_hook(exc_type, exc_value, tb):
            # 排除键盘中断 (Ctrl+C)
            if issubclass(exc_type, KeyboardInterrupt):
                if cls._original_excepthook:
                    cls._original_excepthook(exc_type, exc_value, tb)
                return

            try:
                cls.capture_exception(
                    exc_type=exc_type,
                    exc_value=exc_value,
                    tb=tb,
                    app_name=app_name,
                    is_uncaught=True
                )
            except Exception as e:
                logger.debug("黑匣子落盘异常: %s", e)

            # 调用原有钩子输出标准错误
            if cls._original_excepthook:
                cls._original_excepthook(exc_type, exc_value, tb)

        sys.excepthook = custom_hook
        cls._installed = True
        logger.debug("已安装 CrashTelemetrySentry 全局钩子 [应用: %s]", app_name)

    @classmethod
    def uninstall_hook(cls) -> None:
        """卸载全局钩子"""
        if cls._installed and cls._original_excepthook:
            sys.excepthook = cls._original_excepthook
            cls._installed = False
            cls._original_excepthook = None

    @classmethod
    def capture_exception(
        cls,
        exc_type: Any,
        exc_value: Any,
        tb: Any,
        app_name: str = "app",
        context: Optional[Dict[str, Any]] = None,
        is_uncaught: bool = False
    ) -> Path:
        """捕获异常并聚合落盘至飞地遥测中心"""
        telemetry_dir = get_telemetry_dir()
        fp = compute_fingerprint(exc_type, exc_value, tb)
        target_file = telemetry_dir / f"crash_{fp}.json"

        # 格式化堆栈
        raw_tb = "".join(traceback.format_exception(exc_type, exc_value, tb))
        clean_tb = sanitize_traceback(raw_tb)

        # 提取最后位置
        tb_extract = traceback.extract_tb(tb) if tb else []
        location = "unknown"
        if tb_extract:
            last_frame = tb_extract[-1]
            location = f"{Path(last_frame.filename).name}:{last_frame.lineno}"

        now_str = time.strftime("%Y-%m-%d %H:%M:%S")

        # 检查是否已有相同指纹
        occurrences = 1
        first_seen = now_str
        reopened = False
        reopened_count = 0
        last_reopened_at = None
        resolved_at = None
        resolution_note = None
        if target_file.exists():
            try:
                old_data = fast_json.loads(target_file.read_bytes())
                occurrences = old_data.get("occurrences", 1) + 1
                first_seen = old_data.get("first_seen", now_str)
                reopened = bool(old_data.get("reopened", False))
                reopened_count = int(old_data.get("reopened_count", 0) or 0)
                last_reopened_at = old_data.get("last_reopened_at")
                resolved_at = old_data.get("resolved_at")
                resolution_note = old_data.get("resolution_note")
                if old_data.get("resolved", False):
                    reopened = True
                    reopened_count += 1
                    last_reopened_at = now_str
            except Exception as e:
                logger.debug("读取旧崩溃指纹数据异常: %s", e)

        payload = {
            "fingerprint": fp,
            "app_name": app_name,
            "exc_type": getattr(exc_type, "__name__", str(exc_type)),
            "exc_message": str(exc_value),
            "location": location,
            "is_uncaught": is_uncaught,
            "occurrences": occurrences,
            "first_seen": first_seen,
            "last_seen": now_str,
            "traceback": clean_tb,
            "context": context or {},
            "resolved": False,
            "reopened": reopened,
            "reopened_count": reopened_count,
        }
        if last_reopened_at:
            payload["last_reopened_at"] = last_reopened_at
        if resolved_at:
            payload["resolved_at"] = resolved_at
        if resolution_note:
            payload["resolution_note"] = resolution_note

        cls._atomic_write_crash(target_file, payload, fp)
        return target_file

    @classmethod
    def _atomic_write_crash(cls, target_file: Path, payload: Dict[str, Any], fp: str) -> None:
        """原子写盘崩溃工件 JSON"""
        telemetry_dir = target_file.parent
        temp_file = telemetry_dir / f".tmp_{fp}_{int(time.time()*1000)}.json"
        try:
            raw_data = fast_json.dumps(payload)
            if isinstance(raw_data, str):
                raw_data = raw_data.encode("utf-8")
            temp_file.write_bytes(raw_data)
            os.replace(temp_file, target_file)
        except OSError as e:
            logger.debug("崩溃工件原子写入异常: %s", e)
            if temp_file.exists():
                try:
                    temp_file.unlink()
                except OSError as e_unlink:
                    logger.debug("删除临时崩溃工件异常: %s", e_unlink)

    @classmethod
    def resolve_crash(cls, fingerprint: str, note: str = "") -> Optional[Dict[str, Any]]:
        """将指定指纹（支持精确或唯一前缀）的崩溃标记为已解决，若之后再次捕获将自动触发复发标记。"""
        fp_clean = str(fingerprint or "").strip()
        if not fp_clean:
            return None

        telemetry_dir = get_telemetry_dir()
        target_file = telemetry_dir / f"crash_{fp_clean}.json"
        if not target_file.exists():
            matches = sorted(telemetry_dir.glob(f"crash_{fp_clean}*.json"))
            if len(matches) != 1:
                return None
            target_file = matches[0]

        try:
            data = fast_json.loads(target_file.read_bytes())
        except Exception as e:
            logger.debug("读取待解决崩溃工件 [%s] 异常: %s", target_file.name, e)
            return None

        if not isinstance(data, dict):
            return None

        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        data["resolved"] = True
        data["resolved_at"] = now_str
        data["resolution_note"] = (note or "").strip() or "已修复并验证"
        fp = str(data.get("fingerprint") or fp_clean)
        cls._atomic_write_crash(target_file, data, fp)
        return data

    @classmethod
    def list_crashes(
        cls,
        app_name: Optional[str] = None,
        unresolved_only: bool = True,
        telemetry_dir: Optional[Path] = None,
    ) -> List[Dict[str, Any]]:
        """获取全域或指定应用的所有崩溃指纹列表"""
        t_dir = Path(telemetry_dir).resolve() if telemetry_dir else get_telemetry_dir()
        if not t_dir.exists():
            return []
        crashes = []
        for f in t_dir.glob("crash_*.json"):
            try:
                data = fast_json.loads(f.read_bytes())
                if app_name and data.get("app_name") != app_name:
                    continue
                if unresolved_only and data.get("resolved", False):
                    continue
                crashes.append(data)
            except Exception as e:
                logger.debug("解析崩溃工件 [%s] 异常: %s", f.name, e)

        # 按最后发生时间倒序排
        crashes.sort(key=lambda x: x.get("last_seen", ""), reverse=True)
        return crashes

    @classmethod
    def clear_crashes(cls, fingerprint: Optional[str] = None) -> int:
        """清除指定指纹或全部已记录的崩溃工件"""
        telemetry_dir = get_telemetry_dir()
        cleared = 0
        if fingerprint:
            target = telemetry_dir / f"crash_{fingerprint}.json"
            if target.exists():
                target.unlink()
                cleared += 1
        else:
            for f in telemetry_dir.glob("crash_*.json"):
                try:
                    f.unlink()
                    cleared += 1
                except OSError as e:
                    logger.debug("删除崩溃工件 [%s] 异常: %s", f.name, e)
        return cleared
