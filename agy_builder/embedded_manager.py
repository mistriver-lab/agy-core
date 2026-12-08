"""
Antigravity 2.0 Embedded Project Manager & Templates
为每个由构建器创建的工程提供独立的、零第三方依赖的本地管理控制台 (manage.py 与 项目管理.bat)
以及 Antigravity 2.0 官方 Stop Hook 自动变更检测与章节沉淀快照引擎。
"""
from importlib.resources import files
from pathlib import Path

_TEMPLATES_PKG = "agy_builder.templates"


def _read_template(filename: str) -> str:
    try:
        return files(_TEMPLATES_PKG).joinpath(filename).read_text(encoding="utf-8")
    except Exception:
        return (Path(__file__).resolve().parent / "templates" / filename).read_text(encoding="utf-8")


def get_manage_py_content() -> str:
    return _read_template("manage_template.py")


def get_post_turn_audit_content() -> str:
    return _read_template("post_turn_audit_template.py")


def get_security_interceptor_content() -> str:
    return _read_template("security_interceptor_template.py")


def get_batch_script_content() -> str:
    return _read_template("manage_console.bat")


def get_lifecycle_skill_content() -> str:
    return _read_template("lifecycle_skill.md")


def get_antigravityignore_content() -> str:
    return _read_template("antigravityignore.tmpl")


MANAGE_PY_TEMPLATE = get_manage_py_content()
POST_TURN_AUDIT_TEMPLATE = get_post_turn_audit_content()
SECURITY_INTERCEPTOR_TEMPLATE = get_security_interceptor_content()
BATCH_SCRIPT_TEMPLATE = get_batch_script_content()
LIFECYCLE_SKILL_MD = get_lifecycle_skill_content()
ANTIGRAVITYIGNORE_TEMPLATE = get_antigravityignore_content()
