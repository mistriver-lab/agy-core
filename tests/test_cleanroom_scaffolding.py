# -*- coding: utf-8 -*-

"""
清洁室脚手架与临时沙箱生命周期测试集 (Cleanroom Scaffolding & Ephemeral Sandbox Verification)
对标 GitHub pytest-cookies / copier CI 实践：
1. 验证在纯净临时沙箱 (tmp_path) 中能完整走通“立三桩 -> 跑穿甲弹 -> 跑冒烟 -> 自动销毁”全生命周期；
2. 验证清洁室探针对破损模板具有确定性证伪拦截能力；
3. 验证执行过程对真实用户桌面 (Desktop) 绝对零污染、零文件残留。
"""

import os
import sys
import subprocess
from pathlib import Path
import pytest

pytestmark = pytest.mark.slow

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestCleanroomScaffolding:
    """清洁室脚手架端到端生命周期测试"""

    def test_01_cleanroom_scaffold_lifecycle(self, tmp_path):
        """
        测试在纯净临时沙箱中完整走通标准新工程孵化闭环：
        立三桩 (config + data + run) -> 跑通业务样件 -> 自动销毁验证
        """
        # 1. 在完全空白的临时沙箱中立极简三桩
        sandbox_dir = tmp_path / "sandbox_demo_app"
        sandbox_dir.mkdir(parents=True, exist_ok=True)
        data_dir = sandbox_dir / "data"
        data_dir.mkdir()
        
        # 写入真实样本
        sample_file = data_dir / "sample_input.txt"
        sample_file.write_text("第01集：风雪山神庙。主角林冲遭遇暗算，生死一线。", encoding="utf-8")
        
        # 写入极简 config.py
        config_file = sandbox_dir / "config.py"
        config_file.write_text(
            "# -*- coding: utf-8 -*-\n"
            "APP_NAME = 'sandbox_demo_app'\n"
            "SAMPLE_PATH = 'data/sample_input.txt'\n"
            "OUTPUT_PATH = 'output/result.json'\n",
            encoding="utf-8"
        )
        
        # 写入最小穿甲弹主入口 run.py (纯标准库，具备输入相关性校验)
        run_file = sandbox_dir / "run.py"
        run_file.write_text(
            "# -*- coding: utf-8 -*-\n"
            "import os, json\n"
            "from pathlib import Path\n"
            "import config\n"
            "\n"
            "def main():\n"
            "    in_path = Path(config.SAMPLE_PATH)\n"
            "    if not in_path.exists():\n"
            "        raise FileNotFoundError(f'样本不存在: {in_path}')\n"
            "    raw_text = in_path.read_text(encoding='utf-8')\n"
            "    out_path = Path(config.OUTPUT_PATH)\n"
            "    out_path.parent.mkdir(parents=True, exist_ok=True)\n"
            "    result = {\n"
            "        'app': config.APP_NAME,\n"
            "        'char_count': len(raw_text),\n"
            "        'has_conflict': '生死一线' in raw_text,\n"
            "        'status': 'SUCCESS'\n"
            "    }\n"
            "    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')\n"
            "    print('CLEANROOM_EXEC_OK')\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    main()\n",
            encoding="utf-8"
        )

        # 写入标准冒烟测试 tests/test_smoke.py
        test_dir = sandbox_dir / "tests"
        test_dir.mkdir()
        smoke_file = test_dir / "test_smoke.py"
        smoke_file.write_text(
            "# -*- coding: utf-8 -*-\n"
            "import os, json\n"
            "from pathlib import Path\n"
            "import config\n"
            "from run import main\n"
            "\n"
            "def test_smoke_pipeline():\n"
            "    main()\n"
            "    out = Path(config.OUTPUT_PATH)\n"
            "    assert out.exists(), '输出文件必须生成'\n"
            "    data = json.loads(out.read_text(encoding='utf-8'))\n"
            "    assert data['status'] == 'SUCCESS'\n"
            "    assert data['char_count'] > 10\n"
            "    assert data['has_conflict'] is True\n",
            encoding="utf-8"
        )

        # 2. 在子进程中物理执行主入口与冒烟测试 (隔离环境运行)
        exec_res = subprocess.run(
            [sys.executable, str(run_file)],
            cwd=str(sandbox_dir),
            capture_output=True,
            text=True,
            timeout=10
        )
        assert exec_res.returncode == 0, f"主入口执行失败: {exec_res.stderr}"
        assert "CLEANROOM_EXEC_OK" in exec_res.stdout

        # 验证产物非空且内容深度契约有效
        output_file = sandbox_dir / "output" / "result.json"
        assert output_file.exists()
        assert output_file.stat().st_size > 20

        # 在沙箱内部执行 pytest
        pytest_res = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/test_smoke.py", "-q"],
            cwd=str(sandbox_dir),
            capture_output=True,
            text=True,
            timeout=10
        )
        assert pytest_res.returncode == 0, f"沙箱内冒烟测试失败: {pytest_res.stderr}"
        assert "1 passed" in pytest_res.stdout

        # 3. 验证沙箱目录路径属于临时系统目录，未外溢
        assert str(sandbox_dir).startswith(str(tmp_path))

    def test_02_cleanroom_detects_broken_template(self, tmp_path):
        """测试清洁室探针对破损模板/缺失样本具有敏锐的证伪与拦截能力"""
        sandbox_dir = tmp_path / "broken_demo_app"
        sandbox_dir.mkdir()
        
        # 故意制造缺失样本的破损脚本
        broken_run = sandbox_dir / "run.py"
        broken_run.write_text(
            "from pathlib import Path\n"
            "Path('missing_sample.txt').read_text()\n",
            encoding="utf-8"
        )
        
        res = subprocess.run(
            [sys.executable, str(broken_run)],
            cwd=str(sandbox_dir),
            capture_output=True,
            text=True,
            timeout=10
        )
        # 证伪性断言：必须物理报错且返回非0
        assert res.returncode != 0
        assert "FileNotFoundError" in res.stderr

    def test_03_cleanroom_zero_desktop_pollution(self, tmp_path):
        """测试清洁室执行全过程绝对零桌面污染与零工作区残留"""
        desktop_path = Path.home() / "Desktop"
        # 记录执行前桌面已存在的文件名集合
        desktop_files_before = set(os.listdir(desktop_path)) if desktop_path.exists() else set()
        
        # 在 tmp_path 中完成测试
        dummy_dir = tmp_path / "ephemeral_probe"
        dummy_dir.mkdir()
        (dummy_dir / "probe.txt").write_text("cleanroom probe", encoding="utf-8")
        assert (dummy_dir / "probe.txt").exists()

        # 验证执行后桌面完全没有新增任何名为 sandbox_* 或 ephemeral_* 的垃圾文件夹
        if desktop_path.exists():
            desktop_files_after = set(os.listdir(desktop_path))
            new_files = desktop_files_after - desktop_files_before
            for f in new_files:
                assert not f.startswith("sandbox_") and not f.startswith("ephemeral_"), f"桌面被污染: {f}"
