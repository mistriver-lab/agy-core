from pathlib import Path

from agy_builder.embedded_manager import get_antigravityignore_content
from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.models import ProjectBuildConfig
from agy_builder.upgrader import ProjectUpgrader



import pytest
pytestmark = pytest.mark.fleet
def test_generator_creates_antigravityignore(tmp_path: Path):
    cfg = ProjectBuildConfig(
        project_name="demo-ignore-app",
        description="demo app",
        output_dir=str(tmp_path),
    )
    gen = AntigravityProjectGenerator(cfg)
    gen.generate()

    ignore_path = tmp_path / "demo-ignore-app" / ".antigravityignore"
    assert ignore_path.is_file()
    content = ignore_path.read_text(encoding="utf-8")
    assert ".venv/" in content
    assert "__pycache__/" in content
    assert "node_modules/" in content
    assert "artifacts/" in content
    assert content == get_antigravityignore_content()


def test_sync_desktop_antigravityignore_dry_run_and_apply(tmp_path: Path):
    # Managed projects
    app_state = tmp_path / "app-state-only"
    app_state.mkdir()
    (app_state / "STATE.md").write_text("# STATE\n", encoding="utf-8")

    app_agents = tmp_path / "app-agents-only"
    (app_agents / ".agents").mkdir(parents=True)

    # Existing custom .antigravityignore must NEVER be overwritten
    app_custom = tmp_path / "app-custom"
    app_custom.mkdir()
    (app_custom / "STATE.md").write_text("# STATE\n", encoding="utf-8")
    custom_ignore = app_custom / ".antigravityignore"
    custom_ignore.write_text("# custom rule\nsecret_dir/\n", encoding="utf-8")

    # Excluded or non-managed directories
    agy_os = tmp_path / "AGY-OS"
    agy_os.mkdir()
    (agy_os / "STATE.md").write_text("# STATE\n", encoding="utf-8")

    plain_dir = tmp_path / "random-folder"
    plain_dir.mkdir()

    # 1. Dry run should not write any files
    dry_res = ProjectUpgrader.sync_desktop_antigravityignore(str(tmp_path), dry_run=True)
    assert dry_res["status"] == "completed"
    assert dry_res["would_create_count"] == 2
    assert dry_res["already_exists_count"] == 1
    assert dry_res["failed_count"] == 0
    assert not (app_state / ".antigravityignore").exists()
    assert not (app_agents / ".antigravityignore").exists()

    # 2. Apply should create missing, preserve custom, skip AGY-OS and plain_dir
    apply_res = ProjectUpgrader.sync_desktop_antigravityignore(str(tmp_path), dry_run=False)
    assert apply_res["status"] == "completed"
    assert apply_res["created_count"] == 2
    assert apply_res["already_exists_count"] == 1
    assert apply_res["failed_count"] == 0

    assert (app_state / ".antigravityignore").read_text(encoding="utf-8") == get_antigravityignore_content()
    assert (app_agents / ".antigravityignore").read_text(encoding="utf-8") == get_antigravityignore_content()
    assert custom_ignore.read_text(encoding="utf-8") == "# custom rule\nsecret_dir/\n"
    assert not (agy_os / ".antigravityignore").exists()
    assert not (plain_dir / ".antigravityignore").exists()
