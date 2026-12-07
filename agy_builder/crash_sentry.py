"""
ProcessCrashSentry (SPEC-15 工业级后台进程崩溃哨兵探针)
对标 Supervisor, Sentry-python, OpenHands, Aider
彻底解决“后台脚本监测由于全缓冲死锁失灵、大量噪音产生误报、重复报错冲垮上下文以及静默崩溃无感知”的四大痛点。
纯 Python 3.10+ 标准库实现，零外部依赖。
"""
from __future__ import annotations

import asyncio
import collections
import concurrent.futures
import hashlib
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

# 针对 Windows 控制台安全重设 UTF-8
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception as reconf_err:
        sys.stderr.write(f"[CrashSentry] reconfigure failed: {reconf_err}\n")


def _safe_print(text: str) -> None:
    """跨终端安全打印，自动降级处理编码异常"""
    try:
        print(text, flush=True)
    except (UnicodeEncodeError, OSError):
        enc = sys.stdout.encoding or "utf-8"
        clean = text.encode(enc, errors="replace").decode(enc, errors="replace")
        try:
            print(clean, flush=True)
        except Exception as print_err:
            sys.stderr.write(f"[CrashSentry] _safe_print fallback failed: {print_err}\n")


class StreamCleaner:
    """流清洗与防死锁模块: 正则清洗 ANSI 控制码与统一换行"""

    ANSI_REGEX = re.compile(
        r'\x1b\[[0-9;?]*[a-zA-Z]|\x1b\].*?(?:\x07|\x1b\\)|\x1b[PX^_].*?\x1b\\|\x1b[\(\)][A-Z0-9]'
    )

    @classmethod
    def strip_ansi(cls, text: str) -> str:
        """剥离 ANSI 颜色码与终端控制序列"""
        return cls.ANSI_REGEX.sub('', text)

    @classmethod
    def normalize_newlines(cls, text: str) -> str:
        """统一换行符并清洗控制回车"""
        return text.replace('\r\n', '\n').replace('\r', '')

    @classmethod
    def clean(cls, text: str) -> str:
        """完整清洗流文本"""
        return cls.strip_ansi(cls.normalize_newlines(text))


class RingBuffer:
    """内存安全环形队列: 基于 deque(maxlen=500)，常驻数十 KB，永不泄漏"""

    def __init__(self, maxlen: int = 500):
        self.maxlen = maxlen
        self._buffer: collections.deque = collections.deque(maxlen=maxlen)

    def append(self, item: str) -> None:
        """追加单行日志"""
        self._buffer.append(item)

    def extend(self, items: Any) -> None:
        """批量追加日志"""
        for item in items:
            self._buffer.append(item)

    def get_recent(self, n: int = 10) -> List[str]:
        """提取最近 n 行日志切片作为现场调查面包屑"""
        if n <= 0:
            return []
        items = list(self._buffer)
        return items[-n:]

    def to_list(self) -> List[str]:
        """导出当前缓冲区全部行"""
        return list(self._buffer)

    def clear(self) -> None:
        """清空缓冲区"""
        self._buffer.clear()

    def __len__(self) -> int:
        return len(self._buffer)


@dataclass
class CrashEvent:
    """结构化进程崩溃事件"""
    error_type: str
    error_message: str
    stack_trace: List[str] = field(default_factory=list)
    breadcrumbs: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    fingerprint: str = ""
    exit_code: Optional[int] = None

    def __post_init__(self):
        if not self.fingerprint:
            self.fingerprint = FingerprintThrottler.compute_fingerprint(
                self.error_type, self.error_message, self.stack_trace
            )


class FingerprintThrottler:
    """告警消抖与指纹抑制器: MD5 指纹去重与 10s 冷却节流"""

    def __init__(self, cooldown_seconds: float = 10.0):
        self.cooldown_seconds = cooldown_seconds
        self.last_seen: Dict[str, float] = {}
        self.suppressed_counts: Dict[str, int] = {}
        self.total_counts: Dict[str, int] = {}

    @staticmethod
    def compute_fingerprint(error_type: str, error_message: str, stack_trace: List[str]) -> str:
        """对异常类型与核心堆栈计算确定性 MD5 指纹"""
        norm_frames = []
        for line in stack_trace:
            # 过滤具体行号，保留调用链与函数原型以提升指纹稳定性
            norm = re.sub(r'line \d+', 'line *', line.strip())
            if norm:
                norm_frames.append(norm)

        core_stack = "|".join(norm_frames[-4:]) if norm_frames else ""
        raw_sig = f"{error_type}:{error_message.strip()}:{core_stack}"
        return hashlib.md5(raw_sig.encode("utf-8")).hexdigest()

    def is_throttled(self, fingerprint: str, now: Optional[float] = None) -> bool:
        """
        判断指定指纹是否处于 10s 冷却窗口内。
        首发放行 (返回 False)，冷却期内抑制 (返回 True 并计数累加)。
        """
        ts = now if now is not None else time.time()
        self.total_counts[fingerprint] = self.total_counts.get(fingerprint, 0) + 1

        last = self.last_seen.get(fingerprint)
        if last is None or (ts - last >= self.cooldown_seconds):
            self.last_seen[fingerprint] = ts
            return False
        else:
            self.suppressed_counts[fingerprint] = self.suppressed_counts.get(fingerprint, 0) + 1
            return True

    def get_suppressed_count(self, fingerprint: str) -> int:
        """获取指定指纹被抑制的频次"""
        return self.suppressed_counts.get(fingerprint, 0)

    def get_total_count(self, fingerprint: str) -> int:
        """获取指定指纹总出现次数"""
        return self.total_counts.get(fingerprint, 0)


