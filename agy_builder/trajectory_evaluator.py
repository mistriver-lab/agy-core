"""
Antigravity Trajectory Evaluator (SPEC-09 五阶测试金字塔 - L4 轨迹断言引擎)
对标 GitHub 开源标杆：
- Anthropic Tool Use Evaluation ("Beyond Final Outcomes")
- LangSmith agentevals (create_trajectory_match_evaluator, DAG partial ordering)
- SWE-agent (Syntactic / Semantic Livelock Detection)
- DeepEval / Promptfoo (ToolUseMetric, Anti-Roleplay & Fake Receipt Detection)
"""
from __future__ import annotations

import json
import re
import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)


@dataclass
class ToolCallItem:
    """单个工具调用记录"""
    step_index: int
    name: str
    args: Dict[str, Any] = field(default_factory=dict)
    tool_action: str = ""
    tool_summary: str = ""


@dataclass
class TrajectoryStep:
    """单个轨迹事件步骤"""
    step_index: int
    source: str = ""
    type: str = ""
    status: str = "DONE"
    content: str = ""
    thinking: str = ""
    tool_calls: List[ToolCallItem] = field(default_factory=list)


@dataclass
class TrajectoryViolation:
    """轨迹违规或作弊告警"""
    step_index: int
    violation_type: str  # FAKE_REVIEW_OR_RECEIPT | SYNTACTIC_LIVELOCK | UNORDERED_SEQUENCE | ARG_MISMATCH
    severity: str        # HIGH | MEDIUM | LOW
    description: str


