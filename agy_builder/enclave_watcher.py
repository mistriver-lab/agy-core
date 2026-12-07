"""
Enclave Watcher & Event-Driven Substrate Daemon (飞地总线事件驱动监听与守护器)
实现跨业务 App 数据流转的秒级响应与安全消费归档机制。
支持 Windows 原生 Named Pipe (命名管道) IPC 毫秒级低延迟唤醒与文件持久化双轨保障。
"""
import os
import sys
import json
import time
import shutil
import logging
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass

from agy_builder.substrate_paths import SubstratePaths

logger = logging.getLogger("agy_builder.enclave_watcher")

DEFAULT_PIPE_ADDRESS = r"\\.\pipe\agy_enclave_bus"


def is_pipe_supported() -> bool:
    """检测当前操作系统是否支持 Windows 原生命名管道"""
    return sys.platform == 'win32'


def notify_pipe(pipe_address: Optional[str] = None, message: Optional[Dict[str, Any]] = None, timeout: float = 0.5) -> bool:
    """通过 Windows 命名管道发送低延迟唤醒信号 (毫秒级 IPC)"""
    if not is_pipe_supported():
        return False
    target_pipe = pipe_address or DEFAULT_PIPE_ADDRESS
    payload = message or {"event": "ping", "timestamp": time.time()}
    try:
        from multiprocessing.connection import Client
        conn = Client(target_pipe, family='AF_PIPE')
        try:
            conn.send(payload)
        finally:
            conn.close()
        return True
    except (FileNotFoundError, ConnectionRefusedError, OSError) as e:
        logger.debug("命名管道通知未送达 (服务端未就绪或已离线) [%s]: %s", target_pipe, e)
        return False
    except Exception as e:
        logger.debug("命名管道通知发生异常 [%s]: %s", target_pipe, e)
        return False


@dataclass
class EnclaveArtifact:
    """飞地工件数据模型"""
    path: Path
    filename: str
    intent: str
    caller: str
    timestamp: str
    payload: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": str(self.path),
            "filename": self.filename,
            "intent": self.intent,
            "caller": self.caller,
            "timestamp": self.timestamp,
            "payload": self.payload
        }


