"""
Antigravity 2.0 & Gemini Project Builder - Skill Sanitizer & Anti-Contamination Engine
跨工程私有技能污染检测与自动清洗重塑引擎
"""
import re
import os
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)

# 高武/玄幻特定黑名单特征词 (用于在非高武工程中排查盲拷污染)
GAOWU_SPECIFIC_KEYWORDS = [
    "苏白", "凡胎一至九重", "凡胎", "密室石门坎", "石门坎黄字",
    "雷鸣磁金", "圣城一级管制", "第七卫城", "操场抱团暗流",
    "教官平行问答", "丹田", "气海", "经脉受损", "残魂反噬"
]

class SkillSanitizer:
    """技能污染检测与题材动力学清洗器"""

    @classmethod
    def detect_contamination(cls, skill_text: str, project_context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """检测技能文本中是否存在跨题材残留或指标脱节"""
        conflicts = []
        detected_keywords = []
        ctx = project_context or {}
        domain = ctx.get("domain", "creative")
        genre = ctx.get("genre", "")
        target_words = ctx.get("target_word_count", "")

        # 1. 跨题材专有词检测
        is_gaowu = "gaowu" in genre.lower() or "高武" in genre or "玄幻" in genre
        if not is_gaowu:
            for kw in GAOWU_SPECIFIC_KEYWORDS:
                if kw in skill_text:
                    detected_keywords.append(kw)
                    conflicts.append(f"发现异构高武题材残留专有名词: 【{kw}】")

        # 2. 字数指标脱节检测
        if target_words:
            # 提取目标数字 (先去除千分位逗号)
            cleaned_target = target_words.replace(",", "").replace("，", "")
            target_nums = re.findall(r"\d+", cleaned_target)
            if target_nums and re.search(r"2[，,]?050\s*~\s*2[，,]?250", skill_text):
                if any(int(n) > 2300 for n in target_nums):
                    conflicts.append(f"字数指标脱节: 技能锁死 2,050~2,250 字，但项目要求 {target_words}")

        return {
            "is_contaminated": len(conflicts) > 0,
            "conflicts": conflicts,
            "detected_keywords": detected_keywords
        }

    @classmethod
    def sanitize(cls, skill_text: str, project_context: Optional[Dict[str, Any]] = None) -> str:
        """对污染技能执行题材动力学重塑与参数清洗"""
        ctx = project_context or {}
        genre = ctx.get("genre", "")
        protagonist = ctx.get("protagonist", "主角")
        target_words = ctx.get("target_word_count", "2,400 ~ 2,800 字")

        cleaned = skill_text

        # 1. 字数区间修正
        cleaned = re.sub(r"2[，,]050\s*~\s*2[，,]250\s*字", target_words, cleaned)
        cleaned = re.sub(r"2050\s*~\s*2250\s*字", target_words, cleaned)

        # 2. 题材与人物清洗
        is_romance = any(k in genre.lower() for k in ["romance", "chaebol", "言情", "财阀", "豪门", "霸总"])
        if is_romance:
            # 清除苏白及玄幻词汇
            cleaned = cleaned.replace("苏白内心与密室石门坎黄字", f"{protagonist}真实心智与暗线账本")
            cleaned = cleaned.replace("成数仅限苏白内心", f"真实身份与底牌仅限{protagonist}知悉")
            cleaned = cleaned.replace("凡胎一至九重或公斤力量", "真实家底与银行账户流水")
            cleaned = cleaned.replace("圣城一级管制的战略硬通货", "顶级门阀垄断的稀缺资本与特权资产")
            cleaned = cleaned.replace("雷鸣磁金", "苏黎世秘密债权")
            cleaned = cleaned.replace("操场抱团暗流与去反问连环套", "社交晚宴名利场暗流与微表情交锋")
            cleaned = cleaned.replace("教官平行问答流水账", "长辈/名流审视平行流水账")
            cleaned = cleaned.replace("教官", "主理人/长辈")
            cleaned = cleaned.replace("苏白", protagonist)
            cleaned = cleaned.replace("凡胎一至九重", "首尔各阶层门阀序列")
            cleaned = cleaned.replace("凡胎", "底层平民")
            cleaned = cleaned.replace("密室石门坎", "江南顶层复式隐秘保险柜")

            # 替换高武单兵死斗为豪门商战恶女修罗场
            if "死斗动作场景可为" in cleaned:
                cleaned = cleaned.replace("死斗动作场景可为 25%~40%，独行闭关修炼场景可为 20%~35%",
                                          "商战对赌博弈场景可为 45%~60%，独处复盘算计场景可为 25%~35%")

        # 3. 兜底清除残留关键词
        for kw in GAOWU_SPECIFIC_KEYWORDS:
            if kw in cleaned:
                cleaned = cleaned.replace(kw, "")

        return cleaned

    @classmethod
    def sanitize_project(cls, project_path: Union[str, Path]) -> Dict[str, Any]:
        """扫描并清洗指定工程中的全部私有技能"""
        root = Path(project_path).resolve()
        skills_dir = root / ".agents" / "skills"
        if not skills_dir.exists():
            return {"sanitized_count": 0, "cleaned_skills": []}

        # 自动推导项目上下文
        p_name = root.name.lower()
        context = {
            "domain": "creative" if any(k in p_name for k in ["小说", "财阀", "言情", "写作", "高武", "红楼"]) else "general",
            "genre": "chaebol_romance" if any(k in p_name for k in ["财阀", "言情", "霸总"]) else "general",
            "protagonist": "沈知念" if "财阀" in p_name else "主角",
            "target_word_count": "2,400 ~ 2,800 字" if "财阀" in p_name else "2,050 ~ 2,250 字"
        }

        # 尝试从 data/beats 中提取真实主角和字数
        beats_file = root / "data" / "beats" / "ch01_ch10_beats.json"
        if beats_file.exists():
            try:
                import json
                bdata = json.loads(beats_file.read_text(encoding="utf-8"))
                if isinstance(bdata, list) and len(bdata) > 0:
                    context["genre"] = "chaebol_romance"
            except Exception as e_beats:
                logger.debug("读取 beats 数据用于题材推导遇到异常 [%s]: %s", beats_file, e_beats)

        cleaned_skills = []
        for s_dir in skills_dir.iterdir():
            if s_dir.is_dir():
                skill_md = s_dir / "SKILL.md"
                if skill_md.exists():
                    try:
                        content = skill_md.read_text(encoding="utf-8", errors="replace")
                        rep = cls.detect_contamination(content, context)
                        if rep["is_contaminated"]:
                            clean_text = cls.sanitize(content, context)
                            skill_md.write_text(clean_text, encoding="utf-8")
                            cleaned_skills.append({
                                "skill_name": s_dir.name,
                                "path": str(skill_md),
                                "conflicts_cleared": rep["conflicts"]
                            })
                    except Exception as e:
                        logger.warning("清洗技能失败 [%s]: %s", skill_md, e)

        return {
            "sanitized_count": len(cleaned_skills),
            "cleaned_skills": cleaned_skills
        }
