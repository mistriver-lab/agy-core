# AGY 底座同步与单项目外挂契约 (Facade & Extension Contract)

## 1. 底座 3 层同步架构
| 层级 | 载体与通道 | 生效方式 | 适用场景 |
| :--- | :--- | :--- | :--- |
| L1 API 直连层 | `agy/__init__.py` + 全局 `agy_substrate.pth` | 母港改完并过门禁后，业务代码 `import agy` 实时直连读取 | 文档读写、总线、快照、崩溃哨兵、选模建议、质检等公共能力 |
| L2 全局运行时层 | `~/.gemini/config/rules/` + `hooks.json` (`runtime/releases/`) | 母港执行 `python -m agy_builder.gatekeeper hook-release` 原子发布 | 会话复原快照、Token 熔断、安全拦截等全局生命周期策略 |
| L3 项目骨架层 | `upgrader` / `TemplateSyncEngine`（自动前置+后置快照） | 按需微创同步，绝不强改存量业务代码与私有规则 | 落盘到各项目 `.agents/` 内的脚手架或钩子脚本更新 |

## 2. API 唯一出口铁律 (Facade Only)
- 桌面业务工程**只允许通过顶层 `import agy` 调用底座公开门面**（如 `agy.bus`、`agy.verify_claims`、`agy.advise_for_app`、`agy.audit_fleet_alignment`）。
- 业务代码严禁穿透导入 `agy_builder.*` 内部模块，保证母港重构内部结构时下游业务零破坏。
- 母港对 `agy.__all__` 核心公开函数与参数签名实施契约测试保护（`tests/test_agy_facade_and_fleet_audit.py`），禁止破坏性改名或删参。

## 3. 单项目独特性外挂 3 槽位标准（底座永不覆写）
1. **规则外挂（领域大脑）**：`.agents/rules/GEMINI.md` —— 只写本项目独有业务口径、红线与验收标准，不复读全局 `AGY_OS.md`。
2. **技能外挂（领域手脚）**：`.agents/skills/<项目专属名>/SKILL.md` —— 只放本项目专属技能；严禁复制 `generative-ui-expert`、`git-workflow-pro`、`security-auditor` 等旧通用技能。
3. **代码外挂（业务实现）**：项目自身源码目录 —— 通用底座能力调 `import agy`，领域核心逻辑保留在各自项目内。

## 4. 日常防漂移只读体检
```powershell
python -m agy_builder.gatekeeper fleet-audit
```
只读扫描桌面全部业务工程，输出业务代码穿透引用、旧通用技能副本、`.venv` 断链与 `STATE.md` 缺失情况（不修改任何业务项目文件）。
