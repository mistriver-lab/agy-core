# 📚 反重力子代理运行时操作、新项目启用与旧项目调整标准规约 (SPEC-08)

> 状态：🟢 已生效 (ACTIVE) | 标识符：SPEC-08 | 维护方：项目构建器母港 (AGY-Builder)

---

## 🎯 一、规约背景与核心问题界定

在反重力体系演进中，工程已经确立了子代理的“配置静态标准”（磁盘 `.agents/subagents/*.json` 与四轴博弈元数据）。
然而在实战中暴露出关键痛点：**“子代理怎么用的运行时操作标准未定”**。
表现为：
1. **用户操作负担过重**：用户必须在提问中写满技术八股（“拉取飞地...显式调用define_subagent...通过invoke_subagent派发...”），违背了自然语言交互原则；
2. **主控智能体缺乏调度路由规范**：不知道什么时候该派发子代理、什么时候该主线程直答，经常“杀鸡用牛刀”或“单脑死撑”；
3. **异步调度反模式**：派发子代理后陷入连续 `manage_subagents` 与 `schedule` 轮询等待，空耗 90 步上下文；
4. **新项目冷启动与旧项目调整无章可循**：新项目不知道如何做到首轮 0 成本自激活，旧项目面对高武残留盲拷缺乏系统性清洗流程。

本规约旨在彻底闭环**“怎么用”、“新项目怎么启用”、“旧项目怎么调整”**的三大标准。

---

## 🔄 二、子代理“怎么用”的四大运行时操作铁律

```mermaid
flowchart TD
    UserInput["用户输入任务指令<br>(如: 写第一章 / 修复Bug)"] --> Turn1Check{"会话第1轮<br>内存中是否注册本工程子代理?"}
    Turn1Check --"否: 存在未注册角色"--> AutoDefine["【Rule 0 自动动态注册】<br>调用 define_subagent 挂载核心角色"]
    Turn1Check --"是: 已挂载"--> RouteGate
    AutoDefine --> RouteGate{"【意图复杂度分流门禁】<br>任务属于轻量事实还是重度工程工序?"}
    
    RouteGate --"L1 轻量事实/小改动"--> MainThread["主线程直接极速执行<br>(无需派发，避免空耗开销)"]
    RouteGate --"L2/L3 重度工程/审作分离"--> InvokeWorker["【物理派发】<br>调用 invoke_subagent 启动独立子代理"]
    
    InvokeWorker --> EventWait["【反焦虑事件驱动律】<br>释放主线程调用 (Stop Tools)<br>静默等待系统消息唤醒，严禁循环轮询"]
    
    EventWait --> SubWorker["子代理独立沙箱执行<br>(100% 正文/代码落盘至目标文件)"]
    SubWorker --> ReturnMsg["子代理回传最小摘要<br>(< 300 汉字，严禁回传全量大段内容)"]
    ReturnMsg --> MainDelivery["主线程读取物理文件<br>输出包含规范章节名的一键复制版或结论"]
```

### 1. 冷启动自激活铁律 (Turn 1 Zero-Friction Activation Gate)
- **底层机理**：反重力客户端原生可用列表仅提供 `self` 与 `research`，磁盘 `.agents/subagents/*.json` 不会自动注入内存；
- **智能体首轮自动执行**：
  只要新会话开启（无论用户第一句提问是什么），智能体必须在首轮思考中静默比对当前环境可用角色与磁盘 `.agents/subagents/` 配置；若本工程专属角色未挂载，**必须自主调用 `define_subagent` 动态注册**；
- **用户无感知原则 (Zero Friction)**：
  严禁要求用户手动编写 `显式调用 define_subagent` 这种技术指令！注册必须完全作为智能体内部生命周期自发完成。

### 2. 意图复杂度分流门禁 (Task Routing & Complexity Gate)
严禁“逢任务必派发”，也严禁“所有重任务主线程单脑死撑”：
- **L1 极速直答（主线程处理，禁止派发）**：
  - 事实速查、简单问答、概念解释；
  - 单一轻量文件读取、单命令查询；
  - 50 行以内的单一简单函数修改。
- **L2/L3 重度工序（必须调用 `invoke_subagent` 派发）**：
  - **长篇内容起草/重塑**：字数 $> 1,000$ 字的正文撰写 ➔ 强制派发 `creative-writer`（或对应领域写手）；
  - **跨目录海量代码检索与调研**：扫描 $> 5$ 个文件或 GitHub 调研 ➔ 强制派发 `github-and-code-researcher`；
  - **核心业务全栈编码与重构**：多文件联动开发、复杂算法实现 ➔ 强制派发 `fullstack-coder`；
  - **独立质检与安全审计**：自动化测试编写、成片 QA、金牌责编独立盲审 ➔ 强制派发 `qa-and-security-auditor` 或 `gold-gatekeeper-auditor`。

