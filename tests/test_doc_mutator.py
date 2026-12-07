"""
Unit test suite for SPEC-13 OfficeDocMutator
遵循 TDD 先红后绿原则，验证文档微创深拷贝变异、预填勾选清洗与文书级三检硬核验
"""
import unittest
import os
import json
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

# 目标模块 (尚未创建时将触发 ModuleNotFoundError 产生真实红灯)
from agy_builder.doc_mutator import (
    OfficeDocMutator,
    TripleCheckReport,
    CardinalityMismatchError,
    FieldDiffMismatchError,
    ComplianceRedlineError
)

class TestOfficeDocMutator(unittest.TestCase):
    """验证 SPEC-13 办公与工程文档微创变异与三检核验标准引擎"""

    def setUp(self):
        self.mutator = OfficeDocMutator()
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_xml_deepcopy_fidelity(self):
        """测试 1: XML 骨架深拷贝保真度 (修改克隆体绝不污染源母版，样式属性 100% 保持)"""
        # 模拟 Word 底层表格 XML (<w:tbl>)
        xml_template = """
        <w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:tblPr>
                <w:tblW w:w="5000" w:type="dxa"/>
                <w:tblBorders><w:top w:val="single" w:sz="4"/></w:tblBorders>
            </w:tblPr>
            <w:tr>
                <w:tc><w:p><w:r><w:t>姓名: {{NAME}}</w:t></w:r></w:p></w:tc>
                <w:tc><w:p><w:r><w:t>岗位: {{POST}}</w:t></w:r></w:p></w:tc>
            </w:tr>
        </w:tbl>
        """
        root = ET.fromstring(xml_template)
        
        # 变异生成两个克隆体
        clone_1 = self.mutator.clone_and_mutate_xml_node(root, {"{{NAME}}": "张三", "{{POST}}": "安全监护员"})
        clone_2 = self.mutator.clone_and_mutate_xml_node(root, {"{{NAME}}": "李四", "{{POST}}": "施工队长"})

        # 断言 1: 母版占位符未被污染
        self.assertIn("{{NAME}}", ET.tostring(root, encoding="utf-8").decode("utf-8"))

        # 断言 2: 克隆体 1 成功变异，且保留底层边框与宽度属性
        xml_str_1 = ET.tostring(clone_1, encoding="utf-8").decode("utf-8")
        self.assertIn("张三", xml_str_1)
        self.assertTrue("tblBorders" in xml_str_1)
        self.assertNotIn("{{NAME}}", xml_str_1)

        # 断言 3: 克隆体 2 独立变异
        xml_str_2 = ET.tostring(clone_2, encoding="utf-8").decode("utf-8")
        self.assertIn("李四", xml_str_2)
        self.assertNotIn("张三", xml_str_2)

    def test_02_sanitize_checkboxes_and_drafts(self):
        """测试 2: 预填勾选清洗与留白 (☑/✔ 自动还原为 □，清空草稿评语)"""
        raw_text = "履职自查: ☑合格  ✔已巡查  评语: 现场总体良好，但有违章待整改  签字: 王五"
        
        sanitized = self.mutator.sanitize_text_marks(
            raw_text,
            reset_checkboxes=True,
            clear_draft_comments=True
        )

        # 断言: 预填标记被清洗回待检空白框，草稿评语被清空留白
        self.assertIn("□合格", sanitized)
        self.assertIn("□已巡查", sanitized)
        self.assertNotIn("☑", sanitized)
        self.assertNotIn("✔", sanitized)
        self.assertIn("评语: ", sanitized)
        self.assertNotIn("现场总体良好", sanitized)
        self.assertIn("签字: ", sanitized)

    def test_03_triple_check_reconciliation_pass(self):
        """测试 3: 文书级三检硬核验 - 满绿通过场景"""
        source_data = [
            {"id": "1", "name": "张三", "post": "安全员"},
            {"id": "2", "name": "李四", "post": "质检员"},
            {"id": "3", "name": "王五", "post": "班长"}
        ]
        
        target_extracted = [
            {"name": "张三", "post": "安全员", "has_prefilled": False, "signed": False},
            {"name": "李四", "post": "质检员", "has_prefilled": False, "signed": False},
            {"name": "王五", "post": "班长", "has_prefilled": False, "signed": False}
        ]

        report = self.mutator.triple_check(source_data, target_extracted)
        
        self.assertTrue(report.is_passed)
        self.assertEqual(report.total_source, 3)
        self.assertEqual(report.total_target, 3)
        self.assertEqual(len(report.violations), 0)

    def test_04_triple_check_reconciliation_intercepts(self):
        """测试 4: 文书级三检硬核验 - 精准拦截三类违规场景"""
        source_data = [
            {"id": "1", "name": "张三", "post": "安全员"},
            {"id": "2", "name": "李四", "post": "质检员"},
            {"id": "3", "name": "王五", "post": "班长"}
        ]

        # 违规 1: 基数不匹配 (源名单 3 人，生成产物只有 2 人，发生截断)
        target_truncated = [
            {"name": "张三", "post": "安全员", "has_prefilled": False},
            {"name": "李四", "post": "质检员", "has_prefilled": False}
        ]
        report_1 = self.mutator.triple_check(source_data, target_truncated)
        self.assertFalse(report_1.is_passed)
        self.assertEqual(report_1.exit_code, 1)
        self.assertIn("基数不匹配", report_1.violations[0])

        # 违规 2: 字段 Diff 错位 (李四的姓名被写成了 李四四)
        target_typo = [
            {"name": "张三", "post": "安全员", "has_prefilled": False},
            {"name": "李四四", "post": "质检员", "has_prefilled": False},
            {"name": "王五", "post": "班长", "has_prefilled": False}
        ]
        report_2 = self.mutator.triple_check(source_data, target_typo)
        self.assertFalse(report_2.is_passed)
        self.assertEqual(report_2.exit_code, 2)
        self.assertTrue(any("未在目标文档中找到匹配" in v for v in report_2.violations))

        # 违规 3: 留白违规 (王五的考核表中残留了 ☑ 预填勾选)
        target_dirty = [
            {"name": "张三", "post": "安全员", "has_prefilled": False},
            {"name": "李四", "post": "质检员", "has_prefilled": False},
            {"name": "王五", "post": "班长", "has_prefilled": True}
        ]
        report_3 = self.mutator.triple_check(source_data, target_dirty)
        self.assertFalse(report_3.is_passed)
        self.assertEqual(report_3.exit_code, 3)
        self.assertTrue(any("未清洗的预填标记" in v for v in report_3.violations))

    def test_05_docx_real_zip_mutation_e2e(self):
        """测试 5: 真实 .docx 容器端到端就地微创变异与回打包"""
        import zipfile
        
        docx_in = os.path.join(self.temp_dir.name, "template.docx")
        docx_out = os.path.join(self.temp_dir.name, "output.docx")

        # 构造微型真实 docx 压缩结构
        with zipfile.ZipFile(docx_in, "w") as zf:
            zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
            zf.writestr("word/document.xml", """<?xml version="1.0" encoding="UTF-8"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                <w:body>
                    <w:p><w:r><w:t>工程人员: {{NAME}} 状态: ☑已考核</w:t></w:r></w:p>
                </w:body>
            </w:document>
            """)

        # 执行微创变异
        ok = self.mutator.mutate_docx_inplace_xml(
            docx_path=docx_in,
            output_path=docx_out,
            replacements={"{{NAME}}": "赵六"},
            sanitize_marks=True
        )

        self.assertTrue(ok)
        self.assertTrue(os.path.exists(docx_out))

        # 检查输出文件的底层 document.xml
        with zipfile.ZipFile(docx_out, "r") as zf_check:
            content = zf_check.read("word/document.xml").decode("utf-8")
            self.assertIn("赵六", content)
            self.assertIn("□已考核", content)
            self.assertNotIn("{{NAME}}", content)
            self.assertNotIn("☑", content)


if __name__ == '__main__':
    unittest.main()
