#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AGY-OS 谷歌云盘多端同步单元与门禁测试 (test_agy_drive_sync.py)
"""

import os
import sys
import json
import pytest
from pathlib import Path

# 添加工程根目录至 sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.agy_drive_sync import (
    resolve_gemini_home,
    detect_cloud_root,
    create_directory_junction,
    is_junction,
    init_host,
    join_node,
    verify_sync,
)

def test_resolve_gemini_home(tmp_path):
    custom = tmp_path / "custom_gemini"
    assert resolve_gemini_home(custom) == custom.resolve()
    assert ".gemini" in str(resolve_gemini_home())

def test_detect_cloud_root_custom(tmp_path):
    cloud_dir = tmp_path / "mock_drive"
    cloud_dir.mkdir()
    found = detect_cloud_root(str(cloud_dir))
    assert found == cloud_dir.resolve()

def test_detect_cloud_root_not_found(tmp_path):
    fake = tmp_path / "non_existent"
    with pytest.raises(FileNotFoundError):
        detect_cloud_root(str(fake))

def test_directory_junction_and_verify(tmp_path):
    target = tmp_path / "cloud_target"
    target.mkdir()
    (target / "test_file.txt").write_text("hello_sync", encoding="utf-8")

    link = tmp_path / "local_link"
    ok = create_directory_junction(link, target)
    assert ok is True
    assert link.exists()
    assert (link / "test_file.txt").read_text(encoding="utf-8") == "hello_sync"
    assert is_junction(link) is True

def test_full_sync_lifecycle(tmp_path):
    """端到端模拟：电脑 A 初始化 -> 电脑 B 接入 -> 状态门禁验证"""
    cloud_root = tmp_path / "google_drive"
    cloud_root.mkdir()

    # 1. 模拟电脑 A 的本地 .gemini
    pc_a_gemini = tmp_path / "pc_a_gemini"
    pc_a_rules = pc_a_gemini / "config" / "rules"
    pc_a_skills = pc_a_gemini / "config" / "skills"
    pc_a_rules.mkdir(parents=True)
    pc_a_skills.mkdir(parents=True)
    (pc_a_rules / "AGY_OS.md").write_text("# AGY OS Core", encoding="utf-8")
    (pc_a_skills / "token-guard").mkdir()
    (pc_a_skills / "token-guard" / "SKILL.md").write_text("token guard", encoding="utf-8")

    # 执行电脑 A 初始化
    init_res = init_host(cloud_root, gemini_home=pc_a_gemini)
    assert init_res["status"] == "PASS"
    assert "rules" in init_res["synced_items"]
    assert "skills" in init_res["synced_items"]

    # 验证电脑 A 本地已转为 Junction
    assert is_junction(pc_a_rules) is True
    assert (pc_a_rules / "AGY_OS.md").read_text(encoding="utf-8") == "# AGY OS Core"

    # 2. 模拟电脑 B 接入
    pc_b_gemini = tmp_path / "pc_b_gemini"
    pc_b_rules = pc_b_gemini / "config" / "rules"
    pc_b_rules.mkdir(parents=True)
    (pc_b_rules / "old_local.md").write_text("old", encoding="utf-8")

    join_res = join_node(cloud_root, gemini_home=pc_b_gemini)
    assert join_res["status"] == "PASS"
    assert "rules" in join_res["linked_items"]

    # 验证电脑 B 成功读取电脑 A 的规则与技能
    pc_b_rules = pc_b_gemini / "config" / "rules"
    pc_b_skills = pc_b_gemini / "config" / "skills"
    assert (pc_b_rules / "AGY_OS.md").read_text(encoding="utf-8") == "# AGY OS Core"
    assert (pc_b_skills / "token-guard" / "SKILL.md").read_text(encoding="utf-8") == "token guard"

    # 3. 门禁验证 (Verify)
    v_res = verify_sync(cloud_root, gemini_home=pc_b_gemini)
    assert v_res["status"] == "PASS"
    assert v_res["nodes_count"] >= 1

    # 4. 严苛防灾门禁：若云端被污染放置 brain，门禁必须失败拦截
    fake_brain = cloud_root / "AGY_HUB" / "brain"
    fake_brain.mkdir()
    danger_res = verify_sync(cloud_root, gemini_home=pc_b_gemini)
    assert danger_res["status"] == "FAIL"
