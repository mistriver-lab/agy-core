"""Regression tests for the 3-tier architecture examples and docs/specs index."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import SimpleNamespace

from agy_builder.global_hook_engine import _resolve_z_axis_runtime_cfg, load_hook_policy
from agy_builder.plugin_contract import validate_cli_plugin, validate_template_plugin

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_module_from_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_layer2_minimal_cli_and_template_plugins_match_contract(tmp_path: Path):
    plugin_dir = REPO_ROOT / "examples" / "minimal_plugin"
    cli_mod = _load_module_from_path("example_cli_plugin", plugin_dir / "my_agy_plugin.py")
    tpl_mod = _load_module_from_path("example_tpl_plugin", plugin_dir / "my_agy_template.py")

    assert validate_cli_plugin(cli_mod) == []
    assert validate_template_plugin(tpl_mod) == []

    fake_gen = SimpleNamespace(target_dir=tmp_path, project_name="SampleApp")
    created = tpl_mod.generate_sources(fake_gen)
    assert len(created) == 1
    assert Path(created[0]).is_file()
    html = tpl_mod.generate_dashboard(fake_gen)
    assert "SampleApp" in html


def test_layer3_thin_app_hook_policy_is_honored_by_engine():
    thin_app_dir = REPO_ROOT / "examples" / "thin_app"
    policy = load_hook_policy(thin_app_dir)

    assert "z_axis" in policy
    assert "z_axis_gate" not in policy
    enabled, line_limit, repeat_limit, _ = _resolve_z_axis_runtime_cfg(policy)
    assert enabled is True
    assert line_limit == 500
    assert repeat_limit == 3

    must_read = policy.get("session_start", {}).get("must_read", [])
    assert "STATE.md" in must_read
    assert "app.py" in must_read


def test_docs_specs_readme_has_no_broken_local_links():
    specs_readme = REPO_ROOT / "docs" / "specs" / "README.md"
    content = specs_readme.read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)#]+)\)", content)
    assert links, "docs/specs/README.md should list spec links"

    missing = []
    for raw_link in links:
        if raw_link.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = (specs_readme.parent / raw_link).resolve()
        if not resolved.exists():
            missing.append(raw_link)
    assert missing == [], f"Broken links in docs/specs/README.md: {missing}"
