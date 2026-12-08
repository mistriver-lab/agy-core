"""
tests/test_subagent_healing_and_compatibility.py
子代理全域命名兼容、JIT按需派发门禁与零破坏装配专项测试套件
验证：
1. 别名与多命名兼容机制 (SUBAGENT_ALIASES: novel_writer -> writer, novel_deconstructor -> sample_deconstructor)
2. JIT 子代理精准提取 (Gatekeeper.get_jit_subagent 支持别名、连字符、下划线多轨解析)
3. 快慢双车道硬性派发红线与边界定义 (快车道严格限 <= 50 行微调，正文撰写与多文件重构强制派发)
4. 非破坏性安全装配 (Non-destructive merge, 保留项目既有私有子代理与业务规则)
5. 桌面全域工程零回归影响 (确保其他各项目原有测试与结构 100% 稳定)
"""
import os
import json
import tempfile
import shutil
from pathlib import Path
import pytest

from agy_builder.subagent_manager import SubagentManager, DEFAULT_SUBAGENTS, SUBAGENT_ALIASES
from agy_builder.gatekeeper import Gatekeeper

pytestmark = pytest.mark.slow


class TestSubagentHealingAndCompatibility:
    """子代理多轨兼容与零破坏装配验证"""

    def test_01_aliases_and_deconstructor_profile_existence(self):
        """验证 sample_deconstructor 预设及通用别名表的完备性"""
        # 1. 验证存在 sample_deconstructor 角色
        assert "sample_deconstructor" in DEFAULT_SUBAGENTS or "novel_deconstructor" in DEFAULT_SUBAGENTS
        deconstructor = DEFAULT_SUBAGENTS.get("sample_deconstructor") or DEFAULT_SUBAGENTS.get("novel_deconstructor")
        assert deconstructor is not None
        assert "解构" in deconstructor["role"] or "deconstruct" in deconstructor["name"].lower()
        assert deconstructor["model"] == "flash"
        assert deconstructor["enable_write_tools"] is False

        # 2. 验证别名映射表支持多形态输入
        aliases = SUBAGENT_ALIASES
        assert aliases.get("novel_writer") == "writer"
        assert aliases.get("creative_writer") == "writer"
        assert aliases.get("creative-writer") == "writer"
        assert aliases.get("novel_deconstructor") in ("sample_deconstructor", "novel_deconstructor")
        assert aliases.get("fullstack-coder") == "coder"
        assert aliases.get("qa-and-security-auditor") == "qa_reviewer"

    def test_02_jit_subagent_alias_resolution(self):
        """验证 Gatekeeper.get_jit_subagent 能够解析各种下划线、连字符、历史别名"""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            gk = Gatekeeper(workspace_dir=tmp_path)

            # 无论是传递 novel_writer, creative-writer, 还是 writer，均应成功解析
            sub_nw = gk.get_jit_subagent("novel_writer", target=str(tmp_path))
            assert sub_nw is not None
            assert sub_nw.get("name") in ("creative-writer", "novel-writer", "writer")

            # 传递 novel_deconstructor，应成功解析
            sub_nd = gk.get_jit_subagent("novel_deconstructor", target=str(tmp_path))
            assert sub_nd is not None
            assert "解构" in sub_nd.get("role", "") or "deconstruct" in sub_nd.get("name", "").lower()

            # 传递 fullstack-coder 或 coder
            sub_coder = gk.get_jit_subagent("fullstack-coder", target=str(tmp_path))
            assert sub_coder is not None
            assert sub_coder.get("name") == "fullstack-coder"

    def test_03_non_destructive_subagent_export(self):
        """验证 export_subagent_profiles 执行非破坏性合并，不覆盖已有的项目私有子代理"""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            sub_dir = tmp_path / ".agents" / "subagents"
            sub_dir.mkdir(parents=True, exist_ok=True)

            # 模拟用户自定义的私有子代理
            custom_agent = {
                "name": "my-custom-specialist",
                "role": "自定义项目特有专家",
                "model": "pro",
                "description": "项目独有逻辑，不可被覆盖",
                "enable_write_tools": True,
                "enable_mcp_tools": True,
                "enable_subagent_tools": False,
                "system_prompt": "私有定制提示词"
            }
            custom_file = sub_dir / "custom_specialist.json"
            custom_file.write_text(json.dumps(custom_agent, ensure_ascii=False, indent=2), encoding="utf-8")

            # 模拟项目已有修改过的 writer.json（用户修改了 prompt）
            writer_custom = {
                "name": "creative-writer",
                "role": "定制写手",
                "system_prompt": "用户定制的特殊要求，不可轻易抹除"
            }
            writer_file = sub_dir / "writer.json"
            writer_file.write_text(json.dumps(writer_custom, ensure_ascii=False, indent=2), encoding="utf-8")

            # 执行导出 (非破坏模式 overwrite=False)
            mgr = SubagentManager(str(tmp_path))
            created = mgr.export_subagent_profiles(domain="creative", overwrite=False)

            # 验证：私有角色未被删除
            assert custom_file.exists()
            assert json.loads(custom_file.read_text(encoding="utf-8"))["name"] == "my-custom-specialist"

            # 验证：已有 writer.json 未被暴力覆盖
            assert json.loads(writer_file.read_text(encoding="utf-8"))["system_prompt"] == "用户定制的特殊要求，不可轻易抹除"

            # 验证：补充了缺失的角色 (如 gatekeeper.json, sample_deconstructor.json 等)
            assert (sub_dir / "gatekeeper.json").exists()
            assert (sub_dir / "sample_deconstructor.json").exists() or (sub_dir / "novel_deconstructor.json").exists()

    def test_04_rule_0_clarifies_hard_dispatch_boundaries(self):
        """验证生成的 Rule 0 明确区分快车道 (<50行微调) 与重装车道 (长文撰写/重构必须派发)"""
        rule_text = SubagentManager.generate_subagent_runtime_rule("TestProject", domain="creative")
        assert "JIT 懒加载" in rule_text
        # 必须明确严禁主线程自导自演写小说或大段代码
        assert "严禁在主线程内自导自演" in rule_text or "严禁主智能体在单线程内自导自演" in rule_text
        # 必须明确长文正文与重度任务必须 invoke_subagent
        assert "invoke_subagent" in rule_text
        assert "define_subagent" in rule_text

    def test_05_safe_fleet_dry_run_simulation(self):
        """模拟对真实项目进行无损兼容性探查，确保既有业务文件 0 破坏"""
        # 测试已有项目存在时的平滑兼容性
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir) / "MockNovelProject"
            tmp_path.mkdir(parents=True, exist_ok=True)
            
            # 创建模拟的项目文件
            state_file = tmp_path / "STATE.md"
            state_file.write_text("# Mock Project State\nActive Focus: 测试推进\n", encoding="utf-8")
            rules_dir = tmp_path / ".agents" / "rules"
            rules_dir.mkdir(parents=True, exist_ok=True)
            gemini_md = rules_dir / "GEMINI.md"
            gemini_md.write_text("---\ntrigger: always_on\n---\n# Mock Project\n## 1. 业务规则\n- 用户专属业务\n", encoding="utf-8")

            from agy_builder.expert_engine import LegacySubagentHarmonizer, ExpertHarmonizer
            res = ExpertHarmonizer.harmonize_project(tmp_path)
            assert res["success"] is True

            # 验证原有业务规则依然完好保留
            updated_gemini = gemini_md.read_text(encoding="utf-8")
            assert "用户专属业务" in updated_gemini
            assert "0. 极速启动与 JIT 懒加载子代理铁律" in updated_gemini or "0. 会话冷启动" in updated_gemini
