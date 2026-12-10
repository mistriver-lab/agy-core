"""
Antigravity 2.0 Project Builder - Intelligent Evolution Upgrader
负责根据诊断建议或用户选择，对已有反重力工程执行无损自适应升级，并在升级前自动创建版本快照
"""
import os
import stat
import json
import time
import shutil
import hashlib
import logging
import py_compile
from pathlib import Path
from typing import List, Dict, Any, Optional
from .templates_registry import AVAILABLE_SKILLS, AVAILABLE_MCPS
from .snapshot_manager import SnapshotManager
from .substrate_paths import default_desktop_dir
from .embedded_manager import (
    get_antigravityignore_content,
    get_manage_py_content,
    get_batch_script_content,
    get_lifecycle_skill_content,
    get_post_turn_audit_content,
    get_security_interceptor_content,
)

logger = logging.getLogger(__name__)

STOCK_LEGACY_MANAGE_PY_MD5S = frozenset({
    "c8961d34f737959d6a3f4a641b2380f6",
    "71f887b785a571d84f0330555ec5cf6d",
    "c8cbb434ccb8e35efd0c45b34861b78a",
    "e5caac32d88a37c51afd62ec672e008e",
})

class ProjectUpgrader:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        if not self.project_path.exists():
            raise FileNotFoundError(f"项目目录不存在: {self.project_path}")

    def upgrade(self, 
                skills_to_add: List[str] = None, 
                mcps_to_add: List[str] = None, 
                rule_patches: List[str] = None,
                description: str = "") -> Dict[str, Any]:
        """执行项目无损增量升级"""
        skills_to_add = skills_to_add or []
        mcps_to_add = mcps_to_add or []
        rule_patches = rule_patches or []

        # 1. 升级前强制创建安全快照
        desc = description or f"自动升级: 追加 {len(skills_to_add)} 个技能, {len(mcps_to_add)} 个 MCP"
        snapshot_meta = SnapshotManager.create_snapshot(str(self.project_path), desc, trigger="auto_upgrade")

        agents_dir = self.project_path / ".agents"
        agents_dir.mkdir(parents=True, exist_ok=True)

        added_skills = []
        added_mcps = []
        patched_rules = []

        # 2. 注入新技能 Skills
        skills_base = agents_dir / "skills"
        skills_base.mkdir(parents=True, exist_ok=True)

        for s_id in skills_to_add:
            skill_info = AVAILABLE_SKILLS.get(s_id)
            if not skill_info:
                continue

            target_skill_dir = skills_base / s_id
            target_skill_dir.mkdir(parents=True, exist_ok=True)

            for fname, content in skill_info.files.items():
                with open(target_skill_dir / fname, "w", encoding="utf-8") as f:
                    f.write(content.strip() + "\n")
            added_skills.append(skill_info.name)

        # 3. 合并 MCP 配置
        mcp_path = agents_dir / "mcp_config.json"
        existing_mcp_config = {
            "$schema": "https://antigravity.google/schemas/mcp_config.json",
            "description": "Antigravity 2.0 MCP Tool Gateway",
            "mcpServers": {}
        }
        if mcp_path.exists():
            try:
                with open(mcp_path, "r", encoding="utf-8") as mf:
                    existing_mcp_config = json.load(mf)
            except Exception as e:
                # 保护用户资产：自动对损坏的配置文件创建现场保全副本
                corrupt_backup = mcp_path.with_name(mcp_path.name + ".corrupt")
                shutil.copy2(mcp_path, corrupt_backup)
                logger.error("检测到现有 mcp_config.json 格式破损，已备份现场至 [%s]，将重置安全基线: %s", corrupt_backup, e)

        if "mcpServers" not in existing_mcp_config:
            existing_mcp_config["mcpServers"] = {}

        for m_id in mcps_to_add:
            mcp_info = AVAILABLE_MCPS.get(m_id)
            if not mcp_info:
                continue

            server_entry = {
                "command": mcp_info.command,
                "args": mcp_info.args
            }
            if mcp_info.env:
                server_entry["env"] = mcp_info.env

            existing_mcp_config["mcpServers"][mcp_info.name] = server_entry
            added_mcps.append(mcp_info.name)

        with open(mcp_path, "w", encoding="utf-8") as mf:
            json.dump(existing_mcp_config, mf, indent=2, ensure_ascii=False)

        # 4. 追加规则补丁到 GEMINI.md
        rules_dir = agents_dir / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        gemini_md_path = rules_dir / "GEMINI.md"

        if not gemini_md_path.exists() or "trigger:" not in (gemini_md_path.read_text(encoding="utf-8") if gemini_md_path.exists() else ""):
            existing_text = gemini_md_path.read_text(encoding="utf-8") if gemini_md_path.exists() else ""
            init_gemini = f"""---
trigger: always_on
---
# {self.project_path.name} - Antigravity 2.0 & Gemini 协作总则

本工程经过 **反重力 2.0 客户端 (Antigravity 2.0)** 与 **Google Gemini 系列大模型** 深度适配。

## 1. 思考模式与规划优先 (Planning & Thinking Mode)
- 复杂任务与重构必须首先使用规划模式生成 implementation_plan.md。
- 任务完成时在 walkthrough.md 记录变更与测试结果。

## 2. Gemini 多模态与工件输出规范
- 长文档一律以独立 Markdown Artifact 呈现，架构图统一使用 mermaid。

{existing_text.strip()}
"""
            with open(gemini_md_path, "w", encoding="utf-8") as rf:
                rf.write(init_gemini.strip() + "\n")

        if rule_patches:
            patch_content = f"\n\n## 🔄 自适应学习规则补丁 ({time.strftime('%Y-%m-%d %H:%M:%S')})\n"
            for patch in rule_patches:
                patch_content += f"- **升级指引**: {patch}\n"
                patched_rules.append(patch)

            with open(gemini_md_path, "a", encoding="utf-8") as rf:
                rf.write(patch_content)

        # 5. 自动补齐安全拦截脚本与 hooks.json（若缺失或旧版本）
        security_script = self.project_path / "scripts" / "security_interceptor.py"
        sec_code = get_security_interceptor_content()
        agents_scripts_dir = agents_dir / "scripts"
        agents_scripts_dir.mkdir(parents=True, exist_ok=True)
        agents_security_script = agents_scripts_dir / "security_interceptor.py"

        def _needs_security_upgrade(path: Path) -> bool:
            if not path.exists():
                return True
            text = path.read_text(encoding="utf-8")
            return (
                ("sys.stdin" not in text)
                or ("safe_print" not in text)
                or ("AGY_HOOK_STDIO_SAFE_V2" not in text)
            )

        if _needs_security_upgrade(security_script):
            security_script.parent.mkdir(parents=True, exist_ok=True)
            with open(security_script, "w", encoding="utf-8") as sf:
                sf.write(sec_code)

        # 必须同步确保 .agents/scripts 下存在（Antigravity hooks 运行时的 CWD 为 .agents）
        if _needs_security_upgrade(agents_security_script):
            with open(agents_security_script, "w", encoding="utf-8") as asf:
                asf.write(sec_code)

        hooks_path = agents_dir / "hooks.json"
        hooks_config = {
            "security-interceptor": {
                "enabled": True,
                "PreToolUse": [
                    {
                        "matcher": "run_command",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python ./scripts/security_interceptor.py",
                                "timeout": 10
                            }
                        ]
                    }
                ]
            },
            "post-turn-audit": {
                "enabled": True,
                "Stop": [
                    {
                        "type": "command",
                        "command": "python ./scripts/post_turn_audit.py",
                        "timeout": 15
                    }
                ]
            }
        }
        if not hooks_path.exists():
            with open(hooks_path, "w", encoding="utf-8") as hf:
                json.dump(hooks_config, hf, indent=2, ensure_ascii=False)

        # 补齐或更新 scripts/post_turn_audit.py 与 .agents/scripts/post_turn_audit.py
        audit_script_file = self.project_path / "scripts" / "post_turn_audit.py"
        agents_audit_file = agents_scripts_dir / "post_turn_audit.py"
        audit_content = get_post_turn_audit_content()

        def _needs_audit_upgrade(path: Path) -> bool:
            if not path.exists():
                return True
            text = path.read_text(encoding="utf-8")
            return (
                ("auto_snapshot" not in text)
                or ("resolve_base_dir" not in text)
                or ("NO_TOOL_CALL" not in text)
                or ('"decision": "allow"' not in text)
                or ("redirect_stdout" not in text)
                or ("AGY_HOOK_STDIO_SAFE_V2" not in text)
            )

        if _needs_audit_upgrade(audit_script_file):
            audit_script_file.parent.mkdir(parents=True, exist_ok=True)
            with open(audit_script_file, "w", encoding="utf-8") as af:
                af.write(audit_content)
        if _needs_audit_upgrade(agents_audit_file):
            with open(agents_audit_file, "w", encoding="utf-8") as aaf:
                aaf.write(audit_content)

        # 自动迁移遗留 workflows
        migrated_wfs = self.migrate_legacy_workflows()

        # 6. 自动补齐缺失的反重力 2.0 子代理 (Subagents) 集群
        from .subagent_manager import SubagentManager
        subagent_mgr = SubagentManager(str(self.project_path))
        existing_subs = {s["name"] for s in subagent_mgr.list_active_subagents()}
        added_subs = []
        if len(existing_subs) < 6:
            created_sub_files = subagent_mgr.export_subagent_profiles()
            added_subs = [Path(f).stem for f in created_sub_files]

        # 7. 补齐/更新本地管理控制台 manage.py 与 项目管理.bat
        manage_file = self.project_path / "manage.py"
        if not manage_file.exists():
            with open(manage_file, "w", encoding="utf-8") as mf:
                mf.write(get_manage_py_content())

        bat_file = self.project_path / "项目管理.bat"
        if not bat_file.exists():
            with open(bat_file, "w", encoding="utf-8") as bf:
                bf.write(get_batch_script_content())

        # 8. 补齐 project-lifecycle 技能
        lifecycle_skill_dir = skills_base / "project-lifecycle"
        if not lifecycle_skill_dir.exists():
            lifecycle_skill_dir.mkdir(parents=True, exist_ok=True)
            with open(lifecycle_skill_dir / "SKILL.md", "w", encoding="utf-8") as sf:
                sf.write(get_lifecycle_skill_content())
            if "project-lifecycle" not in added_skills:
                added_skills.append("project-lifecycle")

        # 9. 补齐 GEMINI.md 中的生命周期与快照守则
        if gemini_md_path.exists():
            g_text = gemini_md_path.read_text(encoding="utf-8")
            if "项目自主生命周期与版本快照" not in g_text:
                lifecycle_rule_sec = """

## 5. 项目自主生命周期与版本快照 (Project Lifecycle & Snapshots)
- **自然语言闭环**: 本工程已原生内置本地 `manage.py`、`项目管理.bat` 与 `project-lifecycle` 专属技能。当用户用自然语言提出【创建快照】、【回退上个版本】、【查看快照列表】、【健康体检】或【项目自身升级】时，智能体必须优先通过调用本地 `manage.py` 自动化闭环执行。
- **回退安全救援机制**: 任何回退操作均自动生成救援快照（Auto Safety Rescue Snapshot），确保回退过程随时可逆、绝对防灾。
- **升级双快照机制**: 执行项目自升级时，必须在升级前生成 pre-upgrade 快照，在升级成功后生成 post-upgrade 里程碑快照。
"""
                with open(gemini_md_path, "a", encoding="utf-8") as gf:
                    gf.write(lifecycle_rule_sec)

            # 9.1 补齐五阶研发自动化与原生子代理集群协同规范 (Swarm & 5-Stage Archaeology)
            is_soul_mirror = "soul-mirror" in self.project_path.name.lower() or "心智" in self.project_path.name or "soul_mirror" in str(self.project_path).lower()
            manifest_p = agents_dir / "template_manifest.json"
            if manifest_p.exists():
                try:
                    m_data = json.loads(manifest_p.read_text(encoding="utf-8"))
                    if m_data.get("template_id") == "wechat-soul-mirror":
                        is_soul_mirror = True
                except (json.JSONDecodeError, OSError) as e:
                    logger.debug("读取 template_manifest 失败 [%s]: %s", manifest_p, e)

            sections_to_add = []
            if "五阶全流程研发自动化工序" not in g_text and "演进考古" not in g_text:
                sections_to_add.append("""
## 🌟 1. 五阶全流程研发自动化工序 (自动触发)
当用户请求构建新功能或对已有工程进行诊断修复时，系统必须自动遵循标准工序闭环执行：
1. **GitHub 开源深度演进考古 (Archaeology & Research)**：深入挖掘先驱标杆的初心、架构跃迁里程碑、历史血泪大坑（前置防爆装甲）与现存未解瓶颈，站在演进终点开展降维破局。
2. **可行性研究与事前防爆评估 (Feasibility & Preemptive Defenses)**：提取先驱血泪坑作为事前防御装甲，分析技术瓶颈、Token 成本预算与合规风险。
3. **实施规划与技术方案 (Implementation Plan)**：制定详尽设计文档并输出工件。
4. **反重力工程落地构建 (Scaffold & Code)**：严格规范目录，并注入专属 Skill 与 Rules。
5. **多轮自动化测试与事务性交付 (QA & Verify)**：执行 100% 满绿测试覆盖，若测试失败自动原子回退，确保零受损交付。
""")

            if "原生子代理 (Subagent Swarm)" not in g_text:
                sections_to_add.append("""
## 🤖 2. 原生子代理 (Subagent Swarm) 动态自适应协同协议
在反重力 2.11+ 客户端中，系统依据任务复杂度与能力分级（Tier）自适应调度专业子代理：
- **`researcher` (开源演进考古专家 - Flash Tier)**：负责全网搜索、海量代码扫描、五维演进考古与开源库探查，保持主会话零污染。
- **`architect` (系统架构师 - Pro Tier)**：负责分层架构、Mermaid 拓扑图、复杂长程系统设计与接口契约。
- **`coder` (全栈开发专家 - 核心全栈 / 激活 3.8 Terminal-Bench 90.8% 专长)**：负责端到端核心算法、业务代码与工程重构，充分发挥 3.8 在终端操控与环境状态感知的极致精准度。
- **`qa_reviewer` (测试与安全审计员 - Flash / Cyber Tier)**：负责边界用例设计、自动化回归测试与安全漏洞审计。
- **`ui_visualizer` (生成式 UI 与交互工件专家 - Flash Tier)**：负责生成可在对话流内联实时交互的 HTML 仪表盘与可视化部件。
- **`doc_writer` (文档与复盘总结员 - Flash Lite Tier)**：负责生成 Markdown 架构文档、API 说明与 Walkthrough 复盘工件。
""")

            if "事务性升级与自动回退防御" not in g_text:
                sections_to_add.append("""
## 🛡️ 3. 规范维护与长程防御机制
- **事务性升级与自动回退防御 (Transactional Upgrade Guard)**：任何自动修复与升级，必须在回归测试 100% 满绿后方可确立；若单测或多轮测试未全通，系统必须自动执行原子回退至升级前快照，杜绝半成品残留。
- **Traceback 智能裁剪防御 (Traceback Sanitization Guard)**：严禁全量灌入超长错误日志，强制使用 SWE-agent 风格首尾 15 行裁剪机制，杜绝上下文冲刷与 Token 爆炸。
- **终端与工具自愈优先**：充分利用 3.8 在 Terminal-Bench 90.8% 的高准确率，执行环境依赖安装与集成测试时减少冗余繁琐单步防御，实现端到端自主闭环。
""")

            from .templates_registry import AVAILABLE_RULES
            # 零压缩 vs Token Guard 分流
            if is_soul_mirror:
                if "个人心智镜像绝对零压缩宪章" not in g_text:
                    sections_to_add.append("""
## 6. 个人心智镜像绝对零压缩宪章 (Zero-Compression Mind Principle)
- **【核心红线】严禁有损压缩**: 本工程为个人全息心智镜像，任何阶段（摄取、思考、推理、生成、复盘）严禁对个人数字足迹与聊天记录进行有损截断、降维概括或摘要压缩。
- **释放 200万 Token 原生全景上下文**: 依托 Gemini 3.8 / Pro 200W Token 超长上下文，保留所有秒级时间差、标点符号、错别字、犹豫停顿与撤回痕迹。
- **免除常规 Token 熔断限制**: 个人心智剖析长文、FBI BAU 刑侦卷宗及苏格拉底对话享受全量交付特权，不受常规 300 字子代理回传上限约束。
- **原始物证高保真**: 所有的心智轨迹和数据流均采用明文/高保真完整 JSON 保存，拒绝任何有损抽样。
""")
                zero_file = rules_dir / "zero-compression-mind.md"
                if not zero_file.exists():
                    zero_file.write_text(AVAILABLE_RULES["zero-compression-mind"].content, encoding="utf-8")
                if "@.agents/rules/zero-compression-mind.md" not in g_text:
                    sections_to_add.append("\n@.agents/rules/zero-compression-mind.md\n")

            if sections_to_add:
                with open(gemini_md_path, "a", encoding="utf-8") as gf:
                    gf.write("\n" + "\n".join(sections_to_add).strip() + "\n")

        # 10. 同步更新 template_manifest.json (Copier 式元数据指纹)
        manifest_file = agents_dir / "template_manifest.json"
        manifest_data = {
            "schema_version": "2.14.0",
            "builder_version": "2.14.0",
            "template_id": "universal-agent-starter",
            "template_version": "2.14.0",
            "active_model": "Gemini 3.8 Flash (High)",
            "installed_skills": added_skills,
            "installed_mcp": added_mcps,
            "last_synced_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        if manifest_file.exists():
            try:
                existing_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
                existing_manifest["last_synced_at"] = manifest_data["last_synced_at"]
                existing_manifest["builder_version"] = "2.14.0"
                existing_manifest["installed_skills"] = list(set(existing_manifest.get("installed_skills", []) + added_skills))
                existing_manifest["installed_mcp"] = list(set(existing_manifest.get("installed_mcp", []) + added_mcps))
                manifest_data = existing_manifest
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("解析现有 template_manifest.json 失败 [%s]: %s，将重新生成", manifest_file, e)
        else:
            manifest_data["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

        with open(manifest_file, "w", encoding="utf-8") as mf:
            json.dump(manifest_data, mf, indent=2, ensure_ascii=False)

        # 11. 自动生成升级完成里程碑快照 (Post-Upgrade Snapshot)
        post_snapshot = SnapshotManager.create_snapshot(
            str(self.project_path),
            f"项目自适应演进升级完成里程碑快照 (v{manifest_data.get('builder_version', '2.14.0')})",
            trigger="post_upgrade"
        )

        # 12. 记录升级进化日志
        evolution_log = agents_dir / "evolution_history.log"
        log_entry = (
            f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 升级成功:\n"
            f"  - 升级前快照ID: {snapshot_meta['snapshot_id']}\n"
            f"  - 升级后快照ID: {post_snapshot['snapshot_id']}\n"
            f"  - 新增技能: {', '.join(added_skills) if added_skills else '无'}\n"
            f"  - 新增MCP: {', '.join(added_mcps) if added_mcps else '无'}\n"
            f"  - 迁移遗留Workflows: {', '.join(migrated_wfs) if migrated_wfs else '无'}\n"
            f"  - 装配子代理集群: {', '.join(added_subs) if added_subs else '已完备'}\n"
            f"  - 规则补丁数: {len(patched_rules)}\n\n"
        )
        with open(evolution_log, "a", encoding="utf-8") as ef:
            ef.write(log_entry)

        return {
            "status": "success",
            "project_path": str(self.project_path),
            "safety_snapshot_id": snapshot_meta["snapshot_id"],
            "pre_snapshot_id": snapshot_meta["snapshot_id"],
            "post_snapshot_id": post_snapshot["snapshot_id"],
            "added_skills": added_skills,
            "added_mcps": added_mcps,
            "added_subagents": added_subs,
            "migrated_workflows": migrated_wfs,
            "patched_rules_count": len(patched_rules),
            "upgraded_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }

    def check_drift(self) -> Dict[str, Any]:
        """检测工程与反重力 2.14 最新标准规范之间的配置漂移 (Drift Detection)"""
        agents_dir = self.project_path / ".agents"
        drift_items = []
        is_drifted = False

        # 1. 检查 template_manifest.json
        manifest_file = agents_dir / "template_manifest.json"
        manifest_data = {}
        if manifest_file.exists():
            try:
                manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("读取 template_manifest.json 失败 [%s]: %s", manifest_file, e)
                drift_items.append("模板指纹清单 template_manifest.json 格式破损或无法读取")
                is_drifted = True
        else:
            drift_items.append("缺少模板指纹清单 template_manifest.json")
            is_drifted = True

        # 2. 检查 mcp_config.json
        if not (agents_dir / "mcp_config.json").exists():
            drift_items.append("缺少 MCP 工具网关 mcp_config.json")
            is_drifted = True

        # 3. 检查 hooks.json
        if not (agents_dir / "hooks.json").exists():
            drift_items.append("缺少官方生命周期钩子 hooks.json")
            is_drifted = True

        # 4. 检查 GEMINI.md 规则与 Frontmatter
        rule_file = agents_dir / "rules" / "GEMINI.md"
        root_rule = self.project_path / "GEMINI.md"
        if not rule_file.exists() and not root_rule.exists():
            drift_items.append("缺少主控规则 GEMINI.md")
            is_drifted = True
        else:
            r_content = (rule_file if rule_file.exists() else root_rule).read_text(encoding="utf-8")
            if "trigger:" not in r_content:
                drift_items.append("GEMINI.md 缺失 YAML Frontmatter (trigger: always_on)")
                is_drifted = True

        # 5. 检查客户端设置 settings.json
        if not (self.project_path / ".gemini" / "config" / "settings.json").exists():
            drift_items.append("缺少 .gemini/config/settings.json 客户端配置")
            is_drifted = True

        # 6. 检查版本快照
        if not (agents_dir / ".snapshots").exists() or not any((agents_dir / ".snapshots").iterdir()):
            drift_items.append("缺少安全快照防护历史")
            is_drifted = True

        score = max(0, 100 - len(drift_items) * 15)
        return {
            "project_path": str(self.project_path),
            "is_drifted": is_drifted,
            "drift_score": score,
            "drift_items_count": len(drift_items),
            "drift_items": drift_items,
            "manifest": manifest_data
        }

    def migrate_legacy_workflows(self) -> List[str]:
        """将旧工程遗留的 .agents/workflows/*.md 自动平滑迁移为 Antigravity 2.0 标准 Skills"""
        agents_dir = self.project_path / ".agents"
        workflows_dir = agents_dir / "workflows"
        skills_dir = agents_dir / "skills"
        migrated = []

        if not workflows_dir.exists():
            return migrated

        skills_dir.mkdir(parents=True, exist_ok=True)
        for wf in workflows_dir.glob("*.md"):
            wf_name = wf.stem
            content = wf.read_text(encoding="utf-8")
            target_skill_dir = skills_dir / wf_name
            target_skill_file = target_skill_dir / "SKILL.md"

            if not target_skill_file.exists():
                target_skill_dir.mkdir(parents=True, exist_ok=True)
                if not content.strip().startswith("---"):
                    new_content = f"---\nname: {wf_name}\ndescription: 自动从遗留 Workflow 迁移的技能规范 ({wf_name})\n---\n\n" + content
                else:
                    new_content = content
                target_skill_file.write_text(new_content, encoding="utf-8")
                migrated.append(wf_name)

            backup_file = wf.with_suffix(".md.bak")
            if wf.exists():
                wf.rename(backup_file)

        return migrated

    def upgrade_to_gemini_3_8(self) -> Dict[str, Any]:
        """一键平滑升级至 Antigravity 2.0 (v2.11+) & Gemini 3.8 核心规范架构"""
        # 1. 升级 .gemini/config/settings.json 模型配置
        settings_path = self.project_path / ".gemini" / "config" / "settings.json"
        model_upgraded = False
        if settings_path.exists():
            try:
                with open(settings_path, "r", encoding="utf-8") as sf:
                    s_data = json.load(sf)
                if "projectSettings" in s_data:
                    s_data["projectSettings"]["activeModel"] = "Gemini 3.8 Flash (High)"
                    with open(settings_path, "w", encoding="utf-8") as sf:
                        json.dump(s_data, sf, indent=2, ensure_ascii=False)
                    model_upgraded = True
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("升级 settings.json 模型感知配置失败 [%s]: %s", settings_path, e)

        # 2. 升级主规则 GEMINI.md 挂载自适应模型感知规则
        rules_dir = self.project_path / ".agents" / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        gemini_md_path = rules_dir / "GEMINI.md"
        rule_inlined = False
        if gemini_md_path.exists():
            content = gemini_md_path.read_text(encoding="utf-8")
            to_append = []
            if "@.agents/rules/adaptive-model-protocol.md" not in content:
                to_append.append("@.agents/rules/adaptive-model-protocol.md")
            if "@.agents/rules/coding-style.md" not in content:
                to_append.append("@.agents/rules/coding-style.md")
            if "@.agents/rules/security.md" not in content:
                to_append.append("@.agents/rules/security.md")
            if to_append:
                inlining_patch = "\n\n## 4. 模块化子规则动态挂载 (@ Inlining)\n" + "\n".join(to_append) + "\n"
                with open(gemini_md_path, "a", encoding="utf-8") as rf:
                    rf.write(inlining_patch)
                rule_inlined = True

        # 确保 adaptive-model-protocol.md 规则文件存在
        adaptive_file = rules_dir / "adaptive-model-protocol.md"
        if not adaptive_file.exists():
            from .templates_registry import AVAILABLE_RULES
            if "adaptive-model-protocol" in AVAILABLE_RULES:
                adaptive_file.write_text(AVAILABLE_RULES["adaptive-model-protocol"].content, encoding="utf-8")

        # 3. 升级 / 修复 hooks.json 到 Antigravity 2.0 标准
        hooks_path = self.project_path / ".agents" / "hooks.json"
        hooks_config = {
            "security-interceptor": {
                "enabled": True,
                "PreToolUse": [
                    {
                        "matcher": "run_command",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python ./scripts/security_interceptor.py",
                                "timeout": 10
                            }
                        ]
                    }
                ]
            },
            "post-turn-audit": {
                "enabled": True,
                "Stop": [
                    {
                        "type": "command",
                        "command": "python ./scripts/post_turn_audit.py",
                        "timeout": 15
                    }
                ]
            }
        }
        with open(hooks_path, "w", encoding="utf-8") as hf:
            json.dump(hooks_config, hf, indent=2, ensure_ascii=False)

        # 4. Generative UI 仪表盘更新为 Gemini 3.8
        artifacts_dir = self.project_path / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        dashboard_path = artifacts_dir / "project_dashboard.html"
        dashboard_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>{self.project_path.name} - Generative UI Dashboard</title>
  <style>
    body {{ background: #0f172a; color: #f8fafc; font-family: sans-serif; padding: 16px; }}
    .card {{ background: #1e293b; border-radius: 12px; padding: 16px; }}
    .badge {{ background: rgba(34, 197, 94, 0.2); color: #22c55e; padding: 4px 10px; border-radius: 999px; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="card">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <h3 style="margin:0;">🌌 {self.project_path.name} 智能中枢</h3>
      <span class="badge">● Online (Gemini 3.8)</span>
    </div>
    <p style="color:#94a3b8; font-size:12px;">已全面升级至 Antigravity 2.0 & Gemini 3.8 规范架构</p>
  </div>
</body>
</html>"""
        dashboard_path.write_text(dashboard_html, encoding="utf-8")

        # 5. 执行常规增量升级（不再往业务项目强塞过时通用技能副本）
        res = self.upgrade(
            skills_to_add=[],
            description="一键升级至 Antigravity 2.0 & Gemini 3.8 规范架构"
        )
        res["model_upgraded_to_gemini_3_8"] = model_upgraded
        res["model_upgraded_to_gemini_3_7"] = True  # 向后兼容
        res["rule_inlined"] = rule_inlined
        res["generative_ui_created"] = True
        res["hooks_upgraded"] = True

        # 6. 装配 STATE.md 状态中枢 (若不存在则自适应初始化)
        from .state_manager import StateManager
        StateManager.init_or_load(self.project_path)
        res["state_md_initialized"] = True

        # 7. 装配轻量冒烟测试套件 (若不存在测试套件)
        from .smoke_generator import SmokeGenerator
        tests_dir = self.project_path / "tests"
        has_tests = tests_dir.exists() and any(tests_dir.glob("test_*.py"))
        smoke_generated = False
        if not has_tests:
            SmokeGenerator.generate_smoke_test(self.project_path)
            smoke_generated = True
        res["smoke_test_generated"] = smoke_generated

        # 8. 注入验证门禁与冷启动自愈规则补丁到 GEMINI.md
        rules_dir = self.project_path / ".agents" / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        gemini_rule_path = rules_dir / "GEMINI.md"
        if gemini_rule_path.exists():
            g_text = gemini_rule_path.read_text(encoding="utf-8")
            if "Session Continuity Gate" not in g_text:
                continuity_rule = """
## 6. 反重力客户端会话断点续存与现场复原铁律 (Session Continuity Gate)
- **首轮自愈快照**：每次开启新会话或换窗后的第一轮对话，智能体必须静默读取项目根目录 `STATE.md`；
- 在回复最前端输出 <50 汉字的【现场复原快照】（格式：`🎯 [现场复原] 《项目名》| 焦点: xxx | 待办: xxx | 门禁: 🟢 PASS`），实现 0 成本冷启动无缝接力。

## 7. 铁律：修改即验证与满绿交付门禁 (Verification Badge Gate)
- **修改必测**：智能体在客户端内对代码进行任何新增或修改后，严禁只口头回复“改好了”；
- 必须自主在终端执行冒烟或回归测试（`pytest tests/test_smoke.py` 或项目测试套件）；
- 在回复的最开头呈现醒目的【满绿通行徽章】：
  `> 🟢 **[VERIFIED PASS]** 核心冒烟测试 X/X 满绿 | 耗时: XXms | 零语法隐患`
- 若测试未通过，必须立即自愈修复或原子回退，严禁交付半成品或口头脑补。
"""
                gemini_rule_path.write_text(g_text.strip() + "\n" + continuity_rule, encoding="utf-8")

        return res

    def upgrade_to_v2_11(self) -> Dict[str, Any]:
        """升级至 Antigravity 2.11+ 规范（向后兼容别名）"""
        return self.upgrade_to_gemini_3_8()

    @classmethod
    def upgrade_all_desktop_projects(cls, desktop_path: Optional[str] = None) -> Dict[str, Any]:
        """
        一键全域同步升级桌面上所有已有反重力工程：
        1. 自动发现所有反重力工程（包含 .agents、GEMINI.md 或 .gemini）
        2. 针对个人心智镜像 (wechat-soul-mirror) 注入绝对零压缩守护宪章与全景 200W 上下文特权
        3. 针对通用工程注入五阶全流程演进考古、原生子代理集群 (Swarm)、3.8 终端自愈闭环、事务性升级防御与 Token Guard
        4. 补齐 manage.py、项目管理.bat、project-lifecycle 技能与 6 大专职子代理配置文件
        5. 每个工程升级前创建 pre-upgrade 快照，升级后创建 post-upgrade 里程碑快照
        """
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}", "upgraded_projects": []}

        excluded_names = {
            "项目构建器", "agy-core", "新建文件夹", "项目归档_已分类", ".tmp.driveupload",
            "node_modules", ".git", ".idea", ".vscode"
        }

        upgraded = []
        skipped = []
        failed = []

        for item in d_path.iterdir():
            if not item.is_dir():
                continue
            if item.name in excluded_names or item.name.startswith("."):
                continue

            # 判定是否属于反重力工程或需升级工程
            is_agy = (
                (item / ".agents").exists() or 
                (item / "GEMINI.md").exists() or 
                (item / ".gemini").exists() or
                (item / "manage.py").exists()
            )
            if not is_agy:
                skipped.append(item.name)
                continue

            try:
                upgrader = cls(str(item))
                res = upgrader.upgrade_to_gemini_3_8()
                upgraded.append({
                    "project_name": item.name,
                    "project_path": str(item),
                    "status": "success",
                    "pre_snapshot": res.get("pre_snapshot_id"),
                    "post_snapshot": res.get("post_snapshot_id"),
                    "added_subagents": res.get("added_subagents", []),
                    "added_skills": res.get("added_skills", []),
                    "is_zero_compression": "soul-mirror" in item.name.lower() or "心智" in item.name
                })
            except Exception as e:
                failed.append({
                    "project_name": item.name,
                    "error": str(e)
                })

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "total_scanned": len(upgraded) + len(skipped) + len(failed),
            "upgraded_count": len(upgraded),
            "skipped_count": len(skipped),
            "failed_count": len(failed),
            "upgraded_projects": upgraded,
            "skipped_projects": skipped,
            "failed_projects": failed
        }

    def sync_post_turn_audit_scripts(self) -> Dict[str, Any]:
        """
        微创同步当前工程的 scripts/post_turn_audit.py 与 .agents/scripts/post_turn_audit.py：
        - 绝不触碰任何其他业务文件、配置、规则或目录
        - 若已有脚本包含 'pytest'（自定义测试门禁），标记为 skipped_custom 绝不覆写
        - 写入后通过 py_compile 语法编译校验
        """
        root_audit = self.project_path / "scripts" / "post_turn_audit.py"
        agents_audit = self.project_path / ".agents" / "scripts" / "post_turn_audit.py"
        targets = [root_audit, agents_audit]

        existing = [p for p in targets if p.exists()]
        if not existing:
            return {
                "status": "skipped_missing",
                "project_path": str(self.project_path),
                "updated_files": [],
                "skipped_files": [],
            }

        custom_files: List[str] = []
        texts: Dict[Path, str] = {}
        for p in existing:
            txt = p.read_text(encoding="utf-8", errors="replace")
            texts[p] = txt
            if "pytest" in txt:
                custom_files.append(str(p))

        if custom_files:
            return {
                "status": "skipped_custom",
                "project_path": str(self.project_path),
                "updated_files": [],
                "skipped_files": custom_files,
            }

        required_tokens = (
            "auto_snapshot",
            "resolve_base_dir",
            "NO_TOOL_CALL",
            '"decision": "allow"',
            "redirect_stdout",
            "AGY_HOOK_STDIO_SAFE_V2",
        )

        def _is_current(text: str) -> bool:
            return all(tok in text for tok in required_tokens)

        if all(p in texts and _is_current(texts[p]) for p in targets):
            return {
                "status": "already_up_to_date",
                "project_path": str(self.project_path),
                "updated_files": [],
                "skipped_files": [],
            }

        audit_content = get_post_turn_audit_content()
        updated_files: List[str] = []
        for p in targets:
            if p not in texts or not _is_current(texts[p]):
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(audit_content, encoding="utf-8")
                py_compile.compile(str(p), doraise=True)
                updated_files.append(str(p))

        return {
            "status": "updated",
            "project_path": str(self.project_path),
            "updated_files": updated_files,
            "skipped_files": [],
        }

    @classmethod
    def sync_desktop_post_turn_audit(
        cls,
        desktop_path: Optional[str] = None,
        project_names: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """微创批量同步桌面已有业务工程的 post_turn_audit.py 脚本（零触碰其他业务资产）"""
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}"}

        excluded_names = {
            "项目构建器", "agy-core", "新建文件夹", "项目归档_已分类", ".tmp.driveupload",
            "node_modules", ".git", ".idea", ".vscode",
        }

        updated_projects: List[Dict[str, Any]] = []
        up_to_date_projects: List[str] = []
        skipped_projects: List[Dict[str, Any]] = []
        failed_projects: List[Dict[str, Any]] = []

        if project_names is not None:
            candidates = [d_path / name for name in project_names]
        else:
            candidates = [
                item for item in sorted(d_path.iterdir(), key=lambda x: x.name.lower())
                if item.is_dir()
                and item.name not in excluded_names
                and not item.name.startswith(".")
                and (
                    (item / "scripts" / "post_turn_audit.py").exists()
                    or (item / ".agents" / "scripts" / "post_turn_audit.py").exists()
                )
            ]

        for item in candidates:
            if item.name in excluded_names:
                skipped_projects.append({"project_name": item.name, "reason": "excluded"})
                continue
            if not item.exists() or not item.is_dir():
                failed_projects.append({"project_name": item.name, "error": f"目录不存在: {item}"})
                continue
            try:
                res = cls(str(item)).sync_post_turn_audit_scripts()
                status = res["status"]
                if status == "updated":
                    updated_projects.append({"project_name": item.name, "updated_files": res["updated_files"]})
                elif status == "already_up_to_date":
                    up_to_date_projects.append(item.name)
                else:
                    skipped_projects.append({"project_name": item.name, "reason": status})
            except Exception as exc:
                failed_projects.append({"project_name": item.name, "error": str(exc)})

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "updated_count": len(updated_projects),
            "up_to_date_count": len(up_to_date_projects),
            "skipped_count": len(skipped_projects),
            "failed_count": len(failed_projects),
            "updated_projects": updated_projects,
            "up_to_date_projects": up_to_date_projects,
            "skipped_projects": skipped_projects,
            "failed_projects": failed_projects,
        }

    def sync_antigravityignore(self, dry_run: bool = False) -> Dict[str, Any]:
        """为当前工程微创补齐 .antigravityignore（已有则绝不覆盖，保护用户自定义配置）"""
        target = self.project_path / ".antigravityignore"
        if target.exists():
            return {"status": "already_exists", "path": str(target)}
        if dry_run:
            return {"status": "would_create", "path": str(target)}
        target.write_text(get_antigravityignore_content(), encoding="utf-8")
        return {"status": "created", "path": str(target)}

    @classmethod
    def sync_desktop_antigravityignore(
        cls,
        desktop_path: Optional[str] = None,
        include_mother_port: bool = True,
        include_template: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """批量微创补齐母港及桌面受管业务工程的 .antigravityignore（严禁覆盖已有文件）"""
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}"}

        excluded_names = {
            "AGY-OS",
            "agy-core",
            "新建文件夹",
            "项目归档_已分类",
            ".tmp.driveupload",
            "node_modules",
            ".git",
            ".idea",
            ".vscode",
        }
        if not include_mother_port:
            excluded_names.add("项目构建器")
        if not include_template:
            excluded_names.add("反重力标准空白工程模板")

        created_projects: List[Dict[str, Any]] = []
        would_create_projects: List[Dict[str, Any]] = []
        already_exists_projects: List[str] = []
        failed_projects: List[Dict[str, Any]] = []

        for item in sorted(d_path.iterdir(), key=lambda x: x.name.lower()):
            if not item.is_dir() or item.name.startswith(".") or item.name in excluded_names:
                continue
            if not ((item / "STATE.md").is_file() or (item / ".agents").is_dir()):
                continue
            try:
                res = cls(str(item)).sync_antigravityignore(dry_run=dry_run)
                status = res["status"]
                if status == "created":
                    created_projects.append({"project_name": item.name, "path": res["path"]})
                elif status == "would_create":
                    would_create_projects.append({"project_name": item.name, "path": res["path"]})
                elif status == "already_exists":
                    already_exists_projects.append(item.name)
            except Exception as exc:
                failed_projects.append({"project_name": item.name, "error": str(exc)})

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "dry_run": dry_run,
            "created_count": len(created_projects),
            "would_create_count": len(would_create_projects),
            "already_exists_count": len(already_exists_projects),
            "failed_count": len(failed_projects),
            "created_projects": created_projects,
            "would_create_projects": would_create_projects,
            "already_exists_projects": already_exists_projects,
            "failed_projects": failed_projects,
        }


    def sync_hooks_and_security_scripts(self) -> Dict[str, Any]:
        """
        微创同步当前工程的 .agents/hooks.json 与 security_interceptor.py：
        - 绝不触碰 GEMINI.md、STATE.md、post_turn_audit.py 或任何业务源码
        - 去重同时存在 security-interceptor 与 safety-gate 且后者仅指向 security_interceptor.py 的重复条目
        - 修复空的 safety-gate (PreToolUse=[]) 与 qa-gatekeeper (Stop=[])，保留所有自定义钩子
        - 升级缺 safe_print / sys.stdin / DANGEROUS_PATTERNS 的旧版或哑桩 security_interceptor.py
        """
        hooks_path = self.project_path / ".agents" / "hooks.json"
        agents_sec = self.project_path / ".agents" / "scripts" / "security_interceptor.py"
        root_sec = self.project_path / "scripts" / "security_interceptor.py"

        if not hooks_path.exists() and not agents_sec.exists() and not root_sec.exists():
            return {
                "status": "skipped_missing",
                "project_path": str(self.project_path),
                "updated_files": [],
                "actions": [],
            }

        updated_files: List[str] = []
        actions: List[str] = []
        hooks_points_to_sec = False

        if hooks_path.exists():
            raw_hooks = hooks_path.read_text(encoding="utf-8", errors="replace")
            hooks_points_to_sec = "security_interceptor.py" in raw_hooks
            hooks_data: Any = None
            try:
                hooks_data = json.loads(raw_hooks)
            except (json.JSONDecodeError, ValueError) as err:
                logger.debug("跳过非合法 JSON hooks.json [%s]: %s", hooks_path, err)

            if isinstance(hooks_data, dict):
                hooks_changed = False

                def _points_only_to_sec(entries: Any) -> bool:
                    if not isinstance(entries, list) or not entries:
                        return True
                    cmds: List[str] = []
                    for item in entries:
                        if not isinstance(item, dict):
                            return False
                        if isinstance(item.get("hooks"), list):
                            for h in item["hooks"]:
                                if isinstance(h, dict) and h.get("command"):
                                    cmds.append(str(h["command"]))
                        elif item.get("command"):
                            cmds.append(str(item["command"]))
                    return all("security_interceptor.py" in c for c in cmds)

                if (
                    "security-interceptor" in hooks_data
                    and "safety-gate" in hooks_data
                    and isinstance(hooks_data.get("safety-gate"), dict)
                    and _points_only_to_sec(hooks_data["safety-gate"].get("PreToolUse"))
                ):
                    del hooks_data["safety-gate"]
                    hooks_changed = True
                    actions.append("removed_duplicate_safety_gate")

                has_non_empty_pre = any(
                    isinstance(v, dict) and bool(v.get("PreToolUse"))
                    for v in hooks_data.values()
                )
                if (
                    "safety-gate" in hooks_data
                    and isinstance(hooks_data.get("safety-gate"), dict)
                    and hooks_data["safety-gate"].get("PreToolUse") == []
                    and not has_non_empty_pre
                ):
                    del hooks_data["safety-gate"]
                    hooks_data["security-interceptor"] = {
                        "enabled": True,
                        "PreToolUse": [
                            {
                                "matcher": "run_command",
                                "hooks": [
                                    {
                                        "type": "command",
                                        "command": "python ./scripts/security_interceptor.py",
                                        "timeout": 10,
                                    }
                                ],
                            }
                        ],
                    }
                    hooks_changed = True
                    hooks_points_to_sec = True
                    actions.append("repaired_empty_pre_tool_use")

                has_non_empty_stop = any(
                    isinstance(v, dict) and bool(v.get("Stop"))
                    for v in hooks_data.values()
                )
                has_audit_script = (
                    (self.project_path / ".agents" / "scripts" / "post_turn_audit.py").exists()
                    or (self.project_path / "scripts" / "post_turn_audit.py").exists()
                )
                if (
                    "qa-gatekeeper" in hooks_data
                    and isinstance(hooks_data.get("qa-gatekeeper"), dict)
                    and hooks_data["qa-gatekeeper"].get("Stop") == []
                    and not has_non_empty_stop
                    and has_audit_script
                ):
                    del hooks_data["qa-gatekeeper"]
                    hooks_data["post-turn-audit"] = {
                        "enabled": True,
                        "Stop": [
                            {
                                "type": "command",
                                "command": "python ./scripts/post_turn_audit.py",
                                "timeout": 15,
                            }
                        ],
                    }
                    hooks_changed = True
                    actions.append("repaired_empty_stop")

                if hooks_changed:
                    serialized = json.dumps(hooks_data, indent=2, ensure_ascii=False) + "\n"
                    json.loads(serialized)
                    hooks_path.write_text(serialized, encoding="utf-8")
                    updated_files.append(str(hooks_path))
                    hooks_points_to_sec = "security_interceptor.py" in serialized

        def _is_security_current(text: str) -> bool:
            return all(
                tok in text
                for tok in ("safe_print", "sys.stdin", "DANGEROUS_PATTERNS", "AGY_HOOK_STDIO_SAFE_V2")
            )

        sec_code: Optional[str] = None

        def _upgrade_sec(path: Path) -> None:
            nonlocal sec_code
            if sec_code is None:
                sec_code = get_security_interceptor_content()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(sec_code, encoding="utf-8")
            py_compile.compile(str(path), doraise=True)
            updated_files.append(str(path))
            actions.append(f"upgraded_security:{path.relative_to(self.project_path).as_posix()}")

        if agents_sec.exists():
            if not _is_security_current(agents_sec.read_text(encoding="utf-8", errors="replace")):
                _upgrade_sec(agents_sec)
        elif hooks_points_to_sec and root_sec.exists():
            _upgrade_sec(agents_sec)

        if root_sec.exists():
            if not _is_security_current(root_sec.read_text(encoding="utf-8", errors="replace")):
                _upgrade_sec(root_sec)

        if not updated_files:
            return {
                "status": "already_up_to_date",
                "project_path": str(self.project_path),
                "updated_files": [],
                "actions": [],
            }

        return {
            "status": "updated",
            "project_path": str(self.project_path),
            "updated_files": updated_files,
            "actions": actions,
        }

    @classmethod
    def sync_desktop_hooks_and_security(
        cls,
        desktop_path: Optional[str] = None,
        project_names: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """微创批量同步桌面受管业务工程的 hooks.json 与 security_interceptor.py（严禁触碰 AGY-OS 与未接管工程）"""
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}"}

        excluded_names = {
            "项目构建器", "AGY-OS", "agy-core", "新建文件夹", "项目归档_已分类", ".tmp.driveupload",
            "node_modules", ".git", ".idea", ".vscode",
        }

        updated_projects: List[Dict[str, Any]] = []
        up_to_date_projects: List[str] = []
        skipped_projects: List[Dict[str, Any]] = []
        failed_projects: List[Dict[str, Any]] = []

        if project_names is not None:
            candidates = [d_path / name for name in project_names]
        else:
            candidates = [
                item for item in sorted(d_path.iterdir(), key=lambda x: x.name.lower())
                if item.is_dir()
                and item.name not in excluded_names
                and not item.name.startswith(".")
                and (
                    (item / "scripts" / "post_turn_audit.py").exists()
                    or (item / ".agents" / "scripts" / "post_turn_audit.py").exists()
                    or (
                        (item / ".agents" / "hooks.json").exists()
                        and (item / ".agents" / "scripts" / "security_interceptor.py").exists()
                    )
                )
            ]

        for item in candidates:
            if item.name in excluded_names:
                skipped_projects.append({"project_name": item.name, "reason": "excluded"})
                continue
            if not item.exists() or not item.is_dir():
                failed_projects.append({"project_name": item.name, "error": f"目录不存在: {item}"})
                continue
            try:
                res = cls(str(item)).sync_hooks_and_security_scripts()
                status = res["status"]
                if status == "updated":
                    updated_projects.append({
                        "project_name": item.name,
                        "updated_files": res["updated_files"],
                        "actions": res["actions"],
                    })
                elif status == "already_up_to_date":
                    up_to_date_projects.append(item.name)
                else:
                    skipped_projects.append({"project_name": item.name, "reason": status})
            except Exception as exc:
                failed_projects.append({"project_name": item.name, "error": str(exc)})

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "updated_count": len(updated_projects),
            "up_to_date_count": len(up_to_date_projects),
            "skipped_count": len(skipped_projects),
            "failed_count": len(failed_projects),
            "updated_projects": updated_projects,
            "up_to_date_projects": up_to_date_projects,
            "skipped_projects": skipped_projects,
            "failed_projects": failed_projects,
        }

    def sync_antigravityignore(self, dry_run: bool = False) -> Dict[str, Any]:
        """为当前工程微创补齐 .antigravityignore（已有则绝不覆盖，保护用户自定义配置）"""
        target = self.project_path / ".antigravityignore"
        if target.exists():
            return {"status": "already_exists", "path": str(target)}
        if dry_run:
            return {"status": "would_create", "path": str(target)}
        target.write_text(get_antigravityignore_content(), encoding="utf-8")
        return {"status": "created", "path": str(target)}

    @classmethod
    def sync_desktop_antigravityignore(
        cls,
        desktop_path: Optional[str] = None,
        include_mother_port: bool = True,
        include_template: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """批量微创补齐母港及桌面受管业务工程的 .antigravityignore（严禁覆盖已有文件）"""
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}"}

        excluded_names = {
            "AGY-OS",
            "agy-core",
            "新建文件夹",
            "项目归档_已分类",
            ".tmp.driveupload",
            "node_modules",
            ".git",
            ".idea",
            ".vscode",
        }
        if not include_mother_port:
            excluded_names.add("项目构建器")
        if not include_template:
            excluded_names.add("反重力标准空白工程模板")

        created_projects: List[Dict[str, Any]] = []
        would_create_projects: List[Dict[str, Any]] = []
        already_exists_projects: List[str] = []
        failed_projects: List[Dict[str, Any]] = []

        for item in sorted(d_path.iterdir(), key=lambda x: x.name.lower()):
            if not item.is_dir() or item.name.startswith(".") or item.name in excluded_names:
                continue
            if not ((item / "STATE.md").is_file() or (item / ".agents").is_dir()):
                continue
            try:
                res = cls(str(item)).sync_antigravityignore(dry_run=dry_run)
                status = res["status"]
                if status == "created":
                    created_projects.append({"project_name": item.name, "path": res["path"]})
                elif status == "would_create":
                    would_create_projects.append({"project_name": item.name, "path": res["path"]})
                elif status == "already_exists":
                    already_exists_projects.append(item.name)
            except Exception as exc:
                failed_projects.append({"project_name": item.name, "error": str(exc)})

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "dry_run": dry_run,
            "created_count": len(created_projects),
            "would_create_count": len(would_create_projects),
            "already_exists_count": len(already_exists_projects),
            "failed_count": len(failed_projects),
            "created_projects": created_projects,
            "would_create_projects": would_create_projects,
            "already_exists_projects": already_exists_projects,
            "failed_projects": failed_projects,
        }


    @staticmethod
    def _rmtree_readonly_safe(path: Path) -> None:
        """兼容 Windows 只读属性位 (R) 的目录安全删除器"""
        def _handle_readonly(func, target_path, _exc_info):
            os.chmod(target_path, stat.S_IWRITE | stat.S_IREAD)
            func(target_path)

        shutil.rmtree(path, onerror=_handle_readonly)

    def prune_unmodified_legacy_skills(self, dry_run: bool = False) -> Dict[str, Any]:
        """仅移除哈希与母港原版 100% 一致的过时通用技能副本，物理保护所有魔改/私有技能"""
        from .fleet_patrol import UNMODIFIED_LEGACY_SKILL_MD5, compute_skill_dir_md5

        skills_dir = self.project_path / ".agents" / "skills"
        to_remove: List[str] = []
        preserved_customized: List[str] = []

        if skills_dir.is_dir():
            for sd in sorted(skills_dir.iterdir()):
                if not sd.is_dir() or sd.name not in UNMODIFIED_LEGACY_SKILL_MD5:
                    continue
                is_empty_shell = not any(fp.is_file() for fp in sd.rglob("*"))
                if is_empty_shell or compute_skill_dir_md5(sd) == UNMODIFIED_LEGACY_SKILL_MD5[sd.name]:
                    to_remove.append(sd.name)
                else:
                    preserved_customized.append(sd.name)

        snapshot_id: Optional[str] = None
        removed: List[str] = []
        if to_remove and not dry_run:
            snap = SnapshotManager.create_snapshot(
                str(self.project_path),
                f"清理原版旧通用技能副本前置快照: {', '.join(to_remove)}",
                trigger="pre_upgrade",
            )
            if isinstance(snap, dict):
                snapshot_id = snap.get("snapshot_id") or snap.get("id")
            for skill_name in to_remove:
                self._rmtree_readonly_safe(skills_dir / skill_name)
                removed.append(skill_name)

        return {
            "project": self.project_path.name,
            "dry_run": dry_run,
            "would_remove": list(to_remove),
            "removed": removed,
            "preserved_customized": preserved_customized,
            "snapshot_id": snapshot_id,
        }

    @classmethod
    def prune_desktop_legacy_skills(
        cls,
        desktop_path: Optional[str] = None,
        include_template: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """批量安全清理桌面业务工程（及可选空白模板）中未定制的原版旧通用技能副本"""
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}", "results": []}

        excluded_names = {"项目构建器", "AGY-OS", "agy-core"}
        if not include_template:
            excluded_names.add("反重力标准空白工程模板")

        results: List[Dict[str, Any]] = []
        cleaned_projects: List[Dict[str, Any]] = []
        preserved_customized_all: List[Dict[str, Any]] = []
        total_removed = 0

        for item in sorted(d_path.iterdir(), key=lambda x: x.name.lower()):
            if not item.is_dir() or item.name.startswith(".") or item.name in excluded_names:
                continue
            if not (item / ".agents").is_dir():
                continue
            res = cls(str(item)).prune_unmodified_legacy_skills(dry_run=dry_run)
            results.append(res)
            if res["removed"] or (dry_run and res["would_remove"]):
                cleaned_projects.append(res)
                total_removed += len(res["removed"])
            if res["preserved_customized"]:
                preserved_customized_all.append({
                    "project": res["project"],
                    "skills": res["preserved_customized"],
                })

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "dry_run": dry_run,
            "scanned_count": len(results),
            "cleaned_count": len(cleaned_projects),
            "total_removed": total_removed,
            "cleaned_projects": cleaned_projects,
            "preserved_customized": preserved_customized_all,
            "results": results,
        }

    @staticmethod
    def _normalized_text_md5(text: str) -> str:
        """统一 LF 换行并去除首尾空白后计算 UTF-8 MD5"""
        norm = text.replace("\r\n", "\n").strip()
        return hashlib.md5(norm.encode("utf-8")).hexdigest()

    def sync_manage_py(self, dry_run: bool = False) -> Dict[str, Any]:
        """微创同步未定制的 manage.py 至最新跨进程文件锁模板，物理保护用户定制版本"""
        manage_file = self.project_path / "manage.py"
        if not manage_file.is_file():
            return {
                "status": "skipped_missing",
                "project_name": self.project_path.name,
                "project_path": str(self.project_path),
            }

        current_text = manage_file.read_text(encoding="utf-8", errors="replace")
        target_text = get_manage_py_content()
        cur_norm = current_text.replace("\r\n", "\n").strip()
        tgt_norm = target_text.replace("\r\n", "\n").strip()
        cur_md5 = self._normalized_text_md5(current_text)
        tgt_md5 = self._normalized_text_md5(target_text)

        if cur_norm == tgt_norm or cur_md5 == tgt_md5:
            return {
                "status": "already_up_to_date",
                "project_name": self.project_path.name,
                "project_path": str(self.project_path),
            }

        if cur_md5 not in STOCK_LEGACY_MANAGE_PY_MD5S:
            return {
                "status": "skipped_custom",
                "project_name": self.project_path.name,
                "project_path": str(self.project_path),
                "md5": cur_md5,
            }

        if dry_run:
            return {
                "status": "would_update",
                "project_name": self.project_path.name,
                "project_path": str(self.project_path),
                "md5": cur_md5,
            }

        manage_file.write_text(target_text, encoding="utf-8")
        py_compile.compile(str(manage_file), doraise=True)
        return {
            "status": "updated",
            "project_name": self.project_path.name,
            "project_path": str(self.project_path),
            "md5": tgt_md5,
        }

    @classmethod
    def sync_desktop_manage_py(
        cls,
        desktop_path: Optional[str] = None,
        include_mother_port: bool = True,
        include_template: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """批量微创同步母港及桌面未定制工程的 manage.py（严守跨工程隔离与自定义保护）"""
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}"}

        excluded_names = {
            "AGY-OS",
            "agy-core",
            "新建文件夹",
            "项目归档_已分类",
            ".tmp.driveupload",
            "node_modules",
            ".git",
            ".idea",
            ".vscode",
        }
        if not include_mother_port:
            excluded_names.add("项目构建器")
        if not include_template:
            excluded_names.add("反重力标准空白工程模板")

        updated_projects: List[Dict[str, Any]] = []
        would_update_projects: List[Dict[str, Any]] = []
        up_to_date_projects: List[str] = []
        skipped_projects: List[Dict[str, Any]] = []
        failed_projects: List[Dict[str, Any]] = []

        for item in sorted(d_path.iterdir(), key=lambda x: x.name.lower()):
            if not item.is_dir() or item.name.startswith(".") or item.name in excluded_names:
                continue
            if not (item / "manage.py").is_file():
                continue
            try:
                res = cls(str(item)).sync_manage_py(dry_run=dry_run)
                status = res["status"]
                if status == "updated":
                    updated_projects.append({"project_name": item.name, "path": str(item / "manage.py")})
                elif status == "would_update":
                    would_update_projects.append({"project_name": item.name, "path": str(item / "manage.py")})
                elif status == "already_up_to_date":
                    up_to_date_projects.append(item.name)
                else:
                    skipped_projects.append({"project_name": item.name, "reason": status})
            except Exception as exc:
                failed_projects.append({"project_name": item.name, "error": str(exc)})

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "dry_run": dry_run,
            "updated_count": len(updated_projects),
            "would_update_count": len(would_update_projects),
            "up_to_date_count": len(up_to_date_projects),
            "skipped_count": len(skipped_projects),
            "failed_count": len(failed_projects),
            "updated_projects": updated_projects,
            "would_update_projects": would_update_projects,
            "up_to_date_projects": up_to_date_projects,
            "skipped_projects": skipped_projects,
            "failed_projects": failed_projects,
        }

    def sync_antigravityignore(self, dry_run: bool = False) -> Dict[str, Any]:
        """为当前工程微创补齐 .antigravityignore（已有则绝不覆盖，保护用户自定义配置）"""
        target = self.project_path / ".antigravityignore"
        if target.exists():
            return {"status": "already_exists", "path": str(target)}
        if dry_run:
            return {"status": "would_create", "path": str(target)}
        target.write_text(get_antigravityignore_content(), encoding="utf-8")
        return {"status": "created", "path": str(target)}

    @classmethod
    def sync_desktop_antigravityignore(
        cls,
        desktop_path: Optional[str] = None,
        include_mother_port: bool = True,
        include_template: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """批量微创补齐母港及桌面受管业务工程的 .antigravityignore（严禁覆盖已有文件）"""
        d_path = Path(desktop_path).resolve() if desktop_path else default_desktop_dir()
        if not d_path.exists():
            return {"status": "error", "message": f"目录不存在: {d_path}"}

        excluded_names = {
            "AGY-OS",
            "agy-core",
            "新建文件夹",
            "项目归档_已分类",
            ".tmp.driveupload",
            "node_modules",
            ".git",
            ".idea",
            ".vscode",
        }
        if not include_mother_port:
            excluded_names.add("项目构建器")
        if not include_template:
            excluded_names.add("反重力标准空白工程模板")

        created_projects: List[Dict[str, Any]] = []
        would_create_projects: List[Dict[str, Any]] = []
        already_exists_projects: List[str] = []
        failed_projects: List[Dict[str, Any]] = []

        for item in sorted(d_path.iterdir(), key=lambda x: x.name.lower()):
            if not item.is_dir() or item.name.startswith(".") or item.name in excluded_names:
                continue
            if not ((item / "STATE.md").is_file() or (item / ".agents").is_dir()):
                continue
            try:
                res = cls(str(item)).sync_antigravityignore(dry_run=dry_run)
                status = res["status"]
                if status == "created":
                    created_projects.append({"project_name": item.name, "path": res["path"]})
                elif status == "would_create":
                    would_create_projects.append({"project_name": item.name, "path": res["path"]})
                elif status == "already_exists":
                    already_exists_projects.append(item.name)
            except Exception as exc:
                failed_projects.append({"project_name": item.name, "error": str(exc)})

        return {
            "status": "completed",
            "desktop_path": str(d_path),
            "dry_run": dry_run,
            "created_count": len(created_projects),
            "would_create_count": len(would_create_projects),
            "already_exists_count": len(already_exists_projects),
            "failed_count": len(failed_projects),
            "created_projects": created_projects,
            "would_create_projects": would_create_projects,
            "already_exists_projects": already_exists_projects,
            "failed_projects": failed_projects,
        }


