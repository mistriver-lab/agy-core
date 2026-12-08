# -*- coding: utf-8 -*-
"""
Flyline Organizer (飞线整理与清障中枢)
负责全局飞地总线扫描、生命周期分类 (Active vs DeadLetter vs TestResidue)、
单测残留物理清洗、以及过期与已消费工件安全归档。
"""

import os
import json
import time
import shutil
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional, Union

from agy_builder.substrate_paths import SubstratePaths

logger = logging.getLogger("agy_builder.flyline_organizer")


class FlylineOrganizer:
    """飞地总线整理器与清障引擎"""

    def __init__(
        self,
        bus_dir: Optional[Union[str, Path]] = None,
        dead_letter_threshold_hours: float = 24.0
    ):
        if bus_dir:
            self.bus_dir = Path(bus_dir).resolve()
        else:
            self.bus_dir = SubstratePaths().bus_dir.resolve()

        self.bus_dir.mkdir(parents=True, exist_ok=True)
        self.archive_dir = self.bus_dir / "archive"
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self.dead_letter_threshold_hours = float(dead_letter_threshold_hours)

    def _parse_timestamp(self, ts_val: Any, file_mtime: float) -> float:
        """从字符串或数值中解析时间戳（秒），若无法解析则回退到文件 mtime"""
        if isinstance(ts_val, (int, float)):
            # 可能是毫秒或秒
            return ts_val / 1000.0 if ts_val > 1e11 else float(ts_val)
        if isinstance(ts_val, str) and ts_val.strip():
            s = ts_val.strip()
            try:
                iso_s = s[:-1] + "+00:00" if s.endswith("Z") else s
                return datetime.fromisoformat(iso_s).timestamp()
            except ValueError:  # intentional: ISO 时间戳解析失败时继续尝试常见备选格式
                pass
            for fmt in (
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M:%S.%f",
                "%Y-%m-%dT%H:%M:%S.%f",
                "%Y-%m-%d"
            ):
                try:
                    dt = datetime.strptime(s, fmt)
                    return dt.timestamp()
                except ValueError:
                    continue
        return file_mtime

    def is_test_residue(self, path: Path, data: Optional[Dict[str, Any]] = None) -> bool:
        """判定工件是否属于单测残留临时文件"""
        name_lower = path.name.lower()
        if (
            "agy_cp_test_" in name_lower
            or "test_slice_" in name_lower
            or "app_doc_slice_ready" in name_lower
        ):
            return True
        if name_lower.startswith("test_") or "_test_" in name_lower:
            return True

        if data and isinstance(data, dict):
            intent_or_contract = str(data.get("intent") or data.get("contract") or "")
            for role_key in ("sender_app", "caller"):
                role_val = str(data.get(role_key) or "").strip().lower()
                if (
                    role_val == "test_writer"
                    or role_val.startswith(("agy_cp_test_", "test_"))
                    or (role_val == "app" and intent_or_contract == "doc.slice_ready")
                ):
                    return True

            payload = data.get("payload", {})
            if isinstance(payload, dict):
                p_name = str(payload.get("project_name", "")).lower()
                if "agy_cp_test_" in p_name or "test_" in p_name:
                    return True
                for p_key in ("project_name", "project_path", "file_path", "manifest_path"):
                    raw_v = str(payload.get(p_key) or "").lower().replace("\\", "/")
                    if any(
                        tok in raw_v
                        for tok in ("agy_cp_test_", "_test_", "test_slice_", "/temp/test_")
                    ):
                        return True
                manifest_raw = payload.get("manifest_path")
                if isinstance(manifest_raw, str) and manifest_raw.strip():
                    manifest_p = Path(manifest_raw)
                    if manifest_p.is_file():
                        try:
                            m_data = json.loads(
                                manifest_p.read_text(encoding="utf-8", errors="replace")
                            )
                            m_file = str(m_data.get("file_path") or "").lower().replace("\\", "/")
                            if "test_slice_" in m_file or "/temp/test_" in m_file:
                                return True
                        except Exception as exc:
                            logger.debug("读取切片清单异常 [%s]: %s", manifest_p, exc)

        return False

    def is_ack_receipt(self, path: Path, data: Optional[Dict[str, Any]] = None) -> bool:
        """判定工件是否属于 ACK 回执"""
        if path.name.lower().startswith("ack_"):
            return True
        if data and isinstance(data, dict):
            intent = str(data.get("intent", ""))
            if intent.startswith("ACK_"):
                return True
        return False

    def audit_bus(self) -> Dict[str, Any]:
        """
        全面扫描飞地总线，按生命周期及工件性质分类：
        - test_residues: 单测工件残留
        - dead_letters: 滞留超期 (>= dead_letter_threshold_hours) 的未消费死信
        - active_intents: 处于有效期内的活跃业务意图
        - ack_receipts: 消费确认物理回执
        - other_files: 数据包、脚本、交接文档等辅助工件
        """
        if not self.bus_dir.exists():
            return {
                "bus_dir": str(self.bus_dir),
                "summary": {
                    "total_files": 0,
                    "test_residues_count": 0,
                    "dead_letters_count": 0,
                    "active_intents_count": 0,
                    "ack_receipts_count": 0,
                    "other_files_count": 0,
                },
                "test_residues": [],
                "dead_letters": [],
                "active_intents": [],
                "ack_receipts": [],
                "other_files": [],
                "all_files": []
            }

        now = time.time()
        test_residues = []
        dead_letters = []
        active_intents = []
        ack_receipts = []
        other_files = []
        all_files = []

        # 扫描总线顶层文件及 intents/ 子目录（排除其他子目录与隐藏文件）
        scan_candidates: List[Path] = []
        for item in self.bus_dir.iterdir():
            if not item.is_dir() and not item.name.startswith("."):
                scan_candidates.append(item)
        intents_dir = self.bus_dir / "intents"
        if intents_dir.is_dir():
            for item in intents_dir.iterdir():
                if not item.is_dir() and not item.name.startswith(".") and item.suffix.lower() == ".json":
                    scan_candidates.append(item)

        for item in sorted(scan_candidates, key=lambda p: p.stat().st_mtime):
            stat = item.stat()
            file_mtime = stat.st_mtime
            data = None
            if item.suffix.lower() == ".json":
                try:
                    data = json.loads(item.read_text(encoding="utf-8"))
                except Exception as e:
                    logger.debug("读取总线 JSON 异常 [%s]: %s", item.name, e)
                    data = None

            # 解析创建/发生时间
            ts_val = (data.get("timestamp") or data.get("created_at")) if isinstance(data, dict) else None
            effective_ts = self._parse_timestamp(ts_val, file_mtime)
            # 以较旧的时间作为生存时长参考（兼顾文件修改时间与 JSON 内嵌时间）
            ref_ts = min(effective_ts, file_mtime)
            age_hours = max(0.0, (now - ref_ts) / 3600.0)

            is_handover = item.name.lower() in ("handover.json", "intent_handover_latest.json")
            if is_handover or not isinstance(data, dict):
                intent_val = None
            else:
                intent_val = (
                    data.get("intent")
                    or data.get("contract")
                    or data.get("channel")
                    or (data.get("intent_id") if item.parent.name == "intents" else None)
                )
            caller_val = (data.get("caller") or data.get("sender_app")) if isinstance(data, dict) else None

            entry = {
                "path": str(item.resolve()),
                "filename": item.name,
                "size_bytes": stat.st_size,
                "age_hours": round(age_hours, 2),
                "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(file_mtime)),
                "intent": intent_val,
                "caller": caller_val,
                "data": data
            }
            all_files.append(entry)

            # 1. 优先分类：单测残留
            if self.is_test_residue(item, data):
                test_residues.append(entry)
                continue

            # 2. ACK 回执
            if self.is_ack_receipt(item, data):
                ack_receipts.append(entry)
                continue

            # 3. 意图分类：检查是否有 intent
            if intent_val:
                if age_hours >= self.dead_letter_threshold_hours:
                    dead_letters.append(entry)
                else:
                    active_intents.append(entry)
            else:
                other_files.append(entry)

        return {
            "bus_dir": str(self.bus_dir),
            "summary": {
                "total_files": len(all_files),
                "test_residues_count": len(test_residues),
                "dead_letters_count": len(dead_letters),
                "active_intents_count": len(active_intents),
                "ack_receipts_count": len(ack_receipts),
                "other_files_count": len(other_files),
            },
            "test_residues": test_residues,
            "dead_letters": dead_letters,
            "active_intents": active_intents,
            "ack_receipts": ack_receipts,
            "other_files": other_files,
            "all_files": all_files
        }

    def clean_test_residues(self, dry_run: bool = False) -> Dict[str, Any]:
        """确定性清除单测残留文件（物理 unlink 删除），零误删正常业务意图"""
        audit = self.audit_bus()
        cleaned_files: List[str] = []

        for item in audit["test_residues"]:
            p = Path(item["path"])
            cleaned_files.append(str(p))
            if not dry_run and p.exists():
                try:
                    p.unlink()
                    logger.info("已物理清除单测残留: %s", p.name)
                except OSError as e:
                    logger.error("清除单测残留失败 [%s]: %s", p.name, e)

        return {
            "cleaned_count": len(cleaned_files),
            "cleaned_files": cleaned_files,
            "dry_run": dry_run
        }

    def archive_file(self, file_path: Union[str, Path], subfolder: Optional[str] = None) -> Path:
        """
        安全将指定工件移动到 archive/ 归档目录，
        若目标存在同名文件则自动附带毫秒时间戳，杜绝静默覆盖。
        """
        src = Path(file_path).resolve()
        if not src.exists():
            raise FileNotFoundError(f"待归档文件不存在: {src}")

        dest_dir = self.archive_dir if not subfolder else (self.archive_dir / subfolder)
        dest_dir.mkdir(parents=True, exist_ok=True)

        target = dest_dir / src.name
        if target.exists():
            stem = src.stem
            suffix = src.suffix
            ts_suffix = int(time.time() * 1000)
            target = dest_dir / f"{stem}_{ts_suffix}{suffix}"

        shutil.move(str(src), str(target))
        logger.info("已归档工件: %s -> %s", src.name, target.name)
        return target

    def archive_dead_letters(self, dry_run: bool = False) -> Dict[str, Any]:
        """将当前扫描到的所有死信安全移至 archive/ 目录（支持 dry_run 预览）"""
        audit = self.audit_bus()
        archived_files: List[str] = []

        for item in audit["dead_letters"]:
            p = Path(item["path"])
            if p.exists():
                if dry_run:
                    archived_files.append(str(self.archive_dir / p.name))
                else:
                    dest = self.archive_file(p)
                    archived_files.append(str(dest))

        return {
            "archived_count": len(archived_files),
            "archived_files": archived_files,
            "dry_run": dry_run,
        }


