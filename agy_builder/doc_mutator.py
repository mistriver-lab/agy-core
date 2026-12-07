"""
OfficeDocMutator - 办公与工程文档微创变异与三检核验标准引擎 (SPEC-13)
遵循 Template-First & In-Place Mutation 哲学，提供基于标准库的 XML 节点深拷贝、
预填符号清洗与文书级三检确定性硬核验。
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
import copy
import re
import xml.etree.ElementTree as ET
import zipfile
import os
import shutil


# 预先注册标准 WordprocessingML 命名空间前缀
ET.register_namespace("w", "http://schemas.openxmlformats.org/wordprocessingml/2006/main")


class OfficeDocError(Exception):
    """文档处理基础异常"""
    pass


class CardinalityMismatchError(OfficeDocError):
    """一检异常: 基数不匹配 (源名单与目标文档数量不一致)"""
    pass


class FieldDiffMismatchError(OfficeDocError):
    """二检异常: 字段 Diff 错位或关键信息缺失"""
    pass


class ComplianceRedlineError(OfficeDocError):
    """三检异常: 业务合规红线违规 (预填勾选未清洗、签字留白破损)"""
    pass


@dataclass
class TripleCheckReport:
    """文书级三检硬核验结果报告"""
    is_passed: bool
    exit_code: int
    total_source: int
    total_target: int
    violations: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_passed": self.is_passed,
            "exit_code": self.exit_code,
            "total_source": self.total_source,
            "total_target": self.total_target,
            "violations": self.violations,
            "details": self.details
        }


class OfficeDocMutator:
    """办公与工程文档微创变异与三检核验器"""

    CHECKBOX_PATTERNS = [
        re.compile(r"[☑✔]"),
        re.compile(r"\[[xX]\]"),
        re.compile(r"【[xX]】")
    ]

    # 非贪婪匹配评语内容，遇到签字、日期或行尾终止
    DRAFT_COMMENT_PATTERN = re.compile(r"(评语\s*:\s*)(.*?)(?=\s*(?:签字|日期|$))")

    def __init__(self):
        pass

    def clone_and_mutate_xml_node(
        self,
        node: ET.Element,
        replacements: Dict[str, str]
    ) -> ET.Element:
        """
        深拷贝目标 XML 节点，并就地精准替换文本占位符，保全所有原有属性与层级结构。
        :param node: 源 XML 节点 (如 <w:tbl>, <w:tr>, <w:p>)
        :param replacements: 占位符替换映射字典 { "{{NAME}}": "张三" }
        :return: 变异后的独立深拷贝节点
        """
        cloned = copy.deepcopy(node)
        self._replace_in_element(cloned, replacements)
        return cloned

    def _replace_in_element(self, elem: ET.Element, replacements: Dict[str, str]):
        """递归遍历替换 XML 元素的 text 和 tail"""
        if elem.text:
            for k, v in replacements.items():
                if k in elem.text:
                    elem.text = elem.text.replace(k, str(v))
        if elem.tail:
            for k, v in replacements.items():
                if k in elem.tail:
                    elem.tail = elem.tail.replace(k, str(v))
        for child in elem:
            self._replace_in_element(child, replacements)

    def sanitize_text_marks(
        self,
        text: str,
        reset_checkboxes: bool = True,
        clear_draft_comments: bool = True
    ) -> str:
        """
        清洗文本中的预填草稿符号与评语，还原为合规留白。
        :param text: 原始字符串
        :param reset_checkboxes: 是否将 ☑/✔ 重置为 □
        :param clear_draft_comments: 是否清空草稿评语保留标签
        :return: 清洗后的字符串
        """
        res = text
        if reset_checkboxes:
            for pat in self.CHECKBOX_PATTERNS:
                res = pat.sub("□", res)
        
        if clear_draft_comments:
            # 将 '评语: xxx' 替换为 '评语: '
            res = self.DRAFT_COMMENT_PATTERN.sub(r"\1", res)
            
        return res

    def triple_check(
        self,
        source_data: List[Dict[str, Any]],
        target_extracted: List[Dict[str, Any]],
        id_key: str = "id",
        name_key: str = "name",
        post_key: str = "post"
    ) -> TripleCheckReport:
        """
        执行文书级“三检”确定性硬核验:
        1. 基数对撞: 检查总人数/总行数是否一致
        2. 字段双向 Diff: 检查姓名与岗位是否 1:1 映射
        3. 业务红线: 检查是否存在残留预填标记与违规内容
        """
        violations: List[str] = []
        exit_code = 0

        total_source = len(source_data)
        total_target = len(target_extracted)

        # --- 一检: 基数对撞 ---
        if total_source != total_target:
            violations.append(
                f"[一检失败] 基数不匹配: 源名单共有 {total_source} 项，目标文档解析出 {total_target} 项"
            )
            exit_code = 1
            return TripleCheckReport(
                is_passed=False,
                exit_code=exit_code,
                total_source=total_source,
                total_target=total_target,
                violations=violations
            )

        # --- 二检: 字段双向 Diff ---
        target_map = {item.get(name_key, "").strip(): item for item in target_extracted}
        
        for src in source_data:
            s_name = src.get(name_key, "").strip()
            s_post = src.get(post_key, "").strip() if post_key in src else None

            if s_name not in target_map:
                violations.append(f"[二检失败] 源人员 [{s_name}] 未在目标文档中找到匹配记录 (可能被截断或错别字)")
                exit_code = 2
            else:
                t_item = target_map[s_name]
                if s_post and post_key in t_item:
                    t_post = t_item.get(post_key, "").strip()
                    if s_post != t_post:
                        violations.append(
                            f"[二检失败] 人员 [{s_name}] 岗位不匹配: 源数据为 '{s_post}'，目标文档为 '{t_post}'"
                        )
                        exit_code = 2

        if exit_code == 2:
            return TripleCheckReport(
                is_passed=False,
                exit_code=exit_code,
                total_source=total_source,
                total_target=total_target,
                violations=violations
            )

        # --- 三检: 业务合规红线与留白 ---
        for item in target_extracted:
            item_name = item.get(name_key, "未知人员")
            # 检查预填勾选是否未清洗
            if item.get("has_prefilled", False):
                violations.append(f"[三检失败] 人员 [{item_name}] 考核表中存在未清洗的预填标记 (如 ☑/✔)")
                exit_code = 3
            # 检查是否有未授权的草稿评语残留
            if item.get("has_dirty_comment", False):
                violations.append(f"[三检失败] 人员 [{item_name}] 考核评语栏存在未清空的草稿痕迹")
                exit_code = 3

        if exit_code == 3:
            return TripleCheckReport(
                is_passed=False,
                exit_code=exit_code,
                total_source=total_source,
                total_target=total_target,
                violations=violations
            )

        return TripleCheckReport(
            is_passed=True,
            exit_code=0,
            total_source=total_source,
            total_target=total_target,
            violations=[]
        )

    def mutate_docx_inplace_xml(
        self,
        docx_path: str,
        output_path: str,
        replacements: Dict[str, str],
        sanitize_marks: bool = True
    ) -> bool:
        """
        基于纯标准库 zipfile 对 docx 进行微创就地解压修改与回打包，
        100% 保持原有 styles.xml, document.xml.rels, settings.xml 与节属性不变。
        """
        if not os.path.exists(docx_path):
            raise FileNotFoundError(f"源 docx 文件不存在: {docx_path}")

        temp_extract = docx_path + ".tmp_extract"
        try:
            if os.path.exists(temp_extract):
                shutil.rmtree(temp_extract, ignore_errors=True)
            
            with zipfile.ZipFile(docx_path, 'r') as zf:
                zf.extractall(temp_extract)

            doc_xml_path = os.path.join(temp_extract, "word", "document.xml")
            if os.path.exists(doc_xml_path):
                with open(doc_xml_path, 'r', encoding='utf-8') as f:
                    content = f.read()

                for k, v in replacements.items():
                    content = content.replace(k, v)

                if sanitize_marks:
                    content = self.sanitize_text_marks(content)

                with open(doc_xml_path, 'w', encoding='utf-8') as f:
                    f.write(content)

            # 打包回目标 docx
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf_out:
                for root, _, files in os.walk(temp_extract):
                    for file in files:
                        abs_file = os.path.join(root, file)
                        rel_file = os.path.relpath(abs_file, temp_extract)
                        zf_out.write(abs_file, rel_file)

            return True
        finally:
            if os.path.exists(temp_extract):
                shutil.rmtree(temp_extract, ignore_errors=True)
