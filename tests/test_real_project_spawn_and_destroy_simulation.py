# -*- coding: utf-8 -*-
"""
真实端到端全流程模拟与销毁测试套件
(Real E2E Project Lifecycle Simulation & Clean Teardown Test)

模拟一个真实新项目（如《短剧切片流水线》DramaSlicer）的完整生命周期：
1. 🪪 立卡阶段：生成 50 行以内的标准《项目卡》，校验要素与约束；
2. 🧪 前置实测：核验真实物理样本注入；
3. 🚀 穿甲弹实施：立三桩 (config + data + step1)，真实执行并产出首集分镜 JSON 物理工件；
4. 🔍 质量验收：断言产物结构、字段完整性与死线卡点；
5. 💥 物理销毁：全生命周期安全清理，断言零残留、零孤儿资产、原子级完全销毁。
"""

import os
import sys
import json
import shutil
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tests.test_project_card_workflow import validate_project_card


def test_real_project_lifecycle_simulation_and_destruction(tmp_path):
    """端到端真实模拟：项目卡 ➔ 前置核验 ➔ 穿甲弹实施 ➔ 首件产出 ➔ 物理销毁"""
    
    # -------------------------------------------------------------
    # 步骤 1: 建立新项目独立物理沙箱
    # -------------------------------------------------------------
    project_dir = tmp_path / "DramaSlicer"
    project_dir.mkdir(parents=True, exist_ok=True)
    assert project_dir.exists()

    # -------------------------------------------------------------
    # 步骤 2: 编写并验证 50 行标准《项目卡》
    # -------------------------------------------------------------
    card_path = project_dir / "PROJECT_CARD.md"
    project_card_content = """# 🪪 [项目卡] 《长篇小说多集短剧切片流水线》 (DramaSlicer)
> **业务定位**：将 10 万字小说长文本全自动切片为高情绪密度短剧分镜剧本
> **工程形态**：极简独立仓 | 启动模式: MODE_B (整文件复用)

### 1. 🎯 核心输入与输出契约
- **物理输入**：data/samples/ch01_raw.txt
- **物理交付**：output/episodes/ep_01.json

### 2. 🛠️ 标杆开源与旧工程复用
- **旧工程整文件复用**：从《手打写作台》复用 tools/text_cleaner.py
- **开源成熟轮子**：内置 json 与 re 正则分段引擎

### 3. 🚀 穿甲弹首件样件
- **开局三桩**：config.py + data/ + slice_first_episode.py
- **成立标志**：python slice_first_episode.py 成功生成 ep_01.json

### 4. 🚫 绝对红线
- 跑通 ep_01.json 之前，严禁引入多 Agent 复杂编排与庞大空壳目录

### 5. 🧪 物理验收门禁
- 运行指令：pytest tests/test_smoke.py
"""
    card_path.write_text(project_card_content, encoding="utf-8")

    # 验证项目卡合规性
    card_validation = validate_project_card(project_card_content, workspace_root=project_dir)
    assert card_validation["passed"], f"项目卡校验失败: {card_validation.get('reason')}"
    assert card_validation["line_count"] <= 50, "项目卡超出 50 行上限"

    # -------------------------------------------------------------
    # 步骤 3: 注入真实物理输入样本 (前置实测门禁)
    # -------------------------------------------------------------
    # 样本未落盘前 -> sample_exists 为 False
    assert not card_validation["sample_exists"]

    sample_dir = project_dir / "data" / "samples"
    sample_dir.mkdir(parents=True, exist_ok=True)
    raw_sample_file = sample_dir / "ch01_raw.txt"
    raw_novel_text = (
        "第一章 退婚风云\n"
        "“三年之期已到，纳兰小姐，你今日上门退婚，可曾想过三十年河东三十年河西？”"
        "萧炎双拳紧握，指甲深深掐入掌心。大厅内，纳兰嫣然面色清冷，"
        "身旁云岚宗执事冷笑道：“区区萧家废物，也配高攀云岚宗少宗主？这是聚气散，拿着它，解除婚约吧！”"
        "大堂众人议论纷纷，萧战怒发冲冠。萧炎冷笑一声，大步走向案桌，猛然拔剑在桌面上刻下一道深痕！"
        "“纳兰嫣然，不是你退我萧炎，而是我萧炎——休了你！”话音未落，全场死寂！"
    )
    raw_sample_file.write_text(raw_novel_text, encoding="utf-8")

    # 样本落盘后 -> sample_exists 为 True
    re_check = validate_project_card(project_card_content, workspace_root=project_dir)
    assert re_check["sample_exists"], "物理样本文件已落盘，前置实测核验通过"

    # -------------------------------------------------------------
    # 步骤 4: 穿甲弹实施（立三桩：config + data + step1）
    # -------------------------------------------------------------
    # 桩一：config.py
    config_file = project_dir / "config.py"
    config_file.write_text("""# -*- coding: utf-8 -*-
MAX_WORDS_PER_EPISODE = 500
MIN_WORDS_PER_EPISODE = 100
DEFAULT_OUTPUT_DIR = "output/episodes"
""", encoding="utf-8")

    # 桩二：数据目录已在步骤 3 建立

    # 桩三：穿甲弹脚本 slice_first_episode.py
    step1_script = project_dir / "slice_first_episode.py"
    step1_script.write_text("""# -*- coding: utf-8 -*-
import json
import re
from pathlib import Path
import config

def slice_episode_one(input_file: Path, output_dir: Path) -> Path:
    text = input_file.read_text(encoding="utf-8").strip()
    
    # 简单提取高情绪张力卡点
    sentences = [s.strip() for s in re.split(r"[。！？\\n]", text) if s.strip()]
    hook = sentences[0] if sentences else "开场钩子"
    cliffhanger = sentences[-1] if sentences else "生死悬念"
    
    episode_data = {
        "episode_id": 1,
        "title": "第1集：休妻誓约",
        "word_count": len(text),
        "hook_point": hook,
        "cliffhanger": cliffhanger,
        "scenes": [
            {
                "visual": "全景萧家正堂，剑拔弩张",
                "dialogue": text[:150]
            },
            {
                "visual": "特写萧炎拔剑刻桌，全场死寂",
                "dialogue": text[150:]
            }
        ]
    }
    
    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / "ep_01.json"
    out_file.write_text(json.dumps(episode_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_file

if __name__ == "__main__":
    inp = Path("data/samples/ch01_raw.txt")
    out = Path(config.DEFAULT_OUTPUT_DIR)
    res = slice_episode_one(inp, out)
    print(f"SUCCESS: Generated {res}")
""", encoding="utf-8")

    # -------------------------------------------------------------
    # 步骤 5: 真实执行穿甲弹，验证端到端物理产物
    # -------------------------------------------------------------
    output_dir = project_dir / "output" / "episodes"
    
    # 动态导入或执行穿甲弹逻辑
    sys.path.insert(0, str(project_dir))
    try:
        import slice_first_episode
        gen_file = slice_first_episode.slice_episode_one(raw_sample_file, output_dir)
        
        # 物理产物断言
        assert gen_file.exists(), "首件物理产物 ep_01.json 必须成功生成"
        assert gen_file.stat().st_size > 0, "首件产物不得为空文件"
        
        # 内容深层语义与断章卡点断言
        ep_json = json.loads(gen_file.read_text(encoding="utf-8"))
        assert ep_json["episode_id"] == 1
        assert "萧炎" in ep_json["cliffhanger"] or "死寂" in ep_json["cliffhanger"]
        assert len(ep_json["scenes"]) == 2
        assert ep_json["word_count"] > 100
    finally:
        if str(project_dir) in sys.path:
            sys.path.remove(str(project_dir))

    # -------------------------------------------------------------
    # 步骤 6: 物理销毁 (Atomic Clean Destruction)
    # -------------------------------------------------------------
    assert project_dir.exists(), "销毁前确认沙箱存在"
    
    # 执行原子级彻底清理
    shutil.rmtree(project_dir)
    
    # 断言销毁彻底无残留
    assert not project_dir.exists(), "项目沙箱必须被 100% 物理消除，零残留"
    assert not (tmp_path / "DramaSlicer").exists(), "目录彻底消除"