class EnclaveWatcher:
    """飞地事件监听守护器 (支持文件持久化与 Windows Named Pipe 毫秒级低延迟唤醒)"""

    def __init__(self, bus_dir: Optional[Path] = None, pipe_address: Optional[str] = None, enable_pipe: bool = True):
        self.bus_dir = Path(bus_dir) if bus_dir else SubstratePaths().bus_dir
        self.bus_dir.mkdir(parents=True, exist_ok=True)
        self.archive_dir = self.bus_dir / "archive"
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self._handlers: Dict[str, List[Callable[[EnclaveArtifact], Any]]] = {}
        self._wildcard_handlers: List[Callable[[EnclaveArtifact], Any]] = []

        self.enable_pipe = enable_pipe and is_pipe_supported()
        self.pipe_address = pipe_address if pipe_address is not None else DEFAULT_PIPE_ADDRESS
        self._pipe_server_active = False
        self._pipe_thread: Optional[threading.Thread] = None
        self._pipe_lock = threading.Lock()

    def start_pipe_server(self) -> bool:
        """启动后台 Windows Named Pipe 监听线程"""
        if not self.enable_pipe or not self.pipe_address:
            return False

        with self._pipe_lock:
            if self._pipe_server_active and self._pipe_thread and self._pipe_thread.is_alive():
                return True

            self._pipe_server_active = True

            def _listener_loop():
                from multiprocessing.connection import Listener
                while self._pipe_server_active:
                    listener = None
                    try:
                        listener = Listener(self.pipe_address, family='AF_PIPE')
                        conn = listener.accept()
                        try:
                            msg = conn.recv()
                            if isinstance(msg, dict) and msg.get("event") == "shutdown":
                                logger.debug("命名管道监听器收到终止信号")
                            else:
                                self.poll_once()
                        finally:
                            conn.close()
                    except OSError as e:
                        if not self._pipe_server_active:
                            break
                        logger.debug("Pipe listener cycle error [%s]: %s", self.pipe_address, e)
                        time.sleep(0.05)
                    finally:
                        if listener is not None:
                            try:
                                listener.close()
                            except OSError as e:
                                logger.debug("Pipe listener close notice: %s", e)

            self._pipe_thread = threading.Thread(target=_listener_loop, daemon=True, name="AGY-PipeWatcher")
            self._pipe_thread.start()
            time.sleep(0.05)
            return True

    def stop_pipe_server(self) -> None:
        """停止后台 Named Pipe 监听线程并清理资源"""
        with self._pipe_lock:
            if not self._pipe_server_active:
                return
            self._pipe_server_active = False
            # 发送唤醒信号让 accept() 解除阻塞
            try:
                from multiprocessing.connection import Client
                conn = Client(self.pipe_address, family='AF_PIPE')
                conn.send({"event": "shutdown"})
                conn.close()
            except (OSError, FileNotFoundError) as e:
                logger.debug("Pipe shutdown client signal skipped: %s", e)

            if self._pipe_thread and self._pipe_thread.is_alive():
                self._pipe_thread.join(timeout=1.0)
            self._pipe_thread = None

    def is_pipe_server_running(self) -> bool:
        return self._pipe_server_active and self._pipe_thread is not None and self._pipe_thread.is_alive()

    def register_handler(self, intent: str, handler: Callable[[EnclaveArtifact], Any]) -> None:
        """注册特定 intent 的事件处理回调"""
        if intent == "*":
            self._wildcard_handlers.append(handler)
        else:
            if intent not in self._handlers:
                self._handlers[intent] = []
            self._handlers[intent].append(handler)

    def scan_unconsumed(self) -> List[EnclaveArtifact]:
        """扫描当前飞地目录及子目录 (intents/, channels/) 中所有未被归档消费的工件"""
        artifacts: List[EnclaveArtifact] = []
        if not self.bus_dir.exists():
            return artifacts

        candidate_files: List[Path] = []
        # 1. 顶层 bus/*.json
        candidate_files.extend([f for f in self.bus_dir.glob("*.json") if not f.is_dir() and not f.name.startswith(".")])

        # 2. 子目录 bus/intents/*.json (前朝遗留与跨工程工件常规投递区)
        intents_dir = self.bus_dir / "intents"
        if intents_dir.exists() and intents_dir.is_dir():
            candidate_files.extend([f for f in intents_dir.glob("*.json") if not f.is_dir() and not f.name.startswith(".")])

        # 3. 频道目录 bus/channels/*/*.json
        channels_dir = self.bus_dir / "channels"
        if channels_dir.exists() and channels_dir.is_dir():
            candidate_files.extend([f for f in channels_dir.glob("*/*.json") if not f.is_dir() and not f.name.startswith(".")])

        # 去重并按文件修改时间排序
        seen_paths = set()
        unique_files: List[Path] = []
        for cf in candidate_files:
            try:
                resolved = cf.resolve()
                if resolved not in seen_paths:
                    seen_paths.add(resolved)
                    unique_files.append(cf)
            except OSError:
                continue

        unique_files.sort(key=lambda p: p.stat().st_mtime)

        for f in unique_files:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    # 跳过 queue.json 等列表型索引文件
                    continue
                # 兼容新旧契约字段：intent / contract / channel
                intent_val = data.get("intent") or data.get("contract") or data.get("channel") or "unknown"
                caller_val = data.get("caller") or data.get("sender_app") or "anonymous"
                artifact = EnclaveArtifact(
                    path=f,
                    filename=f.name,
                    intent=intent_val,
                    caller=caller_val,
                    timestamp=data.get("timestamp", ""),
                    payload=data.get("payload", {})
                )
                artifacts.append(artifact)
            except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
                logger.warning("解析飞地工件失败 [%s]: %s", f.name, e)
                continue
        return artifacts

    def poll_once(self) -> int:
        """执行单次事件轮询与分发处理，返回成功处理并归档的事件数量"""
        artifacts = self.scan_unconsumed()
        handled_count = 0

        for art in artifacts:
            handlers = self._handlers.get(art.intent, []) + self._wildcard_handlers
            if not handlers:
                # 没有对应的监听器，暂时跳过
                continue

            success = True
            for h in handlers:
                try:
                    res = h(art)
                    if res is False:
                        success = False
                        break
                except Exception as e:
                    logger.error("处理飞地事件 [%s] 异常: %s", art.intent, e, exc_info=True)
                    success = False
                    break

            if success:
                # 消费成功，移动到归档目录 (防同名覆盖)
                target_archive = self.archive_dir / art.filename
                if target_archive.exists():
                    stem = Path(art.filename).stem
                    suffix = Path(art.filename).suffix
                    target_archive = self.archive_dir / f"{stem}_{int(time.time() * 1000)}{suffix}"
                try:
                    shutil.move(str(art.path), str(target_archive))
                    handled_count += 1
                except OSError as e:
                    logger.error("归档飞地工件失败 [%s]: %s", art.filename, e)

        return handled_count

    def watch(self, interval: float = 1.0, max_iterations: Optional[int] = None) -> None:
        """持续运行监听守护，结合命名管道低延迟唤醒与定时防漏兜底"""
        if self.enable_pipe:
            self.start_pipe_server()
        iterations = 0
        logger.info("飞地总线守护启动，监听目录: %s (管道唤醒: %s)", self.bus_dir, self.pipe_address if self.enable_pipe else "已禁用")
        try:
            while True:
                self.poll_once()
                iterations += 1
                if max_iterations is not None and iterations >= max_iterations:
                    break
                time.sleep(interval)
        except KeyboardInterrupt:
            logger.info("飞地总线守护收到停止信号，安全退出。")
        finally:
            if self.enable_pipe:
                self.stop_pipe_server()
