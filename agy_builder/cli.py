"""
Antigravity 2.0 & Gemini Project Builder - Terminal Interactive CLI
支持 5 阶全生命周期：开源调研 -> 可行性研究 -> 技术规划 -> 工程构建 -> 多轮自动化测试
"""
import os
import sys
import json
import argparse
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# 针对 Windows 控制台编码配置 UTF-8 避免 GBK 编码异常
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception as e:
        logger.debug("控制台编码重设降级: %s", e)

from .models import ProjectBuildConfig
from .substrate_paths import default_desktop_dir
from .templates_registry import PROJECT_TEMPLATES, AVAILABLE_SKILLS, AVAILABLE_MCPS
from .generator import AntigravityProjectGenerator
from .snapshot_manager import SnapshotManager
from .log_analyzer import LogAnalyzer
from .upgrader import ProjectUpgrader
from .github_scout import GitHubScout
from .feasibility_analyzer import FeasibilityAnalyzer
from .test_orchestrator import MultiRoundTestOrchestrator
from .host_radar import HostEnvironmentInspector, UpdateRadar, FleetDoctor

def print_banner():
    banner = """
    ╔══════════════════════════════════════════════════════════════════╗
    ║                                                                  ║
    ║    🌌 反重力 2.0 & Gemini 大模型专属【项目构建器】              ║
    ║    5-Stage Full Lifecycle Agentic Engineering Workbench          ║
    ║    开源调研 ➔ 可行性研究 ➔ 架构规划 ➔ 工程落地 ➔ 多轮测试       ║
    ║                                                                  ║
    ╚══════════════════════════════════════════════════════════════════╝
    """
    print(banner)

