import pytest
from pathlib import Path
from agy_builder.model_orchestrator import ModelOrchestrator, ModelType
from agy_builder.gatekeeper import AGYGatekeeper

pytestmark = pytest.mark.slow

def test_model_orchestrator_claude_affinity():
    """测试文学创作与去AI味意图正确导向 Claude 4.6"""
    orchestrator = ModelOrchestrator()
    prompt = "请帮我写这本小说开头黄金三章的正文，要有强烈的文笔张力并进行深度去AI味润色"
    res = orchestrator.classify_intent(prompt)

    assert res["recommended_model"] == ModelType.CLAUDE_46
    assert res["claude_affinity"] >= 65.0
    assert "小说" in res["claude_hits"]
    assert "去ai味" in res["claude_hits"]
    assert "Claude 4.6" in res["client_guidance"]

def test_model_orchestrator_gemini_affinity():
    """测试终端执行与测试验证意图正确导向 Gemini 3.8"""
    orchestrator = ModelOrchestrator()
    prompt = "在终端中运行 pytest 自动化冒烟测试，并使用 github scout 检索开源依赖"
    res = orchestrator.classify_intent(prompt)

    assert res["recommended_model"] == ModelType.GEMINI_38
    assert res["gemini_affinity"] >= 65.0
    assert "终端" in res["gemini_hits"]
    assert "pytest" in res["gemini_hits"]
    assert "Gemini 3.8" in res["client_guidance"]

def test_model_orchestrator_default_general():
    """测试常规中性任务默认由 Gemini 3.8 驾驶"""
    orchestrator = ModelOrchestrator()
    prompt = "帮我整理一下当前的模块结构"
    res = orchestrator.classify_intent(prompt)

    assert res["recommended_model"] == ModelType.GEMINI_38
    assert "常规通用任务" in res["reason"]

def test_generate_handover_prompt_for_claude():
    """测试生成专供 Claude 4.6 接力的上下文工件"""
    orchestrator = ModelOrchestrator()
    handover = orchestrator.generate_handover_prompt(
        target_model="claude",
        target_file="novels/chapter_01.txt",
        user_instruction="深度重构该章正文，加强反派对白心理博弈"
    )

    assert "Claude 4.6 灵魂精修" in handover
    assert "chapter_01.txt" in handover
    assert "深度重构该章正文" in handover
    assert "剔除 AI 翻译腔" in handover

def test_generate_handover_prompt_for_gemini():
    """测试生成专供 Gemini 3.8 接力的上下文工件"""
    orchestrator = ModelOrchestrator()
    handover = orchestrator.generate_handover_prompt(
        target_model="gemini",
        target_file="tests/test_smoke.py",
        user_instruction="验证新编写的模块逻辑并跑通冒烟测试"
    )

    assert "Gemini 3.8 终端基建" in handover
    assert "test_smoke.py" in handover
    assert "自动化测试与环境验证" in handover

def test_gatekeeper_integration_advise_and_handover():
    """测试 AGYGatekeeper 门禁对双模协同的集成与调用"""
    gk = AGYGatekeeper()
    advise = gk.advise_model("帮我写小说对白和高潮剧情")
    assert advise["recommended_model"] == ModelType.CLAUDE_46

    handover = gk.generate_handover(target_model="claude", instruction="微调正文")
    assert "反重力跨模型无缝接力" in handover


def test_advise_task_tier_l2_penalty_notice_anti_overkill():
    """验证单页违章处罚通知单/人员清退通知单塞签字图片准确命中 L2，不误跳 L3/Orchestrator"""
    orchestrator = ModelOrchestrator()
    prompt = "帮我搞一下这个违章处罚通知单和人员清退通知单，塞入签字图片"
    advice = orchestrator.advise_task_tier(prompt)

    assert advice["tier"] == "L2"
    assert advice["recommended_model"] == ModelType.G4_HYDROGEN_MED
    assert "Gemini 4 Neon (Medium)" in advice["backup_models"]
    assert "Argon" not in advice["client_quick_pick"]
    assert advice["allow_orchestrator"] is False
    assert "严禁开启 Orchestrator" in advice["anti_overkill_tip"]
    assert "MutationScopeGuard" in advice["safety_net"]
    assert "文书三检" in advice["safety_net"]

    intent_res = orchestrator.classify_intent(prompt)
    assert intent_res["tier_advice"]["tier"] == "L2"
    report = orchestrator.format_report(intent_res)
    assert "Gemini 4 四级选模与防翻车辅助建议" in report
    assert "Gemini 4 Hydrogen (Medium)" in report


