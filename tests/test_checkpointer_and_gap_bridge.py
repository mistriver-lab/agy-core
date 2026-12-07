"""
Antigravity 2.0 Project Builder - Checkpointer & Gap Bridge Integration Tests
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

import agy
from agy_builder.checkpointer import IncrementalCheckpointer

class TestCheckpointerAndGapBridge(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_cp_test_")
        self.project_path = Path(self.test_dir)
        (self.project_path / ".agents").mkdir(parents=True, exist_ok=True)
        (self.project_path / "STATE.md").write_text(
            "# 🧭 STATE.md\n## 🎯 当前核心推进焦点\n`【测试推进】验证 Checkpointer`\n",
            encoding="utf-8"
        )

    def tearDown(self):
        if self.project_path.exists():
            shutil.rmtree(self.project_path, ignore_errors=True)

    def test_checkpointer_put_and_get(self):
        cp_mgr = IncrementalCheckpointer(storage_dir=self.project_path / "cp_db")
        
        # 保存 step 0
        state_0 = {"chapter": 1, "characters": ["李逍遥"], "inventory": ["木剑"]}
        cp_id_0 = cp_mgr.put("thread_hero", state_0, metadata={"action": "初始状态"})
        self.assertTrue(cp_id_0.startswith("cp_"))

        # 保存 step 1
        state_1 = {"chapter": 2, "characters": ["李逍遥", "赵灵儿"], "inventory": ["木剑", "仙灵丹"]}
        cp_id_1 = cp_mgr.put("thread_hero", state_1, metadata={"action": "结识赵灵儿"})

        # 获取最新
        latest = cp_mgr.get("thread_hero", "latest")
        self.assertIsNotNone(latest)
        self.assertEqual(latest["step"], 1)
        self.assertEqual(latest["parent_id"], cp_id_0)
        self.assertIn("赵灵儿", latest["state"]["characters"])

        # 时间旅行检索 step 0
        past = cp_mgr.get("thread_hero", cp_id_0)
        self.assertIsNotNone(past)
        self.assertEqual(past["step"], 0)
        self.assertEqual(past["state"]["characters"], ["李逍遥"])

    def test_checkpointer_history_and_diff(self):
        cp_mgr = IncrementalCheckpointer(storage_dir=self.project_path / "cp_db")
        cp_1 = cp_mgr.put("task_x", {"count": 10, "status": "init"})
        cp_2 = cp_mgr.put("task_x", {"count": 20, "status": "running", "new_tag": "ok"})

        hist = cp_mgr.list_history("task_x")
        self.assertEqual(len(hist), 2)
        self.assertEqual(hist[0]["checkpoint_id"], cp_2)

        diff_res = cp_mgr.diff("task_x", cp_1, cp_2)
        self.assertIn("new_tag", diff_res["added_keys"])
        self.assertEqual(diff_res["changed_keys"]["count"]["from"], 10)
        self.assertEqual(diff_res["changed_keys"]["count"]["to"], 20)

    def test_checkpointer_prune(self):
        cp_mgr = IncrementalCheckpointer(storage_dir=self.project_path / "cp_db")
        for i in range(5):
            cp_mgr.put("task_prune", {"val": i})
        
        pruned_count = cp_mgr.prune("task_prune", keep=2)
        self.assertEqual(pruned_count, 3)
        rem = cp_mgr.list_history("task_prune")
        self.assertEqual(len(rem), 2)

    def test_global_agy_checkpoint_and_restore(self):
        # 测试系统 API 调用
        thread_name = f"test_global_thread_{os.getpid()}"
        cp_id = agy.checkpoint(thread_name, {"phase": "draft", "word_count": 3000})
        self.assertTrue(cp_id.startswith("cp_"))

        res = agy.restore(thread_name)
        self.assertIsNotNone(res)
        self.assertEqual(res["state"]["phase"], "draft")
        self.assertEqual(res["state"]["word_count"], 3000)

    def test_agy_submit_gap_and_retro(self):
        res = agy.submit_gap(
            title="缺失网文高潮断章分词器",
            description="第20章断章点偏离卡点，建议接入节奏分析",
            severity="HIGH",
            project_path=str(self.project_path)
        )
        self.assertTrue(res["success"])
        self.assertTrue(Path(res["local_file"]).exists())
        self.assertTrue(Path(res["bus_file"]).exists())

        # 运行 retro 验证能否识别出该痛点
        retro_res = agy.retro(project_path=str(self.project_path), hours=24, save_artifact=False)
        self.assertIn("benchmarks", retro_res)
        titles = [b["gap"]["title"] for b in retro_res["benchmarks"]]
        self.assertTrue(any("缺失网文高潮断章分词器" in t for t in titles))

if __name__ == "__main__":
    unittest.main()
