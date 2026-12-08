import os
import sys
import shutil
import tempfile
import pytest
from pathlib import Path

pytestmark = pytest.mark.slow

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agy_builder.generator import AntigravityProjectGenerator
from agy_builder.models import ProjectBuildConfig
from agy_builder.upgrader import ProjectUpgrader
from agy_builder.test_orchestrator import MultiRoundTestOrchestrator

@pytest.fixture
def temp_project():
    temp_dir = tempfile.mkdtemp(prefix='test_doc_manifest_')
    config = ProjectBuildConfig(
        project_name='manifest_test_app',
        output_dir=temp_dir,
        template_id='universal-agent-starter'
    )
    generator = AntigravityProjectGenerator(config)
    generator.generate()
    project_path = Path(temp_dir) / 'manifest_test_app'
    yield project_path
    shutil.rmtree(temp_dir, ignore_errors=True)

def test_generator_creates_manifest(temp_project):
    manifest_file = temp_project / '.agents' / 'template_manifest.json'
    assert manifest_file.exists(), 'template_manifest.json must be generated'
    content = manifest_file.read_text(encoding='utf-8')
    assert 'schema_version' in content
    assert 'builder_version' in content

def test_upgrader_check_drift_and_heal(temp_project):
    manifest_file = temp_project / '.agents' / 'template_manifest.json'
    mcp_file = temp_project / '.agents' / 'mcp_config.json'
    if manifest_file.exists():
        manifest_file.unlink()
    if mcp_file.exists():
        mcp_file.unlink()

    upgrader = ProjectUpgrader(str(temp_project))
    drift = upgrader.check_drift()
    assert drift['is_drifted'] is True
    assert drift['drift_score'] < 100

    orchestrator = MultiRoundTestOrchestrator(str(temp_project))
    doc_res = orchestrator.doctor(fix=True)
    assert doc_res['healthy'] is True
    assert doc_res['fixed_issues_count'] >= 2

    drift_after = upgrader.check_drift()
    assert drift_after['drift_score'] == 100
    assert drift_after['is_drifted'] is False