def test_advise_task_tier_l1_l3_l4_and_img():
    """验证 L1 极速确定性、L3 规约设计/陷阱题、L4 重装编排(含503降级)与 IMG 修图双轨分流"""
    orchestrator = ModelOrchestrator()

    # L1: 改字/压图/对账/简单判断题
    l1_edit = orchestrator.advise_task_tier("改一下这份Word里的改日期和改人名，顺便图片瘦身纯转格式")
    assert l1_edit["tier"] == "L1"
    assert l1_edit["recommended_model"] == ModelType.G4_HYDROGEN_LOW
    assert l1_edit["allow_orchestrator"] is False

    l1_zip = orchestrator.advise_task_tier("把这两个压缩包合并并按人名对账生成单人pdf")
    assert l1_zip["tier"] == "L1"

    l1_judge = orchestrator.advise_task_tier("做几道简单判断题")
    assert l1_judge["tier"] == "L1"
    assert "90%" in l1_judge["safety_net"]

    # L3: 例会纪要重铸/PPT/陷阱判断题
    l3_ppt = orchestrator.advise_task_tier("把配网例会纪要降维重铸并做ppt汇报材料")
    assert l3_ppt["tier"] == "L3"
    assert l3_ppt["recommended_model"] == ModelType.G4_NEON_HIGH
    assert l3_ppt["allow_orchestrator"] is False

    l3_judge = orchestrator.advise_task_tier("这道多条件推理陷阱判断题需要法条抠字眼")
    assert l3_judge["tier"] == "L3"
    assert l3_judge["recommended_model"] == ModelType.G4_NEON_HIGH
    assert ModelType.G4_CARBON_MED in l3_judge["backup_models"]

    # L4: 百页标书深度体检与 503 降级提醒
    l4_audit = orchestrator.advise_task_tier("对百页标书投标文件做深度体检与交叉反证")
    assert l4_audit["tier"] == "L4"
    assert l4_audit["recommended_model"] == ModelType.G4_ORCHESTRATOR
    assert "Carbon" in l4_audit["recommended_model"]
    assert l4_audit["allow_orchestrator"] is True
    assert "503" in l4_audit["anti_overkill_tip"]

    # IMG: P图修图走 Nano Banana 2.1 + Pro 双轨
    img_res = orchestrator.advise_task_tier("帮我把这张照片p图抠图换背景并局部重绘")
    assert img_res["tier"] == "IMG"
    assert img_res["recommended_model"] == ModelType.NANO_BANANA_DUAL
    assert "Redo with Pro" in img_res["safety_net"]

    # 文件特征兜底
    assert orchestrator.advise_task_tier("处理这批文档", files=["report.docx"])["tier"] == "L2"
    assert orchestrator.advise_task_tier("处理这批素材", files=["photo.png"])["tier"] == "IMG"


