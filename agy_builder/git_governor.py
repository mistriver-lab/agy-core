"""AGY-OS Lightweight Git Governor (极简轻拦截 Git 治理内核)."""
from __future__ import annotations

import logging
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

MAIN_BRANCH_NAMES = frozenset({"main", "master", "develop", "dev"})
SECRET_FILE_NAMES = frozenset({
    ".env", ".env.local", ".env.production", ".env.secret",
    "id_rsa", "id_ed25519", "credentials.json", "secrets.json",
})
SECRET_EXTENSIONS = (".key", ".pem", ".p12", ".pfx")
DEFAULT_STALE_BRANCH_DAYS = 14
PRE_COMMIT_MARKER = "# AGY-OS Managed Pre-commit Gate"
_CONVENTIONAL_COMMIT_RE = re.compile(
    r"^(?:feat|fix|test|docs|refactor|chore|perf|ci|build|style)(?:\([^)]+\))?:\s+\S+"
)
DEFAULT_GITIGNORE_RULES: Tuple[str, ...] = (
    "__pycache__/", "*.py[cod]", "*$py.class", ".pytest_cache/",
    ".mypy_cache/", ".ruff_cache/", ".venv/", "venv/", "dist/", "build/", "*.egg-info/",
    ".gemini/antigravity/", ".gemini/logs/", ".agents/memory/", ".snapshots/", "*.log",
    ".env", ".env.local", ".env.production", ".env.secret",
    "id_rsa", "id_ed25519", "credentials.json", "secrets.json",
    "*.key", "*.pem", "*.p12", "*.pfx",
)


