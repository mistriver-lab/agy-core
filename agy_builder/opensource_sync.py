"""Open-Source Public Repository Exporter & Sync Gate (公版脱敏导出与双轨同步器).

负责从本地开发母港（包含私有垂直业务与运行账本）中，确定性地抽离出干净、
跨平台、可直接推送到 GitHub 的 `agy-core` 公版仓库目录，并在导出后自动执行
硬编码路径扫描、`py_compile` 编译校验与可选的沙箱 `pytest` 门禁。
"""
from __future__ import annotations

import logging
import py_compile
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .fork_scout import detect_hardcoded_user_paths, scan_portability_leaks
from .substrate_paths import default_substrate_root

logger = logging.getLogger(__name__)

_DOC_ABS_LINK_RE = re.compile(
    r"file:///[A-Za-z]:/[Uu]sers/[^/]+/Desktop/%E9%A1%B9%E7%9B%AE%E6%9E%84%E5%BB%BA%E5%99%A8/|file:///[A-Za-z]:/[Uu]sers/[^/]+/Desktop/项目构建器/",
    re.IGNORECASE,
)
_DOC_DESKTOP_RE = re.compile(
    r"[A-Za-z]:(?:[/\\]{1,2})[Uu]sers(?:[/\\]{1,2})[^/\\`\"'\s]+(?:[/\\]{1,2})Desktop"
)

# 本地私有垂直业务模块：绝不进入公版仓库
PRIVATE_VERTICAL_MODULES: frozenset[str] = frozenset(
    {
        "chaebol_transplant_packager.py",
        "korea_de_ai_armor.py",
        "romance_domain_validators.py",
        "shouda_governance_engine.py",
        "grid_vision_template.py",
        "soul_mirror_template.py",
    }
)

PRIVATE_MODULE_STEMS: frozenset[str] = frozenset(Path(m).stem for m in PRIVATE_VERTICAL_MODULES)

PRIVATE_TEMPLATE_IDS: tuple[str, ...] = (
    "grid-vision-auditor",
    "wechat-soul-mirror",
)

PRIVATE_SPEC_FILES: frozenset[str] = frozenset(
    {
        "chaebol_romance_deep_transplant_specification.md",
    }
)

ROOT_PUBLIC_FILES: tuple[str, ...] = (
    "LICENSE",
    "pyproject.toml",
    "pytest.ini",
    ".gitignore",
    ".env.example",
    "CONTRIBUTING.md",
    "requirements.txt",
    "cli.py",
    "manage.py",
)

PUBLIC_WORKFLOW_FILES: tuple[str, ...] = (
    ".github/workflows/ci.yml",
)

PUBLIC_SCRIPT_FILES: tuple[str, ...] = (
    "scripts/post_turn_audit.py",
    "scripts/security_interceptor.py",
    "scripts/install_git_hooks.py",
    "scripts/network_radar.py",
    "scripts/test_watcher_daemon.py",
)

PUBLIC_AGENT_SUBDIRS: tuple[str, ...] = (
    "rules",
    "subagents",
    "scripts",
    "experts",
)

PUBLIC_AGENT_SKILLS: tuple[str, ...] = (
    "project-builder",
    "agy-swarm-dispatch",
)

# 已知与特定宿主机桌面应用或本机 ~/.gemini 运行态耦合的脚本/测试文件名
HOST_COUPLED_TESTS: frozenset[str] = frozenset(
    {
        "run_fleet_sample_tests.py",
        "scan_desktop_fleet.py",
        "test_fleet_rule_hygiene.py",
        "test_fleet_doctor_shared_mcp.py",
        "test_tiered_test_pyramid.py",
        "test_grid_vision_template.py",
        "test_soul_mirror_template.py",
        "test_client_v229_compatibility.py",
        "test_epistemic_sourcing_gate.py",
        "test_fleet_monitor_runtime.py",
        "test_fleet_monitor_sidecar.py",
        "test_hook_overwrite.py",
        "test_plugin_autonomous_management.py",
        "test_substrate_manager.py",
        "test_manage_py_audit_task.py",
        "test_media_qa_subagents.py",
        "test_gemini4_quota_guard.py",
        "test_tiered_test_impact_analyzer.py",
    }
)


