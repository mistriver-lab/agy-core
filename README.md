<div align="center">

# AGY Core

**Zero-Dependency Runtime OS & Guardrail Substrate for AI Coding Agents.**  
**Lifecycle Hooks · Cross-Session SQLite Memory · Smart Model Routing · Token Circuit Breaker · Multi-Repo Fleet Governance.**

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

## 🚀 Core Capabilities at a Glance

Most AI coding tools rely on fragile prompt instructions. **AGY Core** provides a **deterministic, pure Python standard-library runtime substrate** (0 third-party dependencies, Windows + POSIX) that gives AI agents six production-grade system capabilities out of the box:

| Core Capability | What It Actually Does for You | Key Modules / CLI |
| :--- | :--- | :--- |
| **1. 🛡️ 5-Stage Fail-Open Lifecycle Hook Engine & Token Circuit Breaker** | Intercepts `SessionStart`, `PreInvocation`, `PreToolUse`, `PostInvocation`, and `Stop`. Enforces 4-quadrant write isolation, a **12KB** global+project rule budget, large-file re-read warnings, and automatic loop breaking after repeated failures. Runs from isolated `runtime/releases/` snapshots—never bricks your IDE even if dev code breaks. | `global_hook_engine.py`, `agy_hook_shim.py`, `context_budget.py`, `bloat_guard.py`, `hook-release / hook-rollback` |
| **2. 🧠 3-Tier Cross-Session Memory & SQLite FTS5 Cold Recall** | Automatically hands off unfinished tasks (`STATE.md`) across chat windows, tracks incremental byte cursors, and indexes past decisions & lessons in local SQLite FTS5 for millisecond recall—zero copy-pasting context into new chats. | `session_memory.py`, `state_manager.py`, `agy-gatekeeper memory search` |
| **3. 🎯 Smart Model Routing & Multi-Agent Orchestration Guard** | `<5ms` hot-path model tier calibration keeps simple edits on fast lightweight models while promoting multi-bug / screenshot-heavy debugging to stronger reasoning models; guides when to stay single-agent vs. spawning subagents or offloading heavy reads. | `model_calibration_gate.py`, `model_orchestrator.py`, `harness_router.py`, `subagent_manager.py` |
| **4. 🚢 Multi-Project Fleet Governance & Zero-Coupling Plugin Bus** | Manage 5–20+ AI workspaces from one single source of truth: read-only `fleet-audit` drift checks, thin-stub `manage.py` delegation, cross-project typed enclave event bus, and PEP 621 `entry_points` plugin/template injection. | `fleet_patrol.py`, `runtime_manage.py`, `enclave_watcher.py`, `plugin_contract.py`, `fleet-audit` |
| **5. 🔒 Verify-Before-Commit Safety Lock, Atomic Snapshots & Real Testing** | Deterministic `checkpoint` runs tests before committing explicitly listed files, blocks secrets, and **never** auto-pushes. Backed by cross-process `file_lock`, instant atomic snapshots, impact-analyzed testing (TTIA), AST silent-exception scanning, and agent trajectory DAG evaluation. | `git_governor.py`, `snapshot_manager.py`, `file_lock.py`, `anti_hypocrisy.py`, `test_impact_analyzer.py`, `trajectory_evaluator.py` |
| **6. 🔍 Fork Scout & Safe Open-Source Sync** | Inspect any community fork branch with AST symbol-level diffs, hardcoded personal-path detection, and isolated `git worktree` sandboxes so you can adopt good ideas cleanly. | `fork_scout.py`, `opensource_sync.py`, `fork-inspect` |

> **Who is this for?** If you only ask AI for quick 30-line snippets, you don't need this. Once you use AI agents to maintain real codebases, run multi-window/long sessions, or govern multiple projects at once, AGY Core is your **runtime OS and physical seatbelt**.

---

## ⚡ 30-Second Quick Start (Beginner-Friendly, Any Python Project)

No specific IDE required. If you have Python 3.9+, try it on any existing repository right now:

```bash
# 1. Install (zero third-party runtime dependencies)
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. Initialize guardrails, baseline snapshot, and health check in any repo
cd your-project
agy-gatekeeper setup --dir .

# 3. Try the everyday commands: recall memory, verify-then-commit, scan silent failures
agy-gatekeeper memory search "hook"
agy-gatekeeper checkpoint --file README.md -m "docs: update readme"
agy-gatekeeper audit-code
```

---

## ✨ What's New in v0.5.0

- **🧠 Cross-Session Task Relay & SQLite FTS5 Cold Recall (`session_memory.py`)**: Automatic unfinished-task handoff across sessions plus millisecond local search via `agy-gatekeeper memory search <query>`.
- **🔒 Verify-Before-Commit Safety Gate (`agy-gatekeeper checkpoint`)**: Runs tests before committing explicitly staged files, physically blocks sensitive files, and **never** auto-pushes.
- **🛡️ Per-Project Hook Policies & Token Bloat Protection (`global_hook_engine.py`, `bloat_guard.py`)**: Override hooks per repo via `.agents/hook_policy.json`, enforce a **12KB** combined global + project rule budget, and surface soft alerts on repeated large-file reads.
- **🎯 Smart Model Tiering (`model_orchestrator.py`, `model_calibration_gate.py`)**: Right-sizes model suggestions for lightweight edits vs. multi-bug / screenshot-heavy debugging.
- **🔧 Reliability & Zero Silent Swallows**: Fixed `audit-spec` CLI import with regression coverage and cleared all AST silent exception swallows (`audit-code`: **0 violations**).

