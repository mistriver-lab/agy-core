"""
测试 Fast JSON 底层透明加速与优雅降级适配器 (tests/test_fast_json.py)
"""

import datetime
import io
import json
from pathlib import Path
import uuid
import pytest

from agy_builder import fast_json


def test_fast_json_basic_dumps_and_loads():
    """测试基本字符串序列化与反序列化。"""
    payload = {
        "app": "项目构建器",
        "count": 100,
        "is_active": True,
        "tags": ["core", "substrate", "builder"],
    }
    s = fast_json.dumps(payload, indent=2)
    assert isinstance(s, str)
    assert "项目构建器" in s

    data = fast_json.loads(s)
    assert data["app"] == "项目构建器"
    assert data["count"] == 100
    assert data["is_active"] is True
    assert data["tags"] == ["core", "substrate", "builder"]


def test_fast_json_bytes_support():
    """测试二进制 bytes 序列化与反序列化。"""
    payload = {"status": "PASS", "version": "2.0"}
    raw_bytes = fast_json.dumps_bytes(payload)
    assert isinstance(raw_bytes, bytes)

    # 从 bytes loads
    data = fast_json.loads(raw_bytes)
    assert data["status"] == "PASS"
    assert data["version"] == "2.0"


def test_fast_json_rich_types_serialization():
    """测试 Path、datetime、UUID 等富类型原生序列化能力。"""
    p = Path(__file__).resolve().parent.parent
    now = datetime.datetime(2026, 10, 8, 12, 0, 0)
    uid = uuid.UUID("12345678-1234-5678-1234-567812345678")

    payload = {
        "path": p,
        "created_at": now,
        "session_id": uid,
    }

    dumped = fast_json.dumps(payload)
    loaded = fast_json.loads(dumped)

    # 验证 Path 自动序列化且不报错
    assert str(p) in loaded["path"]
    assert "2026-10-08T12:00:00" in loaded["created_at"]
    assert str(uid) == loaded["session_id"]


def test_fast_json_stream_dump_and_load(tmp_path):
    """测试文本流与二进制流的文件 dump 与 load。"""
    payload = {"message": "流式测试", "code": 200}

    # 1. 文本流
    text_file = tmp_path / "test_text.json"
    with open(text_file, "w", encoding="utf-8") as f:
        fast_json.dump(payload, f, indent=2)

    with open(text_file, "r", encoding="utf-8") as f:
        loaded_text = fast_json.load(f)
    assert loaded_text == payload

    # 2. 二进制流
    bin_file = tmp_path / "test_bin.json"
    with open(bin_file, "wb") as f:
        fast_json.dump(payload, f, indent=2)

    with open(bin_file, "rb") as f:
        loaded_bin = fast_json.load(f)
    assert loaded_bin == payload


def test_fast_json_graceful_fallback(monkeypatch):
    """测试当模拟无 orjson 时，100% 优雅回退到标准库 json。"""
    # 模拟环境缺失 orjson
    monkeypatch.setattr(fast_json, "_HAS_ORJSON", False)
    assert not fast_json.is_accelerated()

    payload = {
        "fallback": True,
        "path": Path("test/path"),
        "date": datetime.date(2026, 10, 8),
    }

    s = fast_json.dumps(payload, indent=2)
    assert isinstance(s, str)
    assert "fallback" in s

    data = fast_json.loads(s)
    assert data["fallback"] is True
    assert "test" in data["path"]
    assert data["date"] == "2026-10-08"


def test_fast_json_acceleration_flag():
    """验证加速探测函数正常工作。"""
    status = fast_json.is_accelerated()
    assert isinstance(status, bool)
