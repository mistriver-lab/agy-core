r"""
tests/test_rule_budget.py
规则预算与去重门禁 (SPEC-Rule-Budget & Deduplication Gate)

自动化物理断言：
1. 字符数预算：
   - 本工程 .agents/rules/ 下所有 .md 文件总字符数 <= 1,800 字符（硬断言）；
   - 全局 ~/.gemini/config/rules/ 下所有 .md 文件总字符数 <= 4,000 字符（硬断言，不存在则 skip）；
2. 去重校验：
   - 本工程规则文件不得出现与全局规则文件逐字相同且长度 >= 80 字符的代码块或段落；
   - 本工程规则文件的二级标题（## 开头）不得与全局规则文件的二级标题重合；
3. 禁止具体模型名：
   - 本工程 .agents/rules/ 下所有规则文件中不得出现具体模型名（正则：r"(?i)\b(gemini\s*\d|claude|gpt|opus|sonnet|deepseek|qwen)\b"）；
4. 快车道数字一致性：
   - 扫描本工程规则文件中关于快车道工具调用次数的限制数字，只能有一个取值（若只引用全局则通过）。
"""

import os
import re
import sys
import unittest
from pathlib import Path
from typing import List, Set, Tuple
import pytest

pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_RULES_DIR = PROJECT_ROOT / ".agents" / "rules"
GLOBAL_RULES_DIR = Path.home() / ".gemini" / "config" / "rules"

LOCAL_RULES_MAX_CHARS = 1800
GLOBAL_RULES_MAX_CHARS = 4000  # 硬断言上限
FORBIDDEN_MODEL_PATTERN = re.compile(r"(?i)\b(gemini\s*\d|claude|gpt|opus|sonnet|deepseek|qwen)\b")
FAST_TRACK_EXPECTED_LIMIT = 6


def get_rule_files(directory: Path) -> List[Path]:
    """获取指定目录下所有 .md 规则文件"""
    if not directory.exists():
        return []
    return sorted(list(directory.glob("*.md")))


def extract_paragraphs_and_blocks(content: str) -> List[str]:
    """提取 Markdown 文档中的代码块与段落"""
    blocks = []
    # 1. 提取所有代码块
    code_blocks = re.findall(r'```[\s\S]*?```', content)
    for cb in code_blocks:
        blocks.append(cb.strip())

    # 2. 剥离代码块后按双换行切分普通段落
    content_no_code = re.sub(r'```[\s\S]*?```', '', content)
    paragraphs = re.split(r'\n\s*\n', content_no_code)
    for p in paragraphs:
        p_clean = p.strip()
        if p_clean:
            blocks.append(p_clean)

    return blocks


def extract_h2_headings(content: str) -> Set[str]:
    """提取 Markdown 中所有二级标题文本（去除前导 ## 与两端空白）"""
    headings = set()
    for match in re.finditer(r'^##\s+(.+)$', content, re.MULTILINE):
        h_text = match.group(1).strip()
        if h_text:
            headings.add(h_text)
    return headings


def check_content_duplication(local_text: str, global_text: str, min_len: int = 80) -> List[str]:
    """检测 local_text 中是否存在长度 >= min_len 且在 global_text 中逐字相同的段落或代码块"""
    duplications = []
    blocks = extract_paragraphs_and_blocks(local_text)
    for block in blocks:
        if len(block) >= min_len and block in global_text:
            duplications.append(
                f"发现逐字重复段落 (长度: {len(block)} 字符):\n'{block[:120]}...'"
            )
    return duplications


def check_forbidden_models_in_text(text: str, filename: str = "") -> List[str]:
    """检查文本中是否包含被禁止的具体模型名"""
    errors = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        matches = FORBIDDEN_MODEL_PATTERN.findall(line)
        if matches:
            errors.append(
                f"[{filename}:L{line_no}] 包含禁止的具体模型名: {matches} -> '{line.strip()}'"
            )
    return errors


def extract_fast_track_tool_limits(text: str) -> List[int]:
    """
    扫描文本中关于快车道工具调用次数的限制数字。
    例如匹配：
    '快车道...工具调用...<= 6 次'
    '普通工具调用 <= 6 次'
    """
    found_limits = []
    pattern1 = re.compile(r'快车道[^\n]*?工具调用[^\n]*?(?:<=|≤|<|不超过|=)?\s*(\d+)\s*次?', re.IGNORECASE)
    for m in pattern1.finditer(text):
        found_limits.append(int(m.group(1)))

    pattern2 = re.compile(r'(?:普通)?工具调用[^\n]*?(?:<=|≤|<|不超过|=)?\s*(\d+)\s*次', re.IGNORECASE)
    for line in text.splitlines():
        if "快车道" in line:
            for m in pattern2.finditer(line):
                val = int(m.group(1))
                if val not in found_limits:
                    found_limits.append(val)

    return found_limits


