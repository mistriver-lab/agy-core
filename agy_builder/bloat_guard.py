"""
Antigravity 2.0 Bloat Guard (启动体积与上下文预算硬门禁)
将规则体积、STATE.md 长度与根目录杂质固化为物理机械门禁，杜绝启动膨胀。

门禁基线 (SPEC-Bloat-Guard):
1. always_on 规则总量 <= 8KB (8192 字节)
2. STATE.md <= 40 行
3. 根目录条目 <= 40
4. 所有规则文件强制包含 frontmatter `trigger` 字段 (always_on / model_decision / manual)
"""
import os
import re
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)

DEFAULT_ALWAYS_ON_MAX_BYTES = 8192      # 8KB
DEFAULT_COMBINED_ALWAYS_ON_MAX_BYTES = 12288  # 12KB (全局 + 子项目 always_on 联合上限)
DEFAULT_SINGLE_RULE_MAX_BYTES = 24000   # 24KB (Antigravity 官方单文件上限)
DEFAULT_STATE_MAX_LINES = 40            # 40 行
DEFAULT_ROOT_ENTRIES_MAX = 40           # 40 个
DEFAULT_GEMINI_MD_MAX_BYTES = 3072      # 3KB
DEFAULT_MAX_MCP_SERVERS = 5             # 单个工程 MCP 服务上限
DEFAULT_REQUIRE_TRIGGER = True
VALID_RULE_TRIGGERS = frozenset({"always_on", "model_decision", "glob", "manual"})
CONFLICTING_BROWSER_DRIVERS = frozenset({"cua-driver", "playwright", "puppeteer"})


