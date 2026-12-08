"""
DEPRECATED (kept for SPEC-16 legacy tests)
SPEC-16: 全域防偷懒与强制子代理分流拦截器 (Global Pre-flight Dispatch Gatekeeper)
对标 Anthropic、LangGraph、SWE-agent 及 Cline 架构实践:
在底层 Hook 拦截层以确定性代码物理阻断大模型在主线程偷懒手搓脚本与抢跑行为。
"""
import os
import sys
import json
import re
from typing import Dict, Any, Optional

# 物理危险指令黑名单 (继承基础安全守卫)
DANGEROUS_PATTERNS = [
    "rm -rf /", "rm -rf *", "drop database", "drop table", "format c:",
    ":(){ :|:& };:", r"del /f /s /q c:\\", "git push --force origin main"
]

class DispatchDecision:
    ALLOW = "allow"
    DENY = "deny"


def is_subagent_environment() -> bool:
    """检查当前是否处于独立子代理沙箱环境中"""
    return os.environ.get("AGY_SUBAGENT_ACTIVE", "").strip() in ("1", "true", "TRUE")


def format_rejection_reason(category: str, detail: str, recommended_subagent: str) -> str:
    """生成符合反重力规约的标准化硬阻断说明"""
    return (
        f"🛑 【三维漏斗门禁硬阻断】检测到主线程试图执行高噪/自演工序: [{category}]！\n"
        f"详情: {detail}\n"
        f"物理阻断原因: 依据 SPEC-14/16 铁律，严禁在主线程自导自演手搓脚本或直接执行外部大检索，"
        f"防止主会话遭遇 O(N^2) 上下文污染与注意力涣散！\n"
        f"👉 强制整改路径: 必须调用 invoke_subagent 将本任务派发给专业子代理 [{recommended_subagent}] 独立沙箱执行！"
    )


def is_github_broad_retrieval(cmd: str) -> bool:
    """识别是否为 GitHub 宽泛克隆与抓取命令"""
    cmd_strip = cmd.strip()
    cmd_lower = cmd_strip.lower()
    
    # 匹配 git clone 外部仓库
    if "git clone" in cmd_lower:
        return True
    if "gh repo clone" in cmd_lower:
        return True
    
    return False


def is_complex_inline_script(cmd: str) -> bool:
    """识别是否为主线程手搓的长内联调试脚本"""
    cmd_strip = cmd.strip()
    
    # 检查 python -c
    if "python -c" in cmd_strip or "python3 -c" in cmd_strip:
        # 极简命令放行 (如单行版本探测或极简输出)
        if len(cmd_strip) < 80:
            # 即使较短，若包含复杂循环或多文件遍历也需警惕
            if "for " not in cmd_strip and "import os" not in cmd_strip:
                return False
        
        # 长度超过 120 字符且包含复合逻辑标识，判定为主线程手搓复杂脚本
        if len(cmd_strip) >= 120:
            complex_signals = [";", "for ", "import ", "open(", "listdir", "requests", "json.loads"]
            if any(sig in cmd_strip for sig in complex_signals):
                return True
                
    return False


def evaluate_tool_call(payload: Dict[str, Any]) -> Dict[str, str]:
    """
    核心评估逻辑:
    输入反重力 PreToolUse Hook 的 JSON payload，输出 allow 或 deny
    """
    tool_call = payload.get("toolCall", {})
    name = tool_call.get("name", "")
    args = tool_call.get("args", {})
    cmd = args.get("CommandLine", "")
    cmd_lower = cmd.lower()

    # 1. 物理危险指令硬拦截 (不可逾越)
    for pattern in DANGEROUS_PATTERNS:
        if pattern.lower() in cmd_lower:
            return {
                "decision": DispatchDecision.DENY,
                "reason": f"🛑 [安全拦截] 检测到破坏性危险指令: '{pattern}'，已由安全护栏强制阻止执行！"
            }

    # 2. 如果已在子代理独立沙箱内，拥有完整执行豁免权
    if is_subagent_environment():
        return {"decision": DispatchDecision.ALLOW}

    # 3. 主线程高危/自演特征探针 (针对 run_command)
    if name == "run_command" and cmd:
        # 特征一: GitHub 宽泛外部克隆与检索
        if is_github_broad_retrieval(cmd):
            reason = format_rejection_reason(
                category="GitHub 外部宽泛调研/克隆",
                detail=f"指令包含宽泛代码获取: '{cmd[:80]}...'",
                recommended_subagent="github-and-code-researcher"
            )
            return {"decision": DispatchDecision.DENY, "reason": reason}

        # 特征二: 主线程长篇内联手搓脚本自导自演
        if is_complex_inline_script(cmd):
            reason = format_rejection_reason(
                category="主线程自导自演手搓脚本",
                detail=f"检测到内联长脚本运行 (长度 {len(cmd)} 字符): '{cmd[:80]}...'",
                recommended_subagent="fullstack-coder"
            )
            return {"decision": DispatchDecision.DENY, "reason": reason}

    # 4. 常规探查与安全命令 100% 精准放行
    return {"decision": DispatchDecision.ALLOW}


def main():
    """CLI / Hook stdin 驱动入口"""
    try:
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stdin, 'reconfigure'):
            sys.stdin.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, OSError, ValueError) as reconf_err:
        sys.stderr.write(f"[DispatchInterceptor] stdio reconfigure failed: {reconf_err}\n")

    try:
        input_data = sys.stdin.readline()
        if not input_data or not input_data.strip():
            sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")
            sys.stdout.flush()
            return
        payload = json.loads(input_data)
    except Exception as e:
        sys.stderr.write(f"Failed to parse hook payload: {e}\n")
        sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")
        sys.stdout.flush()
        return

    decision = evaluate_tool_call(payload)
    sys.stdout.write(json.dumps(decision) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
