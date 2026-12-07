"""
Tests for AGY Domain App Adaptation Protocol (业务应用自身适配与领域接入契约测试)
严格遵循实证先行/先红后绿原则，验证：
1. 业务 App 一行代码挂载自身上下文 (agy.mount / agy.current_app)
2. 业务 App 自身专属领域断言与合规扩展机制 (@app.on_verify)
3. 业务 App 状态快照与飞地专属通信
4. 真实外部业务工程实测调用
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import agy


class AppAdaptationProtocolTest(unittest.TestCase):
    """测试各业务应用如何以自身适配的方式引入并定制底座 API"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_app_dir = Path(self.temp_dir.name) / "MockWritingApp"
        self.mock_app_dir.mkdir(parents=True)
        (self.mock_app_dir / "STATE.md").write_text("# Mock Writing App\n", encoding="utf-8")
        (self.mock_app_dir / "main.py").write_text("print('writing')", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_mount_and_context_binding(self):
        """测试业务应用上下文挂载与元数据绑定"""
        app = agy.mount(name="手打写作台", project_dir=self.mock_app_dir, category="novel")
        self.assertEqual(app.name, "手打写作台")
        self.assertEqual(app.category, "novel")
        self.assertEqual(app.project_dir, self.mock_app_dir.resolve())

    def test_02_domain_specific_verification_adaptation(self):
        """测试业务应用自身定制领域规则扩展 (@app.on_verify)"""
        app = agy.mount(name="手打写作台", project_dir=self.mock_app_dir, category="novel")

        # 1. 注册小说专属的领域合规检查 (例如：去AI味、爽点卡点)
        mock_chapter_text = "主角冷笑一声，拔出利刃。"

        @app.on_verify
        def check_no_ai_cliches():
            # 自定义断言：不能包含 AI 经典陈词滥调
            forbidden_words = ["总而言之", "值得注意的是", "不可否认"]
            for w in forbidden_words:
                if w in mock_chapter_text:
                    return False
            return "去AI味校验通过：零模板化词汇"

        # 执行集成验证
        res = app.verify()
        self.assertTrue(res.get("domain_passed"), "领域规则应通过")
        self.assertEqual(len(res.get("domain_checks", [])), 1)
        self.assertIn("去AI味校验通过", str(res["domain_checks"][0]["detail"]))

        # 2. 注入违规内容，断言领域验证精确拦截
        @app.on_verify
        def check_tension_threshold():
            # 模拟冲突张力不足报错
            raise ValueError("第63章情节张力不足，未达付费卡点阈值")

        res_failed = app.verify()
        self.assertFalse(res_failed.get("domain_passed"), "领域规则违规应被精确拦截")
        self.assertFalse(res_failed.get("passed"))
        self.assertIn("DOMAIN CHECK FAILED", res_failed.get("badge", ""))

    def test_03_app_bus_and_snapshot(self):
        """测试基于 App 实例的快照与飞地流转自动携带 App 身份"""
        app = agy.mount(name="手打写作台", project_dir=self.mock_app_dir, category="novel")
        
        # 快照
        snap = app.snapshot("阶段性纲目确立")
        self.assertEqual(snap.get("status"), "success")

        # 投递消息，caller 自动绑定为手打写作台
        art_path = app.emit(intent="novel.outline_ready", payload={"chapter": 1})
        self.assertTrue(art_path.exists())
        self.assertIn("手打写作台", art_path.name)

        # 消费
        received = []
        app.subscribe(intent="novel.outline_ready", handler=lambda a: received.append(a), archive=True)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["caller"], "手打写作台")

    def test_04_scout_public_github_support(self):
        """测试 agy.scout 与 app.scout 公开开源与 GitHub 探针读取支持"""
        app = agy.mount(name="手打写作台", project_dir=self.mock_app_dir, category="novel")

        # 1. 顶层 agy.scout 调用
        scout_res = agy.scout("小说创作 AI 工作流", limit=2)
        self.assertIn("candidates", scout_res)
        self.assertGreater(len(scout_res["candidates"]), 0)
        top_candidate = scout_res["candidates"][0]
        self.assertIn("name", top_candidate)
        self.assertIn("stars", top_candidate)
        self.assertIn("html_url", top_candidate)

        # 2. 应用适配器 app.scout 调用
        app_scout_res = app.scout("多智能体协同流水线", limit=2)
        self.assertIn("candidates", app_scout_res)
        self.assertGreater(len(app_scout_res["candidates"]), 0)

        # 3. 详细模式 detailed=True
        detailed_res = agy.scout("终端自愈测试闭环", detailed=True)
        self.assertIn("extracted_primitives", detailed_res)
        self.assertIn("antigravity_evolution_plan", detailed_res)
        self.assertIn("archaeology_dossiers", detailed_res)

    def test_05_app_version_management_and_bump(self):
        """测试业务应用版本读取与语义化版本号代码化递增 (app.version & app.bump_version)"""
        app = agy.mount(name="手打写作台", project_dir=self.mock_app_dir, category="novel")
        self.assertEqual(app.version, "1.0.0")

        # patch bump
        new_v = app.bump_version("patch")
        self.assertEqual(new_v, "1.0.1")
        self.assertEqual(app.version, "1.0.1")

        # minor bump
        new_v = app.bump_version("minor")
        self.assertEqual(new_v, "1.1.0")

        # major bump
        new_v = app.bump_version("major")
        self.assertEqual(new_v, "2.0.0")

    def test_06_app_upgrade_success_workflow(self):
        """测试代码化自升级成功全工序闭环 (前置快照 -> 执行变更 -> 版本自增 -> 验证满绿 -> 里程碑快照)"""
        app = agy.mount(name="手打写作台", project_dir=self.mock_app_dir, category="novel")
        feature_file = self.mock_app_dir / "new_feature.py"

        def add_feature():
            feature_file.write_text("def feature(): return True\n", encoding="utf-8")

        res = app.upgrade(
            description="添加新功能组件",
            action_fn=add_feature,
            bump="minor"
        )
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("new_version"), "1.1.0")
        self.assertTrue(feature_file.exists())
        self.assertIn("pre_snapshot_id", res)
        self.assertIn("post_snapshot_id", res)

    def test_07_app_upgrade_failure_auto_rollback(self):
        """测试代码化自升级失败时的物理自动回退机制 (操作异常或验证失败自动恢复现场)"""
        app = agy.mount(name="手打写作台", project_dir=self.mock_app_dir, category="novel")
        bad_file = self.mock_app_dir / "broken_feature.py"

        def faulty_action():
            bad_file.write_text("def broken() :", encoding="utf-8")
            raise RuntimeError("模块装配致命故障")

        res = app.upgrade(
            description="尝试安装破坏性组件",
            action_fn=faulty_action,
            auto_rollback=True
        )
        self.assertFalse(res.get("success"))
        self.assertIn("error", res)
        self.assertTrue(res.get("rolled_back"))
        # 验证现场恢复，bad_file 不应该保留或已被安全回退
        self.assertFalse(bad_file.exists())

    def test_08_top_level_agy_upgrade(self):
        """测试顶层统一 API agy.upgrade"""
        self.assertTrue(callable(agy.upgrade))


if __name__ == "__main__":
    unittest.main()

