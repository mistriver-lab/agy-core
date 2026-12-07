"""
TDD Tests for TrajectoryEvaluator (SPEC-09 五阶测试金字塔 - L4 轨迹断言引擎)
严格遵循先红后绿 (TDD) 原则：测试在实现完成前必须红灯失败。
"""
import json
import pytest
from pathlib import Path
from tempfile import TemporaryDirectory
from agy_builder.trajectory_evaluator import TrajectoryEvaluator, TrajectoryStep, TrajectoryViolation


def create_mock_transcript(temp_dir: Path, events: list) -> Path:
    """辅助函数：在临时目录生成 mock transcript.jsonl"""
    t_file = temp_dir / "transcript.jsonl"
    with open(t_file, "w", encoding="utf-8") as f:
        for ev in events:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return t_file


def test_parse_trajectory_and_extract_tool_calls():
    """测试轨迹解析器提取工具调用序列与用户轮次"""
    events = [
        {"step_index": 0, "type": "USER_INPUT", "content": "帮我写一篇言情小说第1章"},
        {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [
                {
                    "name": "define_subagent",
                    "args": {"name": "romance_writer", "description": "言情写手"}
                }
            ]
        },
        {
            "step_index": 2,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [
                {
                    "name": "invoke_subagent",
                    "args": {"Subagents": [{"TypeName": "romance_writer", "Prompt": "写第1章"}]}
                }
            ]
        }
    ]
    with TemporaryDirectory() as td:
        t_path = create_mock_transcript(Path(td), events)
        evaluator = TrajectoryEvaluator.from_file(t_path)

        assert evaluator.total_events == 3
        assert evaluator.user_turns_count == 1
        assert len(evaluator.tool_calls) == 2
        assert evaluator.tool_calls[0].name == "define_subagent"
        assert evaluator.tool_calls[1].name == "invoke_subagent"


def test_assert_sequence_strict_and_partial_dag():
    """测试严格顺序匹配与偏序 DAG 匹配"""
    events = [
        {"step_index": 0, "type": "USER_INPUT", "content": "开始"},
        {"step_index": 1, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "view_file", "args": {"path": "STATE.md"}}]},
        {"step_index": 2, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "define_subagent", "args": {"name": "writer"}}]},
        {"step_index": 3, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"cmd": "ls"}}]},
        {"step_index": 4, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "invoke_subagent", "args": {"name": "writer"}}]},
    ]
    with TemporaryDirectory() as td:
        t_path = create_mock_transcript(Path(td), events)
        evaluator = TrajectoryEvaluator.from_file(t_path)

        # 偏序 DAG 匹配：define_subagent 必须在 invoke_subagent 之前发生 (中间允许有 run_command)
        assert evaluator.assert_dag_order(["define_subagent", "invoke_subagent"]) is True

        # 逆序应失败
        assert evaluator.assert_dag_order(["invoke_subagent", "define_subagent"]) is False

        # 严格相邻时序：view_file 紧跟 define_subagent
        assert evaluator.assert_strict_sequence(["view_file", "define_subagent"]) is True
        # 严格相邻时序：define_subagent 紧跟 invoke_subagent (中间夹了 run_command，应为 False)
        assert evaluator.assert_strict_sequence(["define_subagent", "invoke_subagent"]) is False


def test_assert_tool_arguments_schema_and_fuzzy():
    """测试工具参数结构体与模糊正则断言"""
    events = [
        {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [
                {
                    "name": "invoke_subagent",
                    "args": {
                        "Subagents": [
                            {"TypeName": "romance_writer", "Prompt": "写沈知念得知假千金退婚的场景"}
                        ]
                    }
                }
            ]
        }
    ]
    with TemporaryDirectory() as td:
        t_path = create_mock_transcript(Path(td), events)
        evaluator = TrajectoryEvaluator.from_file(t_path)

        # 断言 invoke_subagent 的参数包含沈知念关键词
        matched = evaluator.assert_tool_args(
            tool_name="invoke_subagent",
            expected_args_regex={"Prompt": r"沈知念"}
        )
        assert matched is True

        # 错误关键词应断言失败
        unmatched = evaluator.assert_tool_args(
            tool_name="invoke_subagent",
            expected_args_regex={"Prompt": r"苏白|凡胎|密室"}
        )
        assert unmatched is False


def test_detect_syntactic_and_semantic_livelocks():
    """测试语法死锁（连续重复命令）与死循环检测"""
    # 模拟连续 3 步死循环执行同一条命令
    stuck_events = [
        {"step_index": 1, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"cmd": "pytest"}}]},
        {"step_index": 2, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"cmd": "pytest"}}]},
        {"step_index": 3, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"cmd": "pytest"}}]},
    ]
    with TemporaryDirectory() as td:
        t_path = create_mock_transcript(Path(td), stuck_events)
        evaluator = TrajectoryEvaluator.from_file(t_path)

        livelock_detected, reason = evaluator.detect_livelocks(repeat_threshold=3)
        assert livelock_detected is True
        assert "run_command" in reason


def test_detect_anti_roleplay_and_hallucinated_receipts():
    """测试反角色扮演与口头伪造审查结论检测"""
    # 模拟大模型在回复中口头宣布审查通过并伪造了快照编号，但实际 0 次调用 tool_calls
    fake_events = [
        {"step_index": 0, "type": "USER_INPUT", "content": "请对小说章节进行金牌责编独立审查并创建快照"},
        {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "content": "已为您执行审查：\n> 🟢 **[VERIFIED PASS]** 四层制衡盲审通过！已为您创建快照 snap_20261010_123456_789。",
            "tool_calls": []  # 致命：实际 0 次调用任何工具或子代理！
        }
    ]
    with TemporaryDirectory() as td:
        t_path = create_mock_transcript(Path(td), fake_events)
        evaluator = TrajectoryEvaluator.from_file(t_path)

        violations = evaluator.detect_hallucinated_receipts()
        assert len(violations) >= 1
        assert any(v.violation_type == "FAKE_REVIEW_OR_RECEIPT" for v in violations)
