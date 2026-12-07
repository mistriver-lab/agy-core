# -*- coding: utf-8 -*-
"""
Tests for Enclave Large Document Slicing & Async Pipeline (基于飞地总线的大文件切片分析与协同测试)
贯彻 TOKEN_GUARD.md 铁律：“大文件核查脚本替代肉眼准则，严禁连续使用 view_file 翻阅大文件”。
"""
import os
import json
import pytest
import tempfile
import shutil
from pathlib import Path
from agy_builder.doc_inspector import DocInspector
import agy


class TestDocEnclaveSlicing:
    @pytest.fixture
    def sample_doc(self):
        tmp_dir = tempfile.mkdtemp(prefix="test_slice_")
        p = Path(tmp_dir) / "large_novel.txt"
        lines = []
        for i in range(1, 6):
            lines.append(f"第{i}章 巅峰试炼卷{i}")
            for j in range(1, 15):
                lines.append(f"这是第{i}章的段落{j}，剑气纵横三万里，一剑光寒十九州。主角在此参悟无上剑道。")
            lines.append("")
        p.write_text("\n".join(lines), encoding="utf-8")
        yield p
        if Path(tmp_dir).exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_01_slice_document_by_chapter(self, sample_doc):
        inspector = DocInspector()
        manifest = inspector.slice_document(sample_doc, by_chapter=True)
        assert manifest["success"] is True
        assert manifest["total_chunks"] == 5
        assert len(manifest["chunks"]) == 5
        assert manifest["chunks"][0]["chapter_title"] == "第1章 巅峰试炼卷1"
        assert manifest["chunks"][4]["chapter_title"] == "第5章 巅峰试炼卷5"
        assert manifest["chunks"][0]["start_line"] == 1
        assert manifest["chunks"][0]["char_count"] > 100

    def test_02_slice_document_by_size_with_overlap(self, sample_doc):
        inspector = DocInspector()
        manifest = inspector.slice_document(sample_doc, by_chapter=False, chunk_size=300, overlap=50)
        assert manifest["success"] is True
        assert manifest["total_chunks"] >= 5
        for chunk in manifest["chunks"]:
            assert chunk["char_count"] <= 400
            assert "content" in chunk

    def test_03_dispatch_enclave_slice(self, sample_doc):
        tmp_bus = tempfile.mkdtemp(prefix="test_bus_")
        bus_path = Path(tmp_bus)
        inspector = DocInspector(bus_dir=bus_path)

        res = inspector.dispatch_enclave_slice(sample_doc, by_chapter=True, caller="手打写作台")
        assert res["success"] is True
        task_id = res["task_id"]
        manifest_path = Path(res["manifest_path"])

        assert manifest_path.exists()
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest_data["task_id"] == task_id
        assert manifest_data["total_chunks"] == 5

        # 检查是否在飞地投递了事件
        bus_files = list(bus_path.glob("*.json"))
        ready_events = [f for f in bus_files if "doc_slice_ready" in f.name]
        assert len(ready_events) >= 1

        shutil.rmtree(tmp_bus, ignore_errors=True)

    def test_04_agy_top_level_slice_and_streaming(self, sample_doc, tmp_path, monkeypatch):
        monkeypatch.setenv("AGY_BUS_DIR", str(tmp_path / "bus"))
        # 1. 流式迭代切片
        chunks = list(agy.stream_doc_chunks(sample_doc, chunk_size=400, overlap=50))
        assert len(chunks) >= 3
        assert all("chunk_index" in c for c in chunks)
        assert all("content" in c for c in chunks)

        # 2. 调度切片工件与按需获取单一切片
        disp = agy.dispatch_doc_slice(sample_doc, by_chapter=True)
        assert disp["success"] is True
        task_id = disp["task_id"]

        chunk_2 = agy.get_doc_chunk(disp["manifest_path"], chunk_index=2)
        assert chunk_2 is not None
        assert chunk_2["chunk_index"] == 2
        assert "第3章" in chunk_2["content"]
