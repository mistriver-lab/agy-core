# -*- coding: utf-8 -*-
"""
全生命周期工程演进与从0到落地溯源账本引擎 (SPEC-12: ProvenanceLedger)

对标工业级标准：
1. ADR (Architecture Decision Records): 记录不可篡改的架构设计与选型依据
2. Parent DNA Lineage: 继承与追溯标杆开源工程解剖大典指纹
3. Evolution Trail: 物理记录实战翻车 (Friction)、根因 (Cause)、自愈 (Healing) 与测试闭环
4. Provenance Gate: 自动化工程溯源完整性防伪审计
"""

import os
import re
import json
import time
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)

class ProvenanceLedger:
    """全生命周期工程溯源与演进账本中枢"""

    def __init__(self, project_dir: Union[str, Path]):
        self.project_dir = Path(project_dir).resolve()
        self.provenance_dir = self.project_dir / "docs" / "provenance"
        self.adr_dir = self.project_dir / "docs" / "adr"
        self.ledger_file = self.provenance_dir / "PROVENANCE_LEDGER.json"
        self.trail_file = self.provenance_dir / "EVOLUTION_TRAIL.json"
        self.summary_file = self.project_dir / "PROVENANCE.md"

    def init_ledger(self, parent_dossier: Optional[Dict[str, Any]] = None, project_name: Optional[str] = None) -> Dict[str, Any]:
        """初始化工程溯源账本，绑定标杆父工程 DNA 指纹"""
        self.provenance_dir.mkdir(parents=True, exist_ok=True)
        self.adr_dir.mkdir(parents=True, exist_ok=True)

        name = project_name or self.project_dir.name or "App"
        parent_dna = {}
        if parent_dossier:
            parent_dna = {
                "parent_project": parent_dossier.get("project_name", "Unknown"),
                "origin_url": parent_dossier.get("target_origin", ""),
                "dependencies": parent_dossier.get("dependencies", {}),
                "invariants": parent_dossier.get("dissected_invariants", {}),
                "inherited_at": datetime.now().isoformat()
            }

        ledger_data = {
            "project_name": name,
            "created_at": datetime.now().isoformat(),
            "parent_dna": parent_dna,
            "lifecycle_state": "ACTIVE_EVOLVING",
            "spec_version": "SPEC-12-PROVENANCE-V1"
        }

        try:
            with open(self.ledger_file, "w", encoding="utf-8") as f:
                json.dump(ledger_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.debug(f"Failed to write PROVENANCE_LEDGER.json: {e}", exc_info=True)

        if not self.trail_file.exists():
            try:
                with open(self.trail_file, "w", encoding="utf-8") as tf:
                    json.dump({"project_name": name, "entries": []}, tf, ensure_ascii=False, indent=2)
            except Exception as e:
                logger.debug(f"Failed to write EVOLUTION_TRAIL.json: {e}", exc_info=True)

        self._render_adr_index()
        self._sync_summary_markdown()

        return ledger_data

    def record_adr(self, title: str, context: str, decision: str, consequences: str, status: str = "Accepted") -> Path:
        """记录不可篡改的架构决策记录 (ADR) 并更新索引表"""
        self.adr_dir.mkdir(parents=True, exist_ok=True)

        # 扫描现有 ADR 序号
        existing = [p for p in self.adr_dir.glob("*.md") if p.name != "README.md"]
        indices = []
        for p in existing:
            m = re.match(r"^(\d{4})-", p.name)
            if m:
                indices.append(int(m.group(1)))

        next_idx = (max(indices) + 1) if indices else 1
        clean_title = re.sub(r'[\s/\\:*?"<>|]', '-', title.strip())
        adr_filename = f"{next_idx:04d}-{clean_title}.md"
        adr_path = self.adr_dir / adr_filename

        iso_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        adr_content = f"""# ADR-{next_idx:04d}: {title}

- **状态**: {status}
- **提出时间**: {iso_now}
- **最后更新**: {iso_now}

---

## 1. 上下文与背景 (Context)
### 上下文与背景
{context}

---

## 2. 决策方案 (Decision)
### 决策方案
{decision}

---

## 3. 产生后果 (Consequences)
### 产生后果
{consequences}
"""
        adr_path.write_text(adr_content, encoding="utf-8")

        self._render_adr_index()
        self._sync_summary_markdown()

        return adr_path

    def record_evolution(self, friction: str, root_cause: str, healing_action: str, test_assertion: str) -> Dict[str, Any]:
        """记录真实业务实战踩坑与自愈履历 (Evolution Trail)"""
        self.provenance_dir.mkdir(parents=True, exist_ok=True)

        trail_data = {"project_name": self.project_dir.name, "entries": []}
        if self.trail_file.exists():
            try:
                trail_data = json.loads(self.trail_file.read_text(encoding="utf-8"))
            except Exception as e:
                logger.debug(f"Failed to parse EVOLUTION_TRAIL.json: {e}", exc_info=True)

        event_id = f"EVO-{int(time.time())}-{len(trail_data.get('entries', [])) + 1:03d}"
        entry = {
            "event_id": event_id,
            "timestamp": datetime.now().isoformat(),
            "friction": friction,
            "root_cause": root_cause,
            "healing_action": healing_action,
            "test_assertion": test_assertion
        }

        trail_data.setdefault("entries", []).append(entry)

        try:
            with open(self.trail_file, "w", encoding="utf-8") as f:
                json.dump(trail_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.debug(f"Failed to update EVOLUTION_TRAIL.json: {e}", exc_info=True)

        self._sync_summary_markdown()

        return entry

    def audit_integrity(self) -> Dict[str, Any]:
        """审计工程全生命周期溯源完整性门禁 (Provenance Gate)"""
        score = 0
        checks = {}

        # 1. 账本文件就绪
        has_ledger = self.ledger_file.exists()
        checks["ledger_ready"] = has_ledger
        if has_ledger:
            score += 25

        # 2. 标杆基因/起源元数据就绪
        has_parent_or_init = False
        if has_ledger:
            try:
                data = json.loads(self.ledger_file.read_text(encoding="utf-8"))
                has_parent_or_init = bool(data.get("project_name"))
            except Exception as e:
                logger.debug(f"Failed to check ledger init: {e}", exc_info=True)
        checks["origin_meta_ready"] = has_parent_or_init
        if has_parent_or_init:
            score += 25

        # 3. 至少有一条 ADR 架构决策记录
        adrs = [p for p in self.adr_dir.glob("*.md") if p.name != "README.md"] if self.adr_dir.exists() else []
        checks["adr_count"] = len(adrs)
        if len(adrs) > 0:
            score += 25

        # 4. 至少有一条实战翻车与自愈履历
        evos = []
        if self.trail_file.exists():
            try:
                t_data = json.loads(self.trail_file.read_text(encoding="utf-8"))
                evos = t_data.get("entries", [])
            except Exception as e:
                logger.debug(f"Failed to check trail: {e}", exc_info=True)
        checks["evolution_entries_count"] = len(evos)
        if len(evos) > 0:
            score += 25

        compliant = (score == 100)

        return {
            "status": "COMPLIANT" if compliant else "NON_COMPLIANT",
            "compliant": compliant,
            "score": score,
            "metrics": checks
        }

    def _render_adr_index(self) -> None:
        """渲染 docs/adr/README.md 目录索引"""
        if not self.adr_dir.exists():
            return

        adrs = sorted([p for p in self.adr_dir.glob("*.md") if p.name != "README.md"])
        lines = [
            "# 🏛️ 架构决策记录大典 (Architecture Decision Records - ADR)",
            "",
            "> 本目录记载本项目从 0 到落地过程中所有不可篡改的技术选型与关键架构决策。",
            "",
            "| 编号 | 决策标题 | 状态 | 关联文件 |",
            "| :--- | :--- | :--- | :--- |"
        ]

        for p in adrs:
            m = re.match(r"^(\d{4})-(.*)\.md$", p.name)
            if m:
                idx = m.group(1)
                title = m.group(2)
                lines.append(f"| **ADR-{idx}** | {title} | Accepted | [{p.name}](./{p.name}) |")

        index_file = self.adr_dir / "README.md"
        try:
            index_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception as e:
            logger.debug(f"Failed to render ADR README.md: {e}", exc_info=True)

    def _sync_summary_markdown(self) -> None:
        """生成并同步项目根目录 PROVENANCE.md 溯源纪要"""
        ledger_data = {}
        if self.ledger_file.exists():
            try:
                ledger_data = json.loads(self.ledger_file.read_text(encoding="utf-8"))
            except Exception as e:
                logger.debug(f"Failed to read ledger for summary: {e}", exc_info=True)

        parent_dna = ledger_data.get("parent_dna", {})
        parent_name = parent_dna.get("parent_project", "自主孵化 / 原生研发")

        lines = [
            f"# 📜 《{ledger_data.get('project_name', self.project_dir.name)}》从0到落地物理溯源大典 (PROVENANCE.md)",
            "",
            "> 🛡️ **反重力工程铁律 (SPEC-12)**：本项目拒绝凭空臆造。代码不仅是当下的实现，更是演进决策、父工程基因继承与实战自愈伤疤的物理实体化。",
            "",
            "## 🧬 1. 标杆基因源起 (Parent DNA)",
            f"- **继承父标杆**: `{parent_name}`",
            f"- **溯源指纹文件**: `docs/provenance/PROVENANCE_LEDGER.json`",
            f"- **建立时间**: `{ledger_data.get('created_at', 'N/A')}`",
            ""
        ]

        if parent_dna.get("dependencies"):
            lines.append("### 继承依赖画像:")
            for k, v in parent_dna["dependencies"].items():
                lines.append(f"- **{k}**: {', '.join(v[:8])}")
            lines.append("")

        lines.extend([
            "## 🏛️ 2. 关键架构决策记录 (ADR Summary)",
            "详细决策详见 [`docs/adr/`](./docs/adr/README.md)：",
            ""
        ])

        adrs = sorted([p for p in self.adr_dir.glob("*.md") if p.name != "README.md"]) if self.adr_dir.exists() else []
        if adrs:
            for p in adrs:
                lines.append(f"- 📄 **{p.stem}**: [`{p.name}`](./docs/adr/{p.name})")
        else:
            lines.append("- *(暂无 ADR，待记录)*")

        lines.extend([
            "",
            "## 🛠️ 3. 实战翻车与自愈履历 (Evolution Trail)",
            "> 实践是检验真理的唯一标准。以下记录真实业务运行中暴露的问题与自愈措施：",
            ""
        ])

        trail_entries = []
        if self.trail_file.exists():
            try:
                t_data = json.loads(self.trail_file.read_text(encoding="utf-8"))
                trail_entries = t_data.get("entries", [])
            except Exception as e:
                logger.debug(f"Failed to read trail for summary: {e}", exc_info=True)

        if trail_entries:
            for item in trail_entries[-10:]:
                lines.extend([
                    f"### ⚡ 事件: {item.get('event_id')} ({item.get('timestamp', '')[:19]})",
                    f"- **真实踩坑 (Friction)**: {item.get('friction')}",
                    f"- **根因诊断 (Root Cause)**: {item.get('root_cause')}",
                    f"- **自愈措施 (Healing Action)**: {item.get('healing_action')}",
                    f"- **防伪测试 (Test Assertion)**: `{item.get('test_assertion')}`",
                    ""
                ])
        else:
            lines.append("- *(暂无实战翻车记录，待真机拉练中持续积累)*\n")

        try:
            self.summary_file.write_text("\n".join(lines), encoding="utf-8")
        except Exception as e:
            logger.debug(f"Failed to write PROVENANCE.md: {e}", exc_info=True)
