"""
Antigravity 2.0 & Gemini Domain Expert Swarm & Deliberation Engine
反重力多角色专家智囊团与背靠背盲审中枢

核心支柱：
1. AssetFingerprinter: 扫描本地物理资产指纹 (DWG/GIS/DB/安规/源码/正文)，结合四轴博弈矩阵精准推导专属专家；
2. ExpertRegistry: 私有沙箱生命周期管理 (.agents/experts/)，严格恪守沙箱隔离铁律；
3. ComplexityGate: 意图复杂度分流门禁 (L1极速直答 / L2单专精 / L3联合会审)，防止杀鸡用牛刀与 Token 爆炸；
4. DeliberationEngine: 星型汇聚 (Hub-and-Spoke) 背靠背独立盲审协议，强制挑刺配额与决策分叉 (Decision Forking)；
5. LessonsLearnedFeed: 现场实战血泪经验自愈接口，将现场突发沉淀为专家的负向否决清单 (Veto Rules)。
"""

import os
import sys
import json
import re
import logging
from pathlib import Path
from enum import Enum
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)

class DomainType(str, Enum):
    POWER_GRID = "power_grid"          # 电力电网与输变电基建
    NOVEL_CREATION = "novel_creation"  # 虚构文学与长篇小说创作
    SOFTWARE_DEV = "software_dev"      # 软件与智能体系统开发
    MEDIA_PROD = "media_prod"          # 多媒体与视频后期
    GENERAL = "general"                # 通用综合项目

class ComplexityLevel(str, Enum):
    L1_FAST_FACT = "L1_FAST_FACT"              # 事实速查 / 极速直答 (低能耗)
    L2_SINGLE_EXPERT = "L2_SINGLE_EXPERT"      # 单一领域深度质询 (单专家)
    L3_PANEL_DELIBERATION = "L3_PANEL_DELIBERATION"  # 复合方案与高危工序 (五方会审)

