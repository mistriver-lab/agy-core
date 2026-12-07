"""
Tests for Everything as Code (反重力全域代码化深层架构协议测试)
严格遵循先红后绿实证原则，验证代码化深入各处：
1. 功能生命周期代码化 (Feature as Code: 自动骨架、配套单测、清单注册、测试纳管)
2. 状态看板维护代码化 (State as Code: 原子更新 STATE.md、时间戳、待办与焦点)
3. 规则合规体检代码化 (Policy & Audit as Code: AST 静态反虚伪、反越权、健康评分)
4. 冒烟测试动态同步代码化 (Smoke as Code: 动态纳管新增 Python 代码)
5. 本地管理控制台 CLI 闭环 (manage.py add-feature / state / audit / sync-smoke)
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

import agy


class EverythingAsCodeTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mock_app_dir = Path(self.temp_dir.name) / "MockEACApp"
        self.mock_app_dir.mkdir(parents=True)
        
        # 初始化基础结构
        (self.mock_app_dir / "STATE.md").write_text(
            "# 🧭 项目状态与会话交接中枢 (STATE.md)\n\n"
            "## 🎯 当前核心推进焦点 (Active Focus)\n`初始准备`\n\n"
            "## 📋 任务推进与交付看板\n"
            "### ✅ 已达成里程碑 (Completed Milestones)\n"
            "- [x] 基础脚手架\n\n"
            "### ⏳ 待办任务清单 (Pending Tasks / TODO)\n"
            "- [ ] 待办1\n",
            encoding="utf-8"
        )
        (self.mock_app_dir / "main.py").write_text("print('hello')", encoding="utf-8")
        
        agents_dir = self.mock_app_dir / ".agents"
        agents_dir.mkdir(parents=True)
        (agents_dir / "template_manifest.json").write_text(
            json.dumps({"app_version": "1.0.0", "builder_version": "2.14.0", "installed_features": []}, indent=2),
            encoding="utf-8"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_feature_as_code_scaffolding_and_registration(self):
        """测试功能生命周期代码化：自动生成模块、单测、清单注册与测试纳管"""
        app = agy.mount(name="MockEACApp", project_dir=self.mock_app_dir)
        
        res = app.add_feature(
            name="sentiment_analyzer",
            category="tool",
            description="读者情绪热力分析器"
        )
        self.assertTrue(res.get("success"), "添加功能应当成功")
        
        # 1. 检查业务模块是否生成
        feature_file = Path(res["module_path"])
        self.assertTrue(feature_file.exists(), "功能代码文件必须已生成")
        content = feature_file.read_text(encoding="utf-8")
        self.assertIn("sentiment_analyzer", content)
        self.assertIn("读者情绪热力分析器", content)
        
        # 2. 检查配套单测是否生成
        test_file = Path(res["test_path"])
        self.assertTrue(test_file.exists(), "配套单元测试必须已生成")
        test_content = test_file.read_text(encoding="utf-8")
        self.assertIn("TestSentimentAnalyzer", test_content)
        
        # 3. 检查清单 template_manifest.json 是否自动登记
        manifest = json.loads((self.mock_app_dir / ".agents" / "template_manifest.json").read_text(encoding="utf-8"))
        features = manifest.get("installed_features", [])
        self.assertTrue(any(f["name"] == "sentiment_analyzer" for f in features), "manifest 必须记录该功能")

    def test_02_state_as_code_atomic_transition(self):
        """测试状态看板维护代码化：原子更新 STATE.md，杜绝手写格式混乱"""
        app = agy.mount(name="MockEACApp", project_dir=self.mock_app_dir)
        
        res = app.update_state(
            focus="读者热力动力学模型研发",
            mark_done="完成情感词表构建",
            add_todo="接入起点评分权重"
        )
        self.assertTrue(res.get("success"))
        
        state_text = (self.mock_app_dir / "STATE.md").read_text(encoding="utf-8")
        self.assertIn("`读者热力动力学模型研发`", state_text, "焦点必须原子更新")
        self.assertIn("- [x] 完成情感词表构建", state_text, "已完成任务必须自动记录")
        self.assertIn("- [ ] 接入起点评分权重", state_text, "新待办必须自动追加")

    def test_03_policy_audit_as_code(self):
        """测试规则合规体检代码化：AST 静态反虚伪、反越权与综合评分"""
        app = agy.mount(name="MockEACApp", project_dir=self.mock_app_dir)
        
        # 正常状态审计
        res = app.audit()
        self.assertIn("score", res)
        self.assertIn("checks", res)
        self.assertGreaterEqual(res["score"], 80)
        
        # 故意注入静默异常吞噬违规代码
        bad_py = self.mock_app_dir / "bad_syntax.py"
        bad_py.write_text("try:\n    x = 1\nexcept:\n    pass\n", encoding="utf-8")
        
        res_bad = app.audit()
        self.assertFalse(res_bad["clean"], "必须检出潜伏的静默异常吞噬违规")
        self.assertGreater(len(res_bad["silent_swallows"]), 0)

    def test_04_sync_smoke_as_code(self):
        """测试冒烟测试动态同步代码化：自动纳管全量业务 Python 代码"""
        app = agy.mount(name="MockEACApp", project_dir=self.mock_app_dir)
        
        # 新增几个业务文件
        (self.mock_app_dir / "tool_a.py").write_text("print('a')", encoding="utf-8")
        (self.mock_app_dir / "tool_b.py").write_text("print('b')", encoding="utf-8")
        
        added_count = app.sync_smoke()
        self.assertGreaterEqual(added_count, 2)
        
        smoke_file = self.mock_app_dir / "tests" / "test_smoke.py"
        self.assertTrue(smoke_file.exists())
        smoke_content = smoke_file.read_text(encoding="utf-8")
        self.assertIn("tool_a.py", smoke_content)
        self.assertIn("tool_b.py", smoke_content)


if __name__ == "__main__":
    unittest.main()
