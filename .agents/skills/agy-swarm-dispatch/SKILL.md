---
name: agy-swarm-dispatch
description: AGY-OS 原生 Swarm 蜂群协作调度技能。仅当任务明确包含 >= 3 个彼此解耦且都需要写代码/修改产出的独立模块时启用，引导协调者加载 swarm_pane 并以 workspace="share" 派发 worker 与 @verifier 独立验货。
---

# AGY-OS 原生 Swarm 蜂群协作调度规范

> 本技能依据 Antigravity 官方 `swarm` 工具契约建立，用于在满足结构必要性门槛时合法拉起原生 Open Swarm 蜂窝看板与多 Agent 并行写协同。

## 1. 准入门槛（先判必要性，绝不滥用）
必须同时满足以下条件才可启动原生 Swarm：
1. 任务可干净拆分为 **>= 3 个彼此解耦的模块/子系统/文件包**；
2. 各个子模块都**需要独立编写或修改代码/文件**（纯只读搜索、审计汇总禁止开 Swarm，请改用 `run_workflow` 或并发 `read_file`）；
3. 单文件微调、顺序强耦合改动或普通问答**严禁启动 Swarm**，直接退出本技能并走单线或原生 `Plan -> Execute`。

## 2. 标准执行流
1. **先读看板技能**：协调者先读取内置技能 `swarm_pane`（位于 Antigravity builtin skills），规划好清晰的目标与工作分组；
2. **命名看板**：调用 `swarm(action="title", title="<简短中文任务标题>")`；
3. **隔离派发写手**：按解耦模块拆分，为每个写手传入 `workspace="share"`（基于 Git worktree 秒级隔离工作区，防止并发写冲突）和明确的完成标准 `brief`；
4. **独立验收官**：同时或随后派发 `@verifier`（保持 `workspace="inherit"` 或在合并后验收），负责跑真实测试与核对边界；
5. **收拢与清理**：各 worker 完成后，将改动合并回主工作区并跑绿全量/影响面测试，最后统一 `kill` 已完成的 worker。
