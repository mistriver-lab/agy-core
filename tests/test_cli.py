"""
Unit tests for Antigravity Project Builder CLI commands and arguments
"""
import sys
import unittest
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.cli import main

class TestCLI(unittest.TestCase):
    def test_cli_rollback_help(self):
        sys_argv_backup = sys.argv
        sys.argv = ["cli.py", "rollback", "--help"]
        try:
            with self.assertRaises(SystemExit) as cm:
                main()
            self.assertEqual(cm.exception.code, 0)
        finally:
            sys.argv = sys_argv_backup

if __name__ == "__main__":
    unittest.main()
