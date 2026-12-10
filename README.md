<div align="center">

# AGY Core

**Put a physical safety belt on your AI coding agents.**  
**给 AI 编程助手装上一套看得见、拦得住的“物理级安全带”。**

[![AGY Core CI](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml/badge.svg)](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-brightgreen.svg)

[中文说明](#中文说明) · [English](#english)

<br/>

![AGY Core Terminal Demo](assets/demo_terminal.svg)

</div>

---

<a id="中文说明"></a>

## 中文说明

### 你是不是也遇到过这些 AI 写代码的抓狂瞬间？

用 AI 写几十行小脚本很爽，但一旦拿它写大项目、跑长会话，很快就会遇到 4 个让人血压飙升的坑：

1. **改着改着把原本能跑的代码改崩了**，你想退回 5 分钟前的状态，发现它没帮你做快照；
2. **报错被它偷偷吞了**：AI 为了让你看到“运行成功”，随手写了一句 `except Exception: pass` 把错误掩盖掉，逻辑其实带着内伤；
3. **聊到后面突然失忆/爆窗**：上下文越来越长，Token 飞速燃烧，AI 开始重复犯你刚才纠正过的错误；
4. **口头假装“测试全通过”**：实际根本没跑真机测试，或者挑了个无关脚本跑一下就交差。

**AGY Core 就是从这些真实踩坑里长出来的。**  
它不靠“求求 AI 遵守提示词”，而是用**纯 Python 标准库（零三方强依赖）**写成了一套硬核运行时底座：把快照备份、异常扫描、Hook 拦截、Token 熔断、跨会话记忆和 Fork 魔改侦察全部变成确定性的代码门禁。

> **适合谁？** 如果你只是偶尔让 AI 写个几十行一次性脚本，你可能用不上它；但只要你开始用 AI 长期维护真实工程、开多窗口并发跑几十上百步长会话，它就是你的**黑匣子与安全带**。

---

### 有没有 AGY Core，差别在哪？

| 常见翻车现场 | 没有护栏（纯靠 Prompt） | 装上 AGY Core 之后 |
| :--- | :--- | :--- |
| **AI 偷偷吞异常** | 写了 `except: pass`，程序带着内伤假装正常 | `audit-code` 用 AST 静态扫描直接揪出具体行号并阻断 |
| **大改把工程改崩** | 只能翻聊天记录手动还原，或者祈祷上次 commit 了 | 每次动作前 `SnapshotManager` 自动打原子快照，随时秒级回退 |
| **长会话失忆 / 爆 Token** | 聊到 150 步开始胡言乱语、反复烧额度 | `STATE.md` 断点续存 + `Token/Step` 黄红线预警与硬熔断 |
| **Hook 改挂了弄崩 IDE** | 改坏一行 Hook 脚本，整个客户端工具调用直接瘫痪 | `agy_hook_shim.py` 从受控 `releases/` 快照加载，异常自动 Fail-Open 放行 |
| **合并别人 Fork 魔改** | 面对几千行 Diff 两眼一抹黑，怕带进对方私有路径 | `fork-inspect` 自动出 AST 符号增删报告 + 揪出硬编码用户路径 |

---

### 30 秒直接上手体验（不需要任何特定 IDE）

哪怕你不用 Antigravity 客户端，只要电脑上有 Python（3.9+），**现在就能拿你手头任意一个现有项目试跑**：

```bash
# 1. 一行安装（零运行时三方依赖，不污染你现有项目的包环境）
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. 进入你的任意项目目录，跑一键新手向导
cd your-project
agy-gatekeeper setup --dir .
```

跑完之后，你会立刻看到类似这样的体检报告（自动建好安全快照 + 顺手扫出隐藏 Bug）：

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
----------------------------------------------------------------
Next Steps (下一步建议):
  1. Run `agy-gatekeeper audit-code` anytime to catch hidden silent exceptions.
  2. Run `agy-gatekeeper fork-inspect main <branch>` to inspect forks safely.
================================================================
```

想单独查静默异常、或者给代码打个安全备份？直接跑：

```bash
agy-gatekeeper audit-code          # 扫描项目里隐藏的 except: pass
agy-gatekeeper fork-inspect main fork_remote/main   # 看懂别人 Fork 分支改了啥
```

---

### 实战前后对比效果（一眼看懂值不值）

#### 场景 1：AI 偷偷写了 `except: pass` 掩盖报错
- **没有 AGY Core（Before）**：测试脚本“看似没报错”，你以为修好了，上线后静默丢数据。
- **装上 AGY Core（After）**：运行 `agy-gatekeeper audit-code`，毫秒级精准定位到行号并阻断提交：
```text
🛡️ 正在执行反虚伪与静默异常吞噬 AST 静态扫描: ./your-project ...
============================================================
📋 代码反虚伪体检报告 (发现 1 处潜伏违规)
============================================================
🔴 src/sync_worker.py:42 -> 发现静默异常吞噬 (except Exception: pass)，严禁掩盖物理错误！
```

#### 场景 2：AI 连续 4 次重复报错死循环 / 试图整读 5,000 行大文件爆窗
- **没有 AGY Core（Before）**：主线程一路空转烧完几万 Token，或者上下文直接爆炸失忆。
- **装上 AGY Core（After）**：`PreToolUse` Hook 当场物理返回 `deny` 拦截并给出替代路线：
```json
{
  "decision": "deny",
  "reason": "检测到连续 4 次同类工具调用失败，触发防死循环熔断，请先定位根因或切换策略。"
}
```

#### 场景 3：想借鉴别人 GitHub Fork 里的好功能，但 Diff 有上千行
- **没有 AGY Core（Before）**：翻几千行 Diff 眼花缭乱，一不小心把对方的 `C:\Users\<user>` 硬编码一起合进来。
- **装上 AGY Core（After）**：跑一句 `agy-gatekeeper fork-inspect main fork_remote/main`，直接看懂：
```text
# Fork 魔改侦察报告 (main ... fork_remote/main)
- 变更文件总数: 2
- 分类分布: {'hook_or_gate': 1, 'tests': 1}
- ⚠️ 检测到硬编码用户路径（建议重写提取而非直接 cherry-pick）: ['agy_builder/hook_rules.py']

## 变更明细
- [M] agy_builder/hook_rules.py (hook_or_gate) | +符号: BaseRule.fast_guard, new_helper | ⚠️硬编码用户: dev_mod
- [A] tests/test_fast_guard.py (tests) | +符号: test_fast_guard
```

---

### ✨ What's New in v0.3.0（核心能力更新）

- **依赖反转与 `entry_points` 插件注入**：底座通过标准 `importlib.metadata.entry_points` 解耦私有扩展，支持外部包零侵入注册 CLI 子命令（`agy_core.plugins`）与工程模板（`agy_core.templates`）。
- **四档上下文预算矩阵与 Hook 并发加固**：[context_budget.py](agy_builder/context_budget.py) 新增 `200k`/`1m` 窗口 × `heavy_coding`/`general_qa` 四档动态黄红线与中英分密度 Token 估算；[global_hook_engine.py](agy_builder/global_hook_engine.py) 增加跨进程文件锁合并去重状态（`_merge_and_save_budget_warn_state`）、缓存超时冷重启与长窗切模预警。
- **三档记忆路由与决策 TTL 淘汰**：[session_memory.py](agy_builder/session_memory.py) 支持按交互特征自动分流 `tail_only` / `structured_hot` / `deep_cold_recall`（关键词直查 SQLite 冷库），并对历史决策执行版本 TTL 淘汰（`DECISION_MAX_AGE_REVISIONS=50`、`MAX_ACTIVE_DECISIONS=8`，支持 `pinned=True` 永久豁免）。
- **双槽位外脑分流提醒**：结合 [harness_router.py](agy_builder/harness_router.py) 首轮高读低写识别（`web_offload`）与 `PostInvocation` 中途探索膨胀检测，在不中断主线的前提下温和提醒将跨文件排查卸载至只读外脑。
- **自身防护与 `.pth` 路径动态解析**：[fleet_patrol.py](agy_builder/fleet_patrol.py) 与 [upgrader.py](agy_builder/upgrader.py) 默认排除 `agy-core` 自身；[snapshot_manager.py](agy_builder/snapshot_manager.py) 自动按当前运行态包路径向工程 `.venv` 写入 ASCII-Safe `agy_substrate.pth`。

---

### 6 大核心精髓（打开源码看门道）

仓库里包含 **130+ 套跨平台自动化测试**，全部精髓浓缩在下面 6 块能力里：

#### 1. 5 阶段 Fail-Open 生命周期钩子（不怕改坏弄崩客户端）
```mermaid
flowchart LR
    S["SessionStart<br/>自动恢复 STATE.md 与基线"] --> PI["PreInvocation<br/>选模校准与预算检查"]
    PI --> PT["PreToolUse<br/>高危命令/大文件读图拦截"]
    PT --> PO["PostInvocation<br/>轨迹审计与跨窗记忆同步"]
    PO --> ST["Stop<br/>变更回归验证与状态瘦身"]
```
- 核心入口：[global_hook_engine.py](agy_builder/global_hook_engine.py) 与零依赖垫片 [agy_hook_shim.py](agy_builder/agy_hook_shim.py)
- 亮点：运行期从 `~/.gemini/antigravity/runtime/releases/<current.txt>` 加载受控快照，**你平时在开发目录改代码，绝对不会把正在使用的 IDE 窗口搞瘫痪**；万一垫片遇到极端异常，自动记录日志并 Fail-Open 放行。

#### 2. 反虚伪代码审计与智能分层测试（拒绝“假满绿”）
- 核心模块：[anti_hypocrisy.py](agy_builder/anti_hypocrisy.py)、[gatekeeper.py](agy_builder/gatekeeper.py)、[test_impact_analyzer.py](agy_builder/test_impact_analyzer.py)
- 亮点：基于 Python AST 静态抓出静默异常吞噬；改代码后结合影响面分析（TTIA）精准挑选受波及测试套件真机运行，生成带耗时与真实通过数的防伪结果。

#### 3. 跨进程文件锁与秒级原子快照（多窗口并发不打架）
- 核心模块：[file_lock.py](agy_builder/file_lock.py)、[atomic_fs.py](agy_builder/atomic_fs.py)、[snapshot_manager.py](agy_builder/snapshot_manager.py)
- 亮点：纯标准库实现的 Windows + POSIX 跨进程文件锁（带 PID 存活探测与 Token 校验），支持多窗口同时工作而不写花共享状态；重大操作前秒级打快照，支持一键原子回退。

#### 4. `STATE.md` 跨会话记忆与 Token 防爆守卫
- 核心模块：[state_manager.py](agy_builder/state_manager.py)、[session_memory.py](agy_builder/session_memory.py)、[context_budget.py](agy_builder/context_budget.py)、[token_patrol.py](agy_builder/token_patrol.py)
- 亮点：只统计活跃上下文窗口的真实水位，防死循环、防连续无意义重试、防直接整读超大文档/多图爆窗；新开对话窗口自动注入上个窗口的焦点、决策与踩坑约束。

#### 5. 选模校准与智能体轨迹评测
- 核心模块：[model_calibration_gate.py](agy_builder/model_calibration_gate.py)、[harness_router.py](agy_builder/harness_router.py)、[trajectory_evaluator.py](agy_builder/trajectory_evaluator.py)
- 亮点：根据任务复杂度（改错别字 vs 底层并发重构）做轻量模型档位提醒，并支持对智能体工具调用轨迹做偏序 DAG 与黄金用例断言。

#### 6. Fork 魔改侦察与公版脱敏同步（为社区共建而生）
- 核心模块：[fork_scout.py](agy_builder/fork_scout.py)、[opensource_sync.py](agy_builder/opensource_sync.py)
- 亮点：别人 Fork 魔改了你的项目？用 `fork-inspect` 一键生成 AST 符号级变更摘要 + 硬编码隐私路径检测，还能用 `git worktree` 在沙箱里零污染试跑，好功能直接无损提取合入。

---

### 给开发者与魔改者的地图

```text
agy-core/
├── agy/                  # 顶层统一系统 API（一行 import agy）
├── agy_builder/          # 全部核心引擎（Hook、门禁、锁、快照、ForkScout、向导）
├── scripts/              # Git Hooks 与独立守护/审计脚本
├── .agents/              # 精简规则、子代理配置与默认 hooks.json
├── tests/                # 130+ 套跨平台自动化单测（Ubuntu + Windows CI 全绿）
├── pyproject.toml        # PEP 621 标准打包配置
├── CONTRIBUTING.md       # 贡献与模块化扩展指南
└── LICENSE               # MIT License
```

- **本地开发安装**：
  ```bash
  git clone https://github.com/mistriver-lab/agy-core.git
  cd agy-core
  pip install -e ".[dev]"
  pytest -m "not slow and not real_bus" -q
  ```
- **接入全局 Hook 与原子发布（`hook-release`）**：
  ```bash
  python -m agy_builder.gatekeeper setup --install-hooks   # 自动备份原有 hooks.json 为 .bak
  python -m agy_builder.gatekeeper hook-release            # 全量 py_compile + 导入冒烟 + Hook 单测门禁，通过后原子发布至 runtime/releases/
  python -m agy_builder.gatekeeper hook-status             # 检查全局 hooks.json 挂载与配置漂移状态
  ```
  `hook-release` 会在跨进程锁（`.release.lock`）保护下先校验编译、子进程导入与 6 组 Hook 门禁测试，全部通过后才原子切换 `runtime/releases/current.txt` 并同步垫片，任一环节失败均自动中止且不污染线上运行态。
- **扩展外部插件与模板（PEP 621 `entry_points` 注入）**：
  在外部插件包的 `pyproject.toml` 中声明入口点并 `pip install -e .`，AGY Core 即可自动发现加载：
  ```toml
  [project.entry-points."agy_core.plugins"]
  my_cli = "my_pkg.cli_plugin"          # 模块需暴露 register_subparsers(subparsers) 与 dispatch(action, args, gk, ...)

  [project.entry-points."agy_core.templates"]
  my-template = "my_pkg.template_mod"   # 按 template_id 动态加载，与 agy-core 零源码耦合
  ```
- **被 Hook 拦住了怎么办？（安全逃生口）**：
  - 如果是 Hook 升级后误拦：执行 `python -m agy_builder.gatekeeper hook-rollback` 一秒回退到上一版稳定快照；
  - 想排查为什么被拦或看垫片异常日志：直接查看 `~/.gemini/antigravity/logs/hook_failures.log`；
  - 本地临时提交草稿代码想跳过 Git 钩子：`git commit -m "WIP" --no-verify`（记得提 PR 前修复）。
- **参与共建**：欢迎直接提 Issue 吐槽或发 PR，或者贴出你的 Fork 分支！所有 PR 都会在 GitHub Actions 双平台自动验货。

---

<a id="english"></a>

## English

### Why AGY Core?

Using AI to write a 30-line script is effortless. Using AI to build and maintain real projects over long sessions quickly hits 4 painful walls:

1. **Broken code with no safety net**: The agent edits 8 files, breaks something subtle, and you have no clean snapshot to roll back to.
2. **Silent `except: pass` lies**: To make a script "stop crashing," the agent swallows exceptions silently and reports everything is working.
3. **Context bloat & amnesia**: Long conversations burn tokens, hit context cliffs, and forget architectural decisions you made 20 turns ago.
4. **Unverified "all tests passed" claims**: The agent skips real test execution or modifies files without running regression checks.

**AGY Core** turns soft prompt guidelines into **deterministic, zero-dependency Python runtime guardrails** (pure standard library, cross-platform Windows + POSIX).

> **Who is this for?** If you only ask AI for quick 30-line snippets, you don't need this. But once you rely on AI agents to maintain real codebases across long, multi-window sessions, AGY Core is the black box and safety belt that keeps them from going off the rails.

### Without vs. With AGY Core

| Pain Point | Prompt-Only Agent | With AGY Core |
| :--- | :--- | :--- |
| **Silent exception swallowing** | `except: pass` hides real bugs | `audit-code` catches exact file & line via Python AST |
| **Risky refactors** | Manual undo across chat history | Atomic `SnapshotManager` checkpoints & instant rollback |
| **Context bloat / multi-session races** | Conflicting state edits & forgotten constraints | Cross-process `file_lock` + `STATE.md` continuity + token budget breakers |
| **Broken hook scripts** | One bad edit bricks IDE tool calls | Fail-open `agy_hook_shim.py` runs from isolated `runtime/releases/` |
| **Adopting community forks** | Reading huge diffs blindly | `fork-inspect` outputs AST symbol deltas + hardcoded-path warnings |

### 30-Second Quick Start (Works on Any Python Project)

No specific IDE required—try it on any existing codebase in 30 seconds:

```bash
pip install git+https://github.com/mistriver-lab/agy-core.git
cd your-project
agy-gatekeeper setup --dir .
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

### Before & After in Action

1. **Catching hidden `except: pass` lies (`audit-code`)**:
   - **Before**: Agent hides a crash behind `except Exception: pass` and claims "Fixed!".
   - **After**: `agy-gatekeeper audit-code` flags the exact file & line via AST and blocks release (`🔴 src/sync_worker.py:42 -> silent except:pass`).
2. **Stopping infinite retry loops (`PreToolUse` hook)**:
   - **Before**: Agent burns tokens repeating the same failing command 10 times.
   - **After**: Hook returns `{"decision": "deny"}` after 4 identical failures and forces a root-cause reset.
3. **Adopting community forks safely (`fork-inspect`)**:
   - **Before**: Manually reading 1,000-line diffs and accidentally importing someone else's local paths.
   - **After**: `fork-inspect` prints exact AST symbol additions (`+BaseRule.fast_guard`) and warns on any hardcoded user paths.

### What's New in v0.3.0

- **Entry-Point Plugin Injection (`agy_core.plugins` / `agy_core.templates`)**: Register external Gatekeeper CLI commands (`register_subparsers` / `dispatch`) and custom project templates cleanly via standard `importlib.metadata.entry_points`.
- **4-Profile Context Budget Matrix & Locked Hook State**: Adaptive `200k`/`1m` × `heavy_coding`/`general_qa` thresholds with language-aware token estimation ([context_budget.py](agy_builder/context_budget.py)), cross-process locked state merging (`_merge_and_save_budget_warn_state`), idle cache-expiry alerts, and mid-session model-switch warnings.
- **3-Tier Memory Routing & Decision TTL Eviction**: Automatic routing across `tail_only`, `structured_hot`, and `deep_cold_recall` ([session_memory.py](agy_builder/session_memory.py)) plus revision-based decision TTL eviction (`DECISION_MAX_AGE_REVISIONS=50`, `MAX_ACTIVE_DECISIONS=8`, `pinned=True` exempt).
- **Dual-Slot Web-Offload Advisories**: First-turn (`web_offload` in [harness_router.py](agy_builder/harness_router.py)) and mid-session read-heavy offload hints without blocking execution.
- **Core Self-Exclusion & Dynamic `.pth` Injection**: Excludes `agy-core` from fleet patrol/upgrade mutations and dynamically writes ASCII-safe `agy_substrate.pth` paths into project virtual environments.

### 6 Core Pillars

1. **5-Stage Fail-Open Lifecycle Hooks** ([global_hook_engine.py](agy_builder/global_hook_engine.py), [agy_hook_shim.py](agy_builder/agy_hook_shim.py)): `SessionStart`, `PreInvocation`, `PreToolUse`, `PostInvocation`, and `Stop` hooks loaded from atomic release snapshots.
2. **AST Anti-Hypocrisy & Impact-Analyzed Testing** ([anti_hypocrisy.py](agy_builder/anti_hypocrisy.py), [gatekeeper.py](agy_builder/gatekeeper.py), [test_impact_analyzer.py](agy_builder/test_impact_analyzer.py)): Blocks silent `except: pass` and runs targeted verification suites.
3. **Cross-Process Locks & Atomic Snapshots** ([file_lock.py](agy_builder/file_lock.py), [atomic_fs.py](agy_builder/atomic_fs.py), [snapshot_manager.py](agy_builder/snapshot_manager.py)): Safe concurrent state updates and instant rollback.
4. **Cross-Session Continuity & Token Guard** ([state_manager.py](agy_builder/state_manager.py), [session_memory.py](agy_builder/session_memory.py), [context_budget.py](agy_builder/context_budget.py)): Keeps active context lean and preserves decisions across windows.
5. **Model Calibration & Trajectory Evaluation** ([model_calibration_gate.py](agy_builder/model_calibration_gate.py), [trajectory_evaluator.py](agy_builder/trajectory_evaluator.py)): Right-sizes model/thinking tiers and validates tool-call trajectories.
6. **Fork Scout & Clean Open-Source Sync** ([fork_scout.py](agy_builder/fork_scout.py), [opensource_sync.py](agy_builder/opensource_sync.py)): Inspects fork branches via AST diff + `git worktree` sandboxes so community improvements can be safely extracted.

### Contributor Setup, Hook Release, Plugins & License

```bash
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
pip install -e ".[dev]"
pytest -m "not slow and not real_bus" -q
```

- **Atomic Hook Release**:
  ```bash
  python -m agy_builder.gatekeeper setup --install-hooks
  python -m agy_builder.gatekeeper hook-release   # py_compile + import smoke + hook gate tests -> atomic runtime/releases/ publish
  python -m agy_builder.gatekeeper hook-status
  ```
- **Plugin Injection (`pyproject.toml`)**: Expose CLI modules under `[project.entry-points."agy_core.plugins"]` (`register_subparsers` + `dispatch`) and custom project templates under `[project.entry-points."agy_core.templates"]`.
- **Escape Hatch (If a hook blocks you unexpectedly)**:
  - Roll back the global hook release in one second: `python -m agy_builder.gatekeeper hook-rollback`
  - Inspect hook shim diagnostics: `~/.gemini/antigravity/logs/hook_failures.log`
  - Bypass local Git pre-commit checks for WIP commits: `git commit -m "WIP" --no-verify`

See [CONTRIBUTING.md](CONTRIBUTING.md) for modular extension rules. Licensed under [MIT](LICENSE).
