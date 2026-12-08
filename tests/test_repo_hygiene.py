"""
测试仓库卫生与缓存隔离门禁 (SPEC-09 & SPEC-14)
确保 .agents/cache 等运行时缓存不被 git 跟踪，避免工作区反复变脏。
"""
import subprocess
import shutil
import pytest
from pathlib import Path

pytestmark = pytest.mark.slow

ROOT = Path(__file__).resolve().parent.parent

def test_agents_cache_is_not_tracked_by_git():
    """断言 .agents/cache 目录下的文件没有被 git 索引跟踪"""
    res = subprocess.run(
        ["git", "ls-files", ".agents/cache"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True
    )
    tracked_files = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    assert not tracked_files, f"发现 .agents/cache 目录仍有文件被 git 跟踪: {tracked_files}"

def test_agents_cache_is_gitignored():
    """断言 .agents/cache/.doc_catalog_cache.json 命中 .gitignore 规则"""
    res = subprocess.run(
        ["git", "check-ignore", ".agents/cache/.doc_catalog_cache.json"],
        cwd=str(ROOT),
        capture_output=True,
        text=True
    )
    assert res.returncode == 0, "期望 .agents/cache/.doc_catalog_cache.json 被 .gitignore 命中，实际返回非0"

def test_data_dir_is_gitignored():
    """断言 data/ 目录被 .gitignore 忽略且未被 git 跟踪"""
    res_track = subprocess.run(
        ["git", "ls-files", "data/"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True
    )
    assert not res_track.stdout.strip(), f"data/ 目录下有文件被 git 跟踪: {res_track.stdout}"
    
    res_ignore = subprocess.run(
        ["git", "check-ignore", "data/sample.json"],
        cwd=str(ROOT),
        capture_output=True,
        text=True
    )
    assert res_ignore.returncode == 0, "期望 data/sample.json 被 .gitignore 命中，实际返回非0"
