"""
SPEC-34 上下文 Token 与步数兜底预算判定模块（阈值唯一事实来源）
"""

from typing import Any, Dict

YELLOW_STEP_THRESHOLD = 200  # 步数降为兜底
RED_STEP_THRESHOLD = 350
YELLOW_CONTEXT_TOKENS_K = 140.0
RED_CONTEXT_TOKENS_K = 200.0
BYTES_PER_TOKEN = 3.0  # 向后兼容保留：UTF-8 中英混排粗估常量
ASCII_BYTES_PER_TOKEN = 4.0
NON_ASCII_BYTES_PER_TOKEN = 2.2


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


def classify(total_steps: int, ctx_tokens_k: float) -> Dict[str, Any]:
    """判定会话预算水位：tokens 为主，steps 兜底；红线仅发强预警，不在执行中途腰斩正常工具。"""
    if ctx_tokens_k >= RED_CONTEXT_TOKENS_K or total_steps >= RED_STEP_THRESHOLD:
        trigger = "tokens" if ctx_tokens_k >= RED_CONTEXT_TOKENS_K else "steps"
        return {
            "status": "RED_CRITICAL",
            "should_warn": True,
            "should_block": False,
            "trigger": trigger,
        }
    if ctx_tokens_k >= YELLOW_CONTEXT_TOKENS_K or total_steps >= YELLOW_STEP_THRESHOLD:
        trigger = "tokens" if ctx_tokens_k >= YELLOW_CONTEXT_TOKENS_K else "steps"
        return {
            "status": "YELLOW_WARNING",
            "should_warn": True,
            "should_block": False,
            "trigger": trigger,
        }
    return {
        "status": "HEALTHY",
        "should_warn": False,
        "should_block": False,
        "trigger": "",
    }
