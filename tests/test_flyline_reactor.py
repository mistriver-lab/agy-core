"""
Tests for Flyline Organizer & Automatic Reactor (飞线整理与自动反应堆单测)
严格遵循 TDD 规范，覆盖总线扫描分类、单测残留物理清洗、安全防冲突归档、
目标工程无侵入装配以及 ACK 物理回执生成与 CLI 门禁集成。
"""
import os
import json
import time
import pytest
import shutil
import tempfile
from pathlib import Path
from datetime import datetime, timedelta

from agy_builder.flyline_organizer import FlylineOrganizer, scan_stagnant_intents
from agy_builder.flyline_reactor import FlylineReactor
import agy_builder.gatekeeper as gatekeeper


@pytest.fixture
def temp_bus():
    """独立的临时飞地总线目录"""
    tmp_dir = tempfile.mkdtemp(prefix="test_bus_env_")
    bus_path = Path(tmp_dir)
    yield bus_path
    if bus_path.exists():
        shutil.rmtree(bus_path, ignore_errors=True)


@pytest.fixture
def temp_target():
    """独立的模拟目标业务工程目录（如《假装财阀二代》）"""
    tmp_dir = tempfile.mkdtemp(prefix="test_target_app_")
    target_path = Path(tmp_dir)
    # 初始化基础工程骨架
    agents_dir = target_path / ".agents"
    (agents_dir / "rules").mkdir(parents=True, exist_ok=True)
    (agents_dir / "subagents").mkdir(parents=True, exist_ok=True)
    (target_path / "AGENTS.md").write_text("# 假装财阀二代 - 智能体协作中枢\n", encoding="utf-8")
    (agents_dir / "rules" / "GEMINI.md").write_text("# GEMINI 总则\n", encoding="utf-8")
    yield target_path
    if target_path.exists():
        shutil.rmtree(target_path, ignore_errors=True)


def test_bus_audit_classification(temp_bus):
    """测试总线扫描分类：单测残留 vs 死信 vs 活跃意图 vs ACK回执 vs 其他工件"""
    now = time.time()
    stale_time = (datetime.now() - timedelta(hours=30)).strftime("%Y-%m-%d %H:%M:%S")
    fresh_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1. 单测残留 (匹配 agy_cp_test 或 test_slice)
    f_residue_1 = temp_bus / "1791615128365_dacdcf_agy_cp_test_1qy5ph9a_os_feedback_gap.json"
    f_residue_1.write_text(json.dumps({
        "intent": "os.feedback.gap",
        "caller": "agy_cp_test_1qy5ph9a",
        "timestamp": fresh_time,
        "payload": {"project_name": "agy_cp_test_1qy5ph9a"}
    }), encoding="utf-8")

    f_residue_2 = temp_bus / "1791614308424_5782de_app_doc_slice_ready.json"
    f_residue_2.write_text(json.dumps({
        "intent": "doc.slice_ready",
        "caller": "app",
        "timestamp": fresh_time,
        "payload": {"file_path": r"C:\Temp\test_slice_qnf6ij9s\sample.txt"}
    }), encoding="utf-8")

    # 2. 死信 (非测试、超过24小时未被消费)
    f_dead_1 = temp_bus / "1791600697254_77a9b1_CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED.json"
    f_dead_1.write_text(json.dumps({
        "intent": "CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED",
        "caller": "项目构建器",
        "timestamp": stale_time,
        "payload": {"rule_name": "一键纯净便携复制铁律"}
    }), encoding="utf-8")
    # 修改文件修改时间为 30 小时前
    os.utime(f_dead_1, (now - 30 * 3600, now - 30 * 3600))

    f_dead_2 = temp_bus / "1791600755093_77a9b1_CHAEBOL_SUBAGENT_ACTIVATION_APPROVED.json"
    f_dead_2.write_text(json.dumps({
        "intent": "CHAEBOL_SUBAGENT_ACTIVATION_APPROVED",
        "caller": "项目构建器",
        "timestamp": stale_time,
        "payload": {"rule_name": "运行时子代理动态激活"}
    }), encoding="utf-8")
    os.utime(f_dead_2, (now - 30 * 3600, now - 30 * 3600))

    # 3. 活跃意图 (新鲜、未过期)
    f_active = temp_bus / "intent_fresh_task.json"
    f_active.write_text(json.dumps({
        "intent": "NOVEL_GENERATE_CHAPTER",
        "caller": "novel_builder",
        "timestamp": fresh_time,
        "payload": {"chapter": 2}
    }), encoding="utf-8")

    # 4. ACK 回执
    f_ack = temp_bus / "ack_1791600000000_sample.json"
    f_ack.write_text(json.dumps({
        "intent": "ACK_SAMPLE",
        "status": "SUCCESS"
    }), encoding="utf-8")

    # 5. 其他非意图工件 (如通用包数据、文本)
    f_other = temp_bus / "sample_package.json"
    f_other.write_text(json.dumps({"some_key": "some_value"}), encoding="utf-8")

    organizer = FlylineOrganizer(bus_dir=temp_bus, dead_letter_threshold_hours=24.0)
    report = organizer.audit_bus()

    assert report["summary"]["total_files"] == 7
    assert report["summary"]["test_residues_count"] == 2
    assert report["summary"]["dead_letters_count"] == 2
    assert report["summary"]["active_intents_count"] == 1
    assert report["summary"]["ack_receipts_count"] == 1
    assert report["summary"]["other_files_count"] == 1

    # 验证分类细节
    residue_names = [item["filename"] for item in report["test_residues"]]
    assert f_residue_1.name in residue_names
    assert f_residue_2.name in residue_names

    dead_names = [item["filename"] for item in report["dead_letters"]]
    assert f_dead_1.name in dead_names
    assert f_dead_2.name in dead_names


