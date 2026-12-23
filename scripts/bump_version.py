#!/usr/bin/env python3
"""Universal Conventional-Commits SemVer bump helper (SPEC-41).

Zero third-party dependencies; compatible with Python 3.9+.
Supports:
- Python packages (`pyproject.toml` [project].version)
- Node packages (`package.json` "version")
- Generic / iOS projects (`VERSION` or `VERSION.<app>`, plus optional XcodeGen
  `project.yml` MARKETING_VERSION sync)
- Single-product tags (`vX.Y.Z`) and monorepo scoped tags (`--tag-prefix <app>/v`)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import List, Optional, Sequence, Tuple

SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre_label>alpha|beta|rc)\.(?P<pre_num>[1-9]\d*))?$"
)

CONVENTIONAL_RE = re.compile(
    r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?:\s*(?P<desc>.+)$"
)

BUMP_RANK = {"none": 0, "patch": 1, "minor": 2, "major": 3}

_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_PYPROJECT_VER_RE = re.compile(r'^(\s*version\s*=\s*["\'])([^"\']+)(["\']\s*(?:#.*)?)$')


@dataclass(frozen=True)
class SemVer:
    major: int
    minor: int
    patch: int
    pre_label: Optional[str] = None
    pre_num: Optional[int] = None

    @classmethod
    def parse(cls, raw: str) -> "SemVer":
        text = raw.strip().lstrip("v")
        match = SEMVER_RE.match(text)
        if not match:
            raise ValueError(f"Invalid SemVer string: {raw!r}")
        pre_label = match.group("pre_label")
        pre_num = int(match.group("pre_num")) if match.group("pre_num") else None
        return cls(
            major=int(match.group("major")),
            minor=int(match.group("minor")),
            patch=int(match.group("patch")),
            pre_label=pre_label,
            pre_num=pre_num,
        )

    @property
    def core(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    @property
    def is_prerelease(self) -> bool:
        return self.pre_label is not None

    def __str__(self) -> str:
        if self.pre_label is not None and self.pre_num is not None:
            return f"{self.core}-{self.pre_label}.{self.pre_num}"
        return self.core


def classify_commit(subject: str, body: str = "") -> Tuple[str, Optional[str]]:
    """Return (bump_level, scope) for a single Conventional Commit message."""
    match = CONVENTIONAL_RE.match(subject.strip())
    if not match:
        return ("none", None)

    ctype = match.group("type").lower()
    scope = match.group("scope").lower() if match.group("scope") else None
    breaking = (
        bool(match.group("breaking"))
        or ("BREAKING CHANGE:" in body)
        or ("BREAKING-CHANGE:" in body)
    )

    if breaking:
        return ("major", scope)
    if ctype == "feat":
        return ("minor", scope)
    if ctype in {"fix", "perf", "revert"}:
        return ("patch", scope)
    return ("none", scope)


def determine_bump_from_commits(commits: Sequence[Tuple[str, str]]) -> str:
    """Return highest bump level ('none'|'patch'|'minor'|'major') across commits."""
    best = "none"
    for subject, body in commits:
        level, _ = classify_commit(subject, body)
        if BUMP_RANK[level] > BUMP_RANK[best]:
            best = level
    return best


def _bump_core(ver: SemVer, bump: str) -> SemVer:
    if bump == "major":
        return SemVer(ver.major + 1, 0, 0)
    if bump == "minor":
        return SemVer(ver.major, ver.minor + 1, 0)
    if bump == "patch":
        return SemVer(ver.major, ver.minor, ver.patch + 1)
    raise ValueError(f"Unsupported bump level: {bump!r}")


def compute_next_version(
    current: SemVer,
    bump: str,
    *,
    prerelease: Optional[str] = None,
    promote_major_from_zero: bool = False,
) -> SemVer:
    """Compute the next SemVer given current version and bump intent."""
    if bump == "graduate":
        return SemVer(current.major, current.minor, current.patch)
    if bump == "none":
        return current

    effective_bump = bump
    if effective_bump == "major" and current.major == 0 and not promote_major_from_zero:
        effective_bump = "minor"

    if prerelease:
        if current.is_prerelease and current.pre_label == prerelease and effective_bump == "patch":
            return SemVer(
                current.major,
                current.minor,
                current.patch,
                pre_label=prerelease,
                pre_num=(current.pre_num or 0) + 1,
            )
        target = _bump_core(current, effective_bump)
        return SemVer(target.major, target.minor, target.patch, pre_label=prerelease, pre_num=1)

    if current.is_prerelease and effective_bump == "patch":
        return SemVer(current.major, current.minor, current.patch)

    return _bump_core(current, effective_bump)


def detect_version_file(repo_root: Path, explicit: Optional[str] = None) -> Path:
    """Resolve the repository's single source of truth for version."""
    if explicit:
        return repo_root / explicit
    pyproject = repo_root / "pyproject.toml"
    if pyproject.is_file() and read_version_from_file(pyproject) is not None:
        return pyproject
    package_json = repo_root / "package.json"
    if package_json.is_file() and read_version_from_file(package_json) is not None:
        return package_json
    return repo_root / "VERSION"


