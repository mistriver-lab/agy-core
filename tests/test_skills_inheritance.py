# -*- coding: utf-8 -*-
"""
tests/test_skills_inheritance.py
测试跨工程技能继承脚手架 (skills.json 规范) (SPEC-35)
验证 .agents/skills.json 的生成、校验、inherits 与 include_only 解析。
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agy_builder.skills_inheritance import (
    generate_skills_config,
    validate_skills_config,
    resolve_inherited_skills,
    SkillsInheritanceManager,
)


class TestSkillsInheritance(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.base_dir = Path(self.tmp_dir.name)

        # 构造母港工程 mock_motherport
        self.motherport_dir = self.base_dir / "motherport"
        self.motherport_skills = self.motherport_dir / ".agents" / "skills"
        (self.motherport_skills / "project-builder").mkdir(parents=True, exist_ok=True)
        (self.motherport_skills / "project-builder" / "SKILL.md").write_text(
            "---\nname: project-builder\ndescription: 母港构建技能\n---\n",
            encoding="utf-8"
        )
        (self.motherport_skills / "heavy-cutter").mkdir(parents=True, exist_ok=True)
        (self.motherport_skills / "heavy-cutter" / "SKILL.md").write_text(
            "---\nname: heavy-cutter\ndescription: 视频切片重度技能\n---\n",
            encoding="utf-8"
        )

        # 构造业务子应用 mock_app
        self.app_dir = self.base_dir / "my_app"
        self.app_skills = self.app_dir / ".agents" / "skills"
        (self.app_skills / "app-private-skill").mkdir(parents=True, exist_ok=True)
        (self.app_skills / "app-private-skill" / "SKILL.md").write_text(
            "---\nname: app-private-skill\ndescription: 业务专有技能\n---\n",
            encoding="utf-8"
        )

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_generate_skills_config(self):
        """测试生成标准 .agents/skills.json 配置文件"""
        skills_json = self.app_dir / ".agents" / "skills.json"
        cfg = generate_skills_config(
            inherits=[str(self.motherport_skills)],
            include_only=["project-builder"],
            target_file=skills_json
        )
        self.assertTrue(skills_json.exists())
        loaded = json.loads(skills_json.read_text(encoding="utf-8"))
        self.assertEqual(loaded["version"], "1.0")
        self.assertEqual(loaded["inherits"], [str(self.motherport_skills)])
        self.assertEqual(loaded["include_only"], ["project-builder"])

    def test_validate_skills_config(self):
        """测试 validate_skills_config 校验合法性与路径有效性"""
        valid_cfg = {
            "version": "1.0",
            "inherits": [str(self.motherport_skills)],
            "include_only": ["project-builder"]
        }
        res = validate_skills_config(valid_cfg, project_root=self.app_dir)
        self.assertTrue(res["is_valid"])
        self.assertEqual(len(res["errors"]), 0)

        # 测试不存在的继承路径
        invalid_cfg = {
            "version": "1.0",
            "inherits": [str(self.base_dir / "non_existing_dir")],
            "include_only": []
        }
        res_invalid = validate_skills_config(invalid_cfg, project_root=self.app_dir)
        self.assertFalse(res_invalid["is_valid"])
        self.assertGreater(len(res_invalid["errors"]), 0)

    def test_resolve_inherited_skills_with_include_only(self):
        """测试 resolve_inherited_skills 正确继承母港白名单技能，且不漏掉私有技能"""
        skills_json = self.app_dir / ".agents" / "skills.json"
        generate_skills_config(
            inherits=[str(self.motherport_skills)],
            include_only=["project-builder"],  # 只继承 project-builder，过滤 heavy-cutter
            target_file=skills_json
        )

        resolved = resolve_inherited_skills(project_root=self.app_dir)

        # 1. 包含业务自身私有技能
        self.assertIn("app-private-skill", resolved)
        self.assertEqual(resolved["app-private-skill"], self.app_skills / "app-private-skill")

        # 2. 包含继承的 project-builder 技能
        self.assertIn("project-builder", resolved)
        self.assertEqual(resolved["project-builder"], self.motherport_skills / "project-builder")

        # 3. 未在 include_only 白名单中的 heavy-cutter 被正确过滤排除
        self.assertNotIn("heavy-cutter", resolved)

    def test_private_skill_overrides_inherited_skill(self):
        """测试同名私有技能物理覆盖继承技能，保障业务私有化优先级"""
        # 在 app 私有技能目录中创建一个与母港同名的 project-builder
        private_override = self.app_skills / "project-builder"
        private_override.mkdir(parents=True, exist_ok=True)
        (private_override / "SKILL.md").write_text("---\nname: project-builder-override\n---\n", encoding="utf-8")

        skills_json = self.app_dir / ".agents" / "skills.json"
        generate_skills_config(
            inherits=[str(self.motherport_skills)],
            target_file=skills_json
        )

        resolved = resolve_inherited_skills(project_root=self.app_dir)
        self.assertIn("project-builder", resolved)
        # 必须指向本工程私有路径
        self.assertEqual(resolved["project-builder"], private_override)


if __name__ == "__main__":
    unittest.main()
