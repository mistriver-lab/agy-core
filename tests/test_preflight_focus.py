"""preflight 焦点抽取回归：禁止把 '## 当前核心推进焦点' 标题行当作焦点正文。"""
from agy_builder.gatekeeper import AGYGatekeeper as _GK  # noqa: N814


def _extract(text: str) -> str:
    return _GK._extract_state_focus(text)


def test_heading_followed_by_backtick_body():
    md = (
        "# 🧭 STATE\n"
        "> 🚨 铁律：首轮输出焦点快照\n\n"
        "## 🎯 当前核心推进焦点 (Active Focus)\n"
        "`启动臃肿已闭环; 待办: 体检`\n"
    )
    assert _extract(md) == "启动臃肿已闭环; 待办: 体检"


def test_inline_label_focus():
    md = "- **当前焦点**：`修复 preflight 解析`\n"
    assert _extract(md) == "修复 preflight 解析"


def test_heading_without_body_returns_empty():
    md = "## 当前核心推进焦点\n\n---\n## 其他\n正文内容很长\n"
    assert _extract(md) == ""


def test_real_state_file_not_heading():
    from pathlib import Path

    state = Path(__file__).resolve().parents[1] / "STATE.md"
    if state.exists():
        focus = _extract(state.read_text(encoding="utf-8"))
        assert "Active Focus" not in focus
        assert focus
