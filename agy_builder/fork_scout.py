"""Fork Scout & Open-Source Portability Inspector.

用于在开源协同场景下快速理解、评估与提取他人 Fork 魔改分支中的有效改动，
并在推送公版仓库前阻断个人路径/隐私硬编码泄漏。
"""
from __future__ import annotations

import ast
import logging
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

logger = logging.getLogger(__name__)

_HARDCODED_USER_PATH_RE = re.compile(
    r"""(?:[A-Za-z]:[/\\]{1,2}[Uu]sers[/\\]{1,2}|/Users/|/home/)([A-Za-z0-9_.-]+)"""
)
_SAFE_PLACEHOLDER_USERS = frozenset({"<user>", "<your_user>", "user", "alice", "bob", "runner", "runneradmin"})


@dataclass
class FileModSummary:
    """单个变更文件的结构化魔改摘要。"""

    path: str
    status: str  # A | M | D | R
    category: str
    added_symbols: List[str] = field(default_factory=list)
    removed_symbols: List[str] = field(default_factory=list)
    hardcoded_users: List[str] = field(default_factory=list)


def classify_repo_path(rel_path: str) -> str:
    """按路径特征将改动文件归类，便于快速判断魔改影响域。"""
    norm = rel_path.replace("\\", "/").lower()
    if norm.startswith("tests/") or "/test_" in norm:
        return "tests"
    if norm.startswith(("docs/", ".github/")) or norm.endswith((".md", ".txt", ".toml", ".yml", ".yaml")):
        return "docs_or_config"
    if "hook" in norm or "gate" in norm or "guard" in norm or "sentinel" in norm:
        return "hook_or_gate"
    if "cli" in norm or norm.endswith("gatekeeper.py"):
        return "cli_commands"
    if norm.endswith(".py"):
        return "core_or_module"
    return "other"


def extract_python_symbols(source: str) -> Set[str]:
    """通过 AST 提取模块中的类与函数签名名录（含 Class.method）。"""
    symbols: Set[str] = set()
    if not source.strip():
        return symbols
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        logger.debug("AST 解析失败，跳过符号提取: %s", exc)
        return symbols

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.add(node.name)
        elif isinstance(node, ast.ClassDef):
            symbols.add(node.name)
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.add(f"{node.name}.{child.name}")
    return symbols


def detect_hardcoded_user_paths(text: str) -> List[str]:
    """扫描文本中的真实硬编码用户目录名，过滤常见占位符与正则模板。"""
    found: Set[str] = set()
    for line in text.splitlines():
        if "re.compile(" in line:
            continue
        for match in _HARDCODED_USER_PATH_RE.finditer(line):
            username = match.group(1)
            if username.lower() not in _SAFE_PLACEHOLDER_USERS and not username.startswith("<"):
                found.add(username)
    return sorted(found)


def scan_portability_leaks(
    files: Sequence[Path],
    forbidden_tokens: Sequence[str] = (),
) -> List[Dict[str, Any]]:
    """扫描指定文件列表中的个人路径硬编码或敏感标识。"""
    leaks: List[Dict[str, Any]] = []
    for file_path in files:
        if not file_path.is_file():
            continue
        text = file_path.read_text(encoding="utf-8", errors="replace")
        users = detect_hardcoded_user_paths(text)
        matched_tokens = [tok for tok in forbidden_tokens if tok and tok in text]
        if users or matched_tokens:
            leaks.append(
                {
                    "file": str(file_path),
                    "hardcoded_users": users,
                    "forbidden_tokens": matched_tokens,
                }
            )
    return leaks


