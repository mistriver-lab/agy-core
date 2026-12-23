<div align="center">

# AGY Core

**给 AI 编程助手装上一套看得见、拦得住的“物理级安全带”——防失忆记忆库 + 先测后提安全锁 + 省钱防刷爆护栏。**  
**零第三方运行依赖 · 纯 Python 标准库 · 开箱即用。**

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

## 为什么需要 AGY Core？

用 AI 写几十行小脚本很爽，但一旦拿它长期维护真实项目、跑长会话，很快就会撞上 **4 个让人血压飙升的坑**：

1. **报错被它偷偷吞了**：AI 为了让你看到“运行成功”，随手写一句 `except Exception: pass` 把错误掩盖掉，代码其实带着内伤；
2. **大改把代码改崩、手滑提交半成品**：改完 8 个文件没跑测试就提交，甚至混进敏感文件，想退回 5 分钟前却没有快照；
3. **换窗口失忆 / 上下文刷爆**：聊久了 Token 飞速燃烧，新开对话又要重新复制粘贴背景，AI 开始重复犯你刚纠正过的错；
4. **口头假装“测试全通过”**：实际根本没跑真机测试，或者随便挑个无关脚本糊弄过去。

**AGY Core 就是从这些真实踩坑里长出来的。**  
它不靠“求求 AI 遵守提示词”，而是用**纯 Python 标准库（零三方强依赖）**写成了一套确定性运行时底座：把快照备份、静默异常扫描、先测后提门禁、Hook 拦截、Token 熔断、SQLite 跨会话记忆和 Fork 魔改侦察全部变成硬核代码门禁。

> **适合谁？** 如果你只是偶尔让 AI 写个几十行一次性脚本，你可能用不上它；但只要你开始用 AI 长期维护真实工程、开多窗口并发跑几十上百步长会话，它就是你的**黑匣子与安全带**。

---

## 有没有 AGY Core，差别在哪？

| 常见翻车现场 | 没有护栏（纯靠 Prompt） | 装上 AGY Core 之后 |
| :--- | :--- | :--- |
| **AI 偷偷吞异常** | 写了 `except: pass`，程序带着内伤假装正常 | `audit-code` 用 AST 静态扫描直接揪出具体行号并阻断 |
| **改崩代码 / 误提交** | 没测通就 commit，甚至带进密钥，还原全靠手翻 | `checkpoint` 先跑测再提交指定文件、拦截密钥、绝不自动 push；`SnapshotManager` 秒级回退 |
| **换窗口失忆** | 每次开新会话都要重新交代前情提要 | `STATE.md` 在途任务接力 + 本地 SQLite FTS5 `memory search` 毫秒反查 |
| **上下文膨胀 / 死循环** | 重复报错空转烧光额度、整读大文件爆窗 | 12KB 全局+项目规则上限 + `PreToolUse` 连错 4 次硬熔断 + 大文件重复读提醒 |
| **Hook 改挂弄崩 IDE** | 改坏一行 Hook 脚本，整个客户端直接瘫痪 | `agy_hook_shim.py` 从受控 `releases/` 快照加载，极端异常自动 Fail-Open 放行 |
| **合并别人 Fork 魔改** | 面对上千行 Diff 两眼一抹黑，怕混进私有路径 | `fork-inspect` 自动出 AST 符号增删报告 + 揪出硬编码用户路径 |

---

## 小白 30 秒直接上手（不绑定任何 IDE）

只要电脑上有 Python（3.9+），**现在就能拿你手头任意一个现有项目直接试跑**：

```bash
# 1. 一行安装（零运行时三方依赖，不污染你现有项目的包环境）
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. 进入你的任意项目目录，跑一键新手向导（自动建基线快照 + 代码体检）
cd your-project
agy-gatekeeper setup --dir .

# 3. 日常高频三板斧：查静默异常 / 秒查历史记忆 / 先测后提安全存档
agy-gatekeeper audit-code
agy-gatekeeper memory search "hook"
agy-gatekeeper checkpoint --file README.md -m "docs: update readme"
```

跑完 `setup` 后，你会立刻看到清晰体检报告：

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

## ✨ v0.5.0 本版核心特色

