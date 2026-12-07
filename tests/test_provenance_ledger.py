# -*- coding: utf-8 -*-
"""
工程全生命周期溯源账本测试集 (SPEC-12 TDD: ProvenanceLedger)
验证：
1. 溯源账本初始化与标杆父工程 DNA 指纹继承 (Parent DNA Lineage)
2. 架构决策记录 (ADR) 全生命周期流转与规范 Markdown 渲染
3. 实战翻车与自愈档案 (Evolution Trail) 履历持久化
4. 工程溯源合规防伪门禁 (Provenance Integrity Gate)
"""

import json
import pytest
from pathlib import Path
from agy_builder.provenance_ledger import ProvenanceLedger

def test_provenance_init_with_parent_dna(tmp_path):
    ledger = ProvenanceLedger(tmp_path)
    parent_dossier = {
        "project_name": "yamadashy/repomix",
        "target_origin": "https://github.com/yamadashy/repomix.git",
        "total_safe_files": 1191,
        "dependencies": {"npm_dependencies": ["@clack/prompts", "tree-sitter"]},
        "dissected_invariants": {
            "has_automated_tests": True,
            "skeleton_coverage": 15
        }
    }
    
    init_res = ledger.init_ledger(parent_dossier=parent_dossier, project_name="NovelCraftAI")
    
    ledger_file = tmp_path / "docs" / "provenance" / "PROVENANCE_LEDGER.json"
    summary_md = tmp_path / "PROVENANCE.md"
    
    assert ledger_file.exists()
    assert summary_md.exists()
    
    data = json.loads(ledger_file.read_text(encoding="utf-8"))
    assert data["project_name"] == "NovelCraftAI"
    assert data["parent_dna"]["parent_project"] == "yamadashy/repomix"
    assert data["parent_dna"]["invariants"]["has_automated_tests"] is True
    
    md_text = summary_md.read_text(encoding="utf-8")
    assert "NovelCraftAI" in md_text
    assert "yamadashy/repomix" in md_text

def test_adr_lifecycle_and_generation(tmp_path):
    ledger = ProvenanceLedger(tmp_path)
    ledger.init_ledger(project_name="DemoApp")
    
    adr_path = ledger.record_adr(
        title="引入三权分立审稿独立进程",
        context="大模型主线程同时负责生成正文与自我审查，存在严重的自赦放水与人设漂移隐患。",
        decision="建立独立的审稿子代理进程，写与审物理隔离上下文，审稿未达标无条件打回。",
        consequences="虽增加微量 Token 通信成本，但彻底杜绝自审放水，合规率达到 100%。",
        status="Accepted"
    )
    
    assert adr_path.exists()
    content = adr_path.read_text(encoding="utf-8")
    assert "ADR-0001: 引入三权分立审稿独立进程" in content
    assert "**状态**: Accepted" in content
    assert "### 上下文与背景" in content
    assert "### 决策方案" in content
    assert "### 产生后果" in content
    
    # 验证 ADR 目录索引 README.md 自动同步
    adr_index = tmp_path / "docs" / "adr" / "README.md"
    assert adr_index.exists()
    assert "ADR-0001" in adr_index.read_text(encoding="utf-8")

def test_evolution_trail_friction_and_healing_entry(tmp_path):
    ledger = ProvenanceLedger(tmp_path)
    ledger.init_ledger(project_name="DemoApp")
    
    entry = ledger.record_evolution(
        friction="实战解剖《红楼》时，上万个文件中的流水线章节打字脚本淹没了核心骨干架构",
        root_cause="旧版解剖器采用简单字母顺序切片，未对文件重要性进行架构级语义加权",
        healing_action="引入 file_importance 算法，核心架构赋予+100权重，临时打字脚本降权-80",
        test_assertion="tests/test_project_dissector.py 中 test_file_importance_ordering"
    )
    
    assert entry["event_id"].startswith("EVO-")
    
    trail_file = tmp_path / "docs" / "provenance" / "EVOLUTION_TRAIL.json"
    assert trail_file.exists()
    
    trail_data = json.loads(trail_file.read_text(encoding="utf-8"))
    assert len(trail_data["entries"]) == 1
    assert trail_data["entries"][0]["friction"].startswith("实战解剖《红楼》")
    assert "file_importance" in trail_data["entries"][0]["healing_action"]
    
    # 验证 PROVENANCE.md 中展示了该实战履历
    summary_md = tmp_path / "PROVENANCE.md"
    assert "实战解剖《红楼》" in summary_md.read_text(encoding="utf-8")

def test_provenance_integrity_gate(tmp_path):
    ledger = ProvenanceLedger(tmp_path)
    
    # 1. 未初始化时审计应为不合规
    res1 = ledger.audit_integrity()
    assert res1["compliant"] is False
    assert res1["score"] < 50
    
    # 2. 初始化后有账本但无 ADR 与演进记录
    ledger.init_ledger(project_name="DemoApp")
    res2 = ledger.audit_integrity()
    assert res2["compliant"] is False
    assert "adr_count" in res2["metrics"]
    
    # 3. 补齐 ADR 与实战演进记录后应满分达标
    ledger.record_adr(
        title="技术选型决策",
        context="项目初期需要轻量可靠的嵌入式持久化",
        decision="采用标准库 sqlite3 配合 WAL 模式",
        consequences="零依赖且高并发读取"
    )
    ledger.record_evolution(
        friction="并发写导致 database locked",
        root_cause="默认模式缺少 WAL 模式支持",
        healing_action="在连接时执行 PRAGMA journal_mode=WAL",
        test_assertion="test_sqlite_wal_concurrency"
    )
    
    res3 = ledger.audit_integrity()
    assert res3["compliant"] is True
    assert res3["score"] == 100
