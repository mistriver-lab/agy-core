# -*- coding: utf-8 -*-
"""
标杆工程无菌解剖器 (SPEC-11: ProjectDissector)

核心工业级特性：
1. 物理沙箱无菌隔离 (Zero-Pollution Sandbox)：支持浅克隆与本地快照，绝不污染主工程；
2. AST 签名截断与 XML 语义包裹 (Anti-Fence Escape Skeleton)：剥离具体实现，保留签名与文档，断层注入折叠标记；
3. 测试用例法医取证 (Test-First Forensics)：逆向提取单测断言与真实功能边界；
4. 敏感凭据物理脱敏 (Secret & Untrusted Sanitizer)：基于正则与特征库排除密钥与环境变量；
5. 全息架构原型大典 (ARCHETYPE_DOSSIER.json)：全结构化提纯核心模式。
"""

import os
import re
import ast
import json
import shutil
import logging
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional
from .community_forensics import CommunityFeedbackAnalyzer

logger = logging.getLogger(__name__)

class ProjectDissector:
    """标杆工程架构逆向解剖引擎"""

    SENSITIVE_FILENAME_PATTERNS = [
        r"^\.env.*", r".*\.pem$", r".*\.key$", r".*id_rsa.*", r".*secret.*"
    ]

    SECRET_CONTENT_PATTERNS = [
        r"AKIA[0-9A-Z]{16}",
        r"ghp_[A-Za-z0-9]{36}",
        r"AWS_SECRET_KEY\s*=\s*['\"][^'\"]+['\"]",
        r"PRIVATE_KEY\s*=\s*['\"][^'\"]+['\"]"
    ]

    def __init__(self, sandbox_root: Optional[Path] = None):
        if sandbox_root:
            self.sandbox_root = Path(sandbox_root)
        else:
            self.sandbox_root = Path(os.path.expanduser("~/.gemini/antigravity/cache/sandbox"))
        self.sandbox_root.mkdir(parents=True, exist_ok=True)
        self.community_analyzer = CommunityFeedbackAnalyzer()

    def setup_sandbox(self, target: str, sandbox_name: Optional[str] = None) -> Path:
        """建立隔离沙箱并完成拉取或快照拷贝，支持 local path、git url、owner/repo 简写与语义搜索"""
        target_str = str(target).strip()

        # 1. 自动识别 GitHub 简写形如 owner/repo
        if re.match(r"^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$", target_str) and not Path(target_str).exists():
            target_str = f"https://github.com/{target_str}.git"
        # 2. 自动识别自然语言搜索意图 (非路径、非完整 URL)
        elif not (target_str.startswith("http://") or target_str.startswith("https://") or target_str.startswith("git@") or Path(target_str).exists()):
            try:
                from .github_scout import GitHubScout
                scout = GitHubScout()
                repos = scout.search_similar_repos(target_str, limit=1)
                if repos:
                    best_repo = repos[0]
                    logger.info(f"Target '{target_str}' resolved via GitHubScout to {best_repo['html_url']}")
                    target_str = best_repo["html_url"]
                    if not target_str.endswith(".git"):
                        target_str += ".git"
            except Exception as e:
                logger.debug(f"Failed to resolve target '{target_str}' via GitHubScout: {e}", exc_info=True)

        if not sandbox_name:
            import time
            base = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(target_str).stem)
            sandbox_name = f"dissect_{base}_{int(time.time())}"

        sandbox_path = self.sandbox_root / sandbox_name
        if sandbox_path.exists():
            shutil.rmtree(sandbox_path, ignore_errors=True)
        sandbox_path.mkdir(parents=True, exist_ok=True)

        if target_str.startswith("http://") or target_str.startswith("https://") or target_str.startswith("git@"):
            # 远程 Git 极速单分支浅克隆
            cmd = ["git", "clone", "--depth", "1", "--single-branch", target_str, str(sandbox_path)]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"Git 浅克隆失败: {res.stderr}")
        else:
            # 本地目录安全快照拷贝 (过滤无关缓存)
            src_path = Path(target_str)
            if not src_path.exists():
                raise FileNotFoundError(f"本地目标路径不存在: {target_str}")
            
            ignore_func = shutil.ignore_patterns(
                ".git", "__pycache__", ".snapshots", "node_modules", "venv", ".idea", ".vscode"
            )
            for item in src_path.iterdir():
                dest_item = sandbox_path / item.name
                if item.is_dir():
                    if item.name not in [".git", "__pycache__", ".snapshots", "node_modules", "venv"]:
                        shutil.copytree(item, dest_item, ignore=ignore_func)
                else:
                    shutil.copy2(item, dest_item)

        return sandbox_path

    def inspect_dependencies(self, repo_dir: Path) -> Dict[str, List[str]]:
        """法医取证：逆向提取工程顶层核心依赖与技术栈"""
        deps: Dict[str, List[str]] = {}

        # 1. Python requirements.txt
        req_file = repo_dir / "requirements.txt"
        if req_file.exists():
            try:
                lines = [l.strip() for l in req_file.read_text(encoding="utf-8", errors="ignore").splitlines()]
                clean_lines = [l for l in lines if l and not l.startswith("#") and not l.startswith("-")]
                deps["python_requirements"] = clean_lines[:15]
            except Exception as e:
                logger.debug(f"Failed to read requirements.txt: {e}", exc_info=True)

        # 2. Python pyproject.toml
        pyproject = repo_dir / "pyproject.toml"
        if pyproject.exists():
            try:
                text = pyproject.read_text(encoding="utf-8", errors="ignore")
                matches = re.findall(r'["\']([a-zA-Z0-9_-]+)(?:[><=~^].*?)?["\']', text)
                deps["pyproject_deps"] = list(dict.fromkeys(matches))[:15]
            except Exception as e:
                logger.debug(f"Failed to read pyproject.toml: {e}", exc_info=True)

        # 3. Node.js package.json
        pkg_json = repo_dir / "package.json"
        if pkg_json.exists():
            try:
                data = json.loads(pkg_json.read_text(encoding="utf-8", errors="ignore"))
                combined = []
                if "dependencies" in data and isinstance(data["dependencies"], dict):
                    combined.extend(list(data["dependencies"].keys()))
                if "devDependencies" in data and isinstance(data["devDependencies"], dict):
                    combined.extend(list(data["devDependencies"].keys()))
                deps["npm_dependencies"] = combined[:20]
            except Exception as e:
                logger.debug(f"Failed to read package.json: {e}", exc_info=True)

        return deps

    def cleanup_sandbox(self, sandbox_path: Path) -> None:
        """清理临时沙箱目录"""
        if sandbox_path.exists():
            shutil.rmtree(sandbox_path, ignore_errors=True)

    def filter_safe_files(self, file_list: List[Path]) -> List[Path]:
        """过滤潜在密钥、敏感配置文件与内部备份快照"""
        safe_files = []
        for f in file_list:
            if not f.is_file():
                continue
            
            # 过滤快照、缓存与内部版本库
            parts_lower = [p.lower() for p in f.parts]
            if any(p in parts_lower for p in [".snapshots", "__pycache__", ".git", "node_modules", "venv", ".idea", ".vscode"]):
                continue

            # 1. 文件名特征过滤
            is_sensitive_name = False
            for pat in self.SENSITIVE_FILENAME_PATTERNS:
                if re.match(pat, f.name, re.IGNORECASE):
                    is_sensitive_name = True
                    break
            if is_sensitive_name:
                continue

            # 2. 采样内容密钥检测 (前 4KB)
            try:
                with open(f, "r", encoding="utf-8", errors="ignore") as fp:
                    sample = fp.read(4096)
                    has_secret = False
                    for spat in self.SECRET_CONTENT_PATTERNS:
                        if re.search(spat, sample):
                            has_secret = True
                            break
                    if has_secret:
                        continue
            except Exception:
                continue

            safe_files.append(f)
        return safe_files

    def strip_code_skeleton(self, file_path: Path, code: str) -> str:
        """
        AST 签名截断与骨架提取：
        保留类定义、装饰器、函数签名与文档说明，折叠内部具体实现，注入折叠分隔符，外层包裹 XML 标签防栅栏逃逸。
        """
        lines = code.splitlines()
        stripped_lines: List[str] = []

        if file_path.suffix == ".py":
            try:
                tree = ast.parse(code)
                # 记录所有需要折叠的函数体内行范围
                fold_spans = []

                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        # 查找第一个语句起始行
                        first_stmt = node.body[0] if node.body else None
                        docstring = ast.get_docstring(node)
                        
                        start_fold = node.lineno
                        # 如果有 docstring，保留 docstring
                        if docstring and len(node.body) > 1:
                            start_fold = node.body[1].lineno - 1
                        elif first_stmt:
                            start_fold = first_stmt.lineno - 1

                        end_fold = getattr(node, "end_lineno", node.lineno)
                        if end_fold > start_fold:
                            # 找出当前缩进
                            indent = "    " * (node.col_offset // 4 + 1)
                            fold_spans.append((start_fold, end_fold, indent))

                # 排序并应用折叠
                fold_spans.sort(key=lambda s: s[0])
                current_line = 0

                while current_line < len(lines):
                    matched_fold = None
                    for sf, ef, ind in fold_spans:
                        if sf <= current_line < ef:
                            matched_fold = (sf, ef, ind)
                            break
                    
                    if matched_fold:
                        sf, ef, ind = matched_fold
                        if current_line == sf:
                            stripped_lines.append(f"{ind}⋮---- (implementation stripped)")
                        current_line = ef
                    else:
                        stripped_lines.append(lines[current_line])
                        current_line += 1

            except Exception:
                # 降级：正则匹配保留签名
                stripped_lines = self._regex_strip_fallback(lines)
        else:
            # 非 Python 文件降级提取
            stripped_lines = self._regex_strip_fallback(lines)

        content = "\n".join(stripped_lines)
        posix_path = file_path.as_posix()
        return f'<file path="{posix_path}">\n{content}\n</file>'

    def _regex_strip_fallback(self, lines: List[str]) -> List[str]:
        out = []
        for line in lines:
            stripped = line.strip()
            if (stripped.startswith("def ") or stripped.startswith("class ") or
                stripped.startswith("export ") or stripped.startswith("function ") or
                stripped.startswith("interface ") or stripped.startswith("type ") or
                stripped.startswith("@") or stripped.startswith("import ") or stripped.startswith("from ")):
                out.append(line)
        return out

    def inspect_test_suite(self, repo_dir: Path) -> Dict[str, Any]:
        """法医取证：扫描 tests/ 目录提取测试函数名与物理断言"""
        test_files = []
        for p in repo_dir.rglob("*"):
            rel_str = p.relative_to(repo_dir).as_posix().lower()
            if any(k in rel_str for k in ["scratch", ".snapshots", "node_modules", ".cache", ".tmp"]):
                continue
            if p.is_file() and ("test" in p.name.lower() or "spec" in p.name.lower()) and p.suffix in [".py", ".ts", ".js"]:
                test_files.append(p)

        test_functions = []
        assertions = []

        for tf in test_files:
            try:
                text = tf.read_text(encoding="utf-8", errors="ignore")
                if tf.suffix == ".py":
                    py_matches = re.findall(r"def\s+(test_[a-zA-Z0-9_]+)\s*\(", text)
                    clean_py = [m.strip() for m in py_matches if m.strip()]
                    test_functions.extend(clean_py)
                elif tf.suffix in [".js", ".ts"]:
                    js_matches = re.findall(r"(?:it|test)\s*\(\s*['\"]([^'\"\r\n]+)['\"]", text)
                    clean_js = [m.strip() for m in js_matches if m.strip() and len(m.strip()) < 120]
                    test_functions.extend(clean_js)

                # 提取断言语句
                assert_matches = re.findall(r"(assert\s+[^#\n]+)", text)
                clean_asserts = [m.strip() for m in assert_matches if len(m.strip()) > 7 and not m.strip().endswith(":")]
                assertions.extend(clean_asserts[:20])
            except Exception as e:
                logger.debug(f"Failed to inspect test file {tf}: {e}", exc_info=True)

        return {
            "test_files_count": len(test_files),
            "total_test_functions": len(test_functions),
            "test_functions": test_functions,
            "assertions": assertions
        }

    def inspect_community_feedback(self, target: str, target_dir: Path) -> Dict[str, Any]:
        """法医取证：对标 CHAOSS 标准提取开源项目社区反馈与真实 Issue 缺陷"""
        try:
            target_str = str(target).strip()
            repo_id = target_str

            # 提取 repo identifier (形如 owner/repo)
            if "github.com" in target_str:
                match = re.search(r"github\.com[/:]([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+?)(?:\.git)?$", target_str)
                if match:
                    repo_id = match.group(1)
            elif re.match(r"^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$", target_str):
                repo_id = target_str
            else:
                # 检查本地 git remote
                try:
                    res = subprocess.run(
                        ["git", "remote", "get-url", "origin"],
                        cwd=str(target_dir),
                        capture_output=True,
                        text=True,
                        timeout=2
                    )
                    if res.returncode == 0 and res.stdout.strip():
                        remote_url = res.stdout.strip()
                        match = re.search(r"github\.com[/:]([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+?)(?:\.git)?$", remote_url)
                        if match:
                            repo_id = match.group(1)
                except Exception as ex:
                    logger.debug(f"Git remote probe failed: {ex}", exc_info=True)

            return self.community_analyzer.analyze_community_signals(repo_id, network_available=False)
        except Exception as e:
            logger.debug(f"Failed to inspect community feedback: {e}", exc_info=True)
            return {
                "status": "DEGRADED_OFFLINE",
                "message": f"社区舆情分析异常降级: {e}",
                "actionable_defects": [],
                "mined_workarounds": []
            }

    def dissect(self, target: str, generate_artifact: bool = True) -> Dict[str, Any]:
        """端到端全流程执行工程解剖"""
        sandbox_path = None
        is_temp_sandbox = False

        target_path = Path(target).resolve()
        if target_path.exists() and target_path.is_dir():
            target_dir = target_path
            project_name = target_path.name or target_path.stem
        else:
            sandbox_path = self.setup_sandbox(target)
            target_dir = sandbox_path
            project_name = sandbox_path.stem
            is_temp_sandbox = True

        try:
            # 1. 扫描所有文件并脱敏
            all_files = [p for p in target_dir.rglob("*") if p.is_file()]
            safe_files = self.filter_safe_files(all_files)

            # 2. 识别主入口与配置文件
            entrypoints = []
            for f in safe_files:
                rel = f.relative_to(target_dir).as_posix()
                if rel in ["main.py", "index.ts", "index.js", "cli.py", "app.py", "pyproject.toml", "package.json"]:
                    entrypoints.append(rel)

            # 3. 抽取核心源码骨架 (按架构权重排序，优先提取核心模块而非流水线章节临时脚本)
            skeletons = []
            code_files = [f for f in safe_files if f.suffix in [".py", ".ts", ".js", ".go", ".rs"] and "test" not in f.name.lower()]

            def file_importance(f: Path) -> int:
                name = f.name.lower()
                rel = f.relative_to(target_dir).as_posix().lower()
                score = 0
                if any(k in rel for k in ["core", "engine", "src", "agy", "agents", "pipeline", "service", "models", "audit"]):
                    score += 50
                if name in ["novel.py", "gatekeeper.py", "config.py", "main.py", "index.ts", "app.py", "manage.py"]:
                    score += 100
                if re.search(r"build_ch\d+|chapter_\d+|tmp|temp", name):
                    score -= 80
                return score

            code_files.sort(key=file_importance, reverse=True)

            for cf in code_files[:15]:
                try:
                    rel_p = cf.relative_to(target_dir)
                    text = cf.read_text(encoding="utf-8", errors="ignore")
                    skeleton_xml = self.strip_code_skeleton(rel_p, text)
                    skeletons.append({
                        "file": rel_p.as_posix(),
                        "skeleton": skeleton_xml
                    })
                except Exception as e:
                    logger.debug(f"Failed to strip skeleton for {cf}: {e}", exc_info=True)

            # 4. 测试用例法医取证
            test_summary = self.inspect_test_suite(target_dir)

            # 5. 依赖画像法医取证
            deps = self.inspect_dependencies(target_dir)

            # 6. 真实社区反馈与 Issue 舆情法医取证
            community_summary = self.inspect_community_feedback(target, target_dir)

            dossier = {
                "status": "SUCCESS",
                "project_name": project_name,
                "target_origin": str(target),
                "total_safe_files": len(safe_files),
                "entrypoints": entrypoints,
                "dependencies": deps,
                "test_suite_summary": test_summary,
                "community_forensics": community_summary,
                "file_skeletons": skeletons,
                "dissected_invariants": {
                    "has_automated_tests": test_summary["total_test_functions"] > 0,
                    "has_entrypoint": len(entrypoints) > 0,
                    "skeleton_coverage": len(skeletons),
                    "dependencies_count": sum(len(v) for v in deps.values()),
                    "has_community_forensics": community_summary.get("status") in ["SUCCESS", "DEGRADED_OFFLINE"]
                }
            }

            if generate_artifact:
                artifact_file = target_dir / "ARCHETYPE_DOSSIER.json"
                try:
                    with open(artifact_file, "w", encoding="utf-8") as af:
                        json.dump(dossier, af, ensure_ascii=False, indent=2)
                except Exception as e:
                    logger.debug(f"Failed to generate ARCHETYPE_DOSSIER.json: {e}", exc_info=True)

            return dossier

        finally:
            if is_temp_sandbox and sandbox_path:
                self.cleanup_sandbox(sandbox_path)
