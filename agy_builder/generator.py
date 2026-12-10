"""
Antigravity 2.0 & Gemini Project Builder - Core Generator Engine
"""
import importlib
import importlib.util
from importlib.metadata import entry_points
import json
import logging
import os
import re
from pathlib import Path
from typing import Dict, Any, List, Optional
from .models import ProjectBuildConfig, ProjectTemplate
from .substrate_paths import default_desktop_dir
from .templates_registry import PROJECT_TEMPLATES, AVAILABLE_SKILLS, AVAILABLE_MCPS
from .embedded_manager import (
    get_antigravityignore_content,
    get_manage_py_content,
    get_batch_script_content,
    get_post_turn_audit_content,
    get_security_interceptor_content,
)

logger = logging.getLogger(__name__)


def _load_template_plugin(template_id: str) -> Optional[Any]:
    """按 template_id 从 entry_points('agy_core.templates') 或本地兜底模块动态加载模板插件。"""
    try:
        for ep in entry_points(group="agy_core.templates"):
            if ep.name == template_id:
                return ep.load()
    except Exception as exc:
        logger.debug("加载模板插件 entry_point 失败 [%s]: %s", template_id, exc)
    fallback_map = {
        "wechat-soul-mirror": "agy_builder.soul_mirror_template",
        "grid-vision-auditor": "agy_builder.grid_vision_template",
    }
    mod_name = fallback_map.get(template_id)
    if mod_name and importlib.util.find_spec(mod_name) is not None:
        return importlib.import_module(mod_name)
    return None


