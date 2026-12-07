---
trigger: always_on
---
# 项目构建器 - 反重力子代理集群调度总则

本工程赋能子代理 (Subagents) 调度体系，执行按需挂载与自适应能力档位分级。

## 0. JIT 懒加载与事件驱动唤醒
- **按需懒加载**：派发前再 `define_subagent`；环境巡检优先 `python -m agy_builder.gatekeeper preflight`。
- **反轮询交付**：调 `invoke_subagent` 后等待事件唤醒，禁轮询（详见全局 AGY_OS §8）。

## 1. 母港唯一修改权与发布门禁
- 本工程唯一允许修改全局底座与系统契约，变更须全量测试 100% 满绿后方可发布；跨工程禁写见 AGY_OS §2。

## 2. 双阶段闭环与 X 轴按需拓扑
- **默认直通**：常规多步编码走 `Plan -> exit_plan_mode -> Execute`，不额外拉起复杂编排。
- **X 轴按需派发**：大扇出审计用 `run_workflow`（`.agents/workflows/`）；>=3 解耦写模块先出计划再经 `agy-swarm-dispatch` 调原生 `swarm(workspace="share")` 或 `invoke_subagent(Workspace="share")`。

## 3. 自适应能力档位分级与阶梯升舱机制
- **反卡顿约束**：调用 `invoke_subagent` **严禁省略 Model 参数**（防默认继承重模型卡顿），除高难核心外显式指定：
  - 轻量检索/巡检：`Model="flash"`；常规编码/单测：`Model="pro"`（默认 `Workspace="inherit"`）；
  - 多模块重构推荐 `Workspace="share"`；底层并发状态机、核心算法、高风险重写（`Workspace="branch"`）或文本重铸才用 `Model="inherit"`；
  - 轻量/常规首次未过门禁时，重试自动升舱为 `Model="inherit"`。

## 4. 通用底座总则继承
- 跨工程禁写、真机门禁、认知诚实与事实溯源铁律、反迎合、真值分治及高水位熔断等，严格遵循全局 AGY_OS 规约。

## 5. 改动后分级落地判别原则（防失效与防僵化）
- **三问判别**：功能增改/修 Bug 后，仅当“跨窗易复发、有客观判别标准、不拦代价大”三者兼备时才上升为全局 Hook/门禁，否则留在局部。
- **四级梯度**：80% 改动走①局部 `pytest` 单测与②`Stop`/`SessionStart` 自动兜底（Auto-fix）；新功能入口走③默认静默+按需提示（`Default-Off`）；仅物理灾难底线走④`PreToolUse deny` 并留豁免，严禁硬卡正常编排。

## 6. Gemini 网页端外脑接球约定（Default-Off）
- 当用户说 **“接外脑球”** 或 **“收外脑方案”** 时，自动调用 `AGYBus().poll_intents(app_name=当前工程名, unconsumed_only=True)`（含 `"*"` 广播）读取 `sender_app == "gemini_web_advisor"` 的最新 Intent，向用户简述方案摘要后按需落盘实施并跑门禁测试。
