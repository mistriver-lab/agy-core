import ast
import io
import runpy
import sys
from pathlib import Path

import pytest

from agy_builder.embedded_manager import (
    get_post_turn_audit_content,
    get_security_interceptor_content,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class BrokenStream:
    """模拟 Windows Hook 宿主传入的失效 stdout/stderr 句柄 (Errno 22 Invalid argument)"""

    encoding = "utf-8"

    def write(self, *args, **kwargs):
        raise OSError(22, "Invalid argument")

    def flush(self):
        raise OSError(22, "Invalid argument")

    def reconfigure(self, *args, **kwargs):
        raise OSError(22, "Invalid argument")

    def isatty(self):
        return False


def run_hook(monkeypatch, script_path: Path, stdin_text: str) -> None:
    monkeypatch.setattr(sys, "stdout", BrokenStream())
    monkeypatch.setattr(sys, "stderr", BrokenStream())
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_text))
    try:
        runpy.run_path(str(script_path), run_name="__main__")
    except SystemExit as exc:
        assert exc.code in (0, None), f"Hook exited with non-zero code: {exc.code}"


def test_post_turn_audit_template_survives_broken_stdio_and_runs_snapshot(tmp_path, monkeypatch):
    script = tmp_path / ".agents" / "scripts" / "post_turn_audit.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(get_post_turn_audit_content(), encoding="utf-8")

    marker = tmp_path / "snapshot_ran.txt"
    manage_py = tmp_path / "manage.py"
    manage_py.write_text(
        f"""
from pathlib import Path
def auto_snapshot(trigger=None):
    Path({str(marker)!r}).write_text(f"ran:{{trigger}}", encoding="utf-8")
    print("✅ 安全快照创建成功: snap_test")
""".lstrip(),
        encoding="utf-8",
    )

    run_hook(monkeypatch, script, '{"terminationReason":"NO_TOOL_CALL"}\n')
    assert marker.exists(), "post_turn_audit 应顶住失效 stdio 并完成 auto_snapshot"
    assert "auto_turn" in marker.read_text(encoding="utf-8")


def test_post_turn_audit_template_survives_broken_stdio_when_snapshot_raises(tmp_path, monkeypatch):
    script = tmp_path / ".agents" / "scripts" / "post_turn_audit.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(get_post_turn_audit_content(), encoding="utf-8")

    manage_py = tmp_path / "manage.py"
    manage_py.write_text(
        """
def auto_snapshot(trigger=None):
    raise RuntimeError("boom inside auto_snapshot")
""".lstrip(),
        encoding="utf-8",
    )

    run_hook(monkeypatch, script, '{"terminationReason":"NO_TOOL_CALL"}\n')


@pytest.mark.parametrize(
    "stdin_text",
    [
        '{"toolCall":{"args":{"CommandLine":"dir"}}}\n',
        "",
    ],
)
def test_security_interceptor_template_survives_broken_stdio(tmp_path, monkeypatch, stdin_text):
    script = tmp_path / ".agents" / "scripts" / "security_interceptor.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(get_security_interceptor_content(), encoding="utf-8")

    run_hook(monkeypatch, script, stdin_text)


def test_mother_hook_scripts_survive_broken_stdio(monkeypatch):
    run_hook(monkeypatch, PROJECT_ROOT / "scripts" / "post_turn_audit.py", '{"terminationReason":"user_cancel"}\n')
    run_hook(
        monkeypatch,
        PROJECT_ROOT / "scripts" / "security_interceptor.py",
        '{"toolCall":{"name":"read_file","args":{"Path":"README.md"}}}\n',
    )
    run_hook(monkeypatch, PROJECT_ROOT / "scripts" / "security_interceptor.py", "")


def _is_unsafe_stdio_call(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Name) and func.id == "print":
        return True
    if (
        isinstance(func, ast.Attribute)
        and func.attr == "write"
        and isinstance(func.value, ast.Attribute)
        and isinstance(func.value.value, ast.Name)
        and func.value.value.id == "sys"
        and func.value.attr in ("stderr", "stdout")
    ):
        return True
    return False


def _has_try_except_base_pass(func_node: ast.FunctionDef) -> bool:
    for stmt in ast.walk(func_node):
        if isinstance(stmt, ast.Try):
            for handler in stmt.handlers:
                is_base = (
                    handler.type is None
                    or (isinstance(handler.type, ast.Name) and handler.type.id == "BaseException")
                )
                if is_base and len(handler.body) == 1 and isinstance(handler.body[0], ast.Pass):
                    return True
    return False


def _find_except_stdio_violations(source: str, label: str) -> list[str]:
    tree = ast.parse(source, filename=label)
    allow_funcs = {"_safe_err", "safe_print", "_safe_stderr"}
    violations: list[str] = []

    parent_map: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parent_map[child] = parent

    def _enclosing_func(node: ast.AST):
        cur = node
        while cur in parent_map:
            cur = parent_map[cur]
            if isinstance(cur, ast.FunctionDef):
                return cur
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call) and _is_unsafe_stdio_call(sub):
                    enc = _enclosing_func(sub)
                    if enc and enc.name in allow_funcs and _has_try_except_base_pass(enc):
                        continue
                    violations.append(f"{label}:{getattr(sub, 'lineno', '?')} unguarded stdio call in except")
    return violations


def test_static_ast_no_unguarded_stdio_in_except_handlers():
    targets: list[tuple[str, str]] = [
        ("POST_TURN_AUDIT_TEMPLATE", get_post_turn_audit_content()),
        ("SECURITY_INTERCEPTOR_TEMPLATE", get_security_interceptor_content()),
    ]
    rel_paths = [
        "scripts/post_turn_audit.py",
        "scripts/security_interceptor.py",
        ".agents/scripts/post_turn_audit.py",
        ".agents/scripts/security_interceptor.py",
        "agy_builder/global_hook_engine.py",
    ]
    for rel in rel_paths:
        p = PROJECT_ROOT / rel
        targets.append((rel, p.read_text(encoding="utf-8")))

    all_violations: list[str] = []
    for label, src in targets:
        all_violations.extend(_find_except_stdio_violations(src, label))

    assert not all_violations, "发现 except 块内未受保护的 stdio 调用:\n" + "\n".join(all_violations)
