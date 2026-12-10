"""Open-Source Public Repository Exporter & Sync Gate (公版脱敏导出与双轨同步器).

负责从本地开发母港（包含私有垂直业务与运行账本）中，确定性地抽离出干净、
跨平台、可直接推送到 GitHub 的 `agy-core` 公版仓库目录，并在导出后自动执行
硬编码路径扫描、`py_compile` 编译校验与可选的沙箱 `pytest` 门禁。
"""
from __future__ import annotations

import json
import logging
import py_compile
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .fork_scout import detect_hardcoded_user_paths, scan_portability_leaks
from .substrate_paths import default_substrate_root

logger = logging.getLogger(__name__)

_DOC_ABS_LINK_RE = re.compile(
    r"file:///[A-Za-z]:/[Uu]sers/[^/]+/Desktop/%E9%A1%B9%E7%9B%AE%E6%9E%84%E5%BB%BA%E5%99%A8/|file:///[A-Za-z]:/[Uu]sers/[^/]+/Desktop/项目构建器/",
    re.IGNORECASE,
)
_DOC_DESKTOP_RE = re.compile(
    r"[A-Za-z]:(?:[/\\]{1,2})[Uu]sers(?:[/\\]{1,2})[^/\\`\"'\s]+(?:[/\\]{1,2})Desktop"
)
_DOC_GEMINI_RE = re.compile(
    r"[A-Za-z]:(?:[/\\]{1,2})[Uu]sers(?:[/\\]{1,2})[^/\\`\"'\s]+(?:[/\\]{1,2})\.gemini"
)

# 本地私有垂直业务模块：绝不进入公版仓库
PRIVATE_VERTICAL_MODULES: frozenset[str] = frozenset(
    {
        "chaebol_transplant_packager.py",
        "korea_de_ai_armor.py",
        "romance_domain_validators.py",
        "shouda_governance_engine.py",
        "grid_vision_template.py",
        "soul_mirror_template.py",
    }
)

PRIVATE_MODULE_STEMS: frozenset[str] = frozenset(Path(m).stem for m in PRIVATE_VERTICAL_MODULES)

PRIVATE_TEMPLATE_IDS: tuple[str, ...] = (
    "grid-vision-auditor",
    "wechat-soul-mirror",
)

PRIVATE_SPEC_FILES: frozenset[str] = frozenset(
    {
        "chaebol_romance_deep_transplant_specification.md",
    }
)

ROOT_PUBLIC_FILES: tuple[str, ...] = (
    "LICENSE",
    "pyproject.toml",
    "pytest.ini",
    ".gitignore",
    ".env.example",
    "CONTRIBUTING.md",
    "requirements.txt",
    "cli.py",
    "manage.py",
)

PUBLIC_WORKFLOW_FILES: tuple[str, ...] = (
    ".github/workflows/ci.yml",
)

PUBLIC_SCRIPT_FILES: tuple[str, ...] = (
    "scripts/post_turn_audit.py",
    "scripts/security_interceptor.py",
    "scripts/install_git_hooks.py",
    "scripts/network_radar.py",
    "scripts/test_watcher_daemon.py",
)

PUBLIC_AGENT_SUBDIRS: tuple[str, ...] = (
    "rules",
    "subagents",
    "scripts",
    "experts",
)

PUBLIC_AGENT_SKILLS: tuple[str, ...] = (
    "project-builder",
    "agy-swarm-dispatch",
)

# 已知与特定宿主机桌面应用或本机 ~/.gemini 运行态耦合的脚本/测试文件名
HOST_COUPLED_TESTS: frozenset[str] = frozenset(
    {
        "run_fleet_sample_tests.py",
        "scan_desktop_fleet.py",
        "test_fleet_rule_hygiene.py",
        "test_fleet_doctor_shared_mcp.py",
        "test_tiered_test_pyramid.py",
        "test_grid_vision_template.py",
        "test_soul_mirror_template.py",
        "test_client_v229_compatibility.py",
        "test_epistemic_sourcing_gate.py",
        "test_fleet_monitor_runtime.py",
        "test_fleet_monitor_sidecar.py",
        "test_hook_overwrite.py",
        "test_plugin_autonomous_management.py",
        "test_substrate_manager.py",
        "test_manage_py_audit_task.py",
        "test_media_qa_subagents.py",
        "test_gemini4_quota_guard.py",
        "test_tiered_test_impact_analyzer.py",
        "test_rule11_and_inheritance_spec.py",
        "test_specification_audit.py",
        "test_testing_module_upgrade.py",
    }
)


