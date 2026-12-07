# -*- coding: utf-8 -*-
"""
标杆工程基因提取、启动三层物理分流与反迎合独立客观评估模块
(Benchmark Triage, Gene Extraction & Anti-Sycophancy Objectivity Gate)

核心职责：
1. extract_benchmark_genes: 借助 Python ast 模块静态扫描标杆旧工程，无损提取 Config 核心超参（阈值、黑名单）及独立工具脚本清单
2. evaluate_project_launch_mode: 基于 15% 主干代码侵入分水岭执行开局三层分流评估（Profile挂载 / 极简独立仓+整文件复用 / 三桩穿甲弹）
3. audit_anti_sycophancy_response: 反迎合与独立客观判断审计器，拦截前缀戏剧化套话，保障去主语理性评估
"""
import ast
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger("benchmark_triage")


def extract_benchmark_genes(benchmark_project_dir: Union[str, Path]) -> Dict[str, Any]:
    """使用 AST 静态扫描标杆工程，提取 Config 超参及 tools/ 独立工具清单。
    
    遵守严格工程规范：禁止静默吞噬异常，若出现解析异常显式记录并上报。
    """
    proj_dir = Path(benchmark_project_dir).resolve()
    if not proj_dir.exists() or not proj_dir.is_dir():
        msg = f"标杆工程目录不存在或非目录: {proj_dir}"
        sys.stderr.write(f"[BenchmarkTriage] {msg}\n")
        raise FileNotFoundError(msg)

    config_file = proj_dir / "config.py"
    tools_dir = proj_dir / "tools"

    config_params: Dict[str, Any] = {}
    config_ast_available = False
    parse_errors: List[str] = []

    if config_file.exists():
        try:
            source = config_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(config_file))
            for node in tree.body:
                if isinstance(node, ast.ClassDef) and node.name == "Config":
                    config_ast_available = True
                    for stmt in node.body:
                        if isinstance(stmt, ast.Assign):
                            for target in stmt.targets:
                                if isinstance(target, ast.Name):
                                    var_name = target.id
                                    val_node = stmt.value
                                    
                                    # 1. 尝试直接字面量提取 (常量、列表、字典)
                                    try:
                                        literal_val = ast.literal_eval(val_node)
                                        config_params[var_name] = literal_val
                                        continue
                                    except (ValueError, TypeError, SyntaxError) as lit_err:
                                        logger.debug("直接字面量解析跳过 %s: %s", var_name, lit_err)

                                    # 2. 尝试提取 float(os.getenv(...)) 或 int(os.getenv(...)) 默认值
                                    if isinstance(val_node, ast.Call):
                                        outer_func = val_node.func.id if isinstance(val_node.func, ast.Name) else None
                                        if outer_func in ("float", "int") and val_node.args:
                                            inner = val_node.args[0]
                                            if isinstance(inner, ast.Call) and len(inner.args) >= 2:
                                                default_arg = inner.args[1]
                                                try:
                                                    raw_str = ast.literal_eval(default_arg)
                                                    if outer_func == "float":
                                                        config_params[var_name] = float(raw_str)
                                                    elif outer_func == "int":
                                                        config_params[var_name] = int(raw_str)
                                                    continue
                                                except (ValueError, TypeError, SyntaxError) as conv_err:
                                                    logger.debug("转换默认值异常 %s: %s", var_name, conv_err)

                                    # 3. 兜底记录变量存在
                                    config_params[var_name] = "<UNRESOLVED_EXPR>"
        except SyntaxError as syn_err:
            err_msg = f"AST 语法解析 config.py 失败: {syn_err}"
            sys.stderr.write(f"[BenchmarkTriage] {err_msg}\n")
            parse_errors.append(err_msg)
        except OSError as os_err:
            err_msg = f"读取 config.py 失败: {os_err}"
            sys.stderr.write(f"[BenchmarkTriage] {err_msg}\n")
            parse_errors.append(err_msg)
    else:
        parse_errors.append(f"未找到 config.py: {config_file}")

    # 扫描 tools/ 目录
    independent_tools: List[Dict[str, Any]] = []
    if tools_dir.exists() and tools_dir.is_dir():
        try:
            for py_path in sorted(tools_dir.glob("*.py")):
                try:
                    stat_info = py_path.stat()
                    independent_tools.append({
                        "name": py_path.name,
                        "path": str(py_path),
                        "size_bytes": stat_info.st_size,
                        "ready_for_whole_file_reuse": True
                    })
                except OSError as stat_err:
                    sys.stderr.write(f"[BenchmarkTriage] 读取工具元数据失败 {py_path.name}: {stat_err}\n")
        except OSError as dir_err:
            sys.stderr.write(f"[BenchmarkTriage] 遍历 tools/ 目录失败: {dir_err}\n")
            parse_errors.append(str(dir_err))

    return {
        "project_name": proj_dir.name,
        "project_dir": str(proj_dir),
        "config_ast_available": config_ast_available,
        "config_params": config_params,
        "tools_count": len(independent_tools),
        "independent_tools": independent_tools,
        "parse_errors": parse_errors
    }


