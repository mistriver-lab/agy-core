"""
SPEC-34 上下文 Token 与步数兜底预算判定模块（阈值唯一事实来源）
"""

from typing import Any, Dict

YELLOW_STEP_THRESHOLD = 200  # 默认基线(1M/常规问答)步数兜底黄线
RED_STEP_THRESHOLD = 300
YELLOW_CONTEXT_TOKENS_K = 150.0
RED_CONTEXT_TOKENS_K = 220.0
BYTES_PER_TOKEN = 3.0  # 向后兼容保留：UTF-8 中英混排粗估常量
ASCII_BYTES_PER_TOKEN = 4.0
NON_ASCII_BYTES_PER_TOKEN = 2.2

# 自动识别重度编码长程任务的运行时信号门槛
HEAVY_CODING_MIN_WRITES = 3
HEAVY_CODING_MIN_TOOL_CALLS = 15

# 估算口径(已为宿主 System Prompt + Tool Schemas 预留 ~22k 安全垫)四档定标矩阵
BUDGET_PROFILES: Dict[tuple, Dict[str, Any]] = {
    ("200k", "heavy_coding"): {
        "yellow_tokens_k": 100.0,
        "red_tokens_k": 140.0,
        "yellow_steps": 120,
        "red_steps": 180,
    },
    ("200k", "general_qa"): {
        "yellow_tokens_k": 120.0,
        "red_tokens_k": 160.0,
        "yellow_steps": 150,
        "red_steps": 220,
    },
    ("1m", "heavy_coding"): {
        "yellow_tokens_k": 120.0,
        "red_tokens_k": 170.0,
        "yellow_steps": 150,
        "red_steps": 220,
    },
    ("1m", "general_qa"): {
        "yellow_tokens_k": YELLOW_CONTEXT_TOKENS_K,
        "red_tokens_k": RED_CONTEXT_TOKENS_K,
        "yellow_steps": YELLOW_STEP_THRESHOLD,
        "red_steps": RED_STEP_THRESHOLD,
    },
}

_MODEL_200K_MARKERS = ("200k", "claude", "sonnet", "opus", "haiku", "gpt-4", "o1", "o3", "o4")
_MODEL_1M_MARKERS = ("1m", "gemini")


def estimate_context_tokens_k(num_bytes: int) -> float:
    """按 transcript 字节数粗估上下文 Token（单位：k Tokens）。"""
    if num_bytes <= 0:
        return 0.0
    return round(num_bytes / BYTES_PER_TOKEN / 1000.0, 1)


def estimate_text_tokens_k(text: str) -> float:
    """按分语种字节密度估算活跃文本 Token（ASCII ÷4.0，非 ASCII ÷2.2，单位：k Tokens）。"""
    if not text:
        return 0.0
    char_len = len(text)
    byte_len = len(text.encode("utf-8", errors="ignore"))
    non_ascii_bytes = min(float(byte_len), max(0.0, 1.5 * (byte_len - char_len)))
    ascii_bytes = max(0.0, float(byte_len) - non_ascii_bytes)
    tokens = (ascii_bytes / ASCII_BYTES_PER_TOKEN) + (non_ascii_bytes / NON_ASCII_BYTES_PER_TOKEN)
    return round(tokens / 1000.0, 1)


def infer_model_window_tier(model_name: str = "") -> str:
    """按活跃模型名推断上下文窗口族系："200k" 或 "1m"（未知默认回退 "1m" 基线）。"""
    m = str(model_name or "").strip().lower()
    if not m:
        return "1m"
    if "200k" in m:
        return "200k"
    if any(k in m for k in _MODEL_1M_MARKERS):
        return "1m"
    if any(k in m for k in _MODEL_200K_MARKERS):
        return "200k"
    return "1m"


def infer_workload_mode(write_tool_calls: int = 0, total_tool_calls: int = 0) -> str:
    """按活跃段工具密度推断任务画像：重度编码长程(heavy_coding) vs 常规问答/轻改码(general_qa)。"""
    if int(write_tool_calls or 0) >= HEAVY_CODING_MIN_WRITES or int(total_tool_calls or 0) >= HEAVY_CODING_MIN_TOOL_CALLS:
        return "heavy_coding"
    return "general_qa"


def resolve_budget_profile(
    model_name: str = "",
    write_tool_calls: int = 0,
    total_tool_calls: int = 0,
) -> Dict[str, Any]:
    """返回当前会话生效的水位档位与对应黄/红线阈值。"""
    window_tier = infer_model_window_tier(model_name)
    workload_mode = infer_workload_mode(write_tool_calls, total_tool_calls)
    prof = BUDGET_PROFILES[(window_tier, workload_mode)]
    return {
        "window_tier": window_tier,
        "workload_mode": workload_mode,
        "yellow_tokens_k": float(prof["yellow_tokens_k"]),
        "red_tokens_k": float(prof["red_tokens_k"]),
        "yellow_steps": int(prof["yellow_steps"]),
        "red_steps": int(prof["red_steps"]),
    }


def classify(
    total_steps: int,
    ctx_tokens_k: float,
    model_name: str = "",
    write_tool_calls: int = 0,
    total_tool_calls: int = 0,
) -> Dict[str, Any]:
    """判定会话预算水位：tokens 为主，steps 兜底；红线仅发强预警，不在执行中途腰斩正常工具。"""
    profile = resolve_budget_profile(model_name, write_tool_calls, total_tool_calls)
    y_tok = profile["yellow_tokens_k"]
    r_tok = profile["red_tokens_k"]
    y_step = profile["yellow_steps"]
    r_step = profile["red_steps"]

    if ctx_tokens_k >= r_tok or total_steps >= r_step:
        trigger = "tokens" if ctx_tokens_k >= r_tok else "steps"
        return {
            "status": "RED_CRITICAL",
            "should_warn": True,
            "should_block": False,
            "trigger": trigger,
            **profile,
        }
    if ctx_tokens_k >= y_tok or total_steps >= y_step:
        trigger = "tokens" if ctx_tokens_k >= y_tok else "steps"
        return {
            "status": "YELLOW_WARNING",
            "should_warn": True,
            "should_block": False,
            "trigger": trigger,
            **profile,
        }
    return {
        "status": "HEALTHY",
        "should_warn": False,
        "should_block": False,
        "trigger": "",
        **profile,
    }
