# SPEC-38: 跨对话高保真高速同步记忆与 Hook 防崩溃垫片体系 (Cross-Session Memory Sync & Fail-Open Hook Shim)

> **版本**：1.0.0  
> **状态**：🟢 ACTIVE / APPROVED  
> **所属中枢**：项目构建器母港 / AGY-OS 底座  
> **关联规范**：SPEC-17 (Lifecycle Hooks), SPEC-34 (Token Guard), SPEC-35 (SessionStart Sync), SPEC-36 (Host Client v2.29~v2.33)

---

## 1. 背景与设计目标 (Context & Goals)

长程多窗口协作与高水位上下文换窗时，传统仅靠 `STATE.md` 摘要交接存在三类痛点：关键决策与踩坑细节流失、短指令/子代理覆盖主对话焦点、开发分支未就绪时全局 Hook 崩溃阻塞宿主执行。SPEC-38 建立**三层冷热分离跨对话记忆引擎**与 **Fail-Open 受控发布垫片链**，在 `<50ms` 内实现高保真接力与零阻塞防崩溃保护。

---

## 2. 三层冷热分离架构 (Three-Tier Storage Architecture)

| 层级 | 物理路径 | 职责与访问特性 |
| :--- | :--- | :--- |
| **热层快照 (Hot)** | `<workspace>/.agents/memory/latest_handover.json` | O(1) 读取最新交接全量摘要，供 `SessionStart` 毫秒注入 |
| **并发分槽 (Session Slot)** | `<workspace>/.agents/memory/sessions/<cid8>.json` | 按会话 ID 前 8 位隔离多窗口写入与字节游标 `byte_offset`，防止并行覆盖 |
| **冷层全量库 (Cold SQLite WAL)** | `~/.gemini/antigravity/checkpoints/session_memory.sqlite` | 依托 `IncrementalCheckpointer` 落盘检索历史跨会话上下文，支持关键词反查 |

---

## 3. 六槽位结构化交接 Schema (6-Slot Handover Schema)

`SessionMemoryManager` 维护标准 `handover` 结构：
1. `evolution_goal` & `user_prompts_tail`：主对话实质演进焦点与最近 8 条人类指令尾队列；
2. `decisions`：架构与技术决策（含 `summary`、`rationale` 及已否决备选 `rejected`）；
3. `constraints_and_pitfalls`：负向约束与历史踩坑记录（支持 `status: active / resolved`，已解决项自动退出热注入）；
4. `in_flight_anchors`：在途断点锚点（`modified_files`、`symbols`、`next_step`、`artifacts`）；
5. `verified_facts` vs `pending_or_unverified`：真伪严格隔离，任何 `verified=False` 断言自动降入待核验区；
6. `user_preferences`：显式用户偏好与长期风格约束。

---

## 4. 防污染与防毒化铁律 (Anti-Pollution & Redaction Gates)

1. **子代理物理隔离**：`AGY_SUBAGENT_ACTIVE=1` 或首次扫描无人类 `USER_INPUT` 的子代理会话，严禁在 `Stop` 钩子中覆写主会话记忆。
2. **禁止回退当前目录与污染全局配置**：`handle_stop_memory_sync` 与 `handle_session_start` 严禁在缺失 `workspacePaths` 时回退 `Path.cwd()`；显式拒绝 `~/.gemini`、`~/.gemini/config`、`~/.gemini/antigravity` 作为记忆工作区。
3. **短续聊指令保底护栏**：对剥离 UUID 前缀后的 `"继续"`、`"好的，继续执行"`、`"ok"` 等无实质目标变更指令，禁止冲刷 `evolution_goal`，空槽优先继承最近有效实质焦点。
4. **修改文件锚点净化**：`capture_stop_delta` 仅采纳写操作工具（`write_file` / `edit_file` / `write_to_file` / `replace_file_content` 等），先对 JSON 转义引号双轮解包，并强制过滤 `.agents/memory/`、`.system_generated/logs/`、`transcript.jsonl` 与 `~/.gemini/` 内部路径。
5. **密钥物理脱敏**：`redact_secrets` 在写入前自动拦截并替换为 `[REDACTED]`（覆盖 `sk-*`、JWT `eyJ*`、`Bearer` 与常见 `api_key/secret/token/password` 键值对）。

---

## 5. Fail-Open 垫片与受控发布链 (Hook Shim & Release Pipeline)

- **零依赖垫片 (`agy_builder/agy_hook_shim.py`)**：部署至 `~/.gemini/config/hooks/agy_hook_shim.py`，从 `~/.gemini/antigravity/runtime/releases/<current.txt>` 加载受控发布态模块，运行时从 `sys.path` 剥离开发工作区直连路径；捕获任何 `BaseException` 时记录至 `~/.gemini/antigravity/logs/hook_failures.log` 并返回 Fail-Open 放行（`PreToolUse` / `Stop` 输出 `{"decision": "allow"}`，`exit 0`）。
- **宿主协议对齐**：
  - `SessionStart`：Flat 结构输出 `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}`，真值分流仅基于 `project_name + focus`，避免待办噪声触发误判；
  - `Stop`：识别 `terminationReason in ("NO_TOOL_CALL", "model_stop")` 并返回 `{"decision": "allow"}`。
- **受控发布命令**：`hook-release`（门禁校验后原子发布新快照）、`hook-rollback`（秒级回退上一快照）、`hook-status`（查看当前指针与健康度）。

---

## 6. CLI / SDK 入口与验证套件

- **CLI**：`python -m agy_builder.gatekeeper memory show [--json]`、`memory sync`、`memory search <关键词>`、`hook-release`、`hook-rollback`、`hook-status`。
- **SDK**：`agy.sync_memory`、`agy.recall_memory`、`agy.search_memory`。
- **核心验证套件**：`tests/test_cross_session_memory_sync.py`、`tests/test_hook_shim_resilience.py`、`tests/test_session_start_hook.py`、`tests/test_hook_contract_shape.py`。
