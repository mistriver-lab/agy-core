"""
Antigravity 2.0 & Gemini Project Builder - Models
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from .substrate_paths import default_desktop_dir

@dataclass
class MCPServerConfig:
    name: str
    command: str = ""
    args: List[str] = field(default_factory=list)
    server_url: str = ""
    env: Dict[str, str] = field(default_factory=dict)
    description: str = ""

@dataclass
class SkillConfig:
    id: str
    name: str
    description: str
    category: str
    files: Dict[str, str] = field(default_factory=dict)

@dataclass
class RuleConfig:
    id: str
    title: str
    trigger: str  # "always_on" | "model_decision" | "glob" | "manual"
    content: str
    description: str = ""
    globs: str = ""

@dataclass
class SubagentConfig:
    name: str
    role: str
    model: str  # "pro" | "flash" | "flash_lite" | "inherit"
    system_prompt: str
    capabilities: List[str] = field(default_factory=list)

@dataclass
class ProjectTemplate:
    id: str
    title: str
    description: str
    category: str
    default_skills: List[str]
    default_rules: List[str]
    default_mcp: List[str]
    suggested_models: Dict[str, str]  # e.g. {"master": "pro", "worker": "flash"}
    extra_files: Dict[str, str] = field(default_factory=dict)

@dataclass
class ProjectBuildConfig:
    project_name: str
    output_dir: str = field(default_factory=lambda: str(default_desktop_dir()))
    template_id: str = "universal-agent-starter"
    selected_skills: List[str] = field(default_factory=list)
    selected_mcp: List[str] = field(default_factory=list)
    gemini_model: str = "Gemini 3.8 / 3.7 Flash (Adaptive Thinking)"
    flash_subagents_enabled: bool = True
    enable_planning_mode: bool = True
    enable_artifacts_rendering: bool = True
    enable_generative_ui: bool = True
    enable_git_init: bool = True
    enable_security_hooks: bool = True
    auto_verify: bool = True
    auto_heal: bool = True
    author: str = "Antigravity Developer"
    description: str = "A modern Antigravity 2.11 & Gemini 3.8/3.7 empowered workspace"
    github_references: List[Dict[str, Any]] = field(default_factory=list)

@dataclass
class TemplateManifest:
    """模板元数据指纹清单 (对标 Copier / Cruft 机制，防止模板漂移)"""
    schema_version: str = "2.14.0"
    builder_version: str = "2.14.0"
    template_id: str = "universal-agent-starter"
    template_version: str = "2.14.0"
    active_model: str = "Gemini 3.8 Flash (High)"
    installed_skills: List[str] = field(default_factory=list)
    installed_mcp: List[str] = field(default_factory=list)
    created_at: str = ""
    last_synced_at: str = ""
