# -*- coding: utf-8 -*-
"""
Flyline Reactor (飞线自动反应堆)
负责带电自驱动地从飞地总线主动发现、消费滞留信件与死信，
执行针对业务工程（如《假装财阀二代》）的零侵入配置与规则装配，
并生成物理 ACK 确认回执与自动归档闭环。
"""

import os
import json
import time
import uuid
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union, Callable

from agy_builder.substrate_paths import SubstratePaths
from agy_builder.atomic_fs import atomic_write_json
from agy_builder.flyline_organizer import FlylineOrganizer

logger = logging.getLogger("agy_builder.flyline_reactor")


class FlylineReactor:
    """飞线自动反应堆执行引擎"""

    def __init__(
        self,
        bus_dir: Optional[Union[str, Path]] = None,
        default_target_path: Optional[Union[str, Path]] = None
    ):
        self.organizer = FlylineOrganizer(bus_dir=bus_dir)
        self.bus_dir = self.organizer.bus_dir
        self.archive_dir = self.organizer.archive_dir
        self.default_target_path = Path(default_target_path).resolve() if default_target_path else None
        self._handlers: Dict[str, Callable[[Dict[str, Any], Path], Any]] = {}

    def register_handler(self, intent: str, handler: Callable[[Dict[str, Any], Path], Any]) -> None:
        """注册针对特定 Intent 的自定义装配处理器"""
        self._handlers[intent] = handler

    def produce_ack(
        self,
        intent_artifact: Union[Path, str, Dict[str, Any]],
        status: str = "SUCCESS",
        details: Optional[Dict[str, Any]] = None
    ) -> Path:
        """在总线上生成并持久化物理 ACK 确认回执文件"""
        if isinstance(intent_artifact, (Path, str)):
            p = Path(intent_artifact)
            original_file = p.name
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        else:
            data = intent_artifact or {}
            original_file = data.get("filename", "memory_payload.json")

        intent_name = data.get("intent", "UNKNOWN_INTENT")
        target_name = data.get("target") or data.get("payload", {}).get("target_app", "unknown_target")

        nonce = uuid.uuid4().hex[:6]
        ts_ms = int(time.time() * 1000)
        safe_intent = intent_name.replace(".", "_").replace("/", "_")
        ack_filename = f"ack_{ts_ms}_{nonce}_{safe_intent}.json"
        ack_path = self.bus_dir / ack_filename

        ack_data = {
            "ack_id": f"ack_{ts_ms}_{nonce}",
            "intent": f"ACK_{intent_name}",
            "original_intent": intent_name,
            "original_file": original_file,
            "target_app": target_name,
            "status": status,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "details": details or {}
        }

        atomic_write_json(ack_path, ack_data)
        logger.info("已生成 ACK 确认回执: %s", ack_filename)
        return ack_path

    def _resolve_target(
        self,
        target_project_path: Optional[Union[str, Path]] = None,
        data: Optional[Dict[str, Any]] = None
    ) -> Optional[Path]:
        """确定性解析目标工程物理路径，绝不盲猜"""
        if target_project_path:
            p = Path(target_project_path).resolve()
            if p.exists():
                return p

        payload = data.get("payload", {}) if isinstance(data, dict) else {}
        target_path_cand = payload.get("target_path") or (data.get("target_path") if isinstance(data, dict) else None)
        if target_path_cand:
            p = Path(target_path_cand).resolve()
            if p.exists():
                return p

        app_name = payload.get("target_app") or (data.get("target") if isinstance(data, dict) else None)
        if app_name:
            resolved = SubstratePaths().resolve_app(app_name)
            if resolved and resolved.exists():
                return resolved

        # 支持根据 caller 回溯宿主工程
        caller_name = data.get("caller") if isinstance(data, dict) else None
        if caller_name:
            resolved = SubstratePaths().resolve_app(caller_name)
            if resolved and resolved.exists():
                return resolved
            if caller_name in ("项目构建器", "builder") and Path.cwd().exists():
                return Path.cwd()

        if self.default_target_path and self.default_target_path.exists():
            return self.default_target_path

        # 尝试使用 target_path_cand 创建目录（若作为新路径注入）
        if target_path_cand:
            p = Path(target_path_cand).resolve()
            p.mkdir(parents=True, exist_ok=True)
            return p

        return None

    def react_intent(
        self,
        intent_file_or_data: Union[Path, str, Dict[str, Any]],
        target_project_path: Optional[Union[str, Path]] = None,
        auto_archive: bool = True
    ) -> Dict[str, Any]:
        """
        核心装配反应堆：消费单一意图并对目标工程实施零代码污染装配，
        随后产生物理 ACK 并安全归档原工件。
        """
        source_file: Optional[Path] = None
        if isinstance(intent_file_or_data, (Path, str)):
            source_file = Path(intent_file_or_data).resolve()
            if not source_file.exists():
                return {
                    "status": "FAILED",
                    "error": f"意图文件不存在: {source_file}",
                    "ack_file": None
                }
            try:
                data = json.loads(source_file.read_text(encoding="utf-8"))
            except Exception as e:
                return {
                    "status": "FAILED",
                    "error": f"读取意图文件失败: {e}",
                    "ack_file": None
                }
        else:
            data = intent_file_or_data

        intent = data.get("intent", "")
        payload = data.get("payload", {}) if isinstance(data.get("payload"), dict) else {}
        target_path = self._resolve_target(target_project_path, data)

        if not target_path or not target_path.exists():
            return {
                "status": "FAILED",
                "error": f"无法确定有效的目标工程物理路径: {target_project_path or data.get('target')}",
                "intent": intent,
                "ack_file": None
            }

        affected_files: List[Path] = []
        details: Dict[str, Any] = {}

        try:
            # 1. 优先调用自定义注册 Handler
            if intent in self._handlers:
                res = self._handlers[intent](data, target_path)
                details["custom_handler_result"] = res

            # 2. 财阀一键纯净便携复制铁律 (CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED)
            elif intent == "CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED":
                rule_name = payload.get("rule_name", "一键纯净便携复制铁律")
                rule_content = payload.get("rule_content", "")

                rules_dir = target_path / ".agents" / "rules"
                rules_dir.mkdir(parents=True, exist_ok=True)
                rule_file = rules_dir / "03-one-click-copy.md"
                rule_text = (
                    f"# {rule_name}\n\n"
                    f"> 触发机制：always_on\n\n"
                    f"{rule_content}\n"
                )
                rule_file.write_text(rule_text, encoding="utf-8")
                affected_files.append(rule_file)

                # 同步更新 AGENTS.md
                agents_md = target_path / "AGENTS.md"
                if agents_md.exists():
                    c = agents_md.read_text(encoding="utf-8")
                    if rule_name not in c:
                        c += f"\n\n### {rule_name}\n- {rule_content}\n"
                        agents_md.write_text(c, encoding="utf-8")
                        affected_files.append(agents_md)

                details["installed_rule"] = str(rule_file)

            # 3. 财阀运行时子代理动态激活与真机派发铁律 (CHAEBOL_SUBAGENT_ACTIVATION_APPROVED)
            elif intent == "CHAEBOL_SUBAGENT_ACTIVATION_APPROVED":
                subagent_roles = payload.get("subagent_roles", [
                    "creative-writer",
                    "architect",
                    "researcher",
                    "gatekeeper",
                    "doc_writer"
                ])
                protocol = payload.get("protocol", "首轮交互必须调用 define_subagent 动态注册专家；撰写正文必须调用 invoke_subagent 派发给 creative-writer！")
                rule_name = payload.get("rule_name", "运行时子代理动态激活与真机派发铁律")

                # 落地子代理配置
                subagents_dir = target_path / ".agents" / "subagents"
                subagents_dir.mkdir(parents=True, exist_ok=True)
                for role in subagent_roles:
                    rf = subagents_dir / f"{role}.json"
                    rf.write_text(json.dumps({
                        "role": role,
                        "project_name": target_path.name,
                        "protocol": protocol,
                        "status": "active"
                    }, ensure_ascii=False, indent=2), encoding="utf-8")
                    affected_files.append(rf)

                # 落地规则文件
                rules_dir = target_path / ".agents" / "rules"
                rules_dir.mkdir(parents=True, exist_ok=True)
                rule_file = rules_dir / "04-subagent-activation.md"
                rule_text = (
                    f"# {rule_name}\n\n"
                    f"> 触发机制：always_on\n\n"
                    f"{protocol}\n"
                )
                rule_file.write_text(rule_text, encoding="utf-8")
                affected_files.append(rule_file)

                # 注入 GEMINI.md
                gemini_md = rules_dir / "GEMINI.md"
                if gemini_md.exists():
                    g_text = gemini_md.read_text(encoding="utf-8")
                    if "define_subagent" not in g_text:
                        g_text += f"\n\n## 0. {rule_name}\n{protocol}\n"
                        gemini_md.write_text(g_text, encoding="utf-8")
                        affected_files.append(gemini_md)

                # 注入 AGENTS.md
                agents_md = target_path / "AGENTS.md"
                if agents_md.exists():
                    a_text = agents_md.read_text(encoding="utf-8")
                    if "define_subagent" not in a_text:
                        a_text += f"\n\n## 运行时子代理激活规范\n{protocol}\n"
                        agents_md.write_text(a_text, encoding="utf-8")
                        affected_files.append(agents_md)

                details["installed_subagents"] = subagent_roles

            # 4. 财阀深度移植包就绪 (CHAEBOL_ROMANCE_DEEP_TRANSPLANT_READY)
            elif intent == "CHAEBOL_ROMANCE_DEEP_TRANSPLANT_READY":
                pkg_path_str = data.get("package_path") or payload.get("package_path")
                if pkg_path_str:
                    pkg_path = Path(pkg_path_str)
                    if pkg_path.exists():
                        pkg_json = json.loads(pkg_path.read_text(encoding="utf-8"))
                        if isinstance(pkg_json, dict):
                            # 支持包含 files 字段的封装结构或扁平字典
                            file_map = pkg_json.get("files") if isinstance(pkg_json.get("files"), dict) else pkg_json
                            count = 0
                            for rel_p, content in file_map.items():
                                if rel_p in ("package_id", "target_app", "target_path", "created_at", "total_files"):
                                    continue
                                dest = target_path / rel_p
                                dest.parent.mkdir(parents=True, exist_ok=True)
                                if isinstance(content, (dict, list)):
                                    dest.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
                                else:
                                    dest.write_text(str(content), encoding="utf-8")
                                affected_files.append(dest)
                                count += 1

                        # 清理旧软件工程专家
                        old_experts = ["core_implementer.json", "quality_security_architect.json", "stakeholder_advocate.json"]
                        for old in old_experts:
                            old_f = target_path / ".agents" / "experts" / old
                            if old_f.exists():
                                old_f.unlink()

                        details["transplanted_files_count"] = count

            elif intent == "os.feedback.gap":
                gap_id = payload.get("gap_id") or "GAP_UNKNOWN"
                gap_log = target_path / ".agents" / "gaps.json"
                gap_log.parent.mkdir(parents=True, exist_ok=True)
                gaps = []
                if gap_log.exists():
                    try:
                        gaps = json.loads(gap_log.read_text(encoding="utf-8"))
                    except Exception:
                        gaps = []
                # 去重：按 gap_id + timestamp + title 组合，避免重复写入同一条 GAP
                def _gap_fingerprint(entry):
                    p = entry.get("payload", {})
                    return (
                        p.get("gap_id", ""),
                        entry.get("timestamp", ""),
                        p.get("title", ""),
                    )
                existing_fps = {_gap_fingerprint(g) for g in gaps}
                new_fp = _gap_fingerprint(data)
                if new_fp not in existing_fps:
                    gaps.append(data)
                    gap_log.write_text(json.dumps(gaps, ensure_ascii=False, indent=2), encoding="utf-8")
                    details["gap_recorded"] = gap_id
                    affected_files.append(gap_log)
                else:
                    details["gap_skipped_duplicate"] = gap_id

            # 5. 配网交互仿真实验室固化 (GRID_INTERACTIVE_LAB_APPROVED)
            elif intent == "GRID_INTERACTIVE_LAB_APPROVED":
                art_dir = target_path / "artifacts"
                art_dir.mkdir(parents=True, exist_ok=True)

                v1_content = payload.get("v1_html")
                if v1_content:
                    v1_file = art_dir / "interactive_grid_lab_v1.html"
                    v1_file.write_text(v1_content, encoding="utf-8")
                    affected_files.append(v1_file)
                    v1_compat = art_dir / "interactive_grid_lab.html"
                    v1_compat.write_text(v1_content, encoding="utf-8")
                    affected_files.append(v1_compat)

                v2_content = payload.get("v2_html")
                if v2_content:
                    v2_file = art_dir / "interactive_grid_lab_v2.html"
                    v2_file.write_text(v2_content, encoding="utf-8")
                    affected_files.append(v2_file)

                engine_content = payload.get("engine_code")
                if engine_content:
                    eng_file = target_path / "src" / "interactive_lab_engine.py"
                    eng_file.parent.mkdir(parents=True, exist_ok=True)
                    eng_file.write_text(engine_content, encoding="utf-8")
                    affected_files.append(eng_file)

                app_py = target_path / "src" / "app.py"
                if app_py.exists():
                    app_text = app_py.read_text(encoding="utf-8")
                    old_tabs = 'tab1, tab2, tab3, tab4, tab5 = st.tabs([\n    "🔍 图文智能核验与比对", \n    "⏳ 倒推证据链分析", \n    "📑 综合迎检报告与整改单",\n    "🤖 5岗子代理协同流转",\n    "📚 规程条文库与零猜测管理"\n])'
                    new_tabs = 'tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([\n    "🔍 图文智能核验与比对", \n    "⏳ 倒推证据链分析", \n    "📑 综合迎检报告与整改单",\n    "🤖 5岗子代理协同流转",\n    "📚 规程条文库与零猜测管理",\n    "⚡ 动画仿真交互实验室"\n])'
                    if old_tabs in app_text and "⚡ 动画仿真交互实验室" not in app_text:
                        app_text = app_text.replace(old_tabs, new_tabs)
                        tab6_code = payload.get("app_tab6_code", "")
                        if tab6_code:
                            app_text = app_text.rstrip() + f"\n\n{tab6_code}\n"
                        app_py.write_text(app_text, encoding="utf-8")
                        affected_files.append(app_py)

                test_content = payload.get("test_code")
                if test_content:
                    test_file = target_path / "tests" / "test_interactive_lab.py"
                    test_file.parent.mkdir(parents=True, exist_ok=True)
                    test_file.write_text(test_content, encoding="utf-8")
                    affected_files.append(test_file)

                for cleanup in payload.get("clean_files", []):
                    cf = target_path / cleanup
                    if cf.exists():
                        cf.unlink()
                        logger.info("已清理残留临时文件: %s", cleanup)

                state_md = target_path / "STATE.md"
                if state_md.exists():
                    st_text = state_md.read_text(encoding="utf-8")
                    item = "- [x] 成功固化配网动画物理仿真交互实验室（V1断零卡盘/V2熔断器避雷器直阻双版本，集成至Streamlit第6标签页与核心引擎）"
                    if item not in st_text and "## 📋 任务推进与交付看板" in st_text:
                        st_text = st_text.replace(
                            "## 📋 任务推进与交付看板",
                            f"## 📋 任务推进与交付看板\n\n{item}"
                        )
                        state_md.write_text(st_text, encoding="utf-8")
                        affected_files.append(state_md)

                details["installed_lab_version"] = "v1+v2"

            else:
                # 通用意图兜底
                if "files" in payload and isinstance(payload["files"], dict):
                    for rel_p, content in payload["files"].items():
                        dest = target_path / rel_p
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_text(content, encoding="utf-8")
                        affected_files.append(dest)
                details["note"] = f"通用意图 {intent} 装配完成"

            # 写入物理 ACK 回执
            details["affected_files"] = [str(f) for f in affected_files]
            ack_file = self.produce_ack(data, status="SUCCESS", details=details)

            # 归档原意图文件
            archived_file = None
            if auto_archive and source_file and source_file.exists():
                archived_file = self.organizer.archive_file(source_file)

            return {
                "status": "SUCCESS",
                "intent": intent,
                "target": str(target_path),
                "ack_file": str(ack_file),
                "archived_file": str(archived_file) if archived_file else None,
                "affected_files": [str(f) for f in affected_files],
                "details": details
            }

        except Exception as e:
            logger.error("反应堆消费意图 [%s] 异常: %s", intent, e, exc_info=True)
            ack_file = self.produce_ack(data, status="FAILED", details={"error": str(e)})
            return {
                "status": "FAILED",
                "intent": intent,
                "target": str(target_path),
                "error": str(e),
                "ack_file": str(ack_file)
            }

    def consume_all_pending(
        self,
        target_project_path: Optional[Union[str, Path]] = None,
        include_dead_letters: bool = True
    ) -> Dict[str, Any]:
        """
        扫描总线中所有待处理的活跃意图与超期死信，一键自动批量装配至目标工程，
        生成全套 ACK 回执并将原信件送入归档目录。
        """
        audit = self.organizer.audit_bus()
        candidates = list(audit["active_intents"])
        if include_dead_letters:
            candidates.extend(audit["dead_letters"])

        results: List[Dict[str, Any]] = []
        success_count = 0
        failed_count = 0

        for item in candidates:
            p = Path(item["path"])
            if not p.exists():
                continue

            res = self.react_intent(p, target_project_path=target_project_path)
            results.append(res)
            if res.get("status") == "SUCCESS":
                success_count += 1
            else:
                failed_count += 1

        return {
            "scanned_count": len(candidates),
            "processed_count": len(results),
            "success_count": success_count,
            "failed_count": failed_count,
            "results": results
        }