class ForkScout:
    """Git Fork 魔改侦察、AST 摘要与隔离试跑工具。"""

    @staticmethod
    def _run_git(repo_dir: Path, args: Sequence[str]) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.stdout

    @classmethod
    def _git_show_optional(cls, repo_dir: Path, ref: str, rel_path: str) -> str:
        proc = subprocess.run(
            ["git", "show", f"{ref}:{rel_path}"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc.stdout if proc.returncode == 0 else ""

    @classmethod
    def inspect_fork(
        cls,
        repo_dir: Path | str,
        base_ref: str = "main",
        target_ref: str = "HEAD",
    ) -> Dict[str, Any]:
        """对比 base_ref...target_ref 的魔改差异并生成 AST 符号级摘要。"""
        root = Path(repo_dir).resolve()
        raw_status = cls._run_git(root, ["diff", "--name-status", f"{base_ref}...{target_ref}"])

        files: List[FileModSummary] = []
        category_counts: Dict[str, int] = {}

        for line in raw_status.splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status_code = parts[0][0]
            rel_path = parts[-1].strip()
            category = classify_repo_path(rel_path)
            category_counts[category] = category_counts.get(category, 0) + 1

            added_syms: List[str] = []
            removed_syms: List[str] = []
            hardcoded_users: List[str] = []

            if rel_path.endswith(".py"):
                base_src = "" if status_code == "A" else cls._git_show_optional(root, base_ref, rel_path)
                target_src = "" if status_code == "D" else cls._git_show_optional(root, target_ref, rel_path)
                base_syms = extract_python_symbols(base_src)
                target_syms = extract_python_symbols(target_src)
                added_syms = sorted(target_syms - base_syms)
                removed_syms = sorted(base_syms - target_syms)
                hardcoded_users = detect_hardcoded_user_paths(target_src)

            files.append(
                FileModSummary(
                    path=rel_path,
                    status=status_code,
                    category=category,
                    added_symbols=added_syms,
                    removed_symbols=removed_syms,
                    hardcoded_users=hardcoded_users,
                )
            )

        dirty_files = [f.path for f in files if f.hardcoded_users]
        return {
            "repo_dir": str(root),
            "base_ref": base_ref,
            "target_ref": target_ref,
            "total_changed_files": len(files),
            "category_counts": category_counts,
            "dirty_hardcoded_files": dirty_files,
            "files": [
                {
                    "path": f.path,
                    "status": f.status,
                    "category": f.category,
                    "added_symbols": f.added_symbols,
                    "removed_symbols": f.removed_symbols,
                    "hardcoded_users": f.hardcoded_users,
                }
                for f in files
            ],
        }

    @staticmethod
    def render_fork_report(summary: Dict[str, Any]) -> str:
        """将 inspect_fork 结果渲染为易读的 Markdown 魔改雷达摘要。"""
        lines = [
            f"# Fork 魔改侦察报告 (`{summary['base_ref']} ... {summary['target_ref']}`)",
            f"- 变更文件总数: **{summary['total_changed_files']}**",
            f"- 分类分布: `{summary['category_counts']}`",
        ]
        if summary["dirty_hardcoded_files"]:
            lines.append(
                f"- ⚠️ 检测到硬编码用户路径（建议重写提取而非直接 cherry-pick）: `{summary['dirty_hardcoded_files']}`"
            )
        else:
            lines.append("- ✅ 未检测到硬编码用户路径，具备直接审查/提取条件")

        lines.append("\n## 变更明细")
        for item in summary["files"]:
            sym_info = ""
            if item["added_symbols"]:
                sym_info += f" | +符号: `{', '.join(item['added_symbols'][:8])}`"
            if item["removed_symbols"]:
                sym_info += f" | -符号: `{', '.join(item['removed_symbols'][:8])}`"
            if item["hardcoded_users"]:
                sym_info += f" | ⚠️硬编码用户: `{', '.join(item['hardcoded_users'])}`"
            lines.append(f"- `[{item['status']}]` `{item['path']}` ({item['category']}){sym_info}")
        return "\n".join(lines)

    @classmethod
    def create_sandbox_worktree(
        cls,
        repo_dir: Path | str,
        target_ref: str,
        worktree_dir: Path | str,
    ) -> Path:
        """在独立目录创建 git worktree 沙箱，用于零污染试跑 Fork 代码。"""
        root = Path(repo_dir).resolve()
        wt = Path(worktree_dir).resolve()
        cls._run_git(root, ["worktree", "add", "--detach", str(wt), target_ref])
        return wt

    @classmethod
    def remove_sandbox_worktree(cls, repo_dir: Path | str, worktree_dir: Path | str) -> None:
        """清理沙箱 worktree 目录。"""
        root = Path(repo_dir).resolve()
        wt = Path(worktree_dir).resolve()
        cls._run_git(root, ["worktree", "remove", "--force", str(wt)])
