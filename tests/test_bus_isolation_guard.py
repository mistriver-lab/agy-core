"""
验证测试：总线物理隔离与防污染守则 (SPEC-14 / SPEC-15 / AGY-OS §2)
确保在测试执行或设置环境变量时，数据飞地总线彻底隔离在临时测试目录中，
严禁向真实 ~/.gemini/antigravity/bus/ 抛洒任何测试工单或切片缓存。
"""
import os
import shutil
import tempfile
from pathlib import Path
import pytest

from agy_builder.substrate_paths import SubstratePaths
import agy

def test_substrate_paths_respects_agy_bus_dir_env(monkeypatch, tmp_path):
    """断言 1: SubstratePaths().bus_dir 必须优先响应 AGY_BUS_DIR 环境变量"""
    fake_bus = tmp_path / "fake_bus"
    fake_bus.mkdir()
    monkeypatch.setenv("AGY_BUS_DIR", str(fake_bus))
    
    paths = SubstratePaths()
    assert paths.bus_dir == fake_bus.resolve(), f"SubstratePaths.bus_dir 应指向 AGY_BUS_DIR, 当前为: {paths.bus_dir}"

def test_agy_module_bus_uses_isolated_dir_when_env_set(monkeypatch, tmp_path):
    """断言 2: agy.submit_gap 与 agy.bus 在设置环境变量后产物绝不落盘真实目录"""
    fake_bus = tmp_path / "sandbox_bus"
    fake_bus.mkdir()
    monkeypatch.setenv("AGY_BUS_DIR", str(fake_bus))
    
    app_dir = tmp_path / "test_app"
    app_dir.mkdir()
    
    real_bus_dir = Path.home() / ".gemini" / "antigravity" / "bus"
    real_files_before = set(real_bus_dir.glob("*.json")) if real_bus_dir.exists() else set()
    
    # 执行缺口提交
    res = agy.submit_gap(
        title="隔离测试缺口",
        description="断言测试工单绝不污染真实总线",
        category="功能缺失",
        severity="LOW",
        trigger="自动化测试",
        project_path=str(app_dir)
    )
    
    bus_file = Path(res["bus_file"])
    # 产物必须在 fake_bus 及其子目录内
    assert fake_bus in bus_file.parents or bus_file.parent == fake_bus, f"工单未落在测试目录，落在: {bus_file}"
    assert bus_file.exists()
    
    # 真实总线目录必须零新增
    real_files_after = set(real_bus_dir.glob("*.json")) if real_bus_dir.exists() else set()
    new_files_in_real = real_files_after - real_files_before
    assert len(new_files_in_real) == 0, f"真实总线被污染！新增文件: {new_files_in_real}"
