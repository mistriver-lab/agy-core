# -*- coding: utf-8 -*-
"""
agy_builder/domain_asset_gate.py
=============================================================================
SPEC-25 领域资产包契约、开新业务就绪度门禁与动态上下文装配器
=============================================================================
解决核心问题：
1. 彻底根除“开新书/开新业务 0 资产裸跑”导致的模型输出质量坍塌与 0.9992 绝红分；
2. 彻底消灭核心生成引擎中 `if book_id == 'A' else 'B'` 的打补丁式硬编码暗桩；
3. 推行契约化 DomainAssetBundle 与 ContextAssembler，实现领域资产热插拔与隔离。
"""

import os
from pathlib import Path
from typing import Dict, Optional, Tuple, List, Any


class AssetReadinessError(ValueError):
    """领域资产完备度门禁拦截异常 (未配齐黄金资产严禁开跑)"""
    pass


class FalseGreenDeliveryError(ValueError):
    """假绿冒名交付硬阻断异常 (严禁以本地自检分数冒充真机满绿)"""
    pass


class PlatformAIGCViolationError(ValueError):
    """平台真机 AIGC 判定超标拦截异常"""
    pass


class DomainAssetBundle:
    """
    领域资产包 (DomainAssetBundle)
    每个领域（如高武废土、韩高言情、公文报表）必须物理持有的资产契约。
    """
    def __init__(
        self,
        domain_id: str,
        domain_name: str,
        exemplar_path: Path,
        dynamics_path: Optional[Path] = None,
        firewall_path: Optional[Path] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.domain_id = str(domain_id).strip()
        self.domain_name = str(domain_name).strip()
        self.exemplar_path = Path(exemplar_path)
        self.dynamics_path = Path(dynamics_path) if dynamics_path else None
        self.firewall_path = Path(firewall_path) if firewall_path else None
        self.metadata = metadata or {}

    def load_exemplar(self) -> str:
        """加载黄金基因样本"""
        if not self.exemplar_path.exists():
            return ""
        return self.exemplar_path.read_text(encoding="utf-8").strip()

    def load_firewall_rules(self) -> str:
        """加载专属禁忌词或防火墙规则"""
        if self.firewall_path and self.firewall_path.exists():
            return self.firewall_path.read_text(encoding="utf-8").strip()
        return ""

    def __repr__(self) -> str:
        return f"<DomainAssetBundle id='{self.domain_id}' name='{self.domain_name}'>"


class AssetReadinessGate:
    """
    资产完备度强类型自检门禁 (AssetReadinessGate)
    在任务开跑或大模型生成前执行物理拦截，杜绝 0 资产裸跑。
    """
    PLACEHOLDER_KEYWORDS = ("TODO", "todo", "待补充", "占位符", "Lorem ipsum", "未提供")

    def __init__(self, min_exemplar_chars: int = 100):
        self.min_exemplar_chars = min_exemplar_chars

    def verify_readiness(self, bundle: DomainAssetBundle) -> Tuple[bool, str]:
        """
        物理核验领域资产就绪度
        :param bundle: 待核验的领域资产包
        :return: (True, 成功详情)
        :raises AssetReadinessError: 资产缺失或伪样本时硬阻断
        """
        # 1. 物理存在性核验
        if not bundle.exemplar_path.exists():
            raise AssetReadinessError(
                f"🛑 领域 '{bundle.domain_id}' ({bundle.domain_name}) 缺少专属黄金基因样本！\n"
                f"期望路径: {bundle.exemplar_path}\n"
                f"严禁 0 资产裸跑大模型，请先配齐经实测满绿验证的 Few-Shot 样本文件！"
            )

        content = bundle.load_exemplar()

        # 2. 占位符防呆拦截
        for kw in self.PLACEHOLDER_KEYWORDS:
            if kw in content:
                raise AssetReadinessError(
                    f"🛑 领域 '{bundle.domain_id}' 黄金基因样本包含非法占位符 ('{kw}')！\n"
                    f"严禁使用未实装的虚假草稿样本，必须提供真实通过真机质检的人类文本！"
                )

        # 3. 长度有效性核验
        if len(content) < self.min_exemplar_chars:
            raise AssetReadinessError(
                f"🛑 领域 '{bundle.domain_id}' 黄金基因样本过短 ({len(content)} 字符 < {self.min_exemplar_chars})！\n"
                f"无法形成有效的语流与语法牵引，请提供包含完整上下文的有效切片！"
            )

        return True, f"✅ 领域 '{bundle.domain_id}' 资产包自检就绪 (样本长度: {len(content)} 字符)"


class ContextAssembler:
    """
    动态上下文装配器 (ContextAssembler)
    彻底取代核心引擎内部的 `if book_id == 'A' else 'B'` 硬编码，
    以运行时热插拔方式动态拼装 System Prompt 与 User Content。
    """
    def __init__(self, gate: Optional[AssetReadinessGate] = None):
        self.gate = gate or AssetReadinessGate()

    def assemble_prompt(
        self,
        base_instruction: str,
        bundle: DomainAssetBundle,
        outline: str,
        system_prefix: str = ""
    ) -> str:
        """
        动态装配 Prompt
        """
        # 前置门禁强校验
        self.gate.verify_readiness(bundle)

        exemplar = bundle.load_exemplar()
        firewall = bundle.load_firewall_rules()

        parts = []
        if system_prefix:
            parts.append(system_prefix)

        parts.append(base_instruction.strip())

        # 动态挂载领域资产
        parts.append(f"\n\n【{bundle.domain_name} ({bundle.domain_id}) 100% 满绿白金实战标杆范例参考】：\n{exemplar}")

        if firewall:
            parts.append(f"\n\n【领域专属禁忌与防火墙规则】：\n{firewall}")

        parts.append(f"\n\n{outline.strip()}")

        return "\n".join(parts)


class DomainAssetRegistry:
    """
    领域资产注册中心 (DomainAssetRegistry)
    多租户/多业务工程统一挂载入口。
    """
    def __init__(self):
        self._bundles: Dict[str, DomainAssetBundle] = {}

    def register_bundle(self, bundle: DomainAssetBundle) -> None:
        self._bundles[bundle.domain_id] = bundle

    def get_bundle(self, domain_id: str) -> DomainAssetBundle:
        if domain_id not in self._bundles:
            raise AssetReadinessError(
                f"🛑 领域 '{domain_id}' 未注册！当前可用领域: {list(self._bundles.keys())}\n"
                f"请在工程配置或 book_router 中声明并挂载该领域的 DomainAssetBundle。"
            )
        return self._bundles[domain_id]

    def list_domains(self) -> List[str]:
        return list(self._bundles.keys())


class PlatformTruthGate:
    """
    真机事实对撞门禁 (PlatformTruthGate)
    彻底阻断“本地规则 100/100 自嗨假绿，平台真机迎头飘红”的交付漏洞。
    """
    MAX_ALLOWED_AIGC = 0.35
    MIN_LOCAL_SYNTAX_SCORE = 90.0

    def verify_delivery(
        self,
        chapter_id: str,
        local_syntax_score: float,
        external_aigc_score: Optional[float] = None,
        detector_name: str = "zhuque",
        claim_verified_pass: bool = False
    ) -> Dict[str, Any]:
        """
        物理校验交付凭证
        :param chapter_id: 章节标识 (如 '001', '002')
        :param local_syntax_score: 本地 AntiAIGCHumanizer 语法得分
        :param external_aigc_score: 腾讯朱雀或真机检测器 AIGC 分值 (0.0~1.0)
        :param detector_name: 检测平台名称 (默认 'zhuque')
        :param claim_verified_pass: 是否口头宣称 VERIFIED_PASS
        :return: 交付收据凭证
        """
        # 1. 拦截假绿冒名交付
        if claim_verified_pass or external_aigc_score is None:
            if external_aigc_score is None:
                raise FalseGreenDeliveryError(
                    f"🛑 章节 {chapter_id} 严禁将本地自嗨分数 ({local_syntax_score:.1f}分) 冒充为真机满绿！\n"
                    f"必须回填真机平台 ({detector_name}) 实测得分单！未完成真机质检前，状态必须锁定为 [REWORKING] 或 [TRIAL_PENDING]！"
                )

        # 2. 拦截真机超标
        if external_aigc_score > self.MAX_ALLOWED_AIGC:
            raise PlatformAIGCViolationError(
                f"🛑 章节 {chapter_id} 平台 ({detector_name}) 真机 AIGC 判定超标 ({external_aigc_score:.4f} > {self.MAX_ALLOWED_AIGC})！\n"
                f"必须触发靶向重铸，严禁交付！"
            )

        # 3. 校验本地基础分
        if local_syntax_score < self.MIN_LOCAL_SYNTAX_SCORE:
            raise AssetReadinessError(
                f"🛑 章节 {chapter_id} 本地语法健康度未达标 ({local_syntax_score:.1f} < {self.MIN_LOCAL_SYNTAX_SCORE})！"
            )

        return {
            "chapter_id": str(chapter_id),
            "status": "VERIFIED_PASS",
            "local_syntax_score": float(local_syntax_score),
            "external_aigc_score": float(external_aigc_score),
            "detector_name": str(detector_name)
        }