- **🧠 换窗口不失忆 & 本地 SQLite 历史秒搜 (`session_memory.py`)**：新开对话自动接力上个窗口没干完的任务；历史决策与踩坑记录本地建立 SQLite FTS5 全文索引，一条 `agy-gatekeeper memory search <关键词>` 毫秒找回。
- **🔒 防手滑「先测后提」安全锁 (`agy-gatekeeper checkpoint`)**：提交前自动跑通测试、物理拦截敏感文件、仅提交你显式指定的文件，且**绝不自动 `git push`**。
- **🛡️ 项目级自由定制 & 防上下文刷爆 (`global_hook_engine.py`, `bloat_guard.py`)**：支持用 `.agents/hook_policy.json` 按项目独立覆写 Hook 策略；新增全局+项目规则 **12KB** 联合体积上限与大文件重复读取提醒。
- **🎯 按难度智能选模型 (`model_orchestrator.py`, `model_calibration_gate.py`)**：简单改字/轻查继续用快省模型，遇到多 Bug 或复杂截图排查自动建议切强力推理模型，把额度花在刀刃上。
- **🔧 稳定性修复与零静默异常**：修复 `audit-spec` 缺失导入并补齐回归单测；全仓清零 AST 静默异常吞噬（`audit-code` **0 违规**）。

更早版本（`v0.4.0` / `v0.3.0`）详见 [CHANGELOG.md](CHANGELOG.md)。

---

## 实战前后对比效果

1. **AI 偷偷写了 `except: pass` 掩盖报错（`audit-code`）**
   - **没有 AGY Core**：测试看似没报错，上线后静默丢数据。
   - **装上 AGY Core**：毫秒级定位到行号并阻断发布：
     ```text
     🔴 src/sync_worker.py:42 -> 发现静默异常吞噬 (except Exception: pass)，严禁掩盖物理错误！
     ```
2. **AI 连续 4 次重复报错死循环（`PreToolUse` Hook）**
   - **没有 AGY Core**：主线程空转烧光几万 Token。
   - **装上 AGY Core**：Hook 当场返回 `{"decision": "deny"}` 强制止损并引导换策略。
3. **想借鉴别人 GitHub Fork 里的好功能（`fork-inspect`）**
   - **没有 AGY Core**：翻上千行 Diff 眼花缭乱，一不小心合进对方本机路径。
   - **装上 AGY Core**：直接输出 AST 符号增删明细（`+BaseRule.fast_guard`）并高亮标出硬编码用户路径。

---

## 🏛️ 分层架构与插件拓扑

```mermaid
flowchart TB
    subgraph Apps["业务子工程（零代码入侵 / 可选极薄壳 manage.py）"]
        A1["App A (Python / Web)"]
        A2["App B (Data / AI)"]
    end

    subgraph Core["agy-core（MIT 公版单一真理源 · 零三方依赖）"]
        G["Gatekeeper CLI & 门禁<br/>setup / audit-code / checkpoint / verify / ship / fleet-audit"]
        H["5-Stage Fail-Open Hooks<br/>写权硬隔离 · Token 熔断 · 防死循环"]
        R["Runtime 基础设施<br/>file_lock · atomic_fs · snapshots · SQLite FTS5 记忆库"]
    end

    subgraph Plugins["外部私有/社区扩展（PEP 621 entry_points 动态注入）"]
        P1["agy_core.plugins<br/>自定义 CLI 子命令"]
        P2["agy_core.templates<br/>垂直领域工程模板"]
    end

    A1 & A2 -->|thin-stub / CLI| Core
    Plugins -->|importlib.metadata| Core
```

---

## ⌨️ 常用 CLI 命令速查

| 命令 | 作用 | 典型场景 |
| :--- | :--- | :--- |
| `agy-gatekeeper setup --dir .` | 一键初始化护栏、基线快照与首轮体检 | 新项目或存量项目首次接入 |
| `agy-gatekeeper audit-code` | AST 静态扫描静默异常吞噬 (`except: pass`) | 提交前防 AI 偷偷吞报错 |
| `agy-gatekeeper checkpoint --file <文件> -m "<说明>"` | 先测后提确定性本地存档（绝不自动 push） | 改码后安全落盘，拦截密钥与红灯代码 |
| `agy-gatekeeper verify --if-changed` | 按变更影响面真机跑回归测试 | 改码后验收，拒绝口头假满绿 |
| `agy-gatekeeper memory search <关键词>` | 本地 SQLite FTS5 检索跨会话决策与踩坑冷库 | 新开窗口毫秒找回历史上下文 |
| `agy-gatekeeper ship [--dry-run]` | 串联 `audit-code → verify → hook-release` | 底座改动后一键安全发布 |
| `agy-gatekeeper hook-release / hook-rollback` | 原子发布或 1 秒回退全局 Hook 运行态 | 升级/回滚客户端 Hook 护栏 |
| `agy-gatekeeper fleet-audit --json` | 只读巡检多工程对齐度、venv 与模板漂移 | 同时维护多个 AI 工程时体检 |
| `agy-gatekeeper fork-inspect main <branch>` | AST 符号级 Fork 差异报告 + 硬编码路径排查 | 安全吸收社区 Fork 魔改 |

