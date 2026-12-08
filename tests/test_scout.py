"""
Antigravity 2.0 Project Builder - GitHub Scout Verification Test
"""
import unittest
from pathlib import Path
import sys

import pytest
pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.github_scout import GitHubScout

class TestGitHubScout(unittest.TestCase):
    def test_scout_analysis_flow(self):
        scout = GitHubScout()
        res = scout.analyze_and_propose("做一个智能短视频创作工具", "video ai generator")
        self.assertEqual(res["user_idea"], "做一个智能短视频创作工具")
        self.assertIn("antigravity_evolution_plan", res)
        self.assertGreaterEqual(len(res["antigravity_evolution_plan"]), 1)

if __name__ == "__main__":
    unittest.main()