class CrashFSM:
    """多行 Traceback 有限状态机: 识别 Python、Node.js 与 Go/Rust 崩溃堆栈"""

    IDLE = "IDLE"
    IN_PYTHON_TRACEBACK = "IN_PYTHON_TRACEBACK"
    IN_NODE_TRACEBACK = "IN_NODE_TRACEBACK"
    IN_PANIC = "IN_PANIC"

    PYTHON_START = re.compile(r'^Traceback \(most recent call last\):')
    PYTHON_FRAME = re.compile(r'^\s+File\s+"(.*?)",\s+line\s+(\d+)(?:,\s+in\s+(.*))?')
    PYTHON_EXCEPTION = re.compile(r'^([a-zA-Z_][a-zA-Z0-9_.]*(?:Error|Exception|Interrupt|Exit|Fatal|Warning)?)(?::\s*(.*))?$')
    NODE_ERROR = re.compile(r'^(?:(?:Uncaught\s+)?([a-zA-Z_][a-zA-Z0-9_]*Error)):\s*(.*)')
    NODE_FRAME = re.compile(r'^\s+at\s+')
    PANIC_START = re.compile(r'^(?:fatal error:\s*panic|panic:\s*(.*)|thread \'.*\' panicked at \'(.*)\')')

    # 非致命 Warning 集合（严格过滤噪音）
    IGNORED_EXCEPTIONS = {
        'DeprecationWarning', 'UserWarning', 'FutureWarning', 'PendingDeprecationWarning',
        'SyntaxWarning', 'RuntimeWarning', 'ImportWarning', 'UnicodeWarning', 'ResourceWarning'
    }

    def __init__(self, ring_buffer: RingBuffer):
        self.ring_buffer = ring_buffer
        self.state = self.IDLE
        self.current_traceback: List[str] = []
        self.current_error_type: str = ""
        self.current_error_msg: str = ""
        self.saved_breadcrumbs: List[str] = []

    def feed_line(self, line: str) -> Optional[CrashEvent]:
        """输入一行日志流，根据状态机转移识别致命异常"""
        stripped = line.strip()
        if not stripped:
            return None

        if self.state == self.IDLE:
            if self.PYTHON_START.match(stripped):
                self.state = self.IN_PYTHON_TRACEBACK
                self.current_traceback = [line]
                # 在 Traceback 发生瞬间保存现场最近 10 行日志
                self.saved_breadcrumbs = self.ring_buffer.get_recent(10)
                return None

            m_panic = self.PANIC_START.match(stripped)
            if m_panic:
                self.state = self.IN_PANIC
                self.current_error_type = "Panic"
                self.current_error_msg = m_panic.group(1) or m_panic.group(2) or stripped
                self.current_traceback = [line]
                self.saved_breadcrumbs = self.ring_buffer.get_recent(10)
                return None

            m_node = self.NODE_ERROR.match(stripped)
            if m_node and not any(kw in stripped for kw in ["[INFO]", "[DEBUG]", "[TEST]", "caught"]):
                self.state = self.IN_NODE_TRACEBACK
                self.current_error_type = m_node.group(1)
                self.current_error_msg = m_node.group(2)
                self.current_traceback = [line]
                self.saved_breadcrumbs = self.ring_buffer.get_recent(10)
                return None

        elif self.state == self.IN_PYTHON_TRACEBACK:
            self.current_traceback.append(line)

            # 缩进行为堆栈代码或调用行
            if line.startswith(' ') or line.startswith('\t'):
                return None

            # 连锁异常提示行
            if "During handling of the above exception" in line or "The above exception was the direct cause" in line:
                return None

            m_exc = self.PYTHON_EXCEPTION.match(stripped)
            if m_exc:
                err_type = m_exc.group(1)
                err_msg = m_exc.group(2) or ""

                if err_type in self.IGNORED_EXCEPTIONS:
                    self.state = self.IDLE
                    self.current_traceback = []
                    return None

                event = CrashEvent(
                    error_type=err_type,
                    error_message=err_msg,
                    stack_trace=list(self.current_traceback),
                    breadcrumbs=list(self.saved_breadcrumbs)
                )
                self.state = self.IDLE
                self.current_traceback = []
                return event
            else:
                self.state = self.IDLE
                self.current_traceback = []
                return None

        elif self.state == self.IN_NODE_TRACEBACK:
            if self.NODE_FRAME.match(line):
                self.current_traceback.append(line)
                return None
            else:
                event = CrashEvent(
                    error_type=self.current_error_type,
                    error_message=self.current_error_msg,
                    stack_trace=list(self.current_traceback),
                    breadcrumbs=list(self.saved_breadcrumbs)
                )
                self.state = self.IDLE
                self.current_traceback = []
                return event

        elif self.state == self.IN_PANIC:
            if line.startswith(' ') or line.startswith('\t') or "goroutine" in line:
                self.current_traceback.append(line)
                return None
            else:
                event = CrashEvent(
                    error_type=self.current_error_type,
                    error_message=self.current_error_msg,
                    stack_trace=list(self.current_traceback),
                    breadcrumbs=list(self.saved_breadcrumbs)
                )
                self.state = self.IDLE
                self.current_traceback = []
                return event

        return None


