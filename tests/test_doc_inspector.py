"""
Tests for Doc Inspector & Large File Soft Interceptor (大文件离线批处理与软拦截探针测试)
贯彻 TOKEN_GUARD.md 铁律：“大文件核查脚本替代肉眼准则，严禁连续使用 view_file 翻阅大文件”。
"""
import os
import sys
import pytest
import tempfile
import shutil
from pathlib import Path

pytestmark = pytest.mark.slow
docx = pytest.importorskip("docx")
fitz = pytest.importorskip("fitz")
from agy_builder.doc_inspector import DocInspector
import agy


class TestDocInspector:
    @pytest.fixture
    def sample_novel_file(self):
        tmp_dir = tempfile.mkdtemp(prefix="test_doc_")
        novel_path = Path(tmp_dir) / "sample_novel.txt"
        
        # 构造带有章节结构的大文本
        content_lines = []
        for i in range(1, 11):
            content_lines.append(f"第{i}章 宿命对决卷{i}")
            content_lines.append(f"这是第{i}章的正文内容，天地玄黄，宇宙洪荒。")
            content_lines.append(f"主角在这一刻爆发出了惊人的潜能，逆转局势。")
            content_lines.append("")
        
        novel_path.write_text("\n".join(content_lines), encoding="utf-8")
        yield novel_path
        if Path(tmp_dir).exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_inspect_document_structure_and_tokens(self, sample_novel_file):
        inspector = DocInspector()
        meta = inspector.inspect(sample_novel_file)

        assert meta["exists"] is True
        assert meta["line_count"] > 30
        assert meta["char_count"] > 200
        assert meta["estimated_tokens"] > 0
        assert "risk_level" in meta
        # 章节结构提炼
        assert len(meta["chapters"]) == 10
        assert meta["chapters"][0]["title"] == "第1章 宿命对决卷1"
        assert meta["chapters"][9]["title"] == "第10章 宿命对决卷10"

    def test_extract_slice_with_safety_limit(self, sample_novel_file):
        inspector = DocInspector()
        
        # 提取第3章内容
        res = inspector.extract_slice(sample_novel_file, chapter_title="第3章")
        assert res["success"] is True
        assert "第3章" in res["content"]
        assert "第4章" not in res["content"]
        
        # 验证最大字符限制防御
        res_limited = inspector.extract_slice(sample_novel_file, max_chars=50)
        assert len(res_limited["content"]) <= 55
        assert res_limited["truncated"] is True

    def test_diff_summary_offline(self, sample_novel_file):
        inspector = DocInspector()
        
        # 创建修改后的副本
        modified_path = sample_novel_file.parent / "sample_novel_v2.txt"
        text = sample_novel_file.read_text(encoding="utf-8")
        text_v2 = text.replace("第1章 宿命对决卷1", "第1章 终极觉醒卷1")
        text_v2 += "\n第11章 新的征途\n"
        modified_path.write_text(text_v2, encoding="utf-8")

        diff_res = inspector.diff_summary(sample_novel_file, modified_path)

        assert diff_res["similarity_ratio"] < 1.0
        assert diff_res["additions"] >= 1
        assert diff_res["deletions"] >= 1
        assert len(diff_res["sample_diffs"]) > 0
        # 验证没有 dump 全文，而是摘要
        assert diff_res["is_summary_only"] is True

    def test_agy_top_level_api(self, sample_novel_file):
        # 验证顶层统一系统 API
        meta = agy.inspect_doc(sample_novel_file)
        assert meta["char_count"] > 0

        slice_data = agy.extract_doc_slice(sample_novel_file, start_line=1, end_line=5)
        assert "content" in slice_data

    def test_inspect_code_outlines_multi_language_and_agy_api(self, tmp_path):
        py_file = tmp_path / "sample.py"
        py_file.write_text(
            "class Engine:\n"
            "    def start(self):\n"
            "        return True\n\n"
            "def run_fast(x):\n"
            "    return x + 1\n\n"
            "async def fetch_data():\n"
            "    return 'ok'\n",
            encoding="utf-8",
        )
        ts_file = tmp_path / "sample.ts"
        ts_file.write_text(
            "export class FastClient {\n"
            "  ping() { return 'pong'; }\n"
            "}\n\n"
            "export function batchSearch(q: string) {\n"
            "  return [q];\n"
            "}\n",
            encoding="utf-8",
        )
        md_file = tmp_path / "README.md"
        md_file.write_text(
            "# Title\n"
            "Intro line\n\n"
            "## Section\n"
            "Details line\n",
            encoding="utf-8",
        )

        res = agy.inspect_code_outlines([py_file, ts_file, md_file], max_chars=8800)
        assert res["success"] is True
        assert len(res["files"]) == 3
        assert len(res["formatted_outline"].encode("utf-8")) <= 8800

        py_info = next(f for f in res["files"] if f["path"].endswith("sample.py"))
        py_syms = {s["name"]: s for s in py_info["symbols"]}
        for name in ("Engine", "run_fast", "fetch_data"):
            assert name in py_syms
            assert py_syms[name]["start_line"] >= 1
            assert py_syms[name]["end_line"] >= py_syms[name]["start_line"]

        ts_info = next(f for f in res["files"] if f["path"].endswith("sample.ts"))
        ts_syms = {s["name"]: s for s in ts_info["symbols"]}
        assert "FastClient" in ts_syms
        assert "batchSearch" in ts_syms


