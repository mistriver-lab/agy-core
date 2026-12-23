#!/usr/bin/env python3
"""Release version consistency guard (SPEC-41).

Validates that:
1. ``pyproject.toml`` declares a valid SemVer ``[project].version`` (no ad-hoc
   multi-hyphen prerelease suffixes like ``0.1.0-beta.68-b191``).
2. ``CHANGELOG.md`` contains a matching top release heading for that version
   (ignoring an optional leading ``Unreleased`` heading).
3. When ``--tag`` is supplied (e.g. from GitHub Release ``GITHUB_REF_NAME``),
   the tag starts with ``v`` and exactly matches ``v<pyproject.version>``.

Zero third-party dependencies; compatible with Python 3.9+.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Optional

SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-(?:alpha|beta|rc)\.(?:0|[1-9]\d*))?"
    r"(?:\+[0-9A-Za-z.-]+)?$"
)

_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_VERSION_KV_RE = re.compile(r'^\s*version\s*=\s*["\']([^"\']+)["\']\s*(?:#.*)?$')
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_VERSION_TOKEN_RE = re.compile(r"\bv?(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)\b")


def extract_pyproject_version(pyproject_path: Path) -> Optional[str]:
    """Extract ``[project].version`` from ``pyproject.toml`` without tomllib."""
    in_project_section = False
    for raw_line in pyproject_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        sec_match = _SECTION_RE.match(line)
        if sec_match:
            in_project_section = sec_match.group(1).strip() == "project"
            continue
        if in_project_section:
            ver_match = _VERSION_KV_RE.match(raw_line)
            if ver_match:
                return ver_match.group(1).strip()
    return None


def extract_latest_changelog_version(changelog_path: Path) -> Optional[str]:
    """Return the first version token found in ``##`` headings of CHANGELOG.md."""
    for raw_line in changelog_path.read_text(encoding="utf-8").splitlines():
        h2_match = _H2_RE.match(raw_line.strip())
        if not h2_match:
            continue
        heading = h2_match.group(1)
        if "unreleased" in heading.lower():
            continue
        ver_match = _VERSION_TOKEN_RE.search(heading)
        if ver_match:
            return ver_match.group(1)
    return None


def validate_release_version(root: Path, tag: Optional[str] = None) -> List[str]:
    """Validate version consistency under ``root``. Returns list of error strings."""
    errors: List[str] = []
    pyproject_path = root / "pyproject.toml"
    changelog_path = root / "CHANGELOG.md"

    if not pyproject_path.is_file():
        return [f"Missing pyproject.toml at {pyproject_path}"]

    version = extract_pyproject_version(pyproject_path)
    if not version:
        errors.append("Could not find [project].version in pyproject.toml")
        return errors

    if not SEMVER_RE.match(version):
        errors.append(
            f"Invalid SemVer in pyproject.toml: {version!r} "
            "(expected X.Y.Z or X.Y.Z-(alpha|beta|rc).N[+build])"
        )

    if not changelog_path.is_file():
        errors.append(f"Missing CHANGELOG.md at {changelog_path}")
    else:
        latest_changelog = extract_latest_changelog_version(changelog_path)
        if not latest_changelog:
            errors.append("Could not find any versioned '##' heading in CHANGELOG.md")
        elif latest_changelog != version:
            errors.append(
                f"CHANGELOG.md top version ({latest_changelog!r}) does not match "
                f"pyproject.toml version ({version!r})"
            )

    if tag is not None:
        clean_tag = tag.strip()
        expected_tag = f"v{version}"
        if not clean_tag.startswith("v"):
            errors.append(
                f"Release tag {clean_tag!r} must start with 'v' (expected {expected_tag!r})"
            )
        elif clean_tag != expected_tag:
            errors.append(
                f"Release tag {clean_tag!r} does not match pyproject.toml version "
                f"(expected {expected_tag!r})"
            )

    return errors


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify pyproject.toml, CHANGELOG.md, and optional Git Tag consistency."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Repository root directory (default: current working directory).",
    )
    parser.add_argument(
        "--tag",
        type=str,
        default=None,
        help="Optional release Git tag (e.g. v0.5.0) to verify against pyproject.toml.",
    )
    args = parser.parse_args(argv)

    errors = validate_release_version(args.root.resolve(), tag=args.tag)
    if errors:
        print("[FAIL] Release version consistency check failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    version = extract_pyproject_version(args.root.resolve() / "pyproject.toml")
    tag_info = f" | tag={args.tag}" if args.tag else ""
    print(f"[PASS] Release version consistency verified: version={version}{tag_info}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
