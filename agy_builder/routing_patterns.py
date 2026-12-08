"""AGY-OS 选模与微创改写共享正则真理源 (Pure Stdlib)."""
from __future__ import annotations

import re

MICRO_EDIT_RE = re.compile(
    r"(?:这\s*\d+\s*行|改浅|改深|调一下颜色|拼写错误|错别字|加一个可选字段|加个字段|单行|注释|微调)",
    re.IGNORECASE,
)

MICRO_L1_OVERRIDE_RE = re.compile(
    r"(?:错别字|改几个字|改两个字|改一下日期|改抬头|改人名|改金额|纯转格式|压图|拼写错误|查\s*ci|下载\s*ipa|改版本号|更新\s*state\.md|看下?日志|看状态|跑下?测试)",
    re.IGNORECASE,
)
