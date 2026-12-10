"""
Template Sync Engine (全域母版增量同步器 / SPEC-27)
基于开源 Copier (9.19.1) 核心与 Git 3-way merge 算法，实现脚手架母版规则与骨架向全域业务 App 的无损增量同步。

核心职责:
1. 自动装配母版 (ensure_template_ready): 注入 copier.yaml 与答案基线，自动建立 Git 演进锚点;
2. 存量工程自动纳管 (adopt_project): 为存量业务 App 补充演进锚点 (.copier-answers.yml);
3. 快照防御与无损增量同步 (sync_project): 执行前置物理快照，通过 quiet=True, conflict="inline" 非阻塞合入;
4. 冲突探测与测试对撞: 自动扫描合并冲突，就地运行冒烟测试核验真实健康度;
5. 全域舰队巡航同步 (sync_fleet): 一键批量巡检并无损升级桌面所有独立应用。
"""
from __future__ import annotations

import os
import re
import sys
import json
import time
import shutil
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Union, Tuple

from agy_builder.substrate_paths import SubstratePaths
from agy_builder.snapshot_manager import SnapshotManager

logger = logging.getLogger(__name__)

_paths = SubstratePaths()

DEFAULT_TEMPLATE_NAME = "反重力标准空白工程模板"
ANSWERS_FILENAME = ".copier-answers.yml"
ANSWERS_JINJA_FILENAME = "{{ _copier_conf.answers_file }}.jinja"

STANDARD_COPIER_YAML = """# 反重力空白工程模板 Copier 演进配置 (SPEC-27)
_min_copier_version: "9.0.0"
_answers_file: ".copier-answers.yml"
_exclude:
  - ".git"
  - ".git/*"
  - ".snapshots"
  - ".snapshots/*"
  - ".agents/.snapshots"
  - ".agents/.snapshots/*"
  - "__pycache__"
  - "*.pyc"
  - ".pytest_cache"
  - ".pytest_cache/*"
  - "data/*"

project_name:
  type: str
  help: "工程业务名称"
  default: "反重力业务应用"
"""

ANSWERS_JINJA_CONTENT = "{{ _copier_answers|to_nice_yaml -}}\n"


