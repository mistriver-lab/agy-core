# -*- coding: utf-8 -*-
"""
tests/test_rule_size_gate.py
测试规则预算与 24KB 物理防截断门禁 (SPEC-35)
验证单规则文件严格 < 24000 字节，防止 Antigravity 底层在行边界静默截断。
"""
import os
import tempfile
import unittest
from pathlib import Path
import pytest

from agy_builder.lean_gates import RuleBudgetAuditor, RuleBudgetResult

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_RULES_DIR = PROJECT_ROOT / ".agents" / "rules"
GLOBAL_RULES_DIR = Path.home() / ".gemini" / "config" / "rules"


class TestRuleSizeGate(unittest.TestCase):
    def setUp(self):
        self.auditor = RuleBudgetAuditor()

    def test_real_workspace_and_global_rules_are_under_24kb(self):
        """真机测试：当前工程与全局规则均必须严格 < 24000 字节"""
        # 1. 本工程规则测试
        if LOCAL_RULES_DIR.exists():
            results = self.auditor.audit_directory(LOCAL_RULES_DIR)
            self.assertGreater(len(results), 0, "工程规则目录中应至少包含规则文件")
            for r in results:
                self.assertTrue(r.is_valid)
                self.assertLess(r.size_bytes, 24000)

        # 2. 全局规则测试
        if GLOBAL_RULES_DIR.exists():
            global_results = self.auditor.audit_directory(GLOBAL_RULES_DIR)
            for r in global_results:
                self.assertTrue(r.is_valid)
                self.assertLess(r.size_bytes, 24000)

    def test_mock_oversized_rule_file_raises_assertion_error(self):
        """反例测试：模拟 > 24KB (如 25000 字节) 规则文件，必须被物理拦截并抛出 AssertionError"""
        with tempfile.NamedTemporaryFile("w+", encoding="utf-8", delete=False, suffix=".md") as tmp:
            tmp.write("# 超大规则测试\n" + ("x" * 25000))
            tmp_path = Path(tmp.name)

        try:
            with self.assertRaises(AssertionError) as ctx:
                self.auditor.audit_rule_file(tmp_path)
            self.assertIn("规则截断门禁拦截", str(ctx.exception))
            self.assertIn("24000", str(ctx.exception))
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    def test_boundary_size_gate(self):
        """边界测试：23999 字节放行，24000 字节拦截 (严格 < 24000)"""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            p_valid = tmpdir_path / "valid.md"
            p_edge = tmpdir_path / "edge_24000.md"

            # 23999 bytes
            p_valid.write_bytes(b"a" * 23999)
            res_valid = self.auditor.audit_rule_file(p_valid)
            self.assertTrue(res_valid.is_valid)
            self.assertEqual(res_valid.size_bytes, 23999)

            # 24000 bytes (达到截断红线)
            p_edge.write_bytes(b"b" * 24000)
            with self.assertRaises(AssertionError):
                self.auditor.audit_rule_file(p_edge)

            # raise_on_violation=False 模式
            res_edge = self.auditor.audit_rule_file(p_edge, raise_on_violation=False)
            self.assertFalse(res_edge.is_valid)
            self.assertEqual(res_edge.size_bytes, 24000)

    def test_audit_directory_with_mixed_files(self):
        """测试目录扫描模式支持混合合规与违规文件检测"""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            (tmpdir_path / "sub1.md").write_bytes(b"ok" * 100)
            (tmpdir_path / "sub2.md").write_bytes(b"oversized" * 3000)  # 27000 bytes

            # 默认 raise_on_violation=True 拦截
            with self.assertRaises(AssertionError):
                self.auditor.audit_directory(tmpdir_path)

            # raise_on_violation=False 模式收集明细
            results = self.auditor.audit_directory(tmpdir_path, raise_on_violation=False)
            self.assertEqual(len(results), 2)
            valid_map = {Path(r.file_path).name: r.is_valid for r in results}
            self.assertTrue(valid_map["sub1.md"])
            self.assertFalse(valid_map["sub2.md"])


if __name__ == "__main__":
    unittest.main()
