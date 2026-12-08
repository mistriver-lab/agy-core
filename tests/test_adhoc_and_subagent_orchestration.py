import pytest
from agy_builder.subagent_manager import classify_and_dispatch_gate, derive_adhoc_subagent

pytestmark = pytest.mark.slow


class TestSubagentOrchestrationAndAdhoc:
    """测试三维分流漏斗判定器、反重力特权载荷与即兴子代理推导"""

    def test_01_lightweight_interaction_fast_direct(self):
        """测试轻量交流/概念对齐，主线程秒级直出"""
        res = classify_and_dispatch_gate("请解释一下目前系统的核心架构哲学是什么？")
        assert res["should_dispatch"] is False
        assert res["recommended_role"] == "main"
        assert "LIGHTWEIGHT_INTERACTION" in res["rationale"]

    def test_02_high_noise_research_dispatched(self):
        """测试高噪检索/跨多文件调研，强制 Flash 子代理只读隔离"""
        res = classify_and_dispatch_gate("扫描全网关于多智能体 JIT 调度的开源讨论并查看日志", context_files_count=4)
        assert res["should_dispatch"] is True
        assert res["recommended_role"] == "github-and-code-researcher"
        assert res["model_tier"] == "flash"
        assert res["enable_write_tools"] is False
        assert "CONTEXT_BLAST_RADIUS" in res["rationale"]

    def test_03_audit_separation_dispatched(self):
        """测试验收与质检，强制 QA 子代理执行审作分离"""
        res = classify_and_dispatch_gate("对当前模块执行完整的自动化回归测试与安全验收")
        assert res["should_dispatch"] is True
        assert res["recommended_role"] == "qa-and-security-auditor"
        assert res["model_tier"] == "flash"
        assert "AUDIT_SEPARATION" in res["rationale"]

    def test_04_heavy_coding_and_branch_workspace(self):
        """测试高风险重构，自动触发 Workspace: branch 隔离"""
        res = classify_and_dispatch_gate("对项目构建器底座核心引擎执行大重构和底层重写", is_high_risk=True)
        assert res["should_dispatch"] is True
        assert res["recommended_role"] == "fullstack-coder"
        assert res["workspace_mode"] == "branch"
        assert res["enable_write_tools"] is True
        assert "OUTPUT_ISOLATION" in res["rationale"]

    def test_05_adhoc_temporary_task_dispatched(self):
        """测试突发临时清洗转换任务，自动路由至即兴特工"""
        res = classify_and_dispatch_gate("批量提取这批 PDF 的表格并做数据清洗转换", context_files_count=3)
        assert res["should_dispatch"] is True
        assert res["recommended_role"] == "adhoc"
        assert "AD_HOC_EPHEMERAL" in res["rationale"]

    def test_06_derive_adhoc_subagent_specs(self):
        """测试即兴子代理推导器生成合规载荷与特权锁"""
        prompt = "提取 10 份测试日志中的前 3 大报错频次特征"
        adhoc = derive_adhoc_subagent(
            task_prompt=prompt,
            intent_slug="log-top3",
            is_read_only=True,
            needs_branch_workspace=False,
            model_tier="flash"
        )
        assert adhoc["name"] == "adhoc-log-top3"
        define_p = adhoc["define_payload"]
        assert define_p["name"] == "adhoc-log-top3"
        assert define_p["enable_write_tools"] is False  # 只读锁定
        assert define_p["enable_subagent_tools"] is False  # 杜绝 Fork 炸弹
        assert "300 汉字" in define_p["system_prompt"]  # 300字约束

        invoke_p = adhoc["invoke_payload"]
        assert invoke_p["TypeName"] == "adhoc-log-top3"
        assert invoke_p["Model"] == "flash"
        assert invoke_p["Workspace"] == "inherit"

    def test_07_derive_adhoc_with_branch_workspace(self):
        """测试即兴子代理支持 branch 工作区分支"""
        adhoc = derive_adhoc_subagent(
            task_prompt="实验性重写网络雷达通信底层",
            intent_slug="net-proto-experiment",
            is_read_only=False,
            needs_branch_workspace=True,
            model_tier="inherit"
        )
        assert adhoc["workspace_mode"] == "branch"
        assert adhoc["invoke_payload"]["Workspace"] == "branch"
        assert adhoc["define_payload"]["enable_write_tools"] is True
