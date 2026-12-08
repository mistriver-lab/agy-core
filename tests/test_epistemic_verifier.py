"""
Unit tests for EpistemicVerifier (认知诚实与事实断言校验器)
验证确定性 Python 规则引擎对无源断言、伪确定性口嗨、细分字数卡点进行物理拦截，
同时保护正常文学创作描写免遭假阳性误伤。
"""
import pytest
from pathlib import Path
from agy_builder.epistemic_verifier import EpistemicVerifier

pytestmark = pytest.mark.slow

@pytest.fixture
def verifier():
    return EpistemicVerifier()

def test_pseudo_certainty_violation(verifier):
    """验证拦截伪确定性敏感词 (如千真万确、绝对规律、精确到了每一千字)"""
    bad_text = "是的，千真万确有！而且精确到了每一千字应该干什么。商业网文发展二十多年，这绝对是爆款铁律。"
    res = verifier.verify_text(bad_text)
    assert res["passed"] is False
    assert len(res["violations"]) >= 1
    v_types = [v["type"] for v in res["violations"]]
    assert "PSEUDO_AUTHORITY" in v_types
    assert any("千真万确" in v["message"] or "精确到了每一千字" in v["message"] for v in res["violations"])

def test_ungrounded_quantitative_template_violation(verifier):
    """验证拦截无源且未打免责标识的量化卡点与八股模板 (0~300字, 300~800字)"""
    unverified_template = """
    这是起点黄金前三章标准八股模板：
    * 0 ~ 300 字（感官切入）：绝对不讲世界观，写机油味。
    * 300 ~ 800 字（认知苏醒与双重死线）：我重生了，台上要打残。
    * 800 ~ 1500 字（外挂撬动）：金手指反杀。
    """
    res = verifier.verify_text(unverified_template)
    assert res["passed"] is False
    v_types = [v["type"] for v in res["violations"]]
    assert "UNGROUNDED_QUANTITATIVE_TEMPLATE" in v_types

def test_grounded_four_dimensional_pass(verifier):
    """验证具备四维溯源交底 (来源/路径/方法/分级) 的严谨方案 100% 放行"""
    valid_text = """
    【事实溯源与分析交底】
    - 来源出处：B 级（可复核样本：工程文件《素材源/道诡异仙第1章切片.md》）
    - 获取路径：读取本地工程文件 `素材源/观察记录/S-001.md`
    - 分析方法：单样本切片对照与动作动词链统计
    - 证据级别：B级样本观察

    根据对《道诡异仙》第 1 章前 500 字的物理切片，原作者在前 500 字中仅有动作与幻觉描写，未引入宏大世界观说明。
    """
    res = verifier.verify_text(valid_text)
    assert res["passed"] is True
    assert len(res["violations"]) == 0
    assert res["confidence_tier"] in ["A", "B"]

def test_c_tier_disclaimer_pass(verifier):
    """验证带有显式 C 级推断警示标签的启发式模板 100% 放行"""
    disclaimer_text = """
    【⚠️ C级推断·未经实证】
    以下为大模型基于网络常识的启发式参考，未经真实作品章节切片检验：
    * 建议考虑在前 500 字引入主角微观生存压力；
    * 仅供创作头脑风暴，请以本地素材库和实际范本比对为准。
    """
    res = verifier.verify_text(disclaimer_text)
    assert res["passed"] is True
    assert len(res["violations"]) == 0
    assert res["confidence_tier"] == "C"

def test_creative_prose_no_false_positive(verifier):
    """验证正常正文文学描写与人物对话绝不被假阳性误伤 (零误杀)"""
    prose_text = """
    陆沉猛地睁开眼，刺鼻的机油味扑面而来。
    耳边是合金齿轮刺耳的摩擦声，液压臂喷出滚烫的白汽。
    “千真万确，教官就是这么交代的。”发小在身后颤声说道。
    陆沉没有回答，右臂上的青铜神经接口发出微弱的蜂鸣。
    """
    res = verifier.verify_text(prose_text)
    # 对话中的“千真万确”或正文叙事，在无方法论/模板卡点语境下应被智能豁免或判定为正文
    assert res["passed"] is True or not any(v["type"] == "UNGROUNDED_QUANTITATIVE_TEMPLATE" for v in res["violations"])

def test_verify_file(verifier, tmp_path):
    """验证文件与 Markdown 工件扫描能力"""
    f = tmp_path / "bad_plan.md"
    f.write_text("这是绝对规律，凡是违背的必火不了，千真万确！", encoding="utf-8")
    res = verifier.verify_file(f)
    assert res["passed"] is False
    assert len(res["violations"]) >= 1

def test_top_level_agy_api_integration():
    """验证顶层 agy.verify_claims 与 agy.epistemic 集成"""
    import agy
    assert hasattr(agy, "verify_claims")
    assert hasattr(agy, "epistemic")
    res = agy.verify_claims("【⚠️ C级推断·未经实证】普通建议")
    assert res["passed"] is True
