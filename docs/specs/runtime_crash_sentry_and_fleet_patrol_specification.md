# 运行时崩溃黑匣子与全域巡航医生架构规范 (Runtime Crash Sentry & Fleet Patrol Specification)

> **版本**：v1.0.0  
> **状态**：`APPROVED & IMPLEMENTING`  
> **模块目标**：对标 Sentry (⭐39.5k)、AgentOps (⭐3.2k)、Pydantic Logfire 与 SWE-agent，在本地纯标准库环境下建立零外部依赖的全天候运行时故障截获、指纹去重聚合、全域定时体检与自动待办闭环。

---

## 一、 核心痛点与开源标杆演进

1. **痛点一：运行态“静默崩溃黑洞” (Silent Runtime Black Hole)**
   - 传统门禁只能做静态代码检查；当应用在长程运行、后台批处理或离线切片中抛出未捕获异常崩溃时，若没有人工盯着终端，错误就会沉睡在日志中。
   - **对标标杆**：Sentry `sys.excepthook` 拦截器 + Pydantic Logfire Traceback 捕获。
2. **痛点二：泛滥日志 vs. 堆栈指纹去重 (Error Fingerprinting)**
   - 同一个 bug 发生 100 次，不能生成 100 份杂乱日志，必须通过异常类型与调用栈帧 Hash 聚合成统一指纹与频次统计。
   - **对标标杆**：Sentry Issue Grouping 机制。
3. **痛点三：缺乏常态化“夜间/定期巡检医生” (Fleet Patrol Doctor)**
   - 25 款桌面应用缺乏统一的健康巡查，难以感知 SQLite 损坏、飞地死信积压（DLQ）与磁盘暴涨。
   - **对标标杆**：SWE-agent Bug-to-Issue 自动工单转化流水线。

---

## 二、 系统架构与数据拓扑

```
┌────────────────────────────────────────────────────────────────────────┐
│                        🛸 运行时故障监管与巡航总线                       │
└────────────────────────────────────────────────────────────────────────┘
       │                                                    │
       ▼                                                    ▼
┌───────────────────────────────┐        ┌───────────────────────────────┐
│ 1. 业务 App 运行中闪退/未捕获异常 │        │ 2. 定时巡航医生 (FleetPatrol) │
│    (sys.excepthook 毫秒级拦截) │        │ (gatekeeper patrol / doctor)  │
└──────────────┬────────────────┘        └──────────────┬────────────────┘
               │                                        │
               ▼                                        ▼
┌───────────────────────────────┐        ┌───────────────────────────────┐
│ 计算堆栈哈希指纹 (Fingerprint) │        │ 扫描 25 款桌面 App 物理健康度  │
│ 聚合频次 + 裁剪冗余 Traceback  │        │ • SQLite PRAGMA integrity     │
└──────────────┬────────────────┘        │ • 飞地死信 DLQ (>24h 积压)     │
               │                         │ • 快照磁盘体积与孤儿箱         │
               ▼                         └──────────────┬────────────────┘
┌───────────────────────────────┐                       │
│ 写入飞地广播目录:             │                       ▼
│ bus/telemetry/crash_<fp>.json │ ◄─────────────────────┤ 读取崩溃指纹聚合
└───────────────────────────────┘                       │
                                                        ▼
                                         ┌───────────────────────────────┐
                                         │ 3. 闭环输出与大盘联动          │
                                         ├───────────────────────────────┤
                                         │ • 自动写入各 App STATE.md 待办│
                                         │ • 交互式大盘卡片亮红/黄灯告警 │
                                         │ • 终端输出全科健康体检诊断报告│
                                         └───────────────────────────────┘
```

---

## 三、 核心模块与公共接口

### 1. `agy_builder/telemetry_sentry.py` (崩溃黑匣子)
- **`compute_fingerprint(exc_type, exc_val, tb) -> str`**：根据异常类型、报错文件名与行号生成 12 位 SHA256 指纹；
- **`install_crash_hook(app_name: str)`**：安装全局 `sys.excepthook`，未捕获异常自动落盘，并调用原始钩子输出；
- **`capture_exception(e: Exception, app_name: str, context: dict = None) -> Path`**：手动截获并记录；
- **`list_crashes(app_name: Optional[str] = None) -> List[Dict]`**：列出当前所有已记录的崩溃工件；
- **`clear_crashes(fingerprint: Optional[str] = None) -> int`**：清理已修复的崩溃记录。

### 2. `agy_builder/fleet_patrol.py` (全域巡航医生)
- **`patrol(fleet_dir: Optional[Path] = None, auto_register_todo: bool = False) -> Dict[str, Any]`**：
  - 巡检全部应用健康度，返回包含 `summary`, `apps_status`, `issues`, `dead_letters` 的健康大报表；
  - 若 `auto_register_todo=True`，自动将未解决的重大崩溃写入各工程 `STATE.md` 的待办任务中；
- **`check_sqlite_integrity(db_path: Path) -> bool`**：真机执行 `PRAGMA integrity_check`；
- **`scan_dead_letters(bus_dir: Path, max_age_hours: int = 24) -> List[Dict]`**：扫描未消费超时工件。

### 3. 命令行与 API
- `python -m agy_builder.gatekeeper patrol [--auto-todo] [--json]`
- `python -m agy_builder.gatekeeper crashes [--app <名>] [--clear <fp>]`
- `import agy; agy.patrol()`；`agy.enable_crash_sentry()`
