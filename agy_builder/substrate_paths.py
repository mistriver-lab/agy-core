"""
Antigravity 2.0 Substrate Single Source of Physical Truth (底座物理单一真理源)
负责统一提供全局数据飞地 (bus)、会话轨迹 (brain)、共享电网 (mcp) 与桌面业务工程 (Desktop) 的规范物理路径，
彻底终结各子模块各凭直觉拼接路径导致的数据源脱节与盲猜假象。
"""
import os
import sys
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

class SubstratePaths:
    """反重力全局物理底座单一真理源"""

    def __init__(self, gemini_home: Optional[Path] = None, desktop_dir: Optional[Path] = None, bus_dir: Optional[Path] = None):
        self._custom_gemini_home = gemini_home is not None
        if gemini_home:
            self.gemini_home = Path(gemini_home).resolve()
        else:
            self.gemini_home = Path.home() / ".gemini"

        if desktop_dir:
            self.desktop_dir = Path(desktop_dir).resolve()
        else:
            self.desktop_dir = Path.home() / "Desktop"

        self._bus_dir = Path(bus_dir).resolve() if bus_dir else None

    @property
    def brain_dir(self) -> Path:
        """全局会话轨迹中枢目录"""
        return self.gemini_home / "antigravity" / "brain"

    @property
    def bus_dir(self) -> Path:
        """全局跨工程数据飞地总线目录 (优先响应 AGY_BUS_DIR 环境变量隔离)"""
        if self._bus_dir:
            return self._bus_dir
        if not self._custom_gemini_home:
            env_bus = os.environ.get("AGY_BUS_DIR")
            if env_bus:
                return Path(env_bus).resolve()
        return self.gemini_home / "antigravity" / "bus"

    @property
    def mcp_dir(self) -> Path:
        """全局共享 MCP 工具电网目录"""
        return self.gemini_home / "antigravity" / "mcp"

    @property
    def rules_dir(self) -> Path:
        """全局智能体行为规则目录"""
        return self.gemini_home / "config" / "rules"

    @property
    def skills_dir(self) -> Path:
        """全局内置基石技能目录"""
        return self.gemini_home / "antigravity" / "builtin" / "skills"

    @property
    def checkpoints_dir(self) -> Path:
        """全局增量断点与状态持久化目录"""
        return self.gemini_home / "antigravity" / "checkpoints"

    def resolve_app(self, app_name_or_path: str) -> Optional[Path]:
        """
        确定性解析业务应用物理路径：
        1. 若为已有路径，直接返回规范路径；
        2. 若为应用名称，在 desktop_dir 下精准检索；
        3. 若不存在，安全返回 None，严禁盲猜捏造。
        """
        p = Path(app_name_or_path)
        if p.is_absolute() and p.exists() and p.is_dir():
            return p.resolve()

        desktop_candidate = self.desktop_dir / app_name_or_path
        if desktop_candidate.exists() and desktop_candidate.is_dir():
            return desktop_candidate.resolve()

        if p.exists() and p.is_dir():
            return p.resolve()

        return None

    def find_app_transcripts(self, app_name_or_path: str, max_check_lines: int = 50) -> List[Path]:
        """
        在全局 brain 轨迹库中精准索引与指定工程相关联的会话日志文件
        """
        app_path = self.resolve_app(app_name_or_path)
        app_name = app_path.name if app_path else app_name_or_path
        app_path_str = str(app_path).lower().replace("\\", "/") if app_path else app_name_or_path.lower()

        found_transcripts = []
        if not self.brain_dir.exists():
            return found_transcripts

        try:
            for conv_dir in sorted(self.brain_dir.iterdir(), key=lambda d: d.stat().st_mtime, reverse=True):
                if not conv_dir.is_dir():
                    continue
                t_file = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
                if not t_file.exists():
                    t_file = conv_dir / ".system_generated" / "logs" / "transcript_full.jsonl"
                
                if t_file.exists():
                    is_related = False
                    try:
                        with open(t_file, "r", encoding="utf-8", errors="ignore") as tf:
                            for _ in range(max_check_lines):
                                line = tf.readline()
                                if not line:
                                    break
                                line_lower = line.lower().replace("\\", "/")
                                if app_name.lower() in line_lower or app_path_str in line_lower:
                                    is_related = True
                                    break
                    except OSError as e:
                        logger.debug("读取轨迹摘要失败 [%s]: %s", t_file, e)

                    if is_related:
                        found_transcripts.append(t_file)
        except OSError as e:
            logger.debug("扫描 brain 目录关联轨迹失败 [%s]: %s", self.brain_dir, e)

        return found_transcripts


def default_desktop_dir() -> Path:
    """获取当前用户的默认桌面目录（支持 AGY_DEFAULT_OUTPUT_DIR 与跨平台主目录）。"""
    env_dir = os.environ.get("AGY_DEFAULT_OUTPUT_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    env_home = os.environ.get("USERPROFILE") or os.environ.get("HOME")
    base_home = Path(env_home).expanduser() if env_home else Path.home()
    return (base_home / "Desktop").resolve()


def default_substrate_root() -> Path:
    """获取 AGY-OS 底座默认根目录（优先响应 AGY_OS_ROOT 环境变量）。"""
    env_root = os.environ.get("AGY_OS_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return (default_desktop_dir() / "AGY-OS").resolve()
