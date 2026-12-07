# SPEC-40: 个性化与专业化双速选模校准引擎及严重失配即停门禁

> **版本**：1.0.0  
> **状态**：🟢 ACTIVE / APPROVED  
> **所属中枢**：项目构建器母港 / AGY-OS 底座  
> **关联规范**：SPEC-17 (Lifecycle Hooks), SPEC-32 (Quota Guard), SPEC-39 (Harness Necessity Gate)

---

## 1. 三源证据校准体系（拒绝无源主观推荐）

| 证据级别 | 标识 | 来源路径与作用 |
| :--- | :--- | :--- |
| **A 级官方权威** | `A_official` | `https://antigravity.google/docs/models.md`：对齐 `Gemini 4 Hydrogen`（含 `Low/Medium/High/Extra` 四档）、`Gemini 4 Neon`（默认主力，512K 上下文，`Low/Medium/High/Extra`）、`Gemini 4 Carbon`（旗舰深度推理）、`Claude Sonnet 5.5 (thinking)`、`Claude Opus 5.5 (thinking)` 与 `Orchestrator`（Pro/Ultra 可自由组合 Planner + Executor）。 |
| **B 级专业共识** | `B_pro_feedback` | 专业开发者及官方推荐升/降档实践：先从 `Neon High` / `Hydrogen` 起步，能降档即降 `Medium/Low` 省额；连撞 2 轮或高危安全/并发根因再升 `Extra` 或 `Carbon`。 |
| **A 级个人实盘画像** | `A_personal_empirical` | 桌面 21 工程 6 大高频任务域实盘规律：`ipa开发`（iOS 打包签名排错）、`手打写作台`/`NovelCraftAI`/`红楼`（网文高熵创作与去 AI 重铸）、`minigame-merge-lab`/`miniprogram-booking-lab`（小游戏/小程序开发）、`办公文档工坊`/`安全教育卡`（单页表单微创）、`四个标书`/`配网基建智能核验系统`（百页标书交叉反证与安规裁决）、`汉化`/`视频搬运台`（多语本地化与短剧整理）。 |

---

## 2. 严重失配即停门禁与秩级映射 (`agy_builder/model_calibration_gate.py`)

### 模型秩级 (Rank 1~4 + `is_orchestrator`)
- **Rank 1**：`Hydrogen (Low)`、`Flash Lite`
- **Rank 2**：`Hydrogen (Medium/High)`、`Neon (Low)`、`Flash`
- **Rank 3**：`Neon (Medium/High/Extra)`、`Hydrogen (Extra)`、`Claude Sonnet 5.5`、`Pro`
- **Rank 4**：`Carbon (Medium/High)`、`Claude Opus 5.5`、`Orchestrator`（`is_orchestrator=True`）
- **`auto` / 空串**：`is_known=False`（`current_model_unknown=True`），**绝不误杀停机**，降级为 `advisory`。

### 停机阈值（默认 `mode="severe_only"`）
- **`stop_upgrade`（`should_stop=True`）**：`recommended_rank - current_rank >= 2`（例如 `Hydrogen Low` 跑 L3/L4 标书审计或并发死锁）➔ 在 `PreInvocation` 返回 `terminationBehavior="terminate"`，0 工具直接止损提醒切模。
- **`stop_downgrade`（`should_stop=True`）**：`current_rank - recommended_rank >= 2`，或 L1/L2/IMG 单页表单误开 `Orchestrator`（实测易膨胀至 150+ 步）➔ 直接停下建议降档省额。
- **`advisory`（不中断）**：仅差 1 档（如 L2 单文件脚本开 `Neon Medium`），在 `severe_only` 模式下仅输出 1 行界面提示（`metadata.user_markdown`，0 模型 Token）；`mode="strict"` 下差 1 档亦触发停机切换。
- **`proceed`**：当前模型与推荐档位一致，静默放行（`{}`）。

---

## 3. 双速极快判别（热路径 < 5ms + 未知新任务快速调研入库）

1. **热路径（< 5ms，零外部请求/零 LLM 调用）**：
   - 先查 `.agents/knowledge/model_calibration_registry.json` 个人域与已校准词条（尊重显式单点微调防工程名误拉高）；
   - 未命中账本词条时走 `ModelOrchestrator().advise_task_tier()` 混合特征+语义原型判别。
2. **冷路径标记与飞轮入库**：
   - 对校准库未覆盖且置信度 `< 0.72` 的全新专业领域任务，1ms 给出结构保守兜底档并标记 `needs_fast_research=True` + 精准 `fast_research_query`；
   - 调研核实后调用 `ModelSwitchGate.record_calibration_entry(...)`（或 CLI `gatekeeper model-calibrate-add`）强制校验 `source_level` 与非空 `evidence` 后原子写入账本，下次直接 `< 5ms` 命中热路径。
