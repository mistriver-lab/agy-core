# SPEC-18: 极速启动、JIT子代理与单轮断路熔断规约 (Fast Boot & Circuit Breaker Specification)

## 📌 规约元数据
- **规约编号**：`SPEC-18`
- **生效范围**：反重力客户端子代理调度与快慢双车道分流
- **模块承接**：`agy_builder/expert_engine.py`, `agy_builder/subagent_manager.py`

---

## 🚀 核心机制与架构
1. **0 成本冷启动 (Fast-Boot)**：严禁首轮无脑注册全部子代理，实行 JIT 按需动态加载。
2. **快慢双车道硬性分流**：
   - 🟢 **快车道**：<=50行微调、单轮普通工具调用<=6次；
   - 🟠 **重装车道**：必须通过 `define_subagent` / `invoke_subagent` 派发独立沙箱。
3. **连续错误熔断门禁**：对标 Cline/Roo-Code 标准，同一操作连续报错>=3次触发熔断。
