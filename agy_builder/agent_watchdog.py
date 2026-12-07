"""
Antigravity 2.0 & Gemini - Agent Runtime Watchdog (会话实时看门狗与子代理失活哨兵)
核心职能:
1. 监听/审计 transcript.jsonl 原始事件流;
2. 捕获 SOLO_RUNNING_BYPASS (主线程连续手搓工具自嗨、跳过子代理派发);
3. 捕获 ANXIOUS_POLLING (派发后连续 manage_subagents 轮询等待);
4. 捕获 CIRCUIT_BREAKER 步数与 Token 熔断高水位;
5. 提供单次诊断 audit_session 与秒级尾随 tail_session。
"""
from __future__ import annotations

import os
import sys
import json
import time
import logging
import re
import urllib.parse
import collections
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)


class AgentWatchdog:
    """反重力会话运行时看门狗"""

    DEFAULT_BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"

    NETWORK_ERROR_KEYWORDS = (
        "The stream was interrupted",
        "API error (attempt",
        "IncompleteRead",
        "bad record MAC",
        "connection reset",
        "ConnectionResetError",
        "RemoteDisconnected",
        "ConnectTimeout",
        "ReadTimeout",
        "stream reading error",
        "failed to connect",
        "Failed to establish a new connection",
        "socket.timeout",
        "streamGenerateContent",
        "tls: bad record",
        "NetworkError",
        "http.client.IncompleteRead",
        "Connection error",
        "socket.gaierror",
    )

    @classmethod
    def is_network_transient_error(cls, text: str) -> bool:
        """识别是否为显而易见的临时网络/流式截断抖动（按用户要求静默过滤，不触发看门狗报警）"""
        if not text:
            return False
        return any(kw.lower() in text.lower() for kw in cls.NETWORK_ERROR_KEYWORDS)

    @classmethod
    def detect_subagent_info(
        cls,
        steps: List[Dict[str, Any]],
        session_id: Optional[str] = None,
        brain_dir: Optional[Path] = None
    ) -> Dict[str, Any]:
        """
        识别会话是否为子代理 (Subagent) 执行体，并溯源其父会话 ID (parent_session_id)。
        识别维度：
        1. 轨迹内生特征：无人类 USER_INPUT，且由 SYSTEM_MESSAGE (sender=<parent_cid>) 唤醒，或调用 send_message 回传结果；
        2. 跨会话父子关联：session_id 出现在其他会话 invoke_subagent 返回结果 (conversationId) 中。
        """
        has_user_input = any(s.get("type") == "USER_INPUT" for s in steps)
        has_system_msg = any(s.get("type") == "SYSTEM_MESSAGE" for s in steps)
        parent_id: Optional[str] = None

        for s in steps:
            if s.get("is_subagent") is True or s.get("role") == "subagent":
                return {
                    "is_subagent": True,
                    "parent_session_id": s.get("parent_session_id"),
                    "reason": "explicit_metadata"
                }
            if s.get("type") == "SYSTEM_MESSAGE" and not parent_id:
                content = str(s.get("content", ""))
                # 匹配 sender=<uuid> 且排除后台任务 sender=<uuid>/task-xx
                m = re.search(r"sender=([0-9a-fA-F\-]{8,36})(?!/)", content)
                if m:
                    cand = m.group(1)
                    if cand != session_id:
                        parent_id = cand
            for call in s.get("tool_calls", []) or []:
                if isinstance(call, dict):
                    c_name = call.get("name") or call.get("tool_name") or call.get("function", {}).get("name", "")
                    if c_name == "send_message":
                        args = call.get("args") if isinstance(call.get("args"), dict) else {}
                        recip = args.get("Recipient") or args.get("recipient")
                        if recip and str(recip) != session_id:
                            parent_id = parent_id or str(recip)
                        if not has_user_input:
                            return {
                                "is_subagent": True,
                                "parent_session_id": parent_id,
                                "reason": "send_message_tool"
                            }

        if not has_user_input and has_system_msg:
            return {
                "is_subagent": True,
                "parent_session_id": parent_id,
                "reason": "system_message_without_user_input"
            }

        # 若会话包含人类用户输入 (USER_INPUT)，则绝对为主会话，直接短路避免数十次跨会话磁盘扫描
        if has_user_input:
            return {
                "is_subagent": False,
                "parent_session_id": parent_id,
                "reason": "main_session_with_user_input"
            }

        # 跨会话检索：检查 session_id 是否精确出现在其他近期会话的 conversationId 返回结果中
        if session_id and session_id not in ("none", "unknown", ""):
            b_dir = Path(brain_dir) if brain_dir else cls.DEFAULT_BRAIN_DIR
            if b_dir.exists():
                conv_id_pat = re.compile(rf'conversationId["\\\s:]+{re.escape(session_id)}')
                try:
                    candidates = list(b_dir.glob("*/.system_generated/logs/transcript.jsonl"))
                    if len(candidates) > 60:
                        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                        candidates = candidates[:60]
                    for other_t in candidates:
                        other_cid = other_t.parent.parent.parent.name
                        if other_cid == session_id:
                            continue
                        try:
                            raw_txt = other_t.read_text(encoding="utf-8", errors="ignore")
                            if session_id in raw_txt and conv_id_pat.search(raw_txt):
                                return {
                                    "is_subagent": True,
                                    "parent_session_id": other_cid,
                                    "reason": "parent_invoke_subagent"
                                }
                        except OSError as e_read:
                            logger.debug("跨会话扫描读取失败 [%s]: %s", other_t, e_read)
                except Exception as e_scan:
                    logger.debug("跨会话子代理溯源异常: %s", e_scan)

        return {
            "is_subagent": False,
            "parent_session_id": parent_id,
            "reason": "main_session"
        }

    @classmethod
    def audit_transcript(
        cls,
        transcript_path: Union[str, Path],
        brain_dir: Optional[Path] = None,
        solo_threshold: int = 4
    ) -> Dict[str, Any]:
        """
        审计单个 transcript.jsonl 事件流文件
        返回健康报告与反模式异常清单（自动识别子代理会话并豁免 solo_running_bypass）
        """
        path = Path(transcript_path).resolve()
        if not path.exists():
            return {
                "healthy": False,
                "error": f"轨迹文件不存在: {path}",
                "anomalies": [{"type": "file_not_found", "message": str(path)}],
                "total_steps": 0,
                "subagent_invocations": 0,
                "tool_calls_count": 0,
                "is_subagent": False,
                "parent_session_id": None
            }

        steps = []
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            steps.append(json.loads(line))
                        except Exception as e:
                            logger.debug("跳过非标 JSON 行: %s", e)
                            continue
        except OSError as e:
            return {
                "healthy": False,
                "error": str(e),
                "anomalies": [{"type": "read_error", "message": str(e)}],
                "total_steps": 0,
                "subagent_invocations": 0,
                "tool_calls_count": 0,
                "is_subagent": False,
                "parent_session_id": None
            }

        sess_id = None
        inferred_brain_dir = brain_dir
        if path.name == "transcript.jsonl" and len(path.parents) >= 3:
            sess_id = path.parent.parent.parent.name
            if inferred_brain_dir is None and len(path.parents) >= 4:
                inferred_brain_dir = path.parent.parent.parent.parent

        sub_info = cls.detect_subagent_info(steps, session_id=sess_id, brain_dir=inferred_brain_dir)
        is_subagent = bool(sub_info.get("is_subagent", False))
        parent_session_id = sub_info.get("parent_session_id")

        total_steps = len(steps)
        subagent_invocations = 0
        manage_subagents_calls = 0
        tool_calls_count = 0
        anomalies = []

        # 按照用户轮次切分评估 (Turn-by-turn segmentation)
        current_turn_tools: List[Dict[str, Any]] = []
        current_turn_subagents = 0
        post_subagent_tools: List[Dict[str, Any]] = []
        consecutive_polling_count = 0

        for step in steps:
            s_type = step.get("type", "")

            # 遇到新的用户输入，结算上一轮 (子代理豁免 solo_running_bypass)
            if s_type == "USER_INPUT":
                if not is_subagent:
                    if len(current_turn_tools) >= solo_threshold and current_turn_subagents == 0:
                        tool_names = [t.get("name") or t.get("tool_name", "unknown") for t in current_turn_tools]
                        anomalies.append({
                            "type": "solo_running_bypass",
                            "level": "WARNING",
                            "tools_count": len(current_turn_tools),
                            "message": f"单轮内连续调用 {len(current_turn_tools)} 次普通工具 ({', '.join(tool_names[:4])}...)，未唤醒专属子代理自导自演！"
                        })
                    elif current_turn_subagents > 0 and len(post_subagent_tools) >= min(8, solo_threshold):
                        tool_names = [t.get("name") or t.get("tool_name", "unknown") for t in post_subagent_tools]
                        anomalies.append({
                            "type": "solo_running_bypass",
                            "level": "WARNING",
                            "tools_count": len(post_subagent_tools),
                            "message": f"派发子代理后主线程仍越俎代庖连续调用 {len(post_subagent_tools)} 次工具 ({', '.join(tool_names[:4])}...) 接盘手搓！"
                        })
                current_turn_tools = []
                current_turn_subagents = 0
                post_subagent_tools = []
                consecutive_polling_count = 0
                continue

            # 统计工具调用
            calls = step.get("tool_calls", [])
            for call in calls:
                tool_calls_count += 1
                c_name = call.get("name") or call.get("tool_name") or call.get("function", {}).get("name", "")
                c_args = str(call.get("args") or call.get("arguments") or "")

                if c_name == "invoke_subagent":
                    subagent_invocations += 1
                    current_turn_subagents += 1
                    post_subagent_tools = []
                    consecutive_polling_count = 0
                elif c_name == "define_subagent":
                    current_turn_subagents += 1
                    consecutive_polling_count = 0
                elif c_name == "manage_subagents" or (
                    current_turn_subagents > 0 and (
                        c_name == "schedule" or (c_name == "view_file" and "transcript.jsonl" in c_args)
                    )
                ):
                    if c_name == "manage_subagents":
                        manage_subagents_calls += 1
                    consecutive_polling_count += 1
                    if consecutive_polling_count == 3:
                        anomalies.append({
                            "type": "anxious_polling",
                            "level": "WARNING",
                            "count": consecutive_polling_count,
                            "message": f"等待子代理期间累计轮询/定时探查达 {consecutive_polling_count} 次 (含 manage_subagents/schedule/偷看日志)，触发反焦虑事件驱动阻断！"
                        })
                else:
                    consecutive_polling_count = 0
                    if current_turn_subagents > 0:
                        post_subagent_tools.append(call)

                current_turn_tools.append(call)

        # 结算最后一轮 (子代理本身即为受派发的沙箱执行体，豁免 solo_running_bypass)
        if not is_subagent:
            if len(current_turn_tools) >= solo_threshold and current_turn_subagents == 0:
                tool_names = [t.get("name") or t.get("tool_name", "unknown") for t in current_turn_tools]
                anomalies.append({
                    "type": "solo_running_bypass",
                    "level": "WARNING",
                    "tools_count": len(current_turn_tools),
                    "message": f"单轮内连续调用 {len(current_turn_tools)} 次普通工具 ({', '.join(tool_names[:4])}...)，未唤醒专属子代理自导自演！"
                })
            elif current_turn_subagents > 0 and len(post_subagent_tools) >= min(8, solo_threshold):
                tool_names = [t.get("name") or t.get("tool_name", "unknown") for t in post_subagent_tools]
                anomalies.append({
                    "type": "solo_running_bypass",
                    "level": "WARNING",
                    "tools_count": len(post_subagent_tools),
                    "message": f"派发子代理后主线程仍越俎代庖连续调用 {len(post_subagent_tools)} 次工具 ({', '.join(tool_names[:4])}...) 接盘手搓！"
                })

        # 检查最新步骤是否存在运行报错 (step status == "ERROR" 或工具返回未捕获 Traceback)
        recent_steps = steps[-5:] if len(steps) > 5 else steps
        runtime_err_msg = None
        runtime_err_step = None
        for idx, step in enumerate(recent_steps):
            s_type = str(step.get("type", ""))
            s_status = str(step.get("status", "")).upper()
            step_no = step.get("step_index", total_steps - len(recent_steps) + idx)

            if s_status in ("ERROR", "FAILED", "CRASHED") or step.get("error"):
                raw_err = str(step.get("error") or step.get("content") or step.get("output") or "步骤状态为 ERROR").strip()
                if cls.is_network_transient_error(raw_err):
                    continue
                runtime_err_msg = f"步骤 #{step_no} 执行报错 (status={s_status or 'ERROR'}): {raw_err[:120]}"
                runtime_err_step = step_no
                continue

            if s_type != "USER_INPUT":
                text_blobs: List[str] = []
                for field_key in ("content", "output", "result"):
                    val = step.get(field_key)
                    if isinstance(val, str) and val:
                        text_blobs.append(val)
                for list_key in ("tool_calls", "tool_results", "tool_responses"):
                    items = step.get(list_key)
                    if isinstance(items, list):
                        for item in items:
                            if isinstance(item, dict):
                                if str(item.get("status", "")).upper() == "ERROR" or item.get("error"):
                                    err_txt = str(item.get("error") or item.get("output") or item.get("content") or "工具调用报错")
                                    if not cls.is_network_transient_error(err_txt):
                                        runtime_err_msg = f"步骤 #{step_no} 工具调用报错: {err_txt[:120]}"
                                        runtime_err_step = step_no
                                for sub_k in ("output", "content", "result"):
                                    sub_v = item.get(sub_k)
                                    if isinstance(sub_v, str) and sub_v:
                                        text_blobs.append(sub_v)

                for blob in text_blobs:
                    # 排除 view_file 读取源码文件时带行号的代码回显
                    if "The following code has been modified to include a line number before every line" in blob:
                        continue
                    if "Traceback (most recent call last):" in blob:
                        tb_lines = [ln.strip() for ln in blob.splitlines() if ln.strip()]
                        tail_line = tb_lines[-1] if tb_lines else "Traceback (most recent call last):"
                        if not cls.is_network_transient_error(tail_line) and not cls.is_network_transient_error(blob):
                            runtime_err_msg = f"步骤 #{step_no} 捕获未处理异常堆栈: {tail_line[:120]}"
                            runtime_err_step = step_no

        if runtime_err_msg:
            anomalies.append({
                "type": "runtime_bug_or_error",
                "level": "CRITICAL",
                "step_index": runtime_err_step,
                "message": runtime_err_msg
            })

        # 上下文步数兜底熔断水位检查 (TOKEN_GUARD 规则，仅针对主交互会话评估换窗水位)
        if not is_subagent:
            from .context_budget import RED_STEP_THRESHOLD, YELLOW_STEP_THRESHOLD

            if total_steps >= RED_STEP_THRESHOLD:
                anomalies.append({
                    "type": "circuit_breaker_critical",
                    "level": "CRITICAL",
                    "steps": total_steps,
                    "message": f"会话真实步数达 {total_steps} 步，已触发 {RED_STEP_THRESHOLD} 步兜底硬熔断红线！"
                })
            elif total_steps >= YELLOW_STEP_THRESHOLD:
                anomalies.append({
                    "type": "circuit_breaker_warning",
                    "level": "WARNING",
                    "steps": total_steps,
                    "message": f"会话真实步数达 {total_steps} 步，已触及 {YELLOW_STEP_THRESHOLD} 步兜底黄线预警，建议阶段性执行 /compact 或归档！"
                })

        healthy = (len(anomalies) == 0)

        return {
            "healthy": healthy,
            "transcript_path": str(path),
            "total_steps": total_steps,
            "subagent_invocations": subagent_invocations,
            "tool_calls_count": tool_calls_count,
            "is_subagent": is_subagent,
            "parent_session_id": parent_session_id,
            "anomalies": anomalies
        }

    @classmethod
    def find_latest_active_session(cls, brain_dir: Optional[Path] = None) -> Optional[Path]:
        """寻找最近有更新的活跃会话日志"""
        b_dir = Path(brain_dir) if brain_dir else cls.DEFAULT_BRAIN_DIR
        if not b_dir.exists():
            return None

        latest_file = None
        latest_mtime = 0.0

        for t_file in b_dir.glob("*/.system_generated/logs/transcript.jsonl"):
            try:
                mtime = t_file.stat().st_mtime
                if mtime > latest_mtime:
                    latest_mtime = mtime
                    latest_file = t_file
            except OSError as e:
                logger.debug("读取会话文件时间异常 [%s]: %s", t_file, e)
                continue

        return latest_file

    @classmethod
    def audit_session(
        cls,
        session_id: Optional[str] = None,
        brain_dir: Optional[Path] = None,
        solo_threshold: int = 20
    ) -> Dict[str, Any]:
        """按 session_id 审计特定会话，缺省时审计最新会话"""
        b_dir = Path(brain_dir) if brain_dir else cls.DEFAULT_BRAIN_DIR
        if session_id:
            target = b_dir / session_id / ".system_generated" / "logs" / "transcript.jsonl"
            if not target.exists():
                # 模糊匹配前缀
                for candidate in b_dir.glob(f"{session_id}*"):
                    t_cand = candidate / ".system_generated" / "logs" / "transcript.jsonl"
                    if t_cand.exists():
                        target = t_cand
                        break
        else:
            target = cls.find_latest_active_session(b_dir)

        if not target or not target.exists():
            return {
                "healthy": False,
                "error": f"未找到目标会话轨迹 (session: {session_id})",
                "anomalies": []
            }

        res = cls.audit_transcript(target, solo_threshold=solo_threshold)
        res["session_id"] = target.parent.parent.parent.name
        return res

    @classmethod
    def format_report(cls, res: Dict[str, Any]) -> str:
        """格式化看门狗诊断看板"""
        lines = []
        lines.append("=" * 65)
        lines.append("🐕 AGY-OS 运行时会话看门狗诊断 (Agent Runtime Watchdog)")
        lines.append("=" * 65)
        lines.append(f"会话标识: {res.get('session_id', 'unknown')}")
        lines.append(f"总步数: {res.get('total_steps', 0)} 步 | 工具调用: {res.get('tool_calls_count', 0)} 次 | 子代理派发: {res.get('subagent_invocations', 0)} 次")
        
        status_tag = "🟢 HEALTHY (行为健康，遵循派发规范)" if res.get("healthy") else "🟡 ANOMALY_DETECTED (发现行为反模式)"
        lines.append(f"健康评级: {status_tag}")
        lines.append("-" * 65)

        if res.get("anomalies"):
            lines.append("⚠️ 行为反模式与异常告警清单:")
            for a in res["anomalies"]:
                lvl = a.get("level", "WARNING")
                badge = "🔴" if lvl == "CRITICAL" else "🟡"
                lines.append(f"  • {badge} [{a['type']}] {a.get('message', '')}")
        else:
            lines.append("✨ 零违规行为：大模型严格遵守前置分流与 JIT 子代理派发铁律！")

        lines.append("=" * 65)
        return "\n".join(lines)

    @classmethod
    def record_anomaly(
        cls,
        ledger_path: Optional[Union[str, Path]] = None,
        project_name: str = "未知工程",
        session_id: str = "none",
        anomaly_type: str = "unknown",
        message: str = "",
        status: str = "待整改"
    ) -> bool:
        """向物理异常账本 (ANOMALY_LEDGER.md) 登记异常事件，具备防重复机制"""
        if ledger_path:
            p = Path(ledger_path).resolve()
        else:
            p = Path(__file__).resolve().parent.parent / "docs" / "ANOMALY_LEDGER.md"

        header = """# 📜 AGY-OS 全域多智能体行为异常与自愈账本 (ANOMALY_LEDGER.md)

> 由 Agent Sentinel 后台哨兵实时监听并自动登记，记录全域桌面工程在会话运行中出现的“跳过子代理派发/自导自演”、“焦虑轮询”与“步数超标”。点击 Session ID 可在客户端直达历史轨迹。

| 发生时间 | 触发工程 | Session ID | 异常类型 | 违规细节与自愈建议 | 处理状态 |
| :--- | :--- | :--- | :--- | :--- | :--- |
"""
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.write_text(header, encoding="utf-8")

        content = p.read_text(encoding="utf-8", errors="replace")
        short_id = session_id[:8]
        safe_msg = message.replace("|", " ").replace("\n", " ").strip()

        # 防重复登记：同一会话的同一类异常去重
        # 但对于 runtime_bug_or_error 等运行时错误，如果具体报错信息 safe_msg 不同，允许记录不同步骤的报错
        for line in content.splitlines():
            if (session_id in line or (short_id and short_id in line)) and anomaly_type in line:
                if anomaly_type == "runtime_bug_or_error":
                    if safe_msg and safe_msg in line:
                        return False
                else:
                    return False

        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        row = f"| {now_str} | 《{project_name}》 | [{short_id}](conversation://{session_id}) | {anomaly_type} | {safe_msg} | {status} |\n"
        with open(p, "a", encoding="utf-8") as f:
            f.write(row)
        return True

    @classmethod
    def extract_title_from_pbtxt(cls, annot_file: Path) -> str:
        """从 .pbtxt 文件中安全提取纯净的标题，过滤单行 protobuf 带来的多余属性与引号"""
        if not annot_file.exists():
            return ""
        try:
            txt = annot_file.read_text(encoding="utf-8", errors="ignore")
            # 严格匹配 title:"..."，防止提取到行内紧随的 archived 等字段
            m = re.search(r'title\s*:\s*"([^"]+)"', txt)
            if m:
                clean_title = m.group(1).strip()
                # 过滤可能破坏 markdown 表格的字符
                clean_title = clean_title.replace("|", " ").replace('"', '').strip()
                if clean_title and clean_title != "None":
                    return clean_title[:30]
        except Exception as e:
            logger.debug("解析 pbtxt 标题失败: %s", e)
        return ""

    @classmethod
    def resolve_project_name(
        cls,
        session_id: str,
        transcript_path: Optional[Path] = None,
        brain_dir: Optional[Path] = None,
        _depth: int = 0
    ) -> str:
        """根据 session_id 和 transcript 解析准确的物理桌面工程名称或会话标题（支持子代理溯源父会话工程）"""
        import urllib.parse

        b_dir = Path(brain_dir) if brain_dir else cls.DEFAULT_BRAIN_DIR

        # 1. 优先从 transcript.jsonl 中提取实际操作的桌面物理工程路径 (兼容单斜杠与 JSON 多重转义反斜杠)
        t_cand = transcript_path
        if not t_cand:
            p = b_dir / session_id / ".system_generated" / "logs" / "transcript.jsonl"
            if p.exists():
                t_cand = p

        steps_cache: List[Dict[str, Any]] = []
        if t_cand and t_cand.exists():
            desktop_pattern = re.compile(
                r'(?:[A-Za-z]:(?:[/\\]+)[Uu]sers(?:[/\\]+)[^/\\"\'\s`]+|/Users/[^/\\"\'\s`]+|/home/[^/\\"\'\s`]+)(?:[/\\]+)Desktop(?:[/\\]+)([^/\\"\'\s`]+)'
            )
            try:
                candidate_projects: List[str] = []
                with open(t_cand, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line_s = line.strip()
                        if line_s:
                            try:
                                steps_cache.append(json.loads(line_s))
                            except Exception as e_json:
                                logger.debug("解析 transcript 行异常: %s", e_json)
                        if "Desktop" in line:
                            for m in desktop_pattern.finditer(line):
                                raw_proj = m.group(1).strip()
                                clean_proj = urllib.parse.unquote(raw_proj).strip()
                                if (
                                    clean_proj
                                    and not clean_proj.startswith(".")
                                    and clean_proj not in ["desktop.ini"]
                                    and "\ufffd" not in clean_proj
                                ):
                                    desktop_dir = Path.home() / "Desktop"
                                    if not desktop_dir.exists() or (desktop_dir / clean_proj).is_dir():
                                        candidate_projects.append(clean_proj)
                if candidate_projects:
                    # 过滤掉跨窗调用 gatekeeper.py 引入的“项目构建器”，优先识别真实业务工程
                    biz_candidates = [p for p in candidate_projects if p != "项目构建器"]
                    if biz_candidates:
                        # 选取出现频次最高的业务工程
                        return collections.Counter(biz_candidates).most_common(1)[0][0]
                    return candidate_projects[0]
            except Exception as e:
                logger.debug("从 transcript 提取桌面工程失败: %s", e)

        # 2. 从 annotations/<session_id>.pbtxt 安全正则提取会话标题
        annot_file = Path.home() / ".gemini" / "antigravity" / "annotations" / f"{session_id}.pbtxt"
        title = cls.extract_title_from_pbtxt(annot_file)
        if title:
            return title

        # 3. 从桌面工程 SESSION_HISTORY 扫描
        desktop = Path.home() / "Desktop"
        if desktop.exists():
            short_id = session_id[:8]
            for app_dir in desktop.iterdir():
                if app_dir.is_dir() and not app_dir.name.startswith("."):
                    sh = app_dir / "SESSION_HISTORY.md"
                    if sh.exists():
                        try:
                            if short_id in sh.read_text(encoding="utf-8", errors="ignore"):
                                return app_dir.name
                        except Exception as e:
                            logger.debug("读取 SESSION_HISTORY.md 失败 [%s]: %s", sh, e)

        # 4. 若当前会话为子代理，向上溯源父会话所属工程名称
        if _depth < 2:
            sub_info = cls.detect_subagent_info(steps_cache, session_id=session_id, brain_dir=b_dir)
            parent_cid = sub_info.get("parent_session_id")
            if parent_cid and parent_cid != session_id:
                parent_proj = cls.resolve_project_name(
                    parent_cid,
                    brain_dir=b_dir,
                    _depth=_depth + 1
                )
                if parent_proj and parent_proj != "桌面业务工程":
                    return parent_proj

        return "桌面业务工程"

    @classmethod
    def run_sentinel(
        cls,
        brain_dir: Optional[Union[str, Path]] = None,
        ledger_path: Optional[Union[str, Path]] = None,
        iterations: Optional[int] = None,
        interval_sec: float = 2.0,
        break_on_anomaly: bool = False,
        quiet: bool = False,
        ignore_sessions: Optional[List[str]] = None,
        since_mtime: Optional[float] = None,
        solo_threshold: int = 4,
        bug_only: bool = False
    ) -> List[Dict[str, Any]]:
        """
        持续巡逻哨兵引擎 (Sentinel)
        实时监听脑区会话变动与 CrashTelemetrySentry，一旦发现行为反模式或运行报错/崩溃自动登记至账本；
        支持静默值守 (quiet=True)、异常即刻中断唤醒 (break_on_anomaly=True)、以及仅真实Bug/报错/崩溃报警 (bug_only=True)。
        """
        b_dir = Path(brain_dir) if brain_dir else cls.DEFAULT_BRAIN_DIR
        findings: List[Dict[str, Any]] = []
        iter_count = 0
        ignore_list = [str(s).strip() for s in (ignore_sessions or []) if str(s).strip()]

        while True:
            if not b_dir.exists():
                break

            for t_file in b_dir.glob("*/.system_generated/logs/transcript.jsonl"):
                try:
                    sess_id = t_file.parent.parent.parent.name
                    if ignore_list and any(
                        sess_id == ig or sess_id.startswith(ig) or ig.startswith(sess_id)
                        for ig in ignore_list
                    ):
                        continue

                    if since_mtime is not None:
                        try:
                            if t_file.stat().st_mtime < since_mtime:
                                continue
                        except OSError as e_stat:
                            logger.debug("读取 transcript mtime 异常 [%s]: %s", t_file, e_stat)
                            continue

                    res = cls.audit_transcript(t_file, brain_dir=b_dir, solo_threshold=solo_threshold)
                    if not res.get("healthy") and res.get("anomalies"):
                        candidate_anomalies = res["anomalies"]
                        if bug_only:
                            # 仅保留真实报错、崩溃、焦虑轮询以及单轮连续超限的严重反模式
                            candidate_anomalies = [
                                a for a in candidate_anomalies
                                if a.get("type") in ("runtime_bug_or_error", "anxious_polling")
                                or (a.get("type") == "solo_running_bypass" and a.get("tools_count", 0) >= solo_threshold)
                            ]
                        if not candidate_anomalies:
                            continue

                        proj_name = cls.resolve_project_name(sess_id, transcript_path=t_file, brain_dir=b_dir)
                        if proj_name == "桌面业务工程" and res.get("parent_session_id"):
                            proj_name = cls.resolve_project_name(
                                str(res["parent_session_id"]),
                                brain_dir=b_dir
                            )
                        for anom in candidate_anomalies:
                            logged = cls.record_anomaly(
                                ledger_path=ledger_path,
                                project_name=proj_name,
                                session_id=sess_id,
                                anomaly_type=anom["type"],
                                message=anom.get("message", ""),
                                status="待整改"
                            )
                            if logged:
                                findings.append({
                                    "session_id": sess_id,
                                    "project_name": proj_name,
                                    "anomaly": anom
                                })
                                now_str = time.strftime("%Y-%m-%d %H:%M:%S")
                                print(
                                    f"[{now_str}] 🚨 [新发异常登记] 《{proj_name}》 [{sess_id[:8]}] [{anom['type']}] {anom.get('message', '')}",
                                    flush=True
                                )
                except Exception as e:
                    logger.debug("哨兵扫描会话异常 [%s]: %s", t_file, e)

            # 同步检查 CrashTelemetrySentry 是否有未决崩溃记录
            try:
                from .telemetry_sentry import CrashTelemetrySentry
                unresolved_crashes = CrashTelemetrySentry.list_crashes(unresolved_only=True)
                for crash in unresolved_crashes:
                    fp = str(crash.get("fingerprint", "unknown"))
                    crash_sess_id = f"crash_{fp}"
                    if ignore_list and any(
                        crash_sess_id == ig or fp == ig or crash_sess_id.startswith(ig)
                        for ig in ignore_list
                    ):
                        continue
                    app_name = str(crash.get("app_name") or "未知工程")
                    exc_type = str(crash.get("exc_type") or "RuntimeError")
                    exc_msg = str(crash.get("exc_message") or "")
                    loc = str(crash.get("location") or "unknown")
                    crash_detail = f"[CrashTelemetrySentry] {exc_type} at {loc}: {exc_msg}"
                    logged = cls.record_anomaly(
                        ledger_path=ledger_path,
                        project_name=app_name,
                        session_id=crash_sess_id,
                        anomaly_type="runtime_bug_or_error",
                        message=crash_detail,
                        status="待整改"
                    )
                    if logged:
                        findings.append({
                            "session_id": crash_sess_id,
                            "project_name": app_name,
                            "source": "CrashTelemetrySentry",
                            "fingerprint": fp,
                            "anomaly": {
                                "type": "runtime_bug_or_error",
                                "sub_type": "crash_telemetry",
                                "level": "CRITICAL",
                                "fingerprint": fp,
                                "message": crash_detail
                            }
                        })
                        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
                        print(
                            f"[{now_str}] 🛑 [新发崩溃登记] 《{app_name}》 [{crash_sess_id}] {crash_detail}",
                            flush=True
                        )
            except Exception as e_crash:
                logger.debug("哨兵检查 CrashTelemetrySentry 异常: %s", e_crash)

            if break_on_anomaly and len(findings) > 0:
                now_str = time.strftime("%Y-%m-%d %H:%M:%S")
                print(
                    f"🚨 [{now_str}] [SENTINEL ALERT] 捕获到 {len(findings)} 起新发异常/报错，立即中断并唤醒主会话汇报！",
                    flush=True
                )
                for idx, item in enumerate(findings, 1):
                    anom = item.get("anomaly", {})
                    print(
                        f"  [{idx}] 工程: 《{item.get('project_name', '未知')}》 | 会话: {item.get('session_id', 'unknown')} "
                        f"| 类型: {anom.get('type', 'unknown')} | 详情: {anom.get('message', '')}",
                        flush=True
                    )
                break

            iter_count += 1
            if iterations is not None and iter_count >= iterations:
                break
            if not quiet:
                now_str = time.strftime("%Y-%m-%d %H:%M:%S")
                print(f"[{now_str}] 哨兵第 {iter_count} 轮巡检完成 (累计捕获: {len(findings)} 起，持续守护中...)", flush=True)
            time.sleep(interval_sec)

        return findings