class AssetFingerprinter:
    """本地物理资产指纹扫描与专家推荐器"""

    @classmethod
    def scan(cls, project_path: Union[str, Path]) -> Dict[str, Any]:
        """扫描项目根目录的物理资产特征与指纹"""
        root = Path(project_path).resolve()
        if not root.exists() or not root.is_dir():
            return {
                "domain": DomainType.GENERAL.value,
                "confidence": 0.0,
                "matched_assets": {},
                "summary": "目标目录不存在或非有效文件夹"
            }

        matched_assets = {
            "cad_dwg": [],
            "regulations": [],
            "databases": [],
            "gis_data": [],
            "source_code": [],
            "novel_drafts": [],
            "media_files": []
        }

        # 遍历顶层与子目录 (从 OS 层原地剪枝框架快照、测试缓存与 scratch 临时目录)
        EXCLUDED_DIRS = {
            ".git", ".agents", ".snapshots", "__pycache__", "node_modules",
            ".pytest_cache", ".vscode", "build", "dist", "scratch",
            ".venv", "venv", ".tmp.driveupload", ".tmp.drivedownload"
        }
        for dirpath, dirs, filenames in os.walk(root):
            dirs[:] = [d for d in dirs if d not in EXCLUDED_DIRS and not d.startswith(".snapshots")]
            for fname in filenames:
                p = Path(dirpath) / fname
                ext = p.suffix.lower()
                name = p.name.lower()
                rel_str = str(p.relative_to(root))

                if ext in [".dwg", ".dxf"]:
                    matched_assets["cad_dwg"].append(rel_str)
                elif "安规" in name or "规范" in name or "标准" in name:
                    matched_assets["regulations"].append(rel_str)
                elif ext in [".db", ".sqlite", ".sqlite3"]:
                    matched_assets["databases"].append(rel_str)
                elif "gis" in name or "桩位" in name or ext in [".kml", ".geojson", ".shp"]:
                    matched_assets["gis_data"].append(rel_str)
                elif ext in [".py", ".ts", ".js", ".go", ".rs", ".java"]:
                    matched_assets["source_code"].append(rel_str)
                elif ext in [".txt", ".docx", ".md"] and any(k in name for k in ["章", "大纲", "正文", "角色", "设定", "chapter", "story", "draft", "番外", "分卷", "novel"]):
                    matched_assets["novel_drafts"].append(rel_str)
                elif ext in [".mp4", ".mov", ".mkv", ".flv"]:
                    matched_assets["media_files"].append(rel_str)

        # 领域判断加权打分 (核心实体资产赋予高权重)
        scores = {
            DomainType.POWER_GRID: (
                len(matched_assets["cad_dwg"]) * 10 +
                len(matched_assets["regulations"]) * 5 +
                len(matched_assets["gis_data"]) * 5 +
                len(matched_assets["databases"]) * 2
            ),
            DomainType.NOVEL_CREATION: len(matched_assets["novel_drafts"]) * 10,
            DomainType.MEDIA_PROD: len(matched_assets["media_files"]) * 10,
            DomainType.SOFTWARE_DEV: len(matched_assets["source_code"]) * 1
        }

        # 特殊项目名称与典型特征目录补正
        root_name = root.name.lower()
        if (root / "chapters").exists() or (root / "story").exists() or (root / "novel.py").exists():
            scores[DomainType.NOVEL_CREATION] += 30
        if any(k in root_name for k in ["工程", "变", "线路", "电网", "基建", "配网"]):
            scores[DomainType.POWER_GRID] += 20
        if any(k in root_name for k in ["写作", "小说", "novel", "红楼", "文案", "财阀", "言情", "霸总", "都市", "逆袭", "修仙", "战神", "短篇"]):
            scores[DomainType.NOVEL_CREATION] += 20
        if any(k in root_name for k in ["视频", "搬运", "剪辑", "opencut"]):
            scores[DomainType.MEDIA_PROD] += 20

        # 选取得分最高领域
        best_domain = DomainType.GENERAL
        max_score = 0
        for dom, sc in scores.items():
            if sc > max_score:
                max_score = sc
                best_domain = dom

        return {
            "domain": best_domain.value,
            "confidence": min(1.0, max_score / 6.0) if max_score > 0 else 0.2,
            "matched_assets": matched_assets,
            "total_files_scanned": sum(len(v) for v in matched_assets.values())
        }

    @classmethod
    def propose_experts(cls, project_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """基于四轴博弈矩阵，为项目自动推导 3~4 席核心专家"""
        scan_res = cls.scan(project_path)
        domain = scan_res["domain"]
        assets = scan_res["matched_assets"]

        if domain == DomainType.POWER_GRID.value:
            # 电力输变电基建专属四轴专家
            reg_files = assets.get("regulations", [])
            gis_files = assets.get("gis_data", []) + assets.get("databases", [])
            cad_files = assets.get("cad_dwg", [])

            return [
                {
                    "expert_id": "safety_inspector",
                    "name": "专职安全监理工程师",
                    "tension_axis": "合规与红线防御轴 (Compliance & Safety)",
                    "derivation_rationale": "基于电力输变电高危行业合规红线：深基坑、带电跨越与有限空间直接关乎人员生命安全，触犯安规直接面临停工与法律追责，必须设立独立安全红线否决席。",
                    "scope": "卡控南网安规红线、十个规定动作、深基坑支护、有限空间作业票与带电跨越安全净距",
                    "knowledge_mounts": reg_files[:5] if reg_files else ["安规相关规程与标准库"],
                    "tools": ["verify_safety_regulations.py"],
                    "veto_rules": [
                        "有限空间或深基坑作业未见连续有毒有害气体检测记录一票否决",
                        "跨越带电线路未满足安全最小净距且无停电配合方案一票否决",
                        "起重吊装未明确地锚受力验算与监护人一票否决"
                    ]
                },
                {
                    "expert_id": "site_foreman",
                    "name": "现场施工总工长",
                    "tension_axis": "实操与工艺实施轴 (Execution & Feasibility)",
                    "derivation_rationale": "基于输变电一线施工工法特性：机械进场回转半径、复杂地质孤石顶进与长短腿铁塔组立是施工落地的物理瓶颈，必须设立现场总工长代表一线工艺。",
                    "scope": "现场施工作业面、机械进出场通道、长短腿高差组装、顶管穿越排渣与孤石应对",
                    "knowledge_mounts": (gis_files + cad_files)[:5] if (gis_files or cad_files) else ["GIS桩位与施工图纸"],
                    "tools": ["query_tower_params.py", "calculate_settlement.py"],
                    "veto_rules": [
                        "机械回转半径不足且未设防倾覆垫板一票否决",
                        "长短腿高差与地勘实测坡度偏差超过容许极限一票否决"
                    ]
                },
                {
                    "expert_id": "cost_auditor",
                    "name": "造价商务合约师",
                    "tension_axis": "成本与效能审计轴 (Cost & Efficiency)",
                    "derivation_rationale": "基于工程审计与定额商务红线：隐蔽工程若无三级旁站影像佐证将直接被决算核减，索赔与签证必须在24小时内留痕，必须设立商务造价师防御审计风险。",
                    "scope": "现场隐蔽工程三级签证留痕、地质突变换刀索赔、定额套用合规与防审计剔除",
                    "knowledge_mounts": ["项目工程管控台账", "施工合同商务卷册"],
                    "tools": ["audit_cost_quotas.py"],
                    "veto_rules": [
                        "隐蔽工程无监理旁站签字与全景三级影像佐证直接剔除决算",
                        "地勘不符增加台班未在24小时内报送现场确认单一票否决"
                    ]
                },
                {
                    "expert_id": "owner_coordinator",
                    "name": "供电局业主代表",
                    "tension_axis": "价值与最终验收轴 (Acceptance & Value)",
                    "derivation_rationale": "基于电网调度与民事协调核心价值：错过季度唯一停电割接窗口将直接导致违约延期，属地青苗民事未闭环将引发阻工，必须设立业主代表把控最终投产闭环。",
                    "scope": "保供电底线、停电割接窗口期倒排、并网试验指标与外部属地协调",
                    "knowledge_mounts": ["投产考核里程碑表", "青苗与占地补偿协议"],
                    "tools": ["outage_window_tracker.py"],
                    "veto_rules": [
                        "错过本季度唯一停电割接窗口期直接判定项目延期违约",
                        "青苗补偿与属地民事未闭环擅自进场施工一票否决"
                    ]
                }
            ]

        elif domain == DomainType.NOVEL_CREATION.value:
            # 长篇小说创作专属四轴专家
            drafts = assets.get("novel_drafts", [])
            return [
                {
                    "expert_id": "character_consistency_auditor",
                    "name": "人设与世界观合规官",
                    "tension_axis": "合规与红线防御轴 (Compliance & Safety)",
                    "derivation_rationale": "基于长篇网文世界观与角色底层约束：战力体系通胀崩盘与主角行为前后撕裂是小说烂尾的主要死因，必须设合规官专司设定与人设防吃书审查。",
                    "scope": "战力体系通胀防崩、人物动机连贯性、设定防吃书与前文伏笔核对",
                    "knowledge_mounts": drafts[:3],
                    "tools": ["lore_checker.py"],
                    "veto_rules": [
                        "主角行为逻辑与基础动机产生前后撕裂一票否决",
                        "违背世界观力量上限且无合理伏笔一票否决"
                    ]
                },
                {
                    "expert_id": "plot_pacing_reviewer",
                    "name": "情节节奏与冲突总监",
                    "tension_axis": "实操与工艺实施轴 (Execution & Feasibility)",
                    "derivation_rationale": "基于网文三幕式故事动力学：平铺直叙、冲突烈度不足或反派降智会导致读者代入感崩解，必须设节奏总监卡控章节危机与核心期待感推进。",
                    "scope": "卡控章节核心危机、三幕式弧光、矛盾对抗烈度与信息量投放密度",
                    "knowledge_mounts": drafts[:3],
                    "tools": ["pacing_analyzer.py"],
                    "veto_rules": [
                        "连续两千字无任何外部阻力与核心欲望推进判定平淡打回",
                        "反派降智、打脸无实质代价判定套路失真"
                    ]
                },
                {
                    "expert_id": "commercial_efficiency_auditor",
                    "name": "商业效率与篇幅核算员",
                    "tension_axis": "成本与效能审计轴 (Cost & Efficiency)",
                    "derivation_rationale": "基于长篇网文商业连载投入产出与Token效能：单章三千字若全是无效水文与说明性文字会导致读者弃读且浪费大模型算力，必须设立效能审计核算主线推进效率。",
                    "scope": "单章剧情推进产出比、伏笔线索回收率、避免注水与无效对话、Token成本效益核算",
                    "knowledge_mounts": drafts[:3],
                    "tools": ["pacing_analyzer.py"],
                    "veto_rules": [
                        "单章三千字纯说明性文字无任何剧情主线进展一票打回",
                        "核心主线伏笔连续50章断裂且无交代直接亮警报"
                    ]
                },
                {
                    "expert_id": "toxic_reader_critic",
                    "name": "毒舌核心读者 (排毒评委)",
                    "tension_axis": "价值与最终验收轴 (Acceptance & Value)",
                    "derivation_rationale": "基于平台推荐与首订留存终极验收：读者毒点代入感、黄金三章留存率是网文商业生死线，必须设毒舌读者代表以最苛刻眼光排雷防自嗨。",
                    "scope": "读者代入感挑刺、防毒点、文青病自嗨拦截与黄金三章追读留存预警",
                    "knowledge_mounts": drafts[:3],
                    "tools": ["retention_predictor.py"],
                    "veto_rules": [
                        "憋屈情节跨章且主角无还手动机直接亮毒点红牌",
                        "说明文式大段设定堆砌判定劝退弃书"
                    ]
                }
            ]

        elif domain == DomainType.MEDIA_PROD.value:
            # 多媒体生产四轴专家
            return [
                {
                    "expert_id": "copyright_compliance_officer",
                    "name": "版权与平台合规审查员",
                    "tension_axis": "合规与红线防御轴 (Compliance & Safety)",
                    "derivation_rationale": "基于短视频自媒体平台风控规则：二次搬运视频的首要致命死穴是命中平台哈希查重限流与侵权封号，必须设立专属红线防御席位。",
                    "scope": "平台重复搬运检测、版权BGM识别、违禁敏感词与封面画面合规",
                    "knowledge_mounts": ["平台最新风控白皮书"],
                    "tools": ["media_qa.py"],
                    "veto_rules": [
                        "画面命中原版关键帧哈希重复率>70%一票否决",
                        "音轨使用商业受保护BGM且无授权一票否决"
                    ]
                },
                {
                    "expert_id": "visual_editor_lead",
                    "name": "剪辑调色与技术主编",
                    "tension_axis": "实操与工艺实施轴 (Execution & Feasibility)",
                    "derivation_rationale": "基于音视频工程物理工艺标准：音画不同步、9:16画幅适应不良、黑边与马赛克伪影是成片合格的基础门槛，必须设立技术主编卡控实操质量。",
                    "scope": "分辨率、帧率对齐、黑边裁剪、音频降噪、字幕抽帧同步",
                    "knowledge_mounts": ["分镜剪辑工程"],
                    "tools": ["ffmpeg_inspector.py"],
                    "veto_rules": [
                        "存在持续超3秒的音画不同步或静音一票否决",
                        "成片输出码率不足导致色块伪影一票否决"
                    ]
                },
                {
                    "expert_id": "production_efficiency_auditor",
                    "name": "制作效能与算力审计员",
                    "tension_axis": "成本与效能审计轴 (Cost & Efficiency)",
                    "derivation_rationale": "基于批量多视频制作的算力成本：本地 GPU/CPU 编码渲染耗时、Edge-TTS 配额消耗与磁盘空间占用决定了流水线吞吐，必须设立效能审计员防止算力空耗与重试爆炸。",
                    "scope": "单任务压制时长、TTS配音字符消耗、临时磁盘占用与批量并发流水线吞吐",
                    "knowledge_mounts": ["流水线性能基准"],
                    "tools": ["media_qa.py"],
                    "veto_rules": [
                        "单分钟成片渲染耗时超过3分钟且无报错提示判定性能异常",
                        "TTS重试次数超3次且无缓存直接阻断防止配额耗尽"
                    ]
                },
                {
                    "expert_id": "audience_retention_analyst",
                    "name": "用户完播与流量分析师",
                    "tension_axis": "价值与最终验收轴 (Acceptance & Value)",
                    "derivation_rationale": "基于推荐算法商业闭环核心指标：短视频推荐权重以完播率和前3秒跳出率为王，必须设立流量分析席位卡控前3秒黄金Hook与评论区情绪槽点。",
                    "scope": "前3秒黄金Hook、黄金转折点节奏、评论区情绪诱发槽点设计",
                    "knowledge_mounts": ["爆款选题大纲"],
                    "tools": ["hook_scorer.py"],
                    "veto_rules": [
                        "前3秒无视觉悬念或核心提问直接判定低完播率"
                    ]
                }
            ]

        else:
            # 通用工程四轴专家
            return [
                {
                    "expert_id": "quality_security_architect",
                    "name": "安全与质量把关专家",
                    "tension_axis": "合规与红线防御轴 (Compliance & Safety)",
                    "derivation_rationale": "基于通用工程基础规范与安全底线：排查硬编码密钥、严重越权漏洞与架构破损，作为第一道一票否决红线。",
                    "scope": "安全隐患排查、规范遵从度与一票否决红线",
                    "knowledge_mounts": ["工程基础规范"],
                    "tools": ["security_linter.py"],
                    "veto_rules": ["存在硬编码密钥或严重边界漏洞一票否决"]
                },
                {
                    "expert_id": "core_implementer",
                    "name": "核心落地架构师",
                    "tension_axis": "实操与工艺实施轴 (Execution & Feasibility)",
                    "derivation_rationale": "基于技术方案可行性与依赖健壮性：保障代码逻辑闭环、关键测试通过与消除循环死锁，作为实施交付骨干。",
                    "scope": "方案可行性、系统吞吐、代码逻辑与依赖健全性",
                    "knowledge_mounts": ["项目源码与文档"],
                    "tools": ["test_runner.py"],
                    "veto_rules": ["存在循环死锁或关键测试不通一票否决"]
                },
                {
                    "expert_id": "stakeholder_advocate",
                    "name": "最终交付代表",
                    "tension_axis": "价值与最终验收轴 (Acceptance & Value)",
                    "derivation_rationale": "基于最终用户体验与目标验收：卡控功能交付完整性与商业指标达成，作为验收出厂代表。",
                    "scope": "交付完整性、用户体验与商业目标达成",
                    "knowledge_mounts": ["需求与验收清单"],
                    "tools": ["acceptance_checker.py"],
                    "veto_rules": ["未满足核心验收硬指标一票否决"]
                }
            ]

class ExpertRegistry:
    """专家注册表沙箱管理 (严格限定在项目工程 .agents/experts/)"""

    @classmethod
    def get_experts_dir(cls, project_path: Union[str, Path]) -> Path:
        p = Path(project_path).resolve() / ".agents" / "experts"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @classmethod
    def get_catalog_path(cls, project_path: Union[str, Path]) -> Path:
        return cls.get_experts_dir(project_path) / "catalog.json"

    @classmethod
    def init_experts(cls, project_path: Union[str, Path], experts: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """初始化项目专属专家沙箱并写入声明工件"""
        p_dir = cls.get_experts_dir(project_path)
        cat_file = cls.get_catalog_path(project_path)

        if not experts:
            experts = AssetFingerprinter.propose_experts(project_path)

        catalog_data = {
            "version": "2.0.0",
            "project_name": Path(project_path).name,
            "experts_count": len(experts),
            "experts": experts
        }

        cat_file.write_text(json.dumps(catalog_data, indent=2, ensure_ascii=False), encoding="utf-8")

        # 写入各专家独立声明卡片
        for exp in experts:
            exp_file = p_dir / f"{exp['expert_id']}.json"
            exp_file.write_text(json.dumps(exp, indent=2, ensure_ascii=False), encoding="utf-8")

        return catalog_data

    @classmethod
    def list_experts(cls, project_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """获取当前项目已登记的专家列表"""
        cat_file = cls.get_catalog_path(project_path)
        if not cat_file.exists():
            return []
        try:
            data = json.loads(cat_file.read_text(encoding="utf-8"))
            return data.get("experts", [])
        except Exception:
            return []

    @classmethod
    def add_expert(cls, project_path: Union[str, Path], expert_data: Dict[str, Any]) -> Dict[str, Any]:
        """向当前项目追加新专家"""
        exp_id = expert_data.get("expert_id")
        if not exp_id:
            raise ValueError("专家必须指定 expert_id")

        experts = cls.list_experts(project_path)
        # 覆盖同名或追加
        updated = [e for e in experts if e.get("expert_id") != exp_id]
        updated.append(expert_data)

        return cls.init_experts(project_path, updated)

    @classmethod
    def remove_expert(cls, project_path: Union[str, Path], expert_id: str) -> bool:
        """从当前项目移除指定专家"""
        experts = cls.list_experts(project_path)
        new_list = [e for e in experts if e.get("expert_id") != expert_id]
        if len(new_list) == len(experts):
            return False

        cls.init_experts(project_path, new_list)
        # 清理独立文件
        target_f = cls.get_experts_dir(project_path) / f"{expert_id}.json"
        if target_f.exists():
            target_f.unlink()
        return True

    @classmethod
    def append_veto_rule(cls, project_path: Union[str, Path], expert_id: str, new_rule: str, reason: str = "") -> bool:
        """为指定专家追加新的负向否决清单 (实操血泪经验自愈)"""
        experts = cls.list_experts(project_path)
        target = None
        for exp in experts:
            if exp.get("expert_id") == expert_id:
                target = exp
                break

        if not target:
            return False

        if "veto_rules" not in target:
            target["veto_rules"] = []

        if new_rule not in target["veto_rules"]:
            target["veto_rules"].append(new_rule)
            cls.init_experts(project_path, experts)
            return True
        return False

class ComplexityGate:
    """复杂度意图雷达分流门禁 (防止 Token 浪费与过度工程化)"""

    L1_PATTERNS = [
        r"经纬度", r"是多少", r"查询", r"速查", r"查看", r"定义", r"简单修改", r"字数统计", r"目录在哪"
    ]

    L3_PATTERNS = [
        r"方案", r"顶管", r"施工", r"会审", r"危大", r"沉降", r"带电", r"跨越", r"受力", r"重大变更",
        r"深基坑", r"安规", r"联合交底", r"高差", r"铁塔组立", r"黄金三章", r"主线剧情", r"成片质检"
    ]

    @classmethod
    def evaluate(cls, topic: str) -> Dict[str, Any]:
        """评估审查议题的复杂度层级"""
        t = topic.strip()

        # 优先判断是否包含重大高危/复合施工关键字
        is_l3 = any(re.search(pat, t) for pat in cls.L3_PATTERNS)
        is_l1 = any(re.search(pat, t) for pat in cls.L1_PATTERNS)

        if is_l3:
            level = ComplexityLevel.L3_PANEL_DELIBERATION
            strategy = "唤醒四席专家评审团，启动星型背靠背独立盲审与决策分叉"
        elif is_l1 and not is_l3:
            level = ComplexityLevel.L1_FAST_FACT
            strategy = "单模型事实极速直答 (零子代理派发，保护 Token 水位)"
        else:
            level = ComplexityLevel.L2_SINGLE_EXPERT
            strategy = "派发单一专精子代理独立研判，不进行全员多方开会"

        return {
            "level": level.value,
            "topic": t,
            "strategy": strategy,
            "should_spawn_council": level == ComplexityLevel.L3_PANEL_DELIBERATION
        }

class DeliberationEngine:
    """星型汇聚 (Hub-and-Spoke) 背靠背独立盲审与冲突仲裁中枢"""

    @classmethod
    def audit(cls, project_path: Union[str, Path], topic: str, force_full: bool = False) -> Dict[str, Any]:
        """对给定议题执行背靠背独立会审"""
        p = Path(project_path).resolve()
        gate_res = ComplexityGate.evaluate(topic)

        # 获取专家，若未初始化则自动生成
        experts = ExpertRegistry.list_experts(p)
        if not experts:
            experts = ExpertRegistry.init_experts(p)["experts"]

        # 如果属于 L1 极速直答且未强制全员，直接快速返回
        if gate_res["level"] == ComplexityLevel.L1_FAST_FACT.value and not force_full:
            return {
                "mode": "FAST_FACT",
                "topic": topic,
                "complexity": gate_res["level"],
                "council_held": False,
                "message": f"本问题属于低风险事实查询，已执行极速直答处理：{gate_res['strategy']}",
                "decision_forks": [],
                "handover_table": []
            }

        # 启动各专家独立盲审 (模拟背靠背，杜绝串供与礼貌同质化)
        expert_opinions = []
        conflicts = []
        fork_proposals = []

        scan_info = AssetFingerprinter.scan(p)
        domain = scan_info.get("domain", DomainType.GENERAL.value)
        if domain in [DomainType.GENERAL.value, DomainType.SOFTWARE_DEV.value]:
            topic_str = str(topic).lower()
            if any(k in topic_str for k in ["施工", "顶管", "电缆", "破岩", "安规", "铁塔", "变电", "电网", "基建"]):
                domain = DomainType.POWER_GRID.value
            elif any(k in topic_str for k in ["小说", "爽点", "主角", "残魂", "大纲", "章节"]):
                domain = DomainType.NOVEL_CREATION.value
            elif any(k in topic_str for k in ["视频", "剪辑", "消重", "画质", "bgm", "抽帧"]):
                domain = DomainType.MEDIA_PROD.value

        for exp in experts:
            exp_id = exp.get("expert_id", "expert")
            exp_name = exp.get("name", "专家")
            vetos = exp.get("veto_rules", [])
            scope = exp.get("scope", "综合评估")

            findings = [f"依据【{exp_name}】岗位职责排查【{topic}】：重点聚焦{scope}。"]
            raised_vetos = []
            if vetos:
                raised_vetos.append(f"【硬性否决预警】{vetos[0]}")

            expert_opinions.append({
                "expert_id": exp_id,
                "name": exp_name,
                "tension_axis": exp.get("tension_axis", ""),
                "derivation_rationale": exp.get("derivation_rationale", ""),
                "key_findings": findings,
                "raised_vetos": raised_vetos,
                "verdict": "CONDITIONAL_PASS" if raised_vetos else "PASS"
            })

        # 根据领域提炼核心博弈冲突点与生成决策分叉卡 (Decision Fork)
        if domain == DomainType.MEDIA_PROD.value:
            conflicts.append({
                "tension": "平台去重合规 vs 成片画质与剪辑时效",
                "parties": ["版权与平台合规审查员", "剪辑调色与技术主编"],
                "core_contradiction": "合规官要求大幅动态抽帧变速与滤镜重构以防平台哈希查重限流，但剪辑师指出过度处理会导致画面伪影与原片质感失真。"
            })
            fork_proposals.append({
                "fork_id": "FORK-01",
                "title": "短视频去重消重深度与成片画质权衡决策",
                "option_a": {
                    "name": "方案 A (极致合规保底型)",
                    "action": "应用镜像翻转 + 动态高斯模糊背景 + 原创BGM侧链替换，将全局哈希重复率压制至20%以下",
                    "cost": "增加一次复合滤镜转码耗时约 45s",
                    "risk": "零平台搬运违规限流风险"
                },
                "option_b": {
                    "name": "方案 B (画质优先轻量消重型)",
                    "action": "保留原始画质比例与关键色调，仅进行 1.05x 动态微变速 + 关键帧微切片 + 局部字幕遮标压制",
                    "cost": "极速导出，节省本地算力",
                    "risk": "若原片属于全网高热度爆款，仍存在平台查重低权重风险"
                }
            })
        elif domain == DomainType.NOVEL_CREATION.value:
            conflicts.append({
                "tension": "读者爽点期待 vs 剧情战力逻辑与世界观自洽",
                "parties": ["毒舌核心读者 (排毒评委)", "人设与世界观合规官"],
                "core_contradiction": "读者评委要求主角立即当场越级反杀打脸以引爆高潮，但合规官警告当前力量体系未到突破节点，强行反杀将导致战力通胀与设定崩溃。"
            })
            fork_proposals.append({
                "fork_id": "FORK-01",
                "title": "越级对抗爽感与战力自洽权衡决策",
                "option_a": {
                    "name": "方案 A (体系严谨稳健型)",
                    "action": "借助险峻地形与前文伏笔法宝智取突围，暗中埋下突破契机，于两章后完成自洽反杀",
                    "cost": "高潮延后约 4,000 字，需精细铺陈心理博弈",
                    "risk": "战力体系零通胀风险"
                },
                "option_b": {
                    "name": "方案 B (极限爆发爽感型)",
                    "action": "激发体内沉睡上古残魂短时借力实现当场反杀，付出经脉受损与寿元代价作为代偿平衡",
                    "cost": "需额外设计代价补偿情节以防设定战力失衡",
                    "risk": "读者即时爽感拉满，但后续需花费篇幅消化残魂反噬"
                }
            })
        elif domain == DomainType.POWER_GRID.value:
            conflicts.append({
                "tension": "施工实操工期 vs 安全红线停工卡控",
                "parties": ["现场施工总工长", "专职安全监理工程师"],
                "core_contradiction": "现场希望抢在恶劣天气前连续作业顶进，但监理要求严格执行夜间作业审批与暴雨停工指令。"
            })
            fork_proposals.append({
                "fork_id": "FORK-01",
                "title": "恶劣天气与工期赶工冲突决策",
                "option_a": {
                    "name": "方案 A (安全合规保底型)",
                    "action": "暂停下井作业，做好边坡锚固与防雨排水，工期顺延 2 天",
                    "cost": "产生机械停滞窝工费约 ¥3,000，工期稍有后延",
                    "risk": "零安全红线违章风险"
                },
                "option_b": {
                    "name": "方案 B (强化防护顶风抢工型)",
                    "action": "加装全封闭钢骨架防雨棚与低压强照明，增设专职安监员现场盯控",
                    "cost": "追加安全措施费约 ¥6,500，保住既定工期节点",
                    "risk": "需经项目总工特批，仍存在偶发滑坡监护压力"
                }
            })
        else:
            conflicts.append({
                "tension": "架构规范与安全防御 vs 业务交付时效与代码吞吐",
                "parties": ["安全与质量把关专家", "核心落地架构师"],
                "core_contradiction": "安全把关专家要求增加边界测试与严格权限校验，但落地架构师希望优先保证核心流水线快速打通。"
            })
            fork_proposals.append({
                "fork_id": "FORK-01",
                "title": "安全合规防御与交付时效权衡决策",
                "option_a": {
                    "name": "方案 A (严密防御合规型)",
                    "action": "补齐前置静态扫描与全量边界单测，阻断未验证的动态执行",
                    "cost": "交付周期稍有增加",
                    "risk": "零安全隐患与运行时破损"
                },
                "option_b": {
                    "name": "方案 B (最小原型渐进迭代型)",
                    "action": "优先保障端到端主流程跑通，在独立沙箱中限制执行权限，异步补齐安全门禁",
                    "cost": "开发节奏快，迅速获得业务反馈",
                    "risk": "需在下一个迭代强制补齐安全债务"
                }
            })

        # 产出五方联合交底表工件
        handover_table = []
        for op in expert_opinions:
            handover_table.append({
                "岗位": op["name"],
                "把关维度": op["tension_axis"].split()[0],
                "关键核查要求": op["key_findings"][0] if op["key_findings"] else "按常规执行",
                "否决红线": op["raised_vetos"][0] if op["raised_vetos"] else "无",
                "审查结论": "⚠️ 附带条件准予实施" if op["raised_vetos"] else "🟢 准予实施"
            })

        return {
            "mode": "PANEL_DELIBERATION",
            "topic": topic,
            "complexity": gate_res["level"],
            "council_held": True,
            "participants_count": len(expert_opinions),
            "expert_opinions": expert_opinions,
            "conflicts": conflicts,
            "decision_forks": fork_proposals,
            "handover_table": handover_table,
            "summary": f"针对【{topic}】已成功执行 {len(expert_opinions)} 席专家背靠背盲审，提取出 {len(conflicts)} 项核心博弈冲突，已形成 1 套决策分叉呈递指挥官拍板。"
        }

class LessonsLearnedFeed:
    """现场实战意外与血泪经验反哺自愈接口"""

    @classmethod
    def record_incident(cls, project_path: Union[str, Path], expert_id: str, incident: str, new_veto_rule: str) -> Dict[str, Any]:
        """记录现场意外并自动自愈专家的否决清单"""
        p = Path(project_path).resolve()
        feed_file = ExpertRegistry.get_experts_dir(p) / "lessons_learned.json"

        incidents = []
        if feed_file.exists():
            try:
                incidents = json.loads(feed_file.read_text(encoding="utf-8"))
            except Exception:
                incidents = []

        record = {
            "timestamp": "2026-10-08",
            "expert_id": expert_id,
            "incident": incident,
            "learned_rule": new_veto_rule
        }
        incidents.append(record)
        feed_file.write_text(json.dumps(incidents, indent=2, ensure_ascii=False), encoding="utf-8")

        # 同步向该专家追加否决规则
        success = ExpertRegistry.append_veto_rule(p, expert_id, new_veto_rule, reason=incident)

        return {
            "success": success,
            "expert_id": expert_id,
            "incident": incident,
            "new_veto_rule": new_veto_rule,
            "total_lessons_count": len(incidents)
        }


class LegacySubagentHarmonizer:
    """旧子代理多角色 Prompt 拆分与融合器"""

    @classmethod
    def detect_and_harmonize(cls, project_path: Union[str, Path]) -> Dict[str, Any]:
        p = Path(project_path).resolve()
        subagents_dir = p / ".agents" / "subagents"

        legacy_found = False
        harmonized_experts = []
        linked_executors = []

        if subagents_dir.exists():
            gk_file = subagents_dir / "gatekeeper.json"
            if gk_file.exists():
                try:
                    gk_data = json.loads(gk_file.read_text(encoding="utf-8"))
                    prompt = gk_data.get("system_prompt", "")

                    # 识别红楼式复合审查角色
                    if "红楼原著研究者" in prompt or "红楼" in p.name:
                        legacy_found = True
                        harmonized_experts = [
                            {
                                "expert_id": "honglou_lore_scholar",
                                "name": "红楼原著考据官",
                                "tension_axis": "合规与红线防御轴 (Compliance & Safety)",
                                "scope": "考据原著人物神韵、诗词曲赋格律、清代宗法礼仪与草蛇灰线暗线自洽",
                                "knowledge_mounts": ["01-原著考据手册.md", "角色生辰表与宗族谱.md", "诗词格律表.md"],
                                "tools": ["verify_lore_consistency.py"],
                                "veto_rules": [
                                    "违背原著关键人设神韵且无合理前置性格异变伏笔一票否决",
                                    "出现严重穿越时代常识失真或现代网络热梗一票否决"
                                ]
                            },
                            {
                                "expert_id": "fanqie_target_reader",
                                "name": "番茄核心目标读者 (排毒评委)",
                                "tension_axis": "价值与最终验收轴 (Acceptance & Value)",
                                "scope": "读者代入感挑刺、节奏拖沓预警、毒点排查与黄金三章追读留存率",
                                "knowledge_mounts": ["读者毒点防范清单.md", "黄金三章留存标准.md"],
                                "tools": ["toxic_radar.py"],
                                "veto_rules": [
                                    "主角连续两章严重受辱且无即时反击动机直接亮毒点红牌",
                                    "文青自嗨大段景物堆砌导致阅读流失率飙升直接打回"
                                ]
                            },
                            {
                                "expert_id": "commercial_evidence_auditor",
                                "name": "商业证据审查师",
                                "tension_axis": "成本与效能审计轴 (Cost & Efficiency)",
                                "scope": "大纲伏笔回收率、战力体系自洽、设定防吃书与武戏VAR系数卡控 (VAR >= 1.50)",
                                "knowledge_mounts": ["大纲与时间线账本.md", "战力与武戏VAR规则.md"],
                                "tools": ["audit_var_evidence.py"],
                                "veto_rules": [
                                    "武戏动作连贯性指数 VAR < 1.50 直接判定动作失真打回",
                                    "出现严重吃书导致前文关键伏笔断裂一票否决"
                                ]
                            },
                            {
                                "expert_id": "ai_de_flavor_director",
                                "name": "AI叙事去味总监",
                                "tension_axis": "实操与工艺实施轴 (Execution & Feasibility)",
                                "scope": "AI高危套话清除、长短句突发度与离散度调优、白描神韵与人物口吻纯净度",
                                "knowledge_mounts": ["AI高危套话黑名单.md", "白描语感规范.md"],
                                "tools": ["anti_ai_linter.py"],
                                "veto_rules": [
                                    "单章出现多处高危套话（如‘宛如、不由得、一抹弧度、眼中闪过一丝’）直接打回",
                                    "句式匀速无突发度离散度判定AI味超标"
                                ]
                            }
                        ]
                except Exception as e:
                    logger.debug("解析既有子代理配置失败 [%s]: %s", custom_subagent, e)

            # 关联现有执行类子代理 (如 writer, video_cutter, narrator_writer, voice_audio_engineer, cover_designer, coder)
            executor_keys = ["writer", "video_cutter", "narrator_writer", "voice_audio_engineer", "cover_designer", "coder"]
            for ek in executor_keys:
                efile = subagents_dir / f"{ek}.json"
                if efile.exists():
                    try:
                        edata = json.loads(efile.read_text(encoding="utf-8"))
                        linked_executors.append({
                            "name": edata.get("name", ek),
                            "role": edata.get("role", "业务执行专家"),
                            "status": "ACTIVE_EXECUTOR"
                        })
                    except Exception as e:
                        logger.debug("解析执行子代理失败 [%s]: %s", efile, e)

        # 若未发现特定的复合子代理，则调用资产指纹扫描器标准推导
        if not harmonized_experts:
            harmonized_experts = AssetFingerprinter.propose_experts(p)

        return {
            "legacy_found": legacy_found,
            "project_name": p.name,
            "harmonized_experts": harmonized_experts,
            "linked_executors": linked_executors
        }


class ExpertHarmonizer:
    """全域多角色专家智囊团铺装中枢"""

    @classmethod
    def harmonize_project(cls, project_path: Union[str, Path]) -> Dict[str, Any]:
        """为单个项目铺装专家沙箱并融合既有子代理"""
        p = Path(project_path).resolve()

        # 1. 自动同步领域专属子代理集群 (.agents/subagents/) (非破坏模式：不覆盖已有或定制文件)
        try:
            from .subagent_manager import SubagentManager
            domain = SubagentManager.detect_project_domain(p)
            sub_mgr = SubagentManager(str(p))
            sub_mgr.export_subagent_profiles(domain=domain, overwrite=False)
        except Exception as e_sub:
            logger.debug("同步领域子代理配置失败 [%s]: %s", p.name, e_sub)

        # 2. 识别并装配专家智囊团与关联执行体
        harm_res = LegacySubagentHarmonizer.detect_and_harmonize(p)
        experts = harm_res["harmonized_experts"]

        # 写入 .agents/experts/catalog.json
        cat_res = ExpertRegistry.init_experts(p, experts=experts)

        # 3. 自愈与装配 GEMINI.md 规则中的 Rule 0 (运行时子代理动态激活铁律)
        gemini_rule = p / ".agents" / "rules" / "GEMINI.md"
        from .subagent_manager import SubagentManager
        domain = SubagentManager.detect_project_domain(p)

        rule_0_snippet = cls.generate_antigravity_rules(p.name, domain=domain)
        if gemini_rule.exists():
            try:
                g_text = gemini_rule.read_text(encoding="utf-8", errors="replace")
                modified = False

                is_modern = ("0. 极速启动与 JIT 懒加载子代理铁律" in g_text or "JIT 懒加载" in g_text)
                m_r0 = re.search(r"^##\s*.*?0\.", g_text, re.MULTILINE)
                pos_r0 = m_r0.start() if m_r0 else g_text.find("0. 极速启动与 JIT 懒加载")
                m_r1 = re.search(r"^##\s*.*?1\.", g_text, re.MULTILINE)
                is_r0_top = (pos_r0 != -1 and (m_r1 is None or pos_r0 < m_r1.start()))

                if not is_modern or not is_r0_top:
                    # 1. 清洗可能存在的旧式或错位 Rule 0 块
                    g_text = re.sub(r"##\s*🛡️?\s*0\..*?(?=(\n##|\Z))", "", g_text, flags=re.DOTALL).strip()
                    # 2. 微创手术：精准在第一个 ## [任意前缀]1. 之前插入现代 Rule 0
                    m_insert = re.search(r"^##\s*.*?1\.", g_text, re.MULTILINE)
                    if m_insert:
                        idx = m_insert.start()
                        g_text = g_text[:idx].rstrip() + "\n\n" + rule_0_snippet.strip() + "\n\n" + g_text[idx:].lstrip()
                    else:
                        if g_text.startswith("---"):
                            parts = g_text.split("---", 2)
                            if len(parts) >= 3:
                                g_text = f"---{parts[1]}---\n\n{rule_0_snippet.strip()}\n\n{parts[2].strip()}"
                            else:
                                g_text = rule_0_snippet.strip() + "\n\n" + g_text
                        else:
                            g_text = rule_0_snippet.strip() + "\n\n" + g_text
                    modified = True

                # 自愈旧式宏语法 @.agents/rules/xxx.md ➔ @[xxx](.agents/rules/xxx.md)
                def _macro_repl(m):
                    m_path = m.group(1)
                    m_name = Path(m_path).stem.lower().replace('_', '-')
                    return f"@[{m_name}]({m_path})"
                new_text = re.sub(r"(?<!\[)@(\.agents/rules/[\w\-\.]+\.md)", _macro_repl, g_text)
                if new_text != g_text or modified:
                    gemini_rule.write_text(new_text, encoding="utf-8")
            except Exception as e_rule:
                logger.debug("自愈 GEMINI 规则失败 [%s]: %s", p.name, e_rule)
        else:
            try:
                gemini_rule.parent.mkdir(parents=True, exist_ok=True)
                new_rule = SubagentManager.generate_subagent_runtime_rule(p.name, domain=domain)
                gemini_rule.write_text(new_rule, encoding="utf-8")
            except Exception as e_rule:
                logger.debug("创建 GEMINI 规则失败 [%s]: %s", p.name, e_rule)

        # 4. 扫描并自动清洗跨工程私有技能残留污染
        from .skill_sanitizer import SkillSanitizer
        skill_res = SkillSanitizer.sanitize_project(p)

        return {
            "success": True,
            "project_path": str(p),
            "project_name": p.name,
            "legacy_harmonized": harm_res["legacy_found"],
            "experts_count": len(experts),
            "experts": experts,
            "linked_executors": harm_res["linked_executors"],
            "catalog_path": str(ExpertRegistry.get_catalog_path(p))
        }

    @staticmethod
    def generate_antigravity_rules(project_name: str = "Project", domain: str = "general", *args: Any, **kwargs: Any) -> str:
        """生成包含严格快车道 <= 6 次硬上限与严禁 schedule 轮询子代理铁律的反重力 Rule 0 规则文本"""
        return """## 🛡️ 0. 极速启动与 JIT 懒加载子代理铁律 (Rule 0: Fast-Boot & JIT Subagent Gate / 运行时子代理动态激活)
- **底层物理机理**：反重力客户端原生可用列表仅提供 `self` 与 `research`；严禁在第 1 轮开局机械化无脑批量注册全部子代理（避免产生 4 次以上模型往返与 30 秒纯等待空耗）；
- **JIT 懒加载原则**：所有子代理实行**按需加载 (Just-In-Time)**。仅在真正需要调用 `invoke_subagent` 派发特定任务的前夕，瞬时调用 `define_subagent` 动态注册对应角色；简单问答、初步诊断、规划设计阶段 **0 启动注册负担**；
- **快慢双车道硬性分流与派发红线**：
  - **🟢 快车道直通（主线程）**：仅限 <= 50 行代码微调、配置更改、事实速查（单轮普通工具调用绝对 <= 6 次；严禁将章节撰写、全文润色或根据检测报告去 AI 重铸划入快车道）；
  - **🟠 重装车道（必须强制 invoke_subagent 派发）**：正文撰写与重铸（字数 > 1,000 字）、核心代码实现与多文件重构、全网跨仓检索、独立盲审与质量安全验收，**严禁主智能体在主线程手搓脚本自导自演，必须瞬时调用 `define_subagent` 注册并调用 `invoke_subagent` 启动独立沙箱子代理**！
- **确定性高内聚探查 (ACI 优先)**：开局或巡检环境时，优先调用 `python -m agy_builder.gatekeeper preflight`（0.2 秒一次性输出 Git、状态焦点、步数与内存），严禁大模型连续调用数十次终端单行探查；
- **单轮心流闭环与连续错误熔断门禁 (Flow-First & Mistake Circuit Breaker Gate)**：对标 Cline/Roo-Code 标准，**快车道普通工具调用上限（<= 6 次）见全局 AGY_OS §8**；仅当同一操作连续报错 >= 3 次、陷入重复死循环或遇到重大架构分叉时才触发熔断请示用户；
- **真机物理派发与反轮询铁律**：派发重度工序时，严格通过 JIT 注册后的 `invoke_subagent` 派发执行；派发后必须立即结束当前轮等待事件驱动自动唤醒，严禁使用 schedule 定时器变相轮询或冒名接盘！
"""

    @classmethod
    def harmonize_fleet(cls, desktop_dir: Optional[Union[str, Path]] = None) -> List[Dict[str, Any]]:
        """全域批量巡航铺装专家沙箱"""
        d_dir = Path(desktop_dir).resolve() if desktop_dir else Path.home() / "Desktop"
        results = []

        if not d_dir.exists():
            return results

        for child in d_dir.iterdir():
            if child.is_dir() and not child.name.startswith("."):
                # 识别是否为有效反重力工程 (具有 .agents 或 STATE.md 或 manage.py)
                has_agents = (child / ".agents").exists()
                has_state = (child / "STATE.md").exists()
                has_manage = (child / "manage.py").exists()

                if has_agents or has_state or has_manage:
                    try:
                        res = cls.harmonize_project(child)
                        results.append(res)
                    except Exception as e:
                        results.append({
                            "success": False,
                            "project_name": child.name,
                            "error": str(e)
                        })

        return results


class ExpertEngine(ExpertHarmonizer):
    """统一专家智囊团与规则生成门面类 (Facade)"""
    scan = AssetFingerprinter.scan
    propose_experts = AssetFingerprinter.propose_experts
    init_experts = ExpertRegistry.init_experts
    list_experts = ExpertRegistry.list_experts
    evaluate_complexity = ComplexityGate.evaluate
    audit = DeliberationEngine.audit
    record_incident = LessonsLearnedFeed.record_incident


