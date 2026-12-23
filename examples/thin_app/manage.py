"""Thin-stub project manager delegating to the shared agy-core substrate.

Layer 3 (Business App) stays zero-duplication: updating `agy-core` updates every
child project's management commands immediately.
"""
from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    try:
        from agy_builder.runtime_manage import run_project_manager
    except ImportError as exc:
        sys.stderr.write(
            f"[thin_app] agy-core is not installed in this Python environment: {exc}\n"
            "Run: pip install -e ../..  (or: pip install git+https://github.com/mistriver-lab/agy-core.git)\n"
        )
        return 1
    return run_project_manager(Path(__file__).resolve().parent, sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
