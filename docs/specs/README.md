# 📚 AGY Core 架构规约与技术方案索引 (docs/specs/)

> **JIT 按需加载准则**：本目录下的技术规范为二级按需查阅资产（Just-In-Time Specs），日常开发按模块按需查阅即可，无需在对话开局全量加载。

---

## 🗂️ 现存公共规约索引清单

| 规约标识 | 规范文件 | 核心职责 |
| :--- | :--- | :--- |
| **Core Spec** | [ENGINEERING_SPECIFICATION.md](../ENGINEERING_SPECIFICATION.md) | 全生命周期工程规范、AST 反虚伪防线与质量门禁 |
| **SPEC-01** | [session_archiving_and_system_slimming_spec.md](session_archiving_and_system_slimming_spec.md) | 会话滚动归档、`CHANGELOG` 分离与状态文件瘦身 |
| **SPEC-02** | [jit_specs_router_specification.md](jit_specs_router_specification.md) | 三段式 `STATE.md`、JIT 路由表与全域巡航 |
| **SPEC-04** | [tiered_test_impact_analysis_specification.md](tiered_test_impact_analysis_specification.md) | AST 依赖拓扑、测试分层与变更影响面精准验证 |
| **SPEC-05** | [hybrid_visualization_and_fast_engine_specification.md](hybrid_visualization_and_fast_engine_specification.md) | 自包含单文件 HTML 仪表盘与透明加速降级引擎 |
| **SPEC-08** | [subagent_runtime_operation_standard.md](subagent_runtime_operation_standard.md) | 子代理运行时操作规范、复杂度分流与事件驱动 |
| **SPEC-09** | [tiered_agent_testing_and_trajectory_evaluation_specification.md](tiered_agent_testing_and_trajectory_evaluation_specification.md) | 智能体五阶测试金字塔 (L1-L5) 与轨迹断言评测 |
| **SPEC-11** | [project_dissection_and_provenance_standard.md](project_dissection_and_provenance_standard.md) | 开源标杆项目沙箱解剖与 AST 资产提取 |
| **SPEC-12** | [project_provenance_ledger_specification.md](project_provenance_ledger_specification.md) | 工程演进溯源账本、ADR 决策记录与自愈履历 |
| **SPEC-27** | [SPEC-27-TEMPLATE-SYNC-ENGINE.md](SPEC-27-TEMPLATE-SYNC-ENGINE.md) | 跨工程模板同步引擎与漂移检测治理 |
| **SPEC-35** | [SPEC-35-GOOGLE-DRIVE-MULTI-DEVICE-SYNC.md](SPEC-35-GOOGLE-DRIVE-MULTI-DEVICE-SYNC.md) | 多端同步与会话冷热资产安全隔离规范 |
| **SPEC-36** | [SPEC-36-HOST-CLIENT-V229-AND-SIDECAR-SCAFFOLD.md](SPEC-36-HOST-CLIENT-V229-AND-SIDECAR-SCAFFOLD.md) | 宿主客户端适配与无侵入 Sidecar 脚手架规范 |
| **SPEC-37** | [SPEC-37-GEMINI-MULTI-ACCOUNT-QUOTA-SENTINEL.md](SPEC-37-GEMINI-MULTI-ACCOUNT-QUOTA-SENTINEL.md) | 多账号额度哨兵与模型路由保护机制 |
| **SPEC-38** | [SPEC-38-CROSS-SESSION-MEMORY-SYNC-AND-HOOK-SHIM.md](SPEC-38-CROSS-SESSION-MEMORY-SYNC-AND-HOOK-SHIM.md) | 三层冷热分离跨对话记忆引擎与 Fail-Open 发布垫片链 |
| **SPEC-39** | [SPEC-39-NATIVE-HARNESS-NECESSITY-GATE.md](SPEC-39-NATIVE-HARNESS-NECESSITY-GATE.md) | 原生 Harness 必要性判别与 Y/X/Z 轴正交路由 |
| **Runtime** | [fast_boot_and_circuit_breaker_specification.md](fast_boot_and_circuit_breaker_specification.md) | 快速启动与高水位上下文熔断规范 |
| **Hooks** | [global_lifecycle_hooks_armor_specification.md](global_lifecycle_hooks_armor_specification.md) | 5 阶段全局生命周期钩子装甲与隔离发布规范 |
| **Facade** | [project_extension_and_facade_contract.md](project_extension_and_facade_contract.md) | 三层扩展契约、`entry_points` 插件与极薄壳门面约定 |
| **Enclave** | [flyline_reactor_and_enclave_cleanup_specification.md](flyline_reactor_and_enclave_cleanup_specification.md) | 跨工程飞地总线 (`AGY-Bus`) 反应堆与清理规范 |
| **Patrol** | [runtime_crash_sentry_and_fleet_patrol_specification.md](runtime_crash_sentry_and_fleet_patrol_specification.md) | 运行时崩溃哨兵与多工程舰队只读巡检规范 |
| **Docs** | [office_document_mutation_and_triple_check_specification.md](office_document_mutation_and_triple_check_specification.md) | 办公与工程文档微创修改与三检门禁规范 |