def interactive_mode():
    """终端交互式菜单模式 (双击批处理或未传参启动时自动进入)"""
    while True:
        print_banner()
        print("💡 请选择您要执行的核心功能（输入序号并回车）：")
        print("  [1] 🚀 创建新反重力工程 (create)")
        print("  [2] 🔍 GitHub 相似开源项目调研 (scout)")
        print("  [3] 📊 项目技术可行性与风险评估 (feasibility)")
        print("  [4] 🧪 执行 3 轮全自动化回归测试 (test)")
        print("  [5] 🛠️ 一键读取日志执行智能修复与无损升级 (repair)")
        print("  [6] 📈 扫描运行记录 Transcripts 进行健康体检 (analyze)")
        print("  [7] ⏪ 查看历史版本快照 (snapshots)")
        print("  [8] 🧠 智能体运行日志自我反思与认知复盘 (reflect)")
        print("  [9] 📚 查看 GitHub 优秀架构知识库 (memory)")
        print("  [10] 🩺 工程全科体检与自动修复 (doctor)")
        print("  [11] 📐 模板配置漂移检测 (drift)")
        print("  [12] 🏛️ 开源标杆五维深度演进考古 (archaeology)")
        print("  [13] 🔄 一键全域同步升级桌面已有工程 (upgrade-all)")
        print("  [14] 🛰️ 反重力客户端宿主感知与更新雷达 (host-radar)")
        print("  [15] 🩺 桌面工程舰队规范健康巡检 (fleet-doctor)")
        print("  [16] 🌌 AGY-OS 底座中枢与工单流水线 (substrate)")
        print("  [0] 🚪 退出构建器")
        try:
            choice = input("\n👉 请输入选项 [0-16]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n👋 已退出项目构建器。")
            break

        if choice == "0":
            print("👋 已退出项目构建器。")
            break
        elif choice == "1":
            p_name = input("请输入项目名称 (默认: my-antigravity-app): ").strip() or "my-antigravity-app"
            p_dir = input(r"请输入输出目录 (默认: 桌面): ").strip() or str(Path.home() / "Desktop")
            print("可用模板: " + ", ".join(PROJECT_TEMPLATES.keys()))
            tpl_id = input("请输入模板 ID (默认: universal-agent-starter): ").strip() or "universal-agent-starter"
            tpl = PROJECT_TEMPLATES.get(tpl_id, PROJECT_TEMPLATES["universal-agent-starter"])
            config = ProjectBuildConfig(project_name=p_name, output_dir=p_dir, template_id=tpl_id, selected_skills=tpl.default_skills, selected_mcp=tpl.default_mcp)
            generator = AntigravityProjectGenerator(config)
            res = generator.generate()
            print(f"✅ [Antigravity Builder] 成功生成工程: {res['project_path']}")
            if res.get("verification_report"):
                vr = res["verification_report"]
                status_text = "✅ 100% 满绿全部通过 (PASS)" if vr.get("total_passed") else "⚠️ 存在未通过项"
                print(f"🧪 [构建流水线自动门禁] 状态: {status_text}")
                for r in vr.get("rounds", []):
                    sym = "✔" if r.get("passed") else "✘"
                    print(f"   {sym} {r.get('name')}")
        elif choice == "2":
            idea = input("请输入您的项目创意描述: ").strip()
            kw = input("请输入检索关键词 (可留空自动抽象): ").strip()
            if idea or kw:
                scout = GitHubScout()
                res = scout.analyze_and_propose(idea, kw)
                print(f"\n🧩 [技术积木自动抽象] 识别出 {len(res.get('extracted_primitives', []))} 项底层工程维度:")
                for p in res.get("extracted_primitives", []):
                    print(f"  • {p['name']} ➔ 检索词: '{p['search_query']}'")
                print(f"\n🌟 [全球顶尖开源流派对标] 匹配到 {res['found_repos_count']} 个核心开源架构:")
                for repo in res.get("repos", []):
                    print(f"  - [{repo['full_name']}] ⭐{repo['stars']} ({repo.get('language', '多语言')})")
                    print(f"    🔗 {repo['html_url']}")
                print("\n💡 [核心架构借鉴与避坑建议]:")
                for apt in res.get("adoption_points", []):
                    print(f"  ▶ {apt['repo_name']} [{apt.get('category', '')}]:")
                    for a in apt.get("adoptable_aspects", []):
                        print(f"    💡 {a}")
        elif choice == "3":
            name = input("请输入评估项目名称: ").strip() or "demo-app"
            idea = input("请输入功能需求描述: ").strip() or "构建企业级智能体自动化中枢"
            analyzer = FeasibilityAnalyzer(name, idea)
            res = analyzer.evaluate()
            print(f"\n📊 可行性综合评分: {res['tech_feasibility']['score']}/100 - {res['verdict']}")
            print(f"📐 复杂度级别: {res['tech_feasibility'].get('complexity_level', 'MEDIUM')}")
            cost = res.get('token_cost_estimation', {})
            print(f"💰 Token 成本模型: 预计 ~{cost.get('projected_total_tokens', 0)} Tokens (Flash 80% / Pro 20%)")
            print(f"🛡️ 成本防御策略: {cost.get('token_guard_strategy', '')}")
            print(f"⚠️ 关键风险识别 ({len(res.get('risks', []))} 项):")
            for r in res.get("risks", []):
                print(f"  - [{r['level']}] {r['risk_title']}")
                print(f"    防御: {r['mitigation']}")
            if res.get("preemptive_defenses"):
                print(f"\n🛡️ 开源先驱血泪教训与事前防爆装甲 ({len(res['preemptive_defenses'])} 项):")
                for pd in res["preemptive_defenses"][:3]:
                    print(f"  - [标杆: {pd['source_benchmark']}]")
                    print(f"    陷阱: {pd['historical_trap']}")
                    print(f"    根治: {pd['preemptive_solution']}")
        elif choice == "4":
            target_dir = input("请输入待测试工程目录路径 (默认: 当前目录): ").strip() or "."
            orchestrator = MultiRoundTestOrchestrator(target_dir)
            report = orchestrator.run_all_rounds()
            status_sym = "✅" if report["total_passed"] else "❌"
            print(f"{status_sym} [多轮测试结果] 全部通过: {report['total_passed']}")
        elif choice == "5":
            target_dir = input("请输入待修复工程目录路径 (默认: 当前目录): ").strip() or "."
            analyzer = LogAnalyzer(target_dir)
            diag = analyzer.analyze()
            from .self_reflection_engine import SelfReflectionEngine
            reflector = SelfReflectionEngine(target_dir)
            ref_res = reflector.reflect_and_learn()
            print(f"📊 当前健康得分: {diag['health_score']}/100")
            upgrader = ProjectUpgrader(target_dir)
            up_res = upgrader.upgrade(skills_to_add=diag["suggested_skills"], mcps_to_add=diag["suggested_mcps"], rule_patches=diag["suggested_rules"] + ref_res["rule_amendments"])
            orchestrator = MultiRoundTestOrchestrator(target_dir)
            test_res = orchestrator.run_all_rounds()
            if test_res["total_passed"]:
                print(f"✅ 修复完成！快照 ID: {up_res['safety_snapshot_id']}, 测试结果: 全部通过 PASS (100% 满绿)")
            else:
                print(f"\n⚠️ [事务性防御熔断] 修复后自动化回归测试未全部通过，为防止工程受损，正在自动执行原子回退...")
                SnapshotManager.restore_snapshot(target_dir, up_res['safety_snapshot_id'])
                print(f"⏪ 已自动安全回退至修复前快照: {up_res['safety_snapshot_id']}")
                print("💡 提示：已安全止损，请排查具体错误日志。")
        elif choice == "6":
            target_dir = input("请输入目标工程目录 (默认: 当前目录): ").strip() or "."
            analyzer = LogAnalyzer(target_dir)
            rep = analyzer.analyze()
            print(f"📊 项目健康得分: {rep['health_score']}/100, 检测到 {len(rep['issues'])} 项建议。")
        elif choice == "7":
            target_dir = input("请输入工程目录 (默认: 当前目录): ").strip() or "."
            snapshots = SnapshotManager.list_snapshots(target_dir)
            if not snapshots:
                print("暂无快照记录。")
            for s in snapshots:
                print(f"ID: {s['snapshot_id']} | {s['created_at']} | {s['description']}")
        elif choice == "8":
            target_dir = input("请输入工程目录 (默认: 当前目录): ").strip() or "."
            from .self_reflection_engine import SelfReflectionEngine
            engine = SelfReflectionEngine(target_dir)
            res = engine.reflect_and_learn()
            print(f"🧠 反思完成！反思点: {res['reflections_count']} 条，内化规则: {len(res['rule_amendments'])} 条")
        elif choice == "9":
            from .github_knowledge_base import GitHubKnowledgeBase
            kb = GitHubKnowledgeBase()
            data = kb.load_knowledge()
            print(f"📚 [GitHub 开源精华记忆库] 当前已持久化记忆 {len(data)} 个经典开源项目的优秀架构：")
            for item in data:
                print(f"  🌟 {item['repo_name']} [{item.get('category', '通用')}] - 包含 {len(item.get('core_gems', []))} 个架构亮点")
        elif choice == "10":
            target_dir = input("请输入待体检工程目录 (默认: 当前目录): ").strip() or "."
            auto_fix = input("检测到缺陷时是否自动修复？(y/n, 默认: y): ").strip().lower() != "n"
            orch = MultiRoundTestOrchestrator(target_dir)
            doc_res = orch.doctor(fix=auto_fix)
            status_sym = "✅" if doc_res["healthy"] else "❌"
            print(f"\n{status_sym} 体检状态: {'健康 (100% 满绿)' if doc_res['healthy'] else '存在缺陷'}")
            if doc_res["fixed_issues"]:
                print(f"🔧 自动修复了 {doc_res['fixed_issues_count']} 项缺陷:")
                for fix in doc_res["fixed_issues"]:
                    print(f"  + {fix}")
        elif choice == "11":
            target_dir = input("请输入待检测工程目录 (默认: 当前目录): ").strip() or "."
            upgrader = ProjectUpgrader(target_dir)
            drift_res = upgrader.check_drift()
            status_sym = "✅" if not drift_res["is_drifted"] else "⚠️"
            print(f"\n{status_sym} 规范对齐评分: {drift_res['drift_score']}/100")
            if drift_res["is_drifted"]:
                print("检测到以下配置漂移:")
                for item in drift_res["drift_items"]:
                    print(f"  - {item}")
            else:
                print("🎉 未发现配置漂移，工程完全符合反重力 2.14 最新标准！")
        elif choice == "12":
            idea = input("请输入项目创意描述: ").strip() or "多智能体协同终端自愈系统"
            out_md = input("请输入考古报告导出路径 (留空默认在终端直接展示): ").strip()
            scout = GitHubScout()
            arch_res = scout.excavate_archaeology(idea, target_markdown=out_md if out_md else None)
            print(f"\n🏛️ 针对【{idea}】已完成开源深度演进考古，成功挖掘出 {len(arch_res['dossiers'])} 个先驱标杆档案：\n")
            for idx, d in enumerate(arch_res["dossiers"], 1):
                print(f"🌟 【标杆 {idx}】[{d['repo_name']}] ⭐{d['stars']} - {d['category']}")
                print(f"  💡 初心: {d['origin_motivation'][:90]}...")
                if d.get("solved_nightmares"):
                    sn = d["solved_nightmares"][0]
                    print(f"  🩸 历史大坑: {sn['nightmare']}")
                    print(f"     ➔ 根治: {sn['cure'][:70]}...")
                if d.get("current_open_bottlenecks"):
                    print(f"  ⚠️ 现存痛点: {d['current_open_bottlenecks'][0]}")
                if d.get("strategic_advantage_for_us"):
                    print(f"  🚀 降维超越: {d['strategic_advantage_for_us'][1]}\n")
            if out_md:
                print(f"📄 考古档案已完整导出至: {out_md}")
        elif choice == "13":
            t_dir = input(r"请输入桌面或工程目录路径 (默认: 桌面): ").strip() or str(Path.home() / "Desktop")
            print(f"\n🚀 开始全域同步升级: {t_dir} ...")
            res = ProjectUpgrader.upgrade_all_desktop_projects(t_dir)
            print(f"\n📊 批量同步升级完成: 成功 {res['upgraded_count']} 个，跳过 {res['skipped_count']} 个非反重力目录。")
            for up in res["upgraded_projects"]:
                zero_str = " (🪞 零压缩心智镜像宪章注入)" if up["is_zero_compression"] else ""
                print(f"  ✅ {up['project_name']}{zero_str} ➔ 升级后快照: {up['post_snapshot']}")
        elif choice == "14":
            print("\n🛰️ 正在扫描宿主反重力客户端环境与版本状态...")
            inspector = HostEnvironmentInspector()
            info = inspector.inspect()
            print(f"🏠 反重力安装状态: {'✅ 已安装' if info['antigravity_installed'] else '❌ 未探测到目录'}")
            print(f"📂 客户端根目录: {info['antigravity_dir']}")
            print(f"🧩 内置专属技能 ({info['builtin_skills_count']} 个):")
            for sk in info["builtin_skills"]:
                print(f"  • {sk['name']}")
            print(f"🔌 MCP 服务配置 ({info['mcp_servers_count']} 个):")
            for mcp in info["mcp_servers"]:
                print(f"  • {mcp['name']} (来源: {mcp['source']})")
            print(f"🧠 模型环境感知: {info['model_profile']['tier']} ({info['model_profile']['terminal_accuracy']})")

            print("\n📡 正在执行本地物理指纹与官方更新通道巡检...")
            radar = UpdateRadar()
            chk = radar.check_local_updates()
            print(f"指纹比对结果: {chk['message']} [当前指纹: {chk.get('current_fingerprint', 'N/A')}]")
            channels = radar.probe_remote_channels()
            for ch_name, ch_res in channels.items():
                status_str = f"🟢 正常 (HTTP {ch_res['status_code']})" if ch_res.get("accessible") else f"🔴 不可达 ({ch_res.get('error')})"
                print(f"  • 官方信道 [{ch_name}]: {status_str}")

        elif choice == "15":
            d_dir = input(r"请输入扫描根目录 (默认: 桌面): ").strip() or str(Path.home() / "Desktop")
            print(f"\n🩺 正在对 [{d_dir}] 舰队工程执行反重力 2.0 规范健康体检...")
            doctor = FleetDoctor(d_dir)
            reports = doctor.scan_fleet()
            print(f"📊 扫描完成！共探测到 {len(reports)} 个候选工程：\n")
            for rep in reports:
                sym = "🟢" if rep["health_level"] == "EXCELLENT" else ("🟡" if rep["health_level"] == "GOOD" else "🔴")
                print(f"{sym} [{rep['name']}] 规范得分: {rep['score']}/100 - {rep['health_level']}")
                if rep["issues"]:
                    for iss in rep["issues"]:
                        print(f"   ⚠️ {iss}")
                if rep["strengths"]:
                    for st in rep["strengths"][:2]:
                        print(f"   ✅ {st}")
                print()
        elif choice == "16":
            from .substrate_manager import SubstrateManager
            sm = SubstrateManager()
            ov = sm.get_overview()
            print("\n🌌 AGY-OS 底座中枢大盘：")
            print(f"  • 状态: {ov.get('kernel_status', 'OFFLINE')} | 版本: {ov.get('version', 'N/A')}")
            print(f"  • 挂载应用: {ov.get('total_apps', 0)} 个")
            
            feedbacks = sm.list_feedbacks()
            print(f"\n📝 业务 App 提报的底层工单 ({len(feedbacks)} 条):")
            if not feedbacks:
                print("  (暂无未处理的底层诉求工单)")
            for fb in feedbacks:
                p = fb.get("payload", {})
                print(f"  • [{p.get('feedback_type')}] 来自: {p.get('app_name')} | 标题: {p.get('title')}")
                print(f"    详情: {p.get('detail')}")
        else:
            print("⚠️ 无效选项，请重新输入。")
        
        try:
            input("\n按回车键继续...")
        except (EOFError, KeyboardInterrupt):
            break

