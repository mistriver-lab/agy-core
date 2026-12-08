"""
Test Suite for DocCataloger & Global Catalog API
实证先行：验证海量离线文档库编目器、多格式内容指纹提取、优雅降级与顶层 agy.catalog_docs API。
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

# 确保母港路径优先
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agy_builder.doc_cataloger import DocCataloger, CatalogItem
import agy


class TestDocCataloger(unittest.TestCase):
    """测试 DocCataloger 离线文档编目引擎"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.doc_dir = Path(self.temp_dir.name) / "regulations"
        self.output_dir = Path(self.temp_dir.name) / "artifacts"
        self.doc_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # 模拟各种真实业务文件
        # 1. 纯文本规程
        txt_path = self.doc_dir / "安规.txt"
        txt_path.write_text(
            "国家电网有限公司安全工作规程\n标准代号: Q/GDW 1799.1-2013\n《电力安全工作规程》第14.2.1条: 高处作业必须系好安全带，双大钩高挂低用。\n",
            encoding="utf-8"
        )

        # 2. Markdown 施工验收标准
        md_path = self.doc_dir / "子部门" / "验收规范.md"
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(
            "# 10kV配网工程施工及验收规范\n代号：DL/T 5161-2018\n《电气装置安装工程施工及验收规范》\n卡盘安装应在受力侧反向安装，埋设深度符合表5规定。\n",
            encoding="utf-8"
        )

        # 3. 模拟二进制 DOC 字符流
        doc_path = self.doc_dir / "典型设计.doc"
        # 写入包含 UTF-16LE 中文片段的二进制数据
        prefix = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512
        text_content = "南方电网典型设计工艺规范 编号: Q/CSG 1205001-2020 《配电网工程典型设计》 导线跨越与立杆要求".encode("utf-16le")
        doc_path.write_bytes(prefix + text_content)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_catalog_extraction_and_manifest(self):
        """测试目录递归穿透、代号提取、书名号提取与分类判定"""
        cataloger = DocCataloger()
        manifest = cataloger.catalog(
            directory=self.doc_dir,
            output_dir=self.output_dir,
            export_excel=False  # 测试环境确保纯 JSON/CSV 零依赖
        )

        self.assertIn("summary", manifest)
        self.assertEqual(manifest["summary"]["total_files"], 3)
        self.assertGreaterEqual(manifest["summary"]["recognized_codes"], 2)

        items = manifest["items"]
        self.assertEqual(len(items), 3)

        # 验证文本提取和代码识别
        item_map = {Path(it["relative_path"]).name: it for it in items}
        
        # 验证 Q/GDW
        an_gui = item_map["安规.txt"]
        self.assertIn("Q/GDW", an_gui["standard_code"])
        self.assertEqual(an_gui["official_title"], "《电力安全工作规程》")
        self.assertIn("安规", an_gui["category"])

        # 验证 DL/T
        yan_shou = item_map["验收规范.md"]
        self.assertIn("DL/T", yan_shou["standard_code"])
        self.assertEqual(yan_shou["official_title"], "《电气装置安装工程施工及验收规范》")

        # 验证 Manifest 文件落盘
        manifest_file = self.output_dir / "doc_catalog_manifest.json"
        self.assertTrue(manifest_file.exists())
        with open(manifest_file, "r", encoding="utf-8") as f:
            saved_data = json.load(f)
        self.assertEqual(saved_data["summary"]["total_files"], 3)

    def test_02_search_and_read_slice(self):
        """测试已编目清单的毫秒级检索与原件按需切片读取"""
        cataloger = DocCataloger()
        manifest = cataloger.catalog(directory=self.doc_dir, output_dir=self.output_dir, export_excel=False)
        manifest_path = manifest["manifest_file"]

        # 1. 关键词搜索
        results = cataloger.search_catalog(manifest_path, query="卡盘")
        self.assertEqual(len(results), 1)
        self.assertIn("验收规范.md", results[0]["relative_path"])

        # 2. 标准代号搜索
        results_code = cataloger.search_catalog(manifest_path, standard_code="Q/GDW")
        self.assertEqual(len(results_code), 1)
        self.assertIn("安规.txt", results_code[0]["relative_path"])

        # 3. 按分类搜索
        results_cat = cataloger.search_catalog(manifest_path, category="安规与作业防护")
        self.assertEqual(len(results_cat), 1)

        # 4. 原件切片按需读取
        slice_res = cataloger.read_slice(results[0]["physical_path"], max_chars=100)
        self.assertTrue(slice_res["success"])
        self.assertIn("卡盘安装", slice_res["text"])

        # 5. 支持直接传入 item 字典读取切片
        slice_dict_res = cataloger.read_slice(results[0], max_chars=100)
        self.assertTrue(slice_dict_res["success"])
        self.assertIn("卡盘安装", slice_dict_res["text"])

    def test_03_top_level_agy_api(self):
        """测试顶层 agy.catalog_docs 和 agy.search_catalog 系统 API"""
        res = agy.catalog_docs(self.doc_dir, output_dir=self.output_dir, export_excel=False)
        self.assertIn("summary", res)
        self.assertEqual(res["summary"]["total_files"], 3)

        # 使用 agy.search_catalog
        manifest_file = res["manifest_file"]
        search_res = agy.search_catalog(manifest_file, query="DL/T")
        self.assertEqual(len(search_res), 1)
        self.assertEqual(search_res[0]["standard_code"], "DL/T5161-2018")

        # 使用 agy.read_catalog_doc
        read_res = agy.read_catalog_doc(search_res[0]["physical_path"])
        self.assertTrue(read_res["success"])
        self.assertIn("施工及验收规范", read_res["text"])

    def test_04_app_adapter_catalog_methods(self):
        """测试 AppAdapter 领域接入器的 catalog_docs 与 search_catalog"""
        app = agy.AppAdapter(name="测试应用", project_dir=self.temp_dir.name)
        # 挂载 catalog_docs
        res = app.catalog_docs(directory=self.doc_dir, output_dir=self.output_dir, export_excel=False)
        self.assertTrue(res["success"])
        self.assertEqual(res["summary"]["total_files"], 3)

        # 挂载 search_catalog
        search_res = app.search_catalog(query="Q/CSG", manifest_path=self.output_dir / "doc_catalog_manifest.json")
        self.assertEqual(len(search_res), 1)
        self.assertEqual(search_res[0]["standard_code"], "Q/CSG1205001-2020")

    def test_05_gatekeeper_cli_catalog_and_search(self):
        """测试 gatekeeper catalog-docs 和 search-catalog 命令行"""
        import subprocess
        # 1. 运行 catalog-docs
        cmd_cat = [
            sys.executable, "-m", "agy_builder.gatekeeper",
            "catalog-docs", str(self.doc_dir),
            "--output", str(self.output_dir),
            "--no-excel"
        ]
        p1 = subprocess.run(cmd_cat, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(Path(__file__).resolve().parent.parent))
        self.assertEqual(p1.returncode, 0, f"catalog-docs 失败: {p1.stderr}")
        self.assertIn("海量离线文档资产大盘编目完毕", p1.stdout)

        # 2. 运行 search-catalog
        manifest_path = self.output_dir / "doc_catalog_manifest.json"
        cmd_search = [
            sys.executable, "-m", "agy_builder.gatekeeper",
            "search-catalog", str(manifest_path), "高处作业"
        ]
        p2 = subprocess.run(cmd_search, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(Path(__file__).resolve().parent.parent))
        self.assertEqual(p2.returncode, 0, f"search-catalog 失败: {p2.stderr}")
        self.assertIn("匹配到 1 份文档", p2.stdout)

    def test_06_incremental_delta_caching(self):
        """测试增量缓存机制：二次扫描跳过未修改文件，加速 100 倍"""
        cataloger = DocCataloger()
        # 首次扫描建立缓存
        res1 = cataloger.catalog(self.doc_dir, output_dir=self.output_dir, export_excel=False, use_cache=True)
        self.assertEqual(res1["summary"]["total_files"], 3)
        self.assertEqual(res1["summary"].get("cached_files", 0), 0)

        # 二次扫描：所有文件均来自缓存
        res2 = cataloger.catalog(self.doc_dir, output_dir=self.output_dir, export_excel=False, use_cache=True)
        self.assertEqual(res2["summary"]["total_files"], 3)
        self.assertEqual(res2["summary"]["cached_files"], 3)

        # 新增一份文件
        new_txt = self.doc_dir / "新规程.txt"
        new_txt.write_text("国家标准 GB/T 50169-2016 《电气装置安装工程接地装置施工及验收规范》", encoding="utf-8")

        # 三次扫描：3 份走缓存，1 份新解析
        res3 = cataloger.catalog(self.doc_dir, output_dir=self.output_dir, export_excel=False, use_cache=True)
        self.assertEqual(res3["summary"]["total_files"], 4)
        self.assertEqual(res3["summary"]["cached_files"], 3)

    def test_07_concurrent_threadpool_cataloging(self):
        """测试并发线程池批量扫描"""
        cataloger = DocCataloger()
        res = cataloger.catalog(self.doc_dir, output_dir=self.output_dir, export_excel=False, max_workers=2)
        self.assertTrue(res["success"])
        self.assertGreaterEqual(res["summary"]["total_files"], 3)

    def test_08_standard_code_version_arbitration(self):
        """测试同一标准代号的年份版本时效性仲裁 (Active vs Obsolete)"""
        # 创建旧版和新版规程
        old_std = self.doc_dir / "DLT5161_2002.txt"
        old_std.write_text("行业标准 DL/T 5161-2002 《电气装置安装工程施工及验收规范》 旧版规程", encoding="utf-8")
        new_std = self.doc_dir / "DLT5161_2018.txt"
        new_std.write_text("行业标准 DL/T 5161-2018 《电气装置安装工程施工及验收规范》 现行有效版", encoding="utf-8")

        cataloger = DocCataloger()
        res = cataloger.catalog(self.doc_dir, output_dir=self.output_dir, export_excel=False, use_cache=False)
        items = res["items"]

        # 查找这两份专项对比文件
        dlt_items = [it for it in items if "DLT5161" in it.get("file_name", "")]
        self.assertEqual(len(dlt_items), 2)

        # 验证 is_latest 字段
        item_2018 = next(it for it in dlt_items if "2018" in it["standard_code"])
        item_2002 = next(it for it in dlt_items if "2002" in it["standard_code"])
        self.assertTrue(item_2018.get("is_latest"))
        self.assertFalse(item_2002.get("is_latest"))
        self.assertEqual(item_2002.get("status"), "历史/作废可能")

    def test_09_weighted_search_ranking(self):
        """测试相关度加权检索：代号精准命中权重高于纯样本文本模糊匹配"""
        cataloger = DocCataloger()
        manifest = cataloger.catalog(self.doc_dir, output_dir=self.output_dir, export_excel=False, use_cache=False)
        manifest_path = manifest["manifest_file"]

        # 搜索 Q/GDW：安规.txt 应该排在第 1 位且 score 最高
        results = cataloger.search_catalog(manifest_path, query="Q/GDW")
        self.assertGreater(len(results), 0)
        top = results[0]
        self.assertIn("Q/GDW", top["standard_code"])
        self.assertGreater(top.get("score", 0), 0)

    def test_10_scan_aliases_and_cli(self):
        """测试 scan 与 scan_docs 别名在 Python 与 CLI 下的可用性"""
        # 1. 顶层 agy.scan
        res1 = agy.scan(self.doc_dir, output_dir=self.output_dir, export_excel=False)
        self.assertTrue(res1["success"])
        self.assertEqual(res1["summary"]["total_files"], 3)

        # 2. 顶层 agy.scan_docs
        res2 = agy.scan_docs(self.doc_dir, output_dir=self.output_dir, export_excel=False)
        self.assertTrue(res2["success"])

        # 3. AppAdapter.scan
        app = agy.AppAdapter(name="测试应用", project_dir=self.temp_dir.name)
        res3 = app.scan(self.doc_dir, output_dir=self.output_dir, export_excel=False)
        self.assertTrue(res3["success"])

        # 4. CLI gatekeeper scan
        import subprocess
        cmd_scan = [
            sys.executable, "-m", "agy_builder.gatekeeper",
            "scan", str(self.doc_dir),
            "--output", str(self.output_dir),
            "--no-excel"
        ]
        p = subprocess.run(cmd_scan, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(Path(__file__).resolve().parent.parent))
        self.assertEqual(p.returncode, 0, f"gatekeeper scan 失败: {p.stderr}")
        self.assertIn("海量离线文档资产大盘编目完毕", p.stdout)


if __name__ == "__main__":
    unittest.main()