def render_terminal_demo_svg() -> str:
    """生成高清晰度终端演示 SVG，用于在 GitHub README 首屏直观展示效果。"""
    return """<svg xmlns="http://www.w3.org/2000/svg" width="820" height="390" viewBox="0 0 820 390" role="img" aria-label="AGY Core Terminal Demo">
  <rect width="820" height="390" rx="12" fill="#0d1117"/>
  <rect x="0" y="0" width="820" height="36" rx="12" fill="#161b22"/>
  <circle cx="22" cy="18" r="6" fill="#ff5f56"/>
  <circle cx="42" cy="18" r="6" fill="#ffbd2e"/>
  <circle cx="62" cy="18" r="6" fill="#27c93f"/>
  <text x="410" y="23" text-anchor="middle" fill="#8b949e" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="13">agy-gatekeeper — Python 3.11 — zero dependencies</text>
  <g font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="13.5">
    <text x="24" y="68" fill="#58a6ff">$ agy-gatekeeper setup --dir ./my-project</text>
    <text x="24" y="92" fill="#8b949e">================================================================</text>
    <text x="24" y="114" fill="#f0f6fc" font-weight="bold">AGY Core Onboarding &amp; Setup Summary</text>
    <text x="24" y="136" fill="#8b949e">================================================================</text>
    <text x="24" y="160" fill="#c9d1d9">Target Workspace : ./my-project</text>
    <text x="24" y="182" fill="#c9d1d9">Python / Git     : Python 3.11.9 | git=OK</text>
    <text x="24" y="204" fill="#c9d1d9">Detected Clients : antigravity, claude_code</text>
    <text x="24" y="226" fill="#3fb950">Actions Taken    : create:STATE.md, create:.agents/rules/GEMINI.md, create:baseline_snapshot</text>
    <text x="24" y="248" fill="#d29922">Code Health Scan : 2 issues (2 silent except:pass detected)</text>
    <text x="24" y="270" fill="#8b949e">----------------------------------------------------------------</text>
    <text x="24" y="298" fill="#58a6ff">$ agy-gatekeeper audit-code</text>
    <text x="24" y="322" fill="#f85149">src/sync_worker.py:42 -&gt; SILENT_EXCEPTION_SWALLOW (except Exception: pass)</text>
    <text x="24" y="346" fill="#3fb950">Snapshot snap_20261207_163000 ready — instant rollback enabled.</text>
  </g>
</svg>
"""


def render_public_readme() -> str:
    """生成面向 GitHub 外部开发者的中英双语正式公版 README.md。"""
    return """<div align="center">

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
- **没有 AGY Core（Before）**：翻几千行 Diff 眼花缭乱，一不小心把对方的 `C:\\Users\\<user>` 硬编码一起合进来。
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
"""


def render_clean_state_md() -> str:
    """生成不含任何私人历史记录的公版初始 STATE.md。"""
    return """# 🧭 AGY Core 状态记忆 (STATE.md)

> 本文件用于跨会话断点续存，保持精简以控制冷启动上下文预算。

## 🎯 当前焦点
- 维护跨平台通用底座、5 阶段 Hook 护栏与社区 Fork 协同能力

## 📋 待办任务
- 无待办

## 🚦 门禁基线
- 🟢 PASS (Clean Public Baseline)
"""


def render_clean_changelog_md() -> str:
    """生成公版初始历史里程碑档案馆 (CHANGELOG.md)。"""
    return """# 📜 项目历史里程碑档案馆 (CHANGELOG.md)

## 📦 历史已达成里程碑归档

- [x] 0.1.0 Initial Open-Source Core Release: 5-stage fail-open lifecycle hook shim and global circuit breaker
- [x] Cross-platform file lock, atomic FS, and unified `SubstratePaths`
- [x] Snapshot & instant rollback engine
- [x] AST anti-hypocrisy linter, portability leak scanner, and `ForkScout`
"""


def render_clean_gemini_md() -> str:
    """生成精简且满足字符预算的公版 .agents/rules/GEMINI.md。"""
    return """---
trigger: always_on
---
# AGY Core Engineering Rules

- **Zero-Dependency Core**: Keep `agy_builder/` and `agy/` on Python stdlib only.
- **No Hardcoded User Paths**: Always resolve paths via `agy_builder.substrate_paths`.
- **Anti-Hypocrisy**: Never swallow exceptions silently (`except: pass`); run `python -m agy_builder.gatekeeper audit-code`.
- **Verification First**: Run targeted `pytest` after edits and release hooks via `hook-release`.
"""


