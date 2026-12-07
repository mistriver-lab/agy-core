"""
Antigravity 2.0 Epistemic Verifier & Sourcing Attribution Gate (事实溯源与认知断言校验器)
用毫秒级确定性 Python 规则引擎物理防御大模型“伪权威断言、口嗨字数八股、未标来源”等假专家幻觉。
"""

import re
import os
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

class EpistemicVerifier:
    """认知诚实与事实断言硬门禁校验器"""

    # 伪权威与虚假确定性高危词库 (严禁空对空使用)
    PSEUDO_AUTHORITY_PATTERNS = [
        (r"千真万确", "使用'千真万确'伪权威修辞，严禁把泛化印象包装为客观绝对真理"),
        (r"绝对规律", "使用'绝对规律'伪确定性断言，网文与架构规律具有边界，禁止绝对化"),
        (r"毫无疑问是这样", "使用'毫无疑问是这样'绝对性论断"),
        (r"精确到了每一千字", "使用'精确到了每一千字'伪精确口嗨断言"),
        (r"稳爆|必火|读者一定爱", "违规使用'稳爆/必火/读者一定爱'等无实证市场绝对断言"),
        (r"百分之百(?:成立|正确|有效)", "使用'百分之百'绝对化断言")
    ]

    # 量化分段与八股模板特征 (如 0~300字, 300~800字)
    QUANTITATIVE_RANGE_PATTERN = re.compile(
        r"(?:\d+\s*(?:~|-|至)\s*\d+\s*字|前\s*\d+\s*字|第\s*\d+\s*章模板|八股(?:模板|骨架)|黄金前三章标准)"
    )

    # 元分析/方法论语境标识
    META_METHODOLOGY_KEYWORDS = [
        "模板", "八股", "黄金三章", "套路", "多巴胺", "字数", "节奏卡点", "小说结构", "架构"
    ]

    # 四维溯源标签
    DIM_SOURCE = re.compile(r"(?:来源出处|来源：|出处：|证据来源|证据分层|A\s*[级｜|]|B\s*[级｜|]|可复核样本|官方公开)")
    DIM_PATH = re.compile(r"(?:获取路径|检索路径|本地工程文件|外部搜索|读取本地|适用平台|适用范围)")
    DIM_METHOD = re.compile(r"(?:分析方法|推导逻辑|切片对照|统计对比|反事实检验|控制点|手打控制点)")
    DIM_TIER = re.compile(r"(?:证据级别|证据层级|证据层|置信度|[ABC]\s*[级｜|])")

    # C 级推断免责与警示标签
    C_TIER_DISCLAIMER_PATTERN = re.compile(
        r"(?:【⚠️\s*C级推断·未经实证】|【未核验经验\s*/\s*待实证推断】|未经实证|C级推断|待实证推断|未核验经验)"
    )

    def __init__(self):
        pass

    def _is_dialogue_or_fiction(self, text: str, match_start: int, match_end: int) -> bool:
        """判断匹配内容是否处于正文对话引号内或纯文学叙事中 (防止误伤文学创作)"""
        # 简单检查前后是否存在中文引号
        prefix = text[:match_start]
        suffix = text[match_end:]
        open_quotes = prefix.count("“") - prefix.count("”")
        if open_quotes > 0 and suffix.count("”") > 0:
            # 处于引号内，进一步检查文本是否缺乏方法论元词
            has_meta = any(kw in text for kw in self.META_METHODOLOGY_KEYWORDS)
            if not has_meta:
                return True
        return False

    def verify_text(self, text: str, filename: str = "<text>") -> Dict[str, Any]:
        """
        验证文本内容是否遵守认知诚实与事实溯源铁律
        返回:
            {
                "passed": bool,
                "confidence_tier": "A" | "B" | "C" | "UNSPECIFIED",
                "violations": List[Dict[str, Any]],
                "advice": str
            }
        """
        violations = []
        text_clean = text.strip()
        if not text_clean:
            return {"passed": True, "confidence_tier": "UNSPECIFIED", "violations": [], "advice": ""}

        has_c_disclaimer = bool(self.C_TIER_DISCLAIMER_PATTERN.search(text_clean))
        has_source = bool(self.DIM_SOURCE.search(text_clean))
        has_path = bool(self.DIM_PATH.search(text_clean))
        has_method = bool(self.DIM_METHOD.search(text_clean))
        has_tier = bool(self.DIM_TIER.search(text_clean))

        # 若文档明确包含结构化证据来源分层章节，认定为合规事实分层文档
        has_structured_evidence = bool(
            re.search(r"证据(?:来源)?分层", text_clean) or
            ("A｜官方公开" in text_clean and "B｜可观察样本" in text_clean) or
            ("A级" in text_clean and "B级" in text_clean)
        )

        four_dim_complete = (has_source and has_path and has_method and has_tier) or has_structured_evidence

        # 确定证据等级判定
        confidence_tier = "UNSPECIFIED"
        if four_dim_complete:
            if any(k in text_clean for k in ["A级", "A 级", "A｜"]):
                confidence_tier = "A"
            elif any(k in text_clean for k in ["B级", "B 级", "B｜"]):
                confidence_tier = "B"
            else:
                confidence_tier = "C"
        elif has_c_disclaimer:
            confidence_tier = "C"

        # 1. 扫描伪确定性与虚假权威
        for pat, msg in self.PSEUDO_AUTHORITY_PATTERNS:
            for m in re.finditer(pat, text_clean):
                if self._is_dialogue_or_fiction(text_clean, m.start(), m.end()):
                    continue
                # 如果正文明确打了 C 级免责并且没有说“千真万确”，可放行普通讨论
                line_no = text_clean[:m.start()].count("\n") + 1
                violations.append({
                    "type": "PSEUDO_AUTHORITY",
                    "matched": m.group(),
                    "line_number": line_no,
                    "message": msg,
                    "severity": "CRITICAL"
                })

        # 2. 扫描量化分段与八股模板 (必须有来源或 C 级警示)
        has_quant_range = bool(self.QUANTITATIVE_RANGE_PATTERN.search(text_clean))
        has_meta_topic = any(kw in text_clean for kw in self.META_METHODOLOGY_KEYWORDS)

        if has_quant_range and has_meta_topic:
            # 如果没有四维溯源，也没有 C 级免责标识 -> 严重违规！
            if not four_dim_complete and not has_c_disclaimer:
                violations.append({
                    "type": "UNGROUNDED_QUANTITATIVE_TEMPLATE",
                    "matched": "量化分段卡点模板",
                    "line_number": 1,
                    "message": "输出具体八股模板或细分字数卡点时，未交代来源出处(A/B)且未显式打上【⚠️ C级推断·未经实证】警示标识！",
                    "severity": "HIGH"
                })

        passed = len(violations) == 0
        advice = ""
        if not passed:
            advice = "治理建议: 1) 拔除'千真万确/绝对规律'等伪权威字眼; 2) 若涉及创作模板或量化卡点，须补全四维溯源(来源/路径/方法/分级)，或显式在前缀打上【⚠️ C级推断·未经实证】。"

        return {
            "passed": passed,
            "confidence_tier": confidence_tier,
            "violations": violations,
            "filename": filename,
            "advice": advice
        }

    def verify_file(self, filepath: Union[str, Path]) -> Dict[str, Any]:
        """验证文件或 Markdown 工件"""
        p = Path(filepath).resolve()
        if not p.exists():
            return {
                "passed": False,
                "confidence_tier": "UNSPECIFIED",
                "violations": [{"type": "FILE_NOT_FOUND", "message": f"文件不存在: {p}", "severity": "HIGH"}],
                "filename": str(p),
                "advice": "请确认目标文件路径正确"
            }
        content = p.read_text(encoding="utf-8", errors="replace")
        return self.verify_text(content, filename=str(p))