### 3. 数据强隔离与单一事实源落盘律 (Data Isolation & SSoT Delivery Gate)
- **物理落盘**：子代理生成的千字正文或大段代码，**必须直接由子代理写入目标物理文件**（如 `chapters/chapter_001.txt`、`src/...`）；
- **回传上限**：子代理向主会话回传的反馈消息**严禁超过 300 汉字**，严禁将全量千字正文或数百行代码直接回传粘贴在消息流中；
- **主线程交付**：主线程在收到子代理完成唤醒后，读取目标物理文件，以规范独立的纯文本代码块（第一行带标准章节名）交付用户一键复制。

### 4. 反焦虑事件驱动等待律 (Zero Anxious Polling Gate)
- **物理机制**：`invoke_subagent` 是 Antigravity 原生异步支持的任务，子代理运行结束或发送消息时，底层会自动投递高优先级事件唤醒主控；
- **行为红线**：主智能体派发子代理后，**严禁连续调用 `manage_subagents` 或循环 `schedule` 轮询等待**！只需释放调用结束本轮，静默等待系统唤醒，杜绝 90 步无意义上下文浪费。

---

## 🐣 三、在新项目中怎么启用？(New Project Standard)

在新项目中，依托母港脚手架实现**“出厂即武装、开箱即自愈”**：

1. **模板工程初始化 (`agy_builder/generator.py`)**：
   - 自动根据模板推导领域（文学 `creative`、电力 `power_grid`、多媒体 `media`、软件 `software`）；
   - 在 `.agents/subagents/` 写入对应的标准角色配置文件（含角色职责、模型分级 Pro/Flash、权限隔离）；
   - 在 `.agents/rules/GEMINI.md` 顶端写入出厂原生 `Rule 0: 会话冷启动与运行时子代理动态激活铁律`；
   - 生成对应的冒烟测试 `tests/test_smoke.py` 与自包含控制台 `manage.py`。
2. **零门槛用户体验**：
   - 用户打开新建工程，直接输入自然业务语言：“开始写第 1 章”或“实现用户登录接口”；
   - 智能体依据 `Rule 0` 在首轮自动执行 `define_subagent`，随后依据分流门禁直接调用 `invoke_subagent` 派发执行，对用户 100% 透明。

---

## 🛠️ 四、在旧项目中怎么调整？(Legacy Project Retrofit Standard)

对于已有的存量老工程，统一采用**“母港四阶巡航调整法” (Four-Stage Fleet Retrofit)**：

```
[旧工程调整流水线]
Step 1: 资产指纹扫描 ➔ Step 2: 母港命令一键铺装 ➔ Step 3: 历史技能包去污染清洗 ➔ Step 4: 快照归档与冒烟验证
```

### Step 1：物理资产指纹探测
- 扫描旧项目根目录，识别其真实业务属性（小说章节、CAD/DWG、视频原片、代码源码），判定业务领域类型。

### Step 2：母港一键巡航装配
- 在母港终端执行：
  ```powershell
  python -m agy_builder.gatekeeper arm-experts --target <项目名称或路径>
  ```
- **自动达成成果**：
  1. 补充 `.agents/subagents/` 核心子代理角色；
  2. 修复 `.agents/rules/GEMINI.md`，在 `## 1.` 前自动注入 `Rule 0`；
  3. 生成 `.agents/experts/catalog.json` 强类型四轴博弈元数据。

### Step 3：历史技能包去污染清洗 (Skill De-contamination)
- **重点排查**：检查 `.agents/skills/` 目录下是否存在由旧模板盲拷带来的历史残留（如在现代言情中残留高武玄幻的“苏白/密室/凡胎”、字数依然写着 2,100 字）；
- **参数对齐**：
  1. 将技能中的题材规则更新为当前项目的真实大纲与世界观；
  2. 将单章字数指标更新为当前项目设定（如 2,400~2,800 字）；
  3. 将技能中涉及的子代理名称对齐为当前工程实际注册的名称（如 `creative-writer` 与 `gold-gatekeeper-auditor`）。

### Step 4：快照归档与回归验证
- 调整完毕后，执行物理命令验证：
  ```powershell
  python manage.py verify
  ```
- 确认冒烟测试 100% 满绿后，建立版本安全快照并更新 `STATE.md`。

---

## 📊 五、全域交付基准对照表

