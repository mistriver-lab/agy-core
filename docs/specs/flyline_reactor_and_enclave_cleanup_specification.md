# SPEC-19: 飞线整理器与飞地反应堆规约 (Flyline Reactor & Enclave Cleanup Specification)

## 📌 规约元数据
- **规约编号**：`SPEC-19`
- **生效范围**：全局飞地 `~/.gemini/antigravity/bus/` 与跨工程带电总线
- **模块承接**：`agy_builder/flyline_reactor.py`

---

## ⚡ 核心机制与架构
1. **飞线自动识别与归拢**：扫描散落的跨工程 Intent 与工件，杜绝物理交叉污染。
2. **飞地事件反应堆**：响应总线事件并派发处理，确保强类型工件与状态同步。
3. **安全自愈与清理**：自动归档已消费工件与过期心跳，保持飞地环境轻量整洁。
