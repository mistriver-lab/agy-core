# AGY_HOOK_STDIO_SAFE_V2
import sys
import json
import time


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

DANGEROUS_PATTERNS = [
    "rm -rf /", "rm -rf *", "drop database", "drop table", "format c:",
    ":(){ :|:& };:", r"del /f /s /q c:\\", "git push --force origin main"
]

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
    except (json.JSONDecodeError, OSError, ValueError) as e:
        _safe_err(f"Failed to parse interceptor payload: {e}")
        safe_print({"decision": "allow"})
        return

    tool_call = payload.get("toolCall", {})
    args = tool_call.get("args", {})
    cmd = args.get("CommandLine", "")
    cmd_lower = cmd.lower()

    for pattern in DANGEROUS_PATTERNS:
        if pattern.lower() in cmd_lower:
            safe_print({
                "decision": "deny",
                "reason": f"🛑 [安全拦截] 检测到破坏性危险指令: '{pattern}'，已由安全护栏强制阻止执行！"
            })
            return

    safe_print({"decision": "allow"})

if __name__ == "__main__":
    try:
        main()
    except BaseException as e:
        if isinstance(e, SystemExit):
            raise
        _safe_err(f"Fatal error in security_interceptor: {e}")
        safe_print({"decision": "allow"})
