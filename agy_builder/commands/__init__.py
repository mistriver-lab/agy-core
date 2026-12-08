"""AGY Gatekeeper modular CLI command registry."""
import importlib
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

COMMAND_MODULES = ("hooks", "lifecycle", "snapshots", "fleet", "opensource", "domain")


def load_command_modules() -> List[Any]:
    mods = []
    for name in COMMAND_MODULES:
        mods.append(importlib.import_module(f".{name}", __name__))
    try:
        from importlib.metadata import entry_points
        eps = entry_points(group="agy_core.plugins")
        for ep in eps:
            try:
                mods.append(ep.load())
            except Exception as exc:
                logger.debug("加载外部 CLI 插件失败 [%s]: %s", ep.name, exc)
    except Exception as exc:
        logger.debug("探测 entry_points 失败: %s", exc)
    return mods


def register_all(subparsers: Any) -> Dict[str, Any]:
    """注册所有子命令解析器并返回模块列表。"""
    mods = load_command_modules()
    for mod in mods:
        reg = getattr(mod, "register_subparsers", None)
        if callable(reg):
            reg(subparsers)
    return {"modules": mods}


def dispatch_action(action: Optional[str], args: Any, gk: Any, argv: Any = None, parser: Any = None, modules: Optional[List[Any]] = None) -> Optional[int]:
    """分发 CLI 子命令；若未命中任何模块则返回 None。"""
    if not action:
        return None
    mods = modules if modules is not None else load_command_modules()
    for mod in mods:
        fn = getattr(mod, "dispatch", None)
        if callable(fn):
            res = fn(action, args, gk, argv=argv, parser=parser)
            if res is not None:
                return res
    return None
