# -*- coding: utf-8 -*-
"""
agy_builder/skills_inheritance.py
SPEC-35: 跨工程技能继承脚手架 (Cross-Project Skills Inheritance & Zero-Pollution Scaffold)
解决“全局技能防污染”与“跨工程代码重复拷贝”的矛盾：
1. 允许业务工程通过 .agents/skills.json 声明继承母港或通用基础技能目录；
2. 支持 include_only 白名单与 exclude 黑名单精准控制注入范围；
3. 本工程私有技能 (.agents/skills/*) 具备最高优先级，覆盖继承技能；
4. 杜绝直接向 ~/.gemini/config/skills/ 倒垃圾，实现环境零污染。
"""
import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, field

logger = logging.getLogger("skills_inheritance")


@dataclass
class SkillsConfig:
    version: str = "1.0"
    inherits: List[str] = field(default_factory=list)
    include_only: List[str] = field(default_factory=list)
    exclude: List[str] = field(default_factory=list)
    private_skills_dir: str = ".agents/skills"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "inherits": self.inherits,
            "include_only": self.include_only,
            "exclude": self.exclude,
            "private_skills_dir": self.private_skills_dir,
        }


def generate_skills_config(
    inherits: Optional[List[str]] = None,
    include_only: Optional[List[str]] = None,
    exclude: Optional[List[str]] = None,
    private_skills_dir: str = ".agents/skills",
    target_file: Optional[Union[str, Path]] = None
) -> Dict[str, Any]:
    """生成符合 SPEC-35 规约的 .agents/skills.json 配置，并可选写入物理文件"""
    cfg = SkillsConfig(
        version="1.0",
        inherits=inherits or [],
        include_only=include_only or [],
        exclude=exclude or [],
        private_skills_dir=private_skills_dir
    )
    data = cfg.to_dict()

    if target_file:
        target_path = Path(target_file).resolve()
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    return data


def parse_skills_config(config_source: Union[str, Path, Dict[str, Any]]) -> Dict[str, Any]:
    """解析 skills.json 文件或字典载荷"""
    if isinstance(config_source, dict):
        return config_source

    p = Path(config_source).resolve()
    if not p.exists() or not p.is_file():
        return {
            "version": "1.0",
            "inherits": [],
            "include_only": [],
            "exclude": [],
            "private_skills_dir": ".agents/skills"
        }

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"version": "1.0", "inherits": [], "include_only": [], "exclude": []}
        return data
    except Exception as e:
        logger.debug("解析 skills.json 异常 [%s]: %s", p, e)
        return {"version": "1.0", "inherits": [], "include_only": [], "exclude": []}


def validate_skills_config(
    config: Dict[str, Any],
    project_root: Optional[Union[str, Path]] = None
) -> Dict[str, Any]:
    """
    校验 skills.json 配置的合法性与路径存在性:
    - 检查 inherits 中的每个路径物理存在；
    - 检查 include_only 与 exclude 格式合规性。
    """
    errors: List[str] = []
    root_path = Path(project_root).resolve() if project_root else Path.cwd().resolve()

    inherits = config.get("inherits", [])
    if not isinstance(inherits, list):
        errors.append("inherits 字段必须为列表 (List[str])")
    else:
        for p_str in inherits:
            p = Path(p_str)
            if not p.is_absolute():
                p = root_path / p
            if not p.exists():
                errors.append(f"继承路径不存在: '{p_str}' (解析路径: {p})")

    include_only = config.get("include_only", [])
    if not isinstance(include_only, list):
        errors.append("include_only 字段必须为列表 (List[str])")

    exclude = config.get("exclude", [])
    if not isinstance(exclude, list):
        errors.append("exclude 字段必须为列表 (List[str])")

    return {
        "is_valid": len(errors) == 0,
        "errors": errors
    }


def resolve_inherited_skills(
    project_root: Union[str, Path],
    config_file: Optional[Union[str, Path]] = None
) -> Dict[str, Path]:
    """
    解析工程最终就绪的全部可用技能路径映射:
    1. 优先扫描业务工程私有技能目录 (.agents/skills/*)，私有技能独占优先级；
    2. 读取 .agents/skills.json 声明的继承源；
    3. 依据 include_only 白名单与 exclude 黑名单过滤，无损挂载继承技能。
    返回值: {技能名称: 技能目录物理 Path}
    """
    proj = Path(project_root).resolve()
    resolved: Dict[str, Path] = {}

    # 1. 挂载私有技能 (最高优先级)
    private_dir = proj / ".agents" / "skills"
    if private_dir.exists() and private_dir.is_dir():
        for skill_dir in sorted(private_dir.iterdir()):
            if skill_dir.is_dir() and (skill_dir / "SKILL.md").exists():
                resolved[skill_dir.name] = skill_dir

    # 2. 读取 skills.json 继承声明
    cfg_path = Path(config_file).resolve() if config_file else (proj / ".agents" / "skills.json")
    if not cfg_path.exists():
        return resolved

    cfg = parse_skills_config(cfg_path)
    inherits = cfg.get("inherits", [])
    include_only = set(cfg.get("include_only", []))
    exclude = set(cfg.get("exclude", []))

    for source_str in inherits:
        source_p = Path(source_str)
        if not source_p.is_absolute():
            source_p = proj / source_p
        if not source_p.exists() or not source_p.is_dir():
            continue

        for item in sorted(source_p.iterdir()):
            if not item.is_dir():
                continue
            skill_name = item.name
            if not (item / "SKILL.md").exists():
                continue

            # 黑名单过滤
            if skill_name in exclude:
                continue

            # 白名单过滤
            if include_only and skill_name not in include_only:
                continue

            # 若本工程已有同名私有技能，保留私有技能，不覆盖
            if skill_name not in resolved:
                resolved[skill_name] = item

    return resolved


class SkillsInheritanceManager:
    """包装类以提供高内聚面向对象接口"""

    def __init__(self, project_root: Union[str, Path]):
        self.project_root = Path(project_root).resolve()

    def generate_config(
        self,
        inherits: Optional[List[str]] = None,
        include_only: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        target_file = self.project_root / ".agents" / "skills.json"
        return generate_skills_config(
            inherits=inherits,
            include_only=include_only,
            exclude=exclude,
            target_file=target_file
        )

    def validate_config(self) -> Dict[str, Any]:
        cfg_file = self.project_root / ".agents" / "skills.json"
        cfg = parse_skills_config(cfg_file)
        return validate_skills_config(cfg, project_root=self.project_root)

    def resolve_skills(self) -> Dict[str, Path]:
        return resolve_inherited_skills(project_root=self.project_root)