def test_routellm_hybrid_semantic_and_physical_routing_unseen_prompts():
    """验证对标 RouteLLM/vLLM Semantic Router 的语义原型 + 物理特征路由，对未收录口语新任务精准判档且耗时 <10ms"""
    import time

    orchestrator = ModelOrchestrator()

    # 1. 未命旧关键词的口语百页标书矛盾核查 -> L4
    t0 = time.perf_counter()
    r_l4_pages = orchestrator.advise_task_tier("帮我把这份120页的招标书从头到尾核查有没有前后自相矛盾的地方")
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert r_l4_pages["tier"] == "L4"
    assert r_l4_pages["allow_orchestrator"] is True
    assert r_l4_pages["physical_features"]["estimated_pages"] == 120
    assert r_l4_pages["routing_basis"] in ("physical_feature", "hybrid_semantic_feature")
    assert elapsed_ms < 10.0, f"语义特征路由耗时过高: {elapsed_ms:.2f}ms"

    # 2. 多份合同附件跨文档一致核对 -> L4
    r_l4_files = orchestrator.advise_task_tier(
        "这8份施工合同和分包协议之间有没有条款冲突，帮我交叉核对一遍",
        files=[f"contract_{i}.docx" for i in range(8)],
    )
    assert r_l4_files["tier"] == "L4"
    assert r_l4_files["physical_features"]["file_count"] == 8

    # 3. 口语化汇报演示合并 -> L3
    r_l3 = orchestrator.advise_task_tier("把三个部门交上来的周报揉成一套给领导看的演示文件")
    assert r_l3["tier"] == "L3"
    assert r_l3["recommended_model"] == ModelType.G4_NEON_HIGH
    assert r_l3["allow_orchestrator"] is False

    # 4. 口语化修图（未出现 p图/抠图/局部重绘 等旧词）-> IMG
    r_img = orchestrator.advise_task_tier("把这张合影调亮一点，把后面路边杂乱的电线杆去掉，再换个蓝天")
    assert r_img["tier"] == "IMG"
    assert r_img["recommended_model"] == ModelType.NANO_BANANA_DUAL

    # 5. 口语化单页入场登记表 + 手写签名 -> L2 (严禁误开 Orchestrator)
    r_l2 = orchestrator.advise_task_tier("把这几个人名和身份证号抄进这张入场登记表里，再把每个人的手写名放进去")
    assert r_l2["tier"] == "L2"
    assert r_l2["recommended_model"] == ModelType.G4_HYDROGEN_MED
    assert r_l2["allow_orchestrator"] is False

    # 6. 模糊低置信度请求触发 FrugalGPT 级联升舱提示
    r_low = orchestrator.advise_task_tier("帮我看看这个东西怎么弄一下比较好")
    assert r_low["routing_confidence"] < 0.70
    assert r_low["escalation_hint"]
    assert "Neon" in r_low["escalation_hint"]


