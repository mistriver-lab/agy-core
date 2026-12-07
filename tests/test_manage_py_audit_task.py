# -*- coding: utf-8 -*-
"""
Tests for manage.py audit-task & experts integration
验证多角色专家智囊团本地控制台下沉 (manage.py audit-task / experts) 与工件自动归档
"""
import os
import sys
import json
import shutil
import tempfile
import subprocess
import unittest
from pathlib import Path

from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE
from agy_builder.expert_engine import ExpertRegistry, DeliberationEngine, DomainType


class TestManagePyAuditTask(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="test_audit_task_")
        self.app_dir = Path(self.temp_dir)
        self.manage_py = self.app_dir / "manage.py"
        with open(self.manage_py, "w", encoding="utf-8") as f:
            f.write(MANAGE_PY_TEMPLATE)

        # 初始化测试专家库
        test_experts = [
            {
                "expert_id": "safety_inspector",
                "name": "专职安全监理工程师",
                "tension_axis": "合规与红线防御轴",
                "scope": "卡控南网安规红线与有限空间作业票",
                "veto_rules": ["有限空间未做气体检测一票否决"]
            },
            {
                "expert_id": "site_foreman",
                "name": "现场施工总工长",
                "tension_axis": "实操与工艺实施轴",
                "scope": "现场机械进出场与顶管穿越排渣",
                "veto_rules": ["机械回转半径不足且未设防倾覆垫板一票否决"]
            }
        ]
        ExpertRegistry.init_experts(self.app_dir, test_experts)

    def tearDown(self):
        try:
            shutil.rmtree(self.temp_dir, ignore_errors=True)
        except OSError:
            pass

    def test_01_manage_py_template_has_audit_task_and_experts_choices(self):
        """测试 manage.py 模板注册了 audit-task 与 experts 子命令"""
        self.assertIn("audit-task", MANAGE_PY_TEMPLATE)
        self.assertIn("experts", MANAGE_PY_TEMPLATE)

    def test_02_manage_py_experts_command(self):
        """测试在业务应用中执行 python manage.py experts 能正确列出专家委员会名录"""
        cmd = [sys.executable, str(self.manage_py), "experts"]
        proc = subprocess.run(cmd, cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"manage.py experts 失败: {proc.stderr}")
        self.assertIn("专家委员会", proc.stdout)
        self.assertIn("专职安全监理工程师", proc.stdout)
        self.assertIn("现场施工总工长", proc.stdout)
        self.assertIn("合规与红线防御轴", proc.stdout)

    def test_03_manage_py_audit_task_execution_and_artifact_generation(self):
        """测试执行 manage.py audit-task 能够执行盲审并在 artifacts/ 生成报告"""
        topic = "N43终端塔进线电缆顶管穿越公路专项施工方案"
        cmd = [sys.executable, str(self.manage_py), "audit-task", topic, "--force"]
        proc = subprocess.run(cmd, cwd=str(self.app_dir), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"manage.py audit-task 失败: {proc.stderr}")
        self.assertIn("专家智囊团联合审查", proc.stdout)
        self.assertIn("专职安全监理工程师", proc.stdout)
        self.assertIn("一票否决", proc.stdout)

        # 断言生成了 artifacts/ 评审工件
        artifacts_dir = self.app_dir / "artifacts"
        self.assertTrue(artifacts_dir.exists(), "artifacts 目录未创建")
        reports = list(artifacts_dir.glob("audit_task_*.md"))
        self.assertGreaterEqual(len(reports), 1, "未在 artifacts/ 生成 audit_task_*.md 报告工件")
        report_content = reports[0].read_text(encoding="utf-8")
        self.assertIn(topic, report_content)
        self.assertIn("决策分叉", report_content)

    def test_04_gatekeeper_audit_task_cli(self):
        """测试母港 gatekeeper audit-task 能够跨工程调用审查"""
        from agy_builder import gatekeeper
        import io
        from contextlib import redirect_stdout

        buf = io.StringIO()
        with redirect_stdout(buf):
            ret = gatekeeper.main(["audit-task", "深基坑降水开挖方案", "--target", str(self.app_dir), "--force"])
        out = buf.getvalue()
        self.assertEqual(ret, 0)
        self.assertIn("专家智囊团联合审查", out)


if __name__ == "__main__":
    unittest.main()
