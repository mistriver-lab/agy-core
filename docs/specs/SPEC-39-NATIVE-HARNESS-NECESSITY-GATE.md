# SPEC-39: Antigravity 原生 Harness 必要性判别引擎、四档规则门禁与动态工作流代码化规范

> **版本**：1.0.0  
> **状态**：🟢 ACTIVE / APPROVED  
> **所属中枢**：项目构建器母港 / AGY-OS 底座  
> **关联规范**：SPEC-17 (Lifecycle Hooks), SPEC-32 (Quota Guard), SPEC-34 (Token Guard), SPEC-35 (SessionStart), SPEC-36 (Sidecar)

---

## 1. 研究背景与三期视频深度汇总（事实溯源）

对博主 **AI超元域 (`@AIsuperdomain`)** 三期 Antigravity 深度实测视频与官方一手文档（`antigravity.google/docs/*.md`、`google-labs-code/stitch-skills`）交叉核验后，提炼出 AGY-OS 底座尚未自然语言代码化融合的五大原语能力：

| 来源视频 | 核心实测玩法 | Antigravity 官方底层原语 | AGY-OS 原状缺口 |
| :--- | :--- | :--- | :--- |
| **视频 1 (`oz6sPkw6owI`, 2026-11-25)** | Orchestrator 双模型接力 + `/btw` 侧窗查进度；`/swarm` 蜂群多 Agent + `Open Swarm` 蜂窝看板；`/run-workflow` 并行审计并保存复用脚本 | 原生 Plan→Execute；`/btw` 只读分叉；`swarm` 工具 + `swarm_pane` 看板；`run_workflow` Python 异步编排（`phase`/`parallel`/`pipeline`/`agent`/`call_tool`/`trajectory`） | `subagent_manager` 仅封装 `invoke_subagent`，原生 `swarm` 与 `run_workflow` 引用率为 0；无预置可复用动态工作流脚本库 |
| **视频 2 (`mXH0yF5bZtw`, 2026-11-27)** | Rules 分层与按需触发；`/plan`；`/grill-me` 逐题拷打澄清（7问定需求）；`/boost` 深度排错；`/teamwork` 团队协作；`/goal` 持续推进 | 官方 Rules 4 档触发（`always_on`、`model_decision`、`glob`、`manual`），24KB/单文件上限；`/plan /grill-me`；`/boost`、`/teamwork`、`/goal` | `models.py` 仅定义 2 种 trigger，`bloat_guard.py` 缺失 `glob` 的 `globs` 校验与非法 trigger 拦截；缺少自然语言需求拷打与斜杠路由提示 |
| **视频 3 (`YJNs1FGckpc`, 2026-11-29)** | Google Stitch + 16 官方 Skills + `DESIGN.md` 契约消除前端 AI 味 + Remotion 60FPS 产品宣传片 | `google-labs-code/stitch-skills`（`stitch-design` 6 技能、`stitch-build` 5 技能、`stitch-utilities` 5 技能）+ Stitch MCP + `DESIGN.md` | 全局无 `stitch` 按需选装 MCP 注册，前端/Sidecar 缺少 `glob` 触发的 `DESIGN.md` 视觉契约 |

---

## 2. 核心设计哲学：Y 轴选模型 × X 轴判拓扑（绝不僵化）

1. **正交解耦**：
   - **Y 轴（模型与思考等级）**：决定单点推理算力深度（Hydrogen / Neon / Carbon × Low~Extra）。
   - **X 轴（Harness 执行拓扑）**：决定作业组织形态（单线直做 / `glob` 规则挂载 / `ask_question` 需求拷打 / `run_workflow` 扇出 / 原生 `swarm` 并行写 / `DESIGN.md` 视觉契约 / 客户端斜杠推荐）。
2. **默认不触发（Default-Off）**：90% 日常问答、单点微调、小范围代码修改返回 `action="none"`（Hook 返回 `{}`），零噪音、零 Prompt Cache 击穿。
3. **零编排硬阻断（Anti-Rigidity）**：**严禁**新增任何针对 `run_workflow`、`swarm`、`ask_question` 的 `PreToolUse deny` 硬拦截；`PreToolUse` 仅守 8 条物理安全/防爆底线。Hook 仅提供轻量非强制参考或 `metadata.user_markdown` 界面建议条。

---

## 3. 两级必要性判别漏斗 (`agy_builder/harness_router.py`)

### Stage 1: Negative-First Fast Exit（一票否决放行）
- `invocationNum > 1` 或处于子代理环境 ➔ 强制返回 `{}`（毫秒级短路，保护 Prompt Cache）。
- 空输入、纯问答科普（如“什么是 Swarm？”“解释 Dynamic Workflows 原理”）、明确单点/单文件微调（如“审计 `file_lock.py` 这 50 行”“把按钮改浅一点”“修拼写错误”“加一个可选字段”）➔ `action="none"`。
- 纯只读查询（即使含“并行查下这三个文件位置”）➔ `action="none"`（禁止重型 Swarm）。

### Stage 2: Structural Necessity Threshold（结构必要性门槛）
1. **客户端专属斜杠精准推荐 (`slash_hint`)**：连撞未解并发死锁/竞态 ➔ `/boost`；跨多天数十文件大迁移 ➔ `/teamwork`；要求全部修绿别中途停 ➔ `/goal`；长任务中途插问进度/位置 ➔ `/btw`（仅推荐，不代敲）。
2. **需求拷打 (`grill`)**：新建系统/改架构 + 明确要求先对齐/拷打/澄清细节 ➔ 推荐 `ask_question`（附可选 `/plan /grill-me`）。
3. **原生蜂群 (`swarm`)**：≥ 3 个解耦模块枚举或明确“开蜂群/多模块并行开发/重构” + 含写入/开发/重构意图 ➔ 引导 `agy-swarm-dispatch` 技能 + `swarm_pane` + `workspace="share"` + `@verifier`。
4. **动态工作流 (`workflow`)**：≥ 4 个批量对象扇出或“全仓/所有工程/批量/逐个” + 审计/扫描/巡检/汇总 ➔ 推荐 `run_workflow` 及工作流模板（`.agents/workflows/fleet_drift_audit.py` / `parallel_code_audit.py`）。
5. **视觉设计契约 (`design_spec`)**：从 0 视觉设计体系/多页重设计/去 AI 味/Remotion 宣传片（非单点样式微调）➔ 提示 `DESIGN.md` 与 `stitch` 选装栈。

---

## 4. 四档 Rules 代码化门禁 (`models.py` & `bloat_guard.py`)

- 合法 `trigger` 严格枚举为：`always_on`、`model_decision`、`glob`、`manual`（驼峰 `alwaysOn`/`modelDecision` 等非法值直接判 FAIL，防止 Antigravity 宿主静默丢弃）。
- `trigger: glob` 必须声明非空 `globs`（或 `glob`）字段。
- 单规则文件体积严格 `<= 24,000` bytes；仅 `always_on` 规则计入 `always_on_bytes`（<= 8KB）常驻预算。