def render_public_readme() -> str:
    """生成面向 GitHub 外部开发者的中英双语正式公版 README.md。"""
    return """<div align="center">

# AGY Core

**Runtime Guardrails, 5-Stage Lifecycle Hooks, Atomic Snapshots & Fork-Scout Substrate for Agentic Coding**  
**面向 Agentic Coding 工作流的纯标准库运行时护栏、5 阶段生命周期钩子、原子快照与 Fork 侦察底座**

[![AGY Core CI](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml/badge.svg)](https://github.com/mistriver-lab/agy-core/actions/workflows/ci.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(stdlib%20only)-brightgreen.svg)

[English](#english) · [中文说明](#中文说明)

</div>

---

<a id="english"></a>

## English

### Why AGY Core?

Long-running AI coding sessions often fail in predictable ways: context bloat, silent exception swallowing (`except: pass`), broken concurrent writes, or unverified "pass" claims. **AGY Core** turns soft prompt rules into deterministic, zero-dependency Python runtime guardrails.

### 5-Stage Fail-Open Hook Architecture

```mermaid
flowchart LR
    S["SessionStart<br/>Restore STATE.md & snapshot"] --> PI["PreInvocation<br/>Model tier & budget check"]
    PI --> PT["PreToolUse<br/>Block unsafe cmds & bloat"]
    PT --> PO["PostInvocation<br/>Audit & memory sync"]
    PO --> ST["Stop<br/>Verify & auto-compact"]
```

- **Fail-Open Isolation (`agy_hook_shim.py`)**: Executes from atomic release snapshots (`~/.gemini/antigravity/runtime/releases/`) so dev edits never brick active IDE sessions.
- **Cross-Platform Primitives**: Pure stdlib `file_lock` (Windows + POSIX), `atomic_fs`, unified `SubstratePaths`, and `fast_json`.
- **AST Anti-Hypocrisy Gate (`audit-code`)**: Statically catches silent exception swallowing (`except: pass`) and syntax errors.
- **Snapshot & Instant Rollback (`snapshot_manager.py`)**: Atomic file-level checkpoints before refactors or upgrades.
- **Fork Scout (`fork_scout.py`)**: Inspect community forks via Git diff + AST symbol delta, test in isolated `git worktree` sandboxes, and cherry-pick cleanly.

### Core CLI Toolbox

| Command | Purpose |
| :--- | :--- |
| `python -m agy_builder.gatekeeper audit-code` | AST scan for silent exception swallowing & syntax issues |
| `python -m agy_builder.gatekeeper hook-release` | Test & atomically publish hooks to `runtime/releases/` |
| `python -m agy_builder.gatekeeper fork-inspect main <ref>` | AST symbol diff + hardcoded path check on any fork branch |
| `python -m agy_builder.gatekeeper verify` | Run tiered smoke & impact-analyzed verification |

### Quick Start (30 Seconds, Any Python Project)

You don't need any specific IDE or complex config to try **AGY Core** on an existing project:

```bash
# Option A: Install directly via pip / uv (no clone needed)
pip install git+https://github.com/mistriver-lab/agy-core.git

# Run the onboarding wizard in your project (probes env, creates baseline snapshot, scans hidden issues)
agy-gatekeeper setup --dir .

# Or scan any codebase for silent exception swallowing (`except: pass`)
agy-gatekeeper audit-code
```

For contributors / full local dev:

```bash
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest -m "not slow and not real_bus" -q
```

---

<a id="中文说明"></a>

## 中文说明

### 为什么需要 AGY Core？

长程 AI 编程会话最容易在几个地方失控：**上下文膨胀爆窗、静默吞异常（`except: pass`）掩盖内伤、多会话并发写坏状态、以及“口头宣称测试通过”的虚假交付**。  
**AGY Core** 把这些容易被模型忽略的软规范，固化为**零三方依赖、纯 Python 标准库驱动的物理级硬护栏**。

### 核心能力一览

- **5 阶段 Fail-Open 生命周期钩子**：覆盖 `SessionStart`、`PreInvocation`、`PreToolUse`、`PostInvocation`、`Stop`，通过独立垫片 [agy_hook_shim.py](agy_builder/agy_hook_shim.py) 从受控快照加载，开发改代码绝不弄崩正在运行的客户端窗口。
- **跨平台底层原语**：纯标准库跨进程文件锁（`file_lock.py`）、原子写入（`atomic_fs.py`）、统一路径真值源（`substrate_paths.py`）。
- **AST 反虚伪与防泄漏门禁**：静态拦截 `except: pass` 与个人路径硬编码。
- **版本快照与秒级回退**：重构或升级前自动建基线快照，异常时秒级原子回滚。
- **Fork 魔改侦察（`fork_scout.py`）**：对任意社区 Fork 分支生成 AST 符号级增删摘要与硬编码风险雷达，配合 `git worktree` 沙箱零污染试跑与精准提取。

### 30 秒极简上手（任意 Python 项目零配置体验）

不需要特定客户端或复杂配置，在任意现有项目目录下跑两条命令即可立刻体检和加安全快照：

```bash
# 1. 直接安装（无需手动 clone）
pip install git+https://github.com/mistriver-lab/agy-core.git

# 2. 在你的项目目录运行一键向导（探测环境 + 建基线快照 + 扫出隐藏的 except: pass 隐患）
agy-gatekeeper setup --dir .

# 3. 随时单独执行 AST 反虚伪代码体检
agy-gatekeeper audit-code
```

### 常用命令速查（进阶与协同）

```bash
# 1. 克隆并安装完整开发环境（零运行时三方依赖）
git clone https://github.com/mistriver-lab/agy-core.git
cd agy-core
pip install -e ".[dev]"

# 2. 侦察他人 Fork 魔改差异（AST 符号增量 + 硬编码检测）
python -m agy_builder.gatekeeper fork-inspect main fork_remote/main

# 3. 门禁验货并原子发布本地 Hook 运行时快照（已有 hooks.json 会自动备份）
python -m agy_builder.gatekeeper setup --install-hooks
python -m agy_builder.gatekeeper hook-release
```

### 目录结构

```text
agy-core/
├── agy/                  # 统一顶层系统 API (import agy)
├── agy_builder/          # Hook 引擎、门禁、锁、快照、ForkScout、导出器
├── scripts/              # Git Hooks 与独立审计/守护脚本
├── .agents/              # 默认精简规则、子代理模板与 hooks.json
├── tests/                # 跨平台自动化测试套件
├── pyproject.toml        # PEP 621 标准打包配置
├── CONTRIBUTING.md       # 贡献与模块化扩展指南
└── LICENSE               # MIT License
```

### 参与贡献与魔改共建

欢迎提交 Issue 或 Pull Request！详见 [CONTRIBUTING.md](CONTRIBUTING.md)。  
所有 PR 均会在 GitHub Actions（Ubuntu + Windows × Python 3.11 / 3.12）自动运行 `audit-code`、可移植性防泄漏检查与核心单测。

**License**: MIT — see [LICENSE](LICENSE).
"""