def test_thinking_level_four_tiers_and_daily_scenarios():
    """验证日常全场景覆盖与四档思考等级（Low / Medium / High / Extra）动态推荐与速查指南"""
    orchestrator = ModelOrchestrator()

    # 1. 日常快问/翻译/摘要/查命令 -> L1 + Low
    r_daily_l1 = orchestrator.advise_task_tier("帮我把这段英文邮件翻译成中文并总结要点")
    assert r_daily_l1["tier"] == "L1"
    assert r_daily_l1["thinking_level"] == "low"
    assert r_daily_l1["thinking_cli_effort"] == "low"
    assert r_daily_l1["routing_confidence"] >= 0.70
    assert r_daily_l1["escalation_hint"] == ""
    assert "Low" in r_daily_l1["thinking_level_label"]
    assert "思考等级" in r_daily_l1["one_line_banner"]

    # 2. 真实日常单页文书（取自历史会话）-> L2 + Medium + 禁开 Orchestrator
    r_self_review = orchestrator.advise_task_tier(
        "根据这份违章报告帮我生成一份自我检讨，要留检讨人和检讨时间位置进行手写"
    )
    assert r_self_review["tier"] == "L2"
    assert r_self_review["thinking_level"] == "medium"
    assert r_self_review["allow_orchestrator"] is False

    # 3. 日常单文件脚本/修常规Bug/补单测 -> L2 + Medium + 禁开 Orchestrator
    r_script = orchestrator.advise_task_tier("帮我写个小脚本修复这个函数的空指针bug并补单测")
    assert r_script["tier"] == "L2"
    assert r_script["thinking_level"] == "medium"
    assert r_script["allow_orchestrator"] is False

    # 4. 普通 L3（纪要重铸/PPT/汇报整合）-> L3 + High
    r_l3_ppt = orchestrator.advise_task_tier("把配网例会纪要降维重铸并做ppt汇报材料")
    assert r_l3_ppt["tier"] == "L3"
    assert r_l3_ppt["thinking_level"] == "high"
    assert r_l3_ppt["thinking_cli_effort"] == "high"

    # 5. 硬核 L3 触发 Extra 思考等级（陷阱判断题 / 跨线程并发死锁）
    for hard_prompt in (
        "这道多条件推理陷阱判断题需要法条抠字眼",
        "帮我排查这个跨线程并发死锁的状态机根因",
    ):
        r_extra = orchestrator.advise_task_tier(hard_prompt)
        assert r_extra["tier"] == "L3"
        assert r_extra["recommended_model"] == ModelType.G4_NEON_HIGH
        assert r_extra["thinking_level"] == "extra"
        assert r_extra["thinking_cli_effort"] == "xhigh"
        assert "Extra" in r_extra["thinking_level_label"]
        assert r_extra["thinking_downgrade_tip"]

    # 6. L4 百页标书/多模块工程 -> L4 + High + 允许 Orchestrator
    r_l4 = orchestrator.advise_task_tier("对百页标书投标文件做深度体检与交叉反证")
    assert r_l4["tier"] == "L4"
    assert r_l4["thinking_level"] == "high"
    assert r_l4["allow_orchestrator"] is True

    # 7. IMG 日常修图 -> IMG + Low + Nano Banana 2.1
    r_img = orchestrator.advise_task_tier("把这张合影调亮一点，把后面路边杂乱的电线杆去掉，再换个蓝天")
    assert r_img["tier"] == "IMG"
    assert r_img["thinking_level"] == "low"
    assert "Nano Banana 2.1" in r_img["client_quick_pick"]

    # 8. format_report 保留既有标题并增补思考等级相关字段
    report = orchestrator.format_report(orchestrator.classify_intent("这道多条件推理陷阱判断题需要法条抠字眼"))
    assert "Gemini 4 四级选模与防翻车辅助建议" in report
    assert "思考等级:" in report
    assert "快捷点选:" in report
    assert "升降档时机:" in report

    # 9. 日常使用模型与思考等级速查矩阵/指南
    matrix = ModelOrchestrator.get_daily_thinking_matrix()
    assert len(matrix) >= 6
    guide = ModelOrchestrator.format_daily_thinking_guide()
    for token in ("Low", "Medium", "High", "Extra", "Nano Banana 2.1"):
        assert token in guide