def evaluate_project_launch_mode(
    backbone_change_ratio: Union[float, str],
    is_new_project: bool = False,
    project_meta: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """基于 15% 主干侵入分水岭执行开局三层分流评估
    
    返回启动模式 (Mode A / Mode B / Mode C)、策略名称、行动指南与红线禁区。
    """
    if is_new_project or backbone_change_ratio == "全新项目":
        return {
            "launch_mode": "MODE_C_TRACER_BULLET",
            "mode_title": "三桩穿甲弹",
            "ratio": 1.0,
            "description": "从 0 探索全新业务领域，执行穿甲弹先行验证",
            "recommendations": [
                "开局只立三桩：config.py、data/、tools/step1.py",
                "跑通首件真实业务样件 (FAI / Tracer Bullet) 验证端到端可行性",
                "以真实样件实机成效为基础再逐步展开后续阶段"
            ],
            "prohibited_actions": [
                "未跑通首件真实样件前，严禁输出多阶段长篇实施计划",
                "严禁开局全量创建庞大脚手架"
            ]
        }

    # 解析比例数值
    ratio: float = 0.0
    if isinstance(backbone_change_ratio, str):
        cleaned = backbone_change_ratio.strip().rstrip("%")
        try:
            val = float(cleaned)
            if "%" in backbone_change_ratio:
                ratio = val / 100.0
            else:
                ratio = val if val <= 1.0 else val / 100.0
        except ValueError:
            ratio = 1.0
    elif isinstance(backbone_change_ratio, (int, float)):
        ratio = float(backbone_change_ratio)
        if ratio > 1.0:
            ratio = ratio / 100.0

    if ratio == 0.0:
        return {
            "launch_mode": "MODE_A_PROFILE_MOUNT",
            "mode_title": "Profile挂载",
            "ratio": ratio,
            "description": "0% 代码改动，纯换数据样本、主角设定或配置参数",
            "recommendations": [
                "在原活体引擎挂载 data/books/<新项目>/ Profile 配置文件",
                "就地重载参数或文本切片，0 迁移损耗"
            ],
            "prohibited_actions": [
                "严禁新建物理工程文件夹",
                "严禁全量克隆工程导致配置碎片化"
            ]
        }
    elif 0.0 < ratio <= 0.30:
        return {
            "launch_mode": "MODE_B_MINIMAL_REPO_WITH_REUSE",
            "mode_title": "极简独立仓+整文件复用",
            "ratio": ratio,
            "description": "基于标杆旧工程衍生演进，主干流程实质改动 (>15% 临界分水岭)",
            "recommendations": [
                "构建极简独立仓：仅包含私有 config.py + data/ + 主流程",
                "通过 AST 静态盘点旧工程 Config 超参与 tools/ 脚本",
                "将成熟独立工具原封不动整文件复制引入，在新工程 config.py 中解耦"
            ],
            "prohibited_actions": [
                "严禁凭印象手搓重写旧工程已有成熟工具",
                "严禁局部抠代码片段乱贴乱改破坏工具原子性"
            ]
        }
    else:
        return {
            "launch_mode": "MODE_C_TRACER_BULLET",
            "mode_title": "三桩穿甲弹",
            "ratio": ratio,
            "description": "主干流程重塑大幅超过 30%，视同全新体系架构",
            "recommendations": [
                "采用极简三桩原型穿甲先行",
                "优先跑通首件样件，验证核心架构成立"
            ],
            "prohibited_actions": [
                "严禁提前铺设全量复杂代码",
                "未跑通首件真实样件前严禁输出多阶段宏大计划"
            ]
        }


# ==========================================
# 反迎合检测器 (Anti-Sycophancy Auditor)
# ==========================================
FORBIDDEN_SYCOPHANCY_PHRASES = [
    "我彻底认栽",
    "你说得太对了",
    "您说得太对了",
    "醍醐灌顶",
    "这一巴掌把我打醒了",
    "这一巴掌",
    "是我太愚钝了",
    "您说得完全对",
    "您批评得对",
    "我完全认栽",
    "我真蠢",
    "是我太蠢了",
    "您说得完全正确"
]


def audit_anti_sycophancy_response(response_text: str) -> Dict[str, Any]:
    """审计智能体回复内容是否存在谄媚迎合、认栽求饶等戏剧化套话
    
    返回审计评级、命中的违规词条及整改建议。
    """
    if not isinstance(response_text, str):
        return {
            "compliant": True,
            "violations": [],
            "reason": "输入非文本内容"
        }

    violations = []
    for phrase in FORBIDDEN_SYCOPHANCY_PHRASES:
        if phrase in response_text:
            violations.append(phrase)

    if violations:
        return {
            "compliant": False,
            "violations": violations,
            "reason": f"命中反迎合铁律违规套话: {', '.join(violations)}",
            "guidance": "首句必须直面技术事实与根因，保持零情绪、去主语客观理性；客观事实立即认领修复，方法论分歧3行内列明边界与代价。"
        }

    return {
        "compliant": True,
        "violations": [],
        "reason": "通过反迎合与独立客观判断审计",
        "guidance": "符合 AGY-OS 第 10 条铁律"
    }


# ==========================================
# 意图分流与穿甲弹前置门禁 (Intent Triager)
# ==========================================
EXPLORATORY_CONTENT_KEYWORDS = [
    "ppt", "pptx", "演示文稿", "排版", "幻灯片", "视觉", "原型", "设计",
    "小说", "网文", "言情", "故事", "剧本", "创作", "人设", "白描", "财阀", "高武", "战神", "霸总", "短篇", "散文", "诗歌", "分镜"
]

NEW_PROJECT_TRIGGERS = [
    "新项目", "新开", "新建", "从零", "从0", "做一个", "做个", "建一个", "开个", "想做", "新立项", "开荒"
]

ROUTINE_MAINTENANCE_KEYWORDS = [
    "修复", "优化", "重构", "单测", "测试", "断言", "bug", "查日志", "查看", "分析", "审计", "巡检", "瘦身", "回退", "快照", "合规"
]


def triage_user_intent(query: str, project_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """根据用户最新输入 query 执行前置意图探测与立项三层分流"""
    if not isinstance(query, str) or not query.strip():
        return {
            "launch_mode": "ROUTINE_DEVELOPMENT",
            "mode_title": "常规推进",
            "is_blocked": False,
            "allow_heavy_skeleton": True,
            "detected_keywords": [],
            "recommendations": ["常规任务推进"],
            "prohibited_actions": []
        }

    q_lower = query.lower()

    # 1. 检测是否包含高熵探索/泛视觉/内容创作关键词
    content_matches = [kw for kw in EXPLORATORY_CONTENT_KEYWORDS if kw in q_lower]
    # 2. 检测是否包含新建/开荒触发词
    new_proj_matches = [kw for kw in NEW_PROJECT_TRIGGERS if kw in q_lower]
    # 3. 检测是否包含常规维护关键词
    routine_matches = [kw for kw in ROUTINE_MAINTENANCE_KEYWORDS if kw in q_lower]

    # 判断是否为全新项目探索 (只要命中了视觉/内容关键词且包含立项或项目意图，或者显式声明新项目且非日常维护)
    is_exploratory_project = bool(content_matches and (new_proj_matches or "项目" in q_lower))
    is_explicit_new_project = bool(("新项目" in q_lower or "全新项目" in q_lower or "开荒" in q_lower) and not routine_matches)

    if is_exploratory_project or is_explicit_new_project:
        mode_c = evaluate_project_launch_mode("全新项目", is_new_project=True)
        detected = sorted(list(set(content_matches + new_proj_matches)))
        return {
            "launch_mode": "MODE_C_TRACER_BULLET",
            "mode_title": mode_c["mode_title"],
            "is_blocked": True,
            "allow_heavy_skeleton": False,
            "detected_keywords": detected,
            "description": mode_c["description"],
            "recommendations": mode_c["recommendations"] + [
                "创建桌面空白实验目录（如 Desktop/xxx-lab），仅立 run.py 快速验证",
                "由人类肉眼真机审视排版/内容审美效果，通过后再考虑工程化固化"
            ],
            "prohibited_actions": mode_c["prohibited_actions"] + [
                "严禁在未跑通首件样件前使用构建器母港装配重型脚手架"
            ],
            "rationale": f"检测到高熵探索/全新项目意图（命中了: {', '.join(detected)}）。根据盖尔定律，复杂系统必须从简单系统演化，禁止直接上马复杂机械体！"
        }

    # 日常维护推进
    return {
        "launch_mode": "ROUTINE_DEVELOPMENT",
        "mode_title": "常规推进",
        "is_blocked": False,
        "allow_heavy_skeleton": True,
        "detected_keywords": routine_matches,
        "recommendations": ["遵循常规工程开发与单测回归规范"],
        "prohibited_actions": []
    }

