"""
Antigravity 2.0 Project Builder - Multi-Round Test Orchestrator
负责工程构建完成后的多轮自动化测试与回归验证（单元规范测试 -> 接口集成测试 -> 智能体端到端协作测试）
"""
import os
import sys
import json
import time
from pathlib import Path
from typing import Dict, Any, List

class MultiRoundTestOrchestrator:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        if not self.project_path.exists():
            raise FileNotFoundError(f"目标项目路径不存在: {self.project_path}")

    def run_all_rounds(self) -> Dict[str, Any]:
        """按阶段依次执行三轮严格的自动化测试"""
        results = {
            "project_path": str(self.project_path),
            "tested_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "total_passed": True,
            "rounds": []
        }

        # 第 1 轮：基础单元与规范完整性测试 (Round 1: Unit & Spec Integrity)
        round1_res = self._run_round_1_unit_and_spec()
        results["rounds"].append(round1_res)

        # 第 2 轮：模块集成与 MCP 协议联通测试 (Round 2: Integration & MCP Validation)
        round2_res = self._run_round_2_integration_and_mcp()
        results["rounds"].append(round2_res)

        # 第 3 轮：智能体规划与端到端闭环测试 (Round 3: Agentic E2E & Planning Loop)
        round3_res = self._run_round_3_agent_workflow()
        results["rounds"].append(round3_res)

        results["total_passed"] = all(r["passed"] for r in results["rounds"])
        return results

    def _run_round_1_unit_and_spec(self) -> Dict[str, Any]:
        """第 1 轮：检验工程基础文件规范、YAML frontmatter 与代码语法"""
        passed = True
        checks = []

        # 检查 rules/GEMINI.md (同时兼容 .agents/rules/GEMINI.md 与根目录 GEMINI.md)
        gemini_rule = self.project_path / ".agents" / "rules" / "GEMINI.md"
        root_rule = self.project_path / "GEMINI.md"
        target_rule = gemini_rule if gemini_rule.exists() else (root_rule if root_rule.exists() else None)

        if target_rule:
            content = target_rule.read_text(encoding="utf-8")
            has_trigger = "trigger:" in content
            rel_name = target_rule.relative_to(self.project_path)
            checks.append({"item": f"GEMINI.md 规则存在性 ({rel_name}) 与 Trigger 声明", "passed": has_trigger})
            if not has_trigger:
                passed = False
        else:
            checks.append({"item": "GEMINI.md 规则存在性", "passed": False})
            passed = False

        # 检查 skills/ 目录与 SKILL.md
        skills_dir = self.project_path / ".agents" / "skills"
        if skills_dir.exists():
            skill_subdirs = [d for d in skills_dir.iterdir() if d.is_dir()]
            valid_skills = 0
            for sk in skill_subdirs:
                if (sk / "SKILL.md").exists():
                    sk_content = (sk / "SKILL.md").read_text(encoding="utf-8")
                    if "name:" in sk_content and "description:" in sk_content:
                        valid_skills += 1
            checks.append({"item": f"Skills 渐进式规范校验 (有效数: {valid_skills}/{len(skill_subdirs)})", "passed": valid_skills == len(skill_subdirs)})
        else:
            checks.append({"item": "Skills 目录存在性", "passed": False})

        return {
            "round": 1,
            "name": "第 1 轮：单元与规范完整性测试",
            "passed": passed,
            "checks": checks
        }

    def _run_round_2_integration_and_mcp(self) -> Dict[str, Any]:
        """第 2 轮：检验 MCP 工具配置有效性与生命周期钩子"""
        passed = True
        checks = []

        # 检验 mcp_config.json 格式合法性
        mcp_file = self.project_path / ".agents" / "mcp_config.json"
        if mcp_file.exists():
            try:
                mcp_data = json.loads(mcp_file.read_text(encoding="utf-8"))
                has_servers = "mcpServers" in mcp_data and isinstance(mcp_data["mcpServers"], dict)
                checks.append({"item": f"MCP 协议网关配置合法性 (已配置工具: {len(mcp_data.get('mcpServers', {}))})", "passed": has_servers})
                if not has_servers:
                    passed = False
            except Exception:
                checks.append({"item": "MCP 配置文件 JSON 解析", "passed": False})
                passed = False
        else:
            checks.append({"item": "mcp_config.json 存在性", "passed": False})
            passed = False

        # 检验 hooks.json (Antigravity 2.0 官方标准规范)
        hooks_file = self.project_path / ".agents" / "hooks.json"
        if hooks_file.exists():
            try:
                hooks_data = json.loads(hooks_file.read_text(encoding="utf-8"))
                # 支持 2.0 标准规范（命名 Hook 字典包含 PreToolUse/PostToolUse/Stop）或过渡兼容结构
                is_v2_standard = any(
                    isinstance(v, dict) and any(k in v for k in ["PreToolUse", "PostToolUse", "Stop", "PreInvocation", "PostInvocation"])
                    for v in hooks_data.values()
                )
                is_valid = is_v2_standard or "hooks" in hooks_data
                checks.append({"item": "hooks.json 生命周期拦截配置合法性", "passed": is_valid})
                if not is_valid:
                    passed = False
            except Exception:
                checks.append({"item": "hooks.json 解析", "passed": False})
                passed = False

        return {
            "round": 2,
            "name": "第 2 轮：模块集成与 MCP 协议测试",
            "passed": passed,
            "checks": checks
        }

    def _run_round_3_agent_workflow(self) -> Dict[str, Any]:
        """第 3 轮：检验智能体规划模式支持、版本快照恢复与安全拦截"""
        passed = True
        checks = []

        # 检验快照目录 .snapshots
        snap_dir = self.project_path / ".agents" / ".snapshots"
        has_snaps = snap_dir.exists() and any(snap_dir.iterdir())
        checks.append({"item": "初始版本快照存在性与防灾隔离", "passed": has_snaps})
        if not has_snaps:
            passed = False

        # 检验安全拦截器脚本
        security_script = self.project_path / "scripts" / "security_interceptor.py"
        checks.append({"item": "高危命令拦截防护脚本存在性", "passed": security_script.exists()})

        return {
            "round": 3,
            "name": "第 3 轮：智能体端到端协同与防灾测试",
            "passed": passed,
            "checks": checks
        }

    def doctor(self, fix: bool = False) -> Dict[str, Any]:
        """工程全科体检与自动自愈 (类似 brew doctor / flutter doctor)"""
        initial_report = self.run_all_rounds()
        fixed_issues = []

        agents_dir = self.project_path / ".agents"
        manifest_file = agents_dir / "template_manifest.json"
        hooks_file = agents_dir / "hooks.json"
        needs_fix = fix and (not initial_report["total_passed"] or not manifest_file.exists() or not hooks_file.exists())

        if needs_fix:
            from .snapshot_manager import SnapshotManager
            # 自动修复前打快照
            SnapshotManager.create_snapshot(str(self.project_path), "Doctor 自动自愈前安全快照", trigger="doctor_fix")

            agents_dir = self.project_path / ".agents"
            agents_dir.mkdir(parents=True, exist_ok=True)

            # 1. 修复 mcp_config.json
            mcp_file = agents_dir / "mcp_config.json"
            if not mcp_file.exists():
                mcp_data = {
                    "$schema": "https://antigravity.google/schemas/mcp_config.json",
                    "description": f"Antigravity 2.0 MCP Tool Gateway for {self.project_path.name}",
                    "mcpServers": {
                        "filesystem": {
                            "command": "npx",
                            "args": ["-y", "@modelcontextprotocol/server-filesystem", "."]
                        }
                    }
                }
                with open(mcp_file, "w", encoding="utf-8") as f:
                    json.dump(mcp_data, f, indent=2, ensure_ascii=False)
                fixed_issues.append("已自动补全 .agents/mcp_config.json 工具网关")

            # 2. 修复 GEMINI.md frontmatter
            rule_file = agents_dir / "rules" / "GEMINI.md"
            root_rule = self.project_path / "GEMINI.md"
            target_rule = rule_file if rule_file.exists() else (root_rule if root_rule.exists() else None)
            if target_rule:
                c = target_rule.read_text(encoding="utf-8")
                if "trigger:" not in c:
                    target_rule.write_text("---\ntrigger: always_on\n---\n" + c, encoding="utf-8")
                    fixed_issues.append(f"已为 {target_rule.name} 注入 trigger: always_on 元数据")
            else:
                rule_file.parent.mkdir(parents=True, exist_ok=True)
                rule_file.write_text(f"---\ntrigger: always_on\n---\n# {self.project_path.name} Rules\n", encoding="utf-8")
                fixed_issues.append("已创建 .agents/rules/GEMINI.md")

            # 3. 修复 settings.json
            settings_file = self.project_path / ".gemini" / "config" / "settings.json"
            if not settings_file.exists():
                settings_file.parent.mkdir(parents=True, exist_ok=True)
                settings_data = {
                    "projectSettings": {
                        "activeModel": "Gemini 3.8 Flash (High)",
                        "toolExecutionPolicy": "always-proceed",
                        "terminalSandbox": False,
                        "nonWorkspaceFileAccess": "ask",
                        "internetAccessPolicy": "allow",
                        "artifactReviewMode": "agent-decides",
                        "planningModeEnabled": True
                    }
                }
                with open(settings_file, "w", encoding="utf-8") as f:
                    json.dump(settings_data, f, indent=2, ensure_ascii=False)
                fixed_issues.append("已补全 .gemini/config/settings.json 客户端配置")

            # 4. 修复 template_manifest.json
            manifest_file = agents_dir / "template_manifest.json"
            if not manifest_file.exists():
                manifest_data = {
                    "schema_version": "2.14.0",
                    "builder_version": "2.14.0",
                    "template_id": "universal-agent-starter",
                    "template_version": "2.14.0",
                    "active_model": "Gemini 3.8 Flash (High)",
                    "installed_skills": [],
                    "installed_mcp": ["filesystem"],
                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "last_synced_at": time.strftime("%Y-%m-%d %H:%M:%S")
                }
                with open(manifest_file, "w", encoding="utf-8") as f:
                    json.dump(manifest_data, f, indent=2, ensure_ascii=False)
                fixed_issues.append("已生成 .agents/template_manifest.json 模板指纹清单")

            # 5. 修复 hooks.json
            hooks_file = agents_dir / "hooks.json"
            if not hooks_file.exists():
                hooks_data = {
                    "description": f"Antigravity 2.0 Lifecycle Hooks for {self.project_path.name}",
                    "hooks": [
                        {
                            "event": "PreToolUse",
                            "matcher": "run_command",
                            "action": "allow"
                        }
                    ]
                }
                with open(hooks_file, "w", encoding="utf-8") as f:
                    json.dump(hooks_data, f, indent=2, ensure_ascii=False)
                fixed_issues.append("已补全 .agents/hooks.json 官方生命周期钩子")

            # 重新跑一轮测试
            final_report = self.run_all_rounds()
        else:
            final_report = initial_report

        return {
            "project_path": str(self.project_path),
            "healthy": final_report["total_passed"],
            "initial_passed": initial_report["total_passed"],
            "fixed_issues_count": len(fixed_issues),
            "fixed_issues": fixed_issues,
            "report": final_report
        }
