<div align="center">

# AGY Core

**面向 AI 编程智能体的零依赖运行时操作系统与护栏底座。**  
**生命周期 Hook 内核 · 跨会话 SQLite 记忆库 · 智能选模调度 · Token 防爆熔断 · 多工程舰队治理。**

[![AGY Core CI](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml/badge.svg)](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mistriver-lab/agy-core?color=blue)](https://github.com/mistriver-lab/agy-core/releases/latest)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-brightgreen.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

[English](README.md) | **简体中文** · [变更日志 (Changelog)](CHANGELOG.md) · [架构规范 (Specs)](docs/specs/README.md) · [安全策略 (Security)](SECURITY.md) · [参与贡献 (Contributing)](CONTRIBUTING.md)

<br/>

![AGY Core Terminal Demo](assets/demo_terminal.svg)

</div>

---

## 🚀 六大核心能力一览（AGY Core 到底解决什么？）

大多数 AI 编程方案只靠“写一堆提示词祈祷模型听话”。**AGY Core** 用**纯 Python 标准库（零三方运行依赖，Windows + POSIX 跨平台）**，把 AI 研发过程中最关键的六大系统级能力固化为确定性运行时底座：

| 核心能力 | 给你带来的真实价值 | 核心模块 / CLI 入口 |
| :--- | :--- | :--- |
| **1. 🛡️ 5 阶段 Fail-Open 生命周期 Hook 内核与 Token 熔断装甲** | 全面接管 `SessionStart / PreInvocation / PreToolUse / PostInvocation / Stop`。内置四象限写权硬隔离、**12KB** 全局+项目规则防膨胀预算、大文件重复读取提醒、连错 4 次防死循环熔断；运行态从隔离 `runtime/releases/` 加载，开发改崩自动 Fail-Open 绝不弄瘫 IDE。 | `global_hook_engine.py`、`agy_hook_shim.py`、`context_budget.py`、`bloat_guard.py`、`hook-release / hook-rollback` |
| **2. 🧠 三层冷热跨会话记忆与 SQLite FTS5 秒级冷库检索** | 换窗口自动接力上个会话未完成的在途任务（`STATE.md`），增量字节游标防截断，历史决策与踩坑记录在本地建立 SQLite FTS5 全文索引，一条命令毫秒找回，彻底告别新开对话反复复制粘贴背景。 | `session_memory.py`、`state_manager.py`、`agy-gatekeeper memory search` |
| **3. 🎯 智能选模校准与多代理协同调度** | `<5ms` 热路径自动按任务复杂度推荐模型档位（简单改字走轻量省钱模型，多 Bug/复杂截图排查自动建议切强力推理模型），并判别何时单窗直通、何时拉起子代理或引导大文件卸载，把 Token 额度花在刀刃上。 | `model_calibration_gate.py`、`model_orchestrator.py`、`harness_router.py`、`subagent_manager.py` |
| **4. 🚢 多工程「舰队级」统一治理与零耦合插件总线** | 同时维护 5 个、10 个 AI 工程不混乱：只读 `fleet-audit` 一键巡检全桌面工程对齐度与模板漂移、极薄壳 `manage.py` 动态委托单一真理源、跨工程强类型事件飞地总线（AGY-Bus），以及 PEP 621 `entry_points` 零耦合插件/模板注入。 | `fleet_patrol.py`、`runtime_manage.py`、`enclave_watcher.py`、`plugin_contract.py`、`fleet-audit` |
| **5. 🔒 先测后提安全锁、秒级原子快照与真机门禁** | `checkpoint` 确定性本地存档：先跑通测试再仅提交指定文件、物理拦截敏感文件、**绝不自动 `git push`**；搭配跨进程 `file_lock`、秒级原子快照回退、按变更影响面精准挑测试（TTIA）、AST 静默异常扫描（`audit-code`）与智能体轨迹 DAG 评测。 | `git_governor.py`、`snapshot_manager.py`、`file_lock.py`、`anti_hypocrisy.py`、`test_impact_analyzer.py`、`trajectory_evaluator.py` |
| **6. 🔍 Fork 魔改侦察与无菌开源同步** | 别人 Fork 魔改了你的项目？一键 `fork-inspect` 生成 AST 符号级变更摘要 + 硬编码隐私路径雷达，并在 `git worktree` 沙箱里零污染试跑，安全无损提取社区好功能。 | `fork_scout.py`、`opensource_sync.py`、`fork-inspect` |

> **适合谁？** 如果你只是偶尔让 AI 写几十行一次性脚本，你可能用不上它；但只要你开始用 AI 长期维护真实工程、跑多窗口长会话，或同时治理多个 AI 项目，AGY Core 就是你的**运行时底座与物理级安全带**。

---

## ⚡ 小白 30 秒直接上手（不绑定任何 IDE）

只要电脑上有 Python（3.9+），**现在就能拿你手头任意一个现有项目直接试跑**：

```bash
# 1. 一行安装（零运行时三方依赖，不污染你现有项目的包环境）
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. 进入任意项目目录，跑一键新手向导（自动建基线快照 + 代码体检）
cd your-project
agy-gatekeeper setup --dir .

# 3. 体验三大高频日常命令：秒查历史记忆 / 先测后提安全存档 / 扫静默异常
agy-gatekeeper memory search "hook"
agy-gatekeeper checkpoint --file README.md -m "docs: update readme"
agy-gatekeeper audit-code
```

---

## ✨ v0.5.0 本版重磅更新

- **🧠 换窗口不失忆 & 本地 SQLite 历史秒搜 (`session_memory.py`)**：新开对话自动接力上个窗口没干完的任务；历史决策与踩坑记录本地建立 SQLite FTS5 索引，`agy-gatekeeper memory search <关键词>` 毫秒反查。
- **🔒 防手滑「先测后提」安全锁 (`agy-gatekeeper checkpoint`)**：提交前自动跑通测试、物理拦截敏感文件、仅提交显式指定的文件，且**绝不自动 `git push`**。
- **🛡️ 项目级自由定制 & 防上下文刷爆 (`global_hook_engine.py`, `bloat_guard.py`)**：支持用 `.agents/hook_policy.json` 按项目独立覆写 Hook 策略；新增全局+项目规则 **12KB** 联合体积上限与大文件重复读取提醒。
- **🎯 按难度智能选模型 (`model_orchestrator.py`, `model_calibration_gate.py`)**：优化任务复杂度路由校准——简单改字走快省模型，多 Bug/复杂截图排查自动建议升级强力推理模型。
- **🔧 稳定性修复与零静默异常**：修复 `audit-spec` 导入缺陷并补回归单测；全仓清零 AST 静默异常吞噬（`audit-code` **0 违规**）。

更早版本（`v0.4.0` / `v0.3.0`）详见 [CHANGELOG.md](CHANGELOG.md)。

---

## 🏛️ 分层架构与插件拓扑

```mermaid
flowchart TB
    subgraph Apps["你的业务工程（零代码入侵 / 可选极薄壳 manage.py）"]
        A1["App A (Python / Web)"]
        A2["App B (Data / AI)"]
    end

    subgraph Core["agy-core（MIT 公版单一真理源 · 零三方依赖）"]
        G["Gatekeeper CLI 与全局治理<br/>setup / memory / checkpoint / verify / ship / fleet-audit / fork-inspect"]
        H["5 阶段 Fail-Open Hook 内核<br/>写权硬隔离 · Token 熔断 · 智能选模 · 防死循环"]
        R["运行时基础设施原语<br/>file_lock · atomic_fs · snapshots · SQLite FTS5 记忆库 · 飞地总线"]
    end

    subgraph Plugins["外部私有/社区扩展（PEP 621 entry_points 动态注入）"]
        P1["agy_core.plugins<br/>自定义 CLI 子命令"]
        P2["agy_core.templates<br/>垂直领域工程模板"]
    end

    A1 & A2 -->|thin-stub / CLI| Core
    Plugins -->|importlib.metadata| Core
```

### 5 阶段 Fail-Open 生命周期钩子流转
```mermaid
flowchart LR
    S["SessionStart<br/>自动恢复 STATE.md 与在途接力"] --> PI["PreInvocation<br/>选模档位与上下文预算检查"]
    PI --> PT["PreToolUse<br/>写权隔离、防死循环与防膨胀拦截"]
    PT --> PO["PostInvocation<br/>轨迹审计与跨窗记忆同步"]
    PO --> ST["Stop<br/>变更回归验证与标题自动校准"]
```

---

## ⌨️ 常用 CLI 命令速查

| 命令 | 作用 | 典型场景 |
| :--- | :--- | :--- |
| `agy-gatekeeper setup --dir .` | 一键初始化护栏、基线快照与首轮体检 | 新项目或存量项目首次接入 |
| `agy-gatekeeper memory search <关键词>` | 本地 SQLite FTS5 检索跨会话决策与踩坑冷库 | 新开窗口毫秒找回历史上下文 |
| `agy-gatekeeper checkpoint --file <文件> -m "<说明>"` | 先测后提确定性本地存档（绝不自动 push） | 改码后安全落盘，拦截密钥与红灯代码 |
| `agy-gatekeeper hook-release / hook-rollback` | 原子发布或 1 秒回退全局 Hook 运行态 | 升级/回滚客户端 Hook 护栏 |
| `agy-gatekeeper fleet-audit --json` | 只读巡检多工程对齐度、venv 与模板漂移 | 同时维护多个 AI 工程时体检 |
| `agy-gatekeeper verify --if-changed` | 按变更影响面真机跑回归测试 | 改码后验收，拒绝口头假满绿 |
| `agy-gatekeeper audit-code` | AST 静态扫描静默异常吞噬 (`except: pass`) | 提交前防 AI 偷偷吞报错 |
| `agy-gatekeeper ship [--dry-run]` | 串联 `audit-code → verify → hook-release` | 底座改动后一键安全发布 |
| `agy-gatekeeper fork-inspect main <branch>` | AST 符号级 Fork 差异报告 + 硬编码路径排查 | 安全吸收社区 Fork 魔改 |

---

## 🛠️ 开发者接入、插件扩展与安全逃生口

```bash
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
pip install -e ".[dev]"
pytest -m "not slow and not real_bus" -q
```

- **接入全局 Hook 与原子发布**：
  ```bash
  python -m agy_builder.gatekeeper setup --install-hooks
  python -m agy_builder.gatekeeper hook-release
  python -m agy_builder.gatekeeper hook-status
  ```
- **外部插件与模板注入（PEP 621 `entry_points`）**：在插件包 `pyproject.toml` 声明 `[project.entry-points."agy_core.plugins"]`（暴露 `register_subparsers` + `dispatch`）与 `[project.entry-points."agy_core.templates"]`，安装后自动发现加载，与底座零源码耦合。
- **项目级 Hook 定制**：在任意工程根目录放 `.agents/hook_policy.json`，即可独立覆写 Hook 策略，无需改动全局配置。
- **安全逃生口（被 Hook 误拦怎么办？）**：
  - 1 秒回退上一版稳定 Hook 快照：`python -m agy_builder.gatekeeper hook-rollback`
  - 查看垫片诊断日志：`~/.gemini/antigravity/logs/hook_failures.log`
  - 本地临时草稿跳过 Git 钩子：`git commit -m "WIP" --no-verify`

---

## 🗺️ 路线图与欢迎认领的 Good First Issues

欢迎直接提 Issue 或发 PR，以下任务已拆解清楚、随时可以认领：

- [ ] **#1** [为 Claude Code 与 Cursor 提供 Hook 适配模板](https://github.com/mistriver-lab/agy-core/issues/1)
- [ ] **#2** [新增 AST 反模式规则：检测捕获异常后硬编码返回真值](https://github.com/mistriver-lab/agy-core/issues/2)
- [ ] **#3** [在 GitHub Actions 验证矩阵中增加 macOS Runner](https://github.com/mistriver-lab/agy-core/issues/3) *（进行中）*
- [ ] **#4** [制作 15 秒终端 GIF 演示 `audit-code` 与 `PreToolUse` 熔断效果](https://github.com/mistriver-lab/agy-core/issues/4)

贡献规范详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## ❓ 常见问题（FAQ）

- **只支持 Antigravity 客户端吗？Cursor / Claude Code / 普通 Python 项目能用吗？**
  CLI 体检（`setup` / `memory search` / `checkpoint` / `verify` / `audit-code` / `fleet-audit` / `fork-inspect`）、原子快照与 Git 钩子**不绑定任何 IDE**，任意 Python 3.9+ 工程开箱即用；5 阶段 Lifecycle Hooks 遵循标准 `stdin/stdout` JSON 协议，原生适配 Antigravity 2.0+ 及其他兼容 stdio JSON 钩子的客户端。
- **会联网上传代码或收集遥测数据吗？**
  **绝不。** AGY Core 100% 本地运行、零三方依赖、零外网遥测请求。详见 [SECURITY.md](SECURITY.md)。
- **不想用了怎么彻底卸载？**
  执行 `pip uninstall agy-core` 即可；若曾安装全局 Hook，还原 `~/.gemini/antigravity/hooks.json.bak` 即可秒级恢复原状。

---

本项目基于 [MIT License](LICENSE) 开源。
