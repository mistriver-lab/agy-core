"""
Unit tests for Gemini Exporter Converter
"""

import json
from pathlib import Path
import pytest
from tools.gemini_exporter.converter import (
    sanitize_filename,
    convert_conversation_to_markdown,
    process_gemini_json,
    generate_index_markdown
)


def test_sanitize_filename():
    assert sanitize_filename("普通标题") == "普通标题"
    assert sanitize_filename("含/非法\\字符:测试*?<>|") == "含_非法_字符_测试_____"
    long_name = "a" * 100
    assert len(sanitize_filename(long_name)) == 80
    assert sanitize_filename("") == "未命名会话"


def test_convert_conversation_to_markdown():
    mock_chat = {
        "title": "测试 Python 架构设计",
        "url": "https://gemini.google.com/app/12345",
        "exported_at": "2026-10-29T15:00:00Z",
        "turns": [
            {
                "user": "如何设计一个异步任务队列？",
                "model": "可以使用 Celery 或 Redis Streams...",
                "timestamp": "2026-10-29T15:00:10Z"
            }
        ]
    }
    md = convert_conversation_to_markdown(mock_chat)
    assert "# 测试 Python 架构设计" in md
    assert "https://gemini.google.com/app/12345" in md
    assert "如何设计一个异步任务队列？" in md
    assert "可以使用 Celery 或 Redis Streams..." in md
    assert "### 👤 回合 1 · 用户" in md
    assert "### 🤖 回合 1 · Gemini" in md


def test_process_gemini_json(tmp_path: Path):
    mock_data = [
        {
            "id": "chat1",
            "title": "重名会话",
            "url": "https://gemini.google.com/app/1",
            "exported_at": "2026-10-29",
            "turns": [{"user": "Q1", "model": "A1"}]
        },
        {
            "id": "chat2",
            "title": "重名会话",
            "url": "https://gemini.google.com/app/2",
            "exported_at": "2026-10-29",
            "turns": [{"user": "Q2", "model": "A2"}]
        },
        {
            "id": "chat3",
            "title": "特殊字符: / * 测试",
            "url": "https://gemini.google.com/app/3",
            "exported_at": "2026-10-29",
            "turns": [{"user": "Q3", "model": "A3"}]
        }
    ]

    json_file = tmp_path / "mock_conversations.json"
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(mock_data, f)

    output_dir = tmp_path / "output_docs"
    records = process_gemini_json(json_file, output_dir)

    assert len(records) == 3
    # 检查重名处理
    assert (output_dir / "重名会话.md").exists()
    assert (output_dir / "重名会话_2.md").exists()
    # 检查非法字符处理
    assert (output_dir / "特殊字符_ _ _ 测试.md").exists()
    # 检查 INDEX.md
    index_file = output_dir / "INDEX.md"
    assert index_file.exists()
    index_content = index_file.read_text(encoding="utf-8")
    assert "重名会话" in index_content
    assert "特殊字符" in index_content
