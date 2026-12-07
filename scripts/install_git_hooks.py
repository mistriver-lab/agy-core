"""
Antigravity 2.0 - Git Pre-commit Hook Installer
将自动化测试门禁安装至 .git/hooks/pre-commit，确保每次 git commit 前自动运行测试
"""
import os
import sys
from pathlib import Path

# Windows GBK 终端 Unicode 编码安全防护
try:
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except (AttributeError, OSError, ValueError) as e:
    sys.stderr.write(f"Encoding init notice: {e}\n")

def install_hook(repo_dir: str = ".") -> bool:
    repo_path = Path(repo_dir).resolve()
    git_dir = repo_path / ".git"
    if not git_dir.exists():
        print(f"❌ 未检测到 Git 仓库目录: {git_dir}")
        return False

    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)

    pre_commit_file = hooks_dir / "pre-commit"
    hook_content = (
        "#!/usr/bin/env sh\n"
        "# Antigravity 2.0+ Git Pre-commit Automated Verification Gate\n"
        "echo \"🧪 [Git Pre-commit Hook] 正在自动执行核心单元与回归测试验证...\"\n"
        "python -m agy_builder.gatekeeper verify --quick 2>/dev/null || python -m pytest tests/ -q\n"
        "if [ $? -ne 0 ]; then\n"
        "    echo \"❌ [Commit 被拒绝] 自动化回归测试未通过，禁止将存在缺陷的代码提交至版本库！\"\n"
        "    exit 1\n"
        "fi\n"
        "echo \"✅ [Git Pre-commit Hook] 自动化测试验证全部通过 (100% 满绿)，准予提交！\"\n"
        "exit 0\n"
    )

    pre_commit_file.write_text(hook_content, encoding="utf-8")
    print(f"✅ [Git Pre-commit 门禁] 成功安装至: {pre_commit_file}")
    return True

if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    install_hook(target)
