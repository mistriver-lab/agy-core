"""
Antigravity 2.0 - Background Automated Test Watcher Daemon
实时监听代码文件修改 (Ctrl+S)，无需手动敲命令，自动触发测试验证
"""
import os
import sys
import time
import subprocess
from pathlib import Path
from typing import Dict, Set

# Windows GBK 终端 Unicode 编码安全防护
try:
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except (AttributeError, OSError, ValueError) as e:
    sys.stderr.write(f"Encoding init notice: {e}\n")

ROOT_DIR = Path(__file__).resolve().parent.parent
WATCH_DIRS = [ROOT_DIR / "agy_builder", ROOT_DIR / "tests", ROOT_DIR / "scripts"]
WATCH_EXTENSIONS = {".py", ".json", ".md"}

def get_file_mtimes() -> Dict[str, float]:
    """扫描监控目录中所有受控文件的修改时间戳"""
    mtimes = {}
    for d in WATCH_DIRS:
        if not d.exists():
            continue
        for root, dirs, files in os.walk(d):
            # 过滤临时缓存目录
            dirs[:] = [sub for sub in dirs if sub not in {".pytest_cache", "__pycache__", ".git", ".snapshots"}]
            for f in files:
                f_path = Path(root) / f
                if f_path.suffix.lower() in WATCH_EXTENSIONS:
                    try:
                        mtimes[str(f_path)] = f_path.stat().st_mtime
                    except OSError as e:
                        sys.stderr.write(f"Failed to stat {f_path}: {e}\n")
    return mtimes

def run_tests():
    """执行测试并输出带状态的反馈"""
    print("\n" + "=" * 60)
    print(f"🧪 [{time.strftime('%H:%M:%S')}] 变动捕获：正在自动执行全量回归测试...")
    print("=" * 60)
    start_t = time.time()
    res = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q", "--tb=short"], cwd=str(ROOT_DIR))
    dur = time.time() - start_t
    if res.returncode == 0:
        print(f"✅ [100% 满绿通过] 自动化测试验证全部通过！(耗时: {dur:.2f}s)")
    else:
        print(f"❌ [测试失败] 检测到回归缺陷 (耗时: {dur:.2f}s)，请根据上方报错进行修复！")
    print("=" * 60 + "\n👀 继续实时监听文件变动中 (按 Ctrl+C 退出)...")

def main():
    print("=" * 65)
    print("🌌 Antigravity 2.0 - 实时代码变动与自动化测试监听守护进程")
    print(f"📂 监听目录: {', '.join(d.name for d in WATCH_DIRS if d.exists())}")
    print("👀 状态: 守护中 (保存任意代码文件即刻自动跑测试)...")
    print("=" * 65)

    last_snapshot = get_file_mtimes()
    
    # 首次启动先跑一次全绿验证
    run_tests()

    try:
        while True:
            time.sleep(0.8)  # 800ms 防抖轮询
            current_snapshot = get_file_mtimes()
            
            # 检测变更、新增或删除
            changed = []
            for path, mtime in current_snapshot.items():
                if path not in last_snapshot or mtime > last_snapshot[path]:
                    changed.append(Path(path).name)

            if changed:
                print(f"\n⚡ 检测到 {len(changed)} 个文件发生更新: {', '.join(changed[:3])}")
                run_tests()
                last_snapshot = get_file_mtimes()

    except KeyboardInterrupt:
        print("\n🛑 自动化测试监听守护已安全退出。")

if __name__ == "__main__":
    main()
