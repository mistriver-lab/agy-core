"""AGY Gatekeeper CLI commands: domain."""
import os
import sys
import re
import json
import time
import hashlib
import datetime
import subprocess
import tempfile
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

from ..gatekeeper import AGYGatekeeper

logger = logging.getLogger(__name__)


def register_subparsers(subparsers):
    p_advise = subparsers.add_parser("advise", help="Intelligent model & thinking level radar (L1-L4/IMG + Low/Medium/High/Extra)")
    p_advise.add_argument("prompt", nargs="?", default="", help="User task prompt or feature intent description")
    p_advise.add_argument("--files", nargs="*", default=None, help="Optional file list for physical feature routing")
    p_advise.add_argument("--pages", type=int, default=None, help="Optional page count hint")
    p_advise.add_argument("--brief", action="store_true", help="Print compact one-line recommendation banner")
    p_advise.add_argument("--json", action="store_true", help="Output structured JSON diagnostic")
    p_advise.add_argument("--guide", action="store_true", help="Print daily scenario x model x thinking level quick guide")
    p_handover = subparsers.add_parser("handover", help="Generate seamless cross-model handover prompt for Antigravity client")
    p_handover.add_argument("--model", default="claude", choices=["claude", "gemini"], help="Target model to hand over to")
    p_handover.add_argument("--file", default=None, help="Target file path")
    p_handover.add_argument("--instruction", default=None, help="Specific instruction for next model")
    p_receive = subparsers.add_parser("receive", help="Receive Claude refined artifact from clipboard or payload, apply and verify")
    p_receive.add_argument("--file", default=None, help="Optional payload text file")
    p_receive.add_argument("--no-verify", action="store_true", help="Skip automatic verification")
    p_receive.add_argument("--target", default="current", help="Target project")
    p_pdoc = subparsers.add_parser("probe-doc", help="Offline document inspection & outline extraction to avoid context blowout")
    p_pdoc.add_argument("file", help="Path to document file (txt, md, etc.)")
    p_pdoc.add_argument("--chapter", default=None, help="Extract specific chapter slice")
    p_pdoc.add_argument("--max-chars", type=int, default=2000, help="Maximum characters to extract (default: 2000)")
    p_ddoc = subparsers.add_parser("diff-docs", help="Offline light-weight diff summary for two large documents")
    p_ddoc.add_argument("file_a", help="First document path")
    p_ddoc.add_argument("file_b", help="Second document path")
    p_ddoc.add_argument("--samples", type=int, default=10, help="Maximum diff sample lines to show")
    p_claims = subparsers.add_parser("audit-claims", help="Audit text or markdown file for epistemic honesty & sourcing attribution")
    p_claims.add_argument("target", help="Text string or path to markdown/txt file")
    p_claims.add_argument("--strict", action="store_true", help="Strict mode: exit with code 1 on any violation")
    p_sdoc = subparsers.add_parser("slice-doc", help="Slice large document into token-safe chunks and dispatch to enclave bus")
    p_sdoc.add_argument("file", help="Path to document file to slice")
    p_sdoc.add_argument("--by-chapter", action="store_true", default=False, help="Slice by chapters (default: auto/size)")
    p_sdoc.add_argument("--chunk-size", type=int, default=1500, help="Target chunk size in characters (default: 1500)")
    p_sdoc.add_argument("--overlap", type=int, default=100, help="Overlap characters between chunks (default: 100)")
    p_sdoc.add_argument("--dispatch", action="store_true", default=False, help="Dispatch slice task and manifest to enclave bus")
    p_qa = subparsers.add_parser("qa", help="Run automated self-check and media artifacts QA verification")
    p_qa.add_argument("target", nargs="?", default="current", help="Target project or task directory (default: current)")
    p_qa.add_argument("--task-dir", default=None, help="Specific output task directory to inspect")
    p_cdocs = subparsers.add_parser("catalog-docs", aliases=["scan-docs", "scan"], help="Offline full-spectrum cataloging & scanning for large document directories")
    p_cdocs.add_argument("path", help="Directory path containing documents to catalog")
    p_cdocs.add_argument("--output", default=None, help="Output directory for manifest and excel")
    p_cdocs.add_argument("--no-excel", action="store_true", help="Skip excel generation, generate JSON and CSV only")
    p_cdocs.add_argument("--no-cache", action="store_true", help="Disable delta cache and force full re-scan")
    p_cdocs.add_argument("--workers", type=int, default=None, help="Worker threads for parallel I/O (default: auto)")
    p_scat = subparsers.add_parser("search-catalog", help="Search in generated document catalog manifest")
    p_scat.add_argument("manifest", help="Path to doc_catalog_manifest.json")
    p_scat.add_argument("query", nargs="?", default=None, help="Query keyword")
    p_scat.add_argument("--code", default=None, help="Filter by standard code")
    p_scat.add_argument("--category", default=None, help="Filter by category")
    p_spec = subparsers.add_parser("spec", help="Display AGY Engineering Specification & Governance Standards")
    p_spec.add_argument("--section", default=None, help="Filter by section")
    p_aspec = subparsers.add_parser("audit-spec", help="Audit project against full lifecycle engineering specification")
    p_aspec.add_argument("target", nargs="?", default="current", help="Target project to audit (default: current)")
    p_atask = subparsers.add_parser("audit-task", help="Run multi-expert deliberation audit on construction schemes or tasks")
    p_atask.add_argument("topic", nargs="?", default="", help="Audit topic or construction scheme name")
    p_atask.add_argument("--target", default="current", help="Target project name or directory (default: current)")
    p_atask.add_argument("--force", action="store_true", help="Force full panel deliberation (bypass L1/L2 fast gate)")
    p_atask.add_argument("--json", action="store_true", help="Output raw JSON format")
    p_atask.add_argument("--no-save", action="store_true", help="Do not save markdown report to artifacts/")
    p_name = subparsers.add_parser("name", help="Dual-track naming & trigger matrix recommendation (NamingScout)")
    p_name.add_argument("query", help="Natural language query or intent in Chinese/English")
    p_name.add_argument("--domain", "-d", default=None, help="Explicit domain (writing.novel, media.video, infra.cad, system.agent, general.tool)")
    p_name.add_argument("--role-type", "-r", default="subagent", choices=["subagent", "skill", "app"], help="Role type (subagent, skill, app)")
    p_name.add_argument("--format", "-f", default="text", choices=["text", "json", "subagent", "skill"], help="Output format: text, json, subagent, skill")
    p_calib = subparsers.add_parser("calibrate-title", help="Calibrate conversation title(s) to accurate native Chinese")
    p_calib.add_argument("cid", nargs="?", default="current", help="Conversation ID to calibrate, or 'all'")
    p_calib.add_argument("--all", action="store_true", help="Calibrate all historical conversations")
    p_calib.add_argument("--title", default=None, help="Explicit Chinese title to assign")
    p_calib.add_argument("--clean-ghosts", action="store_true", help="Clean up ghost/non-UUID pbtxt files in annotations directory")
    p_prov = subparsers.add_parser("provenance", help="Manage full lifecycle provenance ledger & audit (SPEC-12)")
    p_prov.add_argument("subaction", choices=["init", "audit", "record-evolution", "summary"], help="Provenance subaction")
    p_prov.add_argument("target", nargs="?", default=".", help="Target project directory")
    p_prov.add_argument("--from-dossier", default=None, help="Path to ARCHETYPE_DOSSIER.json to inherit parent DNA")
    p_prov.add_argument("--friction", default=None, help="Friction/disaster description for record-evolution")
    p_prov.add_argument("--cause", default=None, help="Root cause for record-evolution")
    p_prov.add_argument("--healing", default=None, help="Healing action for record-evolution")
    p_prov.add_argument("--test", default=None, help="Test assertion verifying healing")
    p_adr = subparsers.add_parser("adr", help="Manage Architecture Decision Records (ADR)")
    p_adr.add_argument("title", help="ADR decision title")
    p_adr.add_argument("--context", required=True, help="Background context")
    p_adr.add_argument("--decision", required=True, help="Decision content")
    p_adr.add_argument("--consequences", required=True, help="Consequences")
    p_adr.add_argument("--status", default="Accepted", help="ADR status")
    p_adr.add_argument("--target", default=".", help="Target project directory")
    p_daudit = subparsers.add_parser("doc-audit", help="Audit documents against SPEC-13 Triple-Check Reconciliation")
    p_daudit.add_argument("--source", "-s", required=True, help="Path to source data file (JSON)")
    p_daudit.add_argument("--target", "-t", required=True, help="Path to target extracted records file (JSON)")
    p_daudit.add_argument("--id-key", default="id", help="Key for ID matching (default: id)")
    p_daudit.add_argument("--name-key", default="name", help="Key for name matching (default: name)")
    p_daudit.add_argument("--post-key", default="post", help="Key for post/position matching (default: post)")
    p_dgate = subparsers.add_parser("check-domain", aliases=["domain-gate"], help="Verify domain asset readiness (SPEC-25)")
    p_dgate.add_argument("--domain", "-d", required=True, help="Domain ID (e.g. korea_chaebol, gaowu_subai)")
    p_dgate.add_argument("--exemplar", "-e", required=True, help="Path to golden few-shot exemplar file")
    p_dgate.add_argument("--name", "-n", default="", help="Human readable domain name")
    p_dgate.add_argument("--min-chars", type=int, default=100, help="Minimum character length threshold (default: 100)")
    p_dgate.add_argument("--json", action="store_true", help="Output JSON result")
    p_triage = subparsers.add_parser("triage", help="Triage project requirements: Track A Action-First vs Track B Skeleton-First")
    p_triage.add_argument("query", help="Project demand query or description")
    p_triage.add_argument("--json", action="store_true", help="Output JSON result")
    p_vdel = subparsers.add_parser("verify-delivery", help="Verify physical delivery against word count, zero toxic words and file existence")
    p_vdel.add_argument("--target", "-t", required=True, help="Target chapter or output file")
    p_vdel.add_argument("--min-words", "-w", type=int, default=2400, help="Minimum character threshold (default: 2400)")
    p_vdel.add_argument("--relax-quotas", action="store_true", help="Enable Micro-Free relaxed prose mode (relax mechanical word count quotas)")
    p_vdel.add_argument("--json", action="store_true", help="Output JSON result")
    p_heval = subparsers.add_parser("harness-eval", help="Evaluate whether a prompt needs advanced Antigravity Harness capabilities (SPEC-39)")
    p_heval.add_argument("prompt", help="Task prompt text to evaluate")
    p_heval.add_argument("--json", action="store_true", help="Output JSON result (default JSON for machine consumption)")
    p_mcheck = subparsers.add_parser("model-check", help="Evaluate model mismatch and personalized domain calibration (SPEC-40)")
    p_mcheck.add_argument("prompt", help="Task prompt text")
    p_mcheck.add_argument("--current", default="auto", help="Current client modelName (default: auto)")
    p_mcheck.add_argument("--workspace", default="", help="Workspace project name")
    p_mcheck.add_argument("--mode", choices=["severe_only", "strict"], default="severe_only", help="Mismatch stop strictness")
    p_mcheck.add_argument("--json", action="store_true", help="Output JSON result")
    p_mcal = subparsers.add_parser("model-calibrate-add", help="Record a verified calibration entry into model_calibration_registry.json (SPEC-40)")
    p_mcal.add_argument("--task-id", required=True)
    p_mcal.add_argument("--keywords", required=True, help="Comma-separated keywords")
    p_mcal.add_argument("--tier", required=True, choices=["L1", "L2", "L3", "L4", "IMG"])
    p_mcal.add_argument("--model", required=True)
    p_mcal.add_argument("--thinking", required=True, choices=["low", "medium", "high", "extra"])
    p_mcal.add_argument("--source-level", required=True, choices=["A_official", "B_pro_feedback", "A_personal_empirical"])
    p_mcal.add_argument("--evidence", required=True)
    p_mcal.add_argument("--domain", default="")
    p_mcal.add_argument("--workspace-hints", default="")
    p_mcal.add_argument("--allow-orchestrator", action="store_true")
    p_mcal.add_argument("--registry", default="")
    p_mprobe = subparsers.add_parser("model-probe", help="Run isolated sandbox probe on model-switch-pre-invocation hook (SPEC-40)")
    p_mprobe.add_argument("--json", action="store_true", help="Output JSON result")
    p_sidecar = subparsers.add_parser("sidecar", help="Manage and validate Antigravity Sidecar extensions (SPEC-36)")
    p_sidecar_sub = p_sidecar.add_subparsers(dest="sidecar_action", help="Sidecar subaction")
    p_sc_list = p_sidecar_sub.add_parser("list", help="List all installed sidecars")
    p_sc_list.add_argument("--json", action="store_true", help="Output JSON result")
    p_sc_val = p_sidecar_sub.add_parser("validate", help="Validate a sidecar directory against SPEC-36")
    p_sc_val.add_argument("path", help="Path to sidecar directory")
    p_sc_val.add_argument("--json", action="store_true", help="Output JSON result")
    p_sc_scaff = p_sidecar_sub.add_parser("scaffold", help="Scaffold a new sidecar extension")
    p_sc_scaff.add_argument("--name", required=True, help="Sidecar unique kebab-case name")
    p_sc_scaff.add_argument("--title", default=None, help="Display title")
    p_sc_scaff.add_argument("--desc", default=None, help="Description")
    p_sc_scaff.add_argument("--no-ui", action="store_true", help="Scaffold without Web UI")
    p_sc_scaff.add_argument("--dir", default=None, help="Target directory (default: ~/.gemini/config/sidecars/<name>)")
    p_sc_scaff.add_argument("--policy", default="on-failure", choices=["always", "on-failure", "never"], help="Restart policy")