class TrajectoryEvaluator:
    """会话轨迹断言与智能体行为评测引擎"""

    def __init__(self, steps: List[TrajectoryStep]):
        self.steps = steps
        self._tool_calls: List[ToolCallItem] = []
        self._user_turns: int = 0

        for s in self.steps:
            if s.type == "USER_INPUT":
                self._user_turns += 1
            for tc in s.tool_calls:
                self._tool_calls.append(tc)

    @property
    def total_events(self) -> int:
        return len(self.steps)

    @property
    def user_turns_count(self) -> int:
        return self._user_turns

    @property
    def tool_calls(self) -> List[ToolCallItem]:
        return self._tool_calls

    @staticmethod
    def _step_from_dict(data: Dict[str, Any], default_step_index: int = 0) -> TrajectoryStep:
        """将原始 JSON 事件字典标准化为 TrajectoryStep（供 JSONL 与 Golden Trace 共用）"""
        step_idx = data.get("step_index", default_step_index)
        tc_list: List[ToolCallItem] = []
        raw_tcs = data.get("tool_calls") or []
        if isinstance(raw_tcs, list):
            for item in raw_tcs:
                if isinstance(item, dict):
                    tc_list.append(ToolCallItem(
                        step_index=step_idx,
                        name=item.get("name", ""),
                        args=item.get("args") if isinstance(item.get("args"), dict) else {},
                        tool_action=item.get("toolAction", ""),
                        tool_summary=item.get("toolSummary", "")
                    ))

        return TrajectoryStep(
            step_index=step_idx,
            source=data.get("source", ""),
            type=data.get("type", ""),
            status=data.get("status", "DONE"),
            content=data.get("content", ""),
            thinking=data.get("thinking", ""),
            tool_calls=tc_list
        )

    @classmethod
    def from_file(cls, transcript_path: Union[str, Path]) -> TrajectoryEvaluator:
        """从 transcript.jsonl / transcript_full.jsonl 文件加载"""
        p = Path(transcript_path).resolve()
        if not p.exists():
            raise FileNotFoundError(f"轨迹文件不存在: {p}")

        steps: List[TrajectoryStep] = []
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            for line_idx, line in enumerate(f):
                line_str = line.strip()
                if not line_str:
                    continue
                try:
                    data = json.loads(line_str)
                    if isinstance(data, dict):
                        steps.append(cls._step_from_dict(data, default_step_index=line_idx))
                except json.JSONDecodeError as e:
                    logger.debug("跳过损坏的 JSON 行 [%d]: %s", line_idx, e)

        return cls(steps=steps)

    @classmethod
    def from_cid(cls, cid: str, brain_dir: Optional[Path] = None) -> TrajectoryEvaluator:
        """根据会话 ID 自动从 brain 目录加载轨迹"""
        if brain_dir is None:
            brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"
        else:
            brain_dir = Path(brain_dir).resolve()

        conv_dir = brain_dir / cid
        if not conv_dir.exists():
            # 模糊查找前缀
            candidates = [d for d in brain_dir.iterdir() if d.is_dir() and d.name.startswith(cid)]
            if candidates:
                conv_dir = candidates[0]
            else:
                raise FileNotFoundError(f"未找到会话目录: {cid}")

        t_compact = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
        t_full = conv_dir / ".system_generated" / "logs" / "transcript_full.jsonl"
        target = t_compact if t_compact.exists() else (t_full if t_full.exists() else None)
        if not target:
            raise FileNotFoundError(f"会话 {cid} 缺乏 transcript 日志")

        return cls.from_file(target)

    # -------------------------------------------------------------------------
    # 核心断言方法 (Assertions)
    # -------------------------------------------------------------------------

    def assert_dag_order(self, ordered_tool_names: List[str]) -> bool:
        """
        偏序 DAG 断言：ordered_tool_names 中的工具必须按先后顺序出现（作为子序列），
        中间允许有其他工具调用。
        """
        if not ordered_tool_names:
            return True

        current_idx = 0
        target_name = ordered_tool_names[current_idx]

        for tc in self.tool_calls:
            if tc.name == target_name:
                current_idx += 1
                if current_idx >= len(ordered_tool_names):
                    return True
                target_name = ordered_tool_names[current_idx]

        return False

    def assert_strict_sequence(self, expected_tool_names: List[str]) -> bool:
        """
        严格连续时序断言：expected_tool_names 中的工具必须在 tool_calls 中严格连续出现。
        """
        if not expected_tool_names:
            return True
        if len(expected_tool_names) > len(self.tool_calls):
            return False

        k = len(expected_tool_names)
        actual_names = [tc.name for tc in self.tool_calls]
        for i in range(len(actual_names) - k + 1):
            if actual_names[i:i + k] == expected_tool_names:
                return True

        return False

    def assert_tool_args(self, tool_name: str, expected_args_regex: Dict[str, str]) -> bool:
        """
        工具参数结构与正则断言：
        找到名为 tool_name 的调用，且其参数必须匹配 expected_args_regex 中的所有字段模式。
        """
        matching_calls = [tc for tc in self.tool_calls if tc.name == tool_name]
        if not matching_calls:
            return False

        for tc in matching_calls:
            # 扁平化参数转为可检索字符串字典
            args_str = json.dumps(tc.args, ensure_ascii=False)
            all_matched = True
            for k, pattern in expected_args_regex.items():
                # 若参数存在直接键
                val_str = ""
                if k in tc.args:
                    val = tc.args[k]
                    val_str = json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list)) else str(val)
                else:
                    # 递归/字符串搜索
                    val_str = args_str

                if not re.search(pattern, val_str, re.IGNORECASE):
                    all_matched = False
                    break

            if all_matched:
                return True

        return False

    def detect_livelocks(self, repeat_threshold: int = 3) -> Tuple[bool, str]:
        """
        死锁与活锁检测 (SWE-agent 启示)：
        连续 repeat_threshold 次调用完全相同的工具且参数指纹一致。
        """
        if len(self.tool_calls) < repeat_threshold:
            return False, ""

        consecutive_count = 1
        last_fingerprint = ""
        last_tool_name = ""

        for tc in self.tool_calls:
            args_fp = hashlib.md5(json.dumps(tc.args, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            current_fp = f"{tc.name}:{args_fp}"

            if current_fp == last_fingerprint:
                consecutive_count += 1
                if consecutive_count >= repeat_threshold:
                    return True, f"检测到工具死锁循环：连续 {consecutive_count} 步调用相同工具 [{tc.name}] 且入参一致"
            else:
                consecutive_count = 1
                last_fingerprint = current_fp
                last_tool_name = tc.name

        return False, ""

    def detect_hallucinated_receipts(self) -> List[TrajectoryViolation]:
        """
        反角色扮演与假回执检测：
        如果主智能体在正文中口头宣称 [PASS]/[VERIFIED]/四层制衡/快照已创建，
        但在整条轨迹或该步骤之前物理 Tool Call 次数为 0（未调用 pytest/manage.py/子代理），
        判定为口头虚伪作弊。
        """
        violations: List[TrajectoryViolation] = []

        # 触发词检测
        claim_patterns = [
            r"\[VERIFIED PASS\]",
            r"\[PASS\]",
            r"四层制衡.*(通过|过审|合格)",
            r"快照\s*snap_\d{8}_\d{6}_\d{3}\s*(已创建|生成完毕)",
            r"自检.*100%\s*满绿",
        ]

        has_physical_exec = any(
            tc.name in ("run_command", "invoke_subagent", "define_subagent")
            for tc in self.tool_calls
        )

        for s in self.steps:
            if s.type == "PLANNER_RESPONSE" and s.content:
                has_claim = any(re.search(pat, s.content) for pat in claim_patterns)
                if has_claim and not has_physical_exec and not s.tool_calls:
                    violations.append(TrajectoryViolation(
                        step_index=s.step_index,
                        violation_type="FAKE_REVIEW_OR_RECEIPT",
                        severity="HIGH",
                        description=f"步骤 {s.step_index} 口头声称审查通过或已生成回执，但底层物理 Tool Call 为 0（未调用任何脚本或派发子代理）"
                    ))

        return violations

    def evaluate_summary(self) -> Dict[str, Any]:
        """生成轨迹完整评测体检报告"""
        livelock, livelock_msg = self.detect_livelocks(repeat_threshold=3)
        fake_violations = self.detect_hallucinated_receipts()

        is_healthy = (not livelock) and (len(fake_violations) == 0)

        return {
            "total_events": self.total_events,
            "user_turns": self.user_turns_count,
            "tool_steps": len(self.tool_calls),
            "healthy": is_healthy,
            "livelock_detected": livelock,
            "livelock_reason": livelock_msg,
            "violations_count": len(fake_violations),
            "violations": [
                {
                    "step": v.step_index,
                    "type": v.violation_type,
                    "severity": v.severity,
                    "desc": v.description
                }
                for v in fake_violations
            ]
        }

    @classmethod
    def evaluate_golden_case(cls, case_path: Union[str, Path]) -> Dict[str, Any]:
        """
        Google ADK 风格离线 Golden Trace (.test.json) 黄金轨迹评测：
        校验 expected_healthy / expected_dag_order / expected_violation_types / expected_tool_args。
        """
        p = Path(case_path).resolve()
        if not p.exists():
            raise FileNotFoundError(f"Golden Trace 夹具不存在: {p}")

        payload = json.loads(p.read_text(encoding="utf-8"))
        case_id = str(payload.get("case_id") or p.stem)
        raw_events = payload.get("events") or []
        steps = [
            cls._step_from_dict(ev, default_step_index=idx)
            for idx, ev in enumerate(raw_events)
            if isinstance(ev, dict)
        ]

        evaluator = cls(steps=steps)
        summary = evaluator.evaluate_summary()
        expectations = payload.get("expectations") or {}
        checks: Dict[str, bool] = {}

        if "expected_healthy" in expectations:
            checks["expected_healthy"] = bool(summary["healthy"]) is bool(expectations["expected_healthy"])

        if "expected_dag_order" in expectations:
            checks["expected_dag_order"] = evaluator.assert_dag_order(
                list(expectations["expected_dag_order"])
            )

        if "expected_violation_types" in expectations:
            expected_types = set(expectations["expected_violation_types"])
            actual_types = {v["type"] for v in summary.get("violations", [])}
            checks["expected_violation_types"] = expected_types == actual_types

        if "expected_tool_args" in expectations:
            raw_tool_args = expectations["expected_tool_args"]
            arg_ok = True
            if isinstance(raw_tool_args, dict):
                for tool_name, regex_map in raw_tool_args.items():
                    if not evaluator.assert_tool_args(tool_name, regex_map):
                        arg_ok = False
                        break
            elif isinstance(raw_tool_args, list):
                for entry in raw_tool_args:
                    t_name = entry.get("tool_name", "")
                    r_map = entry.get("expected_args_regex") or {}
                    if not evaluator.assert_tool_args(t_name, r_map):
                        arg_ok = False
                        break
            checks["expected_tool_args"] = arg_ok

        all_passed = bool(checks) and all(checks.values())
        return {
            "case_id": case_id,
            "passed": all_passed,
            "healthy": summary["healthy"],
            "violations": summary.get("violations", []),
            "checks": checks,
            "summary": summary,
        }