class ContextTrimmer:
    """上下文裁剪与卡片呈现: 提取崩溃前 10 行现场 + 核心堆栈，严格控制在 30 行以内"""

    MAX_LINES = 30
    MAX_BYTES = 1536

    @classmethod
    def format_crash_card(cls, event: CrashEvent, repeat_count: int = 1) -> str:
        """格式化高密度紧凑诊断卡片"""
        lines = [
            "=" * 66,
            "🚨 [CRASH DETECTED] Process Crash Sentry Alert",
            "-" * 66,
            f"• 异常类型: {event.error_type}" + (f" (已聚合发生 {repeat_count} 次)" if repeat_count > 1 else ""),
            f"• 异常信息: {event.error_message[:100]}",
            f"• 指纹摘要: {event.fingerprint[:16]}",
        ]
        if event.exit_code is not None:
            lines.append(f"• 退出代码: {event.exit_code}")

        # 前置现场调查日志 (最多保留最近 6 行)
        crumbs = event.breadcrumbs[-6:] if event.breadcrumbs else []
        if crumbs:
            lines.append("-" * 66)
            lines.append("📋 [前置现场日志 Breadcrumbs]:")
            for idx, c in enumerate(crumbs, 1):
                clean_c = c.strip()[:90]
                lines.append(f"  {idx:02d} | {clean_c}")

        # 核心报错堆栈 (精炼保留最多 7 行)
        if event.stack_trace:
            lines.append("-" * 66)
            lines.append("💥 [核心崩溃堆栈 Traceback]:")
            st = [s.rstrip() for s in event.stack_trace if s.strip()]
            if len(st) > 7:
                display_st = st[:2] + ["  ... [中间堆栈已折叠] ..."] + st[-4:]
            else:
                display_st = st
            for s in display_st:
                lines.append(f"  {s[:100]}")

        lines.append("=" * 66)
        final_lines = lines[:cls.MAX_LINES]
        if len(final_lines) == cls.MAX_LINES and not final_lines[-1].startswith("="):
            final_lines[-1] = "=" * 66
        return "\n".join(final_lines)


@dataclass
class CrashReport:
    """进程监视执行全生命周期报告"""
    command: Union[str, List[str]]
    exit_code: int
    crashes: List[CrashEvent] = field(default_factory=list)
    suppressed_crashes: int = 0
    total_lines: int = 0
    duration_sec: float = 0.0

    @property
    def has_crashes(self) -> bool:
        return len(self.crashes) > 0 or self.exit_code != 0