def test_gatekeeper_advise_cli_files_pages_brief_and_guide():
    """验证 AGYGatekeeper.advise_model 透传 files 参数以及 advise CLI 的 --guide / --brief 模式"""
    import subprocess
    import sys

    gk = AGYGatekeeper()
    res = gk.advise_model("这8份合同帮我交叉核对一遍", files=[f"c{i}.docx" for i in range(8)])
    assert res["tier_advice"]["tier"] == "L4"

    project_root = Path(__file__).resolve().parent.parent

    proc_guide = subprocess.run(
        [sys.executable, "-m", "agy_builder.gatekeeper", "advise", "--guide"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(project_root),
    )
    assert proc_guide.returncode == 0, proc_guide.stderr
    for token in ("Low", "Medium", "High", "Extra"):
        assert token in proc_guide.stdout

    proc_brief = subprocess.run(
        [sys.executable, "-m", "agy_builder.gatekeeper", "advise", "--brief", "帮我把这段英文翻译一下"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(project_root),
    )
    assert proc_brief.returncode == 0, proc_brief.stderr
    assert "思考等级" in proc_brief.stdout
    assert "Low" in proc_brief.stdout


def test_img_tier_prioritizes_antigravity_builtin_image_generator():
    """验证 IMG 档位优先路由至 Antigravity 内置 image-generator (Nano Banana 内核)，保留 Gemini App 2.1/Pro 兼容"""
    orchestrator = ModelOrchestrator()

    for p in (
        "用反重力生图模型帮我画一张配网架构图",
        "帮我生成一张项目封面图和UI原型图",
    ):
        res = orchestrator.advise_task_tier(p)
        assert res["tier"] == "IMG", f"预期 IMG，实际 {res['tier']} ({p})"
        assert res["thinking_level"] == "low"
        assert res["allow_orchestrator"] is False
        assert "image-generator" in res["recommended_model"]
        assert "Nano Banana" in res["recommended_model"]
        assert "image-generator" in res["client_quick_pick"]
        assert "image-generator" in res["anti_overkill_tip"]
        assert "Redo with Pro" in res["safety_net"]
        assert "Nano Banana 2.1" in res["client_quick_pick"]

    poster_res = orchestrator.advise_task_tier("帮我生成一张多图融合的宣传海报信息图")
    assert poster_res["tier"] == "IMG"
    assert poster_res["thinking_level"] == "medium"
    assert poster_res["allow_orchestrator"] is False

    guide = ModelOrchestrator.format_daily_thinking_guide()
    assert "image-generator" in guide
    assert "Nano Banana" in guide
    assert "Nano Banana 2.1" in guide


def test_advise_for_app_shared_substrate_facade():
    """验证底座公共委托入口 advise_for_app 支持业务默认档位、内置生图与级联升级"""
    from agy_builder.model_orchestrator import advise_for_app

    r_form = advise_for_app("帮我做违章处罚通知单并塞签字图片")
    assert r_form["tier"] == "L2"
    assert r_form["thinking_level"] == "medium"
    assert r_form["subagent_model"] == "flash"
    assert r_form["allow_orchestrator"] is False
    assert r_form["substrate_source"] == "agy_builder.model_orchestrator"
    assert r_form["escalated"] is False

    r_img = advise_for_app("帮我生图画一张系统架构图")
    assert r_img["tier"] == "IMG"
    assert r_img["subagent_model"] == "image-generator"

    r_default = advise_for_app("帮我处理一下", default_tier="L3")
    assert r_default["tier"] == "L3"
    assert r_default["thinking_level"] == "high"
    assert r_default["subagent_model"] == "pro"
    assert r_default["routing_basis"] == "app_default_tier"

    r_esc = advise_for_app("普通改字", escalate_reason="三检未通过")
    assert r_esc["tier"] == "L4"
    assert r_esc["thinking_level"] == "high"
    assert r_esc["subagent_model"] == "pro"
    assert r_esc["allow_orchestrator"] is True
    assert r_esc["escalated"] is True
    assert r_esc["escalate_reason"] == "三检未通过"
    assert r_esc["substrate_source"] == "agy_builder.model_orchestrator"


def test_client_model_alias_map_and_ui_equivalent():
    """验证选模规则内部代号(Hydrogen/Neon/Carbon)与客户端UI实际模型名对照表"""
    from agy_builder.model_orchestrator import advise_for_app

    alias_map = ModelOrchestrator.get_client_model_alias_map()
    for key in ("Hydrogen", "Neon", "Carbon", "Orchestrator", "Nano Banana"):
        assert key in alias_map, f"缺少模型代号映射: {key}"
        assert alias_map[key].get("ui_names"), f"{key} 缺少客户端实际显示名列表"
    assert "Argon" not in alias_map

    all_ui_tokens = " ".join(
        name for meta in alias_map.values() for name in meta.get("ui_names", [])
    )
    for expected in (
        "Claude Opus",
        "Claude 4.6",
        "Gemini 3.8 Flash/Pro",
        "Orchestrator (Carbon)",
        "Gemini 4 Carbon (Medium/High · 无Extra档)",
    ):
        assert expected in all_ui_tokens, f"对照表缺少客户端显示名: {expected}"

    r_l2 = advise_for_app("日常单页通知单并塞签名")
    assert r_l2.get("client_ui_equivalent"), "advise_for_app 返回缺少 client_ui_equivalent 字段"
    r_l4 = ModelOrchestrator().advise_task_tier("百页标书深度体检与多模块重构")
    assert r_l4.get("client_ui_equivalent"), "advise_task_tier 返回缺少 client_ui_equivalent 字段"

    guide = ModelOrchestrator.format_daily_thinking_guide()
    assert "客户端下拉显示名" in guide
    assert "Claude Opus" in guide
    assert "Orchestrator (Carbon)" in guide
    assert "Argon 周池" not in guide