def read_version_from_file(path: Path) -> Optional[str]:
    """Read version string from pyproject.toml, package.json, or plain VERSION file."""
    if not path.is_file():
        return None
    name = path.name.lower()
    if name == "pyproject.toml":
        in_project = False
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            sec = _SECTION_RE.match(stripped)
            if sec:
                in_project = sec.group(1).strip() == "project"
                continue
            if in_project:
                ver = _PYPROJECT_VER_RE.match(raw_line)
                if ver:
                    return ver.group(2).strip()
        return None
    if name == "package.json":
        data = json.loads(path.read_text(encoding="utf-8"))
        val = data.get("version")
        return str(val).strip() if isinstance(val, str) and val.strip() else None
    text = path.read_text(encoding="utf-8").strip()
    return text or None


def write_version_to_file(path: Path, new_version: str) -> None:
    """Update version in pyproject.toml, package.json, or plain VERSION file."""
    name = path.name.lower()
    if name == "pyproject.toml":
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        in_project = False
        replaced = False
        for idx, raw_line in enumerate(lines):
            stripped = raw_line.strip()
            sec = _SECTION_RE.match(stripped)
            if sec:
                in_project = sec.group(1).strip() == "project"
                continue
            if in_project:
                ver = _PYPROJECT_VER_RE.match(raw_line)
                if ver:
                    newline = "\r\n" if raw_line.endswith("\r\n") else ("\n" if raw_line.endswith("\n") else "")
                    body_no_nl = raw_line.rstrip("\r\n")
                    updated_body = _PYPROJECT_VER_RE.sub(rf"\g<1>{new_version}\g<3>", body_no_nl, count=1)
                    lines[idx] = f"{updated_body}{newline}"
                    replaced = True
                    break
        if not replaced:
            raise ValueError(f"Could not find [project].version in {path}")
        path.write_text("".join(lines), encoding="utf-8")
        return

    if name == "package.json":
        text = path.read_text(encoding="utf-8")
        updated, count = re.subn(
            r'("version"\s*:\s*")([^"]+)(")',
            rf"\g<1>{new_version}\g<3>",
            text,
            count=1,
        )
        if count == 0:
            raise ValueError(f'Could not find "version" in {path}')
        path.write_text(updated, encoding="utf-8")
        return

    path.write_text(f"{new_version}\n", encoding="utf-8")


def sync_project_yml_marketing_version(project_yml: Path, target_name: str, short_version: str) -> bool:
    """Update MARKETING_VERSION under targets.<target_name> in XcodeGen project.yml."""
    if not project_yml.is_file():
        return False
    lines = project_yml.read_text(encoding="utf-8").splitlines(keepends=True)
    in_target = False
    target_header = f"  {target_name}:"
    changed = False
    for idx, line in enumerate(lines):
        if line.startswith("  ") and not line.startswith("    ") and line.rstrip().endswith(":"):
            in_target = line.rstrip() == target_header
            continue
        if in_target and re.match(r"^\s+MARKETING_VERSION:\s*", line):
            new_line = re.sub(
                r'(MARKETING_VERSION:\s*)"[^"]*"',
                rf'\1"{short_version}"',
                line,
            )
            if new_line != line:
                lines[idx] = new_line
                changed = True
            break
    if changed:
        project_yml.write_text("".join(lines), encoding="utf-8")
    return changed


def _run_git(repo_root: Path, args: Sequence[str]) -> str:
    out = subprocess.check_output(["git", *args], cwd=repo_root, stderr=subprocess.DEVNULL)
    return out.decode("utf-8", errors="replace").strip()