def test_clean_test_residues_physical_delete(temp_bus):
    """测试单测残留确定性物理清除，且绝不误伤死信与活跃意图"""
    f_residue = temp_bus / "1791615128365_agy_cp_test_abc_os_feedback_gap.json"
    f_residue.write_text(json.dumps({"caller": "agy_cp_test_abc"}), encoding="utf-8")

    f_dead = temp_bus / "dead_letter.json"
    f_dead.write_text(json.dumps({"intent": "IMPORTANT_INTENT", "caller": "user"}), encoding="utf-8")
    now = time.time()
    os.utime(f_dead, (now - 30 * 3600, now - 30 * 3600))

    organizer = FlylineOrganizer(bus_dir=temp_bus)

    # 1. 试运行模式 dry_run
    dry_res = organizer.clean_test_residues(dry_run=True)
    assert dry_res["cleaned_count"] == 1
    assert f_residue.exists(), "试运行不应物理删除"

    # 2. 真实物理删除
    clean_res = organizer.clean_test_residues(dry_run=False)
    assert clean_res["cleaned_count"] == 1
    assert not f_residue.exists(), "单测残留必须被物理删除"
    assert f_dead.exists(), "死信绝对不能被物理删除，必须予以保留"


def test_archive_file_and_collision_handling(temp_bus):
    """测试安全归档到 archive/ 目录及防同名覆盖机制"""
    organizer = FlylineOrganizer(bus_dir=temp_bus)
    archive_dir = temp_bus / "archive"

    test_file = temp_bus / "stale_task.json"
    test_file.write_text(json.dumps({"task": 1}), encoding="utf-8")

    # 首次归档
    dest1 = organizer.archive_file(test_file)
    assert dest1.exists()
    assert dest1.parent == archive_dir
    assert not test_file.exists()

    # 创建同名文件再次归档，验证防覆盖重命名
    test_file_2 = temp_bus / "stale_task.json"
    test_file_2.write_text(json.dumps({"task": 2}), encoding="utf-8")

    dest2 = organizer.archive_file(test_file_2)
    assert dest2.exists()
    assert dest2 != dest1
    assert dest2.parent == archive_dir
    assert json.loads(dest1.read_text(encoding="utf-8"))["task"] == 1
    assert json.loads(dest2.read_text(encoding="utf-8"))["task"] == 2


