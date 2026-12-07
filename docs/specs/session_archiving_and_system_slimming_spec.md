# SPEC-01: 系统去肿治理与会话回顾/归档机制技术规约 (Session Archiving & Slimming Specification)

## 📌 规约元数据
- **规约编号**：`SPEC-01`
- **生效范围**：全域桌面工程（母港《项目构建器》及所有业务 App）
- **触发场景**：会话回顾、长程换窗接力、状态看板维护
- **对标开源**：Anthropic Claude Code (`/compact`, `/resume`)、Aider 短平快原子工作流

---

## 🏛️ 核心架构

```mermaid
flowchart TD
    RawSession["进行中会话 (热数据: 原始 JSONL)"] -->|"达到 Token 警戒线"| Compact["1. 滚动窗口瘦身 (Rolling Window)"]
    Compact -->|"转移已交付里程碑"| Changelog["CHANGELOG.md (冷数据档案馆)"]
    Compact -->|"仅保留当前焦点+近3项交付"| State["STATE.md (<80行轻量工作台)"]
    RawSession -->|"任务交接完毕"| Archive["2. 会话历史指针沉淀"]
    Archive --> History["SESSION_HISTORY.md (日期|UUID|议题|能耗|门禁)"]
```

---

## 📋 核心实现标准

1. **工作台与档案馆物理分离**：
   - `STATE.md` 严格限制在 50~80 行，仅允许保留当前焦点、JIT 规约路由表、最近 3 项交付里程碑与最新门禁徽章；
   - 超过 3 项的历史已达成里程碑必须自动滚动剪切至 `CHANGELOG.md`；
2. **会话历史索引常态化**：
   - 客户端换窗时，自动运行 `gatekeeper archive-session`，在目标工程根目录的 `SESSION_HISTORY.md` 中追加一行记录；
   - 支持通过 `gatekeeper sessions` 快速反查历史会话的议题与消耗。
3. **顶层统一调用接口**：
   - `agy.compact_state(keep=3)`
   - `agy.archive_session(summary="...")`
   - `agy.sessions(limit=15)`
