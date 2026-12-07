# 🛡️ 智能分层测试影响面分析器与自适应门禁技术规约 (TTIA Spec)
> 领域：测试架构 / 质量工程 / CI-CD 门禁 | 编号：SPEC-20261008-TTIA | 状态：APPROVED

---

## 📌 1. 业务痛点与建设目标

### 1.1 核心痛点
1. **快速冒烟有盲区 (Smoke Blindspot)**：
   目前 `test_smoke.py` 仅覆盖 18 个基础语法与核心入口用例（4.4秒），执行快但无法感知特定规则或子模块的变动（例如修剪 `.agents/rules/GEMINI.md` 会触发 `test_epistemic_sourcing_gate.py` 失败，但快速冒烟无法拦截）；
2. **全量回归耗时较长 (Full Regression Overhead)**：
   全域 67 套测试文件、259 个用例在单核串行下耗时 **150 秒 (2.5分钟)**，单轮对话每次全量跑开销偏大；
3. **缺少自适应分流 (Lack of Adaptive Tiering)**：
   未能做到“改了规则跑规则测试，改了总线跑总线测试，发版归档跑全量测试”。

### 1.2 建设目标
对标 GitHub 开源标杆（`pytest-impacted`、`pytest-testmon`、`SWE-bench`）与 Google Testing 最佳实践：
- **自适应测试影响面分析 (Test Impact Analysis, TIA)**：秒级 (<100ms) 识别本次改动波及的文件与领域测试用例；
- **智能复合门禁 (Smart Composite Gate)**：`gatekeeper verify` 自动装配 `[核心基础冒烟] + [受波及专项测试]`，实现“0 盲区拦截且耗时 < 10 秒”；
- **发版交接全量兜底 (Full Pass-to-Pass Gate)**：在 `archive-session`、`handover` 或显式 `--full` 时强制全量回归；
- **并发加速就绪 (Concurrency Ready)**：自动检测并支持多核并发执行（如 `pytest-xdist`），降低全量执行耗时。

---

## 🏛️ 2. 开源演进考古与架构对标

| 开源项目 / 规范 | 核心借鉴经验 | 我们采纳的防爆装甲 |
| :--- | :--- | :--- |
| **`pytest-impacted`** (⭐30) | 基于 AST 静态导入链推导受波及测试 | 零外部重量级依赖，纯 Python 原生 AST + 规则映射极速推导 |
| **`pytest-testmon`** (⭐900+) | 动态依赖映射思想 | 避免外部 `.testmondata` 数据库在多分支下产生脏缓存，采用轻量内存化映射 |
| **`SWE-bench`** (Princeton) | 双轨门禁 (Fail-to-Pass & Pass-to-Pass) | 确保新改动生效的同时，交接前强制历史 100% 满绿验证 |
| **Google Testing Blog** | 测试尺寸分层金字塔 (Small/Medium/Large) | 将测试拆为快速冒烟层、受波及集成层、全量回归层三级漏斗 |

---

## 📐 3. 系统架构拓扑与执行流程

```mermaid
flowchart TD
    A["用户触发 gatekeeper verify [--full]"] --> B{"是否指定 --full 或处于归档流程?"}
    
    B -- 是 --> C["执行 Level 4: 全域终极回归 (259/259 用例)"]
    C --> C1{"检测到 pytest-xdist?"}
    C1 -- 是 --> C2["激活多核并发: pytest -n auto"]
    C1 -- 否 --> C3["单进程安全串行: pytest"]
    
    B -- 否 --> D["执行 Level 2+3: 自适应复合门禁"]
    D --> E["TIA 模块: 扫描 Git 工作区改动文件"]
    E --> F["映射引擎: 推导受影响测试文件列表 (Impacted Tests)"]
    F --> G["动态装配: test_smoke.py + Impacted Tests"]
    G --> H["执行 pytest 极速回归 (<10秒)"]
    
    H --> I{"全部测试通过 (Exit Code 0)?"}
    C2 --> I
    C3 --> I
    
    I -- 否 --> J["🚨 门禁熔断阻断: 打印失败追踪并提示原子回退"]
    I -- 是 --> K["🟢 输出防伪满绿徽章: 附带受影响用例清单"]
```

---

## 🛠️ 4. 实施阶段计划 (Five-Phase Implementation Plan)

- [x] **Phase 1: 开源演进考古与经验借鉴** (完成 `pytest-impacted` / `SWE-bench` / Google 规范对标)；
- [x] **Phase 2: 可行性实机存活前置验证** (scratch 脚本验证静态 TIA 算法命中率 100%)；
- [ ] **Phase 3: 技术规约工件确认与用户评审** (当前阶段：输出 Spec 文档与用户决策计划)；
- [ ] **Phase 4: 核心模块落地与集成**：
  - 新建 `agy_builder/test_impact_analyzer.py` (轻量原生 TIA 引擎)；
  - 升级 `agy_builder/gatekeeper.py` (集成 TIA 调度与 `--full` 参数支持)；
- [ ] **Phase 5: 实证先行自动化测试与全量验收**：
  - 新建 `tests/test_tiered_test_impact_analyzer.py` (覆盖率、规则映射与边界用例)；
  - 跑通新测试后执行全量 260+ 用例回归，确认 100% 满绿交付。
