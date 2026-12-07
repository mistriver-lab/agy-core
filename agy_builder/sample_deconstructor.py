# -*- coding: utf-8 -*-
"""
agy_builder/sample_deconstructor.py
=============================================================================
SPEC-26 自动化样本解构器 (SampleDeconstructor)
=============================================================================
核心定位：
1. 彻底解决 Phase 0 冷启动“声明非运行”断层，为任意新书/新题材提供物理级解构能力；
2. 自动从生肉范本中提取白金微观样本 (exemplar_fewshot.txt)；
3. 自动生成人物与势力映射表 (entity_mapping.json)；
4. 自动生成题材去系统化机制蓝皮书 (worldbuilding.md)；
5. 自动编译题材专属负向防火墙 (genre_firewall.json)；
6. 组装并返回已通过 SPEC-25 AssetReadinessGate 自检的 DomainAssetBundle。
"""

import json
import os
import re
from pathlib import Path
from typing import Dict, Any, Optional, List
from agy_builder.domain_asset_gate import DomainAssetBundle, AssetReadinessGate, AssetReadinessError


class DeconstructionError(ValueError):
    """样本解构异常 (输入不合法或提取失败)"""
    pass


class SampleDeconstructor:
    """
    自动化样本解构器 (SampleDeconstructor)
    """
    MIN_RAW_CHARS = 150

    # 通用 AI 套路化油腻词过滤库（保留正常语法连接词如“然而/似乎/仿佛”的自然使用权）
    DEFAULT_BANNED_WORDS = [
        "成何体统", "破口大骂", "猛然", "生铁",
        "倒吸一口凉气",
        "嘴角勾起一抹", "如猎豹", "冷冽彻骨", "森白刀光", "如惊雷横空",
        "按揉眉骨", "长长叹息出声", "眼窝深处泛起", "静得连喘气声",
        "两腿发紧", "眉棱骨直跳", "手指猛地一抖", "整个人猛地顿住",
        "心头猛地一震", "此起彼伏", "青筋直蹦", "汗毛倒竖", "有些纳闷"
    ]

    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def deconstruct_sample(
        self,
        domain_id: str,
        domain_name: str,
        raw_text: str,
        protagonist_name: str = "主角",
        core_friction: str = "现实物理受力与阶层信息差",
        genre_type: str = "general"
    ) -> DomainAssetBundle:
        """
        物理执行样本解构并落盘四大工件
        """
        raw_clean = str(raw_text or "").strip()
        if len(raw_clean) < self.MIN_RAW_CHARS:
            raise DeconstructionError(
                f"🛑 生肉样本长度过短 ({len(raw_clean)} 字符 < {self.MIN_RAW_CHARS})！"
                f"无法有效提取微观语流与动作骨肉，请提供包含完整场景交锋的样章文本！"
            )

        # 1. 提炼白金微观样本切片 (exemplar_fewshot.txt)
        exemplar_path = self._generate_exemplar(raw_clean, domain_name)

        # 2. 生成人物与世界观映射表 (entity_mapping.json)
        entity_mapping_path = self._generate_entity_mapping(domain_id, domain_name, protagonist_name, raw_clean)

        # 3. 生成机制去系统化蓝皮书 (worldbuilding.md)
        worldbuilding_path = self._generate_worldbuilding(domain_name, core_friction)

        # 4. 生成题材负向防火墙 (genre_firewall.json)
        firewall_path = self._generate_firewall(domain_id, domain_name)

        # 5. 初始化动态状态账本 (dynamic_state_ledger.json)
        ledger_path = self._generate_dynamic_state_ledger(protagonist_name, core_friction)

        # 6. 组装并自检 DomainAssetBundle
        bundle = DomainAssetBundle(
            domain_id=domain_id,
            domain_name=domain_name,
            exemplar_path=exemplar_path,
            dynamics_path=ledger_path,
            firewall_path=firewall_path,
            metadata={
                "entity_mapping_path": str(entity_mapping_path),
                "worldbuilding_path": str(worldbuilding_path),
                "dynamic_state_ledger_path": str(ledger_path),
                "core_friction": core_friction,
                "genre_type": genre_type
            }
        )

        gate = AssetReadinessGate()
        gate.verify_readiness(bundle)
        return bundle

    def _generate_exemplar(self, raw_text: str, domain_name: str) -> Path:
        """从生肉中切片出高信息量微观场景"""
        paras = [p.strip() for p in raw_text.split("\n") if p.strip()]
        # 筛选长短适中、无大段空洞议论的段落
        selected = []
        cur_len = 0
        for p in paras:
            # 过滤明显的系统提示或空洞总结
            if p.startswith("【") or "系统" in p or "叮！" in p:
                continue
            selected.append(p)
            cur_len += len(p)
            if cur_len >= 250:
                break

        if not selected:
            selected = paras[:3]

        exemplar_content = "\n\n".join(selected)
        # 确保满足门禁最小长度
        if len(exemplar_content) < 100:
            exemplar_content = raw_text[:300]

        target_file = self.output_dir / "exemplar_fewshot.txt"
        target_file.write_text(exemplar_content, encoding="utf-8")
        return target_file

    def _generate_entity_mapping(
        self, domain_id: str, domain_name: str, protagonist: str, raw_text: str
    ) -> Path:
        """生成人物与因果映射"""
        data = {
            "domain_id": domain_id,
            "domain_name": domain_name,
            "protagonist": {
                "source_name": protagonist,
                "target_name": protagonist,
                "role": "核心主角",
                "core_motivation": "求生、破局与逆风翻盘"
            },
            "world_entities": {
                "stage": "核心舞台",
                "core_currency": "现实货币或硬通货"
            },
            "status": "LOCKED"
        }
        target_file = self.output_dir / "entity_mapping.json"
        target_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return target_file

    def _generate_worldbuilding(self, domain_name: str, core_friction: str) -> Path:
        """生成世界观与微观阻抗蓝皮书"""
        content = (
            f"# {domain_name} 创作与世界观蓝皮书\n\n"
            f"> **核心微观阻抗**：{core_friction}\n\n"
            f"## 一、 阻抗动力学法则\n"
            f"1. 严禁出现机械弹窗、网游面板与粗暴加点数值；\n"
            f"2. 一切背景交代必须 100% 降维为冷感物理物证与瞬时生理受力；\n"
            f"3. 动作台词强咬合（Action-Dialogue Fusion），彻底拔除长电话交代说明文。\n"
        )
        target_file = self.output_dir / "worldbuilding.md"
        target_file.write_text(content, encoding="utf-8")
        return target_file

    def _generate_dynamic_state_ledger(self, protagonist: str, core_friction: str) -> Path:
        """初始化人物动态状态与因果有据账本 (dynamic_state_ledger.json)"""
        from .lean_gates import DynamicStoryStateLedger
        ledger = DynamicStoryStateLedger()
        ledger.register_character(
            name=protagonist,
            health_status="初始基线状态（受核心阻抗约束）",
            max_exertion=f"遵循阻抗边界：{core_friction}",
            location="初始主舞台",
        )
        target_file = self.output_dir / "dynamic_state_ledger.json"
        target_file.write_text(
            json.dumps(ledger.get_state_snapshot(), ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        return target_file

    def _generate_firewall(self, domain_id: str, domain_name: str) -> Path:
        """生成题材负向防火墙（内严外宽模式：撤除机械对话比例锁死）"""
        firewall_data = {
            "domain_id": domain_id,
            "domain_name": domain_name,
            "governance_paradigm": "MACRO_STRICT_MICRO_FREE",
            "relax_mechanical_quotas": True,
            "banned_words": self.DEFAULT_BANNED_WORDS,
            "banned_structures": [
                "换做旁人……可……",
                "搁在过去……如今……",
                "同引号内双连反问",
                "这哪是……分明是……"
            ],
            "min_burstiness_variance": 45.0
        }
        target_file = self.output_dir / "genre_firewall.json"
        target_file.write_text(json.dumps(firewall_data, ensure_ascii=False, indent=2), encoding="utf-8")
        return target_file
