"""
Antigravity (AGY) Global Substrate Standard System API (苹果式统一系统 API)
为桌面所有业务 App (如《手打写作台》、《NovelCraftAI》、《配网基建》等) 提供系统级底座能力的即插即用引用：
- 快照与秒级回退：agy.snapshot(...) / agy.rollback(...)
- 物理测试与门禁：agy.verify(...) / agy.status(...)
- 跨模型协同与交接：agy.handover(...) / agy.advise(...)
- 全局飞地总线：agy.bus.emit(...)
"""
import os
import sys
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union, Callable

logger = logging.getLogger("agy")

# 引入构建器底层核心工业级基石
from agy_builder.substrate_paths import SubstratePaths
from agy_builder.snapshot_manager import SnapshotManager
from agy_builder.smoke_generator import SmokeGenerator
from agy_builder.gatekeeper import AGYGatekeeper
from agy_builder.model_orchestrator import ModelOrchestrator
from agy_builder.enclave_watcher import EnclaveWatcher, EnclaveArtifact
from agy_builder.doc_inspector import DocInspector
from agy_builder.doc_cataloger import DocCataloger, CatalogItem
from agy_builder.atomic_fs import atomic_write_json, atomic_write_text
from agy_builder.epistemic_verifier import EpistemicVerifier
from agy_builder.media_qa import MediaQAInspector
from agy_builder.expert_engine import (
    AssetFingerprinter,
    ExpertRegistry,
    ComplexityGate,
    DeliberationEngine,
    LessonsLearnedFeed
)

from agy_builder import fast_json
from agy_builder import dashboard_generator
from agy_builder.computer_use_bridge import (
    ComputerUseBridge,
    ScreenViewport,
    GeminiAction,
    MCPToolCall
)
from agy_builder.checkpointer import IncrementalCheckpointer
from agy_builder.retro_engine import RetroEngine
from agy_builder.lean_gates import (
    TruthSource,
    LeanProjectTriager,
    InstitutionalRuleGate,
    DynamicStoryStateLedger,
    CreativeFreedomAuditor,
)

_paths = SubstratePaths()
media_qa = MediaQAInspector
expert_engine = DeliberationEngine
doc_cataloger = DocCataloger
_doc_cataloger_instance = DocCataloger()
_checkpointer_instance = IncrementalCheckpointer()
checkpointer = _checkpointer_instance



class _EnclaveBusAPI:
    """系统级全局数据飞地总线 (类似 iOS App Groups / XPC 消息管道)"""

    def __init__(self, bus_dir: Optional[Path] = None, pipe_address: Optional[str] = None):
        self._custom_bus_dir = Path(bus_dir) if bus_dir else None
        self.pipe_address = pipe_address
        self._watcher = None

    @property
    def bus_dir(self) -> Path:
        p = self._custom_bus_dir if self._custom_bus_dir else _paths.bus_dir
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def _active_watcher(self) -> EnclaveWatcher:
        if self._watcher is None or self._watcher.bus_dir != self.bus_dir:
            self._watcher = EnclaveWatcher(bus_dir=self.bus_dir, pipe_address=self.pipe_address)
        return self._watcher

    def emit(self, intent: str, payload: Dict[str, Any], caller: str = "app") -> Path:
        """向系统飞地投递强类型 Intent 工件 (原子落盘防并发冲突，并发送命名管道低延迟唤醒信号)"""
        import time
        import uuid
        ts = int(time.time() * 1000)
        nonce = uuid.uuid4().hex[:6]
        safe_intent = intent.replace(".", "_").replace("/", "_")
        filename = f"{ts}_{nonce}_{caller}_{safe_intent}.json"
        target_path = self.bus_dir / filename
        data = {
            "intent": intent,
            "caller": caller,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "payload": payload
        }
        try:
            atomic_write_json(target_path, data)
        except OSError as e:
            logger.error("向全局飞地写入工件失败 [%s]: %s", target_path, e)
            raise

        # 尝试通过命名管道发送低延迟唤醒信号 (毫秒级 IPC)
        from agy_builder.enclave_watcher import notify_pipe, DEFAULT_PIPE_ADDRESS
        pipe_target = self.pipe_address or DEFAULT_PIPE_ADDRESS
        notify_pipe(pipe_target, {"event": "emit", "intent": intent, "path": str(target_path), "caller": caller})

        return target_path

    def ping(self, pipe_address: Optional[str] = None) -> bool:
        """探测飞地命名管道服务端是否在线"""
        import time
        from agy_builder.enclave_watcher import notify_pipe, DEFAULT_PIPE_ADDRESS
        pipe_target = pipe_address or self.pipe_address or DEFAULT_PIPE_ADDRESS
        return notify_pipe(pipe_target, {"event": "ping", "timestamp": time.time()})

    def fetch(self, intent: Optional[str] = None, caller: Optional[str] = None, unconsumed_only: bool = True) -> List[Dict[str, Any]]:
        """拉取飞地工件列表"""
        artifacts = self._active_watcher.scan_unconsumed()
        results = []
        for art in artifacts:
            if intent and art.intent != intent:
                continue
            if caller and art.caller != caller:
                continue
            results.append(art.to_dict())
        return results

    def consume(self, intent: str, handler: Any, archive: bool = True) -> int:
        """消费指定 intent 的飞地事件，支持归档"""
        artifacts = self._active_watcher.scan_unconsumed()
        count = 0
        import shutil
        for art in artifacts:
            if art.intent == intent:
                try:
                    res = handler(art.to_dict())
                    if res is not False and archive:
                        target = self._active_watcher.archive_dir / art.filename
                        shutil.move(str(art.path), str(target))
                        count += 1
                except Exception as e:
                    logger.error("消费飞地工件失败 [%s]: %s", art.filename, e)
        return count


# 实例化单例总线
bus = _EnclaveBusAPI()
_doc_inspector = DocInspector()


class SessionStatusResult(dict):
    """会话物理状态结果对象，提供便捷属性与判断方法"""
    
    @property
    def level(self) -> str:
        return self.get("level", "GREEN")

    @property
    def status_text(self) -> str:
        return self.get("status", "HEALTHY")

    def is_critical(self) -> bool:
        return self.level == "RED_MELTDOWN"

    def is_warning(self) -> bool:
        return self.level in ("YELLOW_WARNING", "RED_MELTDOWN")


def snapshot(description: str, project_path: Optional[str] = None, trigger: str = "manual") -> Dict[str, Any]:
    """
    【苹果级系统 API】一键捕获物理安全快照并保全当前版本现场
    使用方式:
        import agy
        agy.snapshot("阶段性大纲确立")
    """
    target = project_path or str(Path.cwd().resolve())
    res = SnapshotManager.create_snapshot(target, description, trigger=trigger)
    res["status"] = "success"
    return res


def rollback(snapshot_id: str, project_path: Optional[str] = None) -> Dict[str, Any]:
    """【苹果级系统 API】将工程秒级回退至指定历史快照"""
    target = project_path or str(Path.cwd().resolve())
    return SnapshotManager.restore_snapshot(target, snapshot_id)