_TEST_RESIDUE_MARKERS = ("agy_cp_test_", "test_slice_", "app_doc_slice_ready")


def _is_stagnant_test_residue(path: Path, data: Dict[str, Any], organizer: FlylineOrganizer) -> bool:
    """识别单测遗留切片/探针意图，避免污染业务 72h 积压告警。"""
    if organizer.is_test_residue(path, data):
        return True
    name_lower = path.name.lower()
    if any(tok in name_lower for tok in _TEST_RESIDUE_MARKERS):
        return True
    for role_key in ("sender_app", "caller"):
        role_val = str(data.get(role_key) or "").strip().lower()
        if role_val in ("app", "test_writer") or role_val.startswith(("test_", "agy_cp_test_")):
            return True
    payload = data.get("payload")
    if isinstance(payload, dict):
        for p_key in ("file_path", "manifest_path", "project_path", "project_name"):
            raw_v = str(payload.get(p_key) or "").lower().replace("\\", "/")
            if any(tok in raw_v for tok in ("agy_cp_test_", "test_slice_", "/temp/test_")):
                return True
        manifest_raw = payload.get("manifest_path")
        if isinstance(manifest_raw, str) and manifest_raw.strip():
            manifest_p = Path(manifest_raw)
            if manifest_p.is_file():
                try:
                    m_data = json.loads(manifest_p.read_text(encoding="utf-8", errors="replace"))
                    m_file = str(m_data.get("file_path") or "").lower().replace("\\", "/")
                    if "test_slice_" in m_file or "/temp/test_" in m_file:
                        return True
                except Exception as exc:
                    logger.debug("读取切片清单异常 [%s]: %s", manifest_p, exc)
    return False