class TestBinaryDocMarkItDown:
    def test_inspect_and_slice_real_docx(self, tmp_path):
        docx_path = tmp_path / "safety_spec.docx"
        doc = docx.Document()
        doc.add_heading("第1章 安全规程", level=1)
        doc.add_paragraph("现场作业必须佩戴安全帽与绝缘手套，严禁违章操作。")
        doc.add_heading("第2章 现场要求", level=1)
        doc.add_paragraph("班组每日开工前执行安全交底并留存记录。")
        doc.save(str(docx_path))

        inspector = DocInspector()
        meta = inspector.inspect(docx_path)
        assert meta["exists"] is True
        assert meta["char_count"] > 0
        assert meta["chapters_count"] >= 2

        slice_res = inspector.extract_slice(docx_path, keyword="安全规程", max_chars=200)
        assert slice_res["success"] is True
        assert "安全规程" in slice_res["content"]

        agy_meta = agy.inspect_doc(docx_path)
        assert agy_meta["exists"] is True
        assert agy_meta["char_count"] > 0

    def test_convert_to_markdown_with_budget_and_output_file(self, tmp_path):
        docx_path = tmp_path / "long_spec.docx"
        doc = docx.Document()
        marker_tail = "END-MARKER-TAIL-2026"
        for i in range(60):
            doc.add_paragraph(f"第{i + 1}条 工程安全标准与质量校验条款内容重复测试数据段落。")
        doc.add_paragraph(marker_tail)
        doc.save(str(docx_path))

        out_md = tmp_path / "out.md"
        res = agy.convert_doc_to_markdown(
            docx_path,
            output_path=out_md,
            max_inline_bytes=512,
        )
        assert res["success"] is True
        assert res["read_only"] is True
        assert res["truncated"] is True
        assert len(res["preview"].encode("utf-8")) <= 512
        assert out_md.exists()
        full_text = out_md.read_text(encoding="utf-8")
        assert marker_tail in full_text
        assert len(full_text.encode("utf-8")) > 4000

    def test_inspect_and_convert_real_pdf(self, tmp_path):
        pdf_path = tmp_path / "sample.pdf"
        pdf_doc = fitz.open()
        page = pdf_doc.new_page()
        page.insert_text((72, 72), "AGY-OS PDF Smoke Test 2026")
        pdf_doc.save(str(pdf_path))
        pdf_doc.close()

        inspector = DocInspector()
        res = inspector.convert_to_markdown(pdf_path)
        assert res["success"] is True
        assert "AGY-OS PDF Smoke Test 2026" in res["preview"]

        meta = inspector.inspect(pdf_path)
        assert meta["exists"] is True
        assert meta["char_count"] > 0

    def test_graceful_degradation_when_markitdown_missing(self, tmp_path, monkeypatch):
        docx_path = tmp_path / "simple.docx"
        doc = docx.Document()
        doc.add_paragraph("Simple test paragraph")
        doc.save(str(docx_path))

        monkeypatch.setitem(sys.modules, "markitdown", None)
        res = DocInspector().convert_to_markdown(docx_path)
        assert res["success"] is False
        assert "markitdown" in res["error"].lower()
