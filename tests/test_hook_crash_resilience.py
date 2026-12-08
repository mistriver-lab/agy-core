"""Hook 防崩溃加固、垫片隔离与非 Shell 先验活体门禁测试套件。"""
from __future__ import annotations

import ast
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


pytestmark = pytest.mark.slow
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agy_builder.global_hook_engine import (
    _extract_hook_commands,
    deploy_hook_shim,
    handle_pre_tool_use,
    install_global_hooks,
    validate_hooks_config_live,
)

REPO_SHIM_PATH = ROOT / "agy_builder" / "agy_hook_shim.py"
SHIM_PATH = Path.home() / ".gemini" / "config" / "hooks" / "agy_hook_shim.py"
HOOKS_JSON_PATH = Path.home() / ".gemini" / "config" / "hooks.json"


def _assert_commands_valid_and_live(cfg_data: dict, require_shim: bool = True) -> None:
    """校验 hooks 配置中的所有命令不含引号与反斜杠，且经 shell=False 试跑全部退出 0。"""
    commands = _extract_hook_commands(cfg_data)
    assert commands, "hooks 配置未提取到任何 command"
    probe_cwd = Path.home() / ".gemini" / "config"
    cwd_str = str(probe_cwd) if probe_cwd.exists() else str(ROOT)

    for event_name, cmd in commands:
        assert isinstance(cmd, str) and cmd.strip(), f"空 command [{event_name}]"
        assert '"' not in cmd and "'" not in cmd, f"command 严禁包含引号 [{event_name}]: {cmd}"
        assert "\\" not in cmd, f"command 严禁包含反斜杠 [{event_name}]: {cmd}"
        if require_shim:
            assert "agy_hook_shim.py" in cmd, f"command 未指向 agy_hook_shim.py [{event_name}]: {cmd}"

        res = subprocess.run(
            cmd.split(),
            input="{}",
            cwd=cwd_str,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        assert res.returncode == 0, (
            f"非 shell 试跑失败 [{event_name}] cmd={cmd!r} exit={res.returncode}: {res.stderr}"
        )
        if event_name in ("PreToolUse", "Stop"):
            data = json.loads(res.stdout.strip())
            assert data.get("decision") == "allow", f"PreToolUse/Stop 返回非 allow: {res.stdout!r}"
        elif event_name == "PostInvocation":
            data = json.loads(res.stdout.strip())
            assert isinstance(data.get("injectSteps"), list), f"PostInvocation 缺少 injectSteps 列表: {res.stdout!r}"


def test_all_agy_builder_py_compile():
    """所有 agy_builder/*.py 都能通过 py_compile 编译。"""
    py_files = sorted((ROOT / "agy_builder").glob("*.py"))
    assert py_files, "未找到 agy_builder/*.py"
    with tempfile.TemporaryDirectory() as tmp:
        for f in py_files:
            py_compile.compile(str(f), cfile=os.path.join(tmp, f.name + "c"), doraise=True)


def test_global_hook_engine_imports_in_subprocess():
    """global_hook_engine 在独立子进程中可正常导入。"""
    res = subprocess.run(
        [sys.executable, "-c", "import agy_builder.global_hook_engine"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, f"导入失败: {res.stderr}"


def test_shim_exists_and_uses_stdlib_only():
    """仓库垫片与部署垫片均存在，且仅导入 Python 标准库。"""
    assert REPO_SHIM_PATH.is_file(), f"仓库垫片不存在: {REPO_SHIM_PATH}"
    if SHIM_PATH.is_file():
        assert SHIM_PATH.read_text(encoding="utf-8") == REPO_SHIM_PATH.read_text(encoding="utf-8")

    tree = ast.parse(REPO_SHIM_PATH.read_text(encoding="utf-8"))
    stdlib_names = getattr(sys, "stdlib_module_names", set())
    if stdlib_names:
        allowed = set(stdlib_names) | {"__future__"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in allowed, f"垫片禁止导入非标准库模块: {top}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top == "agy_builder":
                    continue
                assert top in allowed, f"垫片禁止导入非标准库模块: {top}"


def test_shim_fail_open_on_broken_release():
    """当 current.txt 指向损坏的发布目录时，垫片仍剥离开发树并 fail-open 放行与落盘日志。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_home = Path(tmp)
        tmp_shim = tmp_home / ".gemini" / "antigravity" / "runtime" / "agy_hook_shim.py"
        tmp_shim.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_SHIM_PATH, tmp_shim)
        releases_dir = tmp_home / ".gemini" / "antigravity" / "runtime" / "releases"
        bad_rel = releases_dir / "bad_v1"
        pkg_dir = bad_rel / "agy_builder"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
        (pkg_dir / "global_hook_engine.py").write_text(
            "raise NameError('simulated crash')\n", encoding="utf-8"
        )
        (releases_dir / "current.txt").write_text("bad_v1", encoding="utf-8")

        env = os.environ.copy()
        env["USERPROFILE"] = str(tmp_home)
        env["HOME"] = str(tmp_home)
        # 故意注入开发工作区到 PYTHONPATH，验证垫片确实会剥离开发树而非回落读开发树
        env["PYTHONPATH"] = str(ROOT)

        res_pre = subprocess.run(
            [sys.executable, str(tmp_shim), "pre-tool-use"],
            input=json.dumps({"toolCall": {"name": "run_command", "args": {}}}),
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        assert res_pre.returncode == 0, f"PreToolUse exit={res_pre.returncode}, stderr={res_pre.stderr}"
        data = json.loads(res_pre.stdout.strip())
        assert data.get("decision") == "allow", f"PreToolUse 输出非 allow: {res_pre.stdout!r}"

        res_sess = subprocess.run(
            [sys.executable, str(tmp_shim), "session-start"],
            input="{}",
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        assert res_sess.returncode == 0, f"SessionStart exit={res_sess.returncode}"
        assert res_sess.stdout.strip() == "", f"SessionStart Fail-Open 应输出空: {res_sess.stdout!r}"

        res_post = subprocess.run(
            [sys.executable, str(REPO_SHIM_PATH), "post-invocation"],
            input="{}",
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        assert res_post.returncode == 0, f"PostInvocation exit={res_post.returncode}"
        assert json.loads(res_post.stdout.strip()) == {
            "injectSteps": [],
            "terminationBehavior": "",
        }, f"PostInvocation Fail-Open 输出异常: {res_post.stdout!r}"

        log_file = tmp_home / ".gemini" / "antigravity" / "logs" / "hook_failures.log"
        assert log_file.is_file(), "未写入 hook_failures.log"
        assert "simulated crash" in log_file.read_text(encoding="utf-8")


def test_hooks_json_commands_no_quotes_and_non_shell_executable():
    """生成的临时配置与已部署 hooks.json 均不得含引号/反斜杠，且必须经 shell=False 试跑退出 0。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_hooks = Path(tmp) / "hooks.json"
        tmp_shim = Path(tmp) / "agy_hook_shim.py"
        install_global_hooks(target_file=tmp_hooks, shim_path=tmp_shim)
        tmp_cfg = json.loads(tmp_hooks.read_text(encoding="utf-8"))
        _assert_commands_valid_and_live(tmp_cfg, require_shim=True)

    if os.environ.get("AGY_HOOK_RELEASE_RUNNING") != "1" and HOOKS_JSON_PATH.is_file():
        live_cfg = json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))
        _assert_commands_valid_and_live(live_cfg, require_shim=True)


def test_validate_hooks_config_live_rejects_quoted_path():
    """先验活体门禁必须拒绝任何带引号或反斜杠的 Hook command。"""
    bad_cfg_quotes = {
        "agy-global-circuit-breaker": {
            "enabled": True,
            "PreToolUse": [
                {
                    "matcher": "run_command",
                    "hooks": [
                        {
                            "type": "command",
                            "command": 'python "C:\\Users\\alice\\.gemini\\config\\hooks\\agy_hook_shim.py" pre-tool-use',
                            "timeout": 5,
                        }
                    ],
                }
            ],
        }
    }
    with pytest.raises(ValueError, match="引号"):
        validate_hooks_config_live(bad_cfg_quotes)

    bad_cfg_backslash = {
        "agy-global-circuit-breaker": {
            "enabled": True,
            "PreToolUse": [
                {
                    "matcher": "run_command",
                    "hooks": [
                        {
                            "type": "command",
                            "command": r"python C:\Users\alice\.gemini\config\hooks\agy_hook_shim.py pre-tool-use",
                            "timeout": 5,
                        }
                    ],
                }
            ],
        }
    }
    with pytest.raises(ValueError, match="反斜杠"):
        validate_hooks_config_live(bad_cfg_backslash)


def test_hook_release_rejects_broken_file():
    """有语法错误文件时 gatekeeper hook-release 必须拒绝发布。"""
    import uuid

    bad_file = ROOT / "agy_builder" / f"_temp_broken_syntax_test_{os.getpid()}_{uuid.uuid4().hex[:8]}.py"
    try:
        bad_file.write_text("def broken(:\n    pass\n", encoding="utf-8")
        res = subprocess.run(
            [sys.executable, "-m", "agy_builder.gatekeeper", "hook-release"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert res.returncode != 0, "存在语法错误文件时 hook-release 竟然成功了"
    finally:
        if bad_file.exists():
            bad_file.unlink()


def test_deploy_hook_shim_rejects_broken_source_without_overwriting_target():
    """损坏的垫片源码（语法错误或非 allow 试跑结果）绝不得覆盖已有目标垫片。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        target_shim = tmp_dir / "live_shim.py"
        original_content = "# healthy shim baseline\n"
        target_shim.write_text(original_content, encoding="utf-8")

        syntax_bad = tmp_dir / "bad_syntax_shim.py"
        syntax_bad.write_text("def broken(:\n    pass\n", encoding="utf-8")
        with pytest.raises(py_compile.PyCompileError):
            deploy_hook_shim(target_shim=target_shim, src_shim=syntax_bad)
        assert target_shim.read_text(encoding="utf-8") == original_content

        runtime_bad = tmp_dir / "bad_runtime_shim.py"
        runtime_bad.write_text('print(\'{"decision": "deny"}\')\n', encoding="utf-8")
        with pytest.raises(RuntimeError):
            deploy_hook_shim(target_shim=target_shim, src_shim=runtime_bad)
        assert target_shim.read_text(encoding="utf-8") == original_content


def test_pre_tool_use_blocks_direct_edit_of_live_hook_runtime():
    """主线程与子代理均严禁直接 edit_file/write_file 修改线上 hooks.json 与全局垫片，但允许改仓库源码。"""
    live_hooks = Path.home() / ".gemini" / "config" / "hooks.json"
    live_shim = Path.home() / ".gemini" / "config" / "hooks" / "agy_hook_shim.py"

    orig_sub = os.environ.get("AGY_SUBAGENT_ACTIVE")
    try:
        for sub_flag in (None, "1"):
            if sub_flag is None:
                os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
            else:
                os.environ["AGY_SUBAGENT_ACTIVE"] = sub_flag

            for tool_name in ("edit_file", "write_file"):
                for target in (str(live_hooks), str(live_shim), "~/.gemini/config/hooks.json"):
                    res = handle_pre_tool_use(
                        {"toolCall": {"name": tool_name, "args": {"Path": target}}}
                    )
                    assert res.get("decision") == "deny", f"未拦截直改护栏: {tool_name} -> {target}"
                    assert "护栏自改物理阻断" in res.get("reason", "")

        os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
        repo_edit = handle_pre_tool_use(
            {"toolCall": {"name": "edit_file", "args": {"Path": str(REPO_SHIM_PATH)}}}
        )
        assert repo_edit.get("decision") == "allow"
    finally:
        if orig_sub is None:
            os.environ.pop("AGY_SUBAGENT_ACTIVE", None)
        else:
            os.environ["AGY_SUBAGENT_ACTIVE"] = orig_sub


def test_pre_tool_use_latency_budget():
    """PreToolUse 内存评估 < 50ms 且经垫片子进程端到端试跑 < 1000ms。"""
    import time

    payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": "git status"}}}
    t0 = time.perf_counter()
    res = handle_pre_tool_use(payload)
    in_mem_ms = (time.perf_counter() - t0) * 1000
    assert res.get("decision") == "allow"
    assert in_mem_ms < 50.0, f"PreToolUse 内存调用超时: {in_mem_ms:.2f}ms"

    if SHIM_PATH.is_file():
        probe_payload = json.dumps(payload)
        # 预热一次消除文件系统冷缓存抖动
        _ = subprocess.run(
            [sys.executable, str(SHIM_PATH), "pre-tool-use"],
            input=probe_payload,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        t1 = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, str(SHIM_PATH), "pre-tool-use"],
            input=probe_payload,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        e2e_ms = (time.perf_counter() - t1) * 1000
        assert proc.returncode == 0
        assert e2e_ms < 1000.0, f"垫片端到端 PreToolUse 超时: {e2e_ms:.2f}ms"


def test_shim_fail_open_when_log_failure_raises_permission_error(monkeypatch):
    """当 _log_failure 抛出 PermissionError 时，垫片仍须输出 {"decision": "allow"} 并 exit 0。"""
    import io
    import agy_builder.agy_hook_shim as shim

    monkeypatch.setattr(shim, "_resolve_home", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(shim, "_log_failure", lambda *_a, **_kw: (_ for _ in ()).throw(PermissionError("locked")))
    monkeypatch.setattr(sys, "argv", ["agy_hook_shim.py", "pre-tool-use"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"toolCall": {"name": "run_command", "args": {}}})))
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)

    exit_code = None
    try:
        shim.main()
    except SystemExit as exc:
        exit_code = exc.code
    assert exit_code == 0
    assert json.loads(buf.getvalue().strip()) == {"decision": "allow"}
