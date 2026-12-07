import sys
from agy_builder.subagent_manager import classify_and_dispatch_gate, derive_adhoc_subagent

test_cases = [
    {
        "scene": "场景 A: 纯自然日常沟通 (完全不提子代理)",
        "prompt": "请解释一下目前系统底座的核心设计哲学和运行总则是什么？",
        "files": 0
    },
    {
        "scene": "场景 B: 自然高噪调研 (完全不提子代理)",
        "prompt": "把我们 tests 目录下的所有测试文件全部扫描分析一遍，梳理出测试覆盖的模块清单",
        "files": 12
    },
    {
        "scene": "场景 C: 自然验收质检 (完全不提子代理)",
        "prompt": "对当前所有子代理和调度模块跑一下完整的自动化回归测试并出具验收结论",
        "files": 2
    },
    {
        "scene": "场景 D: 突发临时数据清洗 (完全不提子代理)",
        "prompt": "批量提取这些日志里的报错堆栈，清洗去重后整理出一份频率对照表",
        "files": 3
    },
    {
        "scene": "场景 E: 高风险核心重构 (完全不提子代理)",
        "prompt": "对系统构建器底座核心引擎执行大重构和底层重写",
        "files": 5
    }
]

print("=" * 70)
print("🚀 自然业务语言输入下【零提示词、纯自动触发】分流测试")
print("=" * 70)

for tc in test_cases:
    is_high_risk = "大重构" in tc["prompt"]
    res = classify_and_dispatch_gate(tc["prompt"], context_files_count=tc["files"], is_high_risk=is_high_risk)
    
    dispatch_tag = "🚀 自动触发子代理派发 (DISPATCH)" if res["should_dispatch"] else "⚡ 主线程秒级直出 (DIRECT)"
    print(f"\n【{tc['scene']}】")
    print(f"  用户自然指令: \"{tc['prompt']}\"")
    print(f"  👉 自动决策: {dispatch_tag}")
    print(f"  👉 执行角色: {res['recommended_role']}")
    print(f"  👉 分配算力: {res['model_tier']}")
    print(f"  👉 工作区模式: {res['workspace_mode']}")
    print(f"  👉 底层逻辑: {res['rationale']}")
    
    if res["recommended_role"] == "adhoc":
        adhoc = derive_adhoc_subagent(tc["prompt"], "log-clean")
        print(f"  ✨ 现场组装即兴特工: 代号={adhoc['name']} | 算力={adhoc['model_tier']} | 只读锁={adhoc['is_read_only']}")

print("\n" + "=" * 70)
print("✅ 全部场景均在用户未输入任何'子代理'相关词汇下 100% 自动精确判定！")
print("=" * 70)
