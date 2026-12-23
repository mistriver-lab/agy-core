<div align="center">

# AGY Core

**A Zero-Dependency Runtime OS & Safety Belt for AI Coding Agents.**  
**Install once for automatic background protection — or use standalone CLI tools in any Python repo.**

[![AGY Core CI](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml/badge.svg)](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mistriver-lab/agy-core?color=blue)](https://github.com/mistriver-lab/agy-core/releases/latest)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-brightgreen.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

**English** | [简体中文](README_CN.md) · [3-Tier Examples](examples/README.md) · [Changelog](CHANGELOG.md) · [Architecture Specs](docs/specs/README.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

<br/>

![AGY Core Terminal Demo](assets/demo_terminal.svg)

</div>

---

## 💡 Two Ways to Use AGY Core (Zero Learning Curve)

Unlike prompt templates that you have to copy-paste and hope the AI obeys, **AGY Core** runs as real Python code (pure standard library, zero third-party packages) in **two modes**:

- **🤖 Automatic Background Guard (Install Once, Always On)**: Connect global lifecycle hooks once (`setup --install-hooks` + `hook-release`). From then on, as you chat normally with your AI agent, AGY Core **automatically** restores unfinished tasks in new chats, suggests the right model tier, stops infinite retry loops, prevents context bloat, and blocks accidental writes to other projects—without you typing a single command.
- **🧰 Standalone CLI Toolkit (Any IDE, Any Python 3.9+ Repo)**: Run deterministic commands on demand whenever you want—verify tests before committing (`checkpoint`), search past chat decisions in milliseconds (`memory search`), scan hidden `except: pass` bugs (`audit-code`), audit multiple repos (`fleet-audit`), or inspect community forks (`fork-inspect`).

---

## 🚀 6 Core Capabilities in Plain English

| Capability | What Problem It Solves for You |
| :--- | :--- |
| **1. 🛡️ Automatic Lifecycle Guard & Token Breaker** | Watches every stage of an AI session automatically. Stops infinite error loops after 4 retries, warns before huge files blow up your context window, caps always-on rules at **12KB**, and isolates cross-project writes. Runs from isolated release snapshots—even if you break dev code, your IDE never crashes. |
| **2. 🧠 Never Lose Context Across Chats** | Open a fresh chat window and your AI immediately sees where the last window left off (`STATE.md`). Past decisions and bug fixes are indexed in a local SQLite database so you can search them in milliseconds instead of re-explaining everything. |
| **3. 🎯 Right-Sized Model Suggestions** | Automatically tells you when a quick edit only needs a fast, cheap model—and when multi-bug or screenshot-heavy debugging warrants upgrading to a stronger reasoning model. Stop wasting quota on trivial edits. |
| **4. 🚢 Multi-Project Fleet Management & Plugins** | Maintain 5–20+ AI repositories without chaos: run one command to audit alignment and template drift across all repos, keep child projects ultra-thin, and extend with private or community plugins with zero core code coupling. |
| **5. 🔒 Verify-Before-Commit Lock & Instant Rollback** | `checkpoint` runs your tests first, blocks secrets/untested code, commits **only** the files you specify, and **never** auto-pushes. Paired with atomic snapshots for 1-second rollback, AST silent-error scanning, and cross-process file locks for multi-window safety. |
| **6. 🔍 Safe Community Fork Inspector** | Before merging someone's fork, get an instant symbol-level summary of what changed, flag any hardcoded personal paths, and test-run their branch in an isolated sandbox. |

---

## 👀 What It Looks Like in Real Life

### 1. Open a New Chat → Instant Context Handoff & Model Hint *(Automatic)*
No more copy-pasting "Here is what we were doing yesterday":
```text
🎯 [Session Restored] <MyApp> | Focus: Auth token refresh refactor | Gate: 🟢 PASS
📝 [In-Flight Relay] Unfinished task carried over from previous chat: fix edge-case retry on 401
💡 [Model Hint] Quick wording edit detected → lightweight model is sufficient (save quota).
```

### 2. AI Stuck in a Retry Loop → Stopped Automatically *(Automatic)*
Instead of burning thousands of tokens repeating the same failing command:
```json
{
  "decision": "deny",
  "reason": "Detected 4 consecutive identical failures. Circuit breaker triggered—inspect root cause or switch approach."
}
```

### 3. Safe Verify-Before-Commit & Millisecond Memory Search *(On-Demand CLI)*
```bash
$ agy-gatekeeper checkpoint --file src/auth.py -m "fix(auth): handle 401 refresh race"
🟢 [Checkpoint Saved] main @ ab739e1 | fix(auth): handle 401 refresh race (1 file, tests passed, never auto-pushed)

$ agy-gatekeeper memory search "401 refresh"
[2026-12-23] Decision: Keep retry cap at 1 attempt in auth middleware (session 09c792c4)
```

---

## ⚡ 30-Second Quick Start

```bash
# 1. Install (Python >= 3.9, zero third-party runtime dependencies)
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. Try standalone CLI mode in any existing project
cd your-project
agy-gatekeeper setup --dir .
agy-gatekeeper audit-code

# 3. (Optional) Enable automatic background hooks for your AI client
agy-gatekeeper setup --install-hooks
agy-gatekeeper hook-release
```

---

## ✨ What's New in v0.6.0

- **🏛️ Runnable 3-Tier Architecture Showcase (`examples/`)**: Added Layer 3 `examples/thin_app/` (~25-line `manage.py` thin-stub + engine-verified `.agents/hook_policy.json` + `.agents/rules/bloat_budget.json`) and upgraded Layer 2 `examples/minimal_plugin/` to demonstrate both `agy_core.plugins` (CLI) and `agy_core.templates` (`TemplatePluginProtocol`) entry points.
- **📦 Universal SPEC-41 SemVer & Release Templates**: Added zero-dependency `bump_version_template.py` and `release_on_tag_workflow.yml` templates with regression tests for one-command Conventional-Commits versioning across Python, Node, and iOS repos.
- **📖 Bilingual Docs & Zero-Dead-Link Spec Index**: Split pure-English `README.md` and pure-Chinese `README_CN.md` with prominent 3-tier walkthroughs, fixed `docs/specs/README.md` relative links & missing SPEC-27/35–39 entries, and added `tests/test_three_tier_examples.py`.

See [CHANGELOG.md](CHANGELOG.md) for `v0.5.0`, `v0.4.0`, and earlier milestones.

---

## ⌨️ CLI Quick Reference

| Command | What It Does |
| :--- | :--- |
| `agy-gatekeeper setup --dir .` | Initialize baseline snapshot & health scan in any repo |
| `agy-gatekeeper setup --install-hooks` | Wire up automatic 5-stage background hooks (backs up existing config) |
| `agy-gatekeeper hook-release` / `hook-rollback` | Atomically publish or 1-second roll back background hooks |
| `agy-gatekeeper checkpoint --file <f> -m "<msg>"` | Verify tests, block secrets, and safely commit specified files |
| `agy-gatekeeper memory search <query>` | Search past session decisions & lessons in local SQLite |
| `agy-gatekeeper audit-code` | Catch hidden `except: pass` silent failures via Python AST |
| `agy-gatekeeper verify --if-changed` | Run targeted real tests on modified files |
| `agy-gatekeeper fleet-audit --json` | Read-only alignment & template drift audit across multiple repos |
| `agy-gatekeeper fork-inspect main <branch>` | AST symbol diff & hardcoded-path scanner for community forks |

---

## 🏛️ 3-Tier Decoupled Architecture (Zero Core Coupling)

AGY Core separates **public runtime guardrails**, **private/domain plugins**, and **thin business repos** so upgrading the substrate once protects every project without leaking private logic:

| Tier | Responsibility | Runnable Code in This Repo |
| :--- | :--- | :--- |
| **Layer 1 · Core Substrate** | 5-stage Fail-Open hooks, SQLite memory, locks, snapshots, Gatekeeper CLI | Root `agy_builder/` (`plugin_contract.py`, `runtime_manage.py`) |
| **Layer 2 · Private / Domain Plugins** | Custom CLI subcommands & project templates via PEP 621 `entry_points` | [`examples/minimal_plugin/`](examples/minimal_plugin/) (`agy_core.plugins` + `agy_core.templates`) |
| **Layer 3 · Thin Business App** | Zero-duplication ~25-line `manage.py` stub + per-repo `.agents/hook_policy.json` | [`examples/thin_app/`](examples/thin_app/) (`manage.py`, `hook_policy.json`, `STATE.md`) |

```bash
# Try all 3 layers in 30 seconds (see examples/README.md for full walkthrough)
pip install -e . && pip install -e examples/minimal_plugin
agy-gatekeeper hello --name "3-Tier World"
python examples/thin_app/manage.py doctor
```

---

## 🔧 Hook Lifecycle & Internals (For Power Users & Contributors)

```mermaid
flowchart LR
    S["SessionStart<br/>Restore STATE.md & task relay"] --> PI["PreInvocation<br/>Model tier & context budget"]
    PI --> PT["PreToolUse<br/>Write isolation, loop & bloat guard"]
    PT --> PO["PostInvocation<br/>Trajectory audit & memory sync"]
    PO --> ST["Stop<br/>Regression gate & title calibration"]
```

<details>
<summary><b>Click to expand: Layered Architecture, Core Modules & Plugin Injection</b></summary>

```mermaid
flowchart TB
    subgraph Apps["Your Workspaces (Zero Invasion / Optional Thin-Stub manage.py)"]
        A1["App A (Python / Web)"]
        A2["App B (Data / AI)"]
    end

    subgraph Core["agy-core (MIT Single Source of Truth · Zero Runtime Deps)"]
        G["Gatekeeper CLI & Governance<br/>setup / memory / checkpoint / verify / ship / fleet-audit / fork-inspect"]
        H["5-Stage Fail-Open Hook Kernel<br/>global_hook_engine.py · agy_hook_shim.py · context_budget.py · bloat_guard.py"]
        R["Runtime OS Primitives<br/>file_lock.py · atomic_fs.py · snapshot_manager.py · session_memory.py · enclave_watcher.py"]
    end

    subgraph Plugins["External Private / Community Plugins (PEP 621 entry_points)"]
        P1["agy_core.plugins (Custom CLI Subcommands)"]
        P2["agy_core.templates (Domain Project Templates)"]
    end

    A1 & A2 -->|thin-stub / CLI| Core
    Plugins -->|importlib.metadata| Core
```

- **Local Development**:
  ```bash
  git clone https://github.com/mistriver-lab/agy-core.git
  cd agy-core && pip install -e ".[dev]"
  pytest -m "not slow and not real_bus" -q
  ```
- **Zero-Coupling Plugins (`pyproject.toml`)**: Expose CLI modules under `[project.entry-points."agy_core.plugins"]` (`register_subparsers` + `dispatch`) and templates under `[project.entry-points."agy_core.templates"]`.
- **Per-Project Overrides**: Add `.agents/hook_policy.json` in any repo to override hook rules locally.
- **Escape Hatches**:
  - 1-second hook rollback: `python -m agy_builder.gatekeeper hook-rollback`
  - Diagnostic logs: `~/.gemini/antigravity/logs/hook_failures.log`
  - Bypass Git pre-commit for WIP: `git commit -m "WIP" --no-verify`

</details>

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

- **Do I have to use Antigravity IDE?** No. All CLI tools (`setup`, `checkpoint`, `memory search`, `audit-code`, `verify`, `fleet-audit`, `fork-inspect`), atomic snapshots, and Git hooks work on any Python 3.9+ repo in any editor. The 5-stage background hooks speak standard `stdin/stdout` JSON for Antigravity 2.0+ and compatible hosts.
- **Does it send my code or telemetry anywhere?** Never. 100% local, zero third-party dependencies, zero network calls. See [SECURITY.md](SECURITY.md).
- **How do I cleanly uninstall?** Run `pip uninstall agy-core` and (if you enabled global hooks) restore `~/.gemini/antigravity/hooks.json.bak`.

---

Licensed under [MIT](LICENSE).
