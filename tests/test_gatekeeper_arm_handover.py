"""
Tests for AGYGatekeeper arm & handover dispatching mechanisms
验证全域快照装甲铺装与跨模型剪贴板/飞地双模免人肉接力
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.gatekeeper import AGYGatekeeper
from agy_builder.snapshot_manager import SnapshotManager
from agy_builder.model_orchestrator import ModelOrchestrator

class GatekeeperArmHandoverTest(unittest.TestCase):
    """验证装甲铺装与跨模型流转"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_desktop = Path(self.temp_dir.name)
        
        # 构造模拟业务应用
        self.mock_app = self.mock_desktop / "MockNovelApp"
        self.mock_app.mkdir(parents=True)
        (self.mock_app / "STATE.md").write_text("# Mock State\n- **工程名称**：`MockNovelApp`\n", encoding="utf-8")
        (self.mock_app / "chapter1.txt").write_text("第1章 开端", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_arm_single_app(self):
        """测试为单个业务应用铺装快照与回退装甲"""
        res = SnapshotManager.arm_app(str(self.mock_app), description="单测基线装甲")
        self.assertEqual(res["app_name"], "MockNovelApp")
        self.assertTrue(res["updated_state"])
        
        # 验证快照目录存在
        snap_dir = self.mock_app / ".agents" / ".snapshots" / res["snapshot_id"]
        self.assertTrue(snap_dir.exists())
        self.assertTrue((snap_dir / "backup" / "chapter1.txt").exists())
        
        # 验证 rollback.py 装甲脚本存在
        rollback_script = self.mock_app / ".agents" / "rollback.py"
        self.assertTrue(rollback_script.exists())
        
        # 验证 STATE.md 已同步
        state_content = (self.mock_app / "STATE.md").read_text(encoding="utf-8")
        self.assertIn(res["snapshot_id"], state_content)

    def test_02_arm_all_apps_scan(self):
        """测试全域批量铺装桌面业务应用"""
        results = SnapshotManager.arm_all_apps(desktop_path=self.mock_desktop)
        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0]["app_name"], "MockNovelApp")

    def test_03_handover_dispatch_enclave_and_clipboard(self):
        """测试跨模型接力全流程分发 (飞地工件 + 剪贴板)"""
        gk = AGYGatekeeper(workspace_dir=PROJECT_ROOT)
        dispatch_res = gk.dispatch_handover(
            target_model="claude",
            target_file="chapter1.txt",
            instruction="进行灵魂精修"
        )
        self.assertIn("prompt", dispatch_res)
        self.assertIn("🎯 [反重力跨模型无缝接力 -> Claude 4.6 灵魂精修]", dispatch_res["prompt"])
        self.assertTrue(Path(dispatch_res["enclave_json"]).exists())
        self.assertTrue(Path(dispatch_res["enclave_txt"]).exists())
        
        # 验证飞地 json 数据格式
        with open(dispatch_res["enclave_json"], "r", encoding="utf-8") as f:
            data = json.load(f)
            self.assertEqual(data["data"]["target_model"], "claude")
            self.assertEqual(data["data"]["target_file"], "chapter1.txt")
    def test_04_arm_app_auto_creates_missing_state_md_and_rules(self):
        """测试对完全缺失 STATE.md 的应用执行铺装时，自动生成基线 STATE.md 与保护规则"""
        bare_app = self.mock_desktop / "BareApp"
        bare_app.mkdir(parents=True)
        (bare_app / "main.py").write_text("print('hello')", encoding="utf-8")
        
        res = SnapshotManager.arm_app(str(bare_app), description="裸奔工程基线装甲")
        self.assertTrue(res["updated_state"])
        self.assertTrue((bare_app / "STATE.md").exists())
        state_content = (bare_app / "STATE.md").read_text(encoding="utf-8")
        self.assertIn("BareApp", state_content)
        self.assertIn(res["snapshot_id"], state_content)
        # 本地不再生成冗余 TOKEN_GUARD.md（由全局底座 ~/.gemini/config/rules/TOKEN_GUARD.md 统一承载）
        self.assertFalse((bare_app / ".agents" / "rules" / "TOKEN_GUARD.md").exists())
        self.assertTrue((bare_app / ".agents" / "rules" / "GEMINI.md").exists())
    def test_05_arm_app_injects_into_virtual_environment(self):
        """测试当应用包含虚拟环境 (.venv/venv) 时，自动写入底座引用文件"""
        venv_app = self.mock_desktop / "VenvApp"
        sp_dir = venv_app / ".venv" / "Lib" / "site-packages"
        sp_dir.mkdir(parents=True)
        (venv_app / "main.py").write_text("print('venv')", encoding="utf-8")
        
        SnapshotManager.arm_app(str(venv_app), description="虚拟环境装甲铺装")
        pth_file = sp_dir / "agy_substrate.pth"
        self.assertTrue(pth_file.exists())
        content = pth_file.read_text(encoding="ascii")
        self.assertIn("import sys;", content)
        import agy_builder
        expected_root = str(Path(agy_builder.__file__).resolve().parent.parent).replace("\\", "/")
        expected_escaped = expected_root.encode("ascii", "backslashreplace").decode("ascii")
        self.assertIn(expected_escaped, content)

if __name__ == "__main__":
    unittest.main()
