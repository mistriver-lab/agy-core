from agy_builder.setup_wizard import SetupWizard, detect_host_environment


def test_detect_host_environment_finds_clients(tmp_path):
    fake_home = tmp_path / "home"
    (fake_home / ".gemini").mkdir(parents=True)
    (fake_home / ".cursor").mkdir(parents=True)
    env = detect_host_environment(home_dir=fake_home)
    assert env["python_ok"] is True
    assert env["clients_detected"]["antigravity"] is True
    assert env["clients_detected"]["cursor"] is True
    assert env["clients_detected"]["claude_code"] is False


def test_setup_wizard_initializes_project_and_scans_issues(tmp_path):
    proj = tmp_path / "demo_app"
    proj.mkdir()
    (proj / "app.py").write_text("try:\n    x = 1\nexcept Exception:\n    pass\n", encoding="utf-8")

    dry = SetupWizard.run_setup(proj, home_dir=tmp_path / "home", dry_run=True)
    assert dry["dry_run"] is True
    assert not (proj / "STATE.md").exists()
    assert dry["audit_summary"]["silent_swallows"] == 1

    res = SetupWizard.run_setup(proj, home_dir=tmp_path / "home", dry_run=False)
    assert res["status"] == "ok"
    assert (proj / "STATE.md").is_file()
    assert (proj / ".agents" / "rules" / "GEMINI.md").is_file()
    assert res["snapshot_id"] is not None
    assert res["audit_summary"]["silent_swallows"] == 1

    summary = SetupWizard.render_summary(res)
    assert "AGY Core Onboarding" in summary
    assert "1 silent except:pass" in summary