def render_clean_state_md() -> str:
    """生成不含任何私人历史记录的公版初始 STATE.md。"""
    return """# 🧭 AGY Core 状态记忆 (STATE.md)

> 本文件用于跨会话断点续存，保持精简以控制冷启动上下文预算。

## 🎯 当前焦点
- 维护跨平台通用底座、5 阶段 Hook 护栏与社区 Fork 协同能力

## 📋 待办任务
- 无待办

## 🚦 门禁基线
- 🟢 PASS (Clean Public Baseline)
"""


def render_clean_changelog_md() -> str:
    """生成公版初始历史里程碑档案馆 (CHANGELOG.md)。"""
    return """# 📜 项目历史里程碑档案馆 (CHANGELOG.md)

## 📦 历史已达成里程碑归档

- [x] 0.1.0 Initial Open-Source Core Release: 5-stage fail-open lifecycle hook shim and global circuit breaker
- [x] Cross-platform file lock, atomic FS, and unified `SubstratePaths`
- [x] Snapshot & instant rollback engine
- [x] AST anti-hypocrisy linter, portability leak scanner, and `ForkScout`
"""


def render_clean_gemini_md() -> str:
    """生成精简且满足字符预算的公版 .agents/rules/GEMINI.md。"""
    return """---
trigger: always_on
---
# AGY Core Engineering Rules

- **Zero-Dependency Core**: Keep `agy_builder/` and `agy/` on Python stdlib only.
- **No Hardcoded User Paths**: Always resolve paths via `agy_builder.substrate_paths`.
- **Anti-Hypocrisy**: Never swallow exceptions silently (`except: pass`); run `python -m agy_builder.gatekeeper audit-code`.
- **Verification First**: Run targeted `pytest` after edits and release hooks via `hook-release`.
"""