_PUBLIC_FRAMEWORK_NAMES = frozenset({"AGY-OS", "项目构建器", "agy-core"})


def render_public_calibration_registry(src_file: Optional[Path] = None) -> str:
    """生成脱敏后的公版模型校准台账 JSON（清空所有私有 workspace_hints 与个人桌面实盘 evidence）。"""
    data: Dict[str, Any] = {"schema_version": "1.0.0", "entries": []}
    if src_file is not None and Path(src_file).is_file():
        try:
            loaded = json.loads(Path(src_file).read_text(encoding="utf-8", errors="replace"))
            if isinstance(loaded, dict):
                data["schema_version"] = loaded.get("schema_version", "1.0.0")
                if loaded.get("official_doc_synced_at"):
                    data["official_doc_synced_at"] = loaded["official_doc_synced_at"]
                clean_entries = []
                for entry in loaded.get("entries", []):
                    if not isinstance(entry, dict):
                        continue
                    c_entry = dict(entry)
                    c_entry["workspace_hints"] = []
                    c_entry["evidence"] = ""
                    clean_entries.append(c_entry)
                data["entries"] = clean_entries
        except (OSError, ValueError) as exc:
            logger.debug("读取公版/校准配置失败: %s", exc)
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _collect_private_forbidden_tokens(source_root: Path) -> List[str]:
    """动态收集本地私有工程名禁词（绝不硬编码在公版源码中）。"""
    tokens: List[str] = []
    seen: set[str] = set()

    def _add(tok: Any) -> None:
        s = str(tok or "").strip()
        if len(s) >= 4 and s not in _PUBLIC_FRAMEWORK_NAMES and s not in seen:
            seen.add(s)
            tokens.append(s)

    cal_file = source_root / ".agents" / "knowledge" / "model_calibration_registry.json"
    if cal_file.is_file():
        try:
            loaded = json.loads(cal_file.read_text(encoding="utf-8", errors="replace"))
            for entry in loaded.get("entries", []) if isinstance(loaded, dict) else []:
                if isinstance(entry, dict):
                    for hint in entry.get("workspace_hints", []) or []:
                        _add(hint)
        except (OSError, ValueError) as exc:
            logger.debug("读取公版/校准配置失败: %s", exc)

    priv_file = Path.home() / ".gemini" / "antigravity" / "knowledge" / "private_forbidden_tokens.json"
    if priv_file.is_file():
        try:
            loaded = json.loads(priv_file.read_text(encoding="utf-8", errors="replace"))
            if isinstance(loaded, list):
                for item in loaded:
                    _add(item)
            elif isinstance(loaded, dict):
                for item in loaded.get("tokens", []) or []:
                    _add(item)
        except (OSError, ValueError) as exc:
            logger.debug("读取公版/校准配置失败: %s", exc)

    return tokens


