# -*- coding: utf-8 -*-
"""
新项目极简卡工作流测试套件 (SPEC-19: Project Card Driven Architecture)
验证：
1. 项目卡规范结构与 50 行上限约束
2. 实测先行：缺乏真实物理输入样本时阻断实施
3. 研发大典 SKILL.md 契约合规
"""

import os
import re
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILL_MD_PATH = PROJECT_ROOT / ".agents" / "skills" / "project-builder" / "SKILL.md"

VALID_CARD_SAMPLE = """# 🪪 [项目卡] 《长篇小说多集短剧切片流水线》 (DramaSlicer)
> **业务定位**：将 10 万字小说长文本全自动切片为 50~80 集短剧分镜剧本
> **工程形态**：极简独立仓 | 启动模式: MODE_B (整文件复用)

### 1. 🎯 核心输入与输出契约
- **物理输入**：data/samples/source_sample.txt
- **物理交付**：output/episodes/ep_01.json

### 2. 🛠️ 标杆开源与旧工程复用
- **旧工程整文件复用**：从《手打写作台》整文件复制 tools/text_cleaner.py
- **开源成熟轮子**：采用 jieba 与标准 json/re 库

### 3. 🚀 穿甲弹首件样件
- **开局三桩**：config.py + data/ + slice_first_episode.py
- **成立标志**：python slice_first_episode.py 成功生成 ep_01.json

### 4. 🚫 绝对红线
- 跑通 ep_01.json 之前，严禁引入多 Agent 复杂编排

### 5. 🧪 物理验收门禁
- 运行指令：pytest tests/test_smoke.py
"""


def validate_project_card(card_text: str, workspace_root: Path = PROJECT_ROOT) -> dict:
    """验证项目卡结构与前置实测条件的纯标准库校验函数"""
    lines = [line.strip() for line in card_text.strip().splitlines() if line.strip()]
    
    # 1. 行数硬约束：必须 <= 50 行，防止形式主义长篇八股膨胀
    if len(lines) > 50:
        return {"passed": False, "reason": f"项目卡超过 50 行上限 (当前 {len(lines)} 行)，存在形式主义膨胀风险"}

    # 2. 核心 5 要素检查
    required_keywords = [
        ("业务定位", "缺乏业务定位"),
        ("核心输入与输出契约", "缺乏输入输出契约 (I/O Contract)"),
        ("标杆开源与旧工程复用", "缺乏开源或旧工程复用声明 (Reuse & Benchmark)"),
        ("穿甲弹首件样件", "缺乏首件样件穿甲弹标志 (Tracer Bullet)"),
        ("物理验收门禁", "缺乏物理测试验收门禁 (Verification Gate)")
    ]
    missing = [err for kw, err in required_keywords if kw not in card_text]
    if missing:
        return {"passed": False, "reason": f"项目卡缺少核心要素: {', '.join(missing)}"}

    # 3. 物理输入样本前置核验
    input_match = re.search(r"物理输入\*{0,2}[：:]\*{0,2}\s*([^\r\n]+)", card_text)
    if not input_match:
        return {"passed": False, "reason": "未声明具体的物理输入样本路径"}

    input_rel_path = input_match.group(1).strip().strip("`").strip("*").strip()
    target_sample_path = workspace_root / input_rel_path

    return {
        "passed": True,
        "line_count": len(lines),
        "input_sample_declared": input_rel_path,
        "sample_exists": target_sample_path.exists(),
        "target_sample_path": str(target_sample_path)
    }


class TestProjectCardWorkflow:
    """项目卡工作流先红后绿测试集"""

    def test_01_valid_card_structure_and_length_limit(self):
        """测试合规项目卡必须在 50 行内且包含全部 5 大核心要素"""
        res = validate_project_card(VALID_CARD_SAMPLE)
        assert res["passed"]
        assert res["line_count"] <= 50

    def test_02_bloated_card_is_rejected(self):
        """测试超过 50 行的冗长八股卡片被冷酷拒绝"""
        bloated_text = VALID_CARD_SAMPLE + "\n- 冗长说明行\n" * 40
        res = validate_project_card(bloated_text)
        assert not res["passed"]
        assert "超过 50 行上限" in res["reason"]

    def test_03_missing_core_sections_is_rejected(self):
        """测试缺少开源复用或首件样件标志的项目卡被拒绝"""
        incomplete_text = "# 🪪 [项目卡] 《测试项目》\n- 业务定位：测试\n- 物理输入：data/test.txt\n"
        res = validate_project_card(incomplete_text)
        assert not res["passed"]
        assert "缺少核心要素" in res["reason"]

    def test_04_pre_verification_gate_requires_real_sample_existence(self, tmp_path):
        """测试实测先行门禁：物理输入样本文件必须真实存在，拒绝空对空脑补"""
        card_content = (
            "# 🪪 [项目卡] 《样本探测应用》\n"
            "> **业务定位**：测试前置实测门禁\n"
            "### 1. 🎯 核心输入与输出契约\n"
            "- 物理输入：data/samples/sample_text.txt\n"
            "- 物理交付：output/result.json\n"
            "### 2. 🛠️ 标杆开源与旧工程复用\n"
            "- 开源成熟轮子：标准库\n"
            "### 3. 🚀 穿甲弹首件样件\n"
            "- 开局三桩：config.py + data/ + run.py\n"
            "### 4. 🚫 绝对红线\n"
            "- 严禁空壳脚手架\n"
            "### 5. 🧪 物理验收门禁\n"
            "- 运行指令：pytest\n"
        )
        # 1. 样本不存在时 -> sample_exists 为 False
        res_before = validate_project_card(card_content, workspace_root=tmp_path)
        assert res_before["passed"]
        assert not res_before["sample_exists"], "样本未落盘前必须标示未就绪"

        # 2. 物理样本落盘后 -> sample_exists 为 True
        sample_file = tmp_path / "data" / "samples" / "sample_text.txt"
        sample_file.parent.mkdir(parents=True, exist_ok=True)
        sample_file.write_text("真实业务小说切片样本内容", encoding="utf-8")

        res_after = validate_project_card(card_content, workspace_root=tmp_path)
        assert res_after["sample_exists"], "物理样本存在时前置实测核验通过"

    def test_05_skill_md_mandates_project_card_paradigm(self):
        """测试 project-builder SKILL.md 必须显式将【50行项目卡先行】作为新项目标准研发工序"""
        assert SKILL_MD_PATH.exists(), f"SKILL.md 必须存在于 {SKILL_MD_PATH}"
        content = SKILL_MD_PATH.read_text(encoding="utf-8")
        assert "项目卡" in content or "Project Card" in content
        assert "50 行" in content or "50行" in content
        assert "首件样件" in content or "Tracer Bullet" in content
