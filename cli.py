"""
Antigravity 2.0 & Gemini Project Builder - CLI 入口
"""
import sys
from pathlib import Path

# 将当前目录添加至 sys.path
root_dir = Path(__file__).resolve().parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.cli import main

if __name__ == "__main__":
    main()