class BloatGuard:
    """启动体积与工程膨胀物理硬门禁"""

    def __init__(
        self,
        budget_path: Optional[Union[str, Path]] = None,
        budget: Optional[Dict[str, Any]] = None,
        workspace_dir: Optional[Union[str, Path]] = None
    ):
        self.workspace_dir = Path(workspace_dir).resolve() if workspace_dir else Path.cwd().resolve()
        self.budget = self._load_budget(budget_path, budget)

    def _load_budget(
        self,
        budget_path: Optional[Union[str, Path]] = None,
        budget_override: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """加载预算配置，优先级: override > 指定路径 > 本地规则目录 > 默认值"""
        base = {
            "always_on_max_bytes": DEFAULT_ALWAYS_ON_MAX_BYTES,
            "combined_always_on_max_bytes": DEFAULT_COMBINED_ALWAYS_ON_MAX_BYTES,
            "single_rule_max_bytes": DEFAULT_SINGLE_RULE_MAX_BYTES,
            "state_max_lines": DEFAULT_STATE_MAX_LINES,
            "root_entries_max": DEFAULT_ROOT_ENTRIES_MAX,
            "gemini_md_max_bytes": DEFAULT_GEMINI_MD_MAX_BYTES,
            "max_mcp_servers": DEFAULT_MAX_MCP_SERVERS,
            "require_trigger": DEFAULT_REQUIRE_TRIGGER,
            "archived": False
        }

        path_to_try = None
        if budget_path:
            path_to_try = Path(budget_path).resolve()
        else:
            local_json = self.workspace_dir / ".agents" / "rules" / "bloat_budget.json"
            if local_json.exists():
                path_to_try = local_json

        if path_to_try and path_to_try.exists():
            try:
                data = json.loads(path_to_try.read_text(encoding="utf-8-sig"))
                cfg = data.get("budget", data)
                for k in base:
                    if k in cfg:
                        base[k] = cfg[k]
            except Exception as e:
                logger.debug("读取 bloat_budget.json 异常: %s", e)

        if budget_override:
            base.update(budget_override)

        return base

    @staticmethod
    def extract_rule_frontmatter(file_path: Path) -> Dict[str, str]:
        """提取 Markdown 规则文件开头 YAML frontmatter 中的标量与单列表字段 (trigger/globs/glob/description)。"""
        try:
            content = file_path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return {}

        m = re.match(r'^\s*---\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)', content, re.DOTALL)
        if not m:
            return {}

        meta: Dict[str, str] = {}
        current_list_key: Optional[str] = None
        list_items: List[str] = []

        def _flush_list() -> None:
            nonlocal current_list_key, list_items
            if current_list_key is not None:
                meta[current_list_key] = ", ".join(list_items)
                current_list_key = None
                list_items = []

        for line in m.group(1).splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if current_list_key is not None and stripped.startswith("- "):
                item = stripped[2:].strip().strip("\"' ")
                if item:
                    list_items.append(item)
                continue
            if ":" not in stripped:
                continue
            _flush_list()
            key, raw_val = stripped.split(":", 1)
            key = key.strip()
            val = raw_val.strip()
            if val == "" and key in ("globs", "glob"):
                current_list_key = key
                list_items = []
                continue
            if "#" in val and not val.startswith(('"', "'")):
                val = val.split("#", 1)[0].strip()
            if val in ("[]", "[ ]"):
                val = ""
            elif len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1].strip()
            else:
                val = val.strip("\"' ")
            meta[key] = val

        _flush_list()
        return meta

    @staticmethod
    def extract_rule_trigger(file_path: Path) -> Optional[str]:
        """从 Markdown 规则文件中提取 frontmatter 中的 trigger 字段。"""
        val = BloatGuard.extract_rule_frontmatter(file_path).get("trigger", "").strip()
        return val or None

    def check_rule_file(self, file_path: Union[str, Path], budget: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """检测单个规则文件规范（含四档 trigger 合法性、glob 字段与 24KB 单文件上限）。"""
        p = Path(file_path).resolve()
        active_budget = budget or self.budget
        if not p.exists() or not p.is_file():
            return {
                "path": str(p),
                "name": p.name,
                "size_bytes": 0,
                "trigger": None,
                "is_valid": False,
                "violations": [f"规则文件不存在: {p}"]
            }

        size_bytes = p.stat().st_size
        frontmatter = self.extract_rule_frontmatter(p)
        trigger = frontmatter.get("trigger", "").strip() or None
        violations = []

        if active_budget.get("require_trigger", True) and not trigger:
            violations.append(f"规则文件 {p.name} 缺少 frontmatter trigger 字段声明 (禁止无 trigger 规则)")
        if trigger:
            if trigger not in VALID_RULE_TRIGGERS:
                violations.append(
                    f"规则文件 {p.name} 的 trigger={trigger!r} 非法（宿主会静默丢弃），"
                    f"必须为 {sorted(VALID_RULE_TRIGGERS)} 之一"
                )
            elif trigger == "glob":
                globs_val = (frontmatter.get("globs") or frontmatter.get("glob") or "").strip()
                if not globs_val:
                    violations.append(f"规则文件 {p.name} 使用 trigger: glob 但缺少非空 globs/glob 字段")

        max_single_bytes = active_budget.get("single_rule_max_bytes", DEFAULT_SINGLE_RULE_MAX_BYTES)
        if size_bytes > max_single_bytes:
            violations.append(
                f"规则文件 {p.name} 体积超标: {size_bytes}B > {max_single_bytes}B (Antigravity 官方单文件上限)"
            )

        if p.name == "GEMINI.md" and size_bytes > active_budget.get("gemini_md_max_bytes", DEFAULT_GEMINI_MD_MAX_BYTES):
            violations.append(
                f"GEMINI.md 体积超标: {size_bytes}B > {active_budget.get('gemini_md_max_bytes')}B (必须 <= 3KB 铁律)"
            )

        return {
            "path": str(p),
            "name": p.name,
            "size_bytes": size_bytes,
            "trigger": trigger,
            "is_valid": len(violations) == 0,
            "violations": violations
        }

    def check_mcp_config(
        self,
        project_path: Union[str, Path],
        budget: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """校验工程 .agents/mcp_config.json 的 MCP 数量上限、精简参数与浏览器驱动冲突"""
        p = Path(project_path).resolve()
        active_budget = budget or self.budget
        mcp_file = p / ".agents" / "mcp_config.json"
        if not mcp_file.exists():
            return {
                "exists": False,
                "mcp_servers_count": 0,
                "servers": [],
                "violations": [],
            }

        try:
            data = json.loads(mcp_file.read_text(encoding="utf-8-sig"))
        except Exception as e:
            return {
                "exists": True,
                "mcp_servers_count": 0,
                "servers": [],
                "violations": [f"mcp_config.json 解析失败: {e}"],
            }

        servers = data.get("mcpServers", {})
        if not isinstance(servers, dict):
            return {
                "exists": True,
                "mcp_servers_count": 0,
                "servers": [],
                "violations": ["mcp_config.json 缺少有效的 mcpServers 对象"],
            }

        violations: List[str] = []
        max_mcp_servers = active_budget.get("max_mcp_servers", DEFAULT_MAX_MCP_SERVERS)
        if len(servers) > max_mcp_servers:
            violations.append(
                f"MCP 服务数量超标: {len(servers)} 个 > {max_mcp_servers} 个 (防工具定义上下文膨胀)"
            )

        matched_drivers = set()
        for srv_name, srv_cfg in servers.items():
            cfg = srv_cfg if isinstance(srv_cfg, dict) else {}
            raw_args = cfg.get("args", [])
            args = [str(a) for a in raw_args] if isinstance(raw_args, list) else []
            cmd = str(cfg.get("command", ""))
            joined = " ".join([srv_name.lower(), cmd.lower(), *[a.lower() for a in args]])

            if srv_name.lower() == "chrome-devtools" or "chrome-devtools-mcp" in joined:
                if "--slim" not in args or "--no-usage-statistics" not in args:
                    violations.append(
                        f"chrome-devtools MCP ({srv_name}) 必须开启 --slim 与 --no-usage-statistics 参数以控制上下文体积与遥测"
                    )

            for drv in CONFLICTING_BROWSER_DRIVERS:
                if drv in srv_name.lower() or drv in joined:
                    matched_drivers.add(drv)

        if len(matched_drivers) >= 2:
            violations.append(
                f"检测到重复浏览器驱动 MCP 冲突: {sorted(matched_drivers)} (请遵循三轨分流，勿叠加冗余浏览器 MCP)"
            )

        return {
            "exists": True,
            "mcp_servers_count": len(servers),
            "servers": list(servers.keys()),
            "violations": violations,
        }

    def check_project(self, project_path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """
        对单个反重力工程执行启动体积与防臃肿门禁体检
        检查项:
        1. rules: 无 trigger 直接判 FAIL; always_on 规则总体积 <= 8KB
        2. STATE.md: 行数 <= 40
        3. 根目录条目数: <= 40
        """
        p = Path(project_path).resolve() if project_path else self.workspace_dir
        project_budget = self.budget
        local_json = p / ".agents" / "rules" / "bloat_budget.json"
        if local_json.exists():
            project_budget = self._load_budget(budget_path=local_json)

        violations: List[str] = []

        # 0. 完结归档工程豁免 (bloat_budget.json 中 "archived": true)
        if project_budget.get("archived"):
            return {
                "project_name": p.name,
                "project_path": str(p),
                "passed": True,
                "archived": True,
                "violations": [],
                "metrics": {
                    "always_on_bytes": 0,
                    "always_on_max_bytes": project_budget.get("always_on_max_bytes", DEFAULT_ALWAYS_ON_MAX_BYTES),
                    "state_lines": None,
                    "state_max_lines": project_budget.get("state_max_lines", DEFAULT_STATE_MAX_LINES),
                    "root_entries": 0,
                    "root_entries_max": project_budget.get("root_entries_max", DEFAULT_ROOT_ENTRIES_MAX),
                    "rule_files_count": 0,
                    "invalid_rules_count": 0,
                    "mcp_servers_count": 0
                },
                "rules_detail": []
            }

        # 1. 检查规则目录

        rules_dir = p / ".agents" / "rules"
        total_always_on_bytes = 0
        rule_details: List[Dict[str, Any]] = []
        invalid_rules_count = 0

        if rules_dir.is_dir():
            for rf in sorted(rules_dir.glob("**/*.md")):
                detail = self.check_rule_file(rf, budget=project_budget)
                rule_details.append(detail)
                if not detail["is_valid"]:
                    invalid_rules_count += 1
                    violations.extend(detail["violations"])
                if detail["trigger"] == "always_on":
                    total_always_on_bytes += detail["size_bytes"]

        max_always_on = project_budget.get("always_on_max_bytes", DEFAULT_ALWAYS_ON_MAX_BYTES)
        if total_always_on_bytes > max_always_on:
            violations.append(
                f"always_on 规则总体积超标: {total_always_on_bytes}B > {max_always_on}B"
            )

        global_rules_dir = Path.home() / ".gemini" / "config" / "rules"
        global_rules_bytes = 0
        if global_rules_dir.is_dir():
            for grf in global_rules_dir.glob("*.md"):
                try:
                    global_rules_bytes += grf.stat().st_size
                except OSError as err:
                    logger.debug("统计全局规则文件体积降级 (%s): %s", grf, err)
        combined_always_on_bytes = global_rules_bytes + total_always_on_bytes
        max_combined = project_budget.get("combined_always_on_max_bytes", DEFAULT_COMBINED_ALWAYS_ON_MAX_BYTES)
        if combined_always_on_bytes > max_combined:
            violations.append(
                f"全局+子项目 always_on 联合体积超标: {combined_always_on_bytes}B ({global_rules_bytes}B+{total_always_on_bytes}B) > {max_combined}B"
            )

        # 2. 检查 STATE.md
        state_file = p / "STATE.md"
        state_lines = None
        max_state_lines = project_budget.get("state_max_lines", DEFAULT_STATE_MAX_LINES)
        if state_file.exists():
            try:
                lines = state_file.read_text(encoding="utf-8", errors="replace").splitlines()
                state_lines = len(lines)
                if state_lines > max_state_lines:
                    violations.append(
                        f"STATE.md 行数超标: {state_lines} 行 > {max_state_lines} 行"
                    )
            except OSError as e:
                violations.append(f"读取 STATE.md 失败: {e}")

        # 3. 检查根目录条目数
        root_entries = 0
        max_root_entries = project_budget.get("root_entries_max", DEFAULT_ROOT_ENTRIES_MAX)
        if p.is_dir():
            try:
                entries = [item.name for item in p.iterdir()]
                root_entries = len(entries)
                if root_entries > max_root_entries:
                    violations.append(
                        f"根目录条目数超标: {root_entries} 项 > {max_root_entries} 项"
                    )
            except OSError as e:
                violations.append(f"扫描工程根目录失败: {e}")

        # 4. 检查 MCP 防膨胀与重复浏览器驱动冲突
        mcp_report = self.check_mcp_config(p, budget=project_budget)
        violations.extend(mcp_report["violations"])

        passed = len(violations) == 0

        return {
            "project_name": p.name,
            "project_path": str(p),
            "passed": passed,
            "violations": violations,
            "metrics": {
                "always_on_bytes": total_always_on_bytes,
                "always_on_max_bytes": max_always_on,
                "global_rules_bytes": global_rules_bytes,
                "combined_always_on_bytes": combined_always_on_bytes,
                "combined_always_on_max_bytes": max_combined,
                "state_lines": state_lines,
                "state_max_lines": max_state_lines,
                "root_entries": root_entries,
                "root_entries_max": max_root_entries,
                "rule_files_count": len(rule_details),
                "invalid_rules_count": invalid_rules_count,
                "mcp_servers_count": mcp_report["mcp_servers_count"]
            },
            "rules_detail": rule_details
        }

    def scan_fleet(self, fleet_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """批量扫描桌面所有业务工程的体积与防臃肿状态"""
        base = Path(fleet_dir).resolve() if fleet_dir else Path.home() / "Desktop"
        if not base.exists():
            return {
                "fleet_dir": str(base),
                "total_projects": 0,
                "passed_count": 0,
                "failed_count": 0,
                "passed": False,
                "projects": [],
                "error": f"桌面目录不存在: {base}"
            }

        projects_report: List[Dict[str, Any]] = []
        for d in sorted(base.iterdir()):
            if not d.is_dir() or d.name.startswith(".") or "归档" in d.name:
                continue
            # 仅检查反重力工程 (具有 .agents 或 STATE.md)
            if not (d / ".agents").exists() and not (d / "STATE.md").exists():
                continue

            res = self.check_project(d)
            projects_report.append(res)

        passed_count = sum(1 for p in projects_report if p["passed"])
        failed_count = sum(1 for p in projects_report if not p["passed"])
        overall_passed = (failed_count == 0) and (len(projects_report) > 0)

        return {
            "fleet_dir": str(base),
            "total_projects": len(projects_report),
            "passed_count": passed_count,
            "failed_count": failed_count,
            "passed": overall_passed,
            "projects": projects_report
        }

    def format_report(self, report: Dict[str, Any]) -> str:
        """格式化输出易读的审计报告"""
        lines = []
        lines.append("=" * 65)
        lines.append("🛡️ 反重力 2.0 启动体积与防臃肿巡检报告 (Bloat Guard Report)")
        lines.append("=" * 65)

        # 单工程报告
        if "metrics" in report:
            p_name = report.get("project_name", "unknown")
            passed = report.get("passed", False)
            status_str = "🟢 PASS (达标)" if passed else "🔴 FAIL (超标)"
            lines.append(f"工程名称: {p_name} | 门禁判定: {status_str}")
            m = report["metrics"]
            lines.append(
                f"always_on 规则: {m['always_on_bytes']}B / 上限 {m['always_on_max_bytes']}B "
                f"({m['rule_files_count']} 个文件, {m['invalid_rules_count']} 个无效)"
            )
            state_str = f"{m['state_lines']} 行" if m['state_lines'] is not None else "未找到"
            lines.append(f"STATE.md 行数: {state_str} / 上限 {m['state_max_lines']} 行")
            lines.append(f"根目录条目数: {m['root_entries']} 项 / 上限 {m['root_entries_max']} 项")

            if report.get("violations"):
                lines.append("\n🚨 违规详情:")
                for v in report["violations"]:
                    lines.append(f"  • {v}")
            else:
                lines.append("\n✨ 零体积膨胀 | 规则全标 trigger | STATE 精炼 | 目录整洁")

        # 舰队报告
        elif "projects" in report:
            total = report.get("total_projects", 0)
            passed_cnt = report.get("passed_count", 0)
            failed_cnt = report.get("failed_count", 0)
            status_str = "🟢 全域达标" if report.get("passed") else f"🔴 存在超标 ({failed_cnt}/{total})"
            lines.append(f"扫描目录: {report.get('fleet_dir')} | 总体判定: {status_str}")
            lines.append(f"工程总数: {total} | 达标: {passed_cnt} | 违规: {failed_cnt}")
            lines.append("-" * 65)

            for p in report["projects"]:
                p_icon = "🟢" if p["passed"] else "🔴"
                pm = p["metrics"]
                st_lines = f"{pm['state_lines']}L" if pm['state_lines'] is not None else "N/A"
                lines.append(
                    f"{p_icon} {p['project_name']:<22} | always_on: {pm['always_on_bytes']:>5}B | "
                    f"STATE: {st_lines:>4} | 根目录: {pm['root_entries']:>2}项"
                )
                if not p["passed"]:
                    for v in p["violations"]:
                        lines.append(f"    ↳ ⚠️ {v}")

        lines.append("=" * 65)
        return "\n".join(lines)
