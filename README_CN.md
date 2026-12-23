<div align="center">

# AGY Core

**给 AI 编程智能体装上零依赖的“运行时操作系统与物理安全带”。**  
**一次装配即可后台全自动守护 —— 也可作为独立命令行工具箱，在任意 Python 工程开箱即用。**

[![AGY Core CI](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml/badge.svg)](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mistriver-lab/agy-core?color=blue)](https://github.com/mistriver-lab/agy-core/releases/latest)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-brightgreen.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

[English](README.md) | **简体中文** · [三层架构样板间](examples/README.md) · [变更日志 (Changelog)](CHANGELOG.md) · [架构规范 (Specs)](docs/specs/README.md) · [安全策略 (Security)](SECURITY.md) · [参与贡献 (Contributing)](CONTRIBUTING.md)

<br/>

![AGY Core Terminal Demo](assets/demo_terminal.svg)

</div>

---

## 💡 两种用法：小白零门槛，高手全自动

市面上大多数方案只是“写一堆提示词祈祷 AI 听话”。**AGY Core** 用纯 Python 标准库（**零三方依赖**）写成真正的运行时程序，提供两种使用方式：

- **🤖 全自动后台守护模式（核心体验 · 装一次永久省心）**：运行一次 `setup --install-hooks` + `hook-release` 接入全局钩子。之后你照常跟 AI 聊天写代码，**不用再手敲任何命令**——换窗口自动接力进度、按难度提醒省钱选模型、连错 4 次自动止损、大文件防爆窗、防越权乱改其他项目，全部在后台自动生效。
- **🧰 独立 CLI 工具箱模式（不绑任何 IDE · 随时按需调用）**：任意 Python 3.9+ 项目都能直接跑——提交前先测后提防手滑（`checkpoint`）、毫秒检索历史对话决策（`memory search`）、抓出 AI 偷偷写的 `except: pass`（`audit-code`）、一键体检多个项目（`fleet-audit`）、看懂别人 Fork 改了啥（`fork-inspect`）。

---

## 🚀 六大核心能力（说人话版）

| 核心能力 | 装上之后，帮你解决什么痛点？ |
| :--- | :--- |
| **1. 🛡️ 全自动生命周期守护 & Token 防爆熔断** | 全程盯着 AI 的每一次调用：连续报错 4 次自动强制止损，试图反复整读超大文件前自动提醒防爆窗，规则体积卡死在 **12KB** 以内防膨胀，禁止越权篡改其他工程。运行在隔离快照里，哪怕你开发改崩了代码，也绝不弄瘫正在用的 IDE。 |
| **2. 🧠 换窗口不失忆 & 历史记录秒搜** | 新开一个对话窗口，AI 自动接上个窗口没干完的活（`STATE.md`），不用再反复复制粘贴背景。所有历史决策与踩坑经验都在本地建好 SQLite 全文索引，一条命令毫秒找回。 |
| **3. 🎯 按难度智能选模型，把额度花在刀刃上** | 改错别字、查小问题时自动提醒用轻量省钱模型；遇到多 Bug 排查或复杂截图分析时自动建议切强力推理模型，不杀鸡用牛刀。 |
| **4. 🚢 多工程「舰队级」统一治理 & 插件扩展** | 同时维护 5 个、10 个 AI 工程不混乱：一条命令巡检所有工程的健康度与模板漂移，子工程保持零代码入侵，并支持按需挂载自己的私有插件与工程模板。 |
| **5. 🔒 先测后提安全锁 & 秒级时光机回退** | `checkpoint` 提交前自动先跑测试、拦截敏感文件、只提交你指定的文件，且**绝不自动 `git push`**。配合大改前自动打快照（随时 1 秒回退）、AST 静态扫描静默异常、以及多窗口并发文件锁，彻底杜绝改崩丢代码。 |
| **6. 🔍 社区 Fork 魔改侦察与沙箱验货** | 想吸收别人 Fork 里的好功能又怕踩坑？一键列出他具体改了哪些类/函数、有没有混进对方本机隐私路径，还能在隔离沙箱里零污染试跑。 |

---

## 👀 装上后的真实画面（一眼看懂有多爽）

### 画面 1：新开对话窗口 ➔ 后台自动恢复现场 + 选模提醒 *（全自动）*
不用再说“我昨天做到哪了”，开窗即刻接力：
```text
🎯 [现场复原] 《我的项目》| 焦点: 登录 Token 刷新重构 | 门禁: 🟢 PASS
📝 [在途任务接力] 上个窗口未完成：修复 401 并发重试边界条件
💡 [选模建议] 当前为轻量文案微调 → 推荐轻量省钱模型即可，无需开高阶模型。
```

### 画面 2：AI 连续 4 次重复报错死循环 ➔ 当场硬拦截止损 *（全自动）*
不让 AI 空转烧光几万 Token：
```json
{
  "decision": "deny",
  "reason": "检测到连续 4 次同类工具调用失败，触发防死循环熔断，请先定位根因或切换策略。"
}
```

### 画面 3：安全存档 & 历史冷库秒搜 *（按需 CLI）*
```bash
$ agy-gatekeeper checkpoint --file src/auth.py -m "fix(auth): 修复 401 刷新竞态"
🟢 [Checkpoint 存档] main @ ab739e1 | fix(auth): 修复 401 刷新竞态 (1 file，已通过测试，绝不自动 push)

$ agy-gatekeeper memory search "401 刷新"
[2026-12-23] 决策记录：auth 中间件重试上限固定为 1 次，防止死循环 (会话 09c792c4)
```

---

## ⚡ 小白 30 秒上手

```bash
# 1. 一行安装（Python >= 3.9，零三方运行依赖，不污染现有环境）
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. 在任意现有项目先体验独立 CLI 工具箱
cd your-project
agy-gatekeeper setup --dir .
agy-gatekeeper audit-code

# 3. （推荐）开启全自动后台守护钩子，装一次以后全自动生效
agy-gatekeeper setup --install-hooks
agy-gatekeeper hook-release
```

---

## ✨ v0.6.0 本版重磅更新

- **🏛️ 三层解耦架构实战样板间全面打通 (`examples/`)**：新增 Layer 3 极薄壳样板 `examples/thin_app/`（25 行 `manage.py` 委托 + 内核真机生效的 `.agents/hook_policy.json` + `.agents/rules/bloat_budget.json`），并升级 Layer 2 `examples/minimal_plugin/` 同时演示 `agy_core.plugins`（CLI 插件）与 `agy_core.templates`（模板插件）双扩展点。
- **📦 通用 SPEC-41 SemVer 升版与 Tag 自动发版模板**：新增零三方依赖的 `bump_version_template.py` 与 `release_on_tag_workflow.yml` 脚手架模板，支持按 Conventional Commits 自动升版发版。
- **📖 双语门面升级与规约索引清零死链**：拆分独立英文 `README.md` 与中文 `README_CN.md`，首页正文直观展示三层架构与 30 秒联动命令；修复 `docs/specs/README.md` 全部 404 相对路径并补齐 SPEC-27 / SPEC-35~39，新增回归测试 `tests/test_three_tier_examples.py`。

更早版本（`v0.5.0` / `v0.4.0` / `v0.3.0`）详见 [CHANGELOG.md](CHANGELOG.md)。

---

## ⌨️ 常用 CLI 命令速查

| 命令 | 作用 |
| :--- | :--- |
| `agy-gatekeeper setup --dir .` | 在任意项目一键建基线快照并做代码体检 |
| `agy-gatekeeper setup --install-hooks` | 接入 5 阶段全自动后台守护钩子（自动备份原配置） |
| `agy-gatekeeper hook-release` / `hook-rollback` | 原子发布或 1 秒回退后台守护钩子 |
| `agy-gatekeeper checkpoint --file <文件> -m "<说明>"` | 先测后提安全本地存档（拦密钥、绝不自动 push） |
| `agy-gatekeeper memory search <关键词>` | 在本地 SQLite 秒搜历史会话决策与踩坑记录 |
| `agy-gatekeeper audit-code` | AST 静态扫描隐藏的 `except: pass` 静默异常 |
| `agy-gatekeeper verify --if-changed` | 按变更影响面真机跑回归测试 |
| `agy-gatekeeper fleet-audit --json` | 只读巡检多个工程的对齐度与模板漂移 |
| `agy-gatekeeper fork-inspect main <branch>` | 审查社区 Fork 的 AST 符号变动与硬编码隐私路径 |

---

## 🏛️ 三层解耦架构（底座零耦合 · 私有零泄漏 · 业务零入侵）

AGY Core 将**开源公共底座**、**私有/领域插件层**与**极薄壳业务工程**彻底物理隔离：升级一次底座，全机子工程即时同步最新护栏，私有业务逻辑则留在外部插件中永不污染公版仓：

| 架构层级 | 核心职责 | 本仓直接可运行代码 |
| :--- | :--- | :--- |
| **Layer 1 · 公共底座 (`agy-core`)** | 5 阶段 Fail-Open Hook、SQLite 跨窗记忆、文件锁、快照与 Gatekeeper CLI | 根目录 `agy_builder/`（`plugin_contract.py`、`runtime_manage.py`） |
| **Layer 2 · 私有/领域插件层** | 基于 PEP 621 `entry_points` 动态注入私有 CLI 子命令与领域工程模板 | [`examples/minimal_plugin/`](examples/minimal_plugin/)（`agy_core.plugins` + `agy_core.templates`） |
| **Layer 3 · 业务薄壳工程层** | 仅需 ~25 行 `manage.py` 薄壳委托底座 + 按项目定制 `.agents/hook_policy.json` | [`examples/thin_app/`](examples/thin_app/)（`manage.py`、`hook_policy.json`、`STATE.md`） |

```bash
# 30 秒真机跑通三层联动（完整说明见 examples/README.md）
pip install -e . && pip install -e examples/minimal_plugin
agy-gatekeeper hello --name "3-Tier World"
python examples/thin_app/manage.py doctor
```

---

## 🔧 底层生命周期与源码地图（给进阶开发者与贡献者）

```mermaid
flowchart LR
    S["SessionStart<br/>自动恢复 STATE.md 与在途接力"] --> PI["PreInvocation<br/>选模档位与上下文预算检查"]
    PI --> PT["PreToolUse<br/>写权隔离、防死循环与防膨胀拦截"]
    PT --> PO["PostInvocation<br/>轨迹审计与跨窗记忆同步"]
    PO --> ST["Stop<br/>变更回归验证与标题自动校准"]
```

<details>
<summary><b>点击展开：分层拓扑图、核心模块清单、插件扩展与安全逃生口</b></summary>

```mermaid
flowchart TB
    subgraph Apps["你的业务工程（零代码入侵 / 可选极薄壳 manage.py）"]
        A1["App A (Python / Web)"]
        A2["App B (Data / AI)"]
    end

    subgraph Core["agy-core（MIT 公版单一真理源 · 零三方依赖）"]
        G["Gatekeeper CLI 与全局治理<br/>setup / memory / checkpoint / verify / ship / fleet-audit / fork-inspect"]
        H["5 阶段 Fail-Open Hook 内核<br/>global_hook_engine.py · agy_hook_shim.py · context_budget.py · bloat_guard.py"]
        R["运行时基础设施原语<br/>file_lock.py · atomic_fs.py · snapshot_manager.py · session_memory.py · enclave_watcher.py"]
    end

    subgraph Plugins["外部私有/社区扩展（PEP 621 entry_points 动态注入）"]
        P1["agy_core.plugins（自定义 CLI 子命令）"]
        P2["agy_core.templates（垂直领域工程模板）"]
    end

    A1 & A2 -->|thin-stub / CLI| Core
    Plugins -->|importlib.metadata| Core
```

- **本地开发与测试**：
  ```bash
  git clone https://github.com/mistriver-lab/agy-core.git
  cd agy-core && pip install -e ".[dev]"
  pytest -m "not slow and not real_bus" -q
  ```
- **零耦合插件注入（`pyproject.toml`）**：在外部插件包声明 `[project.entry-points."agy_core.plugins"]`（暴露 `register_subparsers` + `dispatch`）与 `[project.entry-points."agy_core.templates"]`，安装后自动发现加载。
- **项目级 Hook 覆写**：在任意工程根目录放入 `.agents/hook_policy.json` 即可单独定制规则。
- **安全逃生口（被 Hook 误拦怎么办？）**：
  - 1 秒回退上一版稳定 Hook 快照：`python -m agy_builder.gatekeeper hook-rollback`
  - 查看垫片诊断日志：`~/.gemini/antigravity/logs/hook_failures.log`
  - 本地临时草稿跳过 Git 钩子：`git commit -m "WIP" --no-verify`

</details>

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

- **必须用 Antigravity 客户端吗？Cursor / Claude Code / 普通 Python 项目能用吗？**
  不绑定。所有 CLI 工具（`setup`、`checkpoint`、`memory search`、`audit-code`、`verify`、`fleet-audit`、`fork-inspect`）、原子快照与 Git 钩子在任意 Python 3.9+ 工程开箱即用；5 阶段全自动后台钩子遵循标准 `stdin/stdout` JSON 协议，原生支持 Antigravity 2.0+ 及兼容该协议的客户端。
- **会联网上传代码或收集遥测数据吗？**
  **绝不。** 100% 本地运行、零三方依赖、零外网请求。详见 [SECURITY.md](SECURITY.md)。
- **不想用了怎么彻底卸载？**
  执行 `pip uninstall agy-core` 即可；如曾开启全局 Hook，还原 `~/.gemini/antigravity/hooks.json.bak` 即可秒级恢复原状。

---

本项目基于 [MIT License](LICENSE) 开源。