def scan_stagnant_intents(
    bus_dir: Optional[Union[str, Path]] = None,
    threshold_hours: float = 72.0,
) -> List[Dict[str, Any]]:
    """
    只读扫描飞地总线顶层及 intents/ 下超过指定小时数（默认 72h）仍未消费的真实业务意图。
    自动过滤单测残留、ACK 回执、崩溃遥测与交接快照文件。
    """
    target_bus = Path(bus_dir).resolve() if bus_dir else SubstratePaths().bus_dir.resolve()
    if not target_bus.exists() or not target_bus.is_dir():
        return []

    organizer = FlylineOrganizer.__new__(FlylineOrganizer)
    organizer.bus_dir = target_bus
    organizer.archive_dir = target_bus / "archive"
    organizer.dead_letter_threshold_hours = float(threshold_hours)

    scan_dirs = [target_bus]
    intents_dir = target_bus / "intents"
    if intents_dir.is_dir():
        scan_dirs.append(intents_dir)

    now = time.time()
    stagnant: List[Dict[str, Any]] = []
    skip_names = {"handover.json", "intent_handover_latest.json"}

    for s_dir in scan_dirs:
        try:
            items = list(s_dir.glob("*.json"))
        except OSError:
            continue
        for item in items:
            fname = item.name
            fname_lower = fname.lower()
            if (
                fname.startswith(".")
                or fname_lower in skip_names
                or fname_lower.startswith(("crash_", "ack_"))
            ):
                continue
            try:
                stat = item.stat()
                raw_text = item.read_text(encoding="utf-8", errors="replace")
                data = json.loads(raw_text)
            except Exception as exc:
                logger.debug("解析意图文件跳过 [%s]: %s", fname, exc)
                continue
            if not isinstance(data, dict):
                continue
            if organizer.is_ack_receipt(item, data) or _is_stagnant_test_residue(item, data, organizer):
                continue

            intent_val = (
                data.get("intent")
                or data.get("contract")
                or data.get("channel")
                or (data.get("intent_id") if s_dir.name == "intents" else None)
            )
            if not intent_val or str(intent_val).startswith("ACK_"):
                continue

            ts_val = data.get("timestamp") or data.get("created_at")
            effective_ts = organizer._parse_timestamp(ts_val, stat.st_mtime)
            ref_ts = min(effective_ts, stat.st_mtime)
            age_hours = max(0.0, (now - ref_ts) / 3600.0)
            if age_hours < float(threshold_hours):
                continue

            stagnant.append({
                "filename": fname,
                "path": str(item.resolve()),
                "intent": str(intent_val),
                "sender": str(data.get("sender_app") or data.get("caller") or "未知"),
                "target": str(data.get("target_app") or data.get("target") or "*"),
                "age_hours": round(age_hours, 1),
            })

    stagnant.sort(key=lambda x: x.get("age_hours", 0.0), reverse=True)
    return stagnant