class OpenSourceExporter:
    """确定性导出与校验公版开源仓库树。"""

    @staticmethod
    def _has_leak(text: str, forbidden_tokens: Sequence[str]) -> Optional[str]:
        users = detect_hardcoded_user_paths(text)
        if users:
            return f"hardcoded_user_path:{','.join(users)}"
        for tok in forbidden_tokens:
            if tok and tok in text:
                return f"forbidden_token:{tok}"
        return None

    @classmethod
    def _is_test_portable(cls, test_file: Path, forbidden_tokens: Sequence[str]) -> tuple[bool, str]:
        if test_file.name in HOST_COUPLED_TESTS:
            return False, "host_coupled_allowlist"
        text = test_file.read_text(encoding="utf-8", errors="replace")
        for stem in PRIVATE_MODULE_STEMS:
            if stem in text:
                return False, f"imports_private_module:{stem}"
        for tpl_id in PRIVATE_TEMPLATE_IDS:
            if tpl_id in text:
                return False, f"uses_private_template:{tpl_id}"
        if "from tools." in text or "import tools." in text:
            return False, "imports_unexported_tools"
        leak = cls._has_leak(text, forbidden_tokens)
        if leak:
            return False, leak
        return True, "portable"

    @classmethod
    def _copy_clean_file(
        cls,
        src_file: Path,
        dst_file: Path,
        rel_label: str,
        copied_files: List[str],
        excluded_files: List[Dict[str, str]],
        forbidden_tokens: Sequence[str],
        sanitize_markdown_paths: bool = False,
    ) -> None:
        if not src_file.is_file():
            return
        if src_file.name in PRIVATE_SPEC_FILES:
            excluded_files.append({"path": rel_label, "reason": "private_vertical_spec"})
            return
        if src_file.suffix.lower() in {".py", ".md", ".txt", ".json", ".toml", ".yml", ".yaml", ".example"}:
            text = src_file.read_text(encoding="utf-8", errors="replace")
            if sanitize_markdown_paths and src_file.suffix.lower() == ".md":
                cleaned = _DOC_ABS_LINK_RE.sub("", text)
                cleaned = _DOC_DESKTOP_RE.sub("~/Desktop", cleaned)
                cleaned = _DOC_GEMINI_RE.sub("~/.gemini", cleaned)
                leak = cls._has_leak(cleaned, forbidden_tokens)
                if leak:
                    logger.warning("公版脱敏排除白名单文档 [%s]: %s", rel_label, leak)
                    excluded_files.append({"path": rel_label, "reason": leak})
                    return
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                dst_file.write_text(cleaned, encoding="utf-8")
                copied_files.append(rel_label)
                return
            leak = cls._has_leak(text, forbidden_tokens)
            if leak:
                excluded_files.append({"path": rel_label, "reason": leak})
                return
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)
        copied_files.append(rel_label)

    @classmethod
    def export_public_repo(
        cls,
        source_root: Path | str,
        output_dir: Path | str,
        substrate_root: Optional[Path | str] = None,
        clean_output: bool = True,
        run_tests: bool = False,
        forbidden_tokens: Sequence[str] = (),
        verify_timeout: int = 480,
    ) -> Dict[str, Any]:
        """将母港中的通用底座脱敏导出到 output_dir 并执行门禁校验。"""
        src = Path(source_root).resolve()
        out = Path(output_dir).resolve()
        sub_root = Path(substrate_root).resolve() if substrate_root else default_substrate_root()

        if out == src:
            raise ValueError("output_dir 不能与 source_root 相同")

        if clean_output and out.exists():
            for child in list(out.iterdir()):
                if child.name == ".git":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        out.mkdir(parents=True, exist_ok=True)

        copied_files: List[str] = []
        excluded_files: List[Dict[str, str]] = []
        effective_forbidden_tokens: List[str] = list(
            dict.fromkeys([*(forbidden_tokens or ()), *_collect_private_forbidden_tokens(src)])
        )

        # 1. 复制根目录开源工程件与通用脚本
        for rel in ROOT_PUBLIC_FILES + PUBLIC_WORKFLOW_FILES + PUBLIC_SCRIPT_FILES:
            cls._copy_clean_file(src / rel, out / rel, rel, copied_files, excluded_files, effective_forbidden_tokens)

        # 2. 生成洁净公版 README.md、终端演示 SVG、初始 STATE.md 与 CHANGELOG.md
        (out / "README.md").write_text(render_public_readme(), encoding="utf-8")
        copied_files.append("README.md")
        demo_svg = out / "assets" / "demo_terminal.svg"
        demo_svg.parent.mkdir(parents=True, exist_ok=True)
        demo_svg.write_text(render_terminal_demo_svg(), encoding="utf-8")
        copied_files.append("assets/demo_terminal.svg")
        (out / "STATE.md").write_text(render_clean_state_md(), encoding="utf-8")
        copied_files.append("STATE.md")
        (out / "CHANGELOG.md").write_text(render_clean_changelog_md(), encoding="utf-8")
        copied_files.append("CHANGELOG.md")

        # 3. 复制 agy/ 统一门面
        agy_src = src / "agy"
        if agy_src.is_dir():
            for py_f in sorted(agy_src.glob("*.py")):
                cls._copy_clean_file(
                    py_f, out / "agy" / py_f.name, f"agy/{py_f.name}", copied_files, excluded_files, effective_forbidden_tokens
                )

        # 4. 复制 agy_builder/ 通用模块（含子包 commands/、templates/ 与 model_catalog.json，严格过泄漏门禁）
        builder_src = src / "agy_builder"
        if builder_src.is_dir():
            builder_items: List[Path] = list(sorted(builder_src.glob("*.py")))
            cat_file = builder_src / "model_catalog.json"
            if cat_file.is_file():
                builder_items.append(cat_file)
            for sub_pkg in ("commands", "templates"):
                sub_dir = builder_src / sub_pkg
                if sub_dir.is_dir():
                    for item in sorted(sub_dir.iterdir()):
                        if item.is_file() and item.name != "__pycache__" and not item.name.endswith(".pyc"):
                            builder_items.append(item)
            for item in builder_items:
                rel_sub = item.relative_to(builder_src).as_posix()
                if item.name in PRIVATE_VERTICAL_MODULES:
                    excluded_files.append({"path": f"agy_builder/{rel_sub}", "reason": "private_vertical_module"})
                    continue
                before_excluded = len(excluded_files)
                cls._copy_clean_file(
                    item,
                    out / "agy_builder" / rel_sub,
                    f"agy_builder/{rel_sub}",
                    copied_files,
                    excluded_files,
                    effective_forbidden_tokens,
                )
                if len(excluded_files) > before_excluded:
                    raise RuntimeError(
                        f"公版导出阻断：通用模块 agy_builder/{rel_sub} 检测到泄漏: {excluded_files[-1]['reason']}"
                    )

        # 5. 若宿主机存在 AGY-OS/agy_os 且通过 AST 反虚伪扫描，合并其纯微内核包
        agy_os_pkg = sub_root / "agy_os"
        included_agy_os = False
        if agy_os_pkg.is_dir():
            from .anti_hypocrisy import AntiHypocrisyLinter

            os_violations = AntiHypocrisyLinter().scan_directory(agy_os_pkg, exclude_tests=True)
            if os_violations:
                excluded_files.append(
                    {
                        "path": "agy_os/",
                        "reason": f"anti_hypocrisy_violations:{len(os_violations)}",
                    }
                )
            else:
                for py_f in sorted(agy_os_pkg.glob("*.py")):
                    dst_f = out / "agy_os" / py_f.name
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(py_f, dst_f)
                    copied_files.append(f"agy_os/{py_f.name}")
                included_agy_os = True

        # 6. 复制洁净 .agents/ 运行时基座资产（排除个人快照、历史记忆与私有技能）
        agents_src = src / ".agents"
        if agents_src.is_dir():
            for file_name in ("hooks.json", "template_manifest.json"):
                cls._copy_clean_file(
                    agents_src / file_name,
                    out / ".agents" / file_name,
                    f".agents/{file_name}",
                    copied_files,
                    excluded_files,
                    effective_forbidden_tokens,
                )
            for subdir in PUBLIC_AGENT_SUBDIRS:
                sd = agents_src / subdir
                if sd.is_dir():
                    for item in sorted(sd.rglob("*")):
                        if item.is_file() and "__pycache__" not in item.parts:
                            rel = item.relative_to(src).as_posix()
                            cls._copy_clean_file(item, out / rel, rel, copied_files, excluded_files, effective_forbidden_tokens)
            for skill_name in PUBLIC_AGENT_SKILLS:
                sk_dir = agents_src / "skills" / skill_name
                if sk_dir.is_dir():
                    for item in sorted(sk_dir.rglob("*")):
                        if item.is_file() and "__pycache__" not in item.parts:
                            rel = item.relative_to(src).as_posix()
                            cls._copy_clean_file(
                                item,
                                out / rel,
                                rel,
                                copied_files,
                                excluded_files,
                                effective_forbidden_tokens,
                                sanitize_markdown_paths=True,
                            )
            cal_reg = agents_src / "knowledge" / "model_calibration_registry.json"
            if cal_reg.is_file():
                rel = cal_reg.relative_to(src).as_posix()
                cal_out = out / rel
                cal_out.parent.mkdir(parents=True, exist_ok=True)
                cal_out.write_text(render_public_calibration_registry(cal_reg), encoding="utf-8")
                copied_files.append(rel)
            mcp_cfg_out = out / ".agents" / "mcp_config.json"
            if not mcp_cfg_out.exists():
                mcp_cfg_out.parent.mkdir(parents=True, exist_ok=True)
                mcp_cfg_out.write_text('{"mcpServers": {}}\n', encoding="utf-8")
                copied_files.append(".agents/mcp_config.json")
            gemini_rule_out = out / ".agents" / "rules" / "GEMINI.md"
            gemini_rule_out.parent.mkdir(parents=True, exist_ok=True)
            gemini_rule_out.write_text(render_clean_gemini_md(), encoding="utf-8")

        # 7. 复制通用规范文档（自动脱敏文档示例路径并过滤含私人路径或个人台账的文档）
        docs_src = src / "docs"
        if docs_src.is_dir():
            eng_spec = docs_src / "ENGINEERING_SPECIFICATION.md"
            if eng_spec.is_file():
                cls._copy_clean_file(
                    eng_spec,
                    out / "docs" / "ENGINEERING_SPECIFICATION.md",
                    "docs/ENGINEERING_SPECIFICATION.md",
                    copied_files,
                    excluded_files,
                    effective_forbidden_tokens,
                    sanitize_markdown_paths=True,
                )
            specs_dir = docs_src / "specs"
            if specs_dir.is_dir():
                for spec_f in sorted(specs_dir.rglob("*")):
                    if spec_f.is_file():
                        rel = spec_f.relative_to(src).as_posix()
                        cls._copy_clean_file(
                            spec_f,
                            out / rel,
                            rel,
                            copied_files,
                            excluded_files,
                            effective_forbidden_tokens,
                            sanitize_markdown_paths=True,
                        )

        # 8. 复制可移植测试与测试夹具（tests/fixtures/）
        tests_src = src / "tests"
        exported_test_count = 0
        if tests_src.is_dir():
            for test_f in sorted(tests_src.glob("*.py")):
                ok, reason = cls._is_test_portable(test_f, effective_forbidden_tokens)
                if not ok:
                    excluded_files.append({"path": f"tests/{test_f.name}", "reason": reason})
                    continue
                dst_f = out / "tests" / test_f.name
                dst_f.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(test_f, dst_f)
                copied_files.append(f"tests/{test_f.name}")
                exported_test_count += 1

            fixtures_src = tests_src / "fixtures"
            if fixtures_src.is_dir():
                for fix_f in sorted(fixtures_src.rglob("*")):
                    if fix_f.is_file() and "__pycache__" not in fix_f.parts:
                        rel = fix_f.relative_to(src).as_posix()
                        cls._copy_clean_file(fix_f, out / rel, rel, copied_files, excluded_files, effective_forbidden_tokens)

        # 9. 强制出口门禁 A: 隐私与硬编码路径扫描（覆盖 JSON 与 TXT）
        scan_targets: List[Path] = []
        for ext in ("*.py", "*.md", "*.toml", "*.yml", "*.yaml", "*.example", "*.json", "*.txt"):
            scan_targets.extend(out.rglob(ext))
        leaks = scan_portability_leaks(scan_targets, forbidden_tokens=effective_forbidden_tokens)
        if leaks:
            raise RuntimeError(f"公版导出阻断：检测到可移植性/隐私泄漏: {leaks}")

        # 10. 强制出口门禁 B: 全量 py_compile 编译校验
        py_files = sorted(out.rglob("*.py"))
        for py_f in py_files:
            py_compile.compile(str(py_f), doraise=True)

        # 11. 可选门禁 C: 在导出目录内沙箱运行核心 pytest（临时创建基线快照后清理）
        pytest_result: Optional[Dict[str, Any]] = None
        if run_tests:
            snap_dir = out / ".agents" / ".snapshots"
            created_ci_snap = False
            if not snap_dir.exists():
                snap_init = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        "from agy_builder.snapshot_manager import SnapshotManager; SnapshotManager.create_snapshot('.', 'ci-verify')",
                    ],
                    cwd=str(out),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    check=False,
                )
                created_ci_snap = snap_init.returncode == 0
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-m", "not slow and not real_bus", "-q"],
                    cwd=str(out),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=verify_timeout,
                    check=False,
                )
            finally:
                if created_ci_snap and snap_dir.exists():
                    shutil.rmtree(snap_dir, ignore_errors=True)
            pytest_result = {
                "returncode": proc.returncode,
                "summary": (proc.stdout or "").strip().splitlines()[-1] if proc.stdout else "",
                "stderr_tail": (proc.stderr or "")[-400:],
            }
            if proc.returncode != 0:
                raise RuntimeError(f"公版导出沙箱 pytest 失败 (exit={proc.returncode}): {proc.stdout[-1200:]}")

        return {
            "status": "ok",
            "output_dir": str(out),
            "total_exported_files": len(copied_files),
            "exported_test_count": exported_test_count,
            "excluded_count": len(excluded_files),
            "included_agy_os": included_agy_os,
            "compiled_py_count": len(py_files),
            "leaks_found": 0,
            "pytest_result": pytest_result,
            "excluded_files": excluded_files,
        }
