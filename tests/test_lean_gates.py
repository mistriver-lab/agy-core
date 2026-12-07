# -*- coding: utf-8 -*-
"""
Tests for Lean Gates (立项分流、开源采纳与出口防伪物理门禁)
遵循“先测试验证再实施”铁律：
1. 立项分流门禁 (三问裁决：Track A 示踪弹流 vs Track B 规范工程流)
2. 开源采纳四准四斥门禁 (一票否决：协议/框架/死活/Wheel)
3. 出口交付防伪硬门禁 (物理文件存在性/字数断言/AI油腻词硬拦截/零工具污染)
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class TestLeanGates(unittest.TestCase):
    """精炼物理门禁套件测试"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.work_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_01_project_triage_gate(self):
        """测试立项分流三问门禁：精准识别内容高熵创作 vs 确定性工程"""
        from agy_builder.lean_gates import LeanProjectTriager, ProjectTrack

        triager = LeanProjectTriager()

        # 1. 高熵内容创作类任务 -> 强制分流至 Track A (实施先行 · 示踪弹流)
        creative_queries = [
            "我要开一本言情小说，写韩国贵族高中假装财阀二代",
            "写一篇都市战神归来的网文开篇大纲与前三章",
            "短剧剧本自动切片与反转卡点流水线",
            "手打写作台新书人设案头灵感推演"
        ]
        for q in creative_queries:
            res = triager.triage(q)
            self.assertEqual(res.track, ProjectTrack.TRACK_A_ACTION_FIRST, f"查询 '{q}' 必须分流至 Track A")
            self.assertFalse(res.allow_heavy_skeleton, "Track A 严禁起手创建重型骨架")
            self.assertIn("示踪弹", res.recommendation)

        # 2. 确定性软件/合规/工业类任务 -> 强制分流至 Track B (骨架先行 · 规范工程流)
        engineering_queries = [
            "构建配网基建智能核验系统，核验图斑与条文合规",
            "开发一个支持 JSON-RPC 规范的 MCP 服务器插件",
            "企业财务出纳与发票自动对账平账服务",
            "机群长时间健康巡检与崩溃黑匣子系统"
        ]
        for q in engineering_queries:
            res = triager.triage(q)
            self.assertEqual(res.track, ProjectTrack.TRACK_B_SKELETON_FIRST, f"查询 '{q}' 必须分流至 Track B")
            self.assertTrue(res.allow_heavy_skeleton, "Track B 必须允许类型与单测骨架先行")

    def test_02_track_a_directory_policy_enforcement(self):
        """测试 Track A 严禁先建重型骨架的物理约束"""
        from agy_builder.lean_gates import LeanProjectTriager

        triager = LeanProjectTriager()
        # 模拟在 Track A 项目中违规创建了 core/ 和 book_router.py
        bad_dir = self.work_dir / "bad_novel"
        bad_dir.mkdir(parents=True, exist_ok=True)
        (bad_dir / "core").mkdir()
        (bad_dir / "core" / "book_router.py").write_text("# router", encoding="utf-8")

        # 物理核验必须抛出异常阻断
        with self.assertRaises(AssertionError) as ctx:
            triager.enforce_track_a_policy(bad_dir)
        self.assertIn("严禁在第 1 章跑通前创建重型骨架", str(ctx.exception))

        # 合规的 Track A 目录（只有 sources、run.py 和 prompt.txt）放行
        good_dir = self.work_dir / "good_novel"
        good_dir.mkdir(parents=True, exist_ok=True)
        (good_dir / "sources").mkdir()
        (good_dir / "sources" / "raw.txt").write_text("生肉原著", encoding="utf-8")
        (good_dir / "run.py").write_text("# 极简示踪弹", encoding="utf-8")
        (good_dir / "prompt.txt").write_text("白描提示词", encoding="utf-8")

        is_valid = triager.enforce_track_a_policy(good_dir)
        self.assertTrue(is_valid, "纯净示踪弹目录必须通过放行")

    def test_03_oss_adoption_four_rejects(self):
        """测试开源采纳四准四斥一票否决门禁 (四斥物理阻断)"""
        from agy_builder.lean_gates import OSSAdoptionAuditor, AdoptionStatus

        auditor = OSSAdoptionAuditor()

        # 斥项 1: GPL/AGPL 强传染协议 -> 立即否决
        res1 = auditor.audit_candidate(
            name="gpl_tool",
            repo_url="https://github.com/example/gpl_tool",
            license_name="GPL-3.0",
            days_since_last_commit=30,
            has_windows_wheel=True,
            is_heavy_framework=False
        )
        self.assertEqual(res1.status, AdoptionStatus.REJECT)
        self.assertIn("传染", res1.reason)

        # 斥项 2: 超过 365 天无维护的僵尸项目 -> 立即否决
        res2 = auditor.audit_candidate(
            name="dead_repo",
            repo_url="https://github.com/example/dead_repo",
            license_name="MIT",
            days_since_last_commit=400,
            has_windows_wheel=True,
            is_heavy_framework=False
        )
        self.assertEqual(res2.status, AdoptionStatus.REJECT)
        self.assertIn("僵尸", res2.reason)

        # 斥项 3: 重型智能体编排框架 -> 立即否决
        res3 = auditor.audit_candidate(
            name="langchain_custom_novel",
            repo_url="https://github.com/example/langchain_custom_novel",
            license_name="MIT",
            days_since_last_commit=10,
            has_windows_wheel=True,
            is_heavy_framework=True
        )
        self.assertEqual(res3.status, AdoptionStatus.REJECT)
        self.assertIn("重型框架", res3.reason)

        # 斥项 4: 缺失 Windows 预编译 wheel (需要 C++ 编译地雷) -> 立即否决
        res4 = auditor.audit_candidate(
            name="complex_cpp_lib",
            repo_url="https://github.com/example/complex_cpp_lib",
            license_name="Apache-2.0",
            days_since_last_commit=5,
            has_windows_wheel=False,
            is_heavy_framework=False
        )
        self.assertEqual(res4.status, AdoptionStatus.REJECT)
        self.assertIn("Wheel", res4.reason)

        # 四准合规项目 (MIT, 活跃, 有Wheel, 非框架) -> 物理放行
        res_pass = auditor.audit_candidate(
            name="playwright",
            repo_url="https://github.com/microsoft/playwright-python",
            license_name="Apache-2.0",
            days_since_last_commit=2,
            has_windows_wheel=True,
            is_heavy_framework=False
        )
        self.assertEqual(res_pass.status, AdoptionStatus.ACCEPT)

    def test_04_delivery_verification_gate(self):
        """测试出口交付物理防伪与三检门禁"""
        from agy_builder.lean_gates import DeliveryAuditor

        auditor = DeliveryAuditor()

        # 1. 物理文件不存在 -> 报错阻断
        non_existent = self.work_dir / "chapter_missing.txt"
        with self.assertRaises(AssertionError) as ctx:
            auditor.verify_novel_delivery(non_existent, min_words=2400)
        self.assertIn("物理文件不存在", str(ctx.exception))

        # 2. 字数不足硬拦截 (小于 2400 汉字) -> 报错阻断
        short_file = self.work_dir / "short_chapter.txt"
        short_file.write_text("这是一篇只有五十个字的小短文，远远没有达到要求的两千四百字。", encoding="utf-8")
        with self.assertRaises(AssertionError) as ctx:
            auditor.verify_novel_delivery(short_file, min_words=2400)
        self.assertIn("字数未达标", str(ctx.exception))

        # 3. 命中 AI 油腻词/戏剧化报幕 -> 报错阻断
        toxic_file = self.work_dir / "toxic_chapter.txt"
        # 构造超过 2400 字但含有违禁词的文本 (10字 * 260 = 2600字)
        toxic_text = "林总嘴角勾起一抹玩味的冷笑，冷白皮在灯光下格外刺眼。" + "正文细节描写白描段落。" * 260
        toxic_file.write_text(toxic_text, encoding="utf-8")
        with self.assertRaises(AssertionError) as ctx:
            auditor.verify_novel_delivery(toxic_file, min_words=2400)
        self.assertIn("命中 AI 油腻禁词", str(ctx.exception))

        # 4. 纯净达标正文 -> 物理满绿放行 (45字 * 60 = 2700字)
        clean_file = self.work_dir / "clean_chapter.txt"
        clean_text = "苏离推开厚重的防核铅门，走廊尽头的排气扇发出粗糙的呜咽声。他整理了一下衣领，将工作牌压进夹克内袋。" * 60
        clean_file.write_text(clean_text, encoding="utf-8")
        result = auditor.verify_novel_delivery(clean_file, min_words=2400)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.toxic_hits), 0)
        self.assertGreaterEqual(result.word_count, 2400)

    def test_05_gatekeeper_cli_triage_integration(self):
        """测试 Gatekeeper CLI 集成 triage 子命令"""
        from agy_builder.gatekeeper import AGYGatekeeper

        gk = AGYGatekeeper(workspace_dir=self.work_dir)
        res_a = gk.triage("我要写一本韩国财阀二代小说")
        self.assertEqual(res_a["track"], "TRACK_A_ACTION_FIRST")

        res_b = gk.triage("构建配网基建智能化核验系统")
        self.assertEqual(res_b["track"], "TRACK_B_SKELETON_FIRST")

    def test_06_check_adoption_fail_closed_on_empty_and_positional_arg(self):
        """测试 check-adoption / OSSAdoptionAuditor 空名称强制 Fail-Closed 阻断并支持位置参数"""
        from agy_builder.lean_gates import OSSAdoptionAuditor, AdoptionStatus
        from agy_builder.gatekeeper import main as gk_main

        auditor = OSSAdoptionAuditor()
        for bad_name in ("", "   ", "unknown", "None", "null"):
            res = auditor.audit_candidate(name=bad_name, repo_url="")
            self.assertEqual(res.status, AdoptionStatus.REJECT, f"空/未知名称 {bad_name!r} 严禁默认放行")

        # 从 repo_url 自动兜底提取名称
        res_url = auditor.audit_candidate(name="", repo_url="https://github.com/psf/requests")
        self.assertEqual(res_url.status, AdoptionStatus.ACCEPT)
        self.assertEqual(res_url.name, "requests")

        # CLI 无参数返回退出码 1，传入位置参数正常放行返回 0
        self.assertEqual(gk_main(["check-adoption"]), 1)
        self.assertEqual(gk_main(["check-adoption", "playwright"]), 0)


if __name__ == "__main__":
    unittest.main()