def find_latest_tag(repo_root: Path, tag_prefix: str) -> Optional[str]:
    try:
        out = _run_git(repo_root, ["tag", "--list", f"{tag_prefix}*", "--sort=-creatordate"])
    except subprocess.CalledProcessError:
        return None
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    return lines[0] if lines else None


def collect_commits(
    repo_root: Path,
    *,
    since_ref: Optional[str],
    paths: Sequence[str],
    max_without_tag: int = 30,
) -> List[Tuple[str, str]]:
    cmd = ["log", "--format=%s%x1f%b%x1e"]
    if since_ref:
        cmd.append(f"{since_ref}..HEAD")
    else:
        cmd.extend(["-n", str(max_without_tag)])
    if paths:
        cmd.append("--")
        cmd.extend(paths)
    try:
        raw = _run_git(repo_root, cmd)
    except subprocess.CalledProcessError:
        return []

    commits: List[Tuple[str, str]] = []
    for entry in raw.split("\x1e"):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split("\x1f", 1)
        subject = parts[0].strip()
        body = parts[1].strip() if len(parts) > 1 else ""
        if subject:
            commits.append((subject, body))
    return commits


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Universal Conventional-Commits SemVer bump helper")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--version-file", default=None, help="Explicit version file (auto-detected if omitted)")
    parser.add_argument("--tag-prefix", default="v", help="Git tag prefix (e.g. 'v' or '<app>/v')")
    parser.add_argument("--path", action="append", default=[], help="Restrict git log scan to path (repeatable)")
    parser.add_argument("--since", default=None, help="Explicit git ref/tag to scan commits from")
    parser.add_argument(
        "--bump",
        choices=["auto", "major", "minor", "patch", "graduate"],
        default="auto",
        help="Override auto-detected bump level",
    )
    parser.add_argument(
        "--prerelease",
        choices=["alpha", "beta", "rc"],
        default=None,
        help="Emit a prerelease version (e.g. --prerelease beta)",
    )
    parser.add_argument(
        "--promote-major",
        action="store_true",
        help="Allow breaking changes on 0.x to jump directly to 1.0.0",
    )
    parser.add_argument("--project-yml", default=None, help="Optional XcodeGen project.yml path")
    parser.add_argument("--xcode-target", default=None, help="Optional XcodeGen target for MARKETING_VERSION sync")
    parser.add_argument("--write", action="store_true", help="Write updated version files")
    parser.add_argument("--dry-run", action="store_true", help="Preview only (default if --write is omitted)")
    parser.add_argument("--tag", action="store_true", help="Create annotated git tag after --write")
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve()
    version_path = detect_version_file(repo_root, explicit=args.version_file)
    raw_version = read_version_from_file(version_path)
    if not raw_version:
        print(f"ERROR: Could not read version from {version_path}", file=sys.stderr)
        return 1

    current = SemVer.parse(raw_version)
    since_ref = args.since or find_latest_tag(repo_root, args.tag_prefix)
    commits = collect_commits(repo_root, since_ref=since_ref, paths=args.path)
    detected_bump = determine_bump_from_commits(commits)
    chosen_bump = detected_bump if args.bump == "auto" else args.bump
    next_ver = compute_next_version(
        current,
        chosen_bump,
        prerelease=args.prerelease,
        promote_major_from_zero=args.promote_major,
    )
    next_tag = f"{args.tag_prefix}{next_ver}"

    print(f"Version file : {version_path.relative_to(repo_root)}")
    print(f"Since ref    : {since_ref or '(no matching tag; scanned recent commits)'}")
    print(f"Commits read : {len(commits)}")
    print(f"Detected bump: {detected_bump} (chosen: {chosen_bump})")
    print(f"Version      : {current} -> {next_ver}")
    print(f"Git tag      : {next_tag}")

    if not args.write or args.dry_run:
        print("Mode         : dry-run (pass --write to apply)")
        return 0

    if str(next_ver) == str(current):
        print("No version change to write.")
        return 0

    write_version_to_file(version_path, str(next_ver))
    updated_files = [str(version_path.relative_to(repo_root))]

    if args.project_yml and args.xcode_target:
        if sync_project_yml_marketing_version(repo_root / args.project_yml, args.xcode_target, next_ver.core):
            updated_files.append(args.project_yml)

    print(f"Updated      : {', '.join(updated_files)}")

    if args.tag:
        subprocess.check_call(
            ["git", "tag", "-a", next_tag, "-m", f"Release {next_tag}"],
            cwd=repo_root,
        )
        print(f"Created tag  : {next_tag}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
