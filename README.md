<div align="center">

# AGY Core

**Runtime Guardrails, 5-Stage Lifecycle Hooks, Atomic Snapshots & Fork-Scout Substrate for Agentic Coding**  
**面向 Agentic Coding 工作流的纯标准库运行时护栏、5 阶段生命周期钩子、原子快照与 Fork 侦察底座**

[![AGY Core CI](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml/badge.svg)](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-brightgreen.svg)

[English](#english) · [中文说明](#中文说明)

</div>

---

<a id="english"></a>

## English

### Why AGY Core?

Long-running AI coding sessions often fail in predictable ways: context bloat, silent exception swallowing (`except: pass`), broken concurrent writes, or unverified "pass" claims. **AGY Core** turns soft prompt rules into deterministic, zero-dependency Python runtime guardrails.

### 5-Stage Fail-Open Hook Architecture

```mermaid
flowchart LR
    S["SessionStart<br/>Restore STATE.md & snapshot"] --> PI["PreInvocation<br/>Model tier & budget check"]
    PI --> PT["PreToolUse<br/>Block unsafe cmds & bloat"]
    PT --> PO["PostInvocation<br/>Audit & memory sync"]
    PO --> ST["Stop<br/>Verify & auto-compact"]
```

- **Fail-Open Isolation (`agy_hook_shim.py`)**: Executes from atomic release snapshots (`~/.gemini/antigravity/runtime/releases/`) so dev edits never brick active IDE sessions.
- **Cross-Platform Primitives**: Pure stdlib `file_lock` (Windows + POSIX), `atomic_fs`, unified `SubstratePaths`, and `fast_json`.
- **AST Anti-Hypocrisy Gate (`audit-code`)**: Statically catches silent exception swallowing (`except: pass`) and syntax errors.
- **Snapshot & Instant Rollback (`snapshot_manager.py`)**: Atomic file-level checkpoints before refactors or upgrades.
- **Fork Scout (`fork_scout.py`)**: Inspect community forks via Git diff + AST symbol delta, test in isolated `git worktree` sandboxes, and cherry-pick cleanly.

### Core CLI Toolbox

| Command | Purpose |
| :--- | :--- |
| `python -m agy_builder.gatekeeper audit-code` | AST scan for silent exception swallowing & syntax issues |
| `python -m agy_builder.gatekeeper hook-release` | Test & atomically publish hooks to `runtime/releases/` |
| `python -m agy_builder.gatekeeper fork-inspect main <ref>` | AST symbol diff + hardcoded path check on any fork branch |
| `python -m agy_builder.gatekeeper verify` | Run tiered smoke & impact-analyzed verification |

### Quick Start (30 Seconds, Any Python Project)

You don't need any specific IDE or complex config to try **AGY Core** on an existing project:

```bash
# Option A: Install directly via pip / uv (no clone needed)
pip install git+https://github.com/mistriver-lab/agy-core.git

# Run the onboarding wizard in your project (probes env, creates baseline snapshot, scans hidden issues)
agy-gatekeeper setup --dir .

# Or scan any codebase for silent exception swallowing (`except: pass`)
agy-gatekeeper audit-code
```

For contributors / full local dev:

```bash
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest -m "not slow and not real_bus" -q
```

---

<a id="中文说明"></a>

## 中文说明

### 为什么需要 AGY Core？

长程 AI 编程会话最容易在几个地方失控：**上下文膨胀爆窗、静默吞异常（`except: pass`）掩盖内伤、多会话并发写坏状态、以及“口头宣称测试通过”的虚假交付**。  
**AGY Core** 把这些容易被模型忽略的软规范，固化为**零三方依赖、纯 Python 标准库驱动的物理级硬护栏**。

### 核心能力一览

- **5 阶段 Fail-Open 生命周期钩子**：覆盖 `SessionStart`、`PreInvocation`、`PreToolUse`、`PostInvocation`、`Stop`，通过独立垫片 [agy_hook_shim.py](agy_builder/agy_hook_shim.py) 从受控快照加载，开发改代码绝不弄崩正在运行的客户端窗口。
- **跨平台底层原语**：纯标准库跨进程文件锁（`file_lock.py`）、原子写入（`atomic_fs.py`）、统一路径真值源（`substrate_paths.py`）。
- **AST 反虚伪与防泄漏门禁**：静态拦截 `except: pass` 与个人路径硬编码。
- **版本快照与秒级回退**：重构或升级前自动建基线快照，异常时秒级原子回滚。
- **Fork 魔改侦察（`fork_scout.py`）**：对任意社区 Fork 分支生成 AST 符号级增删摘要与硬编码风险雷达，配合 `git worktree` 沙箱零污染试跑与精准提取。

### 30 秒极简上手（任意 Python 项目零配置体验）

不需要特定客户端或复杂配置，在任意现有项目目录下跑两条命令即可立刻体检和加安全快照：

```bash
# 1. 直接安装（无需手动 clone）
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. 在你的项目目录运行一键向导（探测环境 + 建基线快照 + 扫出隐藏的 except: pass 隐患）
agy-gatekeeper setup --dir .

# 3. 随时单独执行 AST 反虚伪代码体检
agy-gatekeeper audit-code
```

### 常用命令速查（进阶与协同）

```bash
# 1. 克隆并安装完整开发环境（零运行时三方依赖）
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
pip install -e ".[dev]"

# 2. 侦察他人 Fork 魔改差异（AST 符号增量 + 硬编码检测）
python -m agy_builder.gatekeeper fork-inspect main fork_remote/main

# 3. 门禁验货并原子发布本地 Hook 运行时快照（已有 hooks.json 会自动备份）
python -m agy_builder.gatekeeper setup --install-hooks
python -m agy_builder.gatekeeper hook-release
```

### 目录结构

```text
agy-core/
├── agy/                  # 统一顶层系统 API (import agy)
├── agy_builder/          # Hook 引擎、门禁、锁、快照、ForkScout、导出器
├── scripts/              # Git Hooks 与独立审计/守护脚本
├── .agents/              # 默认精简规则、子代理模板与 hooks.json
├── tests/                # 跨平台自动化测试套件
├── pyproject.toml        # PEP 621 标准打包配置
├── CONTRIBUTING.md       # 贡献与模块化扩展指南
└── LICENSE               # MIT License
```

### 参与贡献与魔改共建

欢迎提交 Issue 或 Pull Request！详见 [CONTRIBUTING.md](CONTRIBUTING.md)。  
所有 PR 均会在 GitHub Actions（Ubuntu + Windows × Python 3.11 / 3.12）自动运行 `audit-code`、可移植性防泄漏检查与核心单测。

**License**: MIT — see [LICENSE](LICENSE).
