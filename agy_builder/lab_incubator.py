# -*- coding: utf-8 -*-
"""
极简苗圃孵化器与工程毕业收编模块 (SPEC-31: Lean Lab Incubation & Project Graduation Engine)
践行“两权分立，静默待命”核心哲学：
1. 开荒期 (Phase 0 ~ Phase 1)：零骨架、零规则、零子代理，仅立极简 Desktop/<name>-lab/run.py；
2. 成熟收编期 (Phase 2)：人类真机验货满意后，一键收编装配 STATE.md、.agents、单测与快照装甲。
"""
import os
import json
import shutil
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

from .snapshot_manager import SnapshotManager

logger = logging.getLogger("lab_incubator")


class LabGraduationError(Exception):
    """毕业收编门禁异常"""
    pass


class LabIncubator:
    """极简苗圃与工程毕业两权分立中枢"""

    def __init__(self, desktop_dir: Optional[Union[str, Path]] = None):
        if desktop_dir:
            self.desktop_dir = Path(desktop_dir).resolve()
        else:
            self.desktop_dir = Path.home() / "Desktop"

    def create_lab(
        self,
        name: str,
        template_type: str = "generic",
        description: str = ""
    ) -> Dict[str, Any]:
        """创建桌面极简实验苗圃 (物理满足零规则、零骨架不变量)"""
        clean_name = name.strip().replace(" ", "_")
        if not clean_name.endswith("-lab"):
            folder_name = f"{clean_name}-lab"
        else:
            folder_name = clean_name

        lab_path = self.desktop_dir / folder_name
        lab_path.mkdir(parents=True, exist_ok=True)

        entry_point = lab_path / "run.py"
        if not entry_point.exists():
            if template_type.lower() in ["ppt", "pptx", "presentation"]:
                content = self._get_ppt_lab_template(clean_name, description)
            else:
                content = self._get_generic_lab_template(clean_name, description)
            entry_point.write_text(content, encoding="utf-8")

        gitignore = lab_path / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text("__pycache__/\n*.pyc\n.tmp/\n", encoding="utf-8")

        return {
            "status": "LAB_READY",
            "name": clean_name,
            "folder_name": folder_name,
            "lab_dir": str(lab_path),
            "entry_point": str(entry_point),
            "template_type": template_type,
            "message": f"极简实验苗圃已就绪: {lab_path}，已剥离所有母港复杂骨架，请直接在 run.py 极速试验！"
        }

    def graduate_lab(
        self,
        lab_dir: Union[str, Path],
        target_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """人类验货满意后，正式将 Lab 毕业收编为标准 AGY-OS 独立业务 App"""
        p_lab = Path(lab_dir).resolve()
        if not p_lab.exists() or not p_lab.is_dir():
            raise FileNotFoundError(f"实验苗圃目录不存在: {p_lab}")

        run_py = p_lab / "run.py"
        if not run_py.exists():
            raise LabGraduationError(f"苗圃中缺失核心入口 run.py: {p_lab}")

        # 毕业一票否决门禁: 必须实际运行并产出真实物理样件
        valid_artifacts = []
        for f in p_lab.iterdir():
            if f.is_file() and f.name not in ["run.py", ".gitignore"]:
                # 排除临时文件与缓存
                if not f.name.endswith(".pyc") and f.stat().st_size > 0:
                    valid_artifacts.append(f)

        if not valid_artifacts:
            raise LabGraduationError(
                f"🛑 【毕业门禁拦截】实验目录 [{p_lab.name}] 未检测到真实有效产物样件！"
                "严禁未经验证空转毕业，请先在终端运行 python run.py 跑通首件样件并人工验货！"
            )

        # 确定正式 App 名称与路径
        clean_app_name = target_name or p_lab.name.replace("-lab", "")
        clean_app_name = clean_app_name.strip().replace(" ", "_")
        target_app_dir = self.desktop_dir / clean_app_name
        target_app_dir.mkdir(parents=True, exist_ok=True)

        # 1. 复制核心代码与样件
        for item in p_lab.iterdir():
            if item.is_file():
                shutil.copy2(item, target_app_dir / item.name)
            elif item.is_dir() and item.name not in ["__pycache__", ".git"]:
                dest_sub = target_app_dir / item.name
                if not dest_sub.exists():
                    shutil.copytree(item, dest_sub)

        # 2. 注入标准 STATE.md
        state_file = target_app_dir / "STATE.md"
        if not state_file.exists():
            state_file.write_text(self._get_state_template(clean_app_name, p_lab.name, valid_artifacts), encoding="utf-8")

        # 3. 注入标准 .agents 规则沙箱与预算基线
        rules_dir = target_app_dir / ".agents" / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        gemini_rules = rules_dir / "GEMINI.md"
        if not gemini_rules.exists():
            gemini_rules.write_text(self._get_gemini_rules_template(clean_app_name), encoding="utf-8")
        budget_file = rules_dir / "bloat_budget.json"
        if not budget_file.exists():
            budget_file.write_text(self._get_bloat_budget_template(), encoding="utf-8")

        # 4. 注入标准 tests/test_smoke.py
        tests_dir = target_app_dir / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        smoke_test = tests_dir / "test_smoke.py"
        if not smoke_test.exists():
            smoke_test.write_text(self._get_smoke_test_template(clean_app_name), encoding="utf-8")

        # 5. 铺装物理基线快照与回退装甲
        SnapshotManager.arm_app(str(target_app_dir), description=f"从苗圃 {p_lab.name} 毕业收编物理基线快照")

        return {
            "status": "GRADUATED_PASS",
            "app_name": clean_app_name,
            "app_dir": str(target_app_dir),
            "source_lab": str(p_lab),
            "verified_artifacts": [f.name for f in valid_artifacts],
            "message": f"🎉 恭喜！[{clean_app_name}] 已从极简苗圃顺利毕业，正式装配母港安全装甲与 STATE.md 守护中枢！"
        }

    def _get_generic_lab_template(self, name: str, desc: str) -> str:
        return f"""# -*- coding: utf-8 -*-
\"\"\"
{name} 极简实验脚本 (Tracer Bullet v1)
描述: {desc or '开荒期极简示踪弹验证，跑通核心闭环'}
\"\"\"
import sys
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
from pathlib import Path

def main():
    print("🚀 [Tracer Bullet] 开始运行核心试验链路...")
    output_file = Path("sample_output.txt")
    output_file.write_text("Hello from {name} Tracer Bullet!\\n验证成功，产物就绪。\\n", encoding="utf-8")
    print(f"✅ 首件样件已生成: {{output_file.resolve()}}")

if __name__ == "__main__":
    main()
"""

    def _get_ppt_lab_template(self, name: str, desc: str) -> str:
        return f"""# -*- coding: utf-8 -*-
\"\"\"
{name} 原生矢量演示文稿实验脚本 (Tracer Bullet v1)
\"\"\"
import sys
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.shapes import MSO_SHAPE
from pptx.dml.color import RGBColor

def main():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    
    # 背景
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = RGBColor(0xF8, 0xFA, 0xFC)
    bg.line.color.rgb = RGBColor(0xF8, 0xFA, 0xFC)
    
    # 标题卡
    tb = slide.shapes.add_textbox(Inches(1.0), Inches(1.0), Inches(11.333), Inches(2.0))
    tf = tb.text_frame
    p = tf.paragraphs[0]
    p.text = "{name.upper()} 演示文稿样件"
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
    
    out_file = Path("sample_output.pptx")
    prs.save(str(out_file))
    print(f"✅ [Tracer Bullet] 演示样件成功落盘: {{out_file.resolve()}}")

if __name__ == "__main__":
    main()
"""

    def _get_state_template(self, app_name: str, lab_name: str, artifacts: List[Path]) -> str:
        art_names = "、".join([a.name for a in artifacts])
        return f"""# 🧭 项目状态与会话交接中枢 (STATE.md)
> 🚨 **反重力客户端智能体铁律**：每次开启新会话，首轮必须静默读取本文件，并在回复开头以 50 字以内给出【现场复原快照】。

## 📌 项目基本元数据
- **工程名称**：`{app_name}`
- **当前阶段**：`从极简苗圃 {lab_name} 毕业收编，正规化开发中`
- **运行环境/服务端口**：`独立桌面应用`
- **已核验样件资产**：`{art_names}`

---

## 🎯 当前核心推进焦点 (Active Focus)
`【从极简苗圃毕业完成正规收编】已通过真实物理样件对撞验证 ({art_names})；正式装配独立 STATE.md 与自动化单测；母港基线快照已封存，全面进入标准业务迭代！`

---

## 📋 任务推进看板
- [x] **【Phase 0~1 极简开荒验证】**：在 `{lab_name}` 中跑通真实样件并经人类验货满意；
- [x] **【Phase 2 母港正规收编】**：生成独立工程架构与自动化冒烟测试；
- [ ] **【Phase 3 业务深化演进】**：拓展更多核心功能。
"""

    def _get_gemini_rules_template(self, app_name: str) -> str:
        return f"""---
trigger: always_on
---
# {app_name} - 智能体协作与门禁总则

## 🛡️ 1. 现场复原铁律
每次开启新会话首轮必须读取根目录 `STATE.md` 并输出 <50 汉字的【现场复原快照】。

## 🧪 2. 物理满绿门禁
修改代码后严禁凭空宣称改好了，必须在终端执行 `pytest tests/test_smoke.py` 或 `python -m unittest tests/test_smoke.py`，呈现防伪满绿徽章。

## 🔒 3. 业务沙箱边界
本工程为独立桌面 App，严禁越权修改全局底座或其他桌面工程代码。
"""

    def _get_smoke_test_template(self, app_name: str) -> str:
        return f"""# -*- coding: utf-8 -*-
\"\"\"
{app_name} 基础冒烟自动化测试
\"\"\"
import unittest
from pathlib import Path

class TestSmoke(unittest.TestCase):
    def test_core_files_exist(self):
        root = Path(__file__).resolve().parent.parent
        self.assertTrue((root / "run.py").exists(), "核心代码 run.py 必须存在")
        self.assertTrue((root / "STATE.md").exists(), "状态中枢 STATE.md 必须存在")

if __name__ == "__main__":
    unittest.main()
"""

    def _get_bloat_budget_template(self) -> str:
        data = {
            "version": "1.0.0",
            "budget": {
                "always_on_max_bytes": 8192,
                "state_max_lines": 40,
                "root_entries_max": 40,
                "gemini_md_max_bytes": 3072,
                "require_trigger": True
            },
            "description": "反重力 2.0 启动体积与上下文预算基线"
        }
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"

