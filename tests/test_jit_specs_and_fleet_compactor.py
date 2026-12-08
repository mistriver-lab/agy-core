"""
实证先行测试：JIT 规约路由中枢 (JIT Specs Router)、全域工程批量瘦身 (Fleet Compactor) 与标准规范归位
严格践行 TDD 先红后绿：验证测试再实施
"""
import os
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agy_builder.state_manager import StateManager
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.models import ProjectBuildConfig



import pytest
pytestmark = pytest.mark.fleet
class TestJITSpecsAndFleetCompactor(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="agy_jit_fleet_test_")
        self.desktop_dir = Path(self.test_dir) / "Desktop"
        self.desktop_dir.mkdir(parents=True, exist_ok=True)
        self.app1 = self.desktop_dir / "app1"
        self.app2 = self.desktop_dir / "app2"
        self.app1.mkdir(parents=True, exist_ok=True)
        self.app2.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_state_manager_preserves_jit_specs_router(self):
        """测试 1: StateManager 在读取、保存与 compact_state 时完整保全 JIT 规约路由表"""
        state_file = self.app1 / "STATE.md"
        content = """# 🧭 项目状态与会话交接中枢 (STATE.md)
## 📌 项目基本元数据
- **工程名称**：`app1`
- **当前阶段**：`活跃开发中`

## 🎯 当前核心推进焦点 (Active Focus)
`【研发推进】实现核心流程`

## 📚 领域规约按需路由 (JIT Specifications)
- 涉及【短剧改编】时 ➔ 按需查阅 [docs/specs/novel_drama_spec.md](file:///docs/specs/novel_drama_spec.md)
- 涉及【分镜生图】时 ➔ 按需查阅 [docs/specs/storyboard_spec.md](file:///docs/specs/storyboard_spec.md)

## 📋 任务推进与交付看板
### ✅ 已达成里程碑 (Completed Milestones)
- [x] M1
- [x] M2
- [x] M3
- [x] M4
- [x] M5

### ⏳ 待办任务清单 (Pending Tasks / TODO)
- [ ] T1

## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)
- **门禁评级**：🟢 [VERIFIED PASS]
"""
        state_file.write_text(content, encoding="utf-8")

        # 1. 验证 read_state 解析出 jit_specs
        state = StateManager.read_state(self.app1)
        self.assertTrue(hasattr(state, "jit_specs"))
        self.assertIn("docs/specs/novel_drama_spec.md", state.jit_specs)

        # 2. 验证 compact_state 执行后 JIT 规约路由段落依然完好无损
        changelog_file = self.app1 / "CHANGELOG.md"
        res = StateManager.compact_state(state_file=state_file, changelog_file=changelog_file, keep_recent=2)
        self.assertTrue(res["success"])
        compacted = state_file.read_text(encoding="utf-8")
        self.assertIn("## 📚 领域规约按需路由 (JIT Specifications)", compacted)
        self.assertIn("docs/specs/novel_drama_spec.md", compacted)
        self.assertIn("docs/specs/storyboard_spec.md", compacted)

    def test_02_generator_creates_jit_router_and_docs_specs(self):
        """测试 2: 新工程脚手架生成器出厂标配 docs/specs/ 目录与带 JIT 路由的 STATE.md"""
        target_proj = self.desktop_dir / "new_app"
        config = ProjectBuildConfig(
            project_name="new_app",
            template_id="fullstack_python",
            output_dir=str(self.desktop_dir)
        )

        generator = AntigravityProjectGenerator(config)
        res = generator.generate()
        gen_dir = Path(res["project_path"])

        self.assertTrue((gen_dir / "docs" / "specs").exists(), "必须出厂创建 docs/specs 目录")
        self.assertTrue((gen_dir / "CHANGELOG.md").exists(), "必须出厂初始化 CHANGELOG.md")
        self.assertTrue((gen_dir / "SESSION_HISTORY.md").exists(), "必须出厂初始化 SESSION_HISTORY.md")

        state_content = (gen_dir / "STATE.md").read_text(encoding="utf-8")
        self.assertIn("## 📚 领域规约按需路由 (JIT Specifications)", state_content)


    def test_03_compact_fleet_batch_execution(self):
        """测试 3: 全域工程批量瘦身巡航 (compact_fleet) 自动化治理桌面所有应用"""
        # 为 app1 和 app2 各生成一个多里程碑的超重 STATE.md
        for app in [self.app1, self.app2]:
            s_file = app / "STATE.md"
            items = "\n".join([f"- [x] 里程碑 {i}" for i in range(1, 8)])
            s_file.write_text(f"""# 🧭 STATE.md
## 📌 项目基本元数据
- **工程名称**：`{app.name}`

## 🎯 当前核心推进焦点 (Active Focus)
`开发`

## 📋 任务推进与交付看板
### ✅ 已达成里程碑 (Completed Milestones)
{items}

## 🧪 门禁
🟢 PASS
""", encoding="utf-8")

        from agy_builder.gatekeeper import AGYGatekeeper
        gk = AGYGatekeeper()

        # 批量执行
        res = gk.compact_fleet(fleet_dir=self.desktop_dir, keep=2, dry_run=False)
        self.assertTrue(res["success"])
        self.assertEqual(res["total_compacted"], 2)

        # 验证 app1 和 app2 均已瘦身且具备 CHANGELOG.md
        for app in [self.app1, self.app2]:
            self.assertTrue((app / "CHANGELOG.md").exists())
            self.assertTrue((app / "SESSION_HISTORY.md").exists())
            compacted_lines = (app / "STATE.md").read_text(encoding="utf-8").splitlines()
            self.assertLess(len(compacted_lines), 50)

    def test_04_agy_top_level_compact_fleet(self):
        """测试 4: agy 顶层 API 提供 agy.compact_fleet(...) 统一系统调用"""
        import agy
        self.assertTrue(callable(agy.compact_fleet))


if __name__ == "__main__":
    unittest.main()
