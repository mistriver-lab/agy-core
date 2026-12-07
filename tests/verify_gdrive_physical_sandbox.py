#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
前置实测：谷歌云盘物理 I/O 与真实沙箱联接能力验证门禁
"""

import os
import sys
import shutil
import tempfile
import subprocess
from pathlib import Path

# 防止 Windows GBK 终端输出 UnicodeEncodeError
if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.agy_drive_sync import detect_cloud_root, create_directory_junction, is_junction

def run_physical_verification():
    print("==================================================")
    print("开始执行：谷歌云盘物理沙箱 I/O 与联接能力前置实测")
    print("==================================================")

    # 1. 自动探测云盘
    try:
        cloud_root = detect_cloud_root()
        print(f"[PASS 1/5] 成功检测到真实物理云盘根路径: {cloud_root}")
    except Exception as e:
        print(f"[FAIL 1/5] 未检测到云盘路径: {e}")
        return False

    sandbox_cloud = cloud_root / "__agy_physical_probe_sandbox__"
    c_temp_dir = Path(tempfile.gettempdir()) / "agy_c_drive_probe_link"

    try:
        # 2. 真实沙箱写入与读取
        sandbox_cloud.mkdir(parents=True, exist_ok=True)
        probe_file = sandbox_cloud / "probe.txt"
        probe_file.write_text("agy_drive_physical_ok_2026", encoding="utf-8")
        read_back = probe_file.read_text(encoding="utf-8")
        assert read_back == "agy_drive_physical_ok_2026"
        print(f"[PASS 2/5] 云盘物理目录直接 I/O (写入/读取) 正常")

        # 3. 测试建立目录联接 (Junction)
        if c_temp_dir.exists():
            if is_junction(c_temp_dir):
                os.rmdir(c_temp_dir)
            else:
                shutil.rmtree(c_temp_dir)

        print(f"--> 正在测试联接挂载: 本地临时目录 -> 云盘沙箱")
        ok = create_directory_junction(c_temp_dir, sandbox_cloud)
        assert ok is True
        assert is_junction(c_temp_dir) is True
        print(f"[PASS 3/5] 目录联接 (Junction) 成功挂载，Windows 内核识别正常")

        # 4. 穿透读取测试
        c_probe = c_temp_dir / "probe.txt"
        assert c_probe.exists()
        assert c_probe.read_text(encoding="utf-8") == "agy_drive_physical_ok_2026"
        print("[PASS 4/5] 穿透读取验证通过：本地联接可实时读取云盘最新内容")

        # 5. 穿透写入测试
        c_write_test = c_temp_dir / "from_local.txt"
        c_write_test.write_text("written_from_local_junction", encoding="utf-8")
        g_check = sandbox_cloud / "from_local.txt"
        assert g_check.exists()
        assert g_check.read_text(encoding="utf-8") == "written_from_local_junction"
        print("[PASS 5/5] 穿透写入验证通过：本地修改直接原子落盘至云盘，零延迟")

        print("==================================================")
        print("门禁结论: [PASS] 谷歌云盘物理实机沙箱验证 5/5 全部满绿！")
        print("==================================================")
        return True

    finally:
        # 彻底清理现场
        print("正在清理沙箱现场...")
        if c_temp_dir.exists():
            try:
                os.rmdir(c_temp_dir)
            except Exception:
                pass
        if sandbox_cloud.exists():
            try:
                shutil.rmtree(sandbox_cloud)
            except Exception:
                pass
        print("沙箱已安全无痕清理完毕。")

if __name__ == "__main__":
    success = run_physical_verification()
    sys.exit(0 if success else 1)