def _run_git(args: List[str], cwd: Path, timeout: float = 1.5) -> Tuple[int, str, str]:
    try:
        res = subprocess.run(
            ["git", *args], cwd=str(cwd), capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
        return res.returncode, res.stdout, res.stderr
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        logger.debug("git %s 失败 [%s]: %s", " ".join(args), cwd, exc)
        return -1, "", str(exc)


def detect_sensitive_paths(paths: List[str]) -> List[str]:
    hits: List[str] = []
    for raw in paths:
        norm = raw.strip().strip('"').replace("\\", "/")
        if not norm:
            continue
        name = Path(norm).name.lower()
        if name.endswith((".example", ".sample", ".template")):
            continue
        if name in SECRET_FILE_NAMES or name.startswith(".env.") or name.endswith(SECRET_EXTENSIONS):
            hits.append(norm)
    return sorted(set(hits))


def inspect_git_health(
    repo_dir: Union[str, Path],
    *,
    stale_days: int = DEFAULT_STALE_BRANCH_DAYS,
    check_stale_branches: bool = True,
) -> Dict[str, Any]:
    target = Path(repo_dir).resolve()
    base: Dict[str, Any] = {
        "is_repo": False, "branch": "none", "is_clean": True,
        "dirty_count": 0, "staged_count": 0, "unstaged_count": 0,
        "untracked_count": 0, "recent_commit": "", "has_remote": False,
        "remotes": [], "upstream": "", "ahead": 0, "behind": 0,
        "stale_branches": [], "warnings": [], "health": "NONE",
    }
    if not (target / ".git").exists():
        return base
    rc, out, _ = _run_git(["status", "--porcelain=v2", "--branch"], target)
    if rc != 0:
        base.update({"is_repo": True, "branch": "git_error", "warnings": ["Git 状态探测异常"], "health": "YELLOW"})
        return base
    branch, upstream = "HEAD", ""
    ahead = behind = dirty = staged = unstaged = untracked = 0
    for line in out.splitlines():
        if line.startswith("# branch.head "):
            h = line[14:].strip()
            branch = "HEAD" if not h or h == "(detached)" else h
        elif line.startswith("# branch.upstream "):
            upstream = line[18:].strip()
        elif line.startswith("# branch.ab "):
            parts = line[12:].split()
            if len(parts) >= 2:
                ahead, behind = abs(int(parts[0])), abs(int(parts[1]))
        elif line.startswith(("1 ", "2 ")):
            dirty += 1
            xy = line.split(" ", 2)[1]
            if len(xy) >= 2:
                staged += int(xy[0] != ".")
                unstaged += int(xy[1] != ".")
        elif line.startswith("u "):
            dirty += 1
            unstaged += 1
        elif line.startswith("? "):
            dirty += 1
            untracked += 1
    l_rc, l_out, _ = _run_git(["log", "-1", "--oneline"], target)
    r_rc, r_out, _ = _run_git(["remote"], target)
    remotes = [r.strip() for r in r_out.splitlines() if r.strip()] if r_rc == 0 else []
    stale: List[str] = []
    if check_stale_branches:
        b_rc, b_out, _ = _run_git(["for-each-ref", "--format=%(refname:short)|%(committerdate:unix)", "refs/heads/"], target)
        if b_rc == 0:
            cutoff = time.time() - stale_days * 86400
            for row in b_out.splitlines():
                if "|" not in row:
                    continue
                bn, ts_s = row.rsplit("|", 1)
                bn = bn.strip()
                if bn in MAIN_BRANCH_NAMES:
                    continue
                try:
                    if float(ts_s) < cutoff:
                        stale.append(bn)
                except ValueError as exc:
                    logger.debug("非法分支时间戳 [%s]: %s", row, exc)
    warnings: List[str] = []
    if dirty > 0:
        warnings.append(f"工作区有 {dirty} 项未提交变更 (暂存{staged}/修改{unstaged}/未跟踪{untracked})")
    if not remotes:
        warnings.append("未配置远端备份 (git remote 为空)")
    elif ahead > 0:
        warnings.append(f"本地领先远端 {ahead} 个提交未推送 (git push)")
    if behind > 0:
        warnings.append(f"本地落后远端 {behind} 个提交 (建议 git pull --rebase)")
    if stale:
        warnings.append(f"存在 {len(stale)} 个超 {stale_days} 天未活跃分支: {', '.join(stale[:3])}")
    return {
        "is_repo": True, "branch": branch, "is_clean": dirty == 0,
        "dirty_count": dirty, "staged_count": staged, "unstaged_count": unstaged,
        "untracked_count": untracked, "recent_commit": l_out.strip() if l_rc == 0 else "",
        "has_remote": bool(remotes), "remotes": remotes, "upstream": upstream,
        "ahead": ahead, "behind": behind, "stale_branches": stale,
        "warnings": warnings, "health": "GREEN" if not warnings else "YELLOW",
    }


def create_checkpoint_commit(
    repo_dir: Union[str, Path],
    message: str,
    *,
    skip_hooks: bool = False,
    stage_all: bool = True,
    files: Optional[List[str]] = None,
    require_conventional: bool = False,
) -> Dict[str, Any]:
    target = Path(repo_dir).resolve()
    msg = (message or "chore: checkpoint").strip()
    if require_conventional and not _CONVENTIONAL_COMMIT_RE.match(msg):
        return {
            "committed": False,
            "blocked": True,
            "reason": "invalid_commit_message",
            "message": msg,
        }
    health = inspect_git_health(target, check_stale_branches=False)
    if not health["is_repo"]:
        return {"committed": False, "skipped": True, "reason": "not_a_git_repo"}
    if health["is_clean"]:
        return {"committed": False, "skipped": True, "reason": "working_tree_clean", "branch": health["branch"]}

    target_files = [str(f).strip() for f in (files or []) if str(f).strip()]
    if target_files:
        hits = detect_sensitive_paths(target_files)
        if hits:
            return {"committed": False, "blocked": True, "reason": "sensitive_files_detected", "sensitive_files": hits}
        a_rc, a_out, a_err = _run_git(["add", "--", *target_files], target, timeout=5.0)
        if a_rc != 0:
            return {"committed": False, "error": (a_err or a_out).strip()}
        cmd = ["commit", "-m", msg] + (["--no-verify"] if skip_hooks else []) + ["--", *target_files]
        files_count = len(target_files)
    else:
        s_rc, s_out, s_err = _run_git(["-c", "core.quotepath=false", "status", "--porcelain", "-uall"], target, timeout=5.0)
        if s_rc != 0:
            return {"committed": False, "blocked": True, "reason": "status_check_failed", "error": (s_err or s_out).strip()}
        cands = [
            ln[3:].split(" -> ", 1)[-1].strip()
            for ln in s_out.splitlines()
            if len(ln) >= 4 and ln[:2] not in ("D ", " D", "DD")
        ]
        hits = detect_sensitive_paths(cands)
        if hits:
            return {"committed": False, "blocked": True, "reason": "sensitive_files_detected", "sensitive_files": hits}
        if stage_all:
            a_rc, a_out, a_err = _run_git(["add", "-A"], target, timeout=5.0)
            if a_rc != 0:
                return {"committed": False, "error": (a_err or a_out).strip()}
        cmd = ["commit", "-m", msg] + (["--no-verify"] if skip_hooks else [])
        files_count = health["dirty_count"]

    c_rc, c_out, c_err = _run_git(cmd, target, timeout=15.0)
    if c_rc != 0:
        return {"committed": False, "error": (c_err or c_out).strip()}
    sh_rc, sh_out, _ = _run_git(["rev-parse", "--short", "HEAD"], target)
    return {
        "committed": True, "commit_sha": sh_out.strip() if sh_rc == 0 else "",
        "branch": health["branch"], "message": msg, "files_committed": files_count,
    }


def format_preflight_git_lines(git_info: Dict[str, Any]) -> List[str]:
    branch = git_info.get("branch", "none")
    is_clean = git_info.get("is_clean", True)
    dirty_n = git_info.get("dirty_count", 0)
    wt = "干净" if is_clean else (f"存在 {dirty_n} 项未提交变更" if dirty_n else "存在未提交变更")
    rem = ""
    if git_info.get("is_repo"):
        if not git_info.get("has_remote"):
            rem = " | 远端 [未配置]"
        else:
            a, b = int(git_info.get("ahead", 0)), int(git_info.get("behind", 0))
            tag = "已同步" if (a == 0 and b == 0) else f"+{a}/-{b}"
            remote_name = (git_info.get("remotes") or ["origin"])[0]
            rem = f" | 远端 [{remote_name}:{tag}]"
    lines = [f"Git 状态: 分支 [{branch}] | 工作区 [{wt}]{rem}"]
    if git_info.get("recent_commit"):
        lines.append(f"最近提交: {git_info['recent_commit']}")
    for w in (git_info.get("warnings") or [])[:3]:
        lines.append(f"Git 提醒: ⚠️ {w}")
    return lines


def merge_gitignore(repo_dir: Union[str, Path], extra_rules: Optional[List[str]] = None) -> Dict[str, Any]:
    target = Path(repo_dir).resolve()
    gi_path = target / ".gitignore"
    existed = gi_path.exists()
    raw = gi_path.read_text(encoding="utf-8", errors="replace") if existed else ""
    existing = {ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")}
    missing: List[str] = []
    for rule in (*DEFAULT_GITIGNORE_RULES, *(extra_rules or ())):
        r = rule.strip()
        if r and r not in existing and r not in missing:
            missing.append(r)
    if missing:
        block = "# AGY-OS Git Governor Managed Rules\n" + "\n".join(missing) + "\n"
        if existed and raw:
            sep = "\n" if raw.endswith("\n") else "\n\n"
            gi_path.write_text(raw + sep + block, encoding="utf-8")
        else:
            gi_path.write_text(block, encoding="utf-8")
    return {"path": str(gi_path), "created": not existed and bool(missing), "added": missing, "added_count": len(missing)}


def _install_pre_commit_hook(target: Path, force: bool = False) -> Dict[str, Any]:
    git_dir = target / ".git"
    if not git_dir.is_dir():
        return {"installed": False, "status": "skipped_no_git_dir", "path": ""}
    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_path = hooks_dir / "pre-commit"
    if hook_path.exists() and not force:
        cur = hook_path.read_text(encoding="utf-8", errors="replace")
        if PRE_COMMIT_MARKER in cur or "Antigravity 2.0+ Git Pre-commit" in cur:
            return {"installed": False, "status": "already_installed", "path": str(hook_path)}
        return {"installed": False, "status": "preserved_custom", "path": str(hook_path)}
    script = (
        "#!/usr/bin/env sh\n"
        f"{PRE_COMMIT_MARKER}\n"
        "if [ -f \"tests/test_smoke.py\" ]; then TARGET=\"tests/test_smoke.py\"\n"
        "elif [ -d \"tests\" ]; then TARGET=\"tests\"\n"
        "else exit 0; fi\n"
        "PY=python; command -v python >/dev/null 2>&1 || PY=python3\n"
        "\"$PY\" -m pytest \"$TARGET\" -q\n"
        "RC=$?; if [ \"$RC\" -ne 0 ] && [ \"$RC\" -ne 5 ]; then exit \"$RC\"; fi\n"
        "exit 0\n"
    )
    with open(hook_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(script)
    try:
        os.chmod(hook_path, hook_path.stat().st_mode | 0o111)
    except OSError as exc:
        logger.debug("设置 pre-commit 可执行权限降级 [%s]: %s", hook_path, exc)
    return {"installed": True, "status": "installed", "path": str(hook_path)}


def bootstrap_git_repo(
    repo_dir: Union[str, Path],
    install_pre_commit: bool = True,
    *,
    initial_commit: bool = False,
    commit_message: str = "",
    default_branch: str = "main",
    force_hook: bool = False,
) -> Dict[str, Any]:
    target = Path(repo_dir).resolve()
    if not target.exists() or not target.is_dir():
        return {"ok": False, "status": "failed", "error": f"目录不存在: {target}", "repo_dir": str(target)}
    already_git = (target / ".git").exists()
    initialized = False
    if not already_git:
        rc, out, err = _run_git(["init", "-b", default_branch], target, timeout=5.0)
        if rc != 0:
            rc, out, err = _run_git(["init"], target, timeout=5.0)
        if rc != 0:
            return {"ok": False, "status": "failed", "error": (err or out or "git init failed").strip(), "repo_dir": str(target)}
        initialized = True
    gi_res = merge_gitignore(target)
    commit_res: Optional[Dict[str, Any]] = None
    if initial_commit:
        h_rc, _, _ = _run_git(["rev-parse", "--verify", "HEAD"], target)
        if h_rc != 0:
            un_rc, un_out, _ = _run_git(["config", "user.name"], target)
            if un_rc != 0 or not un_out.strip():
                _run_git(["config", "user.name", "Antigravity Builder"], target)
            ue_rc, ue_out, _ = _run_git(["config", "user.email"], target)
            if ue_rc != 0 or not ue_out.strip():
                _run_git(["config", "user.email", "builder@antigravity.local"], target)
            msg = commit_message or f"feat: initial scaffold for {target.name}"
            commit_res = create_checkpoint_commit(target, msg, skip_hooks=True, stage_all=True)
    hook_res = _install_pre_commit_hook(target, force=force_hook) if install_pre_commit else {"installed": False, "status": "skipped", "path": ""}
    b_rc, b_out, _ = _run_git(["symbolic-ref", "--short", "HEAD"], target)
    branch = b_out.strip() if b_rc == 0 and b_out.strip() else default_branch
    return {
        "ok": True, "status": "initialized" if initialized else "already_git",
        "repo_dir": str(target), "branch": branch,
        "initialized": initialized, "already_git": already_git,
        "gitignore_created": gi_res["created"], "gitignore_added": gi_res["added"],
        "gitignore_added_count": gi_res["added_count"],
        "pre_commit_installed": hook_res["installed"], "pre_commit_status": hook_res["status"],
        "initial_commit": commit_res,
    }
