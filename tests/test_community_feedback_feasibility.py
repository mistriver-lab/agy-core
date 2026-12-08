# -*- coding: utf-8 -*-
"""
开源项目深度分析与用户真实反馈前置可行性验证测试集
(SPEC-11 Extension: Community & Issue Forensics Feasibility Tests)

遵循母港研发铁律【验证测试再实施】：
在正式修改生产规约与核心解剖引擎之前，首先通过物理测试验证核心算法的确定性与边界容错：
1. 新手环境配置噪音精准过滤 (Noise Filtering)
2. 真实生产 Bug 与长尾调用栈识别 (Production Defect & Traceback Identification)
3. 民间绕行代码与 Workaround 补丁提取 (Workaround Extraction)
4. CHAOSS 标准健康度与幽灵/单点维护风险裁定 (CHAOSS Health & Bus Factor Risk)
5. 离线/限流场景优雅降级零阻断 (Graceful Degradation)
"""

import pytest
from pathlib import Path
from agy_builder.community_forensics import CommunityFeedbackAnalyzer, IssueSample, IssueComment

pytestmark = pytest.mark.slow

def test_environment_noise_filtering():
    """验证新手环境配置噪音精准过滤"""
    analyzer = CommunityFeedbackAnalyzer()

    issues = [
        IssueSample(
            id=101,
            title="pip install failed: Microsoft Visual C++ 14.0 is required",
            body="I cannot install the package on Windows 10 with Python 3.10. Error: cl.exe failed",
            labels=["question", "install"],
            reactions=0
        ),
        IssueSample(
            id=102,
            title="'python' is not recognized as an internal or external command",
            body="When I run main.py in cmd it says python is not recognized. Please help!",
            labels=[],
            reactions=1
        ),
        IssueSample(
            id=103,
            title="Production deadlock in async worker pool under high concurrent QPS",
            body="Under 500+ concurrent requests, asyncio event loop deadlocks when processing task queue. Traceback:\nFile 'worker.py', line 88, in process\nRuntimeError: Event loop is closed",
            labels=["bug", "performance"],
            reactions=18
        ),
        IssueSample(
            id=104,
            title="Silent memory leak in worker pool when processing non-standard MP4 audio streams",
            body="Observed 2GB memory climb after 100 iterations. FFmpeg subprocess hangs indefinitely on corrupted audio track.",
            labels=["bug", "confirmed"],
            reactions=25
        )
    ]

    filtered_defects = analyzer.filter_actionable_defects(issues)

    # 验证 2 个新手环境噪音被彻底清除
    defect_ids = [d["id"] for d in filtered_defects]
    assert 101 not in defect_ids, "新手 pip 编译环境报错应被过滤"
    assert 102 not in defect_ids, "新手环境变量缺失应被过滤"

    # 验证 2 个高价值生产 Bug 被精准捕获
    assert 103 in defect_ids, "高并发死锁缺陷应被捕获"
    assert 104 in defect_ids, "内存泄漏与挂起缺陷应被捕获"
    assert len(filtered_defects) == 2

def test_workaround_extraction():
    """验证从 Issue 评论区提取民间绕行代码 (Workarounds)"""
    analyzer = CommunityFeedbackAnalyzer()

    comments = [
        IssueComment(
            issue_id=104,
            author="dev_user1",
            body="Same issue here, any updates?",
            upvotes=2
        ),
        IssueComment(
            issue_id=104,
            author="fixer_pro",
            body="Here is a temporary workaround to bypass the FFmpeg freeze by enforcing audio channel probe before muxing:\n\n```python\ndef sanitize_audio_stream(input_path):\n    import subprocess\n    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'a', input_path]\n    res = subprocess.run(cmd, capture_output=True)\n    return res.returncode == 0\n```\nThis solved our production freeze completely.",
            upvotes=42
        )
    ]

    workarounds = analyzer.extract_workarounds(comments)

    assert len(workarounds) == 1
    assert workarounds[0]["author"] == "fixer_pro"
    assert "def sanitize_audio_stream" in workarounds[0]["code_block"]
    assert workarounds[0]["upvotes"] == 42
    assert "ffprobe" in workarounds[0]["code_block"]

def test_chaoss_health_and_risk_evaluation():
    """验证对标 CHAOSS 规则的项目健康度与总线系数评估"""
    analyzer = CommunityFeedbackAnalyzer()

    # 场景 A: 幽灵/僵尸项目 (Ghost Town & High Bus Factor Risk)
    zombie_stats = {
        "stars": 12500,
        "forks": 30,  # 畸形 fork 比
        "open_issues": 840,
        "closed_issues": 12,
        "days_since_last_commit": 420,
        "active_maintainers_count": 1
    }
    zombie_result = analyzer.evaluate_project_health(zombie_stats)
    assert zombie_result["health_status"] == "CRITICAL_RISK"
    assert zombie_result["bus_factor_risk"] is True
    assert any("高危幽灵仓库" in r or "弃坑风险" in r for r in zombie_result["risk_reasons"])
    assert any("单人维护" in r or "单一作者" in r for r in zombie_result["risk_reasons"])

    # 场景 B: 健康高韧性项目 (Sustainable & Low Risk)
    healthy_stats = {
        "stars": 8200,
        "forks": 1400,
        "open_issues": 45,
        "closed_issues": 920,
        "days_since_last_commit": 3,
        "active_maintainers_count": 8
    }
    healthy_result = analyzer.evaluate_project_health(healthy_stats)
    assert healthy_result["health_status"] == "HEALTHY"
    assert healthy_result["bus_factor_risk"] is False
    assert len(healthy_result["risk_reasons"]) == 0

def test_graceful_degradation_when_offline():
    """验证在网络离线或无 API 配额时的优雅降级"""
    analyzer = CommunityFeedbackAnalyzer()

    # 模拟网络不可用或被拒绝
    offline_report = analyzer.analyze_community_signals(
        repo_identifier="dummy/repo",
        network_available=False
    )

    assert offline_report["status"] == "DEGRADED_OFFLINE"
    assert "offline" in offline_report["message"].lower() or "离线" in offline_report["message"]
    assert isinstance(offline_report["actionable_defects"], list)
    assert len(offline_report["actionable_defects"]) == 0
    # 绝不能抛出未捕获异常破坏主流程

def test_full_dossier_fusion():
    """验证分析结果与 ARCHETYPE_DOSSIER 的无菌融合"""
    analyzer = CommunityFeedbackAnalyzer()

    base_dossier = {
        "project_name": "sample_tool",
        "target_origin": "https://github.com/sample/tool.git",
        "total_safe_files": 12,
        "entrypoints": ["main.py"]
    }

    forensics_data = {
        "health_score": 88,
        "identified_edge_risks": ["Windows 路径长文件名溢出"],
        "mined_workarounds_count": 1
    }

    fused_dossier = analyzer.fuse_with_archetype_dossier(base_dossier, forensics_data)

    assert "community_forensics" in fused_dossier
    assert fused_dossier["community_forensics"]["health_score"] == 88
    assert fused_dossier["project_name"] == "sample_tool"
    assert len(fused_dossier["community_forensics"]["identified_edge_risks"]) == 1
