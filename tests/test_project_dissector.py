# -*- coding: utf-8 -*-
"""
标杆工程无菌解剖器测试集 (SPEC-11 TDD: ProjectDissector)
验证：
1. 沙箱隔离隔离复制与克隆 (Zero-Pollution Sandbox)
2. AST 签名截断与 XML 语义包裹 (Anti-Fence Escape Skeleton)
3. 测试用例法医取证与断言提取 (Test-First Forensics)
4. 密钥与敏感资产物理过滤 (Secret Sanitizer)
5. 端到端架构大典生成 (ARCHETYPE_DOSSIER.json)
"""

import os
import json
import pytest
from pathlib import Path
from agy_builder.project_dissector import ProjectDissector

pytestmark = pytest.mark.slow

def test_ast_skeleton_stripping_and_xml_wrap():
    dissector = ProjectDissector()
    py_code = '''# module header
import sys

@decorator_a
@decorator_b(param=1)
def calculate_metrics(data: list) -> dict:
    """Calculate heavy metrics with internal logic."""
    x = 1 + 2
    for item in data:
        print(f"debug `{item}`")
    return {"result": x}

class CoreEngine:
    """Core engine class."""
    def __init__(self, name: str):
        self.name = name
        self._init_heavy_state()

    def run(self) -> bool:
        # inner code
        step1()
        step2()
        return True
'''
    skeleton_xml = dissector.strip_code_skeleton(Path("core/engine.py"), py_code)
    
    # 验证 XML 语义封装，防栅栏逃逸
    assert '<file path="core/engine.py">' in skeleton_xml
    assert '</file>' in skeleton_xml
    
    # 验证签名保留
    assert "@decorator_a" in skeleton_xml
    assert "def calculate_metrics(data: list) -> dict:" in skeleton_xml
    assert "class CoreEngine:" in skeleton_xml
    assert "def run(self) -> bool:" in skeleton_xml
    
    # 验证内部长篇实现已被剥离并注入折叠标记
    assert "x = 1 + 2" not in skeleton_xml
    assert "step1()" not in skeleton_xml
    assert "⋮----" in skeleton_xml

def test_inspect_test_suite_extracts_assertions(tmp_path):
    dissector = ProjectDissector()
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True)
    
    test_file = tests_dir / "test_auth.py"
    test_file.write_text('''
def test_login_success():
    """Verify standard user login."""
    res = auth.login("user", "pass")
    assert res.status == 200
    assert res.token is not None

def test_invalid_token_rejected():
    assert auth.verify("invalid") is False
''', encoding="utf-8")

    report = dissector.inspect_test_suite(tmp_path)
    assert report["test_files_count"] == 1
    assert report["total_test_functions"] == 2
    assert "test_login_success" in report["test_functions"]
    assert "test_invalid_token_rejected" in report["test_functions"]
    assert len(report["assertions"]) >= 3

def test_security_sanitization_filters_secrets(tmp_path):
    dissector = ProjectDissector()
    
    # 正常文件
    normal_file = tmp_path / "main.py"
    normal_file.write_text("print('hello')", encoding="utf-8")
    
    # 敏感密钥文件与环境变量文件
    env_file = tmp_path / ".env"
    env_file.write_text("GITHUB_TOKEN=ghp_fake1234567890123456", encoding="utf-8")
    
    secret_code = tmp_path / "config_secret.py"
    secret_code.write_text("AWS_SECRET_KEY = 'AKIAIOSFODNN7EXAMPLE'", encoding="utf-8")
    
    clean_files = dissector.filter_safe_files([normal_file, env_file, secret_code])
    
    clean_names = [f.name for f in clean_files]
    assert "main.py" in clean_names
    assert ".env" not in clean_names
    assert "config_secret.py" not in clean_names

def test_sandbox_setup_and_cleanup(tmp_path):
    dissector = ProjectDissector()
    
    # 模拟本地成熟工程
    src_repo = tmp_path / "my_benchmark_repo"
    src_repo.mkdir()
    (src_repo / "main.py").write_text("def run(): pass", encoding="utf-8")
    (src_repo / "README.md").write_text("# Benchmark", encoding="utf-8")
    
    sandbox_path = dissector.setup_sandbox(str(src_repo), sandbox_name="test_bench_sandbox")
    assert sandbox_path.exists()
    assert (sandbox_path / "main.py").exists()
    
    # 验证清理
    dissector.cleanup_sandbox(sandbox_path)
    assert not sandbox_path.exists()

def test_generate_archetype_dossier_e2e(tmp_path):
    dissector = ProjectDissector()
    
    # 构建微型工程
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True)
    (src_dir / "core.py").write_text('''
class Pipeline:
    def execute(self) -> bool:
        """Run execution."""
        return True
''', encoding="utf-8")
    
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_core.py").write_text('''
def test_pipeline():
    p = Pipeline()
    assert p.execute() is True
''', encoding="utf-8")
    
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
    
    dossier = dissector.dissect(str(tmp_path), generate_artifact=True)
    
    assert dossier["status"] == "SUCCESS"
    assert dossier["project_name"] == tmp_path.name
    assert dossier["test_suite_summary"]["total_test_functions"] == 1
    assert len(dossier["file_skeletons"]) >= 1
    assert "Pipeline" in dossier["file_skeletons"][0]["skeleton"]
    assert "dependencies" in dossier
    assert "community_forensics" in dossier
    assert dossier["dissected_invariants"]["has_community_forensics"] is True

def test_inspect_dependencies_extraction(tmp_path):
    dissector = ProjectDissector()

    (tmp_path / "requirements.txt").write_text("fastapi>=0.100\npydantic\n# comment\n", encoding="utf-8")
    (tmp_path / "package.json").write_text(json.dumps({
        "dependencies": {"react": "^18.0.0", "lucide-react": "^0.2.0"},
        "devDependencies": {"typescript": "^5.0.0"}
    }), encoding="utf-8")

    deps = dissector.inspect_dependencies(tmp_path)
    assert "python_requirements" in deps
    assert "fastapi>=0.100" in deps["python_requirements"]
    assert "npm_dependencies" in deps
    assert "react" in deps["npm_dependencies"]
    assert "typescript" in deps["npm_dependencies"]

def test_setup_sandbox_short_slug_resolution(tmp_path, monkeypatch):
    dissector = ProjectDissector(sandbox_root=tmp_path / "sandbox")

    cloned_urls = []
    def fake_run(cmd, capture_output=True, text=True):
        cloned_urls.append(cmd[cmd.index("--single-branch") + 1])
        class Res:
            returncode = 0
            stderr = ""
        return Res()

    monkeypatch.setattr("subprocess.run", fake_run)

    # 验证 owner/repo 自动转为 github url
    dissector.setup_sandbox("yamadashy/repomix")
    assert len(cloned_urls) == 1
    assert cloned_urls[0] == "https://github.com/yamadashy/repomix.git"

def test_community_forensics_integration(tmp_path):
    dissector = ProjectDissector(sandbox_root=tmp_path / "sandbox")
    info = dissector.inspect_community_feedback("https://github.com/owner/sample-repo.git", tmp_path)
    assert info["status"] in ["SUCCESS", "DEGRADED_OFFLINE"]
    assert "repo_identifier" in info
    assert info["repo_identifier"] == "owner/sample-repo"