def test_react_intent_chaebol_one_click_copy(temp_bus, temp_target):
    """测试财阀一键纯净便携复制铁律装配及 ACK 回执生成"""
    organizer = FlylineOrganizer(bus_dir=temp_bus)
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    intent_file = temp_bus / "intent_copy_rule.json"
    intent_data = {
        "intent": "CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED",
        "caller": "项目构建器",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "payload": {
            "target_app": temp_target.name,
            "target_path": str(temp_target),
            "rule_name": "一键纯净便携复制铁律",
            "rule_content": "对话流最下方必须以独立 `\\text 代码块输出纯净正文（开头首句直接破门，0 章节名、0 元数据、0 格式符），支持 1 秒一键 Copy！"
        }
    }
    intent_file.write_text(json.dumps(intent_data, ensure_ascii=False), encoding="utf-8")

    res = reactor.react_intent(intent_file, target_project_path=temp_target)

    assert res["status"] == "SUCCESS"
    assert res["ack_file"] is not None
    ack_path = Path(res["ack_file"])
    assert ack_path.exists()
    ack_data = json.loads(ack_path.read_text(encoding="utf-8"))
    assert ack_data["status"] == "SUCCESS"
    assert ack_data["intent"] == "ACK_CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED"

    # 验证目标工程装配：规则文件是否落地
    rule_file = temp_target / ".agents" / "rules" / "03-one-click-copy.md"
    assert rule_file.exists(), "必须落地一键复制规则文件"
    content = rule_file.read_text(encoding="utf-8")
    assert "一键纯净便携复制铁律" in content
    assert "`\\text" in content

    # 验证原意图文件已被安全归档
    assert not intent_file.exists()
    assert (temp_bus / "archive" / intent_file.name).exists()


