# AGY Core 3-Tier Architecture Examples / 三层架构实战样板间

This directory demonstrates how **AGY Core** scales from a single repository to a multi-project AI engineering fleet with **zero core coupling** and **zero privacy leaks**.

本目录完整演示 **AGY Core 三层解耦架构**如何从单项目扩展到多工程 AI 舰队：**底座零耦合、私有业务零泄漏、子工程零代码入侵**。

---

## 🏛️ The 3 Tiers / 三层架构全景

```mermaid
flowchart TB
    L3["Layer 3: Business Workspaces (examples/thin_app)<br/>~25-line thin-stub manage.py + .agents/hook_policy.json + STATE.md"]
    L2["Layer 2: Private / Domain Plugins (examples/minimal_plugin)<br/>Custom CLI & templates injected via PEP 621 entry_points"]
    L1["Layer 1: Shared Open-Source Substrate (agy-core)<br/>5-stage Fail-Open Hooks · SQLite Memory · Locks · Snapshots · Gatekeeper"]

    L3 -->|runtime_manage.run_project_manager| L1
    L2 -->|agy_core.plugins / agy_core.templates| L1
```

| Layer | Directory | Role | Visibility |
| :--- | :--- | :--- | :--- |
| **Layer 1 · Core Substrate** | Repository root (`agy-core`) | Single source of truth for hooks, memory, locks, snapshots, and CLI | Public (MIT) |
| **Layer 2 · Plugin / Extension** | [`examples/minimal_plugin/`](minimal_plugin/) | Injects private/domain CLI commands (`agy_core.plugins`) & project templates (`agy_core.templates`) via `entry_points` | Private or Community |
| **Layer 3 · Thin Business App** | [`examples/thin_app/`](thin_app/) | Clean business repo with a ~25-line `manage.py` stub + per-repo `.agents/hook_policy.json` (`z_axis`, `session_start`) | Private or Public |

---

## ⚡ Try All 3 Layers in 30 Seconds / 30 秒真机跑通三层联动

```bash
# 1. Install Layer 1 (agy-core) in editable mode
pip install -e .

# 2. Install Layer 2 (sample plugin) and verify the injected CLI command
pip install -e examples/minimal_plugin
agy-gatekeeper hello --name "3-Tier World"

# 3. Run Layer 3 (thin-stub business app delegating to Layer 1)
python examples/thin_app/manage.py doctor
python examples/thin_app/app.py
```

> **Why this architecture matters**: Upgrade `agy-core` once and every Layer 3 workspace gets the latest guardrails immediately; keep proprietary domain workflows isolated in Layer 2 private plugins so your public substrate stays 100% clean.