def dispatch(action, args, gk, argv=None, parser=None):
    if action == "sidecar":
        from agy_builder.sidecar_scaffold import SidecarScaffold
        if args.sidecar_action == "list":
            sidecars = SidecarScaffold.list_sidecars()
            if getattr(args, "json", False):
                print(json.dumps(sidecars, ensure_ascii=False, indent=2))
            else:
                print("=" * 65)
                print(f"🧩 Antigravity Sidecar 扩展全域清单 (已发现 {len(sidecars)} 个)")
                print("=" * 65)
                if not sidecars:
                    print("未发现任何已安装的 Sidecar 扩展。")
                for sc in sidecars:
                    status = "🟢 VALID" if sc["valid"] else "🔴 INVALID"
                    ui_flag = "🖥️ UI" if sc.get("has_web_ui") else "⚙️ Daemon"
                    print(f"• [{sc['name']}] 《{sc['displayName']}》 - {status} ({ui_flag})")
                    print(f"  路径: {sc['path']}")
                    if sc["errors"]:
                        for err in sc["errors"]:
                            print(f"  ❌ 错误: {err}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)

        elif args.sidecar_action == "validate":
            res = SidecarScaffold.validate(args.path)
            if getattr(args, "json", False):
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print("=" * 65)
                print(f"🔍 SPEC-36 Sidecar 契约合规性核验: {args.path}")
                print("=" * 65)
                print(f"门禁判定: {'🟢 PASS (合规)' if res['valid'] else '🔴 FAIL (违规)'}")
                if res["errors"]:
                    print("❌ 错误列表:")
                    for e in res["errors"]:
                        print(f"  - {e}")
                if res["warnings"]:
                    print("⚠️ 警告提示:")
                    for w in res["warnings"]:
                        print(f"  - {w}")
                if res["valid"]:
                    m = res.get("manifest", {})
                    print(f"名称: {m.get('name')} | 标题: {m.get('displayName')} | 重启策略: {m.get('restartPolicy')}")
                print("=" * 65)
            exit_code = 0 if res["valid"] else 1
            if argv is not None:
                return exit_code
            sys.exit(exit_code)

        elif args.sidecar_action == "scaffold":
            try:
                res = SidecarScaffold.scaffold(
                    name=args.name,
                    display_name=args.title,
                    description=args.desc,
                    has_ui=not args.no_ui,
                    target_dir=args.dir,
                    restart_policy=args.policy
                )
                print("=" * 65)
                print(f"🚀 SPEC-36 Sidecar 脚手架生成成功: 《{res['name']}》")
                print("=" * 65)
                print(f"目录路径: {res['path']}")
                print("生成文件:")
                for f in res["files"]:
                    print(f"  + {f}")
                print("✨ 契约已对齐官方 sidecar_sdk 与 v2.29.0 宿主网关！")
                print("=" * 65)
                if argv is not None:
                    return 0
                sys.exit(0)
            except Exception as exc:
                print(f"❌ 生成失败: {exc}")
                if argv is not None:
                    return 1
                sys.exit(1)
        else:
            if parser:
                parser.print_help()
            if argv is not None:
                return 0
            sys.exit(0)
    elif action == "harness-eval":
        from agy_builder.harness_router import HarnessNecessityGate

        decision = HarnessNecessityGate().evaluate(args.prompt)
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "model-check":
        from agy_builder.model_calibration_gate import ModelSwitchGate

        decision = ModelSwitchGate().evaluate(
            prompt=args.prompt,
            current_model=args.current,
            workspace_name=args.workspace,
            mode=args.mode,
        )
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "model-calibrate-add":
        from agy_builder.model_calibration_gate import ModelSwitchGate

        reg_p = Path(args.registry) if args.registry else None
        kws = [k.strip() for k in args.keywords.split(",") if k.strip()]
        ws_hints = [w.strip() for w in args.workspace_hints.split(",") if w.strip()]
        entry = ModelSwitchGate(registry_path=reg_p).record_calibration_entry(
            task_id=args.task_id,
            domain_profile=args.domain or args.task_id,
            keywords=kws,
            tier=args.tier,
            recommended_model=args.model,
            thinking_level=args.thinking,
            source_level=args.source_level,
            evidence=args.evidence,
            allow_orchestrator=args.allow_orchestrator,
            workspace_hints=ws_hints,
        )
        print(json.dumps(entry, ensure_ascii=False, indent=2))
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "model-probe":
        from agy_builder.model_calibration_gate import build_model_switch_pre_invocation

        probes = [
            {
                "case": "auto_passthrough",
                "payload": {"invocationNum": 1, "modelName": "auto", "lastUserInput": "帮我做这四个百页标书的跨册交叉反证审计"},
            },
            {
                "case": "underpowered_terminate",
                "payload": {"invocationNum": 1, "modelName": "Gemini 4 Hydrogen (Low)", "lastUserInput": "帮我做这四个百页标书的跨册交叉反证审计"},
            },
            {
                "case": "overkill_terminate",
                "payload": {"invocationNum": 1, "modelName": "Gemini 4 Carbon (High)", "lastUserInput": "把这份文档里两个错别字改一下"},
            },
        ]
        results = []
        for item in probes:
            res = build_model_switch_pre_invocation(item["payload"])
            results.append(
                {
                    "case": item["case"],
                    "terminationBehavior": res.get("terminationBehavior", ""),
                    "has_error": bool(res.get("injectSteps")),
                }
            )
        if args.json:
            print(json.dumps({"probes": results}, ensure_ascii=False, indent=2))
        else:
            for r in results:
                print(f"[model-probe] {r['case']}: termination={r['terminationBehavior'] or 'none'} | injected={r['has_error']}")
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "advise":
        if getattr(args, "guide", False) or (not args.prompt and not getattr(args, "files", None)):
            print(gk.orchestrator.format_daily_thinking_guide())
            sys.exit(0)
        res = gk.advise_model(
            args.prompt,
            files=getattr(args, "files", None),
            page_count=getattr(args, "pages", None),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif getattr(args, "brief", False):
            print(res["tier_advice"]["one_line_banner"])
        else:
            print(gk.orchestrator.format_report(res))
        sys.exit(0)
    elif action == "handover":
        print(f"📡 正在生成并分发反重力跨模型无缝接力工件 (目标: {args.model.upper()}) ...")
        dispatch_res = gk.dispatch_handover(
            target_model=args.model,
            target_file=args.file,
            instruction=args.instruction
        )
        print("=" * 60)
        print(f"📋 反重力客户端跨模型接力 Prompt (目标: {args.model.upper()})")
        print("=" * 60)
        print(dispatch_res["prompt"])
        print("=" * 60)
        clip_status = "✅ 已自动装载至 Windows 剪贴板 (直接 Ctrl+V 即可)" if dispatch_res["clipboard_success"] else "⚠️ 剪贴板写入失败，请手动复制上方内容"
        print(f"📋 [系统剪贴板]: {clip_status}")
        print(f"🚀 [全局飞地总线]: 已投递至 {dispatch_res['enclave_json']}")
        print(f"💡 [一句话免复制接力]: 在 Claude 窗口输入 \"读取飞地接力\" 或直接按 Ctrl+V 瞬间接力！")
        print("=" * 60)
        sys.exit(0)
    elif action == "probe-doc":
        target_file = Path(args.file).resolve()
        if args.chapter:
            res = gk.doc_inspector.extract_slice(target_file, chapter_title=args.chapter, max_chars=args.max_chars)
            print("=" * 60)
            print(f"📖 章节切片抽取: 《{target_file.name}》 -> [{args.chapter}]")
            print("=" * 60)
            if res.get("success"):
                print(res["content"])
                if res.get("truncated"):
                    print(f"\n⚠️ {res.get('truncation_notice')}")
            else:
                print(f"❌ 抽取失败: {res.get('error')}")
            sys.exit(0)
        else:
            meta = gk.doc_inspector.inspect(target_file)
            print("=" * 60)
            print(f"📋 离线大文档体检报告: 《{meta.get('filename')}》")
            print("=" * 60)
            print(f"物理大小: {meta.get('size_kb')} KB ({meta.get('size_bytes')} 字节)")
            print(f"文本行数: {meta.get('line_count')} 行 | 字符数: {meta.get('char_count')} 字")
            print(f"预估能耗: ~{meta.get('estimated_tokens')} Tokens")
            print(f"风险评级: {meta.get('risk_level')}")
            print(f"安全建议: {meta.get('advice')}")
            print(f"识别章节: 共 {meta.get('chapters_count')} 章")
            if meta.get("chapters"):
                print("-" * 60)
                print("大纲提要 (前 10 章):")
                for ch in meta.get("chapters")[:10]:
                    print(f"  * [L{ch['line_number']}] {ch['title']}")
            print("=" * 60)
            sys.exit(0)
    elif action == "diff-docs":
        res = gk.doc_inspector.diff_summary(args.file_a, args.file_b, max_diff_samples=args.samples)
        print("=" * 60)
        print(f"🔍 离线大文档轻量对比摘要")
        print("=" * 60)
        if not res.get("success"):
            print(f"❌ 对比失败: {res.get('error')}")
            sys.exit(1)
        print(f"文档 A: {res['file_a']}")
        print(f"文档 B: {res['file_b']}")
        print(f"文本相似度: {round(res['similarity_ratio'] * 100, 2)}%")
        print(f"变更统计: +{res['additions']} 行新增, -{res['deletions']} 行删除 (共 {res['total_diff_events']} 处变更)")
        print("-" * 60)
        print(f"样本变更片段 (展示前 {len(res['sample_diffs'])} 处，杜绝 dump 全文):")
        for s in res["sample_diffs"]:
            print(f"  {s}")
        print("=" * 60)
        sys.exit(0)
    elif action == "receive":
        target_path = gk._resolve_target_dir(args.target)
        payload = None
        if args.file:
            payload = Path(args.file).read_text(encoding="utf-8")
        res = AGYGatekeeper.receive_handover(
            project_path=str(target_path),
            handover_payload=payload,
            auto_verify=not args.no_verify
        )
        print("=" * 60)
        print("📥 跨模型回流工件接收与合入")
        print("=" * 60)
        if res.get("success"):
            print(f"✅ 成功更新文件: {', '.join(res['updated_files'])}")
            if res.get("verified"):
                print("🟢 物理冒烟回归测试 100% 满绿通过！")
            elif not args.no_verify:
                print("⚠️ 冒烟测试未通过，请检查润色改动！")
        else:
            print(f"❌ 合入失败: {res.get('error')}")
            sys.exit(1)
        sys.exit(0)
    elif action == "audit-claims":
        res = gk.audit_claims(args.target)
        print("=" * 60)
        print("🔍 AGY-OS 认知诚实与事实溯源门禁审查 (Epistemic Gate)")
        print("=" * 60)
        print(f"审查目标: {res.get('filename')}")
        print(f"证据置信度评级: {res.get('confidence_tier')}")
        print("-" * 60)
        if res["passed"]:
            print("门禁结论: 🟢 PASS - 事实交底规范，无伪权威或违规量化口嗨断言！")
            sys.exit(0)
        else:
            print(f"门禁结论: 🔴 FAIL - 发现 {len(res['violations'])} 处认知诚实/事实溯源违规:")
            for i, v in enumerate(res["violations"], 1):
                print(f"  [{i}] [{v.get('severity')}] {v.get('type')}: {v.get('message')}")
                if v.get("matched"):
                    print(f"      涉事片段: '{v.get('matched')}' (第 {v.get('line_number', 1)} 行)")
            print("-" * 60)
            print(f"💡 {res.get('advice')}")
            sys.exit(1 if args.strict else 0)
    elif action == "slice-doc":
        target_file = Path(args.file).resolve()
        if not target_file.exists():
            print(f"❌ 文件不存在: {target_file}")
            sys.exit(1)

        if args.dispatch:
            res = gk.doc_inspector.dispatch_enclave_slice(
                target_file,
                by_chapter=args.by_chapter,
                chunk_size=args.chunk_size,
                overlap=args.overlap,
                caller="gatekeeper_cli"
            )
            print("=" * 60)
            print(f"🚀 大文档飞地异步切片任务已分发: 《{target_file.name}》")
            print("=" * 60)
            print(f"任务 ID: {res['task_id']}")
            print(f"切片总数: {res['total_chunks']} 个")
            print(f"清单文件: {res['manifest_path']}")
            print(f"缓存目录: {res['cache_dir']}")
            print("📡 已向飞地总线广播 doc.slice_ready 事件与命名管道唤醒信号！")
            print("=" * 60)
        else:
            manifest = gk.doc_inspector.slice_document(
                target_file,
                by_chapter=args.by_chapter,
                chunk_size=args.chunk_size,
                overlap=args.overlap
            )
            print("=" * 60)
            print(f"🔪 大文档语义切片结果: 《{manifest.get('filename')}》")
            print("=" * 60)
            print(manifest.get("summary"))
            print("-" * 60)
            for c in manifest.get("chunks", [])[:10]:
                title = f" [{c['chapter_title']}]" if c.get("chapter_title") else ""
                print(f"  • 切片 #{c['chunk_index']}{title}: L{c['start_line']}~L{c['end_line']} | {c['char_count']} 字 | ~{c['estimated_tokens']} Tokens")
            if manifest.get("total_chunks", 0) > 10:
                print(f"  • ... 另有 {manifest.get('total_chunks') - 10} 个切片")
            print("=" * 60)
        sys.exit(0)
    elif action == "qa":
        import agy
        target_path = Path.cwd() if args.target == "current" else Path(args.target).resolve()
        if args.task_dir:
            res = agy.media_qa.inspect_task_dir(args.task_dir)
        else:
            res = agy.qa_check(target_path)
        print("=" * 60)
        print(res.get("badge", ""))
        print("=" * 60)
        print(f"综合得分: {res.get('score', 0):.0f} / 100")
        print(f"任务目录: {res.get('task_dir', '')}")
        if res.get("checks"):
            print("-" * 60)
            print("细项检查:")
            for k, c_info in res["checks"].items():
                print(f"  • [{c_info.get('status', 'N/A')}] {k}: {c_info.get('message', '')}")
        if res.get("errors"):
            print("-" * 60)
            print("🚨 缺陷清单:")
            for err in res["errors"]:
                print(f"  ❌ {err}")
        if res.get("warnings"):
            print("-" * 60)
            print("⚠️ 优化提示:")
            for w in res["warnings"]:
                print(f"  ⚠️ {w}")
        print("=" * 60)
        sys.exit(0 if res.get("passed", False) else 1)
    elif action == "catalog-docs" or action == "scan-docs" or action == "scan":
        target_dir = Path(args.path).resolve()
        if not target_dir.exists():
            print(f"❌ 目标目录不存在: {target_dir}")
            sys.exit(1)
        print(f"🚀 正在对目标文档库执行 0-Token 离线内容指纹穿透编目: {target_dir} ...")
        res = gk.doc_cataloger.catalog(
            directory=target_dir,
            output_dir=args.output,
            export_excel=not args.no_excel,
            use_cache=not args.no_cache,
            max_workers=args.workers
        )
        if not res.get("success"):
            print(f"❌ 编目失败: {res.get('error')}")
            sys.exit(1)

        summary = res["summary"]
        print("=" * 60)
        print(f"📚 海量离线文档资产大盘编目完毕: 《{target_dir.name}》")
        print("=" * 60)
        print(f"• 扫描文件总数: {summary['total_files']} 份")
        print(f"• 识别标准代号: {summary['recognized_codes']} 份")
        print(f"• 扫描件/纯图片: {summary['scanned_documents']} 份")
        print("• 业务领域分布:")
        for cat, cnt in summary.get("categories", {}).items():
            print(f"  - {cat}: {cnt} 份")
        print("-" * 60)
        print(f"📄 资产清单 Manifest: {res.get('manifest_file')}")
        if res.get("excel_file"):
            print(f"📊 资产大盘 Excel: {res.get('excel_file')}")
        if res.get("csv_file"):
            print(f"📑 资产台账 CSV: {res.get('csv_file')}")
        print("=" * 60)
        sys.exit(0)
    elif action == "search-catalog":
        manifest_p = Path(args.manifest).resolve()
        if not manifest_p.exists():
            print(f"❌ 清单文件不存在: {manifest_p}")
            sys.exit(1)
        results = gk.doc_cataloger.search_catalog(
            manifest_or_path=manifest_p,
            query=args.query,
            standard_code=args.code,
            category=args.category
        )
        print("=" * 60)
        print(f"🔍 文档清单穿透检索结果 (匹配到 {len(results)} 份文档)")
        print("=" * 60)
        for i, item in enumerate(results[:20], 1):
            scanned_tag = " [📷纯图扫描件]" if item.get("is_scanned") else ""
            print(f"[{i}] {item.get('official_title')} | 代号: {item.get('standard_code')}{scanned_tag}")
            print(f"    分类: {item.get('category')} | 路径: {item.get('relative_path')}")
            if item.get("key_metrics"):
                print(f"    标签: {', '.join(item['key_metrics'])}")
            print("-" * 60)
        if len(results) > 20:
            print(f"另有 {len(results) - 20} 份匹配文档未展开。")
        print("=" * 60)
        sys.exit(0)
    elif action == "spec":
        import agy
        info = agy.spec(section=args.section)
        print("=" * 60)
        print(f"📜 {info['title']}")
        print("=" * 60)
        print(f"规范路径: {info['spec_path']}")
        print(f"规范状态: {'🟢 已就绪' if info['exists'] else '🔴 缺失'}")
        print("\n🏛️ 核心五大工程支柱:")
        for p in info["pillars"]:
            print(f"  • {p}")
        print("-" * 60)
        print("💡 执行提示: 请阅读 docs/ENGINEERING_SPECIFICATION.md 查阅 15 项核心硬门禁与速查指南。")
        print("=" * 60)
        sys.exit(0)
    elif action == "audit-spec":
        from agy_builder.spec_auditor import SpecAuditor
        res = gk.audit_spec(args.target)
        print("=" * 60)
        print(f"🛡️  全生命周期工程规范合规审计报告: 《{res['project_name']}》")
        print("=" * 60)
        status_tag = "🟢 [COMPLIANT 达标]" if res["compliant"] else "🔴 [NON-COMPLIANT 不达标]"
        print(f"合规评定: {status_tag} | 得分: {res['score']}/100")
        print(f"目标路径: {res['project_path']}")
        print("-" * 60)
        print("细项检查:")
        name_map = {item[0]: item[1] for item in SpecAuditor.CRITICAL_CHECKS}
        for k, ok in res["checks"].items():
            icon = "✅" if ok else "❌"
            ch_name = name_map.get(k, k)
            print(f"  {icon} {ch_name} ({k})")
        if res["violations"]:
            print("-" * 60)
            print("🚨 违规与缺陷项:")
            for v in res["violations"]:
                print(f"  ❌ {v}")
        print("=" * 60)
        sys.exit(0 if res["compliant"] else 1)
    elif action == "audit-task":
        from agy_builder.expert_engine import DeliberationEngine
        from agy_builder.substrate_paths import SubstratePaths
        target_name = args.target or "current"
        if target_name in ["current", ".", ""]:
            target_path = Path.cwd()
        else:
            sp = SubstratePaths()
            resolved = sp.resolve_app(target_name)
            target_path = resolved if resolved else Path(target_name).resolve()

        topic = args.topic or "重大施工方案与任务联合会审"
        res = DeliberationEngine.audit(target_path, topic, force_full=args.force)

        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            if argv is not None:
                return 0
            sys.exit(0)

        mode = res.get("mode", "UNKNOWN")
        complexity = res.get("complexity", "")
        print("=" * 68)
        print(f"⚖️  《{target_path.name}》 专家智囊团联合审查 (Audit Task)")
        print(f"🎯 会审议题: {topic}")
        print(f"▶️ 会审模式: {mode} | 复杂度等级: {complexity}")
        print("=" * 68)

        opinions = res.get("expert_opinions", [])
        if opinions:
            print(f"📋 【{len(opinions)} 席专家背靠背独立评审意见】")
            for op in opinions:
                verdict = op.get("verdict", "PASS")
                icon = "🟢" if verdict == "PASS" else "🔴"
                print(f"\n  {icon} 【{op.get('name', '专家')}】 判定: {verdict}")
                for kf in op.get("key_findings", []):
                    print(f"     • 审查研判: {kf}")
                for rv in op.get("raised_vetos", []):
                    print(f"     ⚠️ 一票否决预警: {rv}")

        conflicts = res.get("conflicts", [])
        if conflicts:
            print("\n" + "-" * 68)
            print("⚡ 【多角色张力轴与核心矛盾对撞】")
            for cf in conflicts:
                print(f"  • 对撞轴 [{cf.get('tension', '')}] ({' vs '.join(cf.get('parties', []))})")
                print(f"    根源矛盾: {cf.get('core_contradiction', '')}")

        forks = res.get("decision_forks", [])
        if forks:
            print("\n" + "-" * 68)
            print("🔀 【决策分叉建议卡 (Decision Forks)】")
            for fk in forks:
                print(f"  📌 [{fk.get('fork_id', 'FORK')}] {fk.get('title', '')}")
                opt_a = fk.get("option_a", {})
                opt_b = fk.get("option_b", {})
                if opt_a:
                    print(f"     ▶ {opt_a.get('name', '方案 A')}: {opt_a.get('action', '')}")
                if opt_b:
                    print(f"     ▶ {opt_b.get('name', '方案 B')}: {opt_b.get('action', '')}")
                if fk.get("recommendation"):
                    print(f"     💡 推荐决断: {fk.get('recommendation')}")

        if not args.no_save:
            try:
                art_dir = target_path / "artifacts"
                art_dir.mkdir(parents=True, exist_ok=True)
                import time
                ts = time.strftime("%Y%m%d_%H%M%S")
                art_file = art_dir / f"audit_task_{ts}.md"
                lines = [
                    f"# 📋 专家智囊团联合审查报告：{topic}",
                    "",
                    f"- **会审工程**：`{target_path.name}`",
                    f"- **会审模式**：`{mode}` (`{complexity}`)",
                    f"- **审查时间**：`{time.strftime('%Y-%m-%d %H:%M:%S')}`",
                    "",
                    "---",
                    "",
                    "## 一、 专家背靠背独立判定",
                    ""
                ]
                for op in opinions:
                    lines.append(f"### 席位：{op.get('name', '')} ({op.get('verdict', '')})")
                    lines.append(f"- **张力轴**：{op.get('tension_axis', '')}")
                    for kf in op.get("key_findings", []):
                        lines.append(f"- **研判**：{kf}")
                    for rv in op.get("raised_vetos", []):
                        lines.append(f"- ⚠️ **一票否决预警**：{rv}")
                    lines.append("")

                if conflicts:
                    lines.append("## 二、 核心矛盾与张力对撞")
                    for cf in conflicts:
                        lines.append(f"- **对撞轴**：`{cf.get('tension', '')}` ({' vs '.join(cf.get('parties', []))})")
                        lines.append(f"  - 矛盾成因：{cf.get('core_contradiction', '')}")
                    lines.append("")

                if forks:
                    lines.append("## 三、 决策分叉建议")
                    for fk in forks:
                        lines.append(f"### {fk.get('fork_id', '')}: {fk.get('title', '')}")
                        opt_a = fk.get('option_a', {})
                        opt_b = fk.get('option_b', {})
                        if opt_a:
                            lines.append(f"- **{opt_a.get('name', 'A')}**：{opt_a.get('action', '')}")
                        if opt_b:
                            lines.append(f"- **{opt_b.get('name', 'B')}**：{opt_b.get('action', '')}")
                        if fk.get('recommendation'):
                            lines.append(f"- **💡 推荐抉择**：{fk.get('recommendation')}")
                        lines.append("")

                with open(art_file, "w", encoding="utf-8") as af:
                    af.write("\n".join(lines))
                print("\n" + "-" * 68)
                print(f"💾 审查报告工件已成功持久化落盘: {art_file}")
            except Exception as e:
                sys.stderr.write(f"⚠️ 保存工件异常: {e}\n")

        print("=" * 68)
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "audit-spec":
        from agy_builder.spec_auditor import SpecAuditor
        res = gk.audit_spec(args.target)
        print("=" * 60)
        print(f"🛡️  全生命周期工程规范合规审计报告: 《{res['project_name']}》")
        print("=" * 60)
        status_tag = "🟢 [COMPLIANT 达标]" if res["compliant"] else "🔴 [NON-COMPLIANT 不达标]"
        print(f"合规评定: {status_tag} | 得分: {res['score']}/100")
        print(f"目标路径: {res['project_path']}")
        print("-" * 60)
        print("细项检查:")
        name_map = {item[0]: item[1] for item in SpecAuditor.CRITICAL_CHECKS}
        for k, ok in res["checks"].items():
            icon = "✅" if ok else "❌"
            ch_name = name_map.get(k, k)
            print(f"  {icon} {ch_name} ({k})")
        if res["violations"]:
            print("-" * 60)
            print("🚨 违规与缺陷项:")
            for v in res["violations"]:
                print(f"  ❌ {v}")
        print("=" * 60)
        if argv is not None:
            return 0 if res["compliant"] else 1
        sys.exit(0 if res["compliant"] else 1)
    elif action == "name":
        from ..naming_scout import NamingScout
        scout = NamingScout()
        proposal = scout.analyze(args.query, domain=args.domain, role_type=args.role_type)
        if args.format == "text":
            print(proposal.render_dashboard())
        elif args.format == "json":
            from ..fast_json import dumps
            print(dumps(proposal.to_dict()))
        elif args.format == "subagent":
            from ..fast_json import dumps
            print(dumps(proposal.to_subagent_payload()))
        elif args.format == "skill":
            print(proposal.to_skill_frontmatter())
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "calibrate-title":
        from ..title_calibrator import TitleCalibrator, is_valid_uuid, is_cid_like
        tc = TitleCalibrator()

        # 1. 幽灵工件清理模式
        if getattr(args, "clean_ghosts", False):
            cleaned = tc.clean_ghost_annotations()
            print(f"🧹 已成功清理 {len(cleaned)} 个非法幽灵注解工件 (*.pbtxt)！")
            for c in cleaned:
                print(f"  • 已移除幽灵工件: {c.name}")
            if argv is not None:
                return 0
            sys.exit(0)

        # 2. 全量校准模式
        if args.all or args.cid == "all":
            res = tc.calibrate_all()
            print(f"🧹 已全量巡检并成功校准 {len(res)} 个会话的原生中文标题！")
            for r in res[:10]:
                print(f"  • [{r['cid'][:8]}] {r.get('old_title')} -> {r.get('new_title')}")
            if len(res) > 10:
                print(f"  ... 另有 {len(res) - 10} 个历史会话已更新。")
        else:
            cid = args.cid
            forced_title = args.title

            # 智能纠偏防呆门禁：若位置参数传入的是汉字/自然语言标题而非 CID，自动重定向为 forced_title 并将 cid 设为 current
            if cid and not is_cid_like(cid) and cid not in ["current", ".", ""]:
                if not forced_title:
                    forced_title = cid
                cid = "current"

            if cid in ["current", ".", ""]:
                cid = tc.resolve_current_cid(target_dir=Path.cwd())
            elif not is_valid_uuid(cid) and is_cid_like(cid):
                # 尝试短前缀匹配
                matches = [p.stem for p in tc.annotations_dir.glob(f"{cid}*.pbtxt") if is_valid_uuid(p.stem)]
                if len(matches) == 1:
                    cid = matches[0]

            if not cid or not is_valid_uuid(cid):
                print(f"❌ 未定位到有效 UUID 会话 ID (输入: '{args.cid}')")
                sys.exit(1)

            res = tc.calibrate_session(cid, forced_title=forced_title)
            print(f"✅ 会话 [{cid[:8]}] 标题校准完成: '{res.get('old_title')}' -> '{res.get('new_title', res.get('title'))}'")
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "provenance":
        from ..provenance_ledger import ProvenanceLedger
        ledger = ProvenanceLedger(args.target)
        if args.subaction == "init":
            dossier_data = None
            if args.from_dossier:
                dp = Path(args.from_dossier)
                if dp.exists():
                    dossier_data = json.loads(dp.read_text(encoding="utf-8"))
            res = ledger.init_ledger(parent_dossier=dossier_data)
            print(f"✅ 溯源账本初始化成功: {res['project_name']}")
            print(f"   • 账本文件: {ledger.ledger_file}")
            print(f"   • 溯源大典: {ledger.summary_file}")
        elif args.subaction == "record-evolution":
            if not (args.friction and args.cause and args.healing and args.test):
                print("❌ 错误: 记录实战履历需要提供 --friction, --cause, --healing 与 --test 参数")
                sys.exit(1)
            res = ledger.record_evolution(args.friction, args.cause, args.healing, args.test)
            print(f"✅ 实战自愈事件记账成功: {res['event_id']}")
            print(f"   • 翻车踩坑: {res['friction']}")
            print(f"   • 自愈措施: {res['healing_action']}")
        elif args.subaction == "audit":
            res = ledger.audit_integrity()
            print("=" * 60)
            print(f"🛡️ 工程全生命周期溯源完整性审计: 《{ledger.project_dir.name}》")
            print("=" * 60)
            print(f"合规评定: {'🟢 [COMPLIANT 达标]' if res['compliant'] else '⚠️ [NON_COMPLIANT 待完善]'} | 得分: {res['score']}/100")
            print(f"指标明细: {res['metrics']}")
            print("=" * 60)
        elif args.subaction == "summary":
            print(ledger.summary_file.read_text(encoding="utf-8") if ledger.summary_file.exists() else "暂无溯源纪要，请先执行 init")
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "adr":
        from ..provenance_ledger import ProvenanceLedger
        ledger = ProvenanceLedger(args.target)
        adr_p = ledger.record_adr(
            title=args.title,
            context=args.context,
            decision=args.decision,
            consequences=args.consequences,
            status=args.status
        )
        print(f"✅ 架构决策记录 (ADR) 已落盘: {adr_p.name}")
        print(f"   • 路径: {adr_p}")
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "doc-audit":
        from ..doc_mutator import OfficeDocMutator
        mutator = OfficeDocMutator()
        
        sp = Path(args.source)
        tp = Path(args.target)
        if not sp.exists() or not tp.exists():
            print(f"❌ 错误: 源数据或目标数据文件不存在: {args.source} / {args.target}")
            if argv is not None:
                return 1
            sys.exit(1)

        src_data = json.loads(sp.read_text(encoding="utf-8"))
        tgt_data = json.loads(tp.read_text(encoding="utf-8"))

        report = mutator.triple_check(
            source_data=src_data,
            target_extracted=tgt_data,
            id_key=args.id_key,
            name_key=args.name_key,
            post_key=args.post_key
        )

        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            print("=" * 60)
            print("🛡️ SPEC-13 办公与工程文书级三检硬核验报告 (Triple-Check)")
            print("=" * 60)
            status_tag = "🟢 [PASS 满绿通过]" if report.is_passed else f"🔴 [FAILED 拦截: 退出码 {report.exit_code}]"
            print(f"核验状态: {status_tag}")
            print(f"数据基数: 源名单 {report.total_source} 项 | 目标文档 {report.total_target} 项")
            print("-" * 60)
            if report.is_passed:
                print("✨ 100% 确定性双向对撞吻合，无截断、无错别字、预填标记与评语已合规留白！")
            else:
                print("🚨 拦截违规清单:")
                for v in report.violations:
                    print(f"  ❌ {v}")
            print("=" * 60)
        
        if argv is not None:
            return report.exit_code
        sys.exit(report.exit_code)
    elif action == "check-domain" or action == "domain-gate":
        from ..domain_asset_gate import DomainAssetBundle, AssetReadinessGate, AssetReadinessError
        bundle = DomainAssetBundle(
            domain_id=args.domain,
            domain_name=args.name or args.domain,
            exemplar_path=Path(args.exemplar)
        )
        gate = AssetReadinessGate(min_exemplar_chars=args.min_chars)
        try:
            is_ready, details = gate.verify_readiness(bundle)
            if args.json:
                from ..fast_json import dumps
                print(dumps({"status": "PASS", "domain_id": args.domain, "details": details}))
            else:
                print("=" * 65)
                print("🛡️ SPEC-25 领域资产包就绪度门禁 (Domain Asset Readiness Gate)")
                print("=" * 65)
                print(f"领域标识: {args.domain} ({bundle.domain_name})")
                print(f"样本路径: {bundle.exemplar_path}")
                print(f"门禁判定: 🟢 PASS | {details}")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)
        except AssetReadinessError as err:
            if args.json:
                from ..fast_json import dumps
                print(dumps({"status": "FAIL", "domain_id": args.domain, "error": str(err)}))
            else:
                print("=" * 65)
                print("🛑 SPEC-25 领域资产包就绪度门禁阻断 (Domain Asset Readiness Gate)")
                print("=" * 65)
                print(f"领域标识: {args.domain} ({bundle.domain_name})")
                print(f"样本路径: {bundle.exemplar_path}")
                print(f"门禁判定: 🔴 BLOCKED | 物理阻断原因:\n{err}")
                print("=" * 65)
            if argv is not None:
                return 1
            sys.exit(1)
    elif action == "triage":
        res = gk.triage(args.query)
        if args.json:
            from ..fast_json import dumps
            print(dumps(res))
        else:
            print("=" * 65)
            print("🚦 立项三问物理分流判决看板 (LeanProjectTriager)")
            print("=" * 65)
            print(f"输入需求: {args.query}")
            print(f"分配轨道: [{res['track']}]")
            print(f"执行模式: [{res['mode']}]")
            print(f"真值来源: [{res.get('truth_source', 'DETERMINISTIC_SYSTEM')}] | 治理范式: [{res.get('governance_paradigm', 'CONTRACT_FIRST')}]")
            print(f"骨架权限: [{'允许重型骨架' if res['allow_heavy_skeleton'] else '严禁起手建骨架 (必须示踪弹)'}]")
            print("-" * 65)
            print(f"建议方案: {res['recommendation']}")
            print(f"判定理由: {res['rationale']}")
            if res.get("auto_gate_directives"):
                print("自动门禁指令:")
                for directive in res["auto_gate_directives"]:
                    print(f"  - {directive}")
            print("=" * 65)
        if argv is not None:
            return 0
        sys.exit(0)
    elif action == "verify-delivery":
        try:
            res = gk.verify_delivery(
                args.target,
                min_words=args.min_words,
                relax_mechanical_quotas=getattr(args, "relax_quotas", False),
            )
            if args.json:
                from ..fast_json import dumps
                print(dumps(res))
            else:
                print("=" * 65)
                print("🏁 出口交付物理防伪与三检核验看板 (DeliveryAuditor)")
                print("=" * 65)
                print(f"目标文件: {args.target}")
                print(f"物理判定: 🟢 [VERIFIED PASS]")
                print(f"实际汉字: {res['word_count']} 字 (达标 >= {args.min_words})")
                print(f"违禁词目: 0 项命中")
                print("=" * 65)
            if argv is not None:
                return 0
            sys.exit(0)
        except AssertionError as e:
            if args.json:
                from ..fast_json import dumps
                print(dumps({"is_valid": False, "error": str(e)}))
            else:
                print("=" * 65)
                print("🛑 出口交付物理门禁硬拦截 (REJECTED)")
                print("=" * 65)
                print(f"拦截原因: {e}")
                print("=" * 65)
            if argv is not None:
                return 1
            sys.exit(1)
    else:
        return None
    return 0
