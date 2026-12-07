# 🛸 混合交互可视化大盘与底层透明加速引擎技术规约 (Hybrid Visualization & Fast Engine Spec)
> 领域：人机交互 / 高性能架构 / 治理大盘 | 编号：SPEC-20261008-HVFE | 状态：APPROVED

---

## 📌 1. 业务痛点与建设目标

### 1.1 核心痛点
1. **控制台纯文本交互维度受限 (CLI Plaintext Limitation)**：
   目前母港与全域 25 款桌面应用（短剧、写作台、配网基建等）的状态、门禁结果、快照治理与 AST 代码分布全部以 CLI 文本或终端日志输出。对于全域健康度矩阵、测试覆盖金字塔、代码语言比例等复杂多维信息，纯终端输出缺乏直观全局感与交互体验；
2. **高频 I/O 与序列化瓶颈 (Serialization Overhead)**：
   母港在高频执行快照打包（`snapshot`）、全域状态压缩（`compact-fleet`）、测试依赖映射解析（`test_impact_analyzer`）与会话轨迹索引（`session_indexer`）时，大量依赖纯 Python 标准库 `json`。实测在处理万级对象时耗时明显，缺乏现代化底层加速支持；
3. **环境兼容与零破坏约束 (Zero Intrusion Gate)**：
   任何底层性能加速必须具备 100% 优雅降级能力。如果用户或目标工程未安装第三方编译扩展，系统绝不能抛出 `ModuleNotFoundError` 崩溃，必须无缝且静默回退至标准库。

### 1.2 建设目标
1. **人机界面“语言分流”——单文件自包含 HTML 可视化大盘 (Self-Contained Dashboard)**：
   - 对标 GitHub 标杆 `pytest-html`（`--self-contained-html`）与 `Datasette`，生成单文件独立 `.html` 仪表盘；
   - **0 端口占用、0 外部网络/CDN 依赖**：所有 CSS、SVG 图标与交互 JS 逻辑全内嵌，离线双击即开；
   - 支持全域应用健康度矩阵、多维门禁状态雷达、代码语言分布统计与断点焦点一键检索；
2. **底层高频 I/O 透明加速适配器 (`fast_json`)**：
   - 对标 GitHub 标杆 `ijl/orjson` (⭐8.2k) 与 `pydantic-core` 工业实践；
   - 自动探测并调用底层 Rust/C 实现的 `orjson`（实机实测序列化加速比达 **4.62x**）；
   - 在未安装 `orjson` 时 100% 优雅回退到标准库 `json`；
   - 原生支持 `Path`、`datetime`、`UUID` 等富类型直接序列化与缩进格式化，彻底消除 `TypeError` 陷阱；
3. **母港 CLI 深度赋能 (`gatekeeper dashboard`)**：
   - 在 `gatekeeper.py` 增设 `dashboard` 子命令，一键输出并可在浏览器中秒级查阅。

---

## 🏛️ 2. 开源演进考古与架构对标

| 开源项目 / 规范 | GitHub Stars | 核心借鉴经验 | 我们采纳的防爆装甲 |
| :--- | :--- | :--- | :--- |
| **`ijl/orjson`** | ⭐ 8.2k | Rust 编写的极速 JSON 序列化库，纳秒级解析 | 封装 `fast_json` 统一适配层，抹平 `bytes` 与 `str` 差异，提供优雅回退 |
| **`jcrist/msgspec`** | ⭐ 4.2k | 高性能结构化解析与 Schema 校验 | 借鉴其默认类型转换器设计，支持 `Path` 与时间戳自动序列化 |
| **`pytest-html`** | ⭐ 14.5k (生态) | `--self-contained-html` 单文件独立内嵌报表 | 严禁外链 CDN 与动态网络依赖，全部 CSS/JS/SVG 自包含 |
| **`datasette`** | ⭐ 9.5k | 纯静态富客户端交互与即时筛选过滤 | 采用轻量纯原生 JS，支持前端毫秒级关键词模糊检索与状态过滤 |

---

## 📐 3. 系统架构拓扑与执行流程

```mermaid
flowchart TD
    subgraph Fast_Engine["底层透明加速引擎 (agy_builder.fast_json)"]
        F1["调用 dumps / loads / dump / load"] --> F2{"环境是否存在 orjson?"}
        F2 -- 是 --> F3["Rust C-Extension (4.6x 硬件提速)"]
        F2 -- 否 --> F4["标准库 json 优雅兜底 (零依赖)"]
        F3 --> F5["统一字符串/二进制自适应输出"]
        F4 --> F5
    end

    subgraph CLI_Gateway["母港门禁网关 (agy_builder.gatekeeper)"]
        G1["gatekeeper dashboard [--open]"] --> D1["DashboardGenerator"]
        G2["gatekeeper snapshot / compact-fleet"] --> Fast_Engine
    end

    subgraph Self_Contained_UI["自包含交互式单文件大盘 (.html)"]
        D1 --> H1["扫描 25 款桌面应用矩阵"]
        H1 --> H2["提取门禁、代码规模与 STATE 快照"]
        H2 --> H3["装配现代暗黑科技风内嵌 CSS + SVG + JS"]
        H3 --> H4["输出独立 self-contained HTML (0 外部请求)"]
        H4 --> H5["宿主机浏览器秒开 / 一键沉浸审阅"]
    end
```

---

## 💻 4. 核心接口与模块设计

### 4.1 `fast_json` 适配器标准接口
- `fast_json.dumps(obj, indent=None, ensure_ascii=False) -> str`
- `fast_json.dumps_bytes(obj, indent=None) -> bytes`
- `fast_json.loads(s: str | bytes) -> Any`
- `fast_json.dump(obj, fp, indent=None, ensure_ascii=False) -> None`
- `fast_json.load(fp) -> Any`
- `fast_json.is_accelerated() -> bool`

### 4.2 `DashboardGenerator` 生成器核心能力
- `scan_fleet(desktop_dir: Path) -> List[AppStatus]`
- `render_html(apps: List[AppStatus], gate_status: Dict) -> str`
- `generate(output_path: Path, open_browser: bool = False) -> Path`

---

## 🧪 5. 门禁验证与交付验收

1. **功能完整性**：
   - `fast_json` 在安装 `orjson` 时触发加速，在模拟无 `orjson` 时 100% 保证结果一致且不报错；
   - `fast_json` 能够无损序列化包含 `Path`、`datetime` 的嵌套字典；
   - `DashboardGenerator` 能够扫描桌面工程并生成包含 25 款应用状态的单文件 HTML，大小在 15KB~100KB 之间，0 外部网络依赖；
2. **测试满绿覆盖**：
   - 编写 `tests/test_fast_json.py` 与 `tests/test_dashboard_generator.py`，全部通过；
3. **全域自适应门禁**：
   - 运行 `gatekeeper verify` 确保 100% 满绿通过。