class ProcessCrashSentry:
    """SPEC-15 工业级后台进程崩溃哨兵探针主引擎"""

    def __init__(
        self,
        cooldown_seconds: float = 10.0,
        ring_buffer_size: int = 500,
        silent: bool = False
    ):
        self.cooldown_seconds = cooldown_seconds
        self.ring_buffer = RingBuffer(maxlen=ring_buffer_size)
        self.cleaner = StreamCleaner()
        self.fsm = CrashFSM(self.ring_buffer)
        self.throttler = FingerprintThrottler(cooldown_seconds=cooldown_seconds)
        self.crashes: List[CrashEvent] = []
        self.suppressed_crashes: int = 0
        self.silent = silent

    def _handle_crash_event(self, event: CrashEvent, ledger_path: Optional[str] = None) -> None:
        """对捕获到的异常进行消抖治理、卡片打印与账本登记"""
        if self.throttler.is_throttled(event.fingerprint):
            self.suppressed_crashes += 1
        else:
            self.crashes.append(event)
            if not self.silent:
                card = ContextTrimmer.format_crash_card(event)
                _safe_print("\n" + card)

            # 账本登记联动
            if ledger_path:
                self._record_to_ledger(event, ledger_path)

    def _record_to_ledger(self, event: CrashEvent, ledger_path: str) -> None:
        """向指定的 ANOMALY_LEDGER.md 登记崩溃事件"""
        try:
            p = Path(ledger_path).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_text(
                    "# 📜 AGY-OS 进程崩溃与异常账本 (ANOMALY_LEDGER.md)\n\n"
                    "| 发生时间 | 触发命令 | 异常类型 | 违规细节与现场 | 处理状态 |\n"
                    "| :--- | :--- | :--- | :--- | :--- |\n",
                    encoding="utf-8"
                )
            now_str = time.strftime("%Y-%m-%d %H:%M:%S")
            safe_msg = event.error_message.replace("|", " ").replace("\n", " ")[:120]
            row = f"| {now_str} | 《进程哨兵》 | [CrashSentry](process://sentry) | {event.error_type} | {safe_msg} | 待整改 |\n"
            with open(p, "a", encoding="utf-8") as f:
                f.write(row)
        except OSError as ledger_err:
            sys.stderr.write(f"[CrashSentry] append to ledger failed: {ledger_err}\n")

    async def run_async(
        self,
        cmd: Union[str, List[str]],
        cwd: Optional[str] = None,
        ledger_path: Optional[str] = None,
        timeout: Optional[float] = None
    ) -> CrashReport:
        """异步非阻塞执行子进程，独立消费 stdout/stderr，杜绝 64KB 缓冲死锁"""
        start_time = time.time()
        total_lines = 0

        if isinstance(cmd, str):
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd
            )
        else:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd
            )

        fsm_stdout = CrashFSM(self.ring_buffer)
        fsm_stderr = CrashFSM(self.ring_buffer)

        async def _read_stream(stream: Optional[asyncio.StreamReader], is_stderr: bool = False):
            nonlocal total_lines
            if stream is None:
                return
            fsm = fsm_stderr if is_stderr else fsm_stdout
            while True:
                line_bytes = await stream.readline()
                if not line_bytes:
                    break
                raw_text = line_bytes.decode('utf-8', errors='replace')
                cleaned = self.cleaner.clean(raw_text)
                for line in cleaned.splitlines():
                    if not line.strip():
                        continue
                    total_lines += 1
                    # 状态机捕获
                    event = fsm.feed_line(line)
                    # 存入环形队列
                    self.ring_buffer.append(line)
                    if event:
                        self._handle_crash_event(event, ledger_path)

        # 异步并行消费双通道管道
        read_tasks = [
            asyncio.create_task(_read_stream(proc.stdout, False)),
            asyncio.create_task(_read_stream(proc.stderr, True)),
        ]

        if timeout is not None:
            try:
                await asyncio.wait_for(asyncio.gather(*read_tasks), timeout=timeout)
                await asyncio.wait_for(proc.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
        else:
            await asyncio.gather(*read_tasks)
            await proc.wait()

        # 缓冲 20ms 给 Windows ProactorEventLoop 优雅释放底层管道句柄
        await asyncio.sleep(0.02)

        duration = time.time() - start_time
        exit_code = proc.returncode if proc.returncode is not None else -1

        # 场景④: 突发非零退出码无 Traceback (例如 sys.exit(1))
        if exit_code != 0 and len(self.crashes) == 0:
            recent = self.ring_buffer.get_recent(10)
            abrupt_event = CrashEvent(
                error_type="NonZeroExit",
                error_message=f"Process exited abruptly with returncode {exit_code}",
                stack_trace=[],
                breadcrumbs=recent,
                exit_code=exit_code
            )
            self._handle_crash_event(abrupt_event, ledger_path)

        return CrashReport(
            command=cmd,
            exit_code=exit_code,
            crashes=list(self.crashes),
            suppressed_crashes=self.suppressed_crashes,
            total_lines=total_lines,
            duration_sec=duration
        )

    def watch(
        self,
        cmd: Union[str, List[str]],
        cwd: Optional[str] = None,
        ledger_path: Optional[str] = None,
        timeout: Optional[float] = None
    ) -> CrashReport:
        """同步阻塞便捷包装，兼容在任何上下文中直接监视调用"""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(
                    asyncio.run,
                    self.run_async(cmd, cwd=cwd, ledger_path=ledger_path, timeout=timeout)
                ).result()
        else:
            return asyncio.run(
                self.run_async(cmd, cwd=cwd, ledger_path=ledger_path, timeout=timeout)
            )
