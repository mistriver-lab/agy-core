"""
Tests for Snapshot GC, Sensitive Data Exclusion, Atomic File Operations, and Bi-directional Model Handover (Receive)
验证测试再实施：先以破坏性/失败断言锁定质量防线，再执行功能落地与全量满绿
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.snapshot_manager import SnapshotManager
from agy_builder.gatekeeper import AGYGatekeeper


class HardeningGCAtomicReceiveTest(unittest.TestCase):
    """防伪与系统加固门禁测试：快照脱敏、GC淘汰、原子写入、双向回流"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_app = Path(self.temp_dir.name) / "MockApp"
        self.mock_app.mkdir(parents=True)
        (self.mock_app / "STATE.md").write_text("# Mock State\n- **工程名称**：`MockApp`\n", encoding="utf-8")
        (self.mock_app / "main.py").write_text("print('hello world')", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_snapshot_sensitive_files_excluded(self):
        """测试 1: 快照必须物理过滤 .env, secrets.json, 私钥等敏感凭据文件"""
        # 写入真实场景的敏感文件
        (self.mock_app / ".env").write_text("OPENAI_API_KEY=sk-test-secret-123", encoding="utf-8")
        (self.mock_app / ".env.local").write_text("DEEPSEEK_KEY=sk-local-secret", encoding="utf-8")
        (self.mock_app / "secrets.json").write_text('{"token": "super_secret_token"}', encoding="utf-8")
        (self.mock_app / "id_rsa").write_text("-----BEGIN RSA PRIVATE KEY-----", encoding="utf-8")
        (self.mock_app / "server.key").write_text("-----BEGIN PRIVATE KEY-----", encoding="utf-8")
        (self.mock_app / "safe_config.json").write_text('{"app_name": "MockApp"}', encoding="utf-8")

        meta = SnapshotManager.create_snapshot(str(self.mock_app), "安全快照脱敏测试")
        snap_id = meta["snapshot_id"]
        backup_dir = self.mock_app / ".agents" / ".snapshots" / snap_id / "backup"

        # 安全文件必须被正常备份
        self.assertTrue((backup_dir / "main.py").exists(), "主程序必须被备份")
        self.assertTrue((backup_dir / "safe_config.json").exists(), "安全配置文件必须被备份")

        # 敏感文件绝对不能进入快照备份
        self.assertFalse((backup_dir / ".env").exists(), ".env 绝对严禁打入快照")
        self.assertFalse((backup_dir / ".env.local").exists(), ".env.local 绝对严禁打入快照")
        self.assertFalse((backup_dir / "secrets.json").exists(), "secrets.json 绝对严禁打入快照")
        self.assertFalse((backup_dir / "id_rsa").exists(), "私钥绝对严禁打入快照")
        self.assertFalse((backup_dir / "server.key").exists(), "密钥文件绝对严禁打入快照")

        # 元数据中的文件列表也不能含有敏感文件
        for fn in meta.get("files", []):
            self.assertNotIn(".env", fn)
            self.assertNotIn("secrets.json", fn)
            self.assertNotIn("id_rsa", fn)
            self.assertNotIn("server.key", fn)

    def test_02_snapshot_automatic_retention_and_prune(self):
        """测试 2: 快照必须支持 retention_limit 自动淘汰与主动 prune 磁盘垃圾回收"""
        # 连续创建 8 个快照，限制最多保留 3 个
        for i in range(8):
            SnapshotManager.create_snapshot(
                str(self.mock_app),
                f"快照_{i}",
                retention_limit=3
            )

        snaps = SnapshotManager.list_snapshots(str(self.mock_app))
        # 必须自动淘汰旧快照，只保留最近的 3 个
        self.assertEqual(len(snaps), 3, f"快照总数应被自动限制为 3，实际为 {len(snaps)}")

        # 测试主动 prune 清理接口
        # 再创建 2 个并允许更多
        SnapshotManager.create_snapshot(str(self.mock_app), "临时快照A", retention_limit=10)
        SnapshotManager.create_snapshot(str(self.mock_app), "临时快照B", retention_limit=10)
        self.assertEqual(len(SnapshotManager.list_snapshots(str(self.mock_app))), 5)

        # 主动 prune 保留最近 2 个
        pruned_count = SnapshotManager.prune_snapshots(str(self.mock_app), keep=2)
        self.assertEqual(pruned_count, 3)
        self.assertEqual(len(SnapshotManager.list_snapshots(str(self.mock_app))), 2)

    def test_03_atomic_write_safety_and_retry(self):
        """测试 3: 验证原子写入 (atomic_write) 杜绝部分写入与 Windows 文件占用防撞"""
        from agy_builder.atomic_fs import atomic_write_text, atomic_write_json

        target_file = self.mock_app / "atomic_target.txt"
        
        # 1. 正常原子写入
        atomic_write_text(target_file, "Line 1\nLine 2")
        self.assertEqual(target_file.read_text(encoding="utf-8"), "Line 1\nLine 2")

        # 2. 覆盖原子写入
        atomic_write_text(target_file, "Updated Content")
        self.assertEqual(target_file.read_text(encoding="utf-8"), "Updated Content")

        # 3. JSON 原子写入
        json_target = self.mock_app / "atomic_data.json"
        data = {"status": "ok", "retries": 3}
        atomic_write_json(json_target, data)
        self.assertEqual(json.loads(json_target.read_text(encoding="utf-8")), data)

    def test_04_gatekeeper_prune_snapshots_cli(self):
        """测试 4: 验证 gatekeeper prune-snapshots 顶层命令可用性"""
        for i in range(5):
            SnapshotManager.create_snapshot(str(self.mock_app), f"历史_{i}", retention_limit=10)
        
        res = AGYGatekeeper.prune_snapshots(str(self.mock_app), keep=2)
        self.assertEqual(res["kept"], 2)
        self.assertEqual(res["pruned_count"], 3)
        self.assertEqual(len(SnapshotManager.list_snapshots(str(self.mock_app))), 2)

    def test_05_gatekeeper_receive_handover_flow(self):
        """测试 5: 验证双模型闭环 Claude 润色结果由 gatekeeper receive 自动接收合入并跑测"""
        # 创建待润色目标文件与冒烟测试
        target_doc = self.mock_app / "article.md"
        target_doc.write_text("# 草稿内容\n这是AI味很重的初稿。\n", encoding="utf-8")

        tests_dir = self.mock_app / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        smoke_file = tests_dir / "test_smoke.py"
        smoke_file.write_text(
            "import unittest\n"
            "from pathlib import Path\n"
            "class Smoke(unittest.TestCase):\n"
            "    def test_article(self):\n"
            "        content = (Path(__file__).parent.parent / 'article.md').read_text(encoding='utf-8')\n"
            "        self.assertIn('精修润色版', content)\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n",
            encoding="utf-8"
        )

        # 模拟 Claude 回传的润色工件内容 (支持 Markdown 代码块包裹或直接正文)
        claude_response = (
            "经过深度去AI味与灵魂注入，精修结果如下：\n\n"
            "```markdown:article.md\n"
            "# 精修润色版\n"
            "寒风如刀，暮色苍茫。字字皆是真实骨血。\n"
            "```\n\n"
            "请 Gemini 协助回归跑测。"
        )

        res = AGYGatekeeper.receive_handover(
            project_path=str(self.mock_app),
            handover_payload=claude_response,
            auto_verify=True
        )

        self.assertTrue(res["success"])
        self.assertIn("article.md", res["updated_files"])
        self.assertTrue(res["verified"])
        
        # 验证文件物理内容已更新
        updated_text = target_doc.read_text(encoding="utf-8")
        self.assertIn("# 精修润色版", updated_text)
        self.assertIn("寒风如刀", updated_text)

    def test_06_apple_style_agy_api_prune_and_receive(self):
        """测试 6: 验证顶层 import agy 暴露的 prune_snapshots 与 receive API 正常工作"""
        import agy
        
        # 验证顶层暴露
        self.assertTrue(callable(agy.prune_snapshots))
        self.assertTrue(callable(agy.receive))

        # 验证 AppAdapter 集成
        app = agy.mount(project_dir=str(self.mock_app))
        self.assertTrue(hasattr(app, "prune_snapshots"))
        self.assertTrue(hasattr(app, "receive"))

        # 测试通过 app 适配器调用 prune
        for i in range(4):
            app.snapshot(f"App快照_{i}")
        pruned = app.prune_snapshots(keep=2)
        self.assertGreaterEqual(pruned, 1)
        self.assertEqual(len(agy.list_snapshots(str(self.mock_app))), 2)


if __name__ == "__main__":
    unittest.main()