class TemplateSyncEngine:
    """全域母版增量同步引擎"""

    def __init__(
        self,
        template_path: Optional[Union[str, Path]] = None,
        fleet_dir: Optional[Union[str, Path]] = None
    ) -> None:
        self.fleet_dir = Path(fleet_dir).resolve() if fleet_dir else _paths.desktop_dir
        if template_path:
            self.template_path = Path(template_path).resolve()
        else:
            self.template_path = (self.fleet_dir / DEFAULT_TEMPLATE_NAME).resolve()

    @staticmethod
    def is_copier_installed() -> bool:
        """检查环境中是否已安装 copier 库 (零导入开销)"""
        import importlib.util
        return importlib.util.find_spec("copier") is not None

    @staticmethod
    def _run_git_cmd(cwd: Path, args: List[str]) -> Tuple[int, str]:
        """安全执行本地 Git 命令"""
        try:
            cmd = ["git", "-c", "user.name=AGY-OS", "-c", "user.email=agy@local"] + args
            res = subprocess.run(
                cmd,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=30,
            )
            return res.returncode, res.stdout.strip()
        except Exception as e:
            logger.debug("Git 命令执行异常 [%s]: %s", " ".join(args), e)
            return -1, str(e)

    def ensure_template_ready(self, auto_commit: bool = True) -> Dict[str, Any]:
        """
        确保母版模板具备 Copier 所需的基线元数据与 Git 提交锚点。
        """
        if not self.template_path.exists() or not self.template_path.is_dir():
            return {
                "success": False,
                "error": f"母版模板目录不存在: {self.template_path}"
            }

        actions_taken = []

        # 1. 检查并注入 copier.yaml
        yaml_path = self.template_path / "copier.yaml"
        yml_path = self.template_path / "copier.yml"
        if not yaml_path.exists() and not yml_path.exists():
            yaml_path.write_text(STANDARD_COPIER_YAML, encoding="utf-8")
            actions_taken.append("created_copier_yaml")

        # 2. 检查并注入 {{ _copier_conf.answers_file }}.jinja
        ans_jinja = self.template_path / ANSWERS_JINJA_FILENAME
        if not ans_jinja.exists():
            ans_jinja.write_text(ANSWERS_JINJA_CONTENT, encoding="utf-8")
            actions_taken.append("created_answers_jinja")

        # 3. 检查 Git 仓库状态
        git_dir = self.template_path / ".git"
        if not git_dir.exists():
            code, _ = self._run_git_cmd(self.template_path, ["init"])
            if code == 0:
                actions_taken.append("git_init")

        # 4. 自动提交新生成的元数据并打 tag (若无 tag)
        if auto_commit:
            # 检查是否有未提交变更
            _, status_out = self._run_git_cmd(self.template_path, ["status", "--porcelain"])
            if status_out:
                self._run_git_cmd(self.template_path, ["add", "-A"])
                self._run_git_cmd(
                    self.template_path,
                    ["commit", "-m", "chore(spec-27): arm template with copier metadata"]
                )
                actions_taken.append("git_committed")

            # 检查是否有 tag
            _, tag_out = self._run_git_cmd(self.template_path, ["tag"])
            if not tag_out:
                self._run_git_cmd(self.template_path, ["tag", "v1.0.0"])
                actions_taken.append("created_initial_tag_v1.0.0")

        return {
            "success": True,
            "template_path": str(self.template_path),
            "actions_taken": actions_taken
        }

    def is_adopted(self, project_path: Union[str, Path]) -> bool:
        """检查目标工程是否已接入 Copier 纳管"""
        p = Path(project_path).resolve()
        return (p / ANSWERS_FILENAME).exists()

    def adopt_project(
        self,
        project_path: Union[str, Path],
        project_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        为尚未接入 Copier 的存量应用补充演进锚点文件 (.copier-answers.yml)，
        使其后续能够享受 run_update 增量演进。
        """
        p = Path(project_path).resolve()
        if not p.exists() or not p.is_dir():
            return {"success": False, "error": f"项目目录不存在: {p}"}

        p_name = project_name or p.name

        # 确保项目有 git 管理
        git_dir = p / ".git"
        if not git_dir.exists():
            self._run_git_cmd(p, ["init"])
            self._run_git_cmd(p, ["add", "-A"])
            self._run_git_cmd(p, ["commit", "-m", "chore: initial commit before adopting template"])

        # 生成初始 answers 文件
        answers_path = p / ANSWERS_FILENAME
        if not answers_path.exists():
            template_str = str(self.template_path).replace("\\", "/")
            code, tag_out = self._run_git_cmd(self.template_path, ["describe", "--tags", "--abbrev=0"])
            if code == 0 and tag_out.strip():
                commit_ref = tag_out.strip()
            else:
                _, head_out = self._run_git_cmd(self.template_path, ["rev-parse", "HEAD"])
                commit_ref = head_out.strip() or "HEAD"
            answers_content = (
                f"# Changes here will be overwritten by Copier; do NOT edit manually\n"
                f"_commit: {json.dumps(commit_ref, ensure_ascii=False)}\n"
                f"_src_path: {json.dumps(template_str, ensure_ascii=False)}\n"
                f"project_name: {json.dumps(p_name, ensure_ascii=False)}\n"
            )
            answers_path.write_text(answers_content, encoding="utf-8")
            self._run_git_cmd(p, ["add", ANSWERS_FILENAME])
            self._run_git_cmd(p, ["commit", "-m", "chore(spec-27): adopt template sync baseline"])

        return {
            "success": True,
            "project_path": str(p),
            "answers_file": str(answers_path),
            "adopted": True
        }

    def scan_conflicts(self, project_path: Path) -> List[str]:
        """扫描项目内部是否存在未解决的 Git 冲突标记 (<<<<<<<)"""
        conflicts = []
        exclude_dirs = {".git", ".snapshots", ".pytest_cache", "__pycache__", "venv", ".venv", "node_modules", "memory"}
        for root, dirs, files in os.walk(str(project_path)):
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            for file in files:
                ext = Path(file).suffix.lower()
                if ext in [".py", ".md", ".json", ".yaml", ".yml", ".txt", ".toml", ".ini"]:
                    f_path = Path(root) / file
                    try:
                        content = f_path.read_text(encoding="utf-8", errors="ignore")
                        if "<<<<<<<" in content and ">>>>>>>" in content:
                            rel_path = f_path.relative_to(project_path)
                            conflicts.append(str(rel_path).replace("\\", "/"))
                    except Exception as e:
                        logger.debug("扫描冲突文件失败 [%s]: %s", file, e)
        return conflicts

    def sync_project(
        self,
        project_path: Union[str, Path],
        dry_run: bool = False,
        run_smoke: bool = True
    ) -> Dict[str, Any]:
        """
        对指定应用执行前置快照、增量规则升级与冒烟回归测试
        """
        p = Path(project_path).resolve()
        if not p.exists() or not p.is_dir():
            return {"success": False, "error": f"目标工程不存在: {p}"}

        if not self.is_copier_installed():
            return {
                "success": False,
                "error": "未检测到 copier 库，请先在终端运行 pip install copier"
            }

        # 1. 确保母版已装配
        prep_res = self.ensure_template_ready()
        if not prep_res["success"]:
            return prep_res

        # 2. 检查并纳管目标工程
        if not self.is_adopted(p):
            adopt_res = self.adopt_project(p)
            if not adopt_res["success"]:
                return adopt_res

        # 3. 抓取前置安全快照
        snapshot_id = None
        if not dry_run:
            try:
                snap_res = SnapshotManager.create_snapshot(
                    project_path=str(p),
                    description="Pre-sync snapshot before copier update (SPEC-27)",
                    trigger="auto"
                )
                snapshot_id = snap_res.get("snapshot_id")
            except Exception as e:
                logger.debug("创建前置快照异常: %s", e)

        if dry_run:
            return {
                "success": True,
                "project_name": p.name,
                "dry_run": True,
                "snapshot_id": "dry_run_skipped",
                "message": f"预演模式: 目标应用 {p.name} 已就绪，可无损执行增量同步"
            }

        # 4. 自动提交下游未保存的草稿变更（确保工作区 clean，以便 Copier 3-way merge 顺畅运行）
        if not dry_run:
            _, status_out = self._run_git_cmd(p, ["status", "--porcelain"])
            if status_out:
                self._run_git_cmd(p, ["add", "-A"])
                self._run_git_cmd(
                    p,
                    ["commit", "-m", "chore(spec-27): auto commit working state before template sync"]
                )

        # 5. 执行 Copier run_update
        start_time = time.time()
        try:
            import copier
            copier.run_update(
                dst_path=str(p),
                defaults=True,
                overwrite=True,
                quiet=True,
                conflict="inline"
            )
            update_duration_ms = round((time.time() - start_time) * 1000, 2)
        except Exception as e:
            logger.debug("Copier run_update 执行异常 [%s]: %s", p.name, e)
            return {
                "success": False,
                "project_name": p.name,
                "snapshot_id": snapshot_id,
                "error": f"run_update 失败: {e}"
            }

        # 5. 扫描冲突
        conflicts = self.scan_conflicts(p)

        # 6. 运行冒烟测试对撞 (若存在)
        smoke_passed = True
        smoke_details = "未配置冒烟测试或已跳过"
        if run_smoke:
            smoke_file = p / "tests" / "test_smoke.py"
            if smoke_file.exists():
                try:
                    res = subprocess.run(
                        [sys.executable, "-m", "pytest", str(smoke_file), "-q"],
                        cwd=str(p),
                        capture_output=True,
                        text=True,
                        timeout=30.0,
                        check=False
                    )
                    smoke_passed = (res.returncode == 0)
                    smoke_details = "PASS" if smoke_passed else f"FAILED: {res.stdout[:100]}"
                except Exception as e:
                    logger.debug("冒烟测试执行异常 [%s]: %s", p.name, e)
                    smoke_passed = False
                    smoke_details = f"ERROR: {e}"

        return {
            "success": (len(conflicts) == 0 and smoke_passed),
            "project_name": p.name,
            "project_path": str(p),
            "snapshot_id": snapshot_id,
            "duration_ms": update_duration_ms,
            "conflicts_count": len(conflicts),
            "conflicts": conflicts,
            "smoke_passed": smoke_passed,
            "smoke_details": smoke_details
        }

    def sync_fleet(
        self,
        fleet_dir: Optional[Union[str, Path]] = None,
        dry_run: bool = False,
        skip_template: bool = True
    ) -> Dict[str, Any]:
        """
        全域扫描并批量增量升级所有桌面业务应用
        """
        target_fleet = Path(fleet_dir).resolve() if fleet_dir else self.fleet_dir
        if not target_fleet.exists() or not target_fleet.is_dir():
            return {"success": False, "error": f"舰队目录不存在: {target_fleet}"}

        apps_scanned = 0
        success_apps = []
        conflict_apps = []
        failed_apps = []

        template_name = self.template_path.name

        for child in sorted(target_fleet.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if skip_template and child.name == template_name:
                continue

            # 仅识别具备反重力工程特征的目录
            has_agy = (
                (child / "STATE.md").exists()
                or (child / ".agents").exists()
                or (child / "manage.py").exists()
                or (child / ANSWERS_FILENAME).exists()
            )
            if not has_agy:
                continue

            apps_scanned += 1
            res = self.sync_project(child, dry_run=dry_run)
            if res.get("success"):
                success_apps.append({
                    "name": child.name,
                    "duration_ms": res.get("duration_ms", 0),
                    "snapshot_id": res.get("snapshot_id")
                })
            elif res.get("conflicts_count", 0) > 0:
                conflict_apps.append({
                    "name": child.name,
                    "conflicts": res.get("conflicts", []),
                    "snapshot_id": res.get("snapshot_id")
                })
            else:
                failed_apps.append({
                    "name": child.name,
                    "error": res.get("error", "未知错误"),
                    "snapshot_id": res.get("snapshot_id")
                })

        return {
            "success": (len(failed_apps) == 0 and len(conflict_apps) == 0),
            "fleet_dir": str(target_fleet),
            "apps_scanned": apps_scanned,
            "success_count": len(success_apps),
            "conflict_count": len(conflict_apps),
            "failed_count": len(failed_apps),
            "success_apps": success_apps,
            "conflict_apps": conflict_apps,
            "failed_apps": failed_apps
        }
