# SPEC-37: Gemini 多账号配额哨兵与故障转移调度规范 (Gemini Multi-Account Quota Sentinel & Failover Dispatcher)

> **版本**：1.0.0  
> **状态**：❄️ 冻结｜2026-11-12 用户决定不再实施，现有代码仅保留不演进 (原: 🟢 ACTIVE / APPROVED)  
> **所属中枢**：项目构建器母港 / AGY-OS 底座  
> **关联规范**：SPEC-32 (Gemini 4×3.8 Quota Guard), SPEC-34 (Token Guard & Budget Prober), SPEC-36 (Sidecar Extensions)

---

## 1. 背景与业务痛点 (Context & Problem)

在长程研发流水线、多子代理并发调度及大批量文档处理场景下，单账号的 Gemini 配额（RPM / Daily Token Quotas）容易遭遇以下瓶颈：
1. **单点 429 熔断阻塞流水线**：单账号遇到限流（Rate Limit）时，整个长任务被迫中断挂起；
2. **额度水位缺乏全局透明度**：各账号剩余额度、各模型（Gemini 3.8 Flash / Pro）消耗比例分散，缺乏统一大盘透视；
3. **缺乏自动故障转移机制**：额度耗尽或告警时，依赖人工换号，缺乏无损平滑故障转移（Failover）决策。

为保障反重力集群高可用性，建立本规格并提供工程化落地的多账号额度哨兵。

---

## 2. 账号凭证与额度契约 (Account Data Schema)

多账号配额配置统一保存在本地受信任目录（默认：`~/.gemini/antigravity/quota_accounts.json`），数据遵循严格 JSON 契约：

```json
[
  {
    "id": "acc_primary",
    "label": "本地默认授权 (Primary)",
    "status": "active",
    "quota_percent": 85,
    "model_quotas": {
      "gemini-3.8-flash": 90,
      "gemini-3.8-pro": 80
    },
    "rpm_limit": 60,
    "rpm_used": 12
  },
  {
    "id": "acc_backup",
    "label": "高并发备用载荷 (Backup)",
    "status": "standby",
    "quota_percent": 100,
    "model_quotas": {
      "gemini-3.8-flash": 100,
      "gemini-3.8-pro": 100
    },
    "rpm_limit": 60,
    "rpm_used": 0
  }
]
```

### 字段说明：
- `id`：账号唯一标识符（如 `acc_01`、`acc_primary`）；
- `label`：易读展示名称；
- `status`：账号当前状态，枚举为：
  * `active`：当前正在使用的主选账号；
  * `standby`：待命中的备选账号；
  * `rate_limited`：被 429 拦截或限流中的账号；
  * `exhausted`：配额已耗尽账号；
- `quota_percent`：总配额健康百分比（0 - 100）；
- `model_quotas`：细分模型额度比例；
- `rpm_limit` / `rpm_used`：每分钟请求数上限与当前占用。

---

## 3. 哨兵状态机与调度决策算法 (Sentinel State Machine)

`QuotaSentinel` 聚合多账号状态并生成全域实时决策：

1. **主选账号探查**：
   - 优先选择标记为 `active` 且配额充足的账号；
   - 若无显式 `active`，按配额健康度自动选举第一顺位。
2. **故障转移触发条件 (Failover Triggers)**：
   - 当前主选账号状态变为 `rate_limited` 或 `exhausted`；
   - 当前主选账号 `quota_percent <= 5`（临界耗尽线）。
3. **备选账号调度策略**：
   - 从 `standby` 池中按 `quota_percent` 降序筛选剩余配额最高的账号推荐为 `suggestedNextId`；
   - 状态评级输出：
     * `ACTIVE`：主账号配额充足（> 20%），决策为 `NORMAL`；
     * `LOW_QUOTA_WARNING`：主账号配额告警（<= 20%），提醒关注；
     * `FAILOVER_WARNING`：触发故障转移，决策为 `FAILOVER_RECOMMENDED`。

---

## 4. 门禁 CLI 交互规约 (Gatekeeper Quota Subcommands)

`gatekeeper.py` 全面接入 `quota` 体系，支持以下子命令：

```bash
# 1. 初始化默认多账号配置模板
python -m agy_builder.gatekeeper quota init [--config <path>] [--json]

# 2. 列出所有配置账号状态与模型额度明细
python -m agy_builder.gatekeeper quota list [--config <path>] [--json]

# 3. 探查多账号聚合水位与故障转移建议
python -m agy_builder.gatekeeper quota probe [--config <path>] [--json]
```

---

## 5. 验证与门禁测试 (Verification & Gates)

1. **红灯前置测试套件**：`tests/test_quota_sentinel.py`
   - `test_01_import_and_schema_validation`：模块结构与契约验证；
   - `test_02_load_accounts_and_overview`：账号加载与大盘聚合计算；
   - `test_03_failover_recommendation_when_rate_limited`：429 限流故障转移算法；
   - `test_04_gatekeeper_cli_commands`：`quota list` 与 `quota probe` CLI 调用闭环；
   - `test_05_quota_init_and_json_output`：`quota init` 与 `--json` 输出结构闭环。
2. **测试结果**：5/5 passed in 2.41s。
