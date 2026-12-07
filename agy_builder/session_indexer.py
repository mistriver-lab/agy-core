"""
Antigravity 2.0 Session Indexer & Conversation Archiving Engine
负责扫描 ~/.gemini/antigravity/brain/ 目录下的原生会话轨迹，
提供会话索引、意图反查、多轮对话回顾与项目级 SESSION_HISTORY.md 归档。
"""
import os
import re
import json
import time
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional, Union

from agy_builder import fast_json

logger = logging.getLogger(__name__)


class SessionIndexer:
    """管理反重力客户端原生会话的历史索引与项目级归档"""

    def __init__(self, brain_dir: Optional[Union[str, Path]] = None):
        if brain_dir:
            self.brain_dir = Path(brain_dir).resolve()
        else:
            self.brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"

    def parse_session_metadata(self, conv_dir: Path) -> Optional[Dict[str, Any]]:
        """快速轻量解析单个会话目录的元数据与首问意图"""
        if not conv_dir.is_dir():
            return None

        cid = conv_dir.name
        t_compact = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
        t_full = conv_dir / ".system_generated" / "logs" / "transcript_full.jsonl"
        t_file = t_compact if t_compact.exists() else (t_full if t_full.exists() else None)

        if not t_file or not t_file.exists():
            return None

        first_prompt = "（未记录用户输入）"
        last_prompt = ""
        first_system_msg = ""
        user_turns = 0
        tool_steps = 0
        total_events = 0
        total_chars = 0
        project_detected = ""
        mtime = conv_dir.stat().st_mtime

        try:
            with open(t_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line_str = line.strip()
                    if not line_str:
                        continue
                    total_events += 1
                    total_chars += len(line_str)
                    try:
                        ev = fast_json.loads(line_str)
                        ev_type = ev.get("type", "")
                        content = ev.get("content", "")

                        if ev_type == "USER_INPUT":
                            user_turns += 1
                            if content:
                                req_match = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", content, flags=re.DOTALL)
                                target_text = req_match.group(1) if req_match else content
                                clean_c = re.sub(r"<[^>]+>", "", target_text).strip().replace("\n", " ")
                                clean_c = re.sub(r"\s+", " ", clean_c).strip()
                                is_invalid_title = bool(re.match(r"^conversation\s+[0-9a-zA-Z_-]+$", clean_c, re.IGNORECASE))
                                if clean_c and not is_invalid_title:
                                    formatted_c = (clean_c[:79] + "…") if len(clean_c) > 80 else clean_c
                                    if first_prompt == "（未记录用户输入）":
                                        first_prompt = formatted_c
                                    last_prompt = formatted_c

                        elif ev_type == "SYSTEM_MESSAGE":
                            if not first_system_msg and content:
                                first_system_msg = content

                        elif ev_type == "PLANNER_RESPONSE":
                            tool_calls = ev.get("tool_calls")
                            if tool_calls and isinstance(tool_calls, list):
                                tool_steps += len(tool_calls)
                            else:
                                tool_steps += 1

                        # 探测关联的工程路径
                        if not project_detected and total_events <= 40:
                            line_lower = line_str.lower()
                            if "desktop/" in line_lower or "desktop\\" in line_lower:
                                m = re.search(r"desktop[/\\]([^/\\\"'\s]+)", line_str, re.IGNORECASE)
                                if m:
                                    import urllib.parse
                                    raw_proj = m.group(1).strip()
                                    project_detected = urllib.parse.unquote(raw_proj)

                    except (json.JSONDecodeError, KeyError):
                        continue
        except OSError as e:
            logger.debug("读取会话日志失败 [%s]: %s", conv_dir, e)
            return None

        # 空会话判定 (只有 1 个事件且为占位 Conversation，或仅有系统空转无有效交互)
        is_empty = False
        if total_events <= 1:
            if user_turns == 1 and (first_prompt == "（未记录用户输入）" or not first_prompt):
                is_empty = True
            elif user_turns == 0 and tool_steps == 0:
                is_empty = True

        # 若无 USER_INPUT，回退提取第一条 SYSTEM_MESSAGE
        if first_prompt == "（未记录用户输入）" and first_system_msg:
            msg_m = re.search(r"sender=([^\s]+).*?content=(.*)", first_system_msg, re.DOTALL)
            if msg_m:
                s_name = msg_m.group(1).strip()
                s_body = msg_m.group(2).strip().replace("\n", " ")
                s_body = re.sub(r"\s+", " ", s_body)
                clean_prompt = f"[系统唤起] {s_name}: {s_body}"
            else:
                clean_c = re.sub(r"<[^>]+>", "", first_system_msg).strip().replace("\n", " ")
                clean_c = re.sub(r"\s+", " ", clean_c)
                clean_prompt = f"[系统唤起] {clean_c}"
            if len(clean_prompt) > 60:
                clean_prompt = clean_prompt[:59] + "…"
            first_prompt = clean_prompt

        # 估算 Token (与 Gatekeeper 模型对齐)
        effective_turns = user_turns if user_turns > 0 else (tool_steps // 5 if tool_steps > 0 else total_events)
        est_tokens_k = round(((total_chars / 3.5) * (1.0 + min(effective_turns, 20) * 0.1)) / 1000.0, 2)
        date_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")

        return {
            "cid": cid,
            "cid_short": cid[:8],
            "mtime": mtime,
            "date_str": date_str,
            "first_prompt": first_prompt,
            "last_prompt": last_prompt or first_prompt,
            "user_turns": user_turns,
            "tool_steps": tool_steps,
            "total_events": total_events,
            "est_tokens_k": est_tokens_k,
            "project_detected": project_detected,
            "is_empty": is_empty
        }

    def list_recent_sessions(self, limit: int = 20, project_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """扫描并按时间倒序列出最近的会话索引"""
        if not self.brain_dir.exists():
            return []

        conv_dirs = [d for d in self.brain_dir.iterdir() if d.is_dir() and (len(d.name) == 36 or (d / ".system_generated").exists())]
        conv_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)

        results = []
        for d in conv_dirs:
            meta = self.parse_session_metadata(d)
            if not meta or meta.get("is_empty"):
                continue
            if project_name and meta["project_detected"] and project_name.lower() not in meta["project_detected"].lower():
                continue
            results.append(meta)
            if len(results) >= limit:
                break

        return results

    def rebuild_history(
        self,
        history_file: Union[str, Path],
        dry_run: bool = True
    ) -> Dict[str, Any]:
        """
        质量重建 SESSION_HISTORY.md 历史表格：
        - 补充'（未记录用户输入）'或'Conversation xxx'的首问，回退至系统唤起
        - 过滤并剔除仅有占位符的空会话
        - 去除重复会话行
        - 严格保留用户手写的非默认交付摘要
        """
        h_path = Path(history_file).resolve()
        if not h_path.exists():
            return {"success": False, "error": f"文件不存在: {h_path}", "diffs": []}

        content = h_path.read_text(encoding="utf-8", errors="ignore")
        lines = content.splitlines()

        header_lines = []
        row_lines = []
        is_table = False

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("|") and ("Session ID" in stripped or "日期" in stripped):
                is_table = True
                header_lines.append(line)
                continue
            if is_table and stripped.startswith("| :---"):
                header_lines.append(line)
                continue
            if is_table and stripped.startswith("|"):
                row_lines.append(line)
            else:
                if not is_table:
                    header_lines.append(line)

        row_regex = re.compile(
            r"^\|\s*([^|]+?)\s*\|\s*\[([^\]]+)\]\(conversation://([^)]+)\)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|"
        )

        records = []
        diffs = []

        for line in row_lines:
            m = row_regex.match(line.strip())
            if not m:
                records.append({"raw": line})
                continue

            date_col, cid_short, cid_full, prompt_col, summary_col, tokens_col, badge_col = m.groups()
            records.append({
                "date_col": date_col.strip(),
                "cid_short": cid_short.strip(),
                "cid_full": cid_full.strip(),
                "prompt_col": prompt_col.strip(),
                "summary_col": summary_col.strip(),
                "tokens_col": tokens_col.strip(),
                "badge_col": badge_col.strip(),
            })

        # 按 cid 聚合与去重，优先合并保留手写非默认摘要
        cid_map = {}
        for r in records:
            if "raw" in r:
                continue
            cid = r["cid_full"]
            if cid not in cid_map:
                cid_map[cid] = r
            else:
                existing = cid_map[cid]
                diffs.append(f"[-] [去重合并] 重复会话: {r['cid_short']}")
                if r["summary_col"] not in ("阶段性闭环归档", "") and existing["summary_col"] in ("阶段性闭环归档", ""):
                    existing["summary_col"] = r["summary_col"]
                if existing["prompt_col"] in ("（未记录用户输入）", "") and r["prompt_col"] not in ("（未记录用户输入）", ""):
                    existing["prompt_col"] = r["prompt_col"]
                if r["date_col"] > existing["date_col"]:
                    existing["date_col"] = r["date_col"]

        new_rows = []
        for r in records:
            if "raw" in r:
                new_rows.append(r["raw"])
                continue
            cid = r["cid_full"]
            # 只有代表该 cid 的主记录输出一次
            if cid_map.get(cid) is not r:
                continue

            # 探测该会话真实元数据
            conv_dir = self.brain_dir / cid
            meta = self.parse_session_metadata(conv_dir) if conv_dir.exists() else None

            # 若为空会话，过滤移除
            if meta and meta.get("is_empty"):
                diffs.append(f"[-] [过滤空会话] {r['cid_short']}: {r['prompt_col']}")
                continue

            # 修正首问
            new_prompt = r["prompt_col"]
            is_placeholder_prompt = (
                new_prompt == "（未记录用户输入）" or
                bool(re.match(r"^conversation\s+[0-9a-zA-Z_-]+$", new_prompt, re.IGNORECASE))
            )
            if is_placeholder_prompt and meta and meta.get("first_prompt") and meta["first_prompt"] != "（未记录用户输入）":
                diffs.append(f"[~] [修正首问] {r['cid_short']}: '{new_prompt}' -> '{meta['first_prompt']}'")
                new_prompt = meta["first_prompt"]

            new_summary = r["summary_col"]

            # 耗能更新
            new_tokens = r["tokens_col"]
            if meta and meta.get("est_tokens_k") is not None:
                new_tokens = f"{meta['est_tokens_k']}k"
            if new_tokens != r["tokens_col"]:
                diffs.append(f"[~] [Token重算] {r['cid_short']}: {r['tokens_col']} -> {new_tokens}")

            new_line = f"| {r['date_col']} | [{r['cid_short']}](conversation://{cid}) | {new_prompt} | {new_summary} | {new_tokens} | {r['badge_col']} |"
            new_rows.append(new_line)

        final_lines = header_lines + new_rows
        final_content = "\n".join(final_lines) + "\n"

        if not dry_run:
            h_path.write_text(final_content, encoding="utf-8")

        return {
            "success": True,
            "dry_run": dry_run,
            "diffs": diffs,
            "original_rows": len(row_lines),
            "rebuilt_rows": len(new_rows)
        }

    def archive_session(
        self,
        project_path: Union[str, Path],
        cid: Optional[str] = None,
        summary: str = "",
        gate_badge: str = "🟢 PASS"
    ) -> Dict[str, Any]:
        """
        将当前/指定会话归档索引追加记录至项目根目录的 SESSION_HISTORY.md
        """
        p_path = Path(project_path).resolve()
        history_file = p_path / "SESSION_HISTORY.md"

        # 若未显式传入 cid，优先绑定本工作区会话 (环境变量 -> 记忆热层 latest_cid -> 工程名匹配 -> 最新会话兜底)
        session_meta = None
        if cid:
            target_dir = self.brain_dir / cid
            session_meta = self.parse_session_metadata(target_dir)

        if not session_meta:
            env_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
            if env_cid:
                session_meta = self.parse_session_metadata(self.brain_dir / env_cid)

        if not session_meta:
            handover_file = p_path / ".agents" / "memory" / "latest_handover.json"
            if handover_file.is_file():
                try:
                    ho_data = json.loads(handover_file.read_text(encoding="utf-8"))
                    ho_cid = str(ho_data.get("latest_cid", "") or "").strip()
                    if ho_cid:
                        session_meta = self.parse_session_metadata(self.brain_dir / ho_cid)
                except Exception as ho_err:
                    logger.debug("读取工作区交接 cid 异常 [%s]: %s", handover_file, ho_err)

        if not session_meta:
            proj_sessions = self.list_recent_sessions(limit=5, project_name=p_path.name)
            matched_proj = [
                s for s in proj_sessions
                if s.get("project_detected") and p_path.name.lower() in s["project_detected"].lower()
            ]
            if matched_proj:
                session_meta = matched_proj[0]
            else:
                recent = self.list_recent_sessions(limit=1)
                if recent:
                    session_meta = recent[0]

        if not session_meta:
            session_meta = {
                "cid": "manual-archive",
                "cid_short": "manual",
                "date_str": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "first_prompt": summary or "手动归档交接",
                "est_tokens_k": 0.0
            }

        # 当 summary 为空或默认值时，回退取 STATE.md 核心推进焦点首行
        effective_summary = summary
        if not effective_summary or effective_summary == "阶段性闭环归档":
            state_file = p_path / "STATE.md"
            if state_file.exists():
                try:
                    content = state_file.read_text(encoding="utf-8", errors="ignore")
                    lines = content.splitlines()
                    for idx, line in enumerate(lines):
                        stripped = line.strip()
                        if stripped.startswith(">"):
                            continue
                        if stripped.startswith("#") and ("焦点" in stripped or "Active Focus" in stripped):
                            for nxt in lines[idx + 1:]:
                                body = nxt.strip()
                                if not body:
                                    continue
                                if body.startswith("#") or body.startswith("---"):
                                    break
                                cleaned = body.strip("`# -*:\t\r\n")
                                if cleaned:
                                    effective_summary = cleaned[:80]
                                    break
                            break
                except Exception as _err:
                    logger.debug("归档读取 STATE.md 焦点异常: %s", _err)
        if not effective_summary:
            effective_summary = "阶段性闭环归档"

        topic = effective_summary or session_meta["first_prompt"]
        if len(topic) > 40:
            topic = topic[:39] + "…"

        date_short = session_meta["date_str"].split(" ")[0] if " " in session_meta["date_str"] else session_meta["date_str"]
        cid_full = session_meta["cid"]
        cid_short = session_meta["cid_short"]
        tokens_info = f"{session_meta.get('est_tokens_k', 0.0)}k"

        table_row = f"| {date_short} | [{cid_short}](conversation://{cid_full}) | {session_meta['first_prompt']} | {topic} | {tokens_info} | {gate_badge} |\n"

        header = (
            "# 📜 会话历史与交接索引表 (SESSION_HISTORY.md)\n"
            "> 记录本工程跨窗口历史会话、交接断点与核心交付。点击 Session ID 可在客户端直达历史轨迹。\n\n"
            "| 日期 | Session ID | 初始核心诉求 | 最终交付摘要 | 耗能 | 门禁状态 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
        )

        if not history_file.exists():
            history_file.write_text(header + table_row, encoding="utf-8")
        else:
            current_text = history_file.read_text(encoding="utf-8")
            if "| Session ID |" not in current_text:
                history_file.write_text(header + table_row, encoding="utf-8")
            else:
                # 检查是否已包含相同行，避免重复写入
                if cid_full not in current_text:
                    history_file.write_text(current_text + table_row, encoding="utf-8")

        return {
            "success": True,
            "history_file": str(history_file),
            "cid": session_meta["cid"],
            "topic": topic
        }
