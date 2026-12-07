# -*- coding: utf-8 -*-
"""
验证测试合理性与代码化陷阱防范自动化测试 (Code as Everything Pitfalls & Verification Sanity)
实证先行：
1. 验证快照回退时孤儿文件绝不物理 unlink，必须进入 .orphaned_rescue 救援箱；
2. 验证 add_feature 生成的测试绝不能是 assertTrue(True) 形式主义假测试，必须有真实模块导入与执行；
3. 验证 embedded_manager 具备防误杀隔离机制。
"""
import unittest
import tempfile
import shutil
from pathlib import Path
from agy_builder.snapshot_manager import SnapshotManager
from agy import AppAdapter
from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE


class TestCodeAsEverythingPitfalls(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_pitfalls_")
        self.p = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_rollback_preserves_user_assets_in_rescue_sandbox(self):
        """测试快照回退时用户未受管数据资产绝不物理删除，自动进入救援箱"""
        # 1. 建立初始工程状态并创建基线快照
        (self.p / "main.py").write_text("print('v1')", encoding="utf-8")
        snap = SnapshotManager.create_snapshot(str(self.p), "初始版本")
        snap_id = snap["snapshot_id"]

        # 2. 模拟用户在日常使用中新增的重要资产（如小说草稿、图纸）
        doc_asset = self.p / "终局之战大结局草稿.docx"
        doc_asset.write_text("作者心血创作内容", encoding="utf-8")
        img_asset = self.p / "配网现场实测照片.png"
        img_asset.write_text("现场图片二进制", encoding="utf-8")

        # 3. 执行回退到 snap_id
        res = SnapshotManager.restore_snapshot(str(self.p), snap_id)
        self.assertTrue(res.get("success", False) or "restored_to" in res)

        # 4. 核心断言：用户的业务资产绝对不能被 unlink 蒸发！
        # 它们应该被安全转移到了 .agents/.snapshots/.orphaned_rescue/ 目录下
        rescue_root = self.p / ".agents" / ".snapshots" / ".orphaned_rescue"
        self.assertTrue(rescue_root.exists(), "必须创建 .orphaned_rescue 救援隔离目录")

        rescued_files = [f.name for f in rescue_root.rglob("*") if f.is_file()]
        self.assertIn("终局之战大结局草稿.docx", rescued_files, "小说草稿必须被完整保存在救援箱中！")
        self.assertIn("配网现场实测照片.png", rescued_files, "实测照片必须被完整保存在救援箱中！")

    def test_02_add_feature_generates_real_import_and_execution_assertion(self):
        """测试 add_feature 拒绝 assertTrue(True) 假测试，生成真实导入与执行测试"""
        adapter = AppAdapter("test_app", self.p)
        # 初始化基础目录
        (self.p / "template_manifest.json").write_text("{}", encoding="utf-8")
        (self.p / "STATE.md").write_text("# STATE", encoding="utf-8")

        res = adapter.add_feature("novel_de_ai", category="modules", description="小说去AI味智能微调")
        self.assertTrue(res.get("success", False))

        test_path = Path(res["test_path"])
        self.assertTrue(test_path.exists())
        test_content = test_path.read_text(encoding="utf-8")

        # 核心断言：绝对严禁 assertTrue(True) 形式主义假断言
        self.assertNotIn("self.assertTrue(True)", test_content, "单测严禁包含 assertTrue(True) 形式主义假断言！")
        # 必须包含真实动态导入或实例化调用
        self.assertIn("importlib", test_content)
        self.assertIn("run()", test_content)

    def test_03_embedded_manager_template_has_orphan_rescue(self):
        """测试 embedded_manager 的 MANAGE_PY_TEMPLATE 中已装配防误杀隔离逻辑"""
        self.assertIn(".orphaned_rescue", MANAGE_PY_TEMPLATE, "manage.py 必须包含 .orphaned_rescue 机制")
        # 不应有无脑 unlink 孤儿文件的危险操作
        self.assertNotIn("cur_item.unlink(missing_ok=True)", MANAGE_PY_TEMPLATE)


if __name__ == "__main__":
    unittest.main()
