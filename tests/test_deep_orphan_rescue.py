# -*- coding: utf-8 -*-
"""
深度递归孤儿资产安全隔离箱与常态化资产找回自动化测试 (Deep Recursive Orphan Rescue & Recovery)
严格遵循实证先行 (先红后绿 TDD)：
1. 验证深层子目录 (如 chapters/sub/draft.txt) 在回退时绝不被 rmtree 抹杀，必须递归安全转移至 .orphaned_rescue；
2. 验证生成结构化救援清单 (meta.json)；
3. 验证通过 SnapshotManager.list_rescues 与 restore_from_rescue 实现一键无损找回；
4. 验证 top-level agy 暴露 agy.list_rescues 与 agy.restore_rescue；
5. 验证 manage.py 与 rollback.py 模板具备深度救援能力。
"""
import unittest
import tempfile
import shutil
import json
from pathlib import Path
from agy_builder.snapshot_manager import SnapshotManager
import agy


class TestDeepOrphanRescue(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_deep_rescue_")
        self.p = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_subdirectory_orphan_files_rescued_recursively_without_deletion(self):
        """测试多层子目录孤儿文件在回退时递归保全，保留相对路径并放入救援箱"""
        # 1. 创建基线工程，包含子目录 chapters/
        chapters_dir = self.p / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)
        (chapters_dir / "第01章_开端.txt").write_text("第一章正文", encoding="utf-8")
        (self.p / "main.py").write_text("print('v1')", encoding="utf-8")

        snap = SnapshotManager.create_snapshot(str(self.p), "基线版本v1")
        snap_id = snap["snapshot_id"]

        # 2. 模拟用户在此后创建了深层子目录和小说草稿 (快照中不存在)
        sub_drafts = chapters_dir / "草稿箱" / "废案"
        sub_drafts.mkdir(parents=True, exist_ok=True)
        orphan_draft = sub_drafts / "第02章_深度草稿.txt"
        orphan_draft.write_text("作者熬夜手打的珍贵草稿内容", encoding="utf-8")

        # 根目录也增加一个草稿
        root_orphan = self.p / "新大纲思路.md"
        root_orphan.write_text("大纲灵感碎片", encoding="utf-8")

        # 3. 执行回退到 snap_id
        res = SnapshotManager.restore_snapshot(str(self.p), snap_id)
        self.assertTrue(res.get("success", False))

        # 4. 验证基线状态已恢复
        self.assertTrue((chapters_dir / "第01章_开端.txt").exists())
        self.assertFalse(orphan_draft.exists(), "孤儿草稿已从主工程安全移出")

        # 5. 核心断言：孤儿草稿必须完整保存在 .orphaned_rescue 且相对路径保持一致！
        rescue_root = self.p / ".agents" / ".snapshots" / ".orphaned_rescue"
        self.assertTrue(rescue_root.exists(), "救援箱根目录必须存在")

        sessions = list(rescue_root.iterdir())
        self.assertGreaterEqual(len(sessions), 1, "必须至少记录一次救援会话")
        latest_session = sorted(sessions, key=lambda s: s.name)[-1]

        # 检查多层子目录文件是否完整保留
        rescued_draft = latest_session / "chapters" / "草稿箱" / "废案" / "第02章_深度草稿.txt"
        self.assertTrue(rescued_draft.exists(), f"深层孤儿草稿必须存在于救援箱: {rescued_draft}")
        self.assertEqual(rescued_draft.read_text(encoding="utf-8"), "作者熬夜手打的珍贵草稿内容")

        # 检查根目录孤儿文件
        rescued_root = latest_session / "新大纲思路.md"
        self.assertTrue(rescued_root.exists(), f"根目录孤儿必须存在于救援箱: {rescued_root}")

        # 检查救援清单 meta.json
        meta_file = latest_session / "meta.json"
        self.assertTrue(meta_file.exists(), "救援会话必须具备元数据清单 meta.json")
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        self.assertGreaterEqual(meta.get("rescued_count", 0), 2)

    def test_02_list_and_restore_from_rescue(self):
        """测试通过 SnapshotManager.list_rescues 与 restore_from_rescue 一键找回资产"""
        chapters_dir = self.p / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)
        (chapters_dir / "01.txt").write_text("c1", encoding="utf-8")
        snap = SnapshotManager.create_snapshot(str(self.p), "v1")

        # 新增未跟踪文件
        (chapters_dir / "important_data.csv").write_text("col1,col2\n1,2", encoding="utf-8")

        # 回退
        SnapshotManager.restore_snapshot(str(self.p), snap["snapshot_id"])

        # 此时 important_data.csv 应该在救援箱
        self.assertFalse((chapters_dir / "important_data.csv").exists())

        # 调用 list_rescues
        rescues = SnapshotManager.list_rescues(str(self.p))
        self.assertGreaterEqual(len(rescues), 1)
        session_id = rescues[0]["session_id"]
        files = rescues[0]["rescued_files"]
        file_paths = [f["relative_path"] for f in files]
        self.assertIn("chapters/important_data.csv", [p.replace("\\", "/") for p in file_paths])

        # 调用 restore_from_rescue 一键找回特定文件
        restore_res = SnapshotManager.restore_from_rescue(str(self.p), session_id, "chapters/important_data.csv")
        self.assertTrue(restore_res.get("success", False))

        # 断言文件原位恢复！
        restored_file = chapters_dir / "important_data.csv"
        self.assertTrue(restored_file.exists(), "找回的文件必须原样出现在工程中")
        self.assertEqual(restored_file.read_text(encoding="utf-8"), "col1,col2\n1,2")

    def test_03_top_level_agy_api_exposure(self):
        """测试顶层 agy 暴露 list_rescues 与 restore_rescue 苹果级 API"""
        self.assertTrue(hasattr(agy, "list_rescues"), "agy 模块必须暴露 list_rescues")
        self.assertTrue(hasattr(agy, "restore_rescue"), "agy 模块必须暴露 restore_rescue")

    def test_04_rollback_armor_script_supports_rescue(self):
        """测试 install_rollback_armor 生成的 rollback.py 自包含脚本具备深度救援与找回功能"""
        script_path = SnapshotManager.install_rollback_armor(str(self.p))
        self.assertTrue(script_path.exists())
        content = script_path.read_text(encoding="utf-8")
        self.assertIn("def list_rescues", content)
        self.assertIn("def restore_rescue", content)
        self.assertIn("rescue_box = SNAPSHOTS_DIR / \".orphaned_rescue\"", content)
        self.assertIn("action == \"rescue\"", content)
        self.assertIn("action == \"restore-rescue\"", content)

    def test_05_embedded_manager_template_supports_rescue(self):
        """测试 embedded_manager 的 MANAGE_PY_TEMPLATE 中已全量装配深度救援与找回命令"""
        from agy_builder.embedded_manager import MANAGE_PY_TEMPLATE
        self.assertIn("def do_rescue()", MANAGE_PY_TEMPLATE)
        self.assertIn("def do_restore_rescue(", MANAGE_PY_TEMPLATE)
        self.assertIn("\"rescue\", \"restore-rescue\"", MANAGE_PY_TEMPLATE)


if __name__ == "__main__":
    unittest.main()

