from pathlib import Path
import pytest

from agy_builder.opensource_sync import (
    PRIVATE_VERTICAL_MODULES,
    OpenSourceExporter,
)

pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_export_public_repo_excludes_private_assets_and_passes_gates(tmp_path):
    out_dir = tmp_path / "agy-core"
    res = OpenSourceExporter.export_public_repo(
        source_root=PROJECT_ROOT,
        output_dir=out_dir,
        run_tests=False,
    )
    assert res["status"] == "ok"
    assert res["leaks_found"] == 0
    assert (out_dir / "LICENSE").is_file()
    assert (out_dir / "pyproject.toml").is_file()
    assert (out_dir / "CONTRIBUTING.md").is_file()
    assert (out_dir / ".github" / "workflows" / "ci.yml").is_file()
    assert (out_dir / "agy" / "__init__.py").is_file()
    assert (out_dir / "agy_builder" / "fork_scout.py").is_file()
    assert (out_dir / "agy_builder" / "opensource_sync.py").is_file()

    # 私有垂直模块、个人运行账本与敏感脚手架绝不能出现在导出目录
    for priv in PRIVATE_VERTICAL_MODULES:
        assert not (out_dir / "agy_builder" / priv).exists(), f"私有模块意外导出: {priv}"
    assert not (out_dir / "SESSION_HISTORY.md").exists()
    assert not (out_dir / "docs" / "ANOMALY_LEDGER.md").exists()
    assert not (out_dir / ".agents" / "skills" / "safety-records-pro").exists()


def test_export_public_repo_blocks_leaked_user_path(tmp_path):
    fake_src = tmp_path / "fake_src"
    (fake_src / "agy_builder").mkdir(parents=True)
    (fake_src / "LICENSE").write_text("MIT", encoding="utf-8")
    (fake_src / "agy_builder" / "__init__.py").write_text("", encoding="utf-8")
    (fake_src / "agy_builder" / "bad_mod.py").write_text(
        'BAD_PATH = r"C:\\Users\\' + 'secret_dev' + '\\Desktop\\private"\n',
        encoding="utf-8",
    )

    out_dir = tmp_path / "out_repo"
    with pytest.raises(RuntimeError, match="公版导出阻断"):
        OpenSourceExporter.export_public_repo(
            source_root=fake_src,
            output_dir=out_dir,
            substrate_root=tmp_path / "no_os",
        )


def test_export_public_repo_sanitizes_calibration_registry_and_blocks_json_leak(tmp_path):
    import json

    out_dir = tmp_path / "agy-core-cal"
    OpenSourceExporter.export_public_repo(
        source_root=PROJECT_ROOT,
        output_dir=out_dir,
        run_tests=False,
    )
    cal_out = out_dir / ".agents" / "knowledge" / "model_calibration_registry.json"
    assert cal_out.is_file()
    cal_data = json.loads(cal_out.read_text(encoding="utf-8"))
    for entry in cal_data.get("entries", []):
        assert entry.get("workspace_hints") == []

    # JSON 泄漏检测必须拦截复制并在 Gate A 阻断
    fake_src = tmp_path / "fake_json_leak"
    (fake_src / "agy_builder").mkdir(parents=True)
    (fake_src / "LICENSE").write_text("MIT", encoding="utf-8")
    (fake_src / "agy_builder" / "__init__.py").write_text("", encoding="utf-8")
    (fake_src / "tests" / "fixtures").mkdir(parents=True)
    (fake_src / "tests" / "fixtures" / "leak.json").write_text(
        '{"secret_path": "C:\\\\Users\\\\secret_dev\\\\Desktop\\\\private"}',
        encoding="utf-8",
    )
    out_json = tmp_path / "out_json_leak"
    res_json = OpenSourceExporter.export_public_repo(
        source_root=fake_src,
        output_dir=out_json,
        substrate_root=tmp_path / "no_os",
    )
    assert not (out_json / "tests" / "fixtures" / "leak.json").exists()
    assert any(item["path"] == "tests/fixtures/leak.json" for item in res_json["excluded_files"])

    # 若导出目录内残留含泄漏的 JSON（clean_output=False），Gate A (*.json) 必须阻断
    (out_json / "residual.json").write_text(
        '{"secret_path": "C:\\\\Users\\\\secret_dev\\\\Desktop\\\\private"}',
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="公版导出阻断"):
        OpenSourceExporter.export_public_repo(
            source_root=fake_src,
            output_dir=out_json,
            substrate_root=tmp_path / "no_os",
            clean_output=False,
        )