class OpenSourceExporter:
    """确定性导出与校验公版开源仓库树。"""

    @staticmethod
    def _has_leak(text: str, forbidden_tokens: Sequence[str]) -> Optional[str]:
        users = detect_hardcoded_user_paths(text)
        if users:
            return f"hardcoded_user_path:{','.join(users)}"
        for tok in forbidden_tokens:
            if tok and tok in text:
                return f"forbidden_token:{tok}"
        return None

    @classmethod
    def _is_test_portable(cls, test_file: Path, forbidden_tokens: Sequence[str]) -> tuple[bool, str]:
        if test_file.name in HOST_COUPLED_TESTS:
            return False, "host_coupled_allowlist"
        text = test_file.read_text(encoding="utf-8", errors="replace")
        for stem in PRIVATE_MODULE_STEMS:
            if stem in text:
                return False, f"imports_private_module:{stem}"
        for tpl_id in PRIVATE_TEMPLATE_IDS:
            if tpl_id in text:
                return False, f"uses_private_template:{tpl_id}"
        if "from tools." in text or "import tools." in text:
            return False, "imports_unexported_tools"
        leak = cls._has_leak(text, forbidden_tokens)
        if leak:
            return False, leak
        return True, "portable"

    @classmethod
    def _copy_clean_file(
        cls,
        src_file: Path,
        dst_file: Path,
        rel_label: str,
        copied_files: List[str],
        excluded_files: List[Dict[str, str]],
        forbidden_tokens: Sequence[str],
        sanitize_markdown_paths: bool = False,
    ) -> None:
        if not src_file.is_file():
            return
        if src_file.name in PRIVATE_SPEC_FILES:
            excluded_files.append({"path": rel_label, "reason": "private_vertical_spec"})
            return
        if src_file.suffix.lower() in {".py", ".md", ".txt", ".json", ".toml", ".yml", ".yaml", ".example"}:
            text = src_file.read_text(encoding="utf-8", errors="replace")
            if sanitize_markdown_paths and src_file.suffix.lower() == ".md":
                cleaned = _DOC_ABS_LINK_RE.sub("", text)
                cleaned = _DOC_DESKTOP_RE.sub("~/Desktop", cleaned)
                leak = cls._has_leak(cleaned, forbidden_tokens)
                if leak:
                    excluded_files.append({"path": rel_label, "reason": leak})
                    return
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                dst_file.write_text(cleaned, encoding="utf-8")
                copied_files.append(rel_label)
                return
            leak = cls._has_leak(text, forbidden_tokens)
            if leak:
                excluded_files.append({"path": rel_label, "reason": leak})
                return
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)
        copied_files.append(rel_label)

    @classmethod
    def export_public_repo(
        cls,
        source_root: Path | str,
        output_dir: Path | str,
        substrate_root: Optional[Path | str] = None,
        clean_output: bool = True,
        run_tests: bool = False,
        forbidden_tokens: Sequence[str] = (),
        verify_timeout: int = 480,
    ) -> Dict[str, Any]:
        """将母港中的通用底座脱敏导出到 output_dir 并执行门禁校验。"""
        src = Path(source_root).resolve()
        out = Path(output_dir).resolve()
        sub_root = Path(substrate_root).resolve() if substrate_root else default_substrate_root()

        if out == src:
            raise ValueError("output_dir 不能与 source_root 相同")

        if clean_output and out.exists():
            for child in list(out.iterdir()):
                if child.name == ".git":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        out.mkdir(parents=True, exist_ok=True)

        copied_files: List[str] = []
        excluded_files: List[Dict[str, str]] = []

        # 1. 复制根目录开源工程件与通用脚本
        for rel in ROOT_PUBLIC_FILES + PUBLIC_WORKFLOW_FILES + PUBLIC_SCRIPT_FILES:
            cls._copy_clean_file(src / rel, out / rel, rel, copied_files, excluded_files, forbidden_tokens)

        # 2. 生成洁净公版 README.md、初始 STATE.md 与 CHANGELOG.md
        (out / "README.md").write_text(render_public_readme(), encoding="utf-8")
        copied_files.append("README.md")
        (out / "STATE.md").write_text(render_clean_state_md(), encoding="utf-8")
        copied_files.append("STATE.md")
        (out / "CHANGELOG.md").write_text(render_clean_changelog_md(), encoding="utf-8")
        copied_files.append("CHANGELOG.md")

        # 3. 复制 agy/ 统一门面
        agy_src = src / "agy"
        if agy_src.is_dir():
            for py_f in sorted(agy_src.glob("*.py")):
                cls._copy_clean_file(
                    py_f, out / "agy" / py_f.name, f"agy/{py_f.name}", copied_files, excluded_files, forbidden_tokens
                )

        # 4. 复制 agy_builder/ 通用模块（严格排除私有垂直业务模块）
        builder_src = src / "agy_builder"
        if builder_src.is_dir():
            for py_f in sorted(builder_src.glob("*.py")):
                if py_f.name in PRIVATE_VERTICAL_MODULES:
                    excluded_files.append({"path": f"agy_builder/{py_f.name}", "reason": "private_vertical_module"})
                    continue
                dst_f = out / "agy_builder" / py_f.name
                dst_f.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(py_f, dst_f)
                copied_files.append(f"agy_builder/{py_f.name}")

        # 5. 若宿主机存在 AGY-OS/agy_os 且通过 AST 反虚伪扫描，合并其纯微内核包
        agy_os_pkg = sub_root / "agy_os"
        included_agy_os = False
        if agy_os_pkg.is_dir():
            from .anti_hypocrisy import AntiHypocrisyLinter

            os_violations = AntiHypocrisyLinter().scan_directory(agy_os_pkg, exclude_tests=True)
            if os_violations:
                excluded_files.append(
                    {
                        "path": "agy_os/",
                        "reason": f"anti_hypocrisy_violations:{len(os_violations)}",
                    }
                )
            else:
                for py_f in sorted(agy_os_pkg.glob("*.py")):
                    dst_f = out / "agy_os" / py_f.name
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(py_f, dst_f)
                    copied_files.append(f"agy_os/{py_f.name}")
                included_agy_os = True

        # 6. 复制洁净 .agents/ 运行时基座资产（排除个人快照、历史记忆与私有技能）
        agents_src = src / ".agents"
        if agents_src.is_dir():
            for file_name in ("hooks.json", "template_manifest.json"):
                cls._copy_clean_file(
                    agents_src / file_name,
                    out / ".agents" / file_name,
                    f".agents/{file_name}",
                    copied_files,
                    excluded_files,
                    forbidden_tokens,
                )
            for subdir in PUBLIC_AGENT_SUBDIRS:
                sd = agents_src / subdir
                if sd.is_dir():
                    for item in sorted(sd.rglob("*")):
                        if item.is_file() and "__pycache__" not in item.parts:
                            rel = item.relative_to(src).as_posix()
                            cls._copy_clean_file(item, out / rel, rel, copied_files, excluded_files, forbidden_tokens)
            for skill_name in PUBLIC_AGENT_SKILLS:
                sk_dir = agents_src / "skills" / skill_name
                if sk_dir.is_dir():
                    for item in sorted(sk_dir.rglob("*")):
                        if item.is_file() and "__pycache__" not in item.parts:
                            rel = item.relative_to(src).as_posix()
                            cls._copy_clean_file(
                                item,
                                out / rel,
                                rel,
                                copied_files,
                                excluded_files,
                                forbidden_tokens,
                                sanitize_markdown_paths=True,
                            )
            cal_reg = agents_src / "knowledge" / "model_calibration_registry.json"
            if cal_reg.is_file():
                rel = cal_reg.relative_to(src).as_posix()
                cls._copy_clean_file(cal_reg, out / rel, rel, copied_files, excluded_files, forbidden_tokens)
            mcp_cfg_out = out / ".agents" / "mcp_config.json"
            if not mcp_cfg_out.exists():
                mcp_cfg_out.parent.mkdir(parents=True, exist_ok=True)
                mcp_cfg_out.write_text('{"mcpServers": {}}\n', encoding="utf-8")
                copied_files.append(".agents/mcp_config.json")
            gemini_rule_out = out / ".agents" / "rules" / "GEMINI.md"
            gemini_rule_out.parent.mkdir(parents=True, exist_ok=True)
            gemini_rule_out.write_text(render_clean_gemini_md(), encoding="utf-8")

        # 7. 复制通用规范文档（自动脱敏文档示例路径并过滤含私人路径或个人台账的文档）
        docs_src = src / "docs"
        if docs_src.is_dir():
            eng_spec = docs_src / "ENGINEERING_SPECIFICATION.md"
            if eng_spec.is_file():
                cls._copy_clean_file(
                    eng_spec,
                    out / "docs" / "ENGINEERING_SPECIFICATION.md",
                    "docs/ENGINEERING_SPECIFICATION.md",
                    copied_files,
                    excluded_files,
                    forbidden_tokens,
                    sanitize_markdown_paths=True,
                )
            specs_dir = docs_src / "specs"
            if specs_dir.is_dir():
                for spec_f in sorted(specs_dir.rglob("*")):
                    if spec_f.is_file():
                        rel = spec_f.relative_to(src).as_posix()
                        cls._copy_clean_file(
                            spec_f,
                            out / rel,
                            rel,
                            copied_files,
                            excluded_files,
                            forbidden_tokens,
                            sanitize_markdown_paths=True,
                        )

        # 8. 复制可移植测试与测试夹具（tests/fixtures/）
        tests_src = src / "tests"
        exported_test_count = 0
        if tests_src.is_dir():
            for test_f in sorted(tests_src.glob("*.py")):
                ok, reason = cls._is_test_portable(test_f, forbidden_tokens)
                if not ok:
                    excluded_files.append({"path": f"tests/{test_f.name}", "reason": reason})
                    continue
                dst_f = out / "tests" / test_f.name
                dst_f.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(test_f, dst_f)
                copied_files.append(f"tests/{test_f.name}")
                exported_test_count += 1

            fixtures_src = tests_src / "fixtures"
            if fixtures_src.is_dir():
                for fix_f in sorted(fixtures_src.rglob("*")):
                    if fix_f.is_file() and "__pycache__" not in fix_f.parts:
                        rel = fix_f.relative_to(src).as_posix()
                        cls._copy_clean_file(fix_f, out / rel, rel, copied_files, excluded_files, forbidden_tokens)

        # 9. 强制出口门禁 A: 隐私与硬编码路径扫描
        scan_targets: List[Path] = []
        for ext in ("*.py", "*.md", "*.toml", "*.yml", "*.yaml", "*.example"):
            scan_targets.extend(out.rglob(ext))
        leaks = scan_portability_leaks(scan_targets, forbidden_tokens=forbidden_tokens)
        if leaks:
            raise RuntimeError(f"公版导出阻断：检测到可移植性/隐私泄漏: {leaks}")

        # 10. 强制出口门禁 B: 全量 py_compile 编译校验
        py_files = sorted(out.rglob("*.py"))
        for py_f in py_files:
            py_compile.compile(str(py_f), doraise=True)

        # 11. 可选门禁 C: 在导出目录内沙箱运行核心 pytest（临时创建基线快照后清理）
        pytest_result: Optional[Dict[str, Any]] = None
        if run_tests:
            snap_dir = out / ".agents" / ".snapshots"
            created_ci_snap = False
            if not snap_dir.exists():
                snap_init = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        "from agy_builder.snapshot_manager import SnapshotManager; SnapshotManager.create_snapshot('.', 'ci-verify')",
                    ],
                    cwd=str(out),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    check=False,
                )
                created_ci_snap = snap_init.returncode == 0
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-m", "not slow and not real_bus", "-q"],
                    cwd=str(out),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=verify_timeout,
                    check=False,
                )
            finally:
                if created_ci_snap and snap_dir.exists():
                    shutil.rmtree(snap_dir, ignore_errors=True)
            pytest_result = {
                "returncode": proc.returncode,
                "summary": (proc.stdout or "").strip().splitlines()[-1] if proc.stdout else "",
                "stderr_tail": (proc.stderr or "")[-400:],
            }
            if proc.returncode != 0:
                raise RuntimeError(f"公版导出沙箱 pytest 失败 (exit={proc.returncode}): {proc.stdout[-1200:]}")

        return {
            "status": "ok",
            "output_dir": str(out),
            "total_exported_files": len(copied_files),
            "exported_test_count": exported_test_count,
            "excluded_count": len(excluded_files),
            "included_agy_os": included_agy_os,
            "compiled_py_count": len(py_files),
            "leaks_found": 0,
            "pytest_result": pytest_result,
            "excluded_files": excluded_files,
        }
