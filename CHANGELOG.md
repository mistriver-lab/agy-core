# 📜 项目历史里程碑档案馆 (CHANGELOG.md)

## 🚀 v0.6.0 (2026-12-23)
- **三层解耦架构实战样板间与双扩展点示例 (`examples/minimal_plugin/`, `examples/thin_app/`)**：新增 Layer 3 极薄壳业务工程样板 `examples/thin_app/`（25 行 `manage.py` 委托 + `.agents/hook_policy.json` + `.agents/rules/bloat_budget.json`），并在 `examples/minimal_plugin/` 同时提供 `agy_core.plugins`（CLI 插件）与 `agy_core.templates`（模板插件，`TemplatePluginProtocol`）双可运行示例。
- **修复 `hook_policy.json` 键名失配与新增三层契约回归测试 (`tests/test_three_tier_examples.py`)**：对齐 `examples/thin_app/.agents/hook_policy.json` 至内核真实消费的 `z_axis` / `session_start` 键名，新增回归测试强制验证 Layer 2 插件契约、Layer 3 策略生效与 `docs/specs/README.md` 零死链。
- **通用 SPEC-41 SemVer 升版与 Tag 自动发版模板 (`agy_builder/templates/`)**：新增零三方依赖的 `bump_version_template.py` 与 `release_on_tag_workflow.yml` 通用模板及回归单测，支持 Python / Node / iOS 工程一键按 Conventional Commits 升版发版。
- **双语门面与规约索引全面升级 (`README.md`, `README_CN.md`, `docs/specs/README.md`)**：拆分纯英文 `README.md` 与纯中文 `README_CN.md`，首页正文显性展示“全自动后台守护 + 独立 CLI 工具箱”双模式、六大核心能力及三层架构 30 秒联动命令；重写 `docs/specs/README.md` 补全 SPEC-27 / SPEC-35~39 并清零 404 死链。

## 🚀 v0.5.0 (2026-12-23)
- **Beads 式在途任务接力与 SQLite FTS5 冷库检索 (`session_memory.py`)**：新增跨会话在途任务自动接力、SQLite FTS5 冷库反查（`gatekeeper memory search`）及跨会话 Hook 增强。
- **确定性本地存档门禁 (`gatekeeper checkpoint`)**：新增“先跑通测试再仅提交指定文件”的确定性本地提交门禁，物理拦截敏感文件与未过测代码、绝不自动 `push`。
- **Hook 治理与 Z-Axis 软哨兵 (`global_hook_engine.py`, `bloat_guard.py`)**：支持项目级 `.agents/hook_policy.json` 覆写、SessionStart 外脑租约恢复指针、Z-AXIS HINT/GATE 软哨兵、12KB 全局+项目 `always_on` 联合防膨胀预算，以及 Stop/早退分支英文标题自动校准。
- **Y 轴选模校准与路由增强 (`model_orchestrator.py`, `model_calibration_gate.py`)**：落地 Web-Brain P0/P1 选模校准修复、多 Bug/截图口语升档 L3、Helium/Hydrogen 识别与目录对齐。
- **CLI 修复与静默异常清零 (`commands/domain.py`, `bloat_guard.py`, `global_hook_engine.py`)**：修复 `audit-spec` 缺少 `SpecAuditor` 导入导致的 `NameError` 并补充回归测试；清零全部 AST 静默异常吞噬违规。

## 🚀 v0.4.0 (2026-12-15)
- **子项目极薄壳运行时委托 (`runtime_manage.py`) 与模板漂移守卫**：新增 `runtime_manage.run_project_manager()` 支持子项目极薄壳 `manage.py` 动态委托至底座单一真理源；`embedded_manager.py` 新增 `sync_blank_template()` 与 `audit_project_drift()`，并由 `test_template_drift_guard.py` 强制守护空白模板零漂移。
- **底座写权硬隔离 (`global_hook_engine.py`)**：`PreToolUse` 新增四象限写隔离校验（`is_protected_substrate_path` / `is_mothership_workspace`），业务子工程会话禁止直接修改 `agy-core`、`AGY-OS`、`项目构建器` 及 `~/.gemini/config` 底座路径。
- **一键发布流水线 (`gatekeeper ship`)**：新增 `ship` 子命令串联 `audit-code` → `verify --mode quick --fast` → `hook-release` 三阶段 Fail-Fast 发布（支持 `--dry-run`）。
- **舰队模板漂移统一巡检 (`fleet-audit`)**：将 `template_drift` 与 `summary.template_drift_apps` 统一纳入 `audit_fleet_alignment()` 与 CLI `fleet-audit` 输出，并新增 `sync-blank-template` CLI 命令。
- **反虚伪静态门禁增强 (`anti_hypocrisy.py`)**：补强 AST 异常吞噬检测覆盖与回归单测，全量 665 项单测零违规满绿。

## 🚀 v0.3.0 (2026-12-10)
- **依赖反转与标准插件契约 (`entry_points`)**：移除公版 `generator.py` / `upgrader.py` 中的私有模板硬编码，统一通过 `agy_core.plugins` 与 `agy_core.templates` 标准契约动态加载。
- **四档上下文预算矩阵与 Hook 并发锁**：`context_budget.py` 落地 `200k`/`1m` × `heavy_coding`/`general_qa` 动态黄红线；`global_hook_engine.py` 新增跨进程文件锁合并去重（`_merge_and_save_budget_warn_state`）、缓存超时冷重启与长窗切模预警。
- **三档记忆路由与决策 TTL 淘汰**：`session_memory.py` 支持 `tail_only` / `structured_hot` / `deep_cold_recall` 自动分流与决策版本 TTL 淘汰（`pinned=True` 永久豁免）。
- **双槽位外脑分流与自身防护**：新增首轮/中途外脑分流提醒；`fleet_patrol.py` / `upgrader.py` 默认排除 `agy-core` 自身；`snapshot_manager.py` 动态解析运行态 `.pth` 路径。

## 📦 历史已达成里程碑归档

- [x] 0.2.0 P2-3 Dependency Inversion: Standalone `agy-core` substrate + external `entry_points` plugin injection
- [x] 0.1.0 Initial Open-Source Core Release: 5-stage fail-open lifecycle hook shim and global circuit breaker
- [x] Cross-platform file lock, atomic FS, and unified `SubstratePaths`
- [x] Snapshot & instant rollback engine
- [x] AST anti-hypocrisy linter, portability leak scanner, and `ForkScout`