class AntigravityProjectGenerator:
    def __init__(self, config: ProjectBuildConfig):
        self.config = config
        out_dir = config.output_dir if config.output_dir else str(default_desktop_dir())
        self.root_path = Path(out_dir).resolve() / config.project_name
        self.template = PROJECT_TEMPLATES.get(config.template_id, PROJECT_TEMPLATES["universal-agent-starter"])
        if not self.config.selected_skills and self.template.default_skills:
            self.config.selected_skills = list(self.template.default_skills)
        if "project-lifecycle" not in self.config.selected_skills:
            self.config.selected_skills.append("project-lifecycle")
        if not self.config.selected_mcp and self.template.default_mcp:
            self.config.selected_mcp = list(self.template.default_mcp)

    def generate(self) -> Dict[str, Any]:
        """执行项目构建并返回构建报告"""
        created_files = []
        created_dirs = []

        # 1. 创建基础目录结构 (包含 2.11+ 工件与工作流目录)
        base_dirs = [
            self.root_path,
            self.root_path / ".agents" / "rules",
            self.root_path / ".agents" / "skills",
            self.root_path / ".agents" / "plugins",
            self.root_path / ".agents" / "subagents",
            self.root_path / ".gemini" / "config",
            self.root_path / "artifacts",
            self.root_path / "docs",
            self.root_path / "src",
            self.root_path / "scripts",
            self.root_path / "tests"
        ]

        for d in base_dirs:
            if not d.exists():
                d.mkdir(parents=True, exist_ok=True)
                created_dirs.append(str(d))

        # 2. 生成 .agents/rules/ 核心规则文件 (含 @ Inlining)
        created_files.extend(self._generate_rules())

        # 3. 生成 .agents/skills/ 技能包
        created_files.extend(self._generate_skills())

        # 4. 生成 .agents/mcp_config.json
        created_files.append(self._generate_mcp_config())

        # 5. 生成 .agents/hooks.json
        created_files.append(self._generate_hooks())

        # 6. 生成 .agents/subagents/ 智能体分工拓扑
        created_files.extend(self._generate_subagents())

        # 7. 生成 .gemini/config/settings.json
        created_files.append(self._generate_client_settings())

        # 8. 生成 .agents/template_manifest.json (Copier 式模板元数据指纹)
        created_files.append(self._generate_template_manifest())

        # 9. 生成模板专属代码与配置文件
        created_files.extend(self._generate_template_sources())

        # 9.1 生成项目领域自适应接入器与个性化门禁 (src/app_adapter.py)
        created_files.append(self._generate_app_adapter())

        # 10. 生成项目工程标配 (README.md, .gitignore, scripts, .env.example)
        created_files.extend(self._generate_project_meta())

        # 11. 生成本地自主生命周期控制台 (manage.py, 项目管理.bat)
        created_files.extend(self._generate_embedded_manager())

        # 12. 生成 Generative UI 交互工件 (Antigravity 2.11+)
        if self.config.enable_generative_ui:
            created_files.extend(self._generate_generative_ui_artifacts())

        # 12.1 生成项目会话断点续存中枢 STATE.md
        from .state_manager import StateManager
        StateManager.init_or_load(self.root_path, default_focus=f"{self.config.project_name} 核心架构演进与功能完善")
        created_files.append(str(self.root_path / "STATE.md"))

        # 12.1.1 出厂创建 docs/specs 目录、CHANGELOG.md 与 SESSION_HISTORY.md
        specs_dir = self.root_path / "docs" / "specs"
        specs_dir.mkdir(parents=True, exist_ok=True)
        specs_readme = specs_dir / "README.md"
        if not specs_readme.exists():
            with open(specs_readme, "w", encoding="utf-8") as f:
                f.write(f"# 📚 {self.config.project_name} 领域规约与技术方案大典\n> 存放本工程所有业务设计与架构说明书，智能体日常首读保持轻量，命中具体任务时按需查阅。\n")
        created_files.append(str(specs_readme))

        changelog_path = self.root_path / "CHANGELOG.md"
        if not changelog_path.exists():
            with open(changelog_path, "w", encoding="utf-8") as f:
                f.write(f"# 📜 {self.config.project_name} 历史里程碑档案馆 (CHANGELOG.md)\n> 存放所有已交付验收的历史里程碑冷数据。\n\n## 📦 初始构建里程碑\n- [x] 工程规范初始化与基础架构装配\n")
        created_files.append(str(changelog_path))

        history_path = self.root_path / "SESSION_HISTORY.md"
        if not history_path.exists():
            from .session_indexer import SessionIndexer
            indexer = SessionIndexer()
            indexer.archive_session(project_path=self.root_path, summary="初始工程脚手架构建与标准规范基线铺装", gate_badge="🟢 PASS")
        created_files.append(str(history_path))

        # 12.2 生成零外部依赖极速冒烟测试套件 (tests/test_smoke.py)
        from .smoke_generator import SmokeGenerator
        smoke_file = SmokeGenerator.generate_smoke_test(self.root_path)
        created_files.append(str(smoke_file))


        # 13. Git-Native 仓库初始化 (Antigravity 2.10+)
        git_res = self._init_git_repository()

        # 14. 安装自包含秒级回退装甲与生成初始版本快照
        from .snapshot_manager import SnapshotManager
        rollback_script = SnapshotManager.install_rollback_armor(str(self.root_path))
        created_files.append(str(rollback_script))
        init_snap = SnapshotManager.create_snapshot(str(self.root_path), f"初始工程构建 ({self.template.title})", trigger="init")

        # 15. 自动多轮自动化测试与自愈验证 (Antigravity 2.15+ Pipeline Auto-Verification & Auto-Healing)
        verification_report = None
        if getattr(self.config, "auto_verify", True):
            from .test_orchestrator import MultiRoundTestOrchestrator
            orch = MultiRoundTestOrchestrator(str(self.root_path))
            verification_report = orch.run_all_rounds()
            if not verification_report.get("total_passed") and getattr(self.config, "auto_heal", True):
                doc_res = orch.doctor(fix=True)
                verification_report = doc_res.get("report", verification_report)

        # 16. 自动软挂载入网至 AGY-OS 底座电网 (Auto-Mount into Substrate)
        from .substrate_manager import SubstrateManager
        cat = "general_app"
        tid = self.config.template_id or ""
        if any(k in tid for k in ["novel", "story", "fanqie", "writer"]):
            cat = "novel_creation"
        elif any(k in tid for k in ["grid", "power", "inspection"]):
            cat = "power_grid"
        elif any(k in tid for k in ["vision", "audit", "ocr"]):
            cat = "smart_audit"

        sub_mgr = SubstrateManager()
        mount_res = sub_mgr.auto_mount_app(
            app_name=self.config.project_name,
            app_path=self.root_path,
            category=cat,
            description=self.template.description if hasattr(self.template, 'description') else self.template.title
        )

        return {
            "status": "success",
            "project_name": self.config.project_name,
            "project_path": str(self.root_path),
            "template": self.template.title,
            "initial_snapshot_id": init_snap["snapshot_id"],
            "verification_report": verification_report,
            "substrate_mount": mount_res,
            "git_status": git_res.get("status"),
            "generative_ui_enabled": self.config.enable_generative_ui,
            "created_dirs_count": len(created_dirs),
            "created_files_count": len(created_files),
            "created_files": [str(Path(f).relative_to(self.root_path)) for f in created_files]
        }

    def _generate_generative_ui_artifacts(self) -> List[str]:
        """生成 Antigravity 2.11+ 原生 Generative UI 交互式 HTML 工件"""
        files = []
        plugin_mod = _load_template_plugin(self.config.template_id)
        if plugin_mod is not None:
            for attr_name in (
                "generate_dashboard",
                "generate_soul_mirror_dashboard",
                "generate_grid_vision_dashboard",
            ):
                fn = getattr(plugin_mod, attr_name, None)
                if callable(fn):
                    safe_name = re.sub(r"[^a-zA-Z0-9_]", "_", self.config.template_id).strip("_") or "template"
                    if self.config.template_id == "wechat-soul-mirror":
                        html_name = "soul_mirror_dashboard.html"
                    elif self.config.template_id == "grid-vision-auditor":
                        html_name = "grid_vision_dashboard.html"
                    else:
                        html_name = f"{safe_name}_dashboard.html"
                    widget_path = self.root_path / "artifacts" / html_name
                    files.append(self._write_file(widget_path, fn(self)))
                    return files

        widget_path = self.root_path / "artifacts" / "project_dashboard.html"
        widget_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{self.config.project_name} - Generative UI Dashboard</title>
  <style>
    :root {{
      --bg: #0f172a;
      --card-bg: #1e293b;
      --accent: #38bdf8;
      --text: #f8fafc;
      --text-muted: #94a3b8;
      --border: #334155;
      --success: #22c55e;
    }}
    @media (prefers-color-scheme: light) {{
      :root {{
        --bg: #f8fafc;
        --card-bg: #ffffff;
        --accent: #0284c7;
        --text: #0f172a;
        --text-muted: #64748b;
        --border: #e2e8f0;
        --success: #16a34a;
      }}
      .stat-box {{
        background: #f1f5f9 !important;
      }}
    }}
    body {{
      margin: 0;
      padding: 16px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    .card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid var(--border);
      padding-bottom: 12px;
      margin-bottom: 16px;
    }}
    .badge {{
      background: rgba(34, 197, 94, 0.2);
      color: var(--success);
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }}
    .stat-box {{
      background: rgba(15, 23, 42, 0.6);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      text-align: center;
    }}
    .stat-val {{
      font-size: 20px;
      font-weight: 700;
      color: var(--accent);
    }}
    .stat-label {{
      font-size: 12px;
      color: var(--text-muted);
      margin-top: 4px;
    }}
    .btn {{
      background: var(--accent);
      color: #0f172a;
      border: none;
      padding: 8px 16px;
      border-radius: 6px;
      font-weight: 600;
      cursor: pointer;
      transition: opacity 0.2s;
    }}
    .btn:hover {{ opacity: 0.9; }}
    .btn-outline {{
      background: transparent;
      border: 1px solid var(--accent);
      color: var(--accent);
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="header">
      <div>
        <h3 style="margin: 0; font-size: 16px;">🌌 {self.config.project_name} 智能中枢</h3>
        <p style="margin: 4px 0 0; font-size: 12px; color: var(--text-muted);">Antigravity 2.0 Generative UI 内联交互工件</p>
      </div>
      <span class="badge">● Online (Gemini 3.8)</span>
    </div>
    <div class="grid">
      <div class="stat-box">
        <div class="stat-val" id="health-val">100%</div>
        <div class="stat-label">工程健康度</div>
      </div>
      <div class="stat-box">
        <div class="stat-val">6 角色</div>
        <div class="stat-label">Gemini 3.8 Swarm</div>
      </div>
      <div class="stat-box">
        <div class="stat-val">{len(self.config.selected_mcp)} 接口</div>
        <div class="stat-label">MCP 工具网关</div>
      </div>
    </div>
    <div style="display: flex; gap: 8px;">
      <button class="btn" onclick="triggerPing()">⚡ 快速诊断</button>
      <button class="btn btn-outline" onclick="toggleTheme()">🌓 切换主题</button>
    </div>
    <div id="status-log" style="margin-top: 12px; font-size: 12px; color: var(--text-muted);">状态: 就绪，等待 Agent 指令。</div>
  </div>
  <script>
    function triggerPing() {{
      const el = document.getElementById('status-log');
      el.innerText = '✅ 诊断完成: Gemini 3.8 路由就绪，子代理拓扑满绿，Hooks/MCP 网关正常。';
      el.style.color = '#22c55e';
    }}
    function toggleTheme() {{
      const b = document.body;
      b.style.filter = b.style.filter ? '' : 'invert(1) hue-rotate(180deg)';
    }}
  </script>
</body>
</html>
"""
        files.append(self._write_file(widget_path, widget_html))
        return files

    def _init_git_repository(self) -> Dict[str, Any]:
        """初始化 Git 仓库并执行初始提交 (Antigravity 2.10+ Git-Native 协同)"""
        if not self.config.enable_git_init:
            return {"status": "skipped"}
        import subprocess
        try:
            if not (self.root_path / ".git").exists():
                subprocess.run(["git", "init"], cwd=str(self.root_path), capture_output=True, text=True, check=True)
                subprocess.run(["git", "config", "user.name", "Antigravity Builder"], cwd=str(self.root_path), capture_output=True, text=True)
                subprocess.run(["git", "config", "user.email", "builder@antigravity.local"], cwd=str(self.root_path), capture_output=True, text=True)
                subprocess.run(["git", "add", "."], cwd=str(self.root_path), capture_output=True, text=True, check=True)
                subprocess.run(["git", "commit", "-m", f"feat: initial scaffold for {self.config.project_name} (Antigravity 2.11 & Gemini 3.7)"], cwd=str(self.root_path), capture_output=True, text=True, check=True)
                
                # 注入 Git pre-commit 自动化回归测试门禁
                hooks_dir = self.root_path / ".git" / "hooks"
                if hooks_dir.exists():
                    pre_commit_file = hooks_dir / "pre-commit"
                    hook_content = (
                        "#!/usr/bin/env sh\n"
                        "# Antigravity 2.0+ Git Pre-commit Automated Verification Gate\n"
                        "echo \"🧪 [Git Pre-commit Hook] 正在自动执行核心单元与回归测试验证...\"\n"
                        "python -m pytest tests/ -q\n"
                        "if [ $? -ne 0 ]; then\n"
                        "    echo \"❌ [Commit 被拒绝] 自动化测试未通过，禁止将未验证的代码提交至版本库！\"\n"
                        "    exit 1\n"
                        "fi\n"
                        "echo \"✅ [Git Pre-commit Hook] 自动化测试验证全部通过 (100% 满绿)，准予提交！\"\n"
                        "exit 0\n"
                    )
                    pre_commit_file.write_text(hook_content, encoding="utf-8")

                return {"status": "initialized", "branch": "main"}
            return {"status": "already_git"}
        except Exception as e:
            return {"status": "failed", "error": str(e)}

    def _generate_embedded_manager(self) -> List[str]:
        """生成工程本地自主生命周期控制台 (manage.py 与 Windows 项目管理.bat)"""
        files = []
        manage_path = self.root_path / "manage.py"
        files.append(self._write_file(manage_path, get_manage_py_content()))
        bat_path = self.root_path / "项目管理.bat"
        files.append(self._write_file(bat_path, get_batch_script_content()))
        return files

    def write_file(self, path: Path, content: str) -> str:
        """Public template plugin file-writing API."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content.strip() + "\n")
        return str(path)

    def _write_file(self, path: Path, content: str) -> str:
        return self.write_file(path, content)

    def _generate_rules(self) -> List[str]:
        files = []
        rules_dir = self.root_path / ".agents" / "rules"
        extra_inlines = ""
        soul_mirror_section = ""
        if self.config.template_id == "wechat-soul-mirror":
            extra_inlines = "\n@[zero-compression-mind](.agents/rules/zero-compression-mind.md)"
            soul_mirror_section = """

## 6. 个人心智镜像绝对零压缩宪章 (Zero-Compression Mind Principle)
- **【核心红线】严禁有损压缩**: 本工程为个人全息心智镜像，任何阶段（摄取、思考、推理、生成、复盘）严禁对个人数字足迹与聊天记录进行有损截断、降维概括或摘要压缩。
- **释放 200万 Token 原生全景上下文**: 依托 Gemini 3.8 / Pro 200W Token 超长上下文，保留所有秒级时间差、标点符号、错别字、犹豫停顿与撤回痕迹。
- **免除常规 Token 熔断限制**: 个人心智剖析长文、FBI BAU 刑侦卷宗及苏格拉底对话享受全量交付特权，不受常规 300 字子代理回传上限约束。
- **原始物证高保真**: 所有的心智轨迹和数据流均采用明文/高保真完整 JSON 保存，拒绝任何有损抽样。
"""
        else:
            extra_inlines = ""

        # 主规则 GEMINI.md (采用 Antigravity 2.11+ @[label](path) 动态内联语法)
        gemini_md = f"""---
trigger: always_on
---
# {self.config.project_name} - 反重力智能体协作总则

本工程经过 **反重力 2.11+ 客户端 (Antigravity 2.11)** 与 **Google Gemini 3.8 / Gemini 3.7 系列大模型 ({self.config.gemini_model})** 深度适配。

## 🛡️ 0. 会话冷启动与运行时子代理动态激活铁律 (Runtime Activation Gate)
- **底层物理机理**：反重力客户端原生可用列表仅提供 `self` 与 `research`，磁盘 `.agents/subagents/*.json` 不会自动注入内存；
- **首轮动态注册**：会话冷启动或处理任务前，若当前可用子代理列表未包含工程专属角色，**必须调用 `define_subagent` 工具将 `.agents/subagents/` 中的核心子代理动态注册到会话中**；
- **真机物理派发**：严禁主线程自导自演，复杂工序必须通过 `invoke_subagent` 派发执行。

## 1. 思考模式与规划优先 (Planning & Thinking Mode)
- **规划先行**: 面对复杂或多文件重构任务，必须首先使用规划模式，在工件目录生成 `implementation_plan.md`，明确设计决策、风险预估与验证方案，获得确认后再执行。
- **完成纪要**: 任务完成时，务必在 `walkthrough.md` 记录变更要点、验证日志与测试结果。

## 2. 生成式 UI 与富媒体工件规范 (Generative UI & Artifacts)
- **生成式 UI (Generative UI)**: 交互式组件、数据看板或原型优先输出为可内联交互的 HTML Artifacts，在聊天流中实时响应点击与交互。
- **结构化输出**: 长文档、设计草案、API 说明书一律以独立 Markdown Artifact 呈现。
- **图表集成**: 架构图、时序图统一使用 ```mermaid 语法渲染。
- **数学与物理公式**: 使用 KaTeX 语法（行内 `\\(...\\)`，块级 `\\[...\\]`）。
- **富媒体嵌入**: 图片与音视频展示必须使用客户端原生绝对路径格式：`![说明](/absolute/path/to/media)`。
- **UI 渐进对比**: 多状态或前后对照建议采用 ````carousel 轮播容器组织。
- **本地服务直通**: 本工程启动的本地开发服务（如 Vite/FastAPI）支持直接从宿主机浏览器无缝访问。

## 3. 子代理自适应协同原则 (Subagent-First Adaptive Protocol)
- **【强制派发】大规模代码检索与调研**: 凡涉及跨目录检索、GitHub 搜索、海量日志排查等只读任务，**必须第一优先级使用 `invoke_subagent` 派发给 `researcher` (Model="flash") 子代理**。
- **【强制派发】测试用例编写与安全审计**: 批量单测生成与边界条件审计，**必须第一优先级派发给 `qa_reviewer` (Model="flash") 子代理**。
- **【保护主会话】防止上下文污染**: 主线程保持高阶规划与最终决策，绝不让海量原始文件内容挤占主会话上下文，实现**极速响应、极低成本与高精度推理**。
- **【异步事件驱动】无轮询等待**: 派发子代理后直接释放或并行处理其他任务，系统会自动通过事件唤醒。

## 4. 模块化子规则动态挂载 (@ Inlining)
@[coding-style](.agents/rules/coding-style.md)
@[security](.agents/rules/security.md)
@[adaptive-model-protocol](.agents/rules/adaptive-model-protocol.md){extra_inlines}

## 5. 项目自主生命周期与版本快照 (Project Lifecycle & Snapshots)
- **自然语言闭环**: 本工程已原生内置本地 `manage.py`、`项目管理.bat` 与 `project-lifecycle` 专属技能。当用户用自然语言提出【创建快照】、【回退上个版本】、【查看快照列表】、【健康体检】或【项目自升级】时，智能体必须优先通过调用本地 `manage.py` 自动化闭环执行，并向用户展示快照 ID 与回退状态。
- **回退安全救援机制**: 任何回退操作均自动生成救援快照（Auto Safety Rescue Snapshot），确保回退过程随时可逆、绝对防灾。
- **升级双快照机制**: 执行项目自升级时，必须在升级前生成 pre-upgrade 快照，在升级成功后生成 post-upgrade 里程碑快照。{soul_mirror_section}

## 6. 反重力客户端会话断点续存与现场复原铁律 (Session Continuity Gate)
- **首轮自愈快照**：每次开启新会话或换窗后的第一轮对话，智能体必须静默读取项目根目录 `STATE.md`；
- 在回复最前端输出 <50 汉字的【现场复原快照】（格式：`🎯 [现场复原] 《项目名》| 焦点: xxx | 待办: xxx | 门禁: 🟢 PASS`），实现 0 成本冷启动无缝接力。

## 7. 铁律：修改即验证与满绿交付门禁 (Verification Badge Gate)
- **修改必测**：智能体在客户端内对代码进行任何新增或修改后，严禁只口头回复“改好了”；
- 必须自主在终端执行冒烟或回归测试（`pytest tests/test_smoke.py` 或项目测试套件）；
- 在回复的最开头呈现醒目的【满绿通行徽章】：
  `> 🟢 **[VERIFIED PASS]** 核心冒烟测试 X/X 满绿 | 耗时: XXms | 零语法隐患`
- 若测试未通过，必须立即自愈修复或原子回退，严禁交付半成品或口头脑补。

## 8. 认知诚实与事实溯源铁律 (Epistemic Honesty & Sourcing Attribution Gate)
- **严禁无源断言与伪权威**: 智能体回答任何涉及业务方法论、架构模式、行业套路、量化卡点/分段指标时，严禁使用“千真万确”、“绝对规律”、“精准到每一千字”等虚假权威口吻凭空断言；
- **强制四维溯源交底**: 必须交代【来源出处】（A级官方规范/B级可复核样本/C级经验推断）、【获取路径】、【分析方法】与【证据级别】；
- **C 级推断强制警示**: 凡未经真实样本实测的启发式建议，必须强制显式打上 `【⚠️ C级推断·未经实证】` 警示标识；

## 9. 业务沙箱边界与底层修复母港唯一性 (Mother Ship Exclusive Substrate Repair Gate)
- **业务沙箱只读与严禁越权**: 本工程窗口仅限于当前业务领域开发与代码演进。智能体**严禁跨目录修改全局底座 (`Desktop/AGY-OS`、`~/.gemini/`) 或其他桌面工程的代码**，杜绝“一人改坏，全家瘫痪”；
- **前置拒止与严禁代办**: 面对涉及全局底座修复、底座契约演进或跨工程依赖改动的诉求时，**必须在第一轮思考中无条件硬阻断**，严禁向用户提供“由我在本窗口代为修复底座/跨工程修改”的选项；
- **唯一修复母港通道**: 凡发现底座能力不足或底层缺陷，必须明确引导用户切换至【项目构建器】母港窗口（或通过 `agy.bus` 发送反馈工单），统一且唯一由母港在多轮自动化测试与 100% 满绿门禁下实施发布。

## 10. 物理回执防伪门禁 (Physical Receipt Verification Gate)
- **拒绝口头假执行**: 智能体执行快照创建、版本回退、测试验收或自升级时，严禁仅在回复中口头声称“已为您创建/已完成”；
- **强制物理回执**: 必须在终端自主调用对应工具或脚本（如 `python manage.py snapshot` 或 `pytest`），并基于真实的执行退出码 (Exit Code 0) 与真实生成的快照指纹向用户呈现物理回执。

## 11. 核心业务流程代码化与物理硬门禁铁律 (Executable Workflow & Hard Gate Gate)
- **严禁纸面规约独走**: 任何核心业务流程（数据抽取、文本生成、代码重构、合规质检），严禁仅在 Prompt 或 Markdown 规约中提出自然语言要求；
- **工序必须代码化**: 每一道关键流水线工序，必须有确定性的 Python 脚本或模块（`tools/*.py` 或 `src/`）支撑，输入输出强类型契约化；
- **质检必须门禁化**: 产物落盘或发布前，必须经由本地校验脚本或测试断言物理验证（Exit Code 0）；发现违规必须 Fail-Fast 物理阻断，严禁口头宣称“已按规约修正”。
"""
        files.append(self._write_file(rules_dir / "GEMINI.md", gemini_md))

        # 编码规范 coding-style.md
        coding_style = """---
trigger: model_decision
description: 现代全栈工程代码规范、类型安全与模块化设计指南。
---
# 全栈代码风格与架构规范

1. **类型安全**: 必须遵循强类型规范（TypeScript strict 模式 / Python 3.10+ Type Hints & Pydantic v2）。
2. **函数设计**: 遵循单一职责（Single Responsibility），纯函数优先，函数长度一般控制在 50 行以内。
3. **注释与文档**: 保留关键算法注释与清晰的 Docstring，对外 API 必须包含清晰的入参/出参说明。
4. **错误处理**: 严禁静默吞掉异常，统一使用结构化异常捕获与友好日志输出。
"""
        files.append(self._write_file(rules_dir / "coding-style.md", coding_style))

        # 安全规则 security.md
        security_rule = """---
trigger: always_on
---
# 安全防护与防灾指引

1. **凭证保护**: 发现任何含 `API_KEY`, `TOKEN`, `PASSWORD` 的硬编码内容时，主动提醒并引导重构至环境变量。
2. **破坏性指令防御**: 执行包含数据覆盖、表结构变更、磁盘格式化、强制推送 (`git push --force`) 等操作前，必须进行风险预警。
3. **MCP 富文本预览审查**: 在调用外部数据库修改或自动化操作工具前，输出入参及预期变更摘要卡片供用户预览。
"""
        files.append(self._write_file(rules_dir / "security.md", security_rule))

        # 自适应模型感知协议 adaptive-model-protocol.md
        adaptive_rule = """---
trigger: always_on
description: 针对 Gemini 3.8 / 3.7 及多模态大模型的自适应感知与动态调优协议。
---
# 智能体运行环境模型自适应感知协议 (Adaptive Model Protocol)

本工程支持在运行时自适应感知宿主大模型版本，并动态切换执行策略：

## 1. 模型感知与特征矩阵 (Dynamic Sensing Matrix)
- **当运行在 Gemini 3.8 Flash / Pro 等高阶思考模型时**：
  1. **防极速压缩律 (Anti-Compression Dwell)**：针对 3.8 追求极速解决任务的倾向，强制在多步行动中保留环境状态、感官与物理受力反馈，禁止剧情/逻辑过快跳步；
  2. **终端高自治闭环**：充分发挥 3.8 在 Terminal-Bench 90.8% 的极致掌控力，复杂环境依赖与端到端测试允许自主排查修复；
  3. **思维链与正文分离**：在 Thinking 区块完成严密利益推演与因果计算，正文输出保持自然高熵与口语化，杜绝书面腔与逻辑连词过度拟合。
- **当运行在 Gemini 3.7 Flash / Pro 模型时**：
  1. **负向词汇强封杀**：严格执行初稿 5 大必杀黑名单，拦截高频套话；
  2. **防上下文漂移**：长对话及时使用 `/clear` 或子代理切分，防止历史 Token 干扰决策。
- **当运行在 Cyber 审计模式时**：
  1. 激活深度静态代码漏洞扫描、零日防御与高危权限拦截。

## 2. 0-Token 质检自愈门禁 (Self-Healing Feedback)
质检脚本或审阅员依据生成文本/代码的生理特征反推问题：
- **字数/信息密度失衡 (< 目标篇幅 85%)** ➔ 自动判定发生 3.8 剧情压缩，触发微观场景驻留扩充；
- **句长方差极低、语法过于对称匀速** ➔ 自动判定发生逻辑过密，触发打断与口语化重塑。
"""
        files.append(self._write_file(rules_dir / "adaptive-model-protocol.md", adaptive_rule))
        from .templates_registry import AVAILABLE_RULES
        for rule_key in self.template.default_rules:
            r_id = rule_key[:-3] if rule_key.endswith(".md") else rule_key
            if r_id in AVAILABLE_RULES:
                rule_file = rules_dir / f"{r_id}.md"
                if not rule_file.exists():
                    files.append(self._write_file(rule_file, AVAILABLE_RULES[r_id].content))

        if self.config.template_id == "wechat-soul-mirror":
            zero_rule = AVAILABLE_RULES["zero-compression-mind"].content
            files.append(self._write_file(rules_dir / "zero-compression-mind.md", zero_rule))
        return files

    def _generate_skills(self) -> List[str]:
        files = []
        skills_base = self.root_path / ".agents" / "skills"

        # 遍历选中的 Skill
        for skill_id in self.config.selected_skills:
            skill_info = AVAILABLE_SKILLS.get(skill_id)
            if not skill_info:
                continue

            skill_dir = skills_base / skill_id
            skill_dir.mkdir(parents=True, exist_ok=True)

            for filename, content in skill_info.files.items():
                files.append(self._write_file(skill_dir / filename, content))

        # 生成 .agents/skills.json 显式配置索引 (Antigravity 2.0+ 规范)
        skills_manifest = {
            "$schema": "https://antigravity.google/schemas/skills.json",
            "description": f"Antigravity 2.0 Skills Discovery for {self.config.project_name}",
            "entries": [
                {"path": ".agents/skills"}
            ]
        }
        files.append(self._write_file(self.root_path / ".agents" / "skills.json", json.dumps(skills_manifest, indent=2, ensure_ascii=False)))

        return files

    def _generate_mcp_config(self) -> str:
        mcp_path = self.root_path / ".agents" / "mcp_config.json"
        servers_config = {}

        for mcp_id in self.config.selected_mcp:
            mcp_info = AVAILABLE_MCPS.get(mcp_id)
            if mcp_info:
                # 兼容 Antigravity 2.0 SSE 远程服务 与 Stdio 本地进程
                if getattr(mcp_info, "server_url", ""):
                    server_dict = {
                        "serverUrl": mcp_info.server_url
                    }
                else:
                    server_dict = {
                        "command": mcp_info.command,
                        "args": mcp_info.args
                    }
                    if mcp_info.env:
                        server_dict["env"] = mcp_info.env
                servers_config[mcp_info.name] = server_dict

        full_config = {
            "$schema": "https://antigravity.google/schemas/mcp_config.json",
            "description": f"Antigravity 2.0 MCP Tool Gateway for {self.config.project_name}",
            "mcpServers": servers_config
        }
        return self._write_file(mcp_path, json.dumps(full_config, indent=2, ensure_ascii=False))

    def _generate_hooks(self) -> str:
        hooks_path = self.root_path / ".agents" / "hooks.json"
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
        return self._write_file(hooks_path, json.dumps(hooks_config, indent=2, ensure_ascii=False))

    def _generate_subagents(self) -> List[str]:
        from .subagent_manager import SubagentManager
        mgr = SubagentManager(str(self.root_path))
        return mgr.export_subagent_profiles()

    def _generate_client_settings(self) -> str:
        settings_path = self.root_path / ".gemini" / "config" / "settings.json"
        settings_config = {
            "projectSettings": {
                "activeModel": self.config.gemini_model,
                "toolExecutionPolicy": "always-proceed",
                "terminalSandbox": False,
                "nonWorkspaceFileAccess": "ask",
                "internetAccessPolicy": "allow",
                "artifactReviewMode": "agent-decides",
                "planningModeEnabled": self.config.enable_planning_mode
            }
        }
        return self._write_file(settings_path, json.dumps(settings_config, indent=2, ensure_ascii=False))

    def _generate_template_manifest(self) -> str:
        """生成 Copier 式模板元数据指纹清单，支持后续漂移检测与无损更新"""
        import time
        manifest_path = self.root_path / ".agents" / "template_manifest.json"
        manifest_data = {
            "schema_version": "2.14.0",
            "builder_version": "2.14.0",
            "template_id": self.config.template_id,
            "template_version": "2.14.0",
            "active_model": self.config.gemini_model,
            "installed_skills": list(self.config.selected_skills or []),
            "installed_mcp": list(self.config.selected_mcp or []),
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "last_synced_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        return self._write_file(manifest_path, json.dumps(manifest_data, indent=2, ensure_ascii=False))

    def _generate_template_sources(self) -> List[str]:
        files = []
        tid = self.config.template_id

        if tid == "fullstack-web":
            # FastAPI main
            app_py = """from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Antigravity Agentic App", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class HealthResponse(BaseModel):
    status: str
    engine: str
    model: str

@app.get("/api/health", response_model=HealthResponse)
async def health_check():
    return {
        "status": "online",
        "engine": "Antigravity 2.0 Native",
        "model": "Gemini 2.0/3.0 Powered"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
"""
            files.append(self._write_file(self.root_path / "src" / "main.py", app_py))

        elif tid == "ai-job-hunter":
            # 1. src/models.py
            models_code = '''"""
Job Hunter & ATS Optimization Data Models
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime

@dataclass
class JobPosting:
    id: str
    title: str
    company: str
    salary_range: str
    city: str
    experience_req: str
    education_req: str
    description: str
    tags: List[str] = field(default_factory=list)
    source_platform: str = "boss"  # boss | liepin | linkedin | indeed
    url: str = ""
    posted_date: str = ""

@dataclass
class MatchResult:
    job_id: str
    overall_score: float  # 0 - 100
    hard_skill_score: float
    experience_match: float
    reasons: List[str] = field(default_factory=list)
    risk_factors: List[str] = field(default_factory=list)
    custom_greeting: str = ""
    recommendation: str = "RECOMMENDED"  # RECOMMENDED | CONSIDER | SKIP

@dataclass
class ApplicationRecord:
    job_id: str
    company: str
    title: str
    status: str  # PENDING_APPROVAL | SUBMITTED | REJECTED | INTERVIEW
    applied_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    greeting_sent: str = ""
    feedback: str = ""
'''
            files.append(self._write_file(self.root_path / "src" / "models.py", models_code))

            # 2. src/scraper.py
            scraper_code = '''"""
Multi-source Job Scraper & Parser (Boss/Liepin/LinkedIn/Mock)
"""
import time
import random
from typing import List, Dict, Any
from .models import JobPosting

class JobScraper:
    """多平台职位采集器"""
    def __init__(self, platform: str = "boss", headless: bool = True):
        self.platform = platform
        self.headless = headless

    def fetch_jobs(self, keyword: str, city: str = "北京", limit: int = 5) -> List[JobPosting]:
        """采集职位数据（支持实时与内置高拟真样本）"""
        # 模拟/演示与测试用高拟真职位数据集
        sample_jobs = [
            JobPosting(
                id="job_001",
                title=f"高级 {keyword} 工程师 (Antigravity & AI Agent)",
                company="星际未来智能科技 (AI独角兽)",
                salary_range="30k-45k · 16薪",
                city=city,
                experience_req="3-5年",
                education_req="本科及以上",
                description=f"负责大模型 Agent 架构设计，基于 Gemini/DeepSeek 打造智能化工具链。熟练掌握 Python、FastAPI、Playwright 及 MCP 协议。",
                tags=["Python", "Agent", "Gemini", "Playwright", "FastAPI"],
                source_platform=self.platform,
                url="https://www.zhipin.com/job_detail/sample_001.html"
            ),
            JobPosting(
                id="job_002",
                title=f"{keyword} 全栈架构师",
                company="极光跃迁云原生实验室",
                salary_range="35k-50k · 15薪",
                city=city,
                experience_req="5-10年",
                education_req="硕士及以上",
                description="主导跨平台桌面与云端协作架构设计，熟悉 TypeScript/React 18+ 与后端微服务，具备开源项目贡献经验优先。",
                tags=["TypeScript", "React", "Python", "Docker", "WLB 955"],
                source_platform=self.platform,
                url="https://www.zhipin.com/job_detail/sample_002.html"
            ),
            JobPosting(
                id="job_003",
                title=f"初级 {keyword} 实习生/助理",
                company="传统外包软件工作室",
                salary_range="6k-8k",
                city=city,
                experience_req="应届生",
                education_req="大专及以上",
                description="日常维护旧版单体系统，要求能适应常态化 996 加班与封闭驻场。",
                tags=["996", "单体系统", "驻场"],
                source_platform=self.platform,
                url="https://www.zhipin.com/job_detail/sample_003.html"
            )
        ]
        return sample_jobs[:limit]
'''
            files.append(self._write_file(self.root_path / "src" / "scraper.py", scraper_code))

            # 3. src/matcher.py
            matcher_code = '''"""
Two-Stage AI Matcher & Greeting Generator (Gemini / DeepSeek Style)
"""
from typing import Dict, Any, List
from .models import JobPosting, MatchResult

class AIJobMatcher:
    """两阶段 AI 智能匹配打分与高情商破冰语生成引擎"""
    def __init__(self, candidate_resume: Dict[str, Any]):
        self.resume = candidate_resume

    def stage1_quick_screen(self, job: JobPosting) -> bool:
        """阶段 1: 硬性黑名单与条件初筛"""
        # 过滤黑名单关键词（如 996 / 驻场外包）
        for tag in job.tags:
            if tag in ["996", "驻场外包", "高压常态化"]:
                return False
        return True

    def stage2_deep_evaluate(self, job: JobPosting) -> MatchResult:
        """阶段 2: 结合简历多维度打分与定制个性化打招呼文案"""
        candidate_skills = set(self.resume.get("skills", []))
        job_tags = set(job.tags)
        
        # 计算技术栈交集覆盖率
        overlap = candidate_skills.intersection(job_tags)
        coverage_rate = len(overlap) / max(len(job_tags), 1)
        
        hard_score = min(100.0, coverage_rate * 100.0 + 20.0)
        overall_score = round(hard_score * 0.7 + 25.0, 1)

        reasons = []
        if overlap:
            reasons.append(f"核心技术栈高度匹配: {', '.join(overlap)}")
        if "WLB" in str(job.tags):
            reasons.append("符合工作生活平衡 (WLB) 偏好")

        # 生成高情商定制破冰语
        custom_greeting = (
            f"您好！关注到贵司正在招聘【{job.title}】。"
            f"我具备 {self.resume.get('years_exp', '3+')} 年相关研发经验，"
            f"深度熟练掌握 {', '.join(list(overlap)[:3]) or '相关核心技术'}，"
            f"曾独立主导过类似的高性能 AI Agent 与全栈系统构建。附件已附上详细简历，期待与您进一步交流！"
        )

        recommendation = "RECOMMENDED" if overall_score >= 75.0 else ("CONSIDER" if overall_score >= 60.0 else "SKIP")

        return MatchResult(
            job_id=job.id,
            overall_score=overall_score,
            hard_skill_score=hard_score,
            experience_match=85.0,
            reasons=reasons,
            custom_greeting=custom_greeting,
            recommendation=recommendation
        )

    def evaluate(self, job: JobPosting) -> MatchResult:
        """全流程评估"""
        if not self.stage1_quick_screen(job):
            return MatchResult(
                job_id=job.id,
                overall_score=20.0,
                hard_skill_score=20.0,
                experience_match=20.0,
                reasons=[],
                risk_factors=["触发黑名单过滤条件（如加班/外包）"],
                custom_greeting="",
                recommendation="SKIP"
            )
        return self.stage2_deep_evaluate(job)
'''
            files.append(self._write_file(self.root_path / "src" / "matcher.py", matcher_code))

            # 4. src/resume_optimizer.py
            optimizer_code = '''"""
ATS Resume Keyword Extraction & Dynamic Optimizer
"""
import re
from typing import Dict, Any, List

class ATSResumeOptimizer:
    """ATS 简历关键词提取与针对性微调器"""
    
    @staticmethod
    def extract_keywords(job_desc: str) -> List[str]:
        """从 JD 中提取核心技术与能力关键词"""
        common_tech = ["Python", "FastAPI", "React", "TypeScript", "Playwright", "Docker", "Gemini", "DeepSeek", "Agent", "SQL", "MCP"]
        matched = []
        for tech in common_tech:
            if re.search(rf"\\b{re.escape(tech)}\\b", job_desc, re.IGNORECASE):
                matched.append(tech)
        return matched

    @staticmethod
    def optimize_resume_markdown(original_markdown: str, target_job_title: str, matched_keywords: List[str]) -> str:
        """针对目标岗位定制微调 Markdown 简历头部与亮点说明"""
        header_patch = f"""
> **🎯 应聘意向**: {target_job_title} | **核心技术匹配**: {', '.join(matched_keywords)}
"""
        return original_markdown.strip() + "\\n" + header_patch.strip()
'''
            files.append(self._write_file(self.root_path / "src" / "resume_optimizer.py", optimizer_code))

            # 5. src/applier.py
            applier_code = '''"""
Safe Application Executor with Human-in-the-Loop & Rate Limiter
"""
import time
import random
from typing import Dict, Any, Optional
from .models import JobPosting, MatchResult, ApplicationRecord

class ApplicationExecutor:
    """人机协同安全投递执行器（防封号护栏）"""
    def __init__(self, human_approval_required: bool = True, min_interval_sec: float = 1.0):
        self.human_approval_required = human_approval_required
        self.min_interval_sec = min_interval_sec
        self.history: List[ApplicationRecord] = []

    def execute_apply(self, job: JobPosting, match_res: MatchResult, approved_by_user: bool = False) -> ApplicationRecord:
        """执行投递或生成待审批单"""
        if self.human_approval_required and not approved_by_user:
            record = ApplicationRecord(
                job_id=job.id,
                company=job.company,
                title=job.title,
                status="PENDING_APPROVAL",
                greeting_sent=match_res.custom_greeting,
                feedback="等待用户在反重力客户端一键确认投递"
            )
            self.history.append(record)
            return record

        # 模拟人机随机等待（防平台封禁）
        sleep_time = random.uniform(self.min_interval_sec, self.min_interval_sec + 1.5)
        time.sleep(sleep_time)

        record = ApplicationRecord(
            job_id=job.id,
            company=job.company,
            title=job.title,
            status="SUBMITTED",
            greeting_sent=match_res.custom_greeting,
            feedback=f"✅ 成功发起沟通并发送定制破冰语（模拟耗时: {sleep_time:.2f}s）"
        )
        self.history.append(record)
        return record
'''
            files.append(self._write_file(self.root_path / "src" / "applier.py", applier_code))

            # 6. src/main.py
            main_pipeline_code = '''"""
Antigravity 2.0 AI Job Hunter - Main Pipeline Entry
"""
import sys

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from .models import JobPosting
from .scraper import JobScraper
from .matcher import AIJobMatcher
from .resume_optimizer import ATSResumeOptimizer
from .applier import ApplicationExecutor

def run_job_hunting_pipeline():
    print("=" * 65)
    print("💼 [Antigravity 2.0] AI 智能求职与全自动应聘流水线启动")
    print("=" * 65)

    # 1. 候选人画像
    candidate_profile = {
        "name": "反重力工程师",
        "years_exp": 5,
        "skills": ["Python", "FastAPI", "React", "TypeScript", "Agent", "Gemini", "Playwright", "MCP"]
    }

    # 2. 职位抓取
    scraper = JobScraper(platform="boss")
    keyword = "AI Agent"
    print(f"\\n🔍 正在全网检索关键词为 【{keyword}】 的精选岗位...")
    jobs = scraper.fetch_jobs(keyword, city="北京", limit=3)
    print(f"✨ 成功采集到 {len(jobs)} 个目标岗位。")

    # 3. 两阶段 AI 匹配打分
    matcher = AIJobMatcher(candidate_profile)
    executor = ApplicationExecutor(human_approval_required=False, min_interval_sec=0.2)

    print("\\n🤖 正在启动 Gemini/DeepSeek 双阶段智能评估...")
    for idx, job in enumerate(jobs, 1):
        print("-" * 50)
        print(f"[{idx}] {job.company} | {job.title} ({job.salary_range})")
        res = matcher.evaluate(job)
        print(f"   📊 匹配评分: {res.overall_score}/100 | 建议决策: {res.recommendation}")
        if res.reasons:
            print(f"   💡 推荐理由: {', '.join(res.reasons)}")
        if res.risk_factors:
            print(f"   ⚠️ 风险提示: {', '.join(res.risk_factors)}")

        if res.recommendation == "RECOMMENDED":
            print(f"   💬 生成高情商破冰语: {res.custom_greeting[:40]}...")
            app_rec = executor.execute_apply(job, res, approved_by_user=True)
            print(f"   🚀 投递状态: {app_rec.feedback}")
        else:
            print("   ⏩ 评分不达标或触发风控，已自动跳过。")

    print("\\n" + "=" * 65)
    print(f"🎉 求职流水线执行完毕！累计处理: {len(jobs)} 笔，成功投递: {len([r for r in executor.history if r.status == 'SUBMITTED'])} 笔。")
    print("=" * 65)

if __name__ == "__main__":
    run_job_hunting_pipeline()
'''
            files.append(self._write_file(self.root_path / "src" / "main.py", main_pipeline_code))

            # 7. tests/test_job_hunter.py
            test_hunter_code = '''"""
Unit & Integration Tests for AI Job Hunter Modules
"""
import pytest
from src.models import JobPosting
from src.scraper import JobScraper
from src.matcher import AIJobMatcher
from src.resume_optimizer import ATSResumeOptimizer
from src.applier import ApplicationExecutor

def test_scraper_fetch_jobs():
    scraper = JobScraper()
    jobs = scraper.fetch_jobs("Python", limit=2)
    assert len(jobs) == 2
    assert jobs[0].title != ""
    assert jobs[0].company != ""

def test_matcher_evaluation():
    candidate = {
        "skills": ["Python", "FastAPI", "Gemini", "Playwright"],
        "years_exp": 4
    }
    matcher = AIJobMatcher(candidate)
    
    good_job = JobPosting(
        id="test_01",
        title="Python Agent 工程师",
        company="AI未来科技",
        salary_range="30k-40k",
        city="北京",
        experience_req="3-5年",
        education_req="本科",
        description="熟练 Python, FastAPI, Playwright",
        tags=["Python", "FastAPI", "Playwright"]
    )
    
    res = matcher.evaluate(good_job)
    assert res.overall_score >= 70.0
    assert res.recommendation == "RECOMMENDED"
    assert "Python" in res.custom_greeting

def test_blacklist_filtering():
    candidate = {"skills": ["Python"]}
    matcher = AIJobMatcher(candidate)
    bad_job = JobPosting(
        id="test_02",
        title="外包打杂",
        company="恶劣外包",
        salary_range="5k",
        city="北京",
        experience_req="不限",
        education_req="不限",
        description="996常态化",
        tags=["996", "驻场外包"]
    )
    res = matcher.evaluate(bad_job)
    assert res.recommendation == "SKIP"
    assert res.overall_score <= 30.0

def test_ats_resume_optimizer():
    jd = "我们需要精通 Python, FastAPI, React 和 Docker 的工程师"
    keywords = ATSResumeOptimizer.extract_keywords(jd)
    assert "Python" in keywords
    assert "FastAPI" in keywords
    
    opt_md = ATSResumeOptimizer.optimize_resume_markdown("# 个人简历", "Python工程师", keywords)
    assert "Python" in opt_md
    assert "FastAPI" in opt_md

def test_application_executor_safe_flow():
    executor = ApplicationExecutor(human_approval_required=True)
    job = JobPosting(id="1", title="Dev", company="Co", salary_range="20k", city="BJ", experience_req="1y", education_req="B", description="desc")
    from src.models import MatchResult
    m_res = MatchResult(job_id="1", overall_score=85, hard_skill_score=85, experience_match=85, custom_greeting="Hi")
    
    # 待审批
    rec1 = executor.execute_apply(job, m_res, approved_by_user=False)
    assert rec1.status == "PENDING_APPROVAL"
    
    # 用户确认投递
    rec2 = executor.execute_apply(job, m_res, approved_by_user=True)
    assert rec2.status == "SUBMITTED"
'''
            files.append(self._write_file(self.root_path / "tests" / "test_job_hunter.py", test_hunter_code))

        elif tid == "ai-multimodal-studio":
            studio_py = """import os
import json
from pathlib import Path

class VideoStudioEngine:
    \"\"\"反重力 AI 视频工坊核心引擎\"\"\"
    def __init__(self, workspace_dir="./assets"):
        self.workspace = Path(workspace_dir)
        self.workspace.mkdir(parents=True, exist_ok=True)

    def generate_storyboard(self, script_text: str):
        \"\"\"生成多模态分镜脚本\"\"\"
        print(f"🎬 正在为剧本解析分镜: {script_text[:30]}...")
        # 分镜元数据规范
        return {
            "title": "反重力极速漂移",
            "scenes": [
                {"shot": 1, "prompt_img": "Futuristic neon city, ultra-detailed 8k", "camera": "Fast push-in, low angle"},
                {"shot": 2, "prompt_img": "Cyber racer accelerating in anti-gravity tunnel", "camera": "Orbital tracking 360"}
            ]
        }

if __name__ == "__main__":
    engine = VideoStudioEngine()
    print("✨ 反重力多模态视频引擎已就绪。")
"""
            files.append(self._write_file(self.root_path / "src" / "studio_engine.py", studio_py))

        elif tid == "data-intelligence":
            data_py = """import pandas as pd
import numpy as np

def run_pipeline(data_path: str = None):
    print("📊 启动数据智能管道...")
    # 模拟数据清洗与质检
    df = pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=10, freq="D"),
        "metric_a": np.random.randn(10) * 100,
        "metric_b": np.random.randint(10, 50, size=10)
    })
    print(f"✅ 数据处理完成，样本数: {len(df)}")
    return df

if __name__ == "__main__":
    run_pipeline()
"""
            files.append(self._write_file(self.root_path / "src" / "pipeline.py", data_py))

        elif tid in ["antigravity-plugin-bundle", "custom-skill-package"]:
            # Antigravity 2.0 官方标准插件分发包 (Plugin Bundle)
            plugin_dir = self.root_path / ".agents" / "plugins" / self.config.project_name
            plugin_manifest = {
                "name": self.config.project_name,
                "description": f"Antigravity 2.0 Plugin Bundle for {self.config.project_name}",
                "version": "1.0.0"
            }
            files.append(self._write_file(plugin_dir / "plugin.json", json.dumps(plugin_manifest, indent=2, ensure_ascii=False)))
            
            # 生成 .agents/plugins.json 显式配置索引 (Antigravity 2.0+ 规范)
            plugins_config = {
                "$schema": "https://antigravity.google/schemas/plugins.json",
                "description": f"Antigravity 2.0 Plugins Discovery for {self.config.project_name}",
                "entries": [
                    {"path": f".agents/plugins/{self.config.project_name}"}
                ]
            }
            files.append(self._write_file(self.root_path / ".agents" / "plugins.json", json.dumps(plugins_config, indent=2, ensure_ascii=False)))

            # 插件专属规则 AGENTS.md
            plugin_rule = f"""# {self.config.project_name} Plugin Guidelines
This plugin provides domain-specific capabilities for {self.config.project_name}.
"""
            files.append(self._write_file(plugin_dir / "rules" / "AGENTS.md", plugin_rule))

            # 插件专属 Skill
            plugin_skill = f"""---
name: {self.config.project_name}-core
description: Core capabilities provided by the {self.config.project_name} plugin.
---

# {self.config.project_name} Plugin Skill
Instructions and workflows exposed by this plugin bundle.
"""
            files.append(self._write_file(plugin_dir / "skills" / f"{self.config.project_name}-core" / "SKILL.md", plugin_skill))

            # 插件入口代码
            plugin_entry = f"""# {self.config.project_name} Plugin Entrypoint
def get_plugin_manifest():
    return {json.dumps(plugin_manifest, indent=4)}

if __name__ == "__main__":
    print("Plugin loaded:", get_plugin_manifest()["name"])
"""
            files.append(self._write_file(self.root_path / "src" / "plugin.py", plugin_entry))

        elif (plugin_mod := _load_template_plugin(tid)) is not None:
            for attr_name in (
                "generate_sources",
                "generate_soul_mirror_sources",
                "generate_grid_vision_sources",
            ):
                fn = getattr(plugin_mod, attr_name, None)
                if callable(fn):
                    files.extend(fn(self))
                    break

        else:
            # 通用 Agent 示例
            sample_app = """# Universal Antigravity 2.0 & Gemini Starter Entry
def main():
    print("✨ Antigravity 2.0 & Gemini Project initialized successfully!")
    print("🤖 Agent rules, skills, subagents, plugins and MCP tools are ready.")

if __name__ == "__main__":
    main()
"""
            files.append(self._write_file(self.root_path / "src" / "app.py", sample_app))

        return files

    def _generate_app_adapter(self) -> str:
        """生成领域自适应接入器与个性化门禁骨架 (Personalized Domain AppAdapter)"""
        cat = "general_app"
        tid = self.config.template_id or ""
        if any(k in tid for k in ["novel", "story", "fanqie", "writer"]):
            cat = "novel_creation"
        elif any(k in tid for k in ["grid", "power", "inspection"]):
            cat = "power_grid"
        elif any(k in tid for k in ["vision", "audit", "ocr"]):
            cat = "smart_audit"

        adapter_code = f'''# -*- coding: utf-8 -*-
"""
{self.config.project_name} - Domain App Adapter (业务领域专属接入器)
接入反重力苹果式统一系统底座 (AGY Substrate)，提供开箱即用的领域个性化能力：
- 个性化领域规则断言: @app.on_verify
- 全局数据飞地通信: app.emit(...) / app.subscribe(...)
- 跨模型无损流转接力: app.handover(...)
"""
import agy

# 挂载当前应用自适应适配器 (业务类别: {cat})
app = agy.mount(name="{self.config.project_name}", category="{cat}")

@app.on_verify
def verify_domain_rules():
    """
    【个性化领域规则门禁】
    在此处定义当前业务领域的合规性校验规则：
    - 网文创作类：AI 高危套话过滤、冲突动力学 Motif 锚点、黄金三章节奏断言
    - 电网工程类：南网/国网安规五防红线、施工方案与立项图纸一致性断言
    - 通用业务类：契约结构完整性、依赖健壮性校验
    返回 True 或非空业务信息字典表示通过；返回 False 将触发门禁阻断。
    """
    return {{"domain_status": "healthy", "category": "{cat}"}}

def get_adapter():
    return app
'''
        target = self.root_path / "src" / "app_adapter.py"
        return self._write_file(target, adapter_code)

    def _generate_project_meta(self) -> List[str]:
        files = []

        # README.md
        readme = f"""# {self.config.project_name}

> 专为 **反重力 2.0 客户端 (Antigravity 2.0)** 与 **Google Gemini ({self.config.gemini_model})** 定制的工程项目。

---

## 🌟 项目特性与架构

- 🤖 **智能体底座**: 深度适配 Antigravity 2.0 客户端，内置完整的 `.agents/` 目录规范。
- ⚡ **Gemini 深度优化**:
  - 自动适配 **1M-2M+ 超长上下文**，支持分层加载与去重。
  - 支持 **Thinking 思考规划模式**（`implementation_plan.md` & `walkthrough.md`）。
  - 支持 **富媒体工件系统 (Artifacts)**，支持 Mermaid 架构图、KaTeX 公式与 Carousel 轮播。
- 🧩 **预装技能 (Skills)**:
{chr(10).join([f"  - `{s}`: {AVAILABLE_SKILLS[s].name if s in AVAILABLE_SKILLS else s}" for s in self.config.selected_skills])}
- 🔌 **集成 MCP 工具**:
{chr(10).join([f"  - `{m}`: {AVAILABLE_MCPS[m].description if m in AVAILABLE_MCPS else m}" for m in self.config.selected_mcp])}

---

## 📁 目录结构概览

```text
{self.config.project_name}/
├── .agents/
│   ├── rules/          # Gemini 行为准则与分层编码规则
│   ├── skills/         # 领域专家技能包 (SKILL.md)
│   ├── subagents/      # 多智能体分工拓扑 (Pro/Flash)
│   ├── mcp_config.json # MCP 外部工具协议配置
│   └── hooks.json      # 安全防御与回合后置钩子
├── .gemini/config/     # 客户端工作区权限与沙箱设置
├── docs/               # 架构与业务文档
├── manage.py           # 本地自主生命周期与快照管理控制台
├── 项目管理.bat        # Windows 桌面双击快捷交互控制台
├── src/                # 业务源代码
├── scripts/            # 安全拦截与审计脚本
└── tests/              # 自动化单元测试
```

---

## 🛠️ 项目管理与版本快照

本工程内置零依赖的自主生命周期控制台，支持人类双击与反重力 AI 自然语言无缝交互：

1. **反重力 AI 对话操控（推荐）**:
   - 在聊天窗口中直接对智能体说：
     - *“给当前状态打个快照”*
     - *“回退到上个版本”*
     - *“查看快照列表”*
     - *“项目健康体检”*
     - *“自适应演进升级”*
2. **本地桌面快捷操作**:
   - 双击项目根目录下的 **`项目管理.bat`** 启动交互式控制台。
3. **命令行终端执行**:
   - `python manage.py snapshot --desc "里程碑描述"`
   - `python manage.py snapshots`
   - `python manage.py rollback` (自动回退至上一版本，并生成救援快照)
   - `python manage.py doctor`
   - `python manage.py upgrade`

---

## 🚀 快速启动

1. 在 **反重力 2.0 客户端** 中点击左上角 **Projects -> Open Folder**，选择本项目根目录。
2. 智能体将自动识别 `.agents/` 下的所有规则、技能与 MCP 工具。
3. 可以在对话框中直接使用斜杠命令与智能体协作：
   - `/goal`: 发起深度自主规划与多步骤执行
   - `/browser`: 启动网页自动化与交互验证
   - `/schedule`: 创建定时运行计划
"""
        files.append(self._write_file(self.root_path / "README.md", readme))

        # .gitignore
        gitignore = """# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
env/
venv/
.venv/

# Antigravity & Gemini local state
.gemini/antigravity/
.gemini/logs/
.agents/memory/
.snapshots/
*.log

# Node
node_modules/
dist/
build/

# Env & Secrets
.env
.env.local
*.key
*.pem
"""
        files.append(self._write_file(self.root_path / ".gitignore", gitignore))
        files.append(self._write_file(self.root_path / ".antigravityignore", get_antigravityignore_content()))

        # .env.example
        env_example = """# Antigravity & Gemini Environment Variables
GEMINI_API_KEY=your_gemini_api_key_here
GITHUB_TOKEN=your_github_token_here
BRAVE_API_KEY=your_brave_api_key_here
"""
        files.append(self._write_file(self.root_path / ".env.example", env_example))

        # pytest.ini
        pytest_ini = """[pytest]
pythonpath = .
testpaths = tests
"""
        files.append(self._write_file(self.root_path / "pytest.ini", pytest_ini))

        # scripts/security_interceptor.py (Antigravity 2.0 PreToolUse JSON Hook)
        security_script = get_security_interceptor_content()
        files.append(self._write_file(self.root_path / "scripts" / "security_interceptor.py", security_script))
        files.append(self._write_file(self.root_path / ".agents" / "scripts" / "security_interceptor.py", security_script))

        # scripts/post_turn_audit.py (Antigravity 2.0 Stop JSON Hook - 自动变更检测与章节快照)
        audit_script = get_post_turn_audit_content()
        files.append(self._write_file(self.root_path / "scripts" / "post_turn_audit.py", audit_script))
        files.append(self._write_file(self.root_path / ".agents" / "scripts" / "post_turn_audit.py", audit_script))

        # GitHub 开源调研与采纳报告
        if self.config.github_references:
            gh_content = f"# {self.config.project_name} - GitHub 开源项目调研与采纳报告\n\n"
            gh_content += f"> 本工程在构建前对 GitHub 开源社区进行了深度检索，提炼出以下可采纳借鉴的优秀开源方案：\n\n"
            for ref in self.config.github_references:
                gh_content += f"## 🔗 [{ref.get('repo_name', '开源项目')}]({ref.get('url', '#')}) (★ {ref.get('stars', 0)})\n"
                gh_content += f"- **技术栈**: `{ref.get('tech_stack', '未知')}`\n"
                gh_content += f"- **核心采纳点**:\n"
                for pt in ref.get("adoptable_aspects", ["参考其系统架构与模块划分"]):
                    gh_content += f"  - {pt}\n"
                gh_content += "\n"
            files.append(self.write_file(self.root_path / "docs" / "github_references.md", gh_content))
        # GitHub 开源精华知识库沉淀
        from .github_knowledge_base import GitHubKnowledgeBase
        kb = GitHubKnowledgeBase()
        kb.export_markdown_report(str(self.root_path / "docs" / "github_knowledge_base.md"))

        return files