| 维度 | 新建项目出厂基准 | 存量旧项目调整基准 |
| :--- | :--- | :--- |
| **规则要求** | 出厂自带 `GEMINI.md` 的 `Rule 0` | 运行 `gatekeeper arm-experts` 无损补齐 `Rule 0` |
| **子代理定义** | `.agents/subagents/` 包含 3~4 个领域角色 | 统一与当前工程业务资产对齐，消除盲拷混乱 |
| **私有技能包** | 无多余技能，按需创建 | 彻底清洗跨题材残留词汇（去除跨工程污染） |
| **调用体验** | 用户普通自然语言提问即可自动触发 | 彻底废除用户手动要求 `define_subagent` 的多余步骤 |
| **交付规范** | 正文独立落盘，主控输出带章节名的一键复制版 | 正文独立落盘，主控输出带章节名的一键复制版 |

---

## 🎯 六、三维前置分流漏斗判定树 (Three-Dimensional Dispatch Funnel)

为避免智能体盲目派发或在主线程自导自演，主会话在接收复杂动作时，必须通过三维物理漏斗进行微秒级判定：

```
[任务输入]
   │
   ├─► 1. 高噪爆炸半径预估 (Context Blast Radius)?
   │     - 预计产生 >2000 Tokens 过程文本 / 需扫描 >=3 个代码文件 / 遍历长报错日志
   │     - 判定: [命中] ➔ 必须派发只读子代理 (researcher / adhoc-reader)，阻断主会话污染
   │
   ├─► 2. 试错与循环工序 (Trial-and-Error Loop)?
   │     - 涉及编写脚本 ➔ 报错 ➔ 微调 ➔ 再次执行的反复调试链
   │     - 判定: [命中] ➔ 必须派发执行子代理 (coder / adhoc-engineer)，调试日志沙箱隔离
   │
   └─► 3. 产物收敛度与审作分离 (Convergence & Audit Separation)?
         - 产物为高价值独立工件 (代码文件/章节/测试断言)，或属于自写自审的对抗环节
         - 判定: [命中] ➔ 必须派发独立子代理 (coder / qa_reviewer)，首行硬输出断言
   │
   └─► [三项均不命中] ➔ 主线程轻量秒级直出 (普通问答 / 架构对齐 / 单步探查)
```

---

## ⚡ 七、即兴子代理 (Ad-hoc Ephemeral Subagent) 生命周期标准

针对未在 `.agents/subagents/` 预设模板中收录的突发、临时性重工任务，系统支持**即兴子代理**：

1. **瞬态组装 (On-demand Assembly)**：
   - 命名遵循规范：`adhoc-<intent_kebab_case>`（纯小写字母与短横线）；
   - 工具权限最小化：默认物理关闭 `enable_write_tools` 与 `enable_subagent_tools`，仅在明确写盘时开启写权限；
   - 强制算力分级：默认采用 `flash` 极速层，保障低成本与毫秒级唤起。
2. **生命周期即用即弃 (Use-and-Dispose)**：
   - 任务派发 ➔ 沙箱独立执行 ➔ 提炼简报回传 ➔ 实例自然终结，不在底座留存冗余常驻。

---

## 🛡️ 八、反重力杀手锏特权映射标准 (Antigravity Superpowers Mapping)

派发子代理时，必须充分利用反重力 2.11+ 底座原生硬件特权：

| 场景需求 | 推荐参数配置 | 物理机制与安全收益 |
| :--- | :--- | :--- |
| **高风险代码重构 / 实验性探索** | `Workspace: "branch"` | 底座底层自动克隆隔离分支，实验失败直接销毁，主工程 100% 零污染 |
| **常规协同 / 独立工件写盘** | `Workspace: "inherit"` | 继承父工作区，生成的正式文件直接落盘到目标路径 |
| **并行多流水线开发** | `Workspace: "share"` | 类似 Git Worktree，零多余物理复制，支持多 Agent 并行演进 |
| **海量扫描 / 文档检索 / 查日志** | `Model: "flash"` + `enable_write_tools: false` | 毫秒级极速响应，物理封死写文件功能，杜绝意外越权 |
| **系统架构规划 / 复杂决策分析** | `Model: "pro"` | 调动高阶深度思考模式 (Extended Thinking) 输出严谨架构 |
| **终端全栈硬核开发 / 排错自愈** | `Model: "inherit"` | Gemini 3.8 Terminal-Bench 90.8% 专长，完整终端读写与排错权限 |
| **杜绝 Fork 炸弹** | `enable_subagent_tools: false` | 物理封禁子代理递归派生子代理，杜绝无限自繁殖死锁 |

---

## 📝 九、高内聚通信与交付契约 (Communication Contracts)

1. **300 汉字简报铁律**：所有子代理生成的长篇正文或代码必须直接在目标文件落盘，回传给主会话的消息严禁超过 300 汉字，严禁将全量代码/正文粘贴回主窗口；
2. **质检首行硬断言**：QA 与审计类子代理，回传消息的首行必须严格为 `[PASS]` 或 `[FAIL]`，并标明耗时与检查项基数，严禁用模糊推诿词汇敷衍验收。

