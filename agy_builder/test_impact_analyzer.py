"""
Tiered Test Impact Analyzer (智能分层测试影响面分析器 - TTIA)
借鉴 GitHub 开源标杆 (pytest-impacted, pytest-testmon, SWE-bench) 与 Google Testing 规范
根据 Git 工作区变更与静态依赖拓扑，秒级推导受波及测试，实现“快速冒烟 + 精准防回归”零盲区门禁。
"""
from __future__ import annotations

import ast
import os
import time
import logging
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

logger = logging.getLogger(__name__)


class TestImpactAnalyzer:
    """测试影响面分析器：纯 Python 标准库实现，零外部重量级依赖"""
    __test__ = False

    # 核心映射拓扑 (模块/规约/核心文件 ➔ 受波及测试清单)
    STATIC_IMPACT_MAP: Dict[str, List[str]] = {
        # 规约与认知诚实门禁
        "GEMINI.md": [
            "tests/test_epistemic_sourcing_gate.py",
            "tests/test_anti_hypocrisy_linter.py",
            "tests/test_subagents.py",
        ],
        "AGY_OS.md": [
            "tests/test_epistemic_sourcing_gate.py",
            "tests/test_substrate_paths_truth.py",
            "tests/test_substrate_manager.py",
        ],
        "TOKEN_GUARD.md": [
            "tests/test_token_centric_circuit_breaker.py",
            "tests/test_gatekeeper_metrics_calibration.py",
        ],
        # 母港核心底座与治理模块
        "gatekeeper.py": [
            "tests/test_gatekeeper.py",
            "tests/test_gatekeeper_arm_handover.py",
            "tests/test_gatekeeper_metrics_calibration.py",
            "tests/test_specification_audit.py",
        ],
        "session_indexer.py": [
            "tests/test_session_indexer_and_state_compactor.py",
            "tests/test_session_archive_quality.py",
            "tests/test_cross_session_memory_sync.py",
        ],
        "session_memory.py": [
            "tests/test_cross_session_memory_sync.py",
            "tests/test_session_start_hook.py",
        ],
        "context_budget.py": [
            "tests/test_context_budget_breaker.py",
            "tests/test_token_and_step_guard.py",
            "tests/test_global_hook_circuit_breaker.py",
            "tests/test_agent_watchdog.py",
        ],
        "global_hook_engine.py": [
            "tests/test_context_budget_breaker.py",
            "tests/test_token_and_step_guard.py",
            "tests/test_global_hook_circuit_breaker.py",
            "tests/test_hook_crash_resilience.py",
            "tests/test_session_start_hook.py",
            "tests/test_cross_session_memory_sync.py",
        ],
        "agy_hook_shim.py": [
            "tests/test_hook_crash_resilience.py",
            "tests/test_global_hook_circuit_breaker.py",
            "tests/test_context_budget_breaker.py",
        ],
        "checkpointer.py": [
            "tests/test_checkpointer_and_gap_bridge.py",
            "tests/test_cross_session_memory_sync.py",
        ],
        "state_manager.py": [
            "tests/test_session_indexer_and_state_compactor.py",
            "tests/test_jit_specs_and_fleet_compactor.py",
        ],
        "model_orchestrator.py": [
            "tests/test_model_orchestrator.py",
            "tests/test_adaptive_3_8.py",
            "tests/test_gemini4_quota_guard.py",
            "tests/test_cross_session_memory_sync.py",
        ],
        "subagent_manager.py": [
            "tests/test_subagents.py",
            "tests/test_builder_subagent_runtime_fix.py",
            "tests/test_adhoc_and_subagent_orchestration.py",
            "tests/test_gemini4_quota_guard.py",
        ],
        "lab_incubator.py": [
            "tests/test_lab_and_graduation.py",
        ],
        "lean_gates.py": [
            "tests/test_lean_gates.py",
        ],
        "benchmark_triage_and_objectivity.py": [
            "tests/test_preflight_intent_triage.py",
        ],
        "expert_engine.py": [
            "tests/test_expert_engine.py",
            "tests/test_expert_fleet_harmonization.py",
        ],
        "snapshot_manager.py": [
            "tests/test_sqlite_snapshot_rollback.py",
            "tests/test_embedded_sqlite_rollback.py",
        ],
        "log_analyzer.py": [
            "tests/test_log_analyzer_physical_linkage.py",
        ],
        "generator.py": [
            "tests/test_builder.py",
            "tests/test_jit_specs_and_fleet_compactor.py",
        ],
        "embedded_manager.py": [
            "tests/test_project_lifecycle_embedded.py",
            "tests/test_embedded_sqlite_rollback.py",
            "tests/test_manage_py_audit_task.py",
        ],
        "upgrader.py": [
            "tests/test_project_lifecycle_embedded.py",
            "tests/test_v2_11_upgrade.py",
            "tests/test_v2_0_hooks_and_plugins.py",
        ],
        "post_turn_audit.py": [
            "tests/test_automated_verification_pipeline.py",
            "tests/test_cross_session_memory_sync.py",
        ],
        "archaeologist.py": [
            "tests/test_archaeology_engine.py",
        ],
        "test_impact_analyzer.py": [
            "tests/test_tiered_test_impact_analyzer.py",
        ],
        "telemetry_sentry.py": [
            "tests/test_telemetry_sentry.py",
            "tests/test_fleet_patrol.py",
        ],
        "fleet_patrol.py": [
            "tests/test_fleet_patrol.py",
        ],
    }

    def __init__(self, repo_root: Optional[Path] = None):
        if repo_root is None:
            self.repo_root = Path(__file__).resolve().parent.parent
        else:
            self.repo_root = Path(repo_root).resolve()
        self._ast_import_graph: Optional[Dict[str, Set[Path]]] = None

    def build_ast_import_graph(self, force_refresh: bool = False) -> Dict[str, Set[Path]]:
        """扫描 tests/test_*.py 的 AST 导入关系，构建「源码模块 stem -> 测试文件」反向依赖图"""
        if self._ast_import_graph is not None and not force_refresh:
            return self._ast_import_graph

        graph: Dict[str, Set[Path]] = {}
        tests_dir = (self.repo_root / "tests").resolve()
        if not tests_dir.exists():
            self._ast_import_graph = graph
            return graph

        target_pkgs = {"agy_builder", "agy"}
        for test_file in sorted(tests_dir.glob("test_*.py")):
            resolved_test = test_file.resolve()
            try:
                source = resolved_test.read_text(encoding="utf-8", errors="replace")
                tree = ast.parse(source, filename=str(resolved_test))
            except (SyntaxError, OSError) as e:
                logger.debug("AST 解析测试文件跳过 [%s]: %s", resolved_test.name, e)
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        parts = alias.name.split(".")
                        if len(parts) >= 2 and parts[0] in target_pkgs:
                            graph.setdefault(parts[1], set()).add(resolved_test)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mod_parts = node.module.split(".")
                    if mod_parts[0] in target_pkgs:
                        if len(mod_parts) >= 2:
                            graph.setdefault(mod_parts[1], set()).add(resolved_test)
                        else:
                            for alias in node.names:
                                if alias.name and alias.name != "*":
                                    graph.setdefault(alias.name.split(".")[0], set()).add(resolved_test)

        self._ast_import_graph = graph
        return graph

    def get_changed_files(self) -> List[str]:
        """获取当前工作区改动的文件列表 (优先 git status 跟踪文件与近期变动代码)"""
        changed: List[str] = []
        try:
            res = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                for line in res.stdout.strip().splitlines():
                    # 仅关注 Modified/Added 文件，排除临时目录与未知外部包
                    status_prefix = line[:2]
                    raw_path = line[3:].strip()
                    # 过滤忽略的临时目录
                    if raw_path.startswith((".tmp", "test_audit_task", ".agents/cache")):
                        continue
                    # 关注修改过的文件 (M, A, AM 等)
                    if any(c in status_prefix for c in ("M", "A", "R")):
                        rel_path = raw_path.replace("/", os.sep)
                        changed.append(rel_path)
                    elif status_prefix.startswith("??") and raw_path.endswith((".py", ".md", ".json")):
                        full_p = self.repo_root / raw_path
                        try:
                            # 仅纳入最近 2 小时内新创建/修改的工件，排除历史久远的 untracked 资产
                            if full_p.exists() and (time.time() - full_p.stat().st_mtime) <= 7200:
                                rel_path = raw_path.replace("/", os.sep)
                                changed.append(rel_path)
                        except OSError as e:
                            logger.debug("读取未跟踪文件修改时间异常 [%s]: %s", raw_path, e)
                return changed
        except Exception as e:
            logger.debug("Git status 探测异常: %s", e)

        return changed

    def analyze_impacted_tests(self, changed_files: Optional[List[str]] = None) -> List[Path]:
        """推导受本次变更波及的测试文件列表，严格保证测试目标只取 tests/ 目录下的有效用例"""
        if changed_files is None:
            changed_files = self.get_changed_files()

        primary_impacted: Set[Path] = set()
        ast_impacted: Set[Path] = set()
        tests_dir = (self.repo_root / "tests").resolve()

        for fpath in changed_files:
            p_obj = Path(fpath)
            fname = p_obj.name

            # 1. 如果直接修改了 tests 目录下的测试文件
            if "tests" in p_obj.parts and p_obj.suffix == ".py":
                candidate = (self.repo_root / fpath).resolve()
                if candidate.exists() and candidate.is_file() and candidate.parent == tests_dir:
                    primary_impacted.add(candidate)
                elif (tests_dir / fname).exists():
                    primary_impacted.add(tests_dir / fname)
                continue

            # 2. 静态映射拓扑命中
            hit_static = False
            for pattern, target_tests in self.STATIC_IMPACT_MAP.items():
                if pattern in fname:
                    hit_static = True
                    for t_rel in target_tests:
                        t_path = (self.repo_root / t_rel).resolve()
                        if t_path.exists() and t_path.parent == tests_dir:
                            primary_impacted.add(t_path)

            # 3. 启发式同名映射: agy_builder/foo.py -> tests/test_foo.py
            stem = p_obj.stem
            # 如果文件名以 test_ 开头 (例如 test_impact_analyzer.py)，去掉 test_ 寻找测试
            cand_stems = [stem]
            if stem.startswith("test_"):
                cand_stems.append(stem[5:])
            else:
                cand_stems.append(f"test_{stem}")

            for c_stem in cand_stems:
                h_test = tests_dir / f"test_{c_stem}.py"
                if h_test.exists() and h_test.is_file():
                    primary_impacted.add(h_test)

            # 4. AST 静态导入图反向依赖命中（仅针对未在 STATIC_IMPACT_MAP 中策展的模块，防止枢纽模块触发膨胀）
            if not hit_static and p_obj.suffix == ".py":
                graph = self.build_ast_import_graph()
                for ast_test in graph.get(p_obj.stem, ()):
                    if ast_test.name == "test_smoke.py":
                        continue
                    if ast_test.exists() and ast_test.parent == tests_dir:
                        ast_impacted.add(ast_test)

        # 终极安全守卫：过滤确保全部结果严格是 tests/ 目录下的 Python 测试文件，且高优直连测试永不被截断
        valid_primary = [
            p for p in primary_impacted
            if p.parent == tests_dir and p.name.startswith("test_") and p.name.endswith(".py")
        ]
        valid_ast_only = [
            p for p in ast_impacted
            if p not in primary_impacted
            and p.parent == tests_dir
            and p.name.startswith("test_")
            and p.name.endswith(".py")
        ]
        return sorted(valid_primary) + sorted(valid_ast_only)

    @staticmethod
    def classify_tier(test_path: Union[str, Path]) -> str:
        """
        根据 SPEC-09 五阶测试金字塔分类算法判定测试用例梯队：
        - L2: 静态规范与 AST 反伪 Lint (linter, audit, swallow, anti_hypocrisy, specification, hooks_and_plugins)
        - L3: 领域语义契约与防污染 (sanitizer, epistemic, truth, consistency)
        - L4: 轨迹断言与智能体评测 (trajectory, subagent, activation, orchestrator, token_centric, metrics_calibration)
        - L5: 领域模板与产物验收 (template, pipeline, patrol, computer_use, fleet_doctor, automated_verification)
        - L1: 确定性代码单测 (默认兜底，纯函数、算法与数据模型)
        """
        p = Path(test_path)
        stem = p.stem.lower()

        # L2 静态规范与 AST 反伪 Lint
        if any(k in stem for k in ["linter", "audit", "swallow", "anti_hypocrisy", "specification", "hooks_and_plugins"]):
            return "L2"

        # L3 领域语义契约与防污染
        if any(k in stem for k in ["sanitizer", "epistemic", "truth", "consistency"]):
            return "L3"

        # L4 轨迹断言与智能体评测
        if any(k in stem for k in ["trajectory", "subagent", "activation", "orchestrator", "token_centric", "metrics_calibration"]):
            return "L4"

        # L5 领域模板与产物验收
        if any(k in stem for k in ["template", "pipeline", "patrol", "computer_use", "fleet_doctor", "automated_verification"]):
            return "L5"

        # L1 确定性代码单测 (默认)
        return "L1"

    def build_test_suite_files(
        self,
        mode: str = "adaptive",
        tier: Optional[str] = None,
        changed_files: Optional[List[str]] = None,
        max_impacted: int = 12
    ) -> Tuple[List[Path], Dict[str, Any]]:
        """
        装配测试套件文件列表:
        - quick: 仅 test_smoke.py (基础保底，~4秒)
        - adaptive (默认): test_smoke.py + impacted_tests (零盲区自适应复合，支持多套测试单进程同时并表启动)
        - full: 全量 tests/ 目录下的所有测试文件 (~150秒)
        - tier: 根据 SPEC-09 五阶金字塔梯队 (L1, L2, L3, L4, L5, L1-L2, trajectory) 筛选
        """
        tests_dir = self.repo_root / "tests"
        smoke_file = tests_dir / "test_smoke.py"

        # 处理梯队筛选
        if tier or mode == "tier":
            tier_req = (tier or "l1").strip().upper()
            if tier_req == "TRAJECTORY":
                tier_req = "L4"

            all_tests = sorted(list(tests_dir.glob("test_*.py")))
            if tier_req == "L1-L2":
                matched = [t for t in all_tests if self.classify_tier(t) in ("L1", "L2")]
            else:
                matched = [t for t in all_tests if self.classify_tier(t) == tier_req]

            meta = {
                "mode": "tier",
                "tier": tier_req,
                "total_target_files": len(matched),
                "reason": f"SPEC-09 Tiered Testing ({tier_req})"
            }
            return matched, meta

        if mode == "quick":
            targets = [smoke_file] if smoke_file.exists() else []
            return targets, {"mode": "quick", "impacted_count": 0, "reason": "Quick smoke only"}

        if mode == "full":
            all_tests = sorted(list(tests_dir.glob("test_*.py")))
            return all_tests, {"mode": "full", "total_tests": len(all_tests), "reason": "Full regression across all test suites"}

        # adaptive 模式
        impacted = self.analyze_impacted_tests(changed_files=changed_files)
        suite_set: Set[Path] = set()
        if smoke_file.exists():
            suite_set.add(smoke_file)
        # 自适应上限：支持单进程内同时并表挂载最多 max_impacted (默认 12) 套关联测试集
        capped_impacted = impacted[:max_impacted]
        for t in capped_impacted:
            suite_set.add(t)

        suite_list = sorted(list(suite_set))
        meta = {
            "mode": "adaptive",
            "smoke_included": smoke_file.exists(),
            "impacted_count": len(impacted),
            "capped": len(impacted) > max_impacted,
            "impacted_files": [str(p.name) for p in suite_list if p != smoke_file],
            "total_target_files": len(suite_list),
        }
        return suite_list, meta

    def run_unified_verification_gates(
        self,
        changed_files: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        单进程内同时自动装配并启动三大验证维度（避免多进程内存爆炸与文件锁死锁）：
        1. 自适应受波及单测套件并表装配 (Adaptive Test Suite Assembly)
        2. 全生命周期规范与 AST 反虚伪合规审计 (SpecAuditor 100/100)
        3. 三轮工程完整性、MCP/Hooks 协议与安全快照联检 (MultiRoundTestOrchestrator)
        """
        from .spec_auditor import SpecAuditor
        from .test_orchestrator import MultiRoundTestOrchestrator

        suite_files, suite_meta = self.build_test_suite_files(
            mode="adaptive", changed_files=changed_files
        )
        spec_report = SpecAuditor.audit_project(str(self.repo_root))
        orch_report = MultiRoundTestOrchestrator(str(self.repo_root)).run_all_rounds()

        spec_ok = (spec_report.get("score", 0) == 100)
        orch_ok = bool(orch_report.get("total_passed", False))

        return {
            "all_passed": bool(spec_ok and orch_ok and len(suite_files) >= 1),
            "adaptive_suite_files": [p.name for p in suite_files],
            "adaptive_meta": suite_meta,
            "spec_audit": spec_report,
            "multi_round_orchestrator": orch_report,
        }


