"""
Unit and Integration Tests for Adaptive Network Radar (自适应网络雷达单元与集成测试)
验证核心特性：
1. 离线状态静默判定 (OFFLINE_SILENT)
2. 首次启动联网同步 (FIRST_START_SYNC)
3. 偶尔联网状态跃迁即时触发 (RECONNECTED_TRANSITION: 离线->联网)
4. 常态联网周期性心跳触发 (PERIODIC_INTERVAL_ELAPSED)
5. 在线等待未超期静默 (ONLINE_WAITING)
6. 简报 Markdown 生成与文件持久化
"""

import os
import sys
import time
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from scripts.network_radar import NetworkDetector, RadarStateManager, GitHubRadarScout

class TestNetworkRadar(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_radar_")
        self.state_file = Path(self.test_dir) / ".radar_state.json"

    def tearDown(self):
        if Path(self.test_dir).exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_state_manager_offline_silent(self):
        """测试离线状态：必须静默休眠，不触发同步"""
        mgr = RadarStateManager(state_file=self.state_file)
        should_sync, reason = mgr.evaluate_trigger(current_online=False)
        self.assertFalse(should_sync)
        self.assertEqual(reason, "OFFLINE_SILENT")

    def test_state_manager_first_start_sync(self):
        """测试首次启动且已联网：必须立即触发初次同步"""
        mgr = RadarStateManager(state_file=self.state_file)
        should_sync, reason = mgr.evaluate_trigger(current_online=True)
        self.assertTrue(should_sync)
        self.assertEqual(reason, "FIRST_START_SYNC")

    def test_state_manager_reconnected_transition(self):
        """测试核心特性【偶尔联网】：从离线跃迁到在线，必须秒级触发同步"""
        mgr = RadarStateManager(state_file=self.state_file)
        # 先模拟上次状态为离线，且刚同步过不久
        mgr.state["last_sync_time"] = time.time()
        mgr.state["last_known_online"] = False
        mgr.save()

        # 现在网络恢复连接 (OFFLINE -> ONLINE)
        should_sync, reason = mgr.evaluate_trigger(current_online=True, interval_hours=12.0)
        self.assertTrue(should_sync)
        self.assertEqual(reason, "RECONNECTED_TRANSITION")

    def test_state_manager_periodic_interval(self):
        """测试核心特性【时时刻刻联网】：常态在线时，超期自动触发定时心跳"""
        mgr = RadarStateManager(state_file=self.state_file)
        # 上次同步在 13 小时前，且当时在线
        mgr.state["last_sync_time"] = time.time() - (13 * 3600)
        mgr.state["last_known_online"] = True
        mgr.save()

        # 持续在线，超期 12 小时
        should_sync, reason = mgr.evaluate_trigger(current_online=True, interval_hours=12.0)
        self.assertTrue(should_sync)
        self.assertEqual(reason, "PERIODIC_INTERVAL_ELAPSED")

    def test_state_manager_online_waiting(self):
        """测试常态在线但未到心跳周期：不频繁打扰，静默等待"""
        mgr = RadarStateManager(state_file=self.state_file)
        # 上次同步在 1 小时前，周期为 12 小时
        mgr.state["last_sync_time"] = time.time() - 3600
        mgr.state["last_known_online"] = True
        mgr.save()

        should_sync, reason = mgr.evaluate_trigger(current_online=True, interval_hours=12.0)
        self.assertFalse(should_sync)
        self.assertEqual(reason, "ONLINE_WAITING")

    def test_digest_generation(self):
        """测试雷达简报文件生成格式正确"""
        mock_results = [
            {
                "repo": "langchain-ai/langgraph",
                "category": "智能体状态图",
                "focus": "状态机与死锁防护",
                "release": {"tag_name": "v0.2.1", "name": "Release v0.2.1", "body": "Fix agent cycle", "published_at": "2026-09-30"}
            }
        ]
        target_digest = Path(self.test_dir) / "RADAR_DIGEST.md"
        with patch("scripts.network_radar.DIGEST_FILE", target_digest), \
             patch("scripts.network_radar.KNOWLEDGE_DIR", Path(self.test_dir)):
            GitHubRadarScout._write_digest(mock_results, "TEST_TRIGGER", "2026-09-30 10:00:00")

        self.assertTrue(target_digest.exists())
        content = target_digest.read_text(encoding="utf-8")
        self.assertIn("反重力开源前沿雷达情报简报", content)
        self.assertIn("langchain-ai/langgraph", content)
        self.assertIn("TEST_TRIGGER", content)

    def test_network_detector_mock(self):
        """测试网络嗅探器分支"""
        with patch.object(NetworkDetector, "is_windows_online", return_value=False):
            self.assertFalse(NetworkDetector.check_connectivity())

        with patch.object(NetworkDetector, "is_windows_online", return_value=True), \
             patch.object(NetworkDetector, "can_reach_host", return_value=True):
            self.assertTrue(NetworkDetector.check_connectivity())

if __name__ == "__main__":
    unittest.main()
