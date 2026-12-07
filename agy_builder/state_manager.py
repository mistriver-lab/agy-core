"""
Antigravity 2.0 Project State & Session Continuity Manager
负责工程根目录 STATE.md 的标准化生成、动态解析、增量更新与客户端首轮 <50 字【现场复原快照】
"""
import os
import re
import json
import time
import logging
import threading
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional, Union

from .file_lock import file_lock

logger = logging.getLogger(__name__)


def _atomic_write_text(path: Path, content: str) -> None:
    """原子写入文本文件，使用进程/线程唯一临时名并对 Windows 并发写锁进行退避重试（原样保留换行符）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp_path.write_bytes(content.encode("utf-8"))
    last_err: Optional[Exception] = None
    for attempt in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.02 * (attempt + 1))
    try:
        if tmp_path.exists():
            tmp_path.unlink()
    except OSError as unlink_err:
        logger.debug("清理原子写临时文件失败 [%s]: %s", tmp_path, unlink_err)
    if last_err is not None:
        raise last_err

@dataclass
class ProjectState:
    project_name: str
    phase: str = "活跃开发中"
    last_active: str = ""
    active_focus: str = "新特性研发与系统优化"
    jit_specs: str = ""
    completed_milestones: List[str] = field(default_factory=list)
    pending_tasks: List[str] = field(default_factory=list)
    runtime_ports: List[str] = field(default_factory=list)
    latest_verification: Dict[str, Any] = field(default_factory=lambda: {
        "status": "PASS",
        "tests_count": 0,
        "duration_ms": 0,
        "timestamp": ""
    })
    rollback_snapshot: str = "latest"

    def to_markdown(self) -> str:
        ms_lines = "\n".join([f"- [x] {m}" for m in self.completed_milestones]) if self.completed_milestones else "- [x] 核心脚手架与基础模块构建完成"
        task_lines = "\n".join([f"- [ ] {t}" for t in self.pending_tasks]) if self.pending_tasks else "- [ ] 完善核心业务逻辑与边界回归用例"
        ports_str = ", ".join(self.runtime_ports) if self.runtime_ports else "无独立服务端口 (本地 CLI/Agent)"

        verif_status = self.latest_verification.get("status", "PASS")
        verif_icon = "🟢 [VERIFIED PASS]" if verif_status == "PASS" else "🔴 [FAILED]"
        verif_info = f"{verif_icon} 通过 {self.latest_verification.get('tests_count', 0)} 个用例 | 耗时: {self.latest_verification.get('duration_ms', 0)}ms"

        jit_section = ""
        if self.jit_specs:
            jit_section = f"\n## 📚 领域规约按需路由 (JIT Specifications)\n{self.jit_specs}\n"
        else:
            jit_section = (
                "\n## 📚 领域规约按需路由 (JIT Specifications)\n"
                "- 涉及具体业务大纲与领域规约时 ➔ 按需查阅 `docs/specs/` (仅在命中任务时查阅，日常首读保持轻量)\n"
            )

        return f"""# 🧭 项目状态与会话交接中枢 (STATE.md)
> 🚨 **反重力客户端智能体铁律**：每次开启新会话，首轮必须静默读取本文件，并在回复开头以 50 字以内给出【现场复原快照】。

## 📌 项目基本元数据
- **工程名称**：`{self.project_name}`
- **当前阶段**：`{self.phase}`
- **最后活跃时间**：`{self.last_active or time.strftime('%Y-%m-%d %H:%M:%S')}`
- **运行环境/服务端口**：`{ports_str}`
- **最近安全快照**：`{self.rollback_snapshot}`

---

## 🎯 当前核心推进焦点 (Active Focus)
`{self.active_focus}`

---
{jit_section}
---

## 📋 任务推进与交付看板

### ✅ 已达成里程碑 (Completed Milestones)
{ms_lines}


### ⏳ 待办任务清单 (Pending Tasks / TODO)
{task_lines}

---