class TestRuleBudget(unittest.TestCase):
    """规则预算与去重门禁测试"""

    def test_local_rules_character_budget(self):
        """1.1 本工程 .agents/rules/ 下所有 .md 文件总字符数 <= 1,800 字符 (硬断言)"""
        local_files = get_rule_files(LOCAL_RULES_DIR)
        self.assertGreater(len(local_files), 0, f"本工程规则目录不存在或无规则文件: {LOCAL_RULES_DIR}")

        file_breakdown = {}
        total_chars = 0
        for f in local_files:
            text = f.read_text(encoding="utf-8", errors="replace")
            char_count = len(text)
            file_breakdown[f.name] = char_count
            total_chars += char_count

        self.assertLessEqual(
            total_chars,
            LOCAL_RULES_MAX_CHARS,
            f"本工程规则总字符数 ({total_chars}) 超出预算上限 ({LOCAL_RULES_MAX_CHARS})！明细: {file_breakdown}"
        )

    def test_global_rules_character_budget(self):
        """1.2 全局 ~/.gemini/config/rules/ 下所有 .md 文件总字符数 <= 4,000 字符 (硬断言)"""
        if not GLOBAL_RULES_DIR.exists():
            self.skipTest(f"全局规则目录不存在，安全跳过: {GLOBAL_RULES_DIR}")

        global_files = get_rule_files(GLOBAL_RULES_DIR)
        if not global_files:
            self.skipTest(f"全局规则目录下无 .md 文件: {GLOBAL_RULES_DIR}")

        file_breakdown = {}
        total_chars = 0
        for f in global_files:
            text = f.read_text(encoding="utf-8", errors="replace")
            char_count = len(text)
            file_breakdown[f.name] = char_count
            total_chars += char_count

        self.assertLessEqual(
            total_chars,
            GLOBAL_RULES_MAX_CHARS,
            f"全局规则总字符数 ({total_chars}) 超出预算上限 ({GLOBAL_RULES_MAX_CHARS})！明细: {file_breakdown}"
        )

    def test_no_exact_paragraph_duplication_with_global(self):
        """2.1 本工程规则文件不得出现与全局规则文件逐字相同且长度 >= 80 字符的代码块或段落"""
        if not GLOBAL_RULES_DIR.exists():
            self.skipTest(f"全局规则目录不存在，安全跳过: {GLOBAL_RULES_DIR}")

        global_files = get_rule_files(GLOBAL_RULES_DIR)
        combined_global_text = "\n\n".join(
            f.read_text(encoding="utf-8", errors="replace") for f in global_files
        )

        local_files = get_rule_files(LOCAL_RULES_DIR)
        errors = []
        for lf in local_files:
            local_text = lf.read_text(encoding="utf-8", errors="replace")
            dups = check_content_duplication(local_text, combined_global_text, min_len=80)
            for d in dups:
                errors.append(f"[{lf.name}] {d}")

        self.assertEqual(
            len(errors), 0,
            f"本工程规则中发现与全局规则逐字重复的超长段落 (>= 80 字符):\n" + "\n".join(errors)
        )

    def test_no_h2_heading_duplication_with_global(self):
        """2.2 本工程规则文件的二级标题（## 开头）不得与全局规则文件的二级标题重合"""
        if not GLOBAL_RULES_DIR.exists():
            self.skipTest(f"全局规则目录不存在，安全跳过: {GLOBAL_RULES_DIR}")

        global_h2s = set()
        for gf in get_rule_files(GLOBAL_RULES_DIR):
            text = gf.read_text(encoding="utf-8", errors="replace")
            global_h2s.update(extract_h2_headings(text))

        local_files = get_rule_files(LOCAL_RULES_DIR)
        duplicated_h2s = []
        for lf in local_files:
            text = lf.read_text(encoding="utf-8", errors="replace")
            local_h2s = extract_h2_headings(text)
            overlap = local_h2s.intersection(global_h2s)
            if overlap:
                duplicated_h2s.append(f"[{lf.name}] 重合二级标题: {overlap}")

        self.assertEqual(
            len(duplicated_h2s), 0,
            f"本工程规则文件二级标题与全局规则二级标题重合:\n" + "\n".join(duplicated_h2s)
        )

    def test_no_forbidden_model_names_in_local_rules(self):
        """3.1 本工程 .agents/rules/ 下所有规则文件中不得出现具体模型名"""
        local_files = get_rule_files(LOCAL_RULES_DIR)
        all_errors = []
        for lf in local_files:
            text = lf.read_text(encoding="utf-8", errors="replace")
            errors = check_forbidden_models_in_text(text, filename=lf.name)
            all_errors.extend(errors)

        self.assertEqual(
            len(all_errors), 0,
            f"本工程规则中检测到禁止的具体模型名:\n" + "\n".join(all_errors)
        )

    def test_no_forbidden_model_names_in_global_rules(self):
        """3.2 全局 ~/.gemini/config/rules/ 下所有规则文件中不得出现具体模型名"""
        if not GLOBAL_RULES_DIR.exists():
            self.skipTest(f"全局规则目录不存在，安全跳过: {GLOBAL_RULES_DIR}")

        global_files = get_rule_files(GLOBAL_RULES_DIR)
        if not global_files:
            self.skipTest(f"全局规则目录下无 .md 文件: {GLOBAL_RULES_DIR}")

        all_errors = []
        for gf in global_files:
            text = gf.read_text(encoding="utf-8", errors="replace")
            errors = check_forbidden_models_in_text(text, filename=gf.name)
            all_errors.extend(errors)

        self.assertEqual(
            len(all_errors), 0,
            f"全局规则中检测到禁止的具体模型名:\n" + "\n".join(all_errors)
        )

    def test_fast_track_tool_call_limit_consistency(self):
        """4. 扫描本工程及全局规则文件中关于快车道工具调用次数的限制数字，只能有一个取值（若只引用全局则通过）"""
        all_files = list(get_rule_files(LOCAL_RULES_DIR))
        if GLOBAL_RULES_DIR.exists():
            all_files.extend(get_rule_files(GLOBAL_RULES_DIR))

        all_limits = []
        scanned_files = []

        for f in all_files:
            text = f.read_text(encoding="utf-8", errors="replace")
            limits = extract_fast_track_tool_limits(text)
            if limits:
                all_limits.extend(limits)
                scanned_files.append((f.name, limits))

        unique_limits = set(all_limits)
        if len(unique_limits) > 1:
            self.fail(
                f"快车道工具调用限制数字出现多个不同取值: {unique_limits} (扫描记录: {scanned_files})"
            )
        elif len(unique_limits) == 1:
            self.assertEqual(
                list(unique_limits)[0], FAST_TRACK_EXPECTED_LIMIT,
                f"快车道工具调用限制数字必须统一为 {FAST_TRACK_EXPECTED_LIMIT}，发现不一致数字: {list(unique_limits)[0]}"
            )
        # 若 len(unique_limits) == 0，说明未显式书写数字、只引用全局 AGY_OS，直接通过

    def test_negative_mock_rule_budget_violations_are_caught(self):
        """反例单测：构造含超预算、逐字重复、禁止模型名、冲突数字的伪造文本，验证门禁准确拦截"""
        # 1. 验证禁止模型名拦截
        mock_model_text = "轻量任务派发给 gemini-3.8 运行，高难直通 claude 4 或 gpt-4"
        errs = check_forbidden_models_in_text(mock_model_text, "mock_rules.md")
        self.assertGreaterEqual(len(errs), 1, "必须准确拦截包含具体模型名的行")

        # 2. 验证逐字重复检测 (>= 80 字符)
        mock_dup_block = "A" * 90
        dups = check_content_duplication(mock_dup_block, "Prefix " + mock_dup_block + " Suffix", min_len=80)
        self.assertEqual(len(dups), 1, "必须准确捕获 >= 80 字符的逐字重复块")

        # 3. 验证快车道限制数字检测捕获冲突 (如 15)
        mock_conflict_text = "快车道直通：单轮工具调用允许 15 次完成"
        limits = extract_fast_track_tool_limits(mock_conflict_text)
        self.assertIn(15, limits, "必须准确提取快车道工具调用次数数字")

    def test_frontend_design_contract_antislop_and_glob_trigger(self):
        """验证前端视觉契约保持按需 glob 触发，且包含 Anti-Slop 量化负面清单"""
        contract_path = LOCAL_RULES_DIR / "frontend_design_contract.md"
        self.assertTrue(contract_path.exists(), f"前端视觉契约不存在: {contract_path}")
        text = contract_path.read_text(encoding="utf-8")
        self.assertIn("trigger: glob", text, "前端视觉契约必须保持 trigger: glob 以免膨胀常驻启动预算")
        for marker in ("pill badges", "eyebrow", "嵌套卡片", "transition: all", "截图"):
            self.assertIn(marker, text, f"前端视觉契约缺少关键 Anti-Slop/自检条目: {marker}")


if __name__ == "__main__":
    unittest.main()
