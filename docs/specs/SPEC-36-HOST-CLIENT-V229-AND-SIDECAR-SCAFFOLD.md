# SPEC-36: Antigravity 宿主客户端 v2.29.0 架构演进与 Sidecar 扩展脚手架规范 (Host Client v2.29.0 & Sidecar Scaffold)

> **版本**：1.0.0  
> **状态**：🟢 ACTIVE / APPROVED  
> **所属中枢**：项目构建器母港 / AGY-OS 底座  
> **关联规范**：SPEC-17 (Lifecycle Hooks), SPEC-33 (Execution Macros), SPEC-34 (Token Guard & Budget Prober)

---

## 1. 背景与架构演进 (Context & Evolution)

随着 Google Antigravity 宿主客户端升级至 **v2.29.0**（配套 CLI `agy` v1.1.8），系统底层引入了官方标准化的 **Sidecar 扩展机制** 与官方 Node.js 后端 SDK（`sidecar_sdk`）。

Sidecar 作为常驻或按需调用的轻量级后台进程，可提供：
1. **独立本地 Web UI**：宿主客户端以 `sidecar://<sidecar-id>/` 协议在侧边栏辅助窗（`SIDECAR_UI_ENTRYPOINT_AUX_PANE`）或主视图中呈现图形界面；
2. **安全双向网关**：Sidecar 通过本地回环地址（`127.0.0.1`）绑定专属随机端口，通过安全令牌（`ANTIGRAVITY_SIDECAR_UI_TOKEN`）与 CSRF 防护，经由平台网关隔离外部网络；
3. **Agent API 进程间中继**：官方 `SidecarApp` 封装了 `sendMessage`、`startConversation` 与 `getConversationMetadata`，由二进制直接调用 `agentapi`（杜绝 Windows `.bat` shim 漏洞与命令行注入风险）。

为了确保构建器母港与全域工程规范化产出合规 Sidecar，建立本规格。

---

## 2. 宿主客户端与 SDK 探查契约 (Client Inspector Contract)

母港必须具备毫秒级无损探查宿主环境能力（耗时 < 5ms）：

- **客户端版本**：优先解析 `%LOCALAPPDATA%\Programs\antigravity\resources\app.asar` 头部 `package.json`（最权威物理版本），保底读取 `version` 文件；
- **CLI 版本**：校验 `%LOCALAPPDATA%\agy\bin\agy.exe`；
- **Sidecar SDK 状态**：
  * 根目录：`~/.gemini/config/node_modules/sidecar_sdk/`
  * 关键文件：`package.json`（`"type": "module"`）、`index.mjs`（ESM 导出 `SidecarApp`, `Response`）、`preload.js`（前端桥接脚本）。

状态指标评级：
- `🟢 READY`：SDK 目录完整且关键文件齐全，语法通过 Node.js 校验；
- `🟡 PARTIAL`：目录存在但关键脚本缺失；
- `⚪ MISSING`：未安装 Sidecar SDK。

---

## 3. Sidecar 清单契约 (sidecar.json Specification)

每个合规 Sidecar 根目录必须包含 `sidecar.json`，结构如下：

```json
{
  "$schema": "https://antigravity.google/schemas/sidecar.json",
  "name": "my-sidecar-id",
  "displayName": "可视化控制台",
  "description": "提供工程大盘实时监控与状态看板",
  "version": "1.0.0",
  "entrypoint": "node index.mjs",
  "has_web_ui": true,
  "entrypoints": [
    "SIDECAR_UI_ENTRYPOINT_AUX_PANE"
  ],
  "restartPolicy": "on-failure",
  "permissions": [
    "agent:read",
    "agent:write"
  ]
}
```

### 字段约束铁律
1. **`name`**：全局唯一 `kebab-case` 标识符，禁止大写与特殊符号；
2. **`entrypoint`**：执行命令，默认 `node index.mjs`；
3. **`restartPolicy`**：必须为 `"always"`、`"on-failure"` 或 `"never"` 之一；严禁使用 proto 枚举如 `SIDECAR_RESTART_POLICY_ALWAYS`；
4. **`entrypoints`**：若 `has_web_ui` 为 `true`，必须声明至少一个挂载点（推荐 `SIDECAR_UI_ENTRYPOINT_AUX_PANE`）；
5. **网络隔离**：Sidecar 内部服务仅允许绑定 `127.0.0.1`（严格禁止 `0.0.0.0`）。

---

## 4. 后端应用骨架契约 (index.mjs Contract)

使用官方 `sidecar_sdk` 的标准 Node.js ESM 入口实现：

```javascript
import { SidecarApp, Response } from 'sidecar_sdk';
import { readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const app = new SidecarApp();

// 1. 注册前端 HTML 视图
app.page('/', () => {
  const htmlPath = join(__dirname, 'public', 'index.html');
  if (existsSync(htmlPath)) {
    return readFileSync(htmlPath, 'utf-8');
  }
  return '<h1>Sidecar Ready</h1>';
});

// 2. 注册后端 API 路由
app.api('/api/status', () => {
  return {
    status: 'ok',
    timestamp: new Date().toISOString(),
    config: app.config
  };
}, 'GET');

// 3. 启动监听
app.run();
```

---

## 5. 母港脚手架与自动化门禁 (Scaffold & Gatekeeper)

母港在 `agy_builder/sidecar_scaffold.py` 中提供工业级脚手架与校验器：

- **脚手架生成器 (`SidecarScaffold.scaffold`)**：一键生成合规目录结构、配置清单与前端模板；
- **契约校验器 (`SidecarScaffold.validate`)**：
  * Schema 完整度与必填字段校验；
  * `restartPolicy` 合规性断言；
  * Node.js AST / 语法静态核验（`node --check`）；
  * SDK 依赖路径解析断言。
- **命令行工具集成**：
  * `python -m agy_builder.gatekeeper sidecar list`：全域已安装 Sidecar 发现；
  * `python -m agy_builder.gatekeeper sidecar validate <path>`：Sidecar 合规性硬门禁校验；
  * `python -m agy_builder.gatekeeper sidecar scaffold --name <id>`：快速脚手架生成。

---

## 6. 宿主客户端演进对齐记录 (v2.29.0 → v2.33.0)

经 `probe_host_client()` 实机探查，宿主环境已平滑升级至 **Antigravity v2.33.0**（配套 CLI `agy` `v1.1.8`，`sidecar_sdk` `v1.0.0` 状态 `🟢 READY`），既有 Sidecar 契约保持向后兼容，新增对齐的内核交互细节如下：
1. **`SessionStart` 注入协议**：保持 Flat handler 结构，返回 `{"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]}`，总注入预算上限受控在 `2400` 字符以内，兼容选模+思考等级门禁与 SPEC-38 热交接摘要。
2. **`Stop` 钩子放行协议**：Antigravity `v2.33.0` 正常回合结束触发 `terminationReason == "NO_TOOL_CALL"`，要求 Hook 标准输出纯净 JSON `{"decision": "allow"}`（且严禁附属工具把调试日志打到 `stdout`）。
3. **`transcript.jsonl` 工具参数序列化特征**：部分文件类工具参数在 `transcript.jsonl` 中可能以带转义引号的 JSON 字符串存储（如 `"\"c:\\\\...\""`），读取端须先做 JSON 解包再入账。
