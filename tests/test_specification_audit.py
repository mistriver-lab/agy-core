# -*- coding: utf-8 -*-
"""
反重力全生命周期工程规范审计器与本地控制台联动验证测试 (先红后绿)
严格践行“验证测试后再实施”铁律：
1. 验证规范审计器针对不合规项目的精准拦截与缺陷识别能力
2. 验证规范审计器针对合规项目 (如当前母港) 的满分评定
3. 验证本地控制台 manage.py spec 纯标准库独立子进程执行能力
4. 验证私有沙箱隔离与零代码侵入
"""
import os
import sys
import json
import shutil
import tempfile
import unittest
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class TestSpecificationAuditAndVerification(unittest.TestCase):
    """规范合规审计与本地命令验证测试集"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_spec_test_")
        self.sandbox = Path(self.test_dir)

    def tearDown(self):
        try:
            shutil.rmtree(self.test_dir, ignore_errors=True)
        except OSError:
            pass

    def test_01_auditor_detects_non_compliant_project(self):
        """测试 1: 规范审计器必须能敏锐识别残缺/裸奔的不合规工程并给出精准缺陷列表"""
        from agy_builder.gatekeeper import SpecAuditor

        # 创建一个空项目 (缺少冒烟、缺少快照、缺少 manage.py、代码包含静默吞噬)
        bad_app = self.sandbox / "BadApp"
        bad_app.mkdir()
        bad_code = bad_app / "broken.py"
        bad_code.write_text("try:\n    1/0\nexcept:\n    pass\n", encoding="utf-8")

        report = SpecAuditor.audit_project(bad_app)

        self.assertFalse(report["compliant"], "残缺工程不得被判定为合规")
        self.assertLess(report["score"], 60, "残缺工程得分必须低于 60 分")
        self.assertIn("missing_smoke", report["violations"])
        self.assertIn("missing_snapshot", report["violations"])
        self.assertIn("silent_exception_swallowing", report["violations"])

    def test_02_auditor_verifies_compliant_mother_ship(self):
        """测试 2: 规范审计器对合规项目 (当前母港) 评定应达到高分/满绿"""
        from agy_builder.gatekeeper import SpecAuditor

        report = SpecAuditor.audit_project(PROJECT_ROOT)

        self.assertTrue(report["compliant"], "当前母港必须达到合规标准")
        self.assertGreaterEqual(report["score"], 90, "母港规范合规得分必须 >= 90")
        self.assertTrue(report["checks"]["spec_available"])
        self.assertTrue(report["checks"]["smoke_present"])
        self.assertTrue(report["checks"]["anti_hypocrisy_clean"])

    def test_03_manage_py_spec_execution_smoke(self):
        """测试 3: 验证 embedded_manager 模板生成的 manage.py 具备 spec 子命令且真机执行成功"""
        from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE

        # 检查模板文本中是否包含 spec 相关的 action 声明
        self.assertIn('"spec"', MANAGE_PY_TEMPLATE, "manage.py 模板必须包含 spec 动作指令")

        # 在沙箱中放置带有模板的真实 manage.py 并真机运行
        app_dir = self.sandbox / "TestApp"
        app_dir.mkdir()
        manage_file = app_dir / "manage.py"
        manage_file.write_text(MANAGE_PY_TEMPLATE, encoding="utf-8")

        res = subprocess.run(
            [sys.executable, str(manage_file), "spec"],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
            encoding="utf-8"
        )
        self.assertEqual(res.returncode, 0, f"manage.py spec 执行失败: {res.stderr}")
        self.assertIn("反重力智能体全生命周期研发与工程治理宪章", res.stdout)
        self.assertIn("五大工程支柱", res.stdout)


if __name__ == "__main__":
    unittest.main()
