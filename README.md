<div align="center">

# AGY Core

**Put a physical seatbelt on your AI coding agents — anti-amnesia memory, verify-before-commit locks, and token-bloat guardrails.**  
**Zero third-party dependencies. Pure Python standard library. Ready out of the box.**

[![AGY Core CI](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml/badge.svg)](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mistriver-lab/agy-core?color=blue)](https://github.com/mistriver-lab/agy-core/releases/latest)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-brightgreen.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

**English** | [简体中文](README_CN.md) · [Changelog](CHANGELOG.md) · [Architecture Specs](docs/specs/README.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

<br/>

![AGY Core Terminal Demo](assets/demo_terminal.svg)

</div>

---

## Why AGY Core?

Using AI to write a 30-line script is effortless. Using AI to build and maintain real repositories over long sessions quickly hits **4 painful walls**:

1. **Silent `except: pass` lies**: To make code "stop crashing," the agent silently swallows exceptions and claims everything works.
2. **Broken refactors with no safety net**: The agent edits 8 files, breaks something subtle, or commits untested code—and you have no clean snapshot to roll back to.
3. **Context bloat & amnesia**: Long conversations burn tokens, hit context cliffs, and forget decisions you made 20 turns ago—or in your previous chat window.
4. **Unverified "all tests passed" claims**: The agent skips real test execution or modifies code without running regression checks.

**AGY Core** turns soft prompt guidelines into **deterministic, zero-dependency Python runtime guardrails** (pure standard library, cross-platform Windows + POSIX).

> **Who is this for?** If you only ask AI for quick one-off snippets, you don't need this. Once you rely on AI agents to maintain real codebases across long or multi-window sessions, AGY Core is the **black box and seatbelt** that keeps them from going off the rails.

---

## Without vs. With AGY Core

| Common Failure Mode | Prompt-Only Agent | With AGY Core |
| :--- | :--- | :--- |
| **Silent exception swallowing** | `except: pass` hides real bugs | `audit-code` catches exact file & line via Python AST |
| **Risky commits & refactors** | Untested code or secrets committed by mistake | `checkpoint` runs tests first, blocks secrets, never auto-pushes; `SnapshotManager` enables instant rollback |
| **Cross-chat amnesia** | Copy-pasting background into every new chat | `STATE.md` handoff + local SQLite FTS5 `memory search` |
| **Context bloat / infinite retry loops** | Repeating the same error & burning token budgets | 12KB combined rule budget + `PreToolUse` loop breaker + large-file re-read alerts |
| **Broken hook scripts** | One bad edit bricks IDE tool calls | Fail-open `agy_hook_shim.py` loads from isolated `runtime/releases/` |
| **Adopting community forks** | Reading huge diffs blindly | `fork-inspect` outputs AST symbol deltas + hardcoded-path warnings |

---

## 30-Second Quick Start (Beginner-Friendly, Any Python Project)

No specific IDE required. If you have Python 3.9+, try it on any existing repository right now:

```bash
# 1. Install (zero third-party runtime dependencies)
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. Run the interactive-free onboarding & health check in any repo
cd your-project
agy-gatekeeper setup --dir .

# 3. Catch hidden `except: pass` bugs, search memory, or make a test-verified commit
agy-gatekeeper audit-code
agy-gatekeeper memory search "hook"
agy-gatekeeper checkpoint --file README.md -m "docs: update readme"
```

You get an immediate workspace health check, baseline snapshot, and silent-exception scan:

```text
================================================================
🚀 AGY Core Onboarding & Setup Summary
================================================================
Target Workspace : /path/to/your-project
Python / Git     : Python 3.11.9 | git=OK
Detected Clients : antigravity
Actions Taken    : create:STATE.md, create:.agents/rules/GEMINI.md, create:baseline_snapshot
Code Health Scan : 2 issues (2 silent except:pass)
Global Hooks     : skipped
================================================================
```

---

## ✨ What's New in v0.5.0

- **🧠 Cross-Session Task Relay & SQLite FTS5 Cold Recall (`session_memory.py`)**: Automatically hands off unfinished tasks to your next chat window and indexes historical decisions locally for millisecond search via `agy-gatekeeper memory search <query>`.
- **🔒 Verify-Before-Commit Safety Gate (`agy-gatekeeper checkpoint`)**: Runs tests before committing explicitly listed files, physically blocks sensitive files, and **never** auto-pushes.
- **🛡️ Per-Project Hook Policies & Token Bloat Protection (`global_hook_engine.py`, `bloat_guard.py`)**: Override hook behavior per repo via `.agents/hook_policy.json`, enforce a **12KB** combined global + project always-on rule budget, and surface soft alerts on repeated large-file reads.
- **🎯 Smart Model Tiering (`model_orchestrator.py`, `model_calibration_gate.py`)**: Right-sizes model suggestions—keeping simple edits on fast lightweight models while promoting multi-bug / screenshot-heavy debugging to stronger reasoning models.
- **🔧 Reliability & Zero Silent Swallows**: Fixed missing `SpecAuditor` import in `audit-spec` with regression tests and cleared all AST silent exception swallows (`audit-code`: **0 violations**).

See [CHANGELOG.md](CHANGELOG.md) for `v0.4.0`, `v0.3.0`, and earlier milestones.

---

## Before & After in Action

1. **Catching hidden `except: pass` lies (`audit-code`)**
   - **Before**: Agent hides a crash behind `except Exception: pass` and claims "Fixed!".
   - **After**: `agy-gatekeeper audit-code` flags the exact file & line via AST and blocks release:
     ```text
     🔴 src/sync_worker.py:42 -> SILENT_EXCEPTION_SWALLOW (except Exception: pass)
     ```
2. **Stopping infinite retry loops (`PreToolUse` hook)**
   - **Before**: Agent burns tokens repeating the same failing command 10 times.
   - **After**: Hook returns `{"decision": "deny"}` after 4 identical failures and forces a root-cause reset.
3. **Adopting community forks safely (`fork-inspect`)**
   - **Before**: Manually reading 1,000-line diffs and accidentally importing someone else's local paths.
   - **After**: `fork-inspect` prints exact AST symbol additions (`+BaseRule.fast_guard`) and flags any hardcoded user paths.

---

## 🏛️ Architecture & Plugin Topology

```mermaid
flowchart TB
    subgraph Apps["Your Workspaces (Zero Invasion / Optional Thin-Stub manage.py)"]
        A1["App A (Python / Web)"]
        A2["App B (Data / AI)"]
    end

    subgraph Core["agy-core (MIT Single Source of Truth · Zero Runtime Deps)"]
        G["Gatekeeper CLI & Gates<br/>setup / audit-code / checkpoint / verify / ship / fleet-audit"]
        H["5-Stage Fail-Open Hooks<br/>Write Isolation · Token Guard · Loop Breaker"]
        R["Runtime Primitives<br/>file_lock · atomic_fs · snapshots · SQLite FTS5 memory"]
    end

    subgraph Plugins["External Private / Community Plugins (PEP 621 entry_points)"]
        P1["agy_core.plugins<br/>Custom CLI Subcommands"]
        P2["agy_core.templates<br/>Domain Project Templates"]
    end

    A1 & A2 -->|thin-stub / CLI| Core
    Plugins -->|importlib.metadata| Core
```

---

## ⌨️ CLI Quick Reference

| Command | Purpose |
| :--- | :--- |
| `agy-gatekeeper setup --dir .` | Onboard any project with baseline snapshot & health scan |
| `agy-gatekeeper audit-code` | Catch silent `except: pass` via Python AST |
| `agy-gatekeeper checkpoint --file <f> -m "<msg>"` | Verify-then-commit gate (blocks secrets, never auto-pushes) |
| `agy-gatekeeper verify --if-changed` | Run impact-analyzed real tests on modified code |
| `agy-gatekeeper memory search <query>` | Instant local SQLite FTS5 search across past sessions |
| `agy-gatekeeper ship [--dry-run]` | 3-stage fail-fast release (`audit-code → verify → hook-release`) |
| `agy-gatekeeper hook-release / hook-rollback` | Atomically publish or roll back global hook runtime |
| `agy-gatekeeper fleet-audit --json` | Read-only multi-project alignment & template drift audit |
| `agy-gatekeeper fork-inspect main <branch>` | AST symbol diff & hardcoded-path scanner for forks |

---

## 6 Core Pillars

1. **5-Stage Fail-Open Lifecycle Hooks** ([global_hook_engine.py](agy_builder/global_hook_engine.py), [agy_hook_shim.py](agy_builder/agy_hook_shim.py)): `SessionStart`, `PreInvocation`, `PreToolUse`, `PostInvocation`, and `Stop` hooks loaded from atomic release snapshots.
2. **AST Anti-Hypocrisy & Impact-Analyzed Testing** ([anti_hypocrisy.py](agy_builder/anti_hypocrisy.py), [gatekeeper.py](agy_builder/gatekeeper.py), [test_impact_analyzer.py](agy_builder/test_impact_analyzer.py)): Blocks silent `except: pass` and runs targeted verification suites.
3. **Cross-Process Locks & Atomic Snapshots** ([file_lock.py](agy_builder/file_lock.py), [atomic_fs.py](agy_builder/atomic_fs.py), [snapshot_manager.py](agy_builder/snapshot_manager.py)): Safe concurrent state updates and instant rollback.
4. **Cross-Session Continuity & Token Guard** ([state_manager.py](agy_builder/state_manager.py), [session_memory.py](agy_builder/session_memory.py), [context_budget.py](agy_builder/context_budget.py)): Keeps active context lean and preserves decisions across windows.
5. **Model Calibration & Trajectory Evaluation** ([model_calibration_gate.py](agy_builder/model_calibration_gate.py), [trajectory_evaluator.py](agy_builder/trajectory_evaluator.py)): Right-sizes model/thinking tiers and validates tool-call trajectories.
6. **Fork Scout & Clean Open-Source Sync** ([fork_scout.py](agy_builder/fork_scout.py), [opensource_sync.py](agy_builder/opensource_sync.py)): Inspects fork branches via AST diff + `git worktree` sandboxes so community improvements can be safely extracted.

---

## Developer Setup, Plugins & Escape Hatches

```bash
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
pip install -e ".[dev]"
pytest -m "not slow and not real_bus" -q
```

- **Atomic Hook Release**:
  ```bash
  python -m agy_builder.gatekeeper setup --install-hooks
  python -m agy_builder.gatekeeper hook-release
  python -m agy_builder.gatekeeper hook-status
  ```
- **Plugin Injection (`pyproject.toml`)**: Expose CLI modules under `[project.entry-points."agy_core.plugins"]` (`register_subparsers` + `dispatch`) and custom templates under `[project.entry-points."agy_core.templates"]`.
- **Escape Hatches (If a hook blocks you unexpectedly)**:
  - Roll back the global hook release in one second: `python -m agy_builder.gatekeeper hook-rollback`
  - Inspect hook shim diagnostics: `~/.gemini/antigravity/logs/hook_failures.log`
  - Bypass local Git pre-commit checks for WIP commits: `git commit -m "WIP" --no-verify`

---

## 🗺️ Roadmap & Good First Issues

Want to contribute? These open issues are scoped and ready for PRs:

- [ ] **#1** [Hook adapter templates for Claude Code and Cursor](https://github.com/mistriver-lab/agy-core/issues/1)
- [ ] **#2** [AST anti-pattern rule for bare exception returning hardcoded truthy values](https://github.com/mistriver-lab/agy-core/issues/2)
- [ ] **#3** [Add macOS runner to GitHub Actions verification matrix](https://github.com/mistriver-lab/agy-core/issues/3) *(in progress)*
- [ ] **#4** [15-second terminal GIF demo showing `audit-code` & `PreToolUse` loop breaker](https://github.com/mistriver-lab/agy-core/issues/4)

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

---

## ❓ FAQ

- **IDE-agnostic?** Yes. CLI commands (`setup`, `audit-code`, `checkpoint`, `verify`, `memory search`, `fork-inspect`), snapshots, and Git hooks work on any Python 3.9+ repo regardless of editor. Lifecycle hooks speak standard `stdin/stdout` JSON for Antigravity 2.0+ and compatible hosts.
- **Any telemetry or network calls?** None. 100% local, zero runtime dependencies. See [SECURITY.md](SECURITY.md).
- **Clean uninstall?** Run `pip uninstall agy-core` and (if global hooks were installed) restore `~/.gemini/antigravity/hooks.json.bak`.

---

Licensed under [MIT](LICENSE).