def main():
    parser = argparse.ArgumentParser(description="Antigravity 2.0 & Gemini Project Builder CLI")
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # 1. scout (开源调研)
    p_scout = subparsers.add_parser("scout", help="GitHub 开源调研")
    p_scout.add_argument("--idea", type=str, required=True, help="项目想法描述")
    p_scout.add_argument("--keywords", type=str, default="", help="关键词 (可选，留空将自动进行技术积木语义抽象)")

    # 2. feasibility (可行性研究)
    p_feas = subparsers.add_parser("feasibility", help="技术与业务可行性研究")
    p_feas.add_argument("--name", type=str, required=True, help="项目名称")
    p_feas.add_argument("--idea", type=str, required=True, help="需求描述")

    # 3. create (项目构建)
    p_create = subparsers.add_parser("create", help="创建新项目")
    p_create.add_argument("--name", type=str, help="项目名称")
    p_create.add_argument("--template", type=str, choices=list(PROJECT_TEMPLATES.keys()), help="模板ID")
    p_create.add_argument("--dir", type=str, default=str(default_desktop_dir()), help="输出目录路径 (默认: 桌面)")
    p_create.add_argument("--skills", type=str, help="技能列表，逗号分隔")
    p_create.add_argument("--mcp", type=str, help="MCP列表，逗号分隔")

    # 4. test (多轮测试)
    p_test = subparsers.add_parser("test", help="执行多轮自动化测试与回归验证")
    p_test.add_argument("--dir", type=str, required=True, help="项目路径")

    # 5. analyze (日志诊断)
    p_analyze = subparsers.add_parser("analyze", help="诊断运行记录")
    p_analyze.add_argument("--dir", type=str, required=True, help="项目路径")

    # 6. upgrade (智能升级)
    p_upgrade = subparsers.add_parser("upgrade", help="智能升级项目")
    p_upgrade.add_argument("--dir", type=str, required=True, help="项目路径")
    p_upgrade.add_argument("--skills", type=str, help="追加技能列表")
    p_upgrade.add_argument("--mcp", type=str, help="追加MCP列表")

    # 7. snapshots (历史快照)
    p_snap = subparsers.add_parser("snapshots", help="列出历史快照")
    p_snap.add_argument("--dir", type=str, required=True, help="项目路径")

    # 8. rollback (版本回退)
    p_roll = subparsers.add_parser("rollback", help="秒级版本一键安全回退")
    p_roll.add_argument("--dir", type=str, required=True, help="项目路径")
    p_roll.add_argument("--snapshot", type=str, required=True, help="目标快照ID")

    # 9. reflect (运行日志自我反思与认知复盘)
    p_ref = subparsers.add_parser("reflect", help="执行智能体运行日志自我反思与规则内化")
    p_ref.add_argument("--dir", type=str, required=True, help="项目路径")

    # 10. memory (查看开源精华知识库)
    p_mem = subparsers.add_parser("memory", help="查看已沉淀记忆的 GitHub 优秀架构知识库")

    # 11. repair (一键深度读取工作日志、故障修复与升级)
    p_rep = subparsers.add_parser("repair", help="一键读取已有项目工作日志，执行智能诊断、故障修复与无损升级")
    p_rep.add_argument("--dir", type=str, required=True, help="项目路径")

    # 12. doctor (工程全科体检与自动修复)
    p_doc = subparsers.add_parser("doctor", help="工程全科体检与一键自动修复")
    p_doc.add_argument("--dir", type=str, default=".", help="项目路径 (默认: 当前目录)")
    p_doc.add_argument("--fix", action="store_true", help="自动修复检测到的缺陷")

    # 13. drift (模板漂移检测)
    p_drift = subparsers.add_parser("drift", help="检测工程与最新规范之间的配置漂移")
    p_drift.add_argument("--dir", type=str, default=".", help="项目路径 (默认: 当前目录)")

    # 14. archaeology (开源标杆五维深度演进考古)
    p_arch = subparsers.add_parser("archaeology", help="执行开源标杆五维深度演进考古与全息研报导出")
    p_arch.add_argument("--idea", type=str, required=True, help="项目想法描述")
    p_arch.add_argument("--export", type=str, default="", help="导出 Markdown 档案路径 (可选)")

    # 15. upgrade-all (全域同步升级桌面上所有已有工程)
    p_upall = subparsers.add_parser("upgrade-all", help="一键全域同步升级桌面上所有已有反重力工程")
    p_upall.add_argument("--dir", type=str, default=str(default_desktop_dir()), help="桌面或项目目录路径 (默认: 桌面)")

    # 16. radar (自适应网络开源前沿雷达)
    p_radar = subparsers.add_parser("radar", help="自适应网络感知开源前沿雷达 (支持一连网即抓与常态心跳)")
    p_radar.add_argument("--once", action="store_true", help="单次执行检查并同步")
    p_radar.add_argument("--daemon", action="store_true", help="作为持续后台守护进程运行")
    p_radar.add_argument("--status", action="store_true", help="查看当前网络状态与雷达同步历史")
    p_radar.add_argument("--interval-hours", type=float, default=12.0, help="常态联网时的定时同步间隔(小时)")
    p_radar.add_argument("--check-interval", type=float, default=10.0, help="网络状态检测间隔(秒)")

    # 17. host-radar (反重力客户端宿主与更新雷达)
    p_hradar = subparsers.add_parser("host-radar", help="自省反重力客户端环境、检测本地指纹变化与官方更新信道")
    p_hradar.add_argument("--probe", action="store_true", help="探测官方 changelog 与文档信道")
    p_hradar.add_argument("--fingerprint", action="store_true", help="输出本地安装物理指纹哈希")

    # 18. fleet-doctor (桌面工程舰队规范健康体检)
    p_fdoc = subparsers.add_parser("fleet-doctor", help="对桌面或指定目录下所有项目进行反重力规范体检与评分")
    p_fdoc.add_argument("--dir", type=str, default=str(default_desktop_dir()), help="待扫描的根目录 (默认: 桌面)")
    p_fdoc.add_argument("--json", action="store_true", help="以 JSON 格式输出体检结果")

    # 19. expert (多角色专家智囊团与背靠背盲审中枢)
    p_exp = subparsers.add_parser("expert", help="多角色专家智囊团与背靠背盲审中枢 (识别/沙箱/盲审/血泪经验自愈)")
    p_exp.add_argument("action", choices=["discover", "init", "list", "audit", "lesson"], help="操作类型")
    p_exp.add_argument("target", nargs="?", default="", help="目标项目路径 (可选位置参数)")
    p_exp.add_argument("--dir", type=str, default=".", help="目标项目路径 (默认: 当前目录)")
    p_exp.add_argument("--topic", type=str, default="", help="审查议题 (audit 操作必填)")
    p_exp.add_argument("--expert-id", type=str, default="", help="专家ID (lesson 操作必填)")
    p_exp.add_argument("--incident", type=str, default="", help="现场意外事件描述 (lesson 操作必填)")
    p_exp.add_argument("--rule", type=str, default="", help="沉淀的新否决规则 (lesson 操作必填)")
    p_exp.add_argument("--force", action="store_true", help="强制执行全员会审 (无视复杂度门禁)")


    args, unknown = parser.parse_known_args()


    if not args.command:
        if hasattr(args, "name") and args.name:
            args.command = "create"
        elif sys.stdin.isatty():
            interactive_mode()
            return
        else:
            print_banner()
            print("🚀 支持的核心子命令:")
            print("  scout       : GitHub 相似开源项目调研与采纳分析")
            print("  archaeology : 开源标杆五维深度演进考古 (初心/跃迁/大坑/瓶颈/破局)")
            print("  feasibility : 技术可行性评估与风险矩阵分析")
            print("  create      : 渲染生成标准反重力 2.0 工程")
            print("  test        : 执行 3 轮严格的自动化测试验证")
            print("  reflect     : 运行日志深度自我反思与 GEMINI.md 自我修正")
            print("  repair      : 🌟 一键读取已有项目工作日志进行智能修复与升级")
            print("  analyze     : 扫描运行记录 Transcripts 进行健康体检")
            print("  upgrade     : 根据体检报告自适应无损升级")
            print("  snapshots   : 查看历史版本快照")
            print("  rollback    : 秒级版本一键安全回退")
            print("  memory      : 查看已沉淀记忆的 GitHub 开源精华知识库")
            return

    if args.command == "scout":
        scout = GitHubScout()
        res = scout.analyze_and_propose(args.idea, args.keywords or "")
        print(f"\n🧩 [技术积木自动抽象] 识别出 {len(res.get('extracted_primitives', []))} 项底层工程维度:")
        for p in res.get("extracted_primitives", []):
            print(f"  • {p['name']} ➔ 检索词: '{p['search_query']}'")
        print(f"\n🌟 [全球顶尖开源流派对标] 匹配到 {res['found_repos_count']} 个核心开源架构:")
        for repo in res.get("repos", []):
            print(f"  - [{repo['full_name']}] ⭐{repo['stars']} ({repo.get('language', '多语言')})")
            print(f"    🔗 {repo['html_url']}")
        print("\n💡 [核心架构借鉴与避坑建议]:")
        for apt in res.get("adoption_points", []):
            print(f"  ▶ {apt['repo_name']} [{apt.get('category', '')}]:")
            for a in apt.get("adoptable_aspects", []):
                print(f"    💡 {a}")

    elif args.command == "archaeology":
        scout = GitHubScout()
        arch_res = scout.excavate_archaeology(args.idea, target_markdown=args.export if args.export else None)
        print(f"\n🏛️ 针对【{args.idea}】已完成开源标杆五维深度演进考古，成功挖掘出 {len(arch_res['dossiers'])} 个先驱档案：\n")
        for idx, d in enumerate(arch_res["dossiers"], 1):
            print(f"🌟 【标杆 {idx}】[{d['repo_name']}] ⭐{d['stars']} - {d['category']}")
            print(f"  💡 初心: {d['origin_motivation'][:95]}...")
            if d.get("solved_nightmares"):
                sn = d["solved_nightmares"][0]
                print(f"  🩸 历史大坑: {sn['nightmare']}")
                print(f"     ➔ 根治: {sn['cure'][:75]}...")
            if d.get("current_open_bottlenecks"):
                print(f"  ⚠️ 现存痛点: {d['current_open_bottlenecks'][0]}")
            if d.get("strategic_advantage_for_us"):
                print(f"  🚀 降维超越: {d['strategic_advantage_for_us'][1]}\n")
        if args.export:
            print(f"📄 考古全息报告已成功导出至: {args.export}")

    elif args.command == "feasibility":
        analyzer = FeasibilityAnalyzer(args.name, args.idea)
        res = analyzer.evaluate()
        print(f"\n📊 可行性综合评分: {res['tech_feasibility']['score']}/100 - {res['verdict']}")
        print(f"📐 复杂度级别: {res['tech_feasibility'].get('complexity_level', 'MEDIUM')}")
        cost = res.get('token_cost_estimation', {})
        print(f"💰 Token 成本模型: 预计 ~{cost.get('projected_total_tokens', 0)} Tokens (Flash 80% / Pro 20%)")
        print(f"🛡️ 成本防御策略: {cost.get('token_guard_strategy', '')}")
        print(f"⚠️ 关键风险识别 ({len(res.get('risks', []))} 项):")
        for r in res.get("risks", []):
            print(f"  - [{r['level']}] {r['risk_title']}")
            print(f"    防御: {r['mitigation']}")
        if res.get("preemptive_defenses"):
            print(f"\n🛡️ 开源先驱血泪教训与事前防爆装甲 ({len(res['preemptive_defenses'])} 项):")
            for pd in res["preemptive_defenses"][:3]:
                print(f"  - [标杆: {pd['source_benchmark']}]")
                print(f"    陷阱: {pd['historical_trap']}")
                print(f"    防爆: {pd['preemptive_solution']}")

    elif args.command == "create":
        p_name = args.name or "antigravity-app"
        p_dir = args.dir or str(Path.home() / "Desktop")
        tpl_id = args.template or "universal-agent-starter"
        tpl = PROJECT_TEMPLATES.get(tpl_id, PROJECT_TEMPLATES["universal-agent-starter"])
        s_skills = [s.strip() for s in args.skills.split(",")] if args.skills else tpl.default_skills
        s_mcp = [m.strip() for m in args.mcp.split(",")] if args.mcp else tpl.default_mcp
        config = ProjectBuildConfig(project_name=p_name, output_dir=p_dir, template_id=tpl_id, selected_skills=s_skills, selected_mcp=s_mcp)
        generator = AntigravityProjectGenerator(config)
        res = generator.generate()
        print(f"✅ [Antigravity Builder] 成功生成工程: {res['project_path']}")
        if res.get("verification_report"):
            vr = res["verification_report"]
            status_text = "✅ 100% 满绿全部通过 (PASS)" if vr.get("total_passed") else "⚠️ 存在未通过项"
            print(f"🧪 [构建流水线自动门禁] 状态: {status_text}")
            for r in vr.get("rounds", []):
                sym = "✔" if r.get("passed") else "✘"
                print(f"   {sym} {r.get('name')}")

    elif args.command == "test":
        orchestrator = MultiRoundTestOrchestrator(args.dir)
        report = orchestrator.run_all_rounds()
        status_sym = "✅" if report["total_passed"] else "❌"
        print(f"{status_sym} [多轮测试结果] 全部通过: {report['total_passed']}")
        for r in report["rounds"]:
            r_sym = "✔" if r["passed"] else "✘"
            print(f"  {r_sym} {r['name']}")
            for c in r["checks"]:
                c_sym = "  [PASS]" if c["passed"] else "  [FAIL]"
                print(f"    {c_sym} {c['item']}")

    elif args.command == "analyze":
        analyzer = LogAnalyzer(args.dir)
        rep = analyzer.analyze()
        print(f"📊 项目健康得分: {rep['health_score']}/100, 检测到 {len(rep['issues'])} 项建议。")

    elif args.command == "upgrade":
        upgrader = ProjectUpgrader(args.dir)
        skills = [s.strip() for s in args.skills.split(",")] if args.skills else []
        mcps = [m.strip() for m in args.mcp.split(",")] if args.mcp else []
        res = upgrader.upgrade(skills, mcps)
        print(f"✅ [Antigravity Builder] 升级完成！安全快照: {res['safety_snapshot_id']}")

    elif args.command == "snapshots":
        snapshots = SnapshotManager.list_snapshots(args.dir)
        for s in snapshots:
            print(f"ID: {s['snapshot_id']} | {s['created_at']} | {s['description']}")

    elif args.command == "rollback":
        res = SnapshotManager.restore_snapshot(args.dir, args.snapshot)
        print(f"⏪ [Antigravity Builder] 回退成功！已恢复至: {res['restored_snapshot_id']}")

    elif args.command == "reflect":
        from .self_reflection_engine import SelfReflectionEngine
        engine = SelfReflectionEngine(args.dir)
        res = engine.reflect_and_learn()
        print(f"🧠 [Antigravity Builder] 智能体运行日志反思完成！")
        print(f"📄 提炼认知反思点: {res['reflections_count']} 条, 已自动内化自适应规则: {len(res['rule_amendments'])} 条")
        print(f"📋 反思报告已输出至: {res['report_file']}")

    elif args.command == "memory":
        from .github_knowledge_base import GitHubKnowledgeBase
        kb = GitHubKnowledgeBase()
        data = kb.load_knowledge()
        print(f"📚 [GitHub 开源精华记忆库] 当前已持久化记忆 {len(data)} 个经典开源项目的优秀架构：")
        for item in data:
            print(f"  🌟 {item['repo_name']} [{item.get('category', '通用')}] - 包含 {len(item.get('core_gems', []))} 个架构亮点")

    elif args.command == "repair":
        print(f"🔍 正在读取项目工作日志与运行记录: {args.dir}...")
        analyzer = LogAnalyzer(args.dir)
        diag = analyzer.analyze()

        from .self_reflection_engine import SelfReflectionEngine
        reflector = SelfReflectionEngine(args.dir)
        ref_res = reflector.reflect_and_learn()

        print(f"📊 当前健康得分: {diag['health_score']}/100，捕获到 {len(diag['issues'])} 项瓶颈与 {ref_res['reflections_count']} 条反思认知。")
        print("🛠️ 正在执行自动快照备份并注入修复补丁...")

        upgrader = ProjectUpgrader(args.dir)
        up_res = upgrader.upgrade(
            skills_to_add=diag["suggested_skills"],
            mcps_to_add=diag["suggested_mcps"],
            rule_patches=diag["suggested_rules"] + ref_res["rule_amendments"],
            description="一键读取工作日志执行智能修复与升级"
        )

        print(f"🧪 正在对修复后的工程执行多轮自动化回归验证...")
        orchestrator = MultiRoundTestOrchestrator(args.dir)
        test_res = orchestrator.run_all_rounds()

        if test_res["total_passed"]:
            print(f"✅ [升级与修复完成] 安全快照 ID: {up_res['safety_snapshot_id']}")
            print(f"  - 新增技能: {', '.join(up_res['added_skills']) or '无'}")
            print(f"  - 新增 MCP 工具: {', '.join(up_res['added_mcps']) or '无'}")
            print(f"  - 内化修复规则: {up_res['patched_rules_count']} 条")
            print(f"  - 多轮回归测试结果: 全部通过 PASS (100% 满绿)")
        else:
            print(f"\n⚠️ [事务性防御熔断] 自动修复后回归测试未全部通过，为防止工程受损，正在自动执行原子回退...")
            SnapshotManager.restore_snapshot(args.dir, up_res['safety_snapshot_id'])
            print(f"⏪ 已自动安全回滚至升级前快照: {up_res['safety_snapshot_id']}")
            print("💡 建议：已自动止损，请人工检查具体报错日志或通过 doctor --fix 修复。")

    elif args.command == "doctor":
        orch = MultiRoundTestOrchestrator(args.dir)
        doc_res = orch.doctor(fix=args.fix)
        status_sym = "✅" if doc_res["healthy"] else "❌"
        print(f"\n{status_sym} [Antigravity Doctor] 体检状态: {'健康 (100% 满绿)' if doc_res['healthy'] else '存在缺陷'}")
        if doc_res["fixed_issues"]:
            print(f"🔧 自动修复了 {doc_res['fixed_issues_count']} 项缺陷:")
            for fix in doc_res["fixed_issues"]:
                print(f"  + {fix}")

    elif args.command == "drift":
        upgrader = ProjectUpgrader(args.dir)
        drift_res = upgrader.check_drift()
        status_sym = "✅" if not drift_res["is_drifted"] else "⚠️"
        print(f"\n{status_sym} [Template Drift] 规范对齐评分: {drift_res['drift_score']}/100")
        if drift_res["is_drifted"]:
            print(f"⚠️ 检测到 {drift_res['drift_items_count']} 项配置漂移:")
            for item in drift_res["drift_items"]:
                print(f"  - {item}")
        else:
            print("🎉 未发现配置漂移，工程完全符合反重力 2.14 最新标准！")

    elif args.command == "upgrade-all":
        print(f"\n🚀 开始全域同步升级: {args.dir} 中的反重力工程...")
        res = ProjectUpgrader.upgrade_all_desktop_projects(args.dir)
        print(f"📊 扫描完成！共扫描 {res['total_scanned']} 个目录，成功升级 {res['upgraded_count']} 个工程，跳过 {res['skipped_count']} 个非反重力目录。")
        for up in res["upgraded_projects"]:
            zero_str = " (🪞 零压缩心智镜像宪章注入)" if up["is_zero_compression"] else ""
            print(f"  ✅ [{up['project_name']}]{zero_str}: 升级前快照 {up['pre_snapshot']} ➔ 升级后快照 {up['post_snapshot']}")
        if res["failed_projects"]:
            print(f"\n⚠️ 失败工程 ({res['failed_count']} 个):")
            for fp in res["failed_projects"]:
                print(f"  ❌ [{fp['project_name']}]: {fp['error']}")

    elif args.command == "radar":
        from scripts.network_radar import RadarStateManager, NetworkDetector, GitHubRadarScout, run_radar_loop, DIGEST_FILE
        state_mgr = RadarStateManager()
        if args.status:
            is_online = NetworkDetector.check_connectivity()
            st = state_mgr.state
            last_t = st.get("last_sync_time", 0.0)
            import time
            t_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last_t)) if last_t > 0 else "从未同步"
            print(f"=== 反重力自适应网络雷达运行状态 ===")
            print(f"当前网络连接状态: {'🟢 已联网 (ONLINE)' if is_online else '🔴 离线休眠中 (OFFLINE)'}")
            print(f"上次同步时间: {t_str}")
            print(f"上次触发原因: {st.get('last_sync_reason', 'N/A')}")
            print(f"累计同步次数: {st.get('total_syncs', 0)}")
            print(f"简报文件位置: {DIGEST_FILE}")
        elif args.once:
            is_online = NetworkDetector.check_connectivity()
            print(f"🔍 检查当前网络连通性: {'ONLINE' if is_online else 'OFFLINE'}")
            if is_online:
                print("🚀 网络通畅，立即执行单次情报同步...")
                res = GitHubRadarScout.execute_sync("CLI_ONCE")
                state_mgr.record_success("CLI_ONCE")
                print(f"✅ 同步完成！共检索 {res['scanned_repos']} 个标杆仓库，简报已写入：\n   {DIGEST_FILE}")
            else:
                print("⚠️ 当前处于离线状态，雷达静默等待，不发起任何网络请求。")
        else:
            run_radar_loop(args.interval_hours, args.check_interval)

    elif args.command == "host-radar":
        inspector = HostEnvironmentInspector()
        info = inspector.inspect()
        print(f"\n🏠 [宿主客户端环境] 安装状态: {'✅ 已安装' if info['antigravity_installed'] else '❌ 未探测到'}")
        print(f"📂 根目录: {info['antigravity_dir']}")
        print(f"🧩 内置技能 ({info['builtin_skills_count']} 个):")
        for sk in info["builtin_skills"]:
            print(f"  • {sk['name']}")
        print(f"🔌 MCP 服务 ({info['mcp_servers_count']} 个):")
        for mcp in info["mcp_servers"]:
            print(f"  • {mcp['name']} (来源: {mcp['source']})")
        print(f"🧠 模型环境感知: {info['model_profile']['tier']} ({info['model_profile']['terminal_accuracy']})")

        radar = UpdateRadar()
        chk = radar.check_local_updates()
        print(f"\n📡 [本地指纹比对] {chk['message']}")
        if args.fingerprint:
            fp = radar.calculate_local_fingerprint()
            print(f"🔍 完整物理指纹 SHA256: {fp.get('fingerprint', 'N/A')}")
            print(f"📦 监测目标项: {json.dumps(fp.get('targets', {}), indent=2, ensure_ascii=False)}")

        if args.probe:
            print("\n🌐 [官方更新信道探测]")
            channels = radar.probe_remote_channels()
            for ch_name, ch_res in channels.items():
                status_str = f"🟢 正常 (HTTP {ch_res['status_code']})" if ch_res.get("accessible") else f"🔴 不可达 ({ch_res.get('error')})"
                print(f"  • 官方信道 [{ch_name}]: {status_str}")

    elif args.command == "fleet-doctor":
        doctor = FleetDoctor(args.dir)
        reports = doctor.scan_fleet()
        if args.json:
            print(json.dumps(reports, indent=2, ensure_ascii=False))
        else:
            print(f"\n🩺 [桌面工程舰队体检报告] 扫描目录: {args.dir}")
            print(f"📊 探测到 {len(reports)} 个项目/候选工程：\n")
            for rep in reports:
                sym = "🟢" if rep["health_level"] == "EXCELLENT" else ("🟡" if rep["health_level"] == "GOOD" else "🔴")
                print(f"{sym} [{rep['name']}] 得分: {rep['score']}/100 - {rep['health_level']}")
                for iss in rep["issues"]:
                    print(f"   ⚠️ {iss}")
                for st in rep["strengths"][:2]:
                    print(f"   ✅ {st}")
                print()

    elif args.command == "expert":
        from .expert_engine import (
            AssetFingerprinter, ExpertRegistry, ComplexityGate, DeliberationEngine, LessonsLearnedFeed
        )
        target_input = args.target if (args.target and args.target != ".") else (args.dir or ".")
        p_path = Path(target_input).resolve()


        if args.action == "discover":
            scan_res = AssetFingerprinter.scan(p_path)
            experts = AssetFingerprinter.propose_experts(p_path)
            print(f"\n🔍 [物理资产指纹扫描] 目标工程: {p_path.name}")
            print(f"📊 识别领域: {scan_res['domain']} (置信度: {scan_res['confidence']*100:.1f}%)")
            print(f"📁 扫描物理资产: {scan_res['total_files_scanned']} 个文件")
            print(f"\n🎯 依据四轴博弈矩阵，推荐装配以下【{len(experts)} 席专家委员会】：")
            for idx, exp in enumerate(experts, 1):
                print(f"  {idx}. 【{exp['name']}】({exp['expert_id']})")
                print(f"     • 维度: {exp['tension_axis']}")
                print(f"     • 职责: {exp['scope']}")
                print(f"     • 挂载资产: {', '.join(exp['knowledge_mounts'][:3])}")
                veto_cnt = len(exp.get('veto_rules', []))
                first_veto = exp['veto_rules'][0] if veto_cnt > 0 else '无'
                print(f"     • 否决红线 ({veto_cnt} 条): {first_veto}")

        elif args.action == "init":
            catalog = ExpertRegistry.init_experts(p_path)
            print(f"✅ 成功为工程【{p_path.name}】初始化专家沙箱！")
            print(f"📂 专家配置已写入: {p_path / '.agents' / 'experts' / 'catalog.json'} (共 {catalog['experts_count']} 席)")

        elif args.action == "list":
            experts = ExpertRegistry.list_experts(p_path)
            print(f"\n📋 工程【{p_path.name}】已登记专家 ({len(experts)} 席):")
            for exp in experts:
                print(f"  • [{exp['expert_id']}] {exp['name']} ({exp.get('tension_axis', '')})")

        elif args.action == "audit":
            if not args.topic:
                print("❌ 执行 audit 必须提供 --topic 参数 (例如: --topic 'N43电缆顶管现场实施方案')")
                return
            res = DeliberationEngine.audit(p_path, args.topic, force_full=args.force)
            print(f"\n🏛️ [专家智囊团联合会审结果] 议题: {args.topic}")
            print(f"📐 复杂度级别: {res['complexity']} | 模式: {res['mode']}")
            if res.get("council_held"):
                print(f"👥 参与会审专家: {res['participants_count']} 席 (背靠背独立盲审)")
                print(f"\n⚠️ 提炼核心博弈冲突 ({len(res.get('conflicts', []))} 项):")
                for c in res.get("conflicts", []):
                    print(f"  ▶ 矛盾焦点: {c['tension']}")
                    print(f"    对立双方: {', '.join(c['parties'])}")
                    print(f"    实质冲突: {c['core_contradiction']}")
                if res.get("decision_forks"):
                    fork = res["decision_forks"][0]
                    print(f"\n⚡ 【决策分叉卡 - 呈递人类拍板】: {fork['title']}")
                    print(f"  🅰️  {fork['option_a']['name']}: {fork['option_a']['action']}")
                    print(f"      代价: {fork['option_a']['cost']} | 风险: {fork['option_a']['risk']}")
                    print(f"  🅱️  {fork['option_b']['name']}: {fork['option_b']['action']}")
                    print(f"      代价: {fork['option_b']['cost']} | 风险: {fork['option_b']['risk']}")
                print(f"\n📊 五方联合交底表:")
                for item in res.get("handover_table", []):
                    print(f"  • [{item['岗位']}] {item['把关维度']} ➔ {item['审查结论']} (红线: {item['否决红线']})")
            else:
                print(f"💡 {res.get('message', '')}")

        elif args.action == "lesson":
            if not (args.expert_id and args.incident and args.rule):
                print("❌ 录入血泪经验必须提供 --expert-id, --incident, --rule")
                return
            l_res = LessonsLearnedFeed.record_incident(p_path, args.expert_id, args.incident, args.rule)
            print(f"✅ 成功录入实战血泪经验！")
            print(f"  • 责任专家: {args.expert_id}")
            print(f"  • 现场事件: {args.incident}")
            print(f"  • 已自动自愈追加否决规则: {args.rule}")
            print(f"  • 历史经验沉淀总数: {l_res['total_lessons_count']} 条")

if __name__ == "__main__":
    main()

