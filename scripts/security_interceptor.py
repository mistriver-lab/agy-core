# AGY_HOOK_STDIO_SAFE_V2
import sys
import json
import os


def _safe_err(msg):
    try:
        sys.stderr.write(str(msg) + "\n")
        sys.stderr.flush()
    except BaseException:  # intentional: fail-open Hook 不可因 stderr 句柄异常崩溃
        pass


try:
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stdin, 'reconfigure'):
        sys.stdin.reconfigure(encoding='utf-8', errors='replace')
except Exception as e:
    _safe_err(f"Encoding init notice: {e}")

# 尝试优先导入体系化的 agy_builder 拦截器；若作为单文件独立部署在子 App 则启用自包含降级引擎
try:
    from agy_builder.global_hook_engine import handle_pre_tool_use as evaluate_tool_call
except ImportError:
    # 自包含免依赖降级实现 (供全域独立业务 App 即插即用)
    DANGEROUS_PATTERNS = [
        "rm -rf /", "rm -rf *", "drop database", "drop table", "format c:",
        ":(){ :|:& };:", r"del /f /s /q c:\\", "git push --force origin main"
    ]

    def evaluate_tool_call(payload):
        tool_call = payload.get("toolCall", {})
        name = tool_call.get("name", "")
        args = tool_call.get("args", {})
        cmd = args.get("CommandLine", "")
        cmd_lower = cmd.lower()

        # 危险指令拦截
        for pattern in DANGEROUS_PATTERNS:
            if pattern.lower() in cmd_lower:
                return {
                    "decision": "deny",
                    "reason": f"🛑 [安全拦截] 检测到破坏性危险指令: '{pattern}'，已由安全护栏强制阻止执行！"
                }

        # 沙箱豁免
        if os.environ.get("AGY_SUBAGENT_ACTIVE", "").strip() in ("1", "true"):
            return {"decision": "allow"}

        # 主线程高危/自演特征拦截
        if name == "run_command" and cmd:
            if "git clone" in cmd_lower or "gh repo clone" in cmd_lower:
                return {
                    "decision": "deny",
                    "reason": "🛑 【三维漏斗门禁硬阻断】检测到主线程试图执行 GitHub 宽泛克隆与抓取！\n"
                              "依据 SPEC-14/16 铁律，严禁在主线程直接拉取外部海量代码！\n"
                              "👉 强制整改路径: 必须调用 invoke_subagent 派发给 [github-and-code-researcher] 独立沙箱执行！"
                }
            if ("python -c" in cmd or "python3 -c" in cmd) and len(cmd.strip()) >= 800:
                if any(k in cmd for k in [";", "for ", "import ", "open(", "listdir"]):
                    return {
                        "decision": "deny",
                        "reason": "🛑 【三维漏斗门禁硬阻断】检测到主线程试图手搓长篇内联调试脚本自导自演！\n"
                                  "依据 SPEC-14/16 铁律，严禁在主线程反复试错污染上下文！\n"
                                  "👉 强制整改路径: 必须调用 invoke_subagent 派发给 [fullstack-coder] 独立沙箱执行！"
                    }

        return {"decision": "allow"}

def safe_print(data):
    try:
        sys.stdout.write(json.dumps(data) + "\n")
        sys.stdout.flush()
    except BaseException as e:
        _safe_err(f"Safe print error: {e}")

def main():
    try:
        input_data = sys.stdin.readline()
        if not input_data or not input_data.strip():
            safe_print({"decision": "allow"})
            return
        payload = json.loads(input_data)
    except Exception as e:
        _safe_err(f"Failed to parse interceptor payload: {e}")
        safe_print({"decision": "allow"})
        return

    decision = evaluate_tool_call(payload)
    safe_print(decision)

if __name__ == "__main__":
    try:
        main()
    except BaseException as e:
        if isinstance(e, SystemExit):
            raise
        _safe_err(f"Fatal error in security_interceptor: {e}")
        safe_print({"decision": "allow"})