def collect_health_alerts(
    project_name: str = "",
    bus_dir: Optional[Union[str, Path]] = None,
    stale_intent_hours: float = 72.0,
) -> Dict[str, Any]:
    """聚合未决崩溃（含复发）与超过阈值的飞地积压业务意图告警，供 preflight 与 SessionStart 共用。"""
    from agy_builder.telemetry_sentry import CrashTelemetrySentry

    telemetry_dir = (Path(bus_dir).resolve() / "telemetry") if bus_dir is not None else None
    crashes = CrashTelemetrySentry.list_crashes(unresolved_only=True, telemetry_dir=telemetry_dir)
    app_crashes = [c for c in crashes if project_name and c.get("app_name") == project_name]
    reopened_crashes = [c for c in crashes if c.get("reopened")]
    stagnant_intents = scan_stagnant_intents(bus_dir=bus_dir, threshold_hours=stale_intent_hours)

    warnings: List[str] = []
    if crashes:
        reopened_note = f"，含 {len(reopened_crashes)} 起复发" if reopened_crashes else ""
        warnings.append(
            f"🚨 故障告警: 检测到 {len(crashes)} 起未决崩溃 (当前工程 {len(app_crashes)} 起{reopened_note})，请运行 `gatekeeper crashes` 排查"
        )
        for c in crashes[:3]:
            reopen_tag = f"[复发x{c.get('reopened_count', 1)}] " if c.get("reopened") else ""
            warnings.append(
                f"   • {reopen_tag}[{c.get('fingerprint', '')}] 《{c.get('app_name', 'unknown')}》 "
                f"{c.get('exc_type', 'Error')}@{c.get('location', 'unknown')} ({c.get('occurrences', 1)}次)"
            )

    if stagnant_intents:
        max_age = stagnant_intents[0].get("age_hours", 0.0)
        warnings.append(
            f"📬 飞地积压: 检测到 {len(stagnant_intents)} 件超过 {int(stale_intent_hours)}h 未消费业务意图 (最长 {max_age}h)，建议执行 `gatekeeper flyline audit`"
        )
        for st in stagnant_intents[:3]:
            warnings.append(
                f"   • [{st['age_hours']}h] {st['filename']} ({st['intent']}: {st['sender']} -> {st['target']})"
            )

    compact_lines: List[str] = []
    if crashes:
        top = app_crashes[0] if app_crashes else crashes[0]
        reopen_hint = f"/复发{len(reopened_crashes)}" if reopened_crashes else ""
        scope_hint = f"本工程{len(app_crashes)}起/" if app_crashes else ""
        compact_lines.append(
            f"- 🚨 [未决崩溃告警] {scope_hint}全域共 {len(crashes)} 起未决崩溃{reopen_hint} "
            f"(示例: 《{top.get('app_name', '?')}》{top.get('fingerprint', '')} {top.get('exc_type', 'Error')}@{top.get('location', '?')}) -> `gatekeeper crashes`"
        )
    if stagnant_intents:
        top_st = stagnant_intents[0]
        compact_lines.append(
            f"- 📬 [飞地{int(stale_intent_hours)}h积压告警] {len(stagnant_intents)} 件超期未消费意图 "
            f"(最长 {top_st['age_hours']}h: {top_st['sender']}->{top_st['target']} [{top_st['intent']}]) -> `gatekeeper flyline audit`"
        )

    return {
        "unresolved_crashes_count": len(crashes),
        "app_crashes_count": len(app_crashes),
        "reopened_crashes_count": len(reopened_crashes),
        "stagnant_intents_72h_count": len(stagnant_intents),
        "crashes": crashes[:5],
        "stagnant_intents": stagnant_intents[:5],
        "warnings": warnings,
        "compact_lines": compact_lines,
    }