## 🧪 最近一次自动化门禁状态 (Latest Verification Gate)
- **门禁评级**：{verif_info}
- **校验时间**：`{self.latest_verification.get('timestamp') or time.strftime('%Y-%m-%d %H:%M:%S')}`
"""


class StateManager:
    """管理项目 STATE.md 的读写与反重力首轮现场复原"""

    STATE_FILENAME = "STATE.md"

    @classmethod
    def get_state_path(cls, project_dir: Path) -> Path:
        return Path(project_dir).resolve() / cls.STATE_FILENAME

    @classmethod
    def init_or_load(cls, project_dir: Path, default_focus: str = "", default_tasks: Optional[List[str]] = None) -> ProjectState:
        """初始化或读取现有 STATE.md"""
        p_dir = Path(project_dir).resolve()
        state_file = cls.get_state_path(p_dir)
        
        if state_file.exists():
            return cls.read_state(p_dir)
        
        # 首次生成
        default_jit = (
            f"- 涉及 {p_dir.name} 领域业务大纲与详细规约时 ➔ 按需查阅 `docs/specs/` (仅在命中具体任务时查阅，日常首读保持轻量)"
        )
        state = ProjectState(
            project_name=p_dir.name,
            phase="活跃开发中",
            last_active=time.strftime('%Y-%m-%d %H:%M:%S'),
            active_focus=default_focus or f"{p_dir.name} 核心架构演进与功能完善",
            jit_specs=default_jit,
            completed_milestones=["工程规范初始化", "装配反重力智能体规则与防爆装甲"],
            pending_tasks=default_tasks or ["执行核心业务功能开发", "装配并运行轻量冒烟测试"],
            rollback_snapshot="init"
        )
        cls.save_state(p_dir, state)
        return state


    @classmethod
    def save_state(cls, project_dir: Path, state: ProjectState) -> Path:
        """持久化保存 STATE.md"""
        p_dir = Path(project_dir).resolve()
        p_dir.mkdir(parents=True, exist_ok=True)
        state_file = cls.get_state_path(p_dir)
        state.last_active = time.strftime('%Y-%m-%d %H:%M:%S')
        _atomic_write_text(state_file, state.to_markdown())
        return state_file

    @classmethod
    def read_state(cls, project_dir: Path) -> ProjectState:
        """解析已有 STATE.md，容错能力强"""
        p_dir = Path(project_dir).resolve()
        state_file = cls.get_state_path(p_dir)
        if not state_file.exists():
            return cls.init_or_load(p_dir)

        text = state_file.read_text(encoding="utf-8")
        
        # 解析工程名称
        p_name = p_dir.name
        m_name = re.search(r"\*\*工程名称\*\*：`([^`]+)`", text)
        if m_name:
            p_name = m_name.group(1).strip()

        # 解析阶段
        phase = "活跃开发中"
        m_phase = re.search(r"\*\*当前阶段\*\*：`([^`]+)`", text)
        if m_phase:
            phase = m_phase.group(1).strip()

        # 解析活跃时间
        last_active = ""
        m_active = re.search(r"\*\*最后活跃时间\*\*：`([^`]+)`", text)
        if m_active:
            last_active = m_active.group(1).strip()

        # 解析当前焦点
        focus = ""
        m_focus = re.search(r"## 🎯 当前核心推进焦点 \(Active Focus\)\s*\n`([^`]+)`", text)
        if m_focus:
            focus = m_focus.group(1).strip()

        # 解析 JIT 规约路由
        jit_specs = ""
        m_jit = re.search(r"## 📚 领域规约按需路由 \(JIT Specifications\)\s*\n(.*?)(?=\n## 📋|\n### |\n---)", text, re.DOTALL)
        if m_jit:
            jit_specs = m_jit.group(1).strip()

        # 解析已完成
        completed = []
        m_comp_sec = re.search(r"### ✅ 已达成里程碑.*?\n(.*?)(?=### ⏳|\n---)", text, re.DOTALL)
        if m_comp_sec:
            for line in m_comp_sec.group(1).strip().splitlines():
                line = line.strip()
                if line.startswith(("- [x]", "* [x]")):
                    completed.append(line[5:].strip())

        # 解析待办
        pending = []
        m_pend_sec = re.search(r"### ⏳ 待办任务清单.*?\n(.*?)(?=\n---|## 🧪|$)", text, re.DOTALL)
        if m_pend_sec:
            for line in m_pend_sec.group(1).strip().splitlines():
                line = line.strip()
                if line.startswith(("- [ ]", "* [ ]")):
                    pending.append(line[5:].strip())

        # 解析验证状态
        verif_status = "PASS"
        if "🔴 [FAILED]" in text:
            verif_status = "FAILED"
        tests_count = 0
        duration_ms = 0
        m_verif = re.search(r"通过 (\d+) 个用例 \| 耗时: (\d+)ms", text)
        if m_verif:
            tests_count = int(m_verif.group(1))
            duration_ms = int(m_verif.group(2))

        # 解析快照
        snapshot = "latest"
        m_snap = re.search(r"\*\*最近安全快照\*\*：`([^`]+)`", text)
        if m_snap:
            snapshot = m_snap.group(1).strip()

        return ProjectState(
            project_name=p_name,
            phase=phase,
            last_active=last_active,
            active_focus=focus or "系统演进与完善",
            jit_specs=jit_specs,
            completed_milestones=completed,
            pending_tasks=pending,
            latest_verification={
                "status": verif_status,
                "tests_count": tests_count,
                "duration_ms": duration_ms,

                "timestamp": last_active
            },
            rollback_snapshot=snapshot
        )

    @classmethod
    def generate_briefing(cls, project_dir: Path) -> str:
        """
        生成反重力客户端新会话首轮专用【现场复原快照】（严格控制在 50 汉字以内，零废话极速对齐）
        """
        state = cls.read_state(project_dir)
        v_status = state.latest_verification.get("status", "PASS")
        v_icon = "🟢" if v_status == "PASS" else "🔴"
        
        pending_peek = state.pending_tasks[0] if state.pending_tasks else "无待办"
        if len(pending_peek) > 16:
            pending_peek = pending_peek[:15] + "…"

        briefing = (
            f"🎯 **[现场复原]** 《{state.project_name}》| 焦点: {state.active_focus[:18]} | "
            f"待办: {pending_peek} | 门禁: {v_icon} {v_status}"
        )
        return briefing

    @classmethod
    def refresh_last_active(
        cls,
        state_file: Union[str, Path],
        timestamp: Optional[str] = None,
        snapshot_id: Optional[str] = None,
    ) -> bool:
        """
        就地微创更新 STATE.md 中的“最后活跃时间”（及可选的“最近安全快照”与“校验时间”），
        严格保留原文件 CRLF/LF 换行符与自定义段落。
        """
        s_path = Path(state_file).resolve()
        if not s_path.is_file():
            return False

        raw_content = s_path.read_bytes().decode("utf-8", errors="replace")
        now_ts = (timestamp or "").strip() or time.strftime("%Y-%m-%d %H:%M:%S")
        new_content = raw_content
        matched = False

        active_bt_pat = re.compile(r"(\*\*最后活跃时间\*\*\s*[：:]\s*`)[^`]*(`)")
        if active_bt_pat.search(new_content):
            new_content = active_bt_pat.sub(lambda m: f"{m.group(1)}{now_ts}{m.group(2)}", new_content, count=1)
            matched = True
        else:
            active_plain_pat = re.compile(r"(\*\*最后活跃时间\*\*\s*[：:]\s*)([^\r\n|`]+)")
            if active_plain_pat.search(new_content):
                new_content = active_plain_pat.sub(lambda m: f"{m.group(1)}{now_ts}", new_content, count=1)
                matched = True

        check_bt_pat = re.compile(r"(\*\*校验时间\*\*\s*[：:]\s*`)[^`]*(`)")
        if check_bt_pat.search(new_content):
            new_content = check_bt_pat.sub(lambda m: f"{m.group(1)}{now_ts}{m.group(2)}", new_content, count=1)

        if snapshot_id:
            snap_clean = str(snapshot_id).strip()
            snap_bt_pat = re.compile(r"(\*\*最近安全快照\*\*\s*[：:]\s*`)[^`]*(`)")
            if snap_bt_pat.search(new_content):
                new_content = snap_bt_pat.sub(lambda m: f"{m.group(1)}{snap_clean}{m.group(2)}", new_content, count=1)

        if not matched:
            return False

        if new_content != raw_content:
            _atomic_write_text(s_path, new_content)
        return True

    @classmethod
    def record_verification(cls, project_dir: Path, passed: bool, tests_count: int, duration_ms: int) -> None:
        """更新最新的质量门禁记录"""
        state = cls.read_state(project_dir)
        state.latest_verification = {
            "status": "PASS" if passed else "FAILED",
            "tests_count": tests_count,
            "duration_ms": duration_ms,
            "timestamp": time.strftime('%Y-%m-%d %H:%M:%S')
        }
        cls.save_state(project_dir, state)

    @staticmethod
    def _is_newest_first(items: List[str], content: str) -> bool:
        """
        自动识别里程碑列表是否为倒序排列（Newest-First，最新条目位于顶部）。
        1. 若首条包含与【当前阶段】或【最近一次自动化门禁状态】一致的回次/用例数（如“第七回”、“61/61”）且末条不含 -> True
        2. 若首条与末条含递减的章节号/SPEC号（如 第七回 > 第一回，SPEC-32 > SPEC-31）-> True
        """
        if len(items) < 2:
            return False
        first, last = items[0], items[-1]

        cn_map = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
        def _extract_seq(text: str) -> Optional[int]:
            m_spec = re.search(r"SPEC-(\d+)", text, re.IGNORECASE)
            if m_spec:
                return int(m_spec.group(1))
            m_ch = re.search(r"第([一二三四五六七八九十\d]+)[回章节]", text)
            if m_ch:
                val = m_ch.group(1)
                return int(val) if val.isdigit() else cn_map.get(val)
            return None

        seq_list = [s for s in (_extract_seq(it) for it in items) if s is not None]
        if len(seq_list) >= 2 and seq_list[0] != seq_list[-1]:
            return seq_list[0] > seq_list[-1]

        # 检查最近一次门禁状态中的 X/X 用例数是否命中首条而非末条
        m_gate = re.search(r"## 🧪 最近一次自动化门禁状态.*$", content, re.DOTALL)
        if m_gate:
            gate_ratios = re.findall(r"\b(\d+/\d+)\b", m_gate.group(0))
            for ratio in gate_ratios:
                if ratio in first and ratio not in last:
                    return True

        return False

    @classmethod
    def compact_state(
        cls,
        state_file: Union[str, Path],
        changelog_file: Optional[Union[str, Path]] = None,
        keep_recent: int = 3,
        blocking: bool = True,
        lock_timeout: float = 2.0,
    ) -> Dict[str, Any]:
        """
        滚动窗口状态瘦身引擎 (Rolling Window State Compaction)
        将已达成里程碑中除最近 keep_recent 项之外的历史条目无损剥离至 CHANGELOG.md，
        保持 STATE.md 始终处于轻量工作台状态 (<80行, <2.5KB)，并通过跨进程锁防止并发重复归档。
        """
        s_path = Path(state_file).resolve()
        if not s_path.exists():
            return {"success": False, "error": f"文件不存在: {s_path}", "archived_count": 0, "retained_count": 0}

        lock_path = s_path.parent / ".state_compact.lock"
        with file_lock(lock_path, blocking=blocking, timeout=lock_timeout, stale_seconds=30.0) as acquired:
            if not acquired:
                return {
                    "success": True,
                    "skipped": True,
                    "archived_count": 0,
                    "retained_count": 0,
                    "reason": "lock_busy",
                }
            return cls._compact_state_unlocked(s_path, changelog_file=changelog_file, keep_recent=keep_recent)

    @classmethod
    def _compact_state_unlocked(
        cls,
        s_path: Path,
        changelog_file: Optional[Union[str, Path]] = None,
        keep_recent: int = 3,
    ) -> Dict[str, Any]:
        """在持有跨进程锁的前提下执行 STATE.md 滚动窗口瘦身。"""
        if not s_path.exists():
            return {"success": False, "error": f"文件不存在: {s_path}", "archived_count": 0, "retained_count": 0}

        if changelog_file:
            c_path = Path(changelog_file).resolve()
        else:
            c_path = s_path.parent / "CHANGELOG.md"

        content = s_path.read_text(encoding="utf-8")

        # 定位 ### ✅ 已达成里程碑 区块（若无三级标题，则兼容匹配 ## 📋 任务推进与交付看板 区块；若仍无则回退匹配焦点区）
        inject_sub_header = False
        focus_fallback = False
        m_milestones = re.search(r"(### ✅ 已达成里程碑[^\n]*\n)(.*?)(?=\n### ⏳|\n---|\n## 🧪|$)", content, re.DOTALL)
        if not m_milestones:
            m_milestones = re.search(r"(## 📋 任务推进与交付看板[^\n]*\n)(.*?)(?=\n### ⏳|\n---|\n## 🧪|$)", content, re.DOTALL)
            inject_sub_header = True
        if not m_milestones:
            m_milestones = re.search(
                r"(## 🎯 当前核心推进焦点[^\n]*\n(?:`[^`\n]+`\n)?)(.*?)(?=\n---|\n## |$)",
                content,
                re.DOTALL,
            )
            inject_sub_header = False
            focus_fallback = m_milestones is not None
        if not m_milestones:
            return {"success": False, "error": "未发现里程碑区块", "archived_count": 0, "retained_count": 0}

        raw_body = m_milestones.group(2)

        # 提取历史已累计归档数量（防止二次归档覆盖历史计数）
        prev_archived_count = 0
        m_prev = re.search(r"更早的\s*(\d+)\s*项历史里程碑已归档至", raw_body)
        if m_prev:
            prev_archived_count = int(m_prev.group(1))

        # 逐条解析里程碑（支持单行及缩进子列表；焦点回退模式下同时兼容 * ** / - ** 已交付条目）
        items: List[str] = []
        current_item: List[str] = []
        current_indent = 0

        for line in raw_body.splitlines():
            stripped = line.strip()
            is_item_start = stripped.startswith(("- [x]", "* [x]"))
            if focus_fallback and not is_item_start:
                is_item_start = stripped.startswith(("* **", "- **"))

            if is_item_start:
                if current_item:
                    items.append("\n".join(current_item))
                    current_item = []
                current_item.append(line)
                current_indent = len(line) - len(line.lstrip())
            elif current_item:
                line_indent = len(line) - len(line.lstrip())
                if focus_fallback and (
                    not stripped
                    or (stripped.startswith(("- ", "* ")) and line_indent <= current_indent)
                ):
                    items.append("\n".join(current_item))
                    current_item = []
                else:
                    current_item.append(line)

        if current_item:
            items.append("\n".join(current_item))

        total_items = len(items)
        if not focus_fallback and total_items <= keep_recent and c_path.exists():
            cl_text = c_path.read_text(encoding="utf-8")
            cl_items = [m.group(0).strip() for m in re.finditer(r"^- \[x\].*?(?=^- \[x\]|\Z)", cl_text, re.MULTILINE | re.DOTALL)]
            all_pool = cl_items + items
            # 定位最新里程碑下标：匹配【当前阶段】关键词（如“第七回”）或【最近一次自动化门禁状态】用例比（如“61/61”）
            best_idx = None
            m_phase = re.search(r"\*\*当前阶段\*\*：([^\n]+)", content)
            phase_kw = re.search(r"第[一二三四五六七八九十\d]+[回章节]", m_phase.group(1)).group(0) if (m_phase and re.search(r"第[一二三四五六七八九十\d]+[回章节]", m_phase.group(1))) else None
            m_gate = re.search(r"## 🧪 最近一次自动化门禁状态.*$", content, re.DOTALL)
            gate_ratios = re.findall(r"\b(\d+/\d+)\b", m_gate.group(0)) if m_gate else []

            for idx, it in enumerate(all_pool):
                if (phase_kw and phase_kw in it) or any(r in it for r in gate_ratios):
                    best_idx = idx
                    break

            if best_idx is not None and best_idx < len(cl_items):
                retained_items = all_pool[best_idx : best_idx + keep_recent]
                older_items = all_pool[:best_idx] + all_pool[best_idx + keep_recent :]
                cl_header = (
                    "# 📜 项目历史里程碑档案馆 (CHANGELOG.md)\n"
                    "> 本文件由反重力底座自动归档沉淀，存放所有已交付验收的历史里程碑。\n"
                    "> 智能体日常冷启动无需静默读取本文件，仅在用户显式要求追溯历史时按需查阅。\n\n"
                    "## 📦 历史已达成里程碑归档\n\n"
                )
                _atomic_write_text(c_path, cl_header + "\n\n".join(older_items) + "\n")
                c_link = str(c_path).replace("\\", "/")
                notice = f"> 💡 更早的 {len(older_items)} 项历史里程碑已归档至 [{c_path.name}](file:///{c_link})\n\n"
                retained_body = notice + "\n\n".join(retained_items) + "\n\n"
                new_content = content[: m_milestones.start(2)] + retained_body + content[m_milestones.end(2) :].lstrip("\n")
                _atomic_write_text(s_path, new_content)
                return {
                    "success": True,
                    "archived_count": len(older_items),
                    "retained_count": len(retained_items),
                    "rebalanced": True,
                    "changelog_file": str(c_path),
                    "state_file": str(s_path),
                }

        if total_items <= keep_recent:
            return {
                "success": True,
                "archived_count": 0,
                "retained_count": total_items,
                "message": f"当前里程碑数 ({total_items}) 未超过保留阈值 ({keep_recent})，无需瘦身"
            }

        if cls._is_newest_first(items, content):
            retained_items = items[:keep_recent]
            older_items = items[keep_recent:]
        else:
            older_items = items[: total_items - keep_recent]
            retained_items = items[total_items - keep_recent :]

        def _format_archive_item(raw_item: str) -> str:
            item_lines = raw_item.splitlines()
            if not item_lines:
                return ""
            first = item_lines[0].strip()
            for prefix in ("- [x]", "* [x]", "- ", "* "):
                if first.startswith(prefix):
                    first = first[len(prefix):].strip()
                    break
            head = f"- [x] {first}"
            if len(item_lines) == 1:
                return head
            return "\n".join([head] + item_lines[1:])

        # 1. 归档至 CHANGELOG.md
        archived_items_fmt = [_format_archive_item(it) if focus_fallback else it for it in older_items]
        archived_text = "\n\n".join(archived_items_fmt) + "\n"
        if not c_path.exists():
            cl_header = (
                "# 📜 项目历史里程碑档案馆 (CHANGELOG.md)\n"
                "> 本文件由反重力底座自动归档沉淀，存放所有已交付验收的历史里程碑。\n"
                "> 智能体日常冷启动无需静默读取本文件，仅在用户显式要求追溯历史时按需查阅。\n\n"
                "## 📦 历史已达成里程碑归档\n\n"
            )
            _atomic_write_text(c_path, cl_header + archived_text)
        else:
            current_cl = c_path.read_text(encoding="utf-8")
            _atomic_write_text(c_path, current_cl.rstrip() + "\n\n" + archived_text)

        # 2. 更新 STATE.md
        c_link = str(c_path).replace("\\", "/")
        cumulative_archived = prev_archived_count + len(older_items)
        if focus_fallback:
            notice = f"- 最近交付闭环（更早的 {cumulative_archived} 项历史里程碑已归档至 [{c_path.name}](file:///{c_link})）："
            retained_body = "\n".join([notice] + retained_items) + "\n\n"
        else:
            sub_prefix = "\n### ✅ 已达成里程碑 (Completed Milestones)\n" if inject_sub_header else ""
            notice = f"{sub_prefix}> 💡 更早的 {cumulative_archived} 项历史里程碑已归档至 [{c_path.name}](file:///{c_link})\n\n"
            retained_body = notice + "\n\n".join(retained_items) + "\n\n"

        # 替换原内容
        new_content = content[: m_milestones.start(2)] + retained_body + content[m_milestones.end(2) :].lstrip("\n")
        _atomic_write_text(s_path, new_content)

        return {
            "success": True,
            "archived_count": len(older_items),
            "retained_count": len(retained_items),
            "changelog_file": str(c_path),
            "state_file": str(s_path)
        }

    @classmethod
    def compact_fleet(cls, fleet_dir: Optional[Union[str, Path]] = None, keep: int = 3, dry_run: bool = False) -> Dict[str, Any]:
        """全域批量巡航瘦身所有业务 App 的 STATE.md 并确保 CHANGELOG.md 与 SESSION_HISTORY.md 存在"""
        base_dir = Path(fleet_dir).resolve() if fleet_dir else Path.home() / "Desktop"
        if not base_dir.exists():
            return {"success": False, "error": f"目录不存在: {base_dir}", "total_compacted": 0, "apps": []}

        apps = []
        for p in base_dir.iterdir():
            if not p.is_dir() or p.name.startswith(".") or "归档" in p.name:
                continue
            s_file = p / "STATE.md"
            if s_file.exists():
                c_file = p / "CHANGELOG.md"
                h_file = p / "SESSION_HISTORY.md"
                d_specs = p / "docs" / "specs"

                app_res = {"name": p.name, "path": str(p), "compacted": False, "archived_count": 0}

                if not dry_run:
                    # 确保 docs/specs/ 存在
                    d_specs.mkdir(parents=True, exist_ok=True)
                    if not (d_specs / "README.md").exists():
                        (d_specs / "README.md").write_text("# 📚 领域规约与技术方案大典\n> 存放本工程所有业务设计与架构说明书，智能体日常首读保持轻量，命中具体任务时按需查阅。\n", encoding="utf-8")

                    # 确保 SESSION_HISTORY.md 存在
                    if not h_file.exists():
                        from .session_indexer import SessionIndexer
                        indexer = SessionIndexer()
                        indexer.archive_session(project_path=p, summary="工程规范初始化与全域治理基线", gate_badge="🟢 PASS")

                    # 执行瘦身
                    c_res = cls.compact_state(state_file=s_file, changelog_file=c_file, keep_recent=keep)
                    if c_res.get("success"):
                        app_res["compacted"] = True
                        app_res["archived_count"] = c_res.get("archived_count", 0)

                    # 如果 STATE.md 缺少 JIT 路由表，自动注入
                    s_text = s_file.read_text(encoding="utf-8")
                    if "## 📚 领域规约按需路由" not in s_text:
                        jit_block = (
                            "\n## 📚 领域规约按需路由 (JIT Specifications)\n"
                            "- 涉及具体业务大纲与领域规约时 ➔ 按需查阅 `docs/specs/` (仅在命中任务时查阅，日常首读保持轻量)\n\n"
                        )
                        if "## 📋 任务推进与交付看板" in s_text:
                            s_text = s_text.replace("## 📋 任务推进与交付看板", jit_block + "## 📋 任务推进与交付看板")
                        else:
                            s_text += jit_block
                        _atomic_write_text(s_file, s_text)
                else:
                    app_res["compacted"] = True

                apps.append(app_res)

        return {
            "success": True,
            "total_compacted": len(apps),
            "apps": apps
        }


