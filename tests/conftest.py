"""
Pytest 全局配置与沙箱隔离门禁 (SPEC-14 / SPEC-15 / AGY-OS §2)
确保任何测试用例在执行期间，涉及飞地总线读写时自动重定向至临时沙箱目录，
杜绝测试用例污染 ~/.gemini/antigravity/bus/ 真实物理目录。
"""
import os
import shutil
import stat
import pytest
from pathlib import Path

_orig_rmtree = shutil.rmtree


def _force_test_rmtree(path, ignore_errors=False, onerror=None, **kwargs):
    def _handle_readonly(func, p, exc_info):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
            func(p)
        except OSError:
            if not ignore_errors and onerror is not None:
                onerror(func, p, exc_info)

    if ignore_errors and onerror is None:
        if os.path.exists(path):
            _orig_rmtree(path, ignore_errors=False, onerror=_handle_readonly, **kwargs)
    else:
        _orig_rmtree(path, ignore_errors=ignore_errors, onerror=onerror or _handle_readonly, **kwargs)


shutil.rmtree = _force_test_rmtree

@pytest.fixture(autouse=True)
def isolate_test_bus_environment(request, tmp_path, monkeypatch):
    """
    全局自动生效的飞地总线强制隔离 fixture：
    为每个测试用例强制分配独立的临时总线沙箱，防止宿主机环境或前序测试污染真实 ~/.gemini/antigravity/bus/。
    仅当用例显式标注 @pytest.mark.real_bus 时放行。
    """
    if request.node.get_closest_marker("real_bus") is None:
        temp_bus = tmp_path / "sandbox_enclave_bus"
        temp_bus.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("AGY_BUS_DIR", str(temp_bus))
    yield