def list_snapshots(project_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """【苹果级系统 API】获取工程的所有历史安全快照列表"""
    target = project_path or str(Path.cwd().resolve())
    return SnapshotManager.list_snapshots(target)


def prune_snapshots(keep: int = 5, project_path: Optional[str] = None) -> int:
    """【苹果级系统 API】清理历史快照，保留最近 keep 个快照，释放磁盘空间"""
    target = project_path or str(Path.cwd().resolve())
    return SnapshotManager.prune_snapshots(target, keep=keep)


def prune_fleet(fleet_dir: Optional[Union[str, Path]] = None, keep: int = 5, dry_run: bool = False) -> Dict[str, Any]:
    """
    【苹果级系统 API】全域批量无损裁剪超量历史快照 (GC 巡航调度)
    使用方式:
        import agy
        res = agy.prune_fleet(keep=5, dry_run=True)
    """
    return SnapshotManager.prune_fleet(fleet_dir=fleet_dir, keep=keep, dry_run=dry_run)


def verify(target_path: Optional[str] = None, test_file: Optional[str] = None) -> Dict[str, Any]:
    """
    【苹果级系统 API】执行真机物理冒烟测试，生成防伪满绿通行徽章
    使用方式:
        import agy
        res = agy.verify()
        print(res["badge"])
    """
    p = Path(target_path).resolve() if target_path else Path.cwd().resolve()
    t_file = Path(test_file).resolve() if test_file else None
    if not (p / "tests").exists():
        SmokeGenerator.generate_smoke_test(p)
    gk = AGYGatekeeper(workspace_dir=p)
    res = gk.run_smoke_verification(str(t_file) if t_file else None)
    res["passed"] = res.get("success", False)
    return res


def status(workspace_dir: Optional[str] = None) -> SessionStatusResult:
    """
    【苹果级系统 API】探测当前会话物理多维健康状态与 Token 能耗
    使用方式:
        import agy
        s = agy.status()
        if s.is_critical():
            print("触发熔断红线！")
    """
    w_dir = Path(workspace_dir).resolve() if workspace_dir else Path.cwd().resolve()
    gk = AGYGatekeeper(workspace_dir=w_dir)
    res = gk.get_latest_session_metrics()
    return SessionStatusResult(res)


def handover(model: str = "claude", 
             focus: str = "常规开发推进", 
             target_file: str = "", 
             instruction: str = "",
             workspace_dir: Optional[str] = None) -> Dict[str, Any]:
    """
    【苹果级系统 API】一键生成跨模型无损流转工件并同步至系统剪贴板与全局飞地
    使用方式:
        import agy
        agy.handover(model="claude", focus="黄金三章去AI味")
    """
    w_dir = Path(workspace_dir).resolve() if workspace_dir else Path.cwd().resolve()
    gk = AGYGatekeeper(workspace_dir=w_dir)
    return gk.run_handover(
        target_model=model,
        user_focus=focus,
        target_file=target_file,
        user_instruction=instruction
    )


def receive(payload: Optional[str] = None, auto_verify: bool = True, project_path: Optional[str] = None) -> Dict[str, Any]:
    """
    【苹果级系统 API】接收 Claude 润色完成的工件，原子合入并自动跑测
    使用方式:
        import agy
        res = agy.receive()  # 自动从剪贴板或飞地拉取并合入跑测
    """
    target = project_path or str(Path.cwd().resolve())
    return AGYGatekeeper.receive_handover(project_path=target, handover_payload=payload, auto_verify=auto_verify)


def list_sessions(limit: int = 15, project: Optional[str] = None) -> List[Dict[str, Any]]:
    """【苹果级系统 API】列出历史会话索引表 (带首问意图、Token 消耗、项目归属)"""
    gk = AGYGatekeeper()
    return gk.list_sessions(limit=limit, project=project)

sessions = list_sessions


def archive_session(project: Union[str, Path] = "current", cid: Optional[str] = None, summary: str = "", gate_badge: str = "🟢 PASS") -> Dict[str, Any]:
    """【苹果级系统 API】将当前或指定会话交接记录归档至工程 SESSION_HISTORY.md"""
    gk = AGYGatekeeper()
    return gk.archive_session(target=str(project), cid=cid, summary=summary, gate_badge=gate_badge)


def compact_state(project: Union[str, Path] = "current", keep: int = 3) -> Dict[str, Any]:
    """【苹果级系统 API】执行 STATE.md 滚动窗口瘦身，将陈旧里程碑剥离至 CHANGELOG.md"""
    gk = AGYGatekeeper()
    return gk.compact_state(target=str(project), keep=keep)


def compact_fleet(fleet_dir: Optional[Union[str, Path]] = None, keep: int = 3, dry_run: bool = False) -> Dict[str, Any]:
    """【苹果级系统 API】全域批量巡航瘦身所有桌面应用，统一铺装 JIT 规约路由与 CHANGELOG/SESSION_HISTORY"""
    gk = AGYGatekeeper()
    return gk.compact_fleet(fleet_dir=fleet_dir, keep=keep, dry_run=dry_run)


def checkpoint(thread_id: str, state: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None) -> str:
    """
    【苹果级系统 API】增量状态断点续存 (对标 LangGraph Checkpointer)
    保存状态快照至 SQLite WAL，解决长程多轮会话状态漂移与重开丢失上下文问题。
    使用方式:
        import agy
        cp_id = agy.checkpoint("novel_arc_1", {"chapter": 15, "foreshadows": ["玉佩伏笔"]})
    """
    return _checkpointer_instance.put(thread_id=thread_id, state=state, metadata=metadata)


def restore(thread_id: str, checkpoint_id: str = "latest") -> Optional[Dict[str, Any]]:
    """
    【苹果级系统 API】增量断点回溯与时间旅行 (对标 LangGraph Checkpointer)
    检索并恢复指定断点的强类型状态。
    使用方式:
        import agy
        state_data = agy.restore("novel_arc_1", checkpoint_id="latest")
    """
    return _checkpointer_instance.get(thread_id=thread_id, checkpoint_id=checkpoint_id)


def list_checkpoints(thread_id: str, limit: int = 20) -> List[Dict[str, Any]]:
    """【苹果级系统 API】查看指定任务链路的历史断点演进时间线"""
    return _checkpointer_instance.list_history(thread_id=thread_id, limit=limit)


def submit_gap(title: str, description: str, category: str = "功能缺失", severity: str = "MEDIUM", trigger: str = "运行时发现", workaround: str = "", project_path: Optional[str] = None) -> Dict[str, Any]:
    """
    【苹果级系统 API】提交使用中发现的功能不全或体验摩擦痛点 (Gap Signal)
    同时原子写入工程本地 .agents/gap_signals.jsonl 并通过飞地总线广播至 os.feedback.gap。
    使用方式:
        import agy
        agy.submit_gap("伏笔冲突检查缺失", "第15章与第3章设定冲突，缺少自动断点校验", severity="HIGH")
    """
    p = Path(project_path).resolve() if project_path else Path.cwd().resolve()
    engine = RetroEngine(str(p))
    payload = {
        "title": title,
        "description": description,
        "category": category,
        "severity": severity,
        "trigger": trigger,
        "workaround": workaround
    }
    local_file = engine.capture_gap_signal(payload)
    bus_path = bus.emit("os.feedback.gap", {**payload, "project_name": p.name, "project_path": str(p)}, caller=p.name)
    return {
        "success": True,
        "local_file": str(local_file),
        "bus_file": str(bus_path),
        "title": title
    }


def retro(project_path: Optional[str] = None, hours: int = 48, save_artifact: bool = True) -> Dict[str, Any]:
    """
    【苹果级系统 API】执行阶段性使用复盘与 GitHub 开源对标
    扫描日志、STATE.md 与痛点信号，逆向提取工程原语并对标 GitHub 顶级高星开源项目。
    使用方式:
        import agy
        report = agy.retro()
    """
    p = Path(project_path).resolve() if project_path else Path.cwd().resolve()
    engine = RetroEngine(str(p))
    return engine.run_retrospective(hours=hours, save_artifact=save_artifact)


def dashboard(output_path: Optional[Union[str, Path]] = None, open_browser: bool = False) -> Path:
    """
    【苹果级系统 API】生成全域应用矩阵自包含交互式 HTML 大盘 (单文件离线零端口占用)
    使用方式:
        import agy
        dash_path = agy.dashboard(open_browser=True)
    """
    out = Path(output_path) if output_path else None
    return dashboard_generator.generate(output_path=out, open_browser=open_browser)


def patrol(fleet_dir: Optional[Union[str, Path]] = None, auto_register_todo: bool = False) -> Dict[str, Any]:
    """【苹果级系统 API】运行全域巡航医生深度体检 (检测 SQLite 损坏、死信与未决崩溃)"""
    from agy_builder.fleet_patrol import FleetPatrol
    doctor = FleetPatrol(fleet_dir=Path(fleet_dir) if fleet_dir else None)
    return doctor.patrol(auto_register_todo=auto_register_todo)


def enable_crash_sentry(app_name: str = "app") -> None:
    """【苹果级系统 API】安装全局未捕获异常黑匣子拦截器 (sys.excepthook)"""
    from agy_builder.telemetry_sentry import CrashTelemetrySentry
    CrashTelemetrySentry.install_hook(app_name=app_name)


def crashes(app_name: Optional[str] = None) -> List[Dict[str, Any]]:
    """【苹果级系统 API】查询未决的运行时崩溃指纹清单"""
    from agy_builder.telemetry_sentry import CrashTelemetrySentry
    return CrashTelemetrySentry.list_crashes(app_name=app_name)


def clear_crashes(fingerprint: Optional[str] = None) -> int:
    """【苹果级系统 API】清除已解决的崩溃工件"""
    from agy_builder.telemetry_sentry import CrashTelemetrySentry
    return CrashTelemetrySentry.clear_crashes(fingerprint=fingerprint)


def clean_dead_letters(max_age_hours: int = 24) -> int:
    """【苹果级系统 API】清理飞地总线中超过指定时长的死信工件 (DLQ)"""
    from agy_builder.fleet_patrol import clean_dead_letters as _clean_dlq
    return _clean_dlq(max_age_hours=max_age_hours)




def inspect_doc(file_path: Union[str, Path]) -> Dict[str, Any]:
    """【苹果级系统 API】离线大文档体量与大纲体检探针，贯彻 TOKEN_GUARD 铁律"""
    return _doc_inspector.inspect(file_path)


def convert_doc_to_markdown(
    file_path: Union[str, Path],
    output_path: Optional[Union[str, Path]] = None,
    max_inline_bytes: int = 8800,
) -> Dict[str, Any]:
    """【苹果级系统 API】只读离线将 Office/PDF 文档转为 Markdown（带内联字节预算保护，严禁修改原件）"""
    return _doc_inspector.convert_to_markdown(
        file_path,
        output_path=output_path,
        max_inline_bytes=max_inline_bytes,
    )


def inspect_code_outlines(
    file_paths: Union[str, Path, List[Union[str, Path]]],
    max_chars: int = 8800,
) -> Dict[str, Any]:
    """【苹果级系统 API】批量提取多语言代码符号与行号大纲（<=8.8KB 内联安全水位），杜绝大文件盲读"""
    return _doc_inspector.inspect_code_outlines(file_paths, max_chars=max_chars)


def extract_doc_slice(file_path: Union[str, Path], 
                      start_line: Optional[int] = None, 
                      end_line: Optional[int] = None, 
                      chapter_title: Optional[str] = None,
                      keyword: Optional[str] = None,
                      max_chars: int = 2000) -> Dict[str, Any]:
    """【苹果级系统 API】离线抽取文档安全切片，带字符熔断截断保护"""
    return _doc_inspector.extract_slice(
        file_path, 
        start_line=start_line, 
        end_line=end_line, 
        chapter_title=chapter_title,
        keyword=keyword,
        max_chars=max_chars
    )


def diff_docs(file_a: Union[str, Path], file_b: Union[str, Path], max_diff_samples: int = 10) -> Dict[str, Any]:
    """【苹果级系统 API】离线大文档轻量比对摘要，严禁 dump 全文"""
    return _doc_inspector.diff_summary(file_a, file_b, max_diff_samples=max_diff_samples)


def stream_doc_chunks(file_path: Union[str, Path],
                      by_chapter: bool = False,
                      chunk_size: int = 1500,
                      overlap: int = 100):
    """【苹果级系统 API】流式迭代大文档切片，内存零驻留，杜绝 Token 爆炸"""
    return _doc_inspector.stream_chunks(file_path, by_chapter=by_chapter, chunk_size=chunk_size, overlap=overlap)


def dispatch_doc_slice(file_path: Union[str, Path],
                       by_chapter: bool = True,
                       chunk_size: int = 1500,
                       overlap: int = 100,
                       caller: str = "app",
                       domain: str = "general") -> Dict[str, Any]:
    """【苹果级系统 API】将大文档切片任务分发至飞地缓存并广播 doc.slice_ready 事件"""
    return _doc_inspector.dispatch_enclave_slice(
        file_path,
        by_chapter=by_chapter,
        chunk_size=chunk_size,
        overlap=overlap,
        caller=caller,
        domain=domain
    )


def fetch_doc_slices(task_id_or_path: Union[str, Path]) -> List[Dict[str, Any]]:
    """【苹果级系统 API】从飞地获取切片任务的结构化切片列表"""
    return _doc_inspector.fetch_slices(task_id_or_path)


def get_doc_chunk(manifest_or_task_id: Union[str, Path], chunk_index: int) -> Optional[Dict[str, Any]]:
    """【苹果级系统 API】按需单一切片精确读取"""
    return _doc_inspector.get_chunk(manifest_or_task_id, chunk_index)


def catalog_docs(directory: Union[str, Path], 
                 output_dir: Optional[Union[str, Path]] = None,
                 export_excel: bool = True,
                 custom_categories: Optional[Dict[str, List[str]]] = None,
                 scan_extensions: Optional[List[str]] = None,
                 use_cache: bool = True,
                 max_workers: Optional[int] = None) -> Dict[str, Any]:
    """
    【苹果级系统 API】海量离线文档库全景编目与指纹穿透探针 (0-Token 纯本地执行)
    支持多层目录递归扫描、多格式文档(PDF文字流/扫描件识别、Word DOCX/DOC、TXT/MD)、
    自动提取国家/行业标准代号、书名号全称、领域分类，并导出 Manifest JSON 与 Excel/CSV 台账。
    【工业级四重增强】：增量差量缓存 (use_cache)、多线程并发管道 (max_workers)、标准版本时效仲裁、相关度加权检索。
    使用方式:
        import agy
        catalog = agy.catalog_docs(r"E:\制度规范24.2.1", export_excel=True, use_cache=True)
        print(catalog["summary"])
    """
    return _doc_cataloger_instance.catalog(
        directory=directory,
        output_dir=output_dir,
        export_excel=export_excel,
        custom_categories=custom_categories,
        scan_extensions=scan_extensions,
        use_cache=use_cache,
        max_workers=max_workers
    )


# 便捷扫描别名
scan_docs = catalog_docs
scan = catalog_docs


def search_catalog(manifest_or_path: Union[str, Path, Dict[str, Any]], 
                   query: Optional[str] = None,
                   category: Optional[str] = None,
                   standard_code: Optional[str] = None,
                   is_scanned: Optional[bool] = None) -> List[Dict[str, Any]]:
    """
    【苹果级系统 API】在已编目的文档清单中毫秒级检索匹配条目
    使用方式:
        import agy
        results = agy.search_catalog("artifacts/doc_catalog_manifest.json", query="卡盘")
    """
    return _doc_cataloger_instance.search_catalog(
        manifest_or_path=manifest_or_path,
        query=query,
        category=category,
        standard_code=standard_code,
        is_scanned=is_scanned
    )


def read_catalog_doc(item_or_path: Union[str, Path, Dict[str, Any]], 
                     base_dir: Optional[Union[str, Path]] = None, 
                     max_chars: int = 2000) -> Dict[str, Any]:
    """
    【苹果级系统 API】凭编目指针按需安全直读文档切片 (带字符熔断截断保护)
    支持传入物理绝对路径、相对路径 (配合 base_dir) 或直接传入检索出的 item 字典对象。
    使用方式:
        import agy
        slice_data = agy.read_catalog_doc(results[0], base_dir=r"E:\制度规范24.2.1")
        print(slice_data["text"])
    """
    return _doc_cataloger_instance.read_slice(item_or_path, base_dir=base_dir, max_chars=max_chars)


def scout(query: str, limit: int = 3, detailed: bool = False) -> Dict[str, Any]:
    """
    【苹果级系统 API】公开开源生态与 GitHub 深度演进考古探针
    支持从全球开源生态中检索优质架构、Stars、踩坑经验与反爆装甲。
    使用方式:
        import agy
        res = agy.scout("小说创作 AI 工作流")
        for item in res.get("candidates", []):
            print(item["name"], item["stars"], item["html_url"])
    """
    gk = AGYGatekeeper()
    if detailed:
        return gk.scout.analyze_and_propose(query)
    return gk.run_scout(query, limit=limit)


class AppAdapter:
    """
    反重力业务应用自适应统一接入器 (Domain App Adapter)
    让业务 App 既能享受全局底座基石能力，又能完全保持自身业务特色与私有化扩展：
    - 零侵入绑定：自动推断或显式声明工程上下文
    - 自身适配器：通过 @app.on_verify / @app.custom_check 注入领域私有断言 (去AI味、电力安规、知识切片)
    - 状态与生命周期闭环：app.snapshot() / app.verify() / app.handover()
    - 专属总线收发：app.emit(intent, payload) / app.subscribe(intent, handler)
    """

    def __init__(self, name: Optional[str] = None, project_dir: Optional[Union[str, Path]] = None, category: str = "general"):
        self.project_dir = Path(project_dir).resolve() if project_dir else Path.cwd().resolve()
        self.name = name or self.project_dir.name
        self.category = category
        self._custom_verifiers: List[Callable[[], Any]] = []

    def on_verify(self, fn: Callable[[], Any]) -> Callable[[], Any]:
        """装饰器：注册应用专属的领域测试/合规校验逻辑"""
        self._custom_verifiers.append(fn)
        return fn

    def _load_local_adapter(self):
        """自动发现并动态加载工程本地的 src/app_adapter.py 或 app_adapter.py"""
        for cand in [self.project_dir / "src" / "app_adapter.py", self.project_dir / "app_adapter.py"]:
            if cand.exists():
                try:
                    import importlib.util
                    safe_mod_name = f"local_app_adapter_{self.name.replace('-', '_')}"
                    spec = importlib.util.spec_from_file_location(safe_mod_name, cand)
                    if spec and spec.loader:
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        if hasattr(mod, "app") and hasattr(mod.app, "_custom_verifiers"):
                            for v in mod.app._custom_verifiers:
                                if v not in self._custom_verifiers:
                                    self._custom_verifiers.append(v)
                except Exception as e:
                    logger.debug("自动发现并加载本地适配器失败 [%s]: %s", cand, e)
                break

    def verify(self, include_domain_checks: bool = True) -> Dict[str, Any]:
        """执行系统冒烟测试，并聚合当前应用专属的领域检查"""
        if include_domain_checks and not self._custom_verifiers:
            self._load_local_adapter()

        base_res = verify(target_path=str(self.project_dir))
        if not include_domain_checks or not self._custom_verifiers:
            return base_res

        domain_results = []
        domain_passed = True
        for fn in self._custom_verifiers:
            try:
                res = fn()
                if res is False:
                    domain_passed = False
                    domain_results.append({"name": fn.__name__, "passed": False, "error": "领域断言返回失败 (False)"})
                else:
                    domain_results.append({"name": fn.__name__, "passed": True, "detail": res})
            except Exception as e:
                domain_passed = False
                domain_results.append({"name": fn.__name__, "passed": False, "error": str(e)})

        base_res["domain_checks"] = domain_results
        base_res["domain_passed"] = domain_passed
        if not domain_passed:
            base_res["passed"] = False
            base_res["badge"] = f"> 🔴 **[DOMAIN CHECK FAILED]** 《{self.name}》专属领域核验未通过，请自愈检查"
        elif base_res.get("passed"):
            base_res["badge"] += f" | 领域专属核验 {len(domain_results)} 项全通"
        return base_res

    def snapshot(self, description: str, trigger: str = "app") -> Dict[str, Any]:
        """为当前应用快速捕获快照"""
        return snapshot(description=description, project_path=str(self.project_dir), trigger=trigger)

    def rollback(self, snapshot_id: str) -> Dict[str, Any]:
        """将当前应用秒级回退至指定历史快照"""
        return rollback(snapshot_id=snapshot_id, project_path=str(self.project_dir))

    def list_snapshots(self) -> List[Dict[str, Any]]:
        """获取当前应用的历史快照列表"""
        return list_snapshots(project_path=str(self.project_dir))

    def status(self) -> SessionStatusResult:
        """获取当前应用会话健康度"""
        return status(workspace_dir=str(self.project_dir))

    def emit(self, intent: str, payload: Dict[str, Any]) -> Path:
        """以当前应用名称为 caller 发送飞地消息"""
        return bus.emit(intent=intent, payload=payload, caller=self.name)

    def subscribe(self, intent: str, handler: Callable[[Dict[str, Any]], Any], archive: bool = True) -> int:
        """消费当前应用关心的飞地消息"""
        return bus.consume(intent=intent, handler=handler, archive=archive)

    def handover(self, model: str = "claude", focus: str = "领域业务精修", instruction: str = "") -> Dict[str, Any]:
        """为当前应用生成跨模型接力工件"""
        return handover(model=model, focus=focus, instruction=instruction, workspace_dir=str(self.project_dir))

    def scout(self, query: str, limit: int = 3, detailed: bool = False) -> Dict[str, Any]:
        """以当前应用为上下文执行 GitHub / 开源演进考古探针"""
        return scout(query=query, limit=limit, detailed=detailed)

    def prune_snapshots(self, keep: int = 5) -> int:
        """清理当前应用的历史快照"""
        return prune_snapshots(keep=keep, project_path=str(self.project_dir))

    def receive(self, payload: Optional[str] = None, auto_verify: bool = True) -> Dict[str, Any]:
        """接收当前应用润色工件并合入跑测"""
        return receive(payload=payload, auto_verify=auto_verify, project_path=str(self.project_dir))

    def dispatch_doc_slice(self,
                           file_path: Union[str, Path],
                           domain: str = "general",
                           window_size: int = 1200,
                           overlap: int = 100,
                           by_chapter: bool = False) -> Dict[str, Any]:
        """为当前应用派发大文档离线切片并向飞地广播 doc.slice_ready 事件"""
        return _doc_inspector.dispatch_enclave_slice(
            file_path=file_path,
            by_chapter=by_chapter,
            chunk_size=window_size,
            overlap=overlap,
            caller=self.name,
            domain=domain
        )

    def fetch_doc_slices(self, task_id_or_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """从飞地总线获取切片任务的结构化切片列表"""
        return _doc_inspector.fetch_slices(task_id_or_path)

    def query_knowledge(self, query_text: str, domain: str = "*", top_k: int = 3) -> Dict[str, Any]:
        """向《文档认知中枢》发起知识切片检索并回传结构化结果"""
        payload = {
            "query_text": query_text,
            "requester_app": self.name,
            "domain": domain,
            "top_k": top_k
        }
        intent_file = self.emit(intent="knowledge.query", payload=payload)
        return {
            "status": "emitted",
            "query_text": query_text,
            "domain": domain,
            "intent_file": str(intent_file)
        }

    @property
    def manifest_path(self) -> Path:
        return self.project_dir / ".agents" / "template_manifest.json"

    @property
    def version(self) -> str:
        """获取当前应用的业务版本 (优先读取 template_manifest.json 的 app_version，默认 1.0.0)"""
        m_file = self.manifest_path
        if m_file.exists():
            try:
                with open(m_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if "app_version" in data and data["app_version"]:
                        return str(data["app_version"])
            except Exception as e:
                logger.warning("读取应用清单版本失败 [%s]: %s", m_file, e)
        return "1.0.0"

    def set_version(self, new_version: str) -> str:
        """设置业务应用版本并原子持久化至 template_manifest.json"""
        import time
        m_file = self.manifest_path
        m_file.parent.mkdir(parents=True, exist_ok=True)
        data = {}
        if m_file.exists():
            try:
                with open(m_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                logger.warning("解析应用清单失败，重置为新结构 [%s]: %s", m_file, e)
                data = {}
        data["app_version"] = str(new_version)
        data["last_synced_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        atomic_write_json(m_file, data)
        return str(new_version)

    def bump_version(self, part: str = "patch") -> str:
        """语义化递增应用版本 (part 支持: patch, minor, major)"""
        import re
        cur = self.version
        m = re.match(r"^(\d+)\.(\d+)\.(\d+)", cur)
        if m:
            major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            major, minor, patch = 1, 0, 0

        if part == "major":
            major += 1
            minor = 0
            patch = 0
        elif part == "minor":
            minor += 1
            patch = 0
        else:
            patch += 1

        new_v = f"{major}.{minor}.{patch}"
        return self.set_version(new_v)

    def upgrade(self,
                description: str = "应用代码化自升级",
                action_fn: Optional[Callable[[], Any]] = None,
                bump: Optional[str] = "patch",
                target_version: Optional[str] = None,
                auto_rollback: bool = True) -> Dict[str, Any]:
        """
        【反重力六阶硬工序代码化自升级引擎】
        工序闭环：
        1. SNAPSHOT: 强制自动前置安全快照；
        2. ACTION: 执行代码化迁移或升级扩展逻辑；
        3. VERSION: 递增并同步版本号 (SemVer)；
        4. VERIFY: 终端真实执行物理冒烟与领域测试门禁；
        5. GATE:
           - 若通过：生成里程碑快照，返回成功；
           - 若失败：捕获现场，若启用 auto_rollback 则原子回退至前置快照，保全工程零受损！
        """
        logger.info("开始执行《%s》代码化自升级: %s", self.name, description)
        pre_snap = self.snapshot(f"自升级前安全快照: {description}", trigger="pre_upgrade")
        pre_snap_id = pre_snap.get("snapshot_id", "")
        old_version = self.version

        action_error = None
        action_result = None

        if action_fn is not None:
            try:
                action_result = action_fn()
            except Exception as e:
                action_error = str(e)
                logger.error("《%s》自升级动作执行失败: %s", self.name, e)

        new_version = old_version
        if action_error is None:
            if target_version:
                new_version = self.set_version(target_version)
            elif bump:
                new_version = self.bump_version(bump)

        verify_res = {}
        gate_passed = False
        if action_error is None:
            try:
                verify_res = self.verify()
                gate_passed = bool(verify_res.get("passed", False))
            except Exception as e:
                action_error = f"验证门禁执行异常: {e}"
                gate_passed = False
        else:
            gate_passed = False

        if gate_passed:
            post_snap = self.snapshot(f"自升级完成里程碑快照: {description} (v{new_version})", trigger="post_upgrade")
            return {
                "success": True,
                "app_name": self.name,
                "old_version": old_version,
                "new_version": new_version,
                "pre_snapshot_id": pre_snap_id,
                "post_snapshot_id": post_snap.get("snapshot_id", ""),
                "action_result": action_result,
                "verify": verify_res,
                "badge": verify_res.get("badge", "")
            }
        else:
            err_msg = action_error or verify_res.get("badge") or "物理冒烟门禁未通过"
            rollback_res = None
            if auto_rollback and pre_snap_id:
                logger.warning("《%s》自升级门禁未通过，正在触发物理原子回退...", self.name)
                rollback_res = rollback(pre_snap_id, project_path=str(self.project_dir))
                self.set_version(old_version)

            return {
                "success": False,
                "app_name": self.name,
                "error": err_msg,
                "rolled_back": bool(auto_rollback and pre_snap_id),
                "rollback_details": rollback_res,
                "pre_snapshot_id": pre_snap_id,
                "verify": verify_res
            }

    def add_feature(self, name: str, category: str = "tool", description: str = "") -> Dict[str, Any]:
        """
        【功能生命周期代码化 (Feature as Code)】
        自动生成功能模块骨架、配套单元测试、在清单中注册并同步冒烟测试
        """
        target_dir = self.project_dir
        if (self.project_dir / "工具").exists():
            target_dir = self.project_dir / "工具"
        elif (self.project_dir / "src").exists():
            target_dir = self.project_dir / "src"
        elif category == "tool":
            target_dir = self.project_dir / "tools"
        target_dir.mkdir(parents=True, exist_ok=True)

        safe_name = name.replace("-", "_").lower()
        module_file = target_dir / f"{safe_name}.py"
        class_name = "".join(part.capitalize() for part in safe_name.split("_"))

        module_code = f'''# -*- coding: utf-8 -*-
"""
{description or f"{self.name} - {name} 业务功能模块"}
自动生成代码化功能组件骨架
"""
import sys
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class {class_name}:
    """{description or name} 核心引擎实现"""

    def __init__(self, workspace_dir: str = None):
        self.workspace_dir = Path(workspace_dir) if workspace_dir else Path.cwd()

    def run(self, *args, **kwargs) -> bool:
        logger.info("正在执行功能 [%s]...", "{safe_name}")
        return True


def main():
    engine = {class_name}()
    return engine.run()


if __name__ == "__main__":
    main()
'''
        module_file.write_text(module_code, encoding="utf-8")

        # 生成配套单元测试
        tests_dir = self.project_dir / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        test_file = tests_dir / f"test_{safe_name}.py"
        test_code = f'''# -*- coding: utf-8 -*-
"""
{class_name} 自动化单元测试套件 (Feature as Code 配套测试)
"""
import unittest
import sys
import importlib
from pathlib import Path

class Test{class_name}(unittest.TestCase):
    def test_01_feature_initialization_and_run(self):
        """测试功能模块真实导入、核心类存活与入口执行 (拒绝形式主义假测试)"""
        proj_root = Path(__file__).resolve().parent.parent
        target_path = Path(r"{module_file.resolve()}").parent
        for p in [str(proj_root), str(target_path)]:
            if p not in sys.path:
                sys.path.insert(0, p)

        try:
            mod = importlib.import_module("{safe_name}")
        except ModuleNotFoundError:
            import importlib.util
            spec = importlib.util.spec_from_file_location("{safe_name}", r"{module_file.resolve()}")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

        self.assertTrue(hasattr(mod, "{class_name}"), f"模块中未找到核心类 {class_name}")
        cls = getattr(mod, "{class_name}")
        instance = cls()
        res = instance.run()
        self.assertIsNotNone(res, "核心入口 run() 执行结果不应为空")

if __name__ == "__main__":
    unittest.main()
'''
        test_file.write_text(test_code, encoding="utf-8")

        # 在 template_manifest.json 中登记
        manifest_file = self.manifest_path
        m_data = {}
        if manifest_file.exists():
            try:
                with open(manifest_file, "r", encoding="utf-8") as f:
                    m_data = json.load(f)
            except Exception:
                m_data = {}
        features = m_data.get("installed_features", [])
        if not any(f.get("name") == safe_name for f in features):
            import time
            features.append({
                "name": safe_name,
                "category": category,
                "description": description,
                "module_path": str(module_file.relative_to(self.project_dir)).replace("\\\\", "/"),
                "test_path": str(test_file.relative_to(self.project_dir)).replace("\\\\", "/"),
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
            })
            m_data["installed_features"] = features
            atomic_write_json(manifest_file, m_data)

        # 同步冒烟测试
        self.sync_smoke()

        return {
            "success": True,
            "feature_name": safe_name,
            "module_path": str(module_file),
            "test_path": str(test_file)
        }

    def update_state(self, focus: Optional[str] = None, mark_done: Optional[str] = None, add_todo: Optional[str] = None) -> Dict[str, Any]:
        """
        【状态与交接看板代码化 (State as Code)】
        原子维护 STATE.md，自动对齐时间戳、焦点行与待办看板
        """
        state_file = self.project_dir / "STATE.md"
        if not state_file.exists():
            return {"success": False, "error": "STATE.md 不存在"}

        try:
            content = state_file.read_text(encoding="utf-8")
            import re, time

            # 更新焦点
            if focus:
                focus_pattern = r"## 🎯 当前核心推进焦点 \(Active Focus\)\n(?:`[^`\n]+`|[^\n]+)"
                replacement = f"## 🎯 当前核心推进焦点 (Active Focus)\n`{focus}`"
                content = re.sub(focus_pattern, replacement, content)

            # 更新已完成里程碑
            if mark_done:
                if "### ✅ 已达成里程碑" in content:
                    todo_pattern = re.escape(f"- [ ] {mark_done}")
                    if re.search(todo_pattern, content):
                        content = re.sub(todo_pattern, f"- [x] {mark_done}", content)
                    else:
                        parts = content.split("### ✅ 已达成里程碑 (Completed Milestones)\n", 1)
                        content = parts[0] + "### ✅ 已达成里程碑 (Completed Milestones)\n" + f"- [x] {mark_done}\n" + parts[1]

            # 追加待办
            if add_todo:
                if "### ⏳ 待办任务清单" in content:
                    parts = content.split("### ⏳ 待办任务清单 (Pending Tasks / TODO)\n", 1)
                    content = parts[0] + "### ⏳ 待办任务清单 (Pending Tasks / TODO)\n" + f"- [ ] {add_todo}\n" + parts[1]

            # 同步更新最后活跃时间
            time_now = time.strftime("%Y-%m-%d %H:%M:%S")
            content = re.sub(r"- \*\*最后活跃时间\*\*：`[^`]+`", f"- **最后活跃时间**：`{time_now}`", content)

            state_file.write_text(content, encoding="utf-8")
            return {"success": True, "updated_at": time_now}
        except Exception as e:
            logger.error("更新 STATE.md 失败: %s", e)
            return {"success": False, "error": str(e)}

    def compact_state(self, keep: int = 3) -> Dict[str, Any]:
        """
        【状态瘦身代码化 (State Compaction as Code)】
        执行当前应用的 STATE.md 滚动窗口瘦身，将陈旧里程碑剥离至 CHANGELOG.md
        """
        return compact_state(project=self.project_dir, keep=keep)

    def archive_session(self, cid: Optional[str] = None, summary: str = "", gate_badge: str = "🟢 PASS") -> Dict[str, Any]:
        """
        【会话归档代码化 (Session Archive as Code)】
        将当前或指定会话交接记录归档至本地 SESSION_HISTORY.md
        """
        return archive_session(project=self.project_dir, cid=cid, summary=summary, gate_badge=gate_badge)


    def audit(self) -> Dict[str, Any]:
        """
        【规则合规体检代码化 (Policy as Code)】
        静态扫描 AST 语法完整性、反虚伪静默异常、规则与快照健康度
        """
        import ast
        checks = []
        syntax_errors = []
        silent_swallows = []

        EXCLUDES = {".snapshots", ".git", ".venv", "venv", "__pycache__"}
        for root, dirs, files in os.walk(self.project_dir):
            if any(ex in root for ex in EXCLUDES):
                continue
            for fn in files:
                if fn.endswith(".py"):
                    fp = Path(root) / fn
                    try:
                        code = fp.read_text(encoding="utf-8", errors="replace")
                        tree = ast.parse(code, filename=str(fp))
                        for node in ast.walk(tree):
                            if isinstance(node, ast.ExceptHandler):
                                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                                    rel = fp.relative_to(self.project_dir).as_posix()
                                    silent_swallows.append(f"{rel}:{node.lineno}")
                    except SyntaxError as se:
                        syntax_errors.append(f"{fn}: {se}")
                    except Exception as e:
                        syntax_errors.append(f"{fn}: {e}")

        has_state = (self.project_dir / "STATE.md").exists()
        has_manifest = self.manifest_path.exists()
        has_tests = (self.project_dir / "tests").exists()

        checks.append(("STATE.md 断点续存", has_state))
        checks.append(("元数据清单 template_manifest.json", has_manifest))
        checks.append(("自动化回归测试套件", has_tests))
        checks.append(("语法健康零 SyntaxError", len(syntax_errors) == 0))
        checks.append(("反虚伪零静默异常吞噬", len(silent_swallows) == 0))

        passed_count = sum(1 for _, ok in checks if ok)
        score = int((passed_count / len(checks)) * 100)

        return {
            "score": score,
            "clean": len(syntax_errors) == 0 and len(silent_swallows) == 0,
            "syntax_errors": syntax_errors,
            "silent_swallows": silent_swallows,
            "checks": checks
        }

    def sync_smoke(self) -> int:
        """
        【冒烟套件动态同步代码化 (Smoke as Code)】
        自动扫描全域 Python 源码并动态纳入 test_smoke.py 的候选预编译列表
        """
        tests_dir = self.project_dir / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        smoke_file = tests_dir / "test_smoke.py"

        if not smoke_file.exists():
            from agy_builder.smoke_generator import SmokeGenerator
            SmokeGenerator.generate_smoke_test(self.project_dir)

        EXCLUDES = {".snapshots", ".git", ".venv", "venv", "__pycache__", "tests"}
        found_py_files = set()
        for root, dirs, files in os.walk(self.project_dir):
            if any(ex in root for ex in EXCLUDES):
                continue
            for fn in files:
                if fn.endswith(".py"):
                    rel = Path(root, fn).relative_to(self.project_dir).as_posix()
                    found_py_files.add(rel)

        try:
            content = smoke_file.read_text(encoding="utf-8")
            import re
            m = re.search(r"candidates\s*=\s*\[([^\]]*)\]", content, re.DOTALL)
            if m:
                existing_block = m.group(1)
                existing_list = [item.strip().strip("'\"") for item in existing_block.split(",") if item.strip()]
                all_candidates = sorted(list(set(existing_list) | found_py_files))

                formatted_list = "candidates = [" + ", ".join(f"'{c}'" for c in all_candidates) + "]"
                new_content = content[:m.start()] + formatted_list + content[m.end():]
                smoke_file.write_text(new_content, encoding="utf-8")
        except Exception as e:
            logger.warning("同步冒烟测试候选名单失败: %s", e)

        return len(found_py_files)

    def list_rescues(self) -> List[Dict[str, Any]]:
        """
        【资产安全箱代码化 (Rescue as Code)】
        列出当前项目的所有孤儿资产救援记录与被保护的文件清单
        """
        from agy_builder.snapshot_manager import SnapshotManager
        return SnapshotManager.list_rescues(str(self.project_dir))

    def restore_rescue(self, session_id: str, relative_path: Optional[str] = None) -> Dict[str, Any]:
        """
        【资产安全箱代码化 (Rescue as Code)】
        从救援箱一键找回指定文件或全部资产至原工程路径
        """
        from agy_builder.snapshot_manager import SnapshotManager
        return SnapshotManager.restore_from_rescue(str(self.project_dir), session_id, relative_path)

    def stream_chunks(self, file_path: Union[str, Path], by_chapter: bool = False, chunk_size: int = 1500, overlap: int = 100):
        """为当前应用流式迭代切片"""
        fp = Path(file_path)
        target = fp if fp.is_absolute() else self.project_dir / fp
        return stream_doc_chunks(target, by_chapter=by_chapter, chunk_size=chunk_size, overlap=overlap)

    def dispatch_slice(self, file_path: Union[str, Path], by_chapter: bool = True, chunk_size: int = 1500, overlap: int = 100) -> Dict[str, Any]:
        """以当前应用为上下文将切片投递至飞地总线"""
        fp = Path(file_path)
        target = fp if fp.is_absolute() else self.project_dir / fp
        return dispatch_doc_slice(target, by_chapter=by_chapter, chunk_size=chunk_size, overlap=overlap, caller=self.name)

    def get_chunk(self, manifest_or_task_id: Union[str, Path], chunk_index: int) -> Optional[Dict[str, Any]]:
        """按需获取切片"""
        return get_doc_chunk(manifest_or_task_id, chunk_index)

    def qa(self, task_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """
        【质量自检验收代码化 (QA as Code)】
        对当前项目执行代码冒烟测试 + 自动物料/成片质检 (MediaQAInspector)
        """
        if task_dir:
            t_path = Path(task_dir) if Path(task_dir).is_absolute() else self.project_dir / task_dir
            return MediaQAInspector.inspect_task_dir(t_path)

        # 自动检索输出目录最新任务
        out_dir = self.project_dir / "output"
        if out_dir.exists():
            tasks = [d for d in out_dir.iterdir() if d.is_dir() and d.name.startswith("task_")]
            if tasks:
                latest_task = max(tasks, key=lambda d: d.stat().st_mtime)
                return MediaQAInspector.inspect_task_dir(latest_task)

        return MediaQAInspector.inspect_task_dir(self.project_dir)

    def catalog_docs(self, directory: Optional[Union[str, Path]] = None, **kwargs) -> Dict[str, Any]:
        """
        【文档资产大盘编目代码化 (Catalog as Code)】
        对当前应用相关或指定外部文档库执行 0-Token 离线内容指纹穿透编目
        """
        target_dir = Path(directory) if directory else (self.project_dir / "documents")
        output_dir = kwargs.pop("output_dir", self.project_dir / "artifacts")
        return catalog_docs(target_dir, output_dir=output_dir, **kwargs)

    # 便捷扫描别名
    scan_docs = catalog_docs
    scan = catalog_docs

    def search_catalog(self, query: Optional[str] = None, manifest_path: Optional[Union[str, Path]] = None, **kwargs) -> List[Dict[str, Any]]:
        """
        【文档清单秒级检索代码化 (Catalog Search as Code)】
        在当前应用的 artifacts/doc_catalog_manifest.json 中毫秒级检索文档
        """
        m_path = Path(manifest_path) if manifest_path else (self.project_dir / "artifacts" / "doc_catalog_manifest.json")
        return search_catalog(m_path, query=query, **kwargs)

    def audit_topic(self, topic: str, force_full: bool = False) -> Dict[str, Any]:
        """
        【专家智囊团联合会审代码化 (Deliberation as Code)】
        对当前工程重大议题启动背靠背独立专家盲审与决策分叉
        """
        from agy_builder.expert_engine import DeliberationEngine
        return DeliberationEngine.audit(self.project_dir, topic, force_full=force_full)

    def list_experts(self) -> List[Dict[str, Any]]:
        """
        【专家智囊团名录代码化 (Expert Catalog as Code)】
        获取当前应用已绑定的专家委员会清单
        """
        from agy_builder.expert_engine import ExpertRegistry
        return ExpertRegistry.list_experts(self.project_dir)

    def spec(self) -> Dict[str, Any]:
        """
        【工程规范手册代码化 (Specification as Code)】
        获取反重力全生命周期工程研发与治理宪章规范
        """
        return spec()

    def dashboard(self, output_path: Optional[Union[str, Path]] = None, open_browser: bool = False) -> Path:
        """
        【可视化大盘代码化 (Dashboard as Code)】
        生成全域应用矩阵自包含交互大盘
        """
        return dashboard(output_path=output_path, open_browser=open_browser)

    def patrol(self, auto_register_todo: bool = False) -> Dict[str, Any]:
        """【巡航医生代码化 (Doctor as Code)】体检全域健康度"""
        return patrol(fleet_dir=self.project_dir.parent, auto_register_todo=auto_register_todo)

    def enable_crash_sentry(self) -> None:
        """【崩溃黑匣子代码化 (Sentry as Code)】激活当前应用全局异常拦截"""
        enable_crash_sentry(app_name=self.name)

    def crashes(self) -> List[Dict[str, Any]]:
        """【崩溃清单代码化 (Crashes as Code)】获取当前应用未决崩溃"""
        return crashes(app_name=self.name)

    def clean_dead_letters(self, max_age_hours: int = 24) -> int:
        """【死信清理代码化 (DLQ Cleaner as Code)】清理飞地总线超时积压死信"""
        return clean_dead_letters(max_age_hours=max_age_hours)





class StepDAG:
    """
    反重力工程工序与依据有向无环图 (Step-DAG & Evidence Grounding Protocol)
    规范研发与功能落地的六阶硬工序：
    1. SCOUT: 探针考古，杜绝臆想 (先查真实 GitHub、Stars、先驱大坑)
    2. SNAPSHOT: 前置快照，留足退路 (一键秒级原子回退)
    3. RED_CONTRACT: 契约先行，编写红灯 (先红后绿 TDD)
    4. IMPLEMENT: 纯净实现，杜绝吞噬 (零静默异常、ASCII绝对安全)
    5. VERIFY: 物理满绿，拒绝假徽 (终端真实执行子进程)
    6. HANDOVER: 状态固化，双模接力 (更新 STATE.md 或流转至 Claude)
    """
    PHASES = [
        ("1_SCOUT", "GitHub 开源深度演进考古 (基于真实 Stars 与踩坑史)"),
        ("2_SNAPSHOT", "物理基线快照装甲铺装 (提供秒级原子回退保障)"),
        ("3_RED_CONTRACT", "实证先行先红测试 (编写失败测试定义契约边界)"),
        ("4_IMPLEMENT", "反虚伪纯净业务实现 (零静默异常吞噬、Windows编码绝对安全)"),
        ("5_VERIFY", "终端真机物理冒烟门禁 (生成物理防伪满绿徽章)"),
        ("6_HANDOVER", "状态中枢固化与双模流转 (同步 STATE.md 并按需飞地接力)")
    ]

    @classmethod
    def get_phases(cls) -> List[Dict[str, str]]:
        return [{"phase": p[0], "description": p[1]} for p in cls.PHASES]


def mount(name: Optional[Union[str, Path]] = None, project_dir: Optional[Union[str, Path]] = None, category: str = "general") -> AppAdapter:
    """【苹果级系统 API】挂载业务应用自适应适配器 (支持 mount(path) 或 mount(name, path))"""
    if isinstance(name, Path) or (isinstance(name, str) and ("/" in name or "\\" in name or (len(name) > 1 and name[1] == ":"))):
        actual_dir = name
        actual_name = str(project_dir) if project_dir and not isinstance(project_dir, Path) else Path(name).name
        return AppAdapter(name=actual_name, project_dir=actual_dir, category=category)
    return AppAdapter(name=name, project_dir=project_dir, category=category)



def current_app(project_dir: Optional[Union[str, Path]] = None) -> AppAdapter:
    """【苹果级系统 API】根据指定路径或当前工作目录自动推断并挂载当前应用适配器"""
    p = Path(project_dir).resolve() if project_dir else Path.cwd().resolve()
    return AppAdapter(project_dir=p)


epistemic = EpistemicVerifier()


def verify_claims(text_or_file: Union[str, Path]) -> Dict[str, Any]:
    """【苹果级系统 API】物理校验文本或文件是否满足事实溯源与认知诚实门禁"""
    p = Path(text_or_file)
    if p.exists() and p.is_file():
        return epistemic.verify_file(p)
    return epistemic.verify_text(str(text_or_file))


def upgrade(description: str = "应用代码化自升级",
            action_fn: Optional[Callable[[], Any]] = None,
            bump: Optional[str] = "patch",
            target_version: Optional[str] = None,
            project_path: Optional[str] = None,
            auto_rollback: bool = True) -> Dict[str, Any]:
    """
    【苹果级系统 API】一键触发当前应用的代码化自升级与门禁闭环
    使用方式:
        import agy
        res = agy.upgrade("装配新型分析器", action_fn=setup_func, bump="minor")
    """
    app = AppAdapter(project_dir=project_path) if project_path else current_app()
    return app.upgrade(
        description=description,
        action_fn=action_fn,
        bump=bump,
        target_version=target_version,
        auto_rollback=auto_rollback
    )


def list_rescues(project_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """【苹果级系统 API】列出指定工程或当前工程的孤儿资产安全救援箱记录"""
    app = AppAdapter(project_dir=project_path) if project_path else current_app()
    return app.list_rescues()


def restore_rescue(session_id: str, relative_path: Optional[str] = None, project_path: Optional[str] = None) -> Dict[str, Any]:
    """【苹果级系统 API】一键从安全救援箱找回孤儿资产至原工作区"""
    app = AppAdapter(project_dir=project_path) if project_path else current_app()
    return app.restore_rescue(session_id, relative_path)


def audit_fleet_rescues(fleet_dir: Optional[Union[str, Path]] = None, keep_limit: int = 5) -> Dict[str, Any]:
    """【苹果级系统 API】全域业务应用资产隔离与安全箱常态化监测大盘"""
    return SnapshotManager.audit_fleet_rescues(fleet_dir=fleet_dir, keep_limit=keep_limit)


def qa_check(target_dir_or_project: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """
    【苹果级系统 API】对指定工程或任务目录执行多媒体与物料自动化物理质检
    使用方式:
        import agy
        res = agy.qa_check("output/task_20261007_042140")
    """
    if target_dir_or_project:
        p = Path(target_dir_or_project).resolve()
        # 若包含管理配置或输出目录，作为应用工程挂载
        if (p / "manage.py").exists() or (p / ".agents").exists() or (p / "output").exists():
            app = AppAdapter(project_dir=p)
            return app.qa()
        # 否则若本身是任务物料目录，直接质检
        if list(p.glob("*.mp4")) or list(p.glob("*.srt")):
            return MediaQAInspector.inspect_task_dir(p)
        app = AppAdapter(project_dir=p)
        return app.qa()
    return current_app().qa()


def create_project(name: str,
                   template_id: str = "universal-agent-starter",
                   output_dir: Optional[Union[str, Path]] = None,
                   auto_verify: bool = True) -> Dict[str, Any]:
    """
    【苹果级系统 API】代码化创建反重力新项目 (Project Scaffolding as Code)
    一键落地标准化工程骨架、本地自主管理控制台 (manage.py)、独立秒级回退装甲、
    状态中枢 (STATE.md) 与领域专属冒烟测试。
    使用方式:
        import agy
        res = agy.create_project("我的新项目", template_id="universal-agent-starter")
    """
    from agy_builder.generator import AntigravityProjectGenerator
    from agy_builder.models import ProjectBuildConfig
    config = ProjectBuildConfig(
        project_name=name,
        template_id=template_id,
        output_dir=str(output_dir) if output_dir else None,
        auto_verify=auto_verify
    )
    generator = AntigravityProjectGenerator(config)
    return generator.generate()


def discover_experts(project_path: Optional[Union[str, Path]] = None) -> List[Dict[str, Any]]:
    """【苹果级系统 API】扫描本地物理资产指纹并推导专属专家矩阵"""
    p = project_path or Path.cwd()
    return AssetFingerprinter.propose_experts(p)


def audit_topic(topic: str, project_path: Optional[Union[str, Path]] = None, force_full: bool = False) -> Dict[str, Any]:
    """【苹果级系统 API】对复杂施工或方案议题启动背靠背独立专家盲审与冲突裁决"""
    p = project_path or Path.cwd()
    return DeliberationEngine.audit(p, topic, force_full=force_full)


def record_lesson(expert_id: str, incident: str, new_veto_rule: str, project_path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """【苹果级系统 API】录入现场实操意外并自愈反哺专家的负向否决清单"""
    p = project_path or Path.cwd()
    return LessonsLearnedFeed.record_incident(p, expert_id, incident, new_veto_rule)


def list_experts(project_path: Optional[Union[str, Path]] = None) -> List[Dict[str, Any]]:
    """【苹果级系统 API】查询项目专属专家列表"""
    p = project_path or Path.cwd()
    return ExpertRegistry.list_experts(p)


def spec(section: Optional[str] = None) -> Dict[str, Any]:
    """
    【苹果级系统 API】查阅/检索反重力全生命周期工程研发与治理宪章规范 (AGY Engineering Specification)
    返回规范文档路径、总则摘要与五大支柱清单
    """
    spec_path = Path(__file__).resolve().parent.parent / "docs" / "ENGINEERING_SPECIFICATION.md"
    content = ""
    if spec_path.exists():
        try:
            content = spec_path.read_text(encoding="utf-8")
        except OSError as e:
            logger.debug("读取规范宪章文档异常: %s", e)
    return {
        "title": "反重力智能体全生命周期研发与工程治理宪章",
        "spec_path": str(spec_path),
        "exists": spec_path.exists(),
        "pillars": [
            "一、需求探讨与人机交互规范 (RFC & ADR)",
            "二、新项目创建与出厂验收规范 (Scaffolding)",
            "三、旧项目演进与 API 接入规范 (Anti-Corruption)",
            "四、新项目功能生命周期管理规范 (Lifecycle as Code)",
            "五、底层研发与工程防爆规范 (Armor & Gate)"
        ],
        "content_length": len(content)
    }


def computer_use(
    width: int = 1920,
    height: int = 1080,
    offset_x: int = 0,
    offset_y: int = 0,
    scale_factor: float = 1.0
) -> ComputerUseBridge:
    """
    【苹果级系统 API】获取全局 Gemini 3.8 电脑操作双轨桥接中枢实例
    支持 0~999 归一化视口与物理屏幕坐标双向映射、动作转换与安全门禁拦截。
    """
    vp = ScreenViewport(
        width=width,
        height=height,
        offset_x=offset_x,
        offset_y=offset_y,
        scale_factor=scale_factor
    )
    return ComputerUseBridge(viewport=vp)


def sync_template(
    target: str = "current",
    fleet: bool = False,
    template: Optional[str] = None,
    dry_run: bool = False,
    run_smoke: bool = True
) -> Dict[str, Any]:
    """
    全域母版增量同步 (SPEC-27 TemplateSyncEngine)
    基于 Copier 增量合并引擎与 Git 3-way merge，将母版新规与骨架无损同步至目标项目或全域应用
    """
    from agy_builder.template_sync_engine import TemplateSyncEngine
    engine = TemplateSyncEngine(template_path=template)
    if fleet or target.lower() == "fleet":
        return engine.sync_fleet(dry_run=dry_run)
    p = Path(target).resolve() if target != "current" else Path.cwd().resolve()
    return engine.sync_project(project_path=p, dry_run=dry_run, run_smoke=run_smoke)


def sync_memory(
    project_path: Optional[Union[str, Path]] = None,
    brain_dir: Optional[Union[str, Path]] = None,
    checkpoints_dir: Optional[Union[str, Path]] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    """【苹果级系统 API】写入/更新 SPEC-38 跨对话高保真同步记忆（6 槽位 + 脱敏 + 冷热双写）。"""
    from agy_builder.session_memory import SessionMemoryManager
    target = Path(project_path).resolve() if project_path else Path.cwd().resolve()
    mgr = SessionMemoryManager(target, brain_dir=brain_dir, checkpoints_dir=checkpoints_dir)
    return mgr.sync_memory(**kwargs)


def recall_memory(
    project_path: Optional[Union[str, Path]] = None,
    brain_dir: Optional[Union[str, Path]] = None,
    checkpoints_dir: Optional[Union[str, Path]] = None,
    current_cid: Optional[str] = None,
    max_chars: int = 1450,
) -> Dict[str, Any]:
    """【苹果级系统 API】O(1) 读取热层交接记忆并生成注入摘要。"""
    from agy_builder.session_memory import SessionMemoryManager
    target = Path(project_path).resolve() if project_path else Path.cwd().resolve()
    mgr = SessionMemoryManager(target, brain_dir=brain_dir, checkpoints_dir=checkpoints_dir)
    latest = mgr.load_latest_handover()
    latest["formatted"] = mgr.format_session_start_injection(current_cid=current_cid, max_chars=max_chars)
    return latest


def search_memory(
    query: str,
    project_path: Optional[Union[str, Path]] = None,
    brain_dir: Optional[Union[str, Path]] = None,
    checkpoints_dir: Optional[Union[str, Path]] = None,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """【苹果级系统 API】按关键词毫秒级反查 SPEC-38 冷库记忆。"""
    from agy_builder.session_memory import SessionMemoryManager
    target = Path(project_path).resolve() if project_path else Path.cwd().resolve()
    mgr = SessionMemoryManager(target, brain_dir=brain_dir, checkpoints_dir=checkpoints_dir)
    return mgr.search_memory(query=query, limit=limit)


def advise_for_app(
    prompt: str = "",
    files: Optional[List[str]] = None,
    page_count: Optional[int] = None,
    default_tier: Optional[str] = None,
    escalate_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """【统一门面 API】跨工程选模与思考等级路由建议（收敛内部 model_orchestrator 调用）。"""
    from agy_builder.model_orchestrator import advise_for_app as _advise_for_app
    return _advise_for_app(
        prompt=prompt,
        files=files,
        page_count=page_count,
        default_tier=default_tier,
        escalate_reason=escalate_reason,
    )


def audit_fleet_alignment(
    fleet_dir: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """【统一门面 API】只读巡检桌面业务工程的底座对齐、穿透引用、旧技能冗余与虚拟环境连通性。"""
    from agy_builder.fleet_patrol import audit_fleet_alignment as _audit_fleet_alignment
    target = Path(fleet_dir).resolve() if fleet_dir else None
    return _audit_fleet_alignment(fleet_dir=target)


__all__ = [
    "sync_template",
    "create_project",
    "snapshot",
    "rollback",
    "list_snapshots",
    "prune_snapshots",
    "verify",
    "status",
    "handover",
    "receive",
    "bus",
    "scout",
    "spec",
    "inspect_doc",
    "convert_doc_to_markdown",
    "inspect_code_outlines",
    "extract_doc_slice",
    "diff_docs",
    "stream_doc_chunks",
    "dispatch_doc_slice",
    "get_doc_chunk",
    "mount",
    "current_app",
    "epistemic",
    "verify_claims",
    "upgrade",
    "list_rescues",
    "restore_rescue",
    "audit_fleet_rescues",
    "media_qa",
    "MediaQAInspector",
    "qa_check",
    "AppAdapter",
    "StepDAG",
    "DocInspector",
    "EnclaveWatcher",
    "EnclaveArtifact",
    "SessionStatusResult",
    "expert_engine",
    "discover_experts",
    "audit_topic",
    "record_lesson",
    "list_experts",
    "fast_json",
    "dashboard",
    "patrol",
    "enable_crash_sentry",
    "crashes",
    "clear_crashes",
    "clean_dead_letters",
    "computer_use",
    "ComputerUseBridge",
    "ScreenViewport",
    "GeminiAction",
    "MCPToolCall",
    "TruthSource",
    "LeanProjectTriager",
    "InstitutionalRuleGate",
    "DynamicStoryStateLedger",
    "CreativeFreedomAuditor",
    "sync_memory",
    "recall_memory",
    "search_memory",
    "advise_for_app",
    "audit_fleet_alignment",
]