---

## 6 大核心精髓

1. **5 阶段 Fail-Open 生命周期钩子**（[global_hook_engine.py](agy_builder/global_hook_engine.py)、[agy_hook_shim.py](agy_builder/agy_hook_shim.py)）：覆盖 `SessionStart` / `PreInvocation` / `PreToolUse` / `PostInvocation` / `Stop`，运行期从受控 `runtime/releases/` 快照加载，开发改码不弄崩正在用的 IDE。
2. **反虚伪代码审计与影响面测试**（[anti_hypocrisy.py](agy_builder/anti_hypocrisy.py)、[gatekeeper.py](agy_builder/gatekeeper.py)、[test_impact_analyzer.py](agy_builder/test_impact_analyzer.py)）：AST 抓静默吞噬 + 按改动影响面精准跑回归。
3. **跨进程文件锁与秒级原子快照**（[file_lock.py](agy_builder/file_lock.py)、[atomic_fs.py](agy_builder/atomic_fs.py)、[snapshot_manager.py](agy_builder/snapshot_manager.py)）：Windows + POSIX 通用进程锁，多窗口并发不写花状态，大改前秒打快照随时回退。
4. **跨会话记忆与 Token 防爆守卫**（[state_manager.py](agy_builder/state_manager.py)、[session_memory.py](agy_builder/session_memory.py)、[context_budget.py](agy_builder/context_budget.py)）：实时盯活跃上下文水位，防死循环、防爆窗失忆。
5. **选模校准与智能体轨迹评测**（[model_calibration_gate.py](agy_builder/model_calibration_gate.py)、[trajectory_evaluator.py](agy_builder/trajectory_evaluator.py)）：按任务难度给选模建议，支持工具调用轨迹 DAG 断言。
6. **Fork 魔改侦察与公版脱敏同步**（[fork_scout.py](agy_builder/fork_scout.py)、[opensource_sync.py](agy_builder/opensource_sync.py)）：AST 差异摘要 + `git worktree` 沙箱验货，安全吸收社区魔改。

---

## 开发者接入、插件扩展与安全逃生口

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
- **外部插件与模板注入（PEP 621 `entry_points`）**：
  在插件包 `pyproject.toml` 中声明 `[project.entry-points."agy_core.plugins"]`（暴露 `register_subparsers` + `dispatch`）与 `[project.entry-points."agy_core.templates"]`，安装后自动发现加载，与底座零源码耦合。
- **被 Hook 拦住了怎么办？（安全逃生口）**：
  - 升级后误拦：执行 `python -m agy_builder.gatekeeper hook-rollback` 1 秒回退上一版稳定快照；
  - 排查原因：查看 `~/.gemini/antigravity/logs/hook_failures.log`；
  - 本地临时草稿跳过 Git 钩子：`git commit -m "WIP" --no-verify`。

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
  CLI 体检（`setup` / `audit-code` / `checkpoint` / `verify` / `memory search` / `fork-inspect`）、原子快照与 Git 钩子**不绑定任何 IDE**，任意 Python 3.9+ 工程开箱即用；5 阶段 Lifecycle Hooks 遵循标准 `stdin/stdout` JSON 协议，原生适配 Antigravity 2.0+ 及其他兼容 stdio JSON 钩子的客户端。
- **会联网上传代码或收集遥测数据吗？**
  **绝不。** AGY Core 100% 本地运行、零三方依赖、零外网遥测请求。详见 [SECURITY.md](SECURITY.md)。
- **不想用了怎么彻底卸载？**
  执行 `pip uninstall agy-core` 即可；若曾安装全局 Hook，还原 `~/.gemini/antigravity/hooks.json.bak` 即可秒级恢复原状。

---

本项目基于 [MIT License](LICENSE) 开源。