def test_react_intent_chaebol_subagent_activation(temp_bus, temp_target):
    """测试财阀运行时子代理动态激活装配及 ACK 回执生成"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    intent_file = temp_bus / "intent_subagent.json"
    intent_data = {
        "intent": "CHAEBOL_SUBAGENT_ACTIVATION_APPROVED",
        "caller": "项目构建器",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "payload": {
            "target_app": temp_target.name,
            "target_path": str(temp_target),
            "rule_name": "运行时子代理动态激活与真机派发铁律",
            "subagent_roles": [
                "creative-writer",
                "architect",
                "researcher",
                "gatekeeper",
                "doc_writer"
            ],
            "protocol": "首轮交互必须调用 define_subagent 动态注册专家；撰写正文必须调用 invoke_subagent 派发给 creative-writer！"
        }
    }
    intent_file.write_text(json.dumps(intent_data, ensure_ascii=False), encoding="utf-8")

    res = reactor.react_intent(intent_file, target_project_path=temp_target)

    assert res["status"] == "SUCCESS"
    # 验证子代理角色文件落地
    subagents_dir = temp_target / ".agents" / "subagents"
    for role in ["creative-writer", "architect", "researcher", "gatekeeper", "doc_writer"]:
        role_p = subagents_dir / f"{role}.json"
        assert role_p.exists(), f"子代理配置 {role}.json 必须存在"

    # 验证规则与 GEMINI.md 注入
    gemini_rule = temp_target / ".agents" / "rules" / "GEMINI.md"
    gemini_content = gemini_rule.read_text(encoding="utf-8")
    assert "define_subagent" in gemini_content
    assert "invoke_subagent" in gemini_content

    # 验证 ACK 回执已在总线生成
    ack_path = Path(res["ack_file"])
    assert ack_path.exists()
    ack_data = json.loads(ack_path.read_text(encoding="utf-8"))
    assert ack_data["intent"] == "ACK_CHAEBOL_SUBAGENT_ACTIVATION_APPROVED"


def test_consume_all_pending_dead_letters(temp_bus, temp_target):
    """测试一键全量消费待处理信件与死信闭环"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    # 写入 2 个超过 24 小时的死信
    stale_time = (datetime.now() - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S")
    now = time.time()

    f1 = temp_bus / "dead_1.json"
    f1.write_text(json.dumps({
        "intent": "CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED",
        "caller": "项目构建器",
        "timestamp": stale_time,
        "payload": {
            "target_app": temp_target.name,
            "target_path": str(temp_target),
            "rule_name": "一键纯净便携复制铁律",
            "rule_content": "正文输出 0 章节名、0 格式符！"
        }
    }), encoding="utf-8")
    os.utime(f1, (now - 25 * 3600, now - 25 * 3600))

    f2 = temp_bus / "dead_2.json"
    f2.write_text(json.dumps({
        "intent": "CHAEBOL_SUBAGENT_ACTIVATION_APPROVED",
        "caller": "项目构建器",
        "timestamp": stale_time,
        "payload": {
            "target_app": temp_target.name,
            "target_path": str(temp_target),
            "rule_name": "子代理动态激活",
            "subagent_roles": ["creative-writer"],
            "protocol": "派发给 creative-writer"
        }
    }), encoding="utf-8")
    os.utime(f2, (now - 25 * 3600, now - 25 * 3600))

    # 执行全量消费
    batch_res = reactor.consume_all_pending(target_project_path=temp_target)

    assert batch_res["scanned_count"] == 2
    assert batch_res["success_count"] == 2
    assert batch_res["failed_count"] == 0

    # 验证原死信已被归档，总线根目录无未消费死信
    assert not f1.exists()
    assert not f2.exists()
    assert (temp_bus / "archive" / f1.name).exists()
    assert (temp_bus / "archive" / f2.name).exists()


def test_gatekeeper_flyline_cli(temp_bus, temp_target, capsys):
    """测试 gatekeeper.py 中的 flyline CLI 子命令 (audit, clean, react)"""
    # 放置单测残留和死信
    f_residue = temp_bus / "agy_cp_test_x_gap.json"
    f_residue.write_text(json.dumps({"caller": "agy_cp_test_x"}), encoding="utf-8")

    f_intent = temp_bus / "intent_copy.json"
    f_intent.write_text(json.dumps({
        "intent": "CHAEBOL_ONE_CLICK_COPY_RULE_APPROVED",
        "caller": "项目构建器",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "payload": {
            "target_app": temp_target.name,
            "target_path": str(temp_target),
            "rule_name": "一键纯净便携复制铁律",
            "rule_content": "1秒复制！"
        }
    }), encoding="utf-8")

    # 1. gatekeeper flyline audit
    ret_audit = gatekeeper.main(["flyline", "audit", "--bus-dir", str(temp_bus)])
    assert ret_audit == 0
    out_audit = capsys.readouterr().out
    assert "飞线总线健康全景大盘" in out_audit or "Flyline" in out_audit

    # 2. gatekeeper flyline clean
    ret_clean = gatekeeper.main(["flyline", "clean", "--bus-dir", str(temp_bus)])
    assert ret_clean == 0
    assert not f_residue.exists()
    assert f_intent.exists()

    # 3. gatekeeper flyline react
    ret_react = gatekeeper.main(["flyline", "react", "--bus-dir", str(temp_bus), "--target", str(temp_target)])
    assert ret_react == 0
    assert not f_intent.exists()
    assert (temp_bus / "archive" / f_intent.name).exists()
    assert (temp_target / ".agents" / "rules" / "03-one-click-copy.md").exists()


def test_react_intent_chaebol_deep_transplant_package(temp_bus, temp_target):
    """测试深度能力移植工件包消费与文件沙箱释放"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    # 模拟移植包文件
    pkg_file = temp_bus / "CHAEBOL_TEST_PACKAGE.json"
    pkg_data = {
        ".agents/experts/medical_scholar.json": "{\"expert_id\": \"medical_scholar\"}",
        ".agents/rules/01-romance-rule.md": "# 现言铁律\n"
    }
    pkg_file.write_text(json.dumps(pkg_data, ensure_ascii=False), encoding="utf-8")

    # 预先生成一个旧软件工程专家，验证清理
    old_expert = temp_target / ".agents" / "experts" / "core_implementer.json"
    old_expert.parent.mkdir(parents=True, exist_ok=True)
    old_expert.write_text("{\"old\": true}", encoding="utf-8")

    intent_file = temp_bus / "intent_transplant.json"
    intent_file.write_text(json.dumps({
        "intent": "CHAEBOL_ROMANCE_DEEP_TRANSPLANT_READY",
        "caller": "项目构建器",
        "target": temp_target.name,
        "package_path": str(pkg_file),
        "payload": {}
    }), encoding="utf-8")

    res = reactor.react_intent(intent_file, target_project_path=temp_target)

    assert res["status"] == "SUCCESS"
    assert (temp_target / ".agents" / "experts" / "medical_scholar.json").exists()
    assert (temp_target / ".agents" / "rules" / "01-romance-rule.md").exists()
    assert not old_expert.exists(), "旧软件工程专家必须被清理"


def test_react_intent_chaebol_wrapped_package_structure(temp_bus, temp_target):
    """测试具有元数据包裹 (package_id, total_files, files) 真实结构的移植包消费"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    pkg_file = temp_bus / "CHAEBOL_REAL_WRAPPED_PACKAGE.json"
    pkg_data = {
        "package_id": "pkg_123",
        "target_app": temp_target.name,
        "total_files": 2,
        "files": {
            ".agents/experts/asset_auditor.json": {"expert": "asset_auditor"},
            ".agents/rules/02-plot.md": "# 剧情铁律\n"
        }
    }
    pkg_file.write_text(json.dumps(pkg_data, ensure_ascii=False), encoding="utf-8")

    intent_file = temp_bus / "intent_wrapped.json"
    intent_file.write_text(json.dumps({
        "intent": "CHAEBOL_ROMANCE_DEEP_TRANSPLANT_READY",
        "caller": "项目构建器",
        "target": temp_target.name,
        "package_path": str(pkg_file),
        "payload": {}
    }), encoding="utf-8")

    res = reactor.react_intent(intent_file, target_project_path=temp_target)

    assert res["status"] == "SUCCESS"
    assert (temp_target / ".agents" / "experts" / "asset_auditor.json").exists()
    assert (temp_target / ".agents" / "rules" / "02-plot.md").exists()


def test_react_intent_os_feedback_gap(temp_bus, temp_target):
    """测试母港对 os.feedback.gap 反馈意图的原生消费、记账与归档"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    intent_file = temp_bus / "1791615758965_c7e489_项目构建器_os_feedback_gap.json"
    gap_data = {
        "intent": "os.feedback.gap",
        "caller": "项目构建器",
        "timestamp": "2026-10-10 14:09:18",
        "payload": {
            "gap_id": "GAP-03",
            "title": "资产扫描快照穿透误判",
            "severity": "HIGH",
            "description": "快照目录导致指纹误判"
        }
    }
    intent_file.write_text(json.dumps(gap_data, ensure_ascii=False), encoding="utf-8")

    # 不传 target_project_path，完全测试基于 caller 的自动解析
    res = reactor.react_intent(intent_file)

    assert res["status"] == "SUCCESS"
    assert res["intent"] == "os.feedback.gap"
    assert not intent_file.exists(), "原 GAP 意图文件必须被归档"
    assert (temp_bus / "archive" / intent_file.name).exists(), "必须移动至 archive"
    assert res["ack_file"] is not None
    ack_path = Path(res["ack_file"])
    assert ack_path.exists()



def test_react_intent_os_feedback_gap_dedup(temp_bus, temp_target):
    """同一条 GAP（gap_id+timestamp+title 相同）重复投递只记账一次，不同 GAP 仍正常追加"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    def _gap(gap_id, title):
        return {
            "intent": "os.feedback.gap",
            "caller": "__pytest_unresolvable_caller__",
            "timestamp": "2026-10-10 14:09:18",
            "payload": {"gap_id": gap_id, "title": title, "severity": "HIGH"},
        }

    def _deliver(name, data):
        f = temp_bus / name
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return reactor.react_intent(f)

    res1 = _deliver("1791615758965_a1_项目构建器_os_feedback_gap.json", _gap("GAP-03", "快照误判"))
    res2 = _deliver("1791615758966_a2_项目构建器_os_feedback_gap.json", _gap("GAP-03", "快照误判"))
    res3 = _deliver("1791615758967_a3_项目构建器_os_feedback_gap.json", _gap("GAP-04", "另一条缺口"))

    assert res1["status"] == res2["status"] == res3["status"] == "SUCCESS"

    gaps = json.loads((temp_target / ".agents" / "gaps.json").read_text(encoding="utf-8"))
    ids = [g["payload"]["gap_id"] for g in gaps]
    assert ids == ["GAP-03", "GAP-04"], f"重复 GAP 必须去重，实际: {ids}"


def test_react_custom_handler(temp_bus, temp_target):
    """测试通过 register_handler 动态注册并消费自定义意图"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    handled_data = []

    def handle_novel_ping(data, target_path):
        handled_data.append((data["intent"], target_path))
        return True

    reactor.register_handler("CUSTOM_NOVEL_PING", handle_novel_ping)

    intent_file = temp_bus / "intent_custom.json"
    intent_file.write_text(json.dumps({
        "intent": "CUSTOM_NOVEL_PING",
        "caller": "test_agent",
        "payload": {"msg": "hello"}
    }), encoding="utf-8")

    res = reactor.react_intent(intent_file, target_project_path=temp_target)

    assert res["status"] == "SUCCESS"
    assert len(handled_data) == 1
    assert handled_data[0][0] == "CUSTOM_NOVEL_PING"
    assert handled_data[0][1] == temp_target


def test_gatekeeper_flyline_json_output(temp_bus, capsys):
    """测试 gatekeeper flyline --json 输出机器可读格式"""
    ret = gatekeeper.main(["flyline", "audit", "--bus-dir", str(temp_bus), "--json"])
    assert ret == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "summary" in data
    assert data["summary"]["total_files"] == 0


def test_react_grid_interactive_lab_approved(temp_bus, temp_target):
    """测试消费 GRID_INTERACTIVE_LAB_APPROVED 意图并对目标配网工程实施装配"""
    reactor = FlylineReactor(bus_dir=temp_bus, default_target_path=temp_target)

    # 准备目标工程的 app.py 与 STATE.md
    src_dir = temp_target / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    app_py = src_dir / "app.py"
    app_py.write_text(
        'tab1, tab2, tab3, tab4, tab5 = st.tabs([\n'
        '    "🔍 图文智能核验与比对", \n'
        '    "⏳ 倒推证据链分析", \n'
        '    "📑 综合迎检报告与整改单",\n'
        '    "🤖 5岗子代理协同流转",\n'
        '    "📚 规程条文库与零猜测管理"\n'
        '])\n',
        encoding="utf-8"
    )

    state_md = temp_target / "STATE.md"
    state_md.write_text("# STATE\n\n## 📋 任务推进与交付看板\n", encoding="utf-8")

    # 模拟待清理残留
    cleanup_file = temp_target / "scripts" / "build_labs.py"
    cleanup_file.parent.mkdir(parents=True, exist_ok=True)
    cleanup_file.write_text("# incomplete\n", encoding="utf-8")

    intent_file = temp_bus / "intent_grid_lab.json"
    intent_file.write_text(json.dumps({
        "intent": "GRID_INTERACTIVE_LAB_APPROVED",
        "caller": "项目构建器",
        "target": temp_target.name,
        "payload": {
            "v1_html": "<html><body>V1 Lab</body></html>",
            "v2_html": "<html><body>V2 Lab</body></html>",
            "engine_code": "# engine code",
            "test_code": "# test code",
            "app_tab6_code": "with tab6:\n    st.write('Lab 6')",
            "clean_files": ["scripts/build_labs.py"]
        }
    }), encoding="utf-8")

    res = reactor.react_intent(intent_file, target_project_path=temp_target)

    assert res["status"] == "SUCCESS"
    assert (temp_target / "artifacts" / "interactive_grid_lab_v1.html").exists()
    assert (temp_target / "artifacts" / "interactive_grid_lab_v2.html").exists()
    assert (temp_target / "artifacts" / "interactive_grid_lab.html").exists()
    assert (temp_target / "src" / "interactive_lab_engine.py").exists()
    assert (temp_target / "tests" / "test_interactive_lab.py").exists()
    assert not cleanup_file.exists()
    assert "tab6" in app_py.read_text(encoding="utf-8")
    assert "成功固化配网动画物理仿真交互实验室" in state_md.read_text(encoding="utf-8")


def test_audit_bus_scans_intents_subdir_and_archives_dead_letters(temp_bus):
    """测试 audit_bus() 扫描 intents/ 子目录并支持 archive_dead_letters(dry_run) 与消警"""
    intents_dir = temp_bus / "intents"
    intents_dir.mkdir(parents=True, exist_ok=True)
    now = time.time()
    stale_time = (datetime.now() - timedelta(hours=100)).strftime("%Y-%m-%d %H:%M:%S")

    f_residue = intents_dir / "intent_1791451069000_36443f_slice_ready.json"
    f_residue.write_text(json.dumps({
        "intent_id": "int_1791451069000_36443f",
        "contract": "doc.slice_ready",
        "sender_app": "app",
        "target_app": "*",
        "payload": {"task_id": "slice_1791451068974_2a9899"}
    }, ensure_ascii=False), encoding="utf-8")

    f_dead = intents_dir / "intent_20261112_111136_2593ea.json"
    f_dead.write_text(json.dumps({
        "intent_id": "intent_20261112_111136_2593ea",
        "sender_app": "姐姐",
        "target_app": "手打写作台",
        "contract": "novel.outline",
        "timestamp": stale_time,
        "payload": {"note": "stale outline"}
    }, ensure_ascii=False), encoding="utf-8")
    os.utime(f_dead, (now - 100 * 3600, now - 100 * 3600))

    f_handover = intents_dir / "intent_handover_latest.json"
    f_handover.write_text(json.dumps({
        "version": "1.0.0",
        "created_at": stale_time,
        "data": {"instruction": "handover snapshot"}
    }, ensure_ascii=False), encoding="utf-8")
    os.utime(f_handover, (now - 100 * 3600, now - 100 * 3600))

    organizer = FlylineOrganizer(bus_dir=temp_bus, dead_letter_threshold_hours=24.0)
    report = organizer.audit_bus()

    assert report["summary"]["total_files"] == 3
    assert report["summary"]["test_residues_count"] == 1
    assert report["summary"]["dead_letters_count"] == 1
    assert report["summary"]["other_files_count"] == 1

    dry_res = organizer.archive_dead_letters(dry_run=True)
    assert dry_res["dry_run"] is True
    assert dry_res["archived_count"] == 1
    assert f_dead.exists(), "dry_run 不应物理移动死信"

    arch_res = organizer.archive_dead_letters(dry_run=False)
    assert arch_res["dry_run"] is False
    assert arch_res["archived_count"] == 1
    assert not f_dead.exists()
    assert (temp_bus / "archive" / f_dead.name).exists()
    assert scan_stagnant_intents(bus_dir=temp_bus, threshold_hours=72.0) == []


def test_gatekeeper_flyline_clean_with_archive_dead_letters(temp_bus, capsys):
    """测试 gatekeeper flyline clean --archive-dead-letters 同时清残留并归档超期死信"""
    intents_dir = temp_bus / "intents"
    intents_dir.mkdir(parents=True, exist_ok=True)
    now = time.time()
    stale_time = (datetime.now() - timedelta(hours=100)).strftime("%Y-%m-%d %H:%M:%S")

    f_residue = intents_dir / "intent_1791451069000_test_slice_ready.json"
    f_residue.write_text(json.dumps({
        "contract": "doc.slice_ready",
        "sender_app": "app",
    }, ensure_ascii=False), encoding="utf-8")

    f_dead = intents_dir / "intent_20261113_094603_baa14b.json"
    f_dead.write_text(json.dumps({
        "sender_app": "手打写作台",
        "target_app": "蛙蛙重生短剧",
        "contract": "novel.outline",
        "timestamp": stale_time,
    }, ensure_ascii=False), encoding="utf-8")
    os.utime(f_dead, (now - 100 * 3600, now - 100 * 3600))

    ret = gatekeeper.main([
        "flyline", "clean",
        "--bus-dir", str(temp_bus),
        "--archive-dead-letters",
        "--json",
    ])
    assert ret == 0
    data = json.loads(capsys.readouterr().out)
    assert data["cleaned_count"] == 1
    assert data["archived_dead_letters_count"] == 1
    assert not f_residue.exists()
    assert not f_dead.exists()
    assert (temp_bus / "archive" / f_dead.name).exists()

