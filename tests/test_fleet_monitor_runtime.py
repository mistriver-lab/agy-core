"""
tests/test_fleet_monitor_runtime.py
Sidecar 运行时真实冒烟测试 (T5: R5 根治)
- 启动 node index.mjs，监听随机空闲端口
- 轮询等待就绪 (最多 10 秒)
- 对 5 个核心接口逐个 GET 请求:
  1. /api/status
  2. /api/fleet/summary
  3. /api/session/health
  4. /api/bus/status
  5. /api/quota/overview
- 断言返回 200 且响应可解析为有效 JSON
- 在 finally 确保杀死子进程，杜绝孤儿进程泄漏
- 若环境无 node 可用，优雅 pytest.skip
"""
import os
import json
import time
import socket
import shutil
import urllib.request
import urllib.error
import subprocess
import pytest
from pathlib import Path


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def node_executable():
    node_path = shutil.which("node")
    if not node_path:
        pytest.skip("Node.js 未安装或不在 PATH 中，跳过 Sidecar 运行时真实冒烟测试")
    return node_path


def test_fleet_monitor_runtime_endpoints(node_executable):
    sidecar_dir = Path(os.path.expanduser("~/.gemini/config/sidecars/agy-fleet-monitor"))
    index_path = sidecar_dir / "index.mjs"
    assert index_path.exists(), f"Sidecar 入口文件不存在: {index_path}"

    port = get_free_port()
    env = os.environ.copy()
    env["PORT"] = str(port)
    env["ANTIGRAVITY_SIDECAR_WEB_PORT"] = str(port)
    # 确保 ESM 模块解析定位到 sidecar_sdk
    node_modules_dir = str(Path(os.path.expanduser("~/.gemini/config/node_modules")))
    if "NODE_PATH" in env:
        env["NODE_PATH"] = f"{node_modules_dir}{os.pathsep}{env['NODE_PATH']}"
    else:
        env["NODE_PATH"] = node_modules_dir

    proc = subprocess.Popen(
        [node_executable, str(index_path)],
        cwd=str(sidecar_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    base_url = f"http://127.0.0.1:{port}"
    ready = False
    start_time = time.time()

    try:
        # 最多轮询 10 秒等待服务启动
        while time.time() - start_time < 10.0:
            if proc.poll() is not None:
                stdout, stderr = proc.communicate(timeout=2)
                pytest.fail(f"Sidecar 进程异常提前退出 (code={proc.returncode}):\nstdout: {stdout}\nstderr: {stderr}")
            try:
                with urllib.request.urlopen(f"{base_url}/api/status", timeout=1.0) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.3)

        assert ready, f"Sidecar 10秒内未能就绪监听于 {base_url}"

        # 5 个核心 GET 接口逐个测试
        endpoints = [
            ("/api/status", ["status", "app", "version"]),
            ("/api/fleet/summary", ["totalApps", "healthyApps", "apps"]),
            ("/api/session/health", ["waterLevel", "totalSteps", "budgetRemaining"]),
            ("/api/bus/status", ["busPath", "status"]),
            ("/api/quota/overview", ["status", "accounts", "recommendation"]),
        ]

        for path, expected_keys in endpoints:
            url = f"{base_url}{path}"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                assert resp.status == 200, f"接口 {path} 返回非 200: {resp.status}"
                raw = resp.read().decode("utf-8")
                try:
                    payload = json.loads(raw)
                except Exception as e:
                    pytest.fail(f"接口 {path} 响应非合法 JSON: {e}\n原文: {raw}")
                for key in expected_keys:
                    assert key in payload, f"接口 {path} 缺少核心预期字段 '{key}'"

    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
        assert proc.poll() is not None, "Sidecar 进程未能正常终止"
