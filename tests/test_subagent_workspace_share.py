# -*- coding: utf-8 -*-
"""
tests/test_subagent_workspace_share.py
测试子代理 Git Worktree 轻量隔离模式 (Workspace="share") (SPEC-35)
验证 Workspace 参数合法性校验、share 模式支持以及自适应重构场景分流。
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.subagent_manager import (
    SubagentManager,
    VALID_WORKSPACE_MODES,
    validate_workspace_mode,
    evaluate_subagent_dispatch,
    derive_adhoc_subagent,
)


class TestSubagentWorkspaceShare(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.mgr = SubagentManager(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_validate_workspace_mode_supported_values(self):
        """测试 validate_workspace_mode 对合法模式的归一化支持"""
        self.assertIn("share", VALID_WORKSPACE_MODES)
        self.assertIn("inherit", VALID_WORKSPACE_MODES)
        self.assertIn("branch", VALID_WORKSPACE_MODES)

        for mode in ["share", "SHARE", " inherit ", "Branch"]:
            normalized = validate_workspace_mode(mode)
            self.assertIn(normalized, {"share", "inherit", "branch"})

    def test_validate_workspace_mode_rejects_invalid_values(self):
        """测试 validate_workspace_mode 对非法模式抛出 ValueError 拦截"""
        invalid_modes = ["sandbox", "copy", "isolated", "docker", "unknown"]
        for bad in invalid_modes:
            with self.assertRaises(ValueError) as ctx:
                validate_workspace_mode(bad)
            self.assertIn("非法的 Workspace 模式", str(ctx.exception))

    def test_get_invoke_template_supports_share_mode(self):
        """测试 get_invoke_template 生成 share 模式子代理负载"""
        payload = self.mgr.get_invoke_template(
            role_key="coder",
            task_prompt="大型模块重构",
            workspace="share"
        )
        self.assertEqual(payload.get("Workspace"), "share")

        # 验证传入非法 workspace 触发阻断
        with self.assertRaises(ValueError):
            self.mgr.get_invoke_template(
                role_key="coder",
                task_prompt="测试非法工作区",
                workspace="invalid_ws"
            )

    def test_evaluate_subagent_dispatch_recommends_share_for_heavy_refactor(self):
        """测试 evaluate_subagent_dispatch 自动将大型重构场景推荐为 share 模式"""
        # 大型跨模块重构推荐 share (Git Worktree 轻量分支)
        res_share = evaluate_subagent_dispatch(
            task_prompt="进行系统底层重写与跨模块大型重构",
            is_high_risk=False
        )
        self.assertTrue(res_share["should_dispatch"])
        self.assertEqual(res_share["workspace_mode"], "share")

        # 高危破坏性任务仍然使用 branch 分支沙箱隔离
        res_branch = evaluate_subagent_dispatch(
            task_prompt="执行高危破坏性数据架构迁移",
            is_high_risk=True
        )
        self.assertTrue(res_branch["should_dispatch"])
        self.assertEqual(res_branch["workspace_mode"], "branch")

        # 常规修改使用 inherit
        res_inherit = evaluate_subagent_dispatch(
            task_prompt="实现接口参数校验逻辑",
            is_high_risk=False
        )
        self.assertTrue(res_inherit["should_dispatch"])
        self.assertEqual(res_inherit["workspace_mode"], "inherit")

    def test_derive_adhoc_subagent_supports_share_mode(self):
        """测试 derive_adhoc_subagent 支持 share 工作区模式"""
        adhoc = derive_adhoc_subagent(
            task_prompt="临时对撞测试数据",
            workspace_mode="share"
        )
        self.assertEqual(adhoc["workspace_mode"], "share")
        self.assertEqual(adhoc["invoke_payload"]["Workspace"], "share")


if __name__ == "__main__":
    unittest.main()
