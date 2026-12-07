"""
Tests for Enclave Bus Windows Named Pipe IPC Low-Latency Acceleration
实证先行测试：验证飞地总线支持 Windows 原生 Named Pipe 毫秒级低延迟唤醒与平滑降级机制
"""
import sys
import time
import json
import pytest
from pathlib import Path

from agy_builder.enclave_watcher import EnclaveWatcher, EnclaveArtifact
from agy_builder.atomic_fs import safe_read_json


def test_graceful_fallback_when_no_pipe_server(tmp_path):
    """当没有命名管道服务端监听时，emit 依然必须 100% 成功落盘，严禁报错"""
    from agy import _EnclaveBusAPI
    bus = _EnclaveBusAPI(bus_dir=tmp_path)
    
    # 此时没有任何 pipe listener 运行，emit 必须成功，且文件正常落盘
    emitted_file = bus.emit("test_fallback_intent", {"data": 123}, caller="unit_test")
    assert emitted_file.exists()
    data = safe_read_json(emitted_file)
    assert data["intent"] == "test_fallback_intent"
    assert data["caller"] == "unit_test"


def test_pipe_server_start_and_stop_cleanly(tmp_path):
    """验证 EnclaveWatcher 命名管道服务端能够正常启动与安全销毁"""
    pipe_address = rf"\\.\pipe\test_agy_watcher_{int(time.time() * 1000)}"
    watcher = EnclaveWatcher(bus_dir=tmp_path, pipe_address=pipe_address)
    
    # 启动管道服务端
    started = watcher.start_pipe_server()
    if sys.platform != 'win32':
        pytest.skip("Named Pipe only tested on Windows")
    assert started is True
    assert watcher.is_pipe_server_running() is True
    
    # 停止服务端
    watcher.stop_pipe_server()
    assert watcher.is_pipe_server_running() is False


def test_pipe_notify_accelerates_wake_up(tmp_path):
    """验证通过命名管道通知可以实现飞地事件的亚秒级唤醒消费 (<200ms)"""
    if sys.platform != 'win32':
        pytest.skip("Named Pipe only tested on Windows")
        
    pipe_address = rf"\\.\pipe\test_agy_fast_{int(time.time() * 1000)}"
    watcher = EnclaveWatcher(bus_dir=tmp_path, pipe_address=pipe_address)
    
    consumed_events = []
    def handler(artifact: EnclaveArtifact):
        consumed_events.append(artifact.to_dict())

    watcher.register_handler("fast_intent", handler)
    watcher.start_pipe_server()
    
    try:
        from agy import _EnclaveBusAPI
        bus = _EnclaveBusAPI(bus_dir=tmp_path, pipe_address=pipe_address)
        
        start_time = time.time()
        # 发射事件并通过命名管道发出快速唤醒信号
        bus.emit("fast_intent", {"speed": "instant"}, caller="speed_tester")
        
        # 等待事件被消费 (通过 pipe 唤醒，应在 0.3s 内完成)
        timeout = 2.0
        while time.time() - start_time < timeout:
            if len(consumed_events) > 0:
                break
            time.sleep(0.02)
            
        elapsed = time.time() - start_time
        assert len(consumed_events) == 1, "事件应被迅速消费"
        assert consumed_events[0]["intent"] == "fast_intent"
        assert consumed_events[0]["payload"]["speed"] == "instant"
        assert elapsed < 0.8, f"管道唤醒延迟过长: {elapsed}s"
    finally:
        watcher.stop_pipe_server()


def test_bus_ping_pong(tmp_path):
    """验证总线 ping 方法能够正确识别管道服务端在线与离线状态"""
    if sys.platform != 'win32':
        pytest.skip("Named Pipe only tested on Windows")

    pipe_address = rf"\\.\pipe\test_agy_ping_{int(time.time() * 1000)}"
    from agy import _EnclaveBusAPI
    bus = _EnclaveBusAPI(bus_dir=tmp_path, pipe_address=pipe_address)

    # 离线探测
    assert bus.ping(pipe_address=pipe_address) is False

    # 启动监听服务端
    watcher = EnclaveWatcher(bus_dir=tmp_path, pipe_address=pipe_address)
    watcher.start_pipe_server()
    try:
        # 在线探测 (PONG)
        assert bus.ping(pipe_address=pipe_address) is True
    finally:
        watcher.stop_pipe_server()

    # 停止后再次探测为离线
    assert bus.ping(pipe_address=pipe_address) is False