See [CHANGELOG.md](CHANGELOG.md) for `v0.4.0`, `v0.3.0`, and earlier milestones.

---

## 🏛️ Architecture & Plugin Topology

```mermaid
flowchart TB
    subgraph Apps["Your Workspaces (Zero Invasion / Optional Thin-Stub manage.py)"]
        A1["App A (Python / Web)"]
        A2["App B (Data / AI)"]
    end

    subgraph Core["agy-core (MIT Single Source of Truth · Zero Runtime Deps)"]
        G["Gatekeeper CLI & Governance<br/>setup / memory / checkpoint / verify / ship / fleet-audit / fork-inspect"]
        H["5-Stage Fail-Open Hook Kernel<br/>Write Isolation · Token Guard · Model Calibration · Loop Breaker"]
        R["Runtime OS Primitives<br/>file_lock · atomic_fs · snapshots · SQLite FTS5 memory · Enclave Bus"]
    end

    subgraph Plugins["External Private / Community Plugins (PEP 621 entry_points)"]
        P1["agy_core.plugins<br/>Custom CLI Subcommands"]
        P2["agy_core.templates<br/>Domain Project Templates"]
    end

    A1 & A2 -->|thin-stub / CLI| Core
    Plugins -->|importlib.metadata| Core
```

### 5-Stage Fail-Open Lifecycle Hook Pipeline
```mermaid
flowchart LR
    S["SessionStart<br/>Hydrate STATE.md & task relay"] --> PI["PreInvocation<br/>Model tier & context budget check"]
    PI --> PT["PreToolUse<br/>Write isolation, loop & bloat guard"]
    PT --> PO["PostInvocation<br/>Trajectory audit & memory sync"]
    PO --> ST["Stop<br/>Regression gate & title calibration"]
```

---

## ⌨️ CLI Quick Reference

| Command | Purpose |
| :--- | :--- |
| `agy-gatekeeper setup --dir .` | Onboard any project with baseline snapshot & health scan |
| `agy-gatekeeper memory search <query>` | Instant local SQLite FTS5 search across past sessions |
| `agy-gatekeeper checkpoint --file <f> -m "<msg>"` | Verify-then-commit gate (blocks secrets, never auto-pushes) |
| `agy-gatekeeper hook-release / hook-rollback` | Atomically publish or roll back global hook runtime |
| `agy-gatekeeper fleet-audit --json` | Read-only multi-project alignment & template drift audit |
| `agy-gatekeeper verify --if-changed` | Run impact-analyzed real tests on modified code |
| `agy-gatekeeper audit-code` | Catch silent `except: pass` via Python AST |
| `agy-gatekeeper ship [--dry-run]` | 3-stage fail-fast release (`audit-code → verify → hook-release`) |
| `agy-gatekeeper fork-inspect main <branch>` | AST symbol diff & hardcoded-path scanner for forks |

---

## 🛠️ Developer Setup, Plugins & Escape Hatches

```bash
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
pip install -e ".[dev]"
pytest -m "not slow and not real_bus" -q
```

- **Install & Atomically Publish Global Hooks**:
  ```bash
  python -m agy_builder.gatekeeper setup --install-hooks
  python -m agy_builder.gatekeeper hook-release
  python -m agy_builder.gatekeeper hook-status
  ```
- **Zero-Coupling Plugin Injection (`pyproject.toml`)**: Expose CLI modules under `[project.entry-points."agy_core.plugins"]` (`register_subparsers` + `dispatch`) and custom templates under `[project.entry-points."agy_core.templates"]`.
- **Per-Project Hook Overrides**: Drop a `.agents/hook_policy.json` in any repo to customize hook behavior without touching global config.
- **Escape Hatches**:
  - Roll back global hooks in 1 second: `python -m agy_builder.gatekeeper hook-rollback`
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

- **IDE-agnostic?** Yes. CLI commands (`setup`, `memory search`, `checkpoint`, `verify`, `audit-code`, `fleet-audit`, `fork-inspect`), snapshots, and Git hooks work on any Python 3.9+ repo regardless of editor. Lifecycle hooks speak standard `stdin/stdout` JSON for Antigravity 2.0+ and compatible hosts.
- **Any telemetry or network calls?** None. 100% local, zero runtime dependencies. See [SECURITY.md](SECURITY.md).
- **Clean uninstall?** Run `pip uninstall agy-core` and (if global hooks were installed) restore `~/.gemini/antigravity/hooks.json.bak`.

---

Licensed under [MIT](LICENSE).
