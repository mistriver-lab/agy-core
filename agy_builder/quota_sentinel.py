"""
Antigravity Gemini Multi-Account Quota Sentinel & Dispatcher (SPEC-37)
支撑多账号配额探查、额度水位预警与 429/低额度故障转移自动调度。
"""
import os
import json
import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(os.path.expanduser(r"~/.gemini/antigravity/quota_accounts.json"))


@dataclass
class QuotaAccount:
    """账号凭证与额度契约"""
    id: str
    label: str
    status: str = "standby"  # active, standby, rate_limited, exhausted
    quota_percent: int = 100
    model_quotas: Dict[str, int] = field(default_factory=lambda: {
        "gemini-3.8-flash": 100,
        "gemini-3.8-pro": 100
    })
    rpm_limit: int = 60
    rpm_used: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class QuotaSentinel:
    """多账号额度哨兵与调度器"""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        self.accounts: List[QuotaAccount] = []
        self.load_accounts()

    def load_accounts(self) -> List[QuotaAccount]:
        """读取本地多账号配置，缺失时返回空或保底"""
        if not self.config_path.exists():
            self.accounts = []
            return self.accounts

        try:
            raw_text = self.config_path.read_text(encoding="utf-8")
            data = json.loads(raw_text)
            accounts = []
            for item in data:
                acc = QuotaAccount(
                    id=item.get("id", "acc_unknown"),
                    label=item.get("label", "未命名账号"),
                    status=item.get("status", "standby"),
                    quota_percent=int(item.get("quota_percent", 100)),
                    model_quotas=item.get("model_quotas", {"gemini-3.8-flash": 100, "gemini-3.8-pro": 100}),
                    rpm_limit=int(item.get("rpm_limit", 60)),
                    rpm_used=int(item.get("rpm_used", 0))
                )
                accounts.append(acc)
            self.accounts = accounts
        except Exception as e:
            logger.warning("解析配额配置文件异常: %s", e)
            self.accounts = []

        return self.accounts

    def save_accounts(self) -> None:
        """保存账户列表至本地"""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        data = [acc.to_dict() for acc in self.accounts]
        self.config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def mark_account_status(self, account_id: str, new_status: str, remaining_quota: Optional[int] = None) -> bool:
        """更新指定账户状态与剩余额度"""
        target = None
        for acc in self.accounts:
            if acc.id == account_id:
                target = acc
                break

        if not target:
            return False

        target.status = new_status
        if remaining_quota is not None:
            target.quota_percent = max(0, min(100, remaining_quota))
            for k in target.model_quotas:
                target.model_quotas[k] = target.quota_percent

        self.save_accounts()
        return True

    def get_overview(self) -> Dict[str, Any]:
        """聚合多账号额度大盘，计算故障转移推荐"""
        self.load_accounts()

        if not self.accounts:
            return {
                "status": "EMPTY",
                "poolSize": 0,
                "activeAccountId": None,
                "accounts": [],
                "recommendation": "NO_ACCOUNTS_CONFIGURED",
                "suggestedNextId": None
            }

        # 查找当前 active 账户
        active_acc = None
        standby_pool: List[QuotaAccount] = []

        for acc in self.accounts:
            if acc.status == "active":
                active_acc = acc
            elif acc.status == "standby" and acc.quota_percent > 10:
                standby_pool.append(acc)

        # 若无显式 active，取第一个非耗尽账户
        if not active_acc and self.accounts:
            active_acc = self.accounts[0]

        # 判定故障转移 (Failover)
        failover_recommended = False
        suggested_next = None

        if active_acc:
            # 见底或被限流
            if active_acc.status in {"rate_limited", "exhausted"} or active_acc.quota_percent <= 5:
                failover_recommended = True
                # 按可用配额从高到低排序备选池
                standby_pool.sort(key=lambda a: a.quota_percent, reverse=True)
                if standby_pool:
                    suggested_next = standby_pool[0].id

        status = "ACTIVE"
        if failover_recommended:
            status = "FAILOVER_WARNING"
        elif active_acc and active_acc.quota_percent <= 20:
            status = "LOW_QUOTA_WARNING"

        return {
            "status": status,
            "poolSize": len(self.accounts),
            "activeAccountId": active_acc.id if active_acc else None,
            "activeAccountLabel": active_acc.label if active_acc else None,
            "accounts": [acc.to_dict() for acc in self.accounts],
            "recommendation": "FAILOVER_RECOMMENDED" if failover_recommended else "NORMAL",
            "suggestedNextId": suggested_next
        }

    @classmethod
    def init_default_pool(cls, target_path: Optional[Path] = None) -> Path:
        """初始化默认多账号凭证池骨架模板"""
        p = target_path or DEFAULT_CONFIG_PATH
        if p.exists():
            return p

        p.parent.mkdir(parents=True, exist_ok=True)
        default_data = [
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
        p.write_text(json.dumps(default_data, ensure_ascii=False, indent=2), encoding="utf-8")
        return p
