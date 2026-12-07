"""
AGY-OS Substrate Command & Feedback Triage Manager for 项目构建器
将【项目构建器】确立为 AGY-OS 底座唯一的研发母港、工单处理中枢与全域 App 制造工厂。
"""
import sys
import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from .substrate_paths import default_substrate_root

AGY_OS_DEFAULT_ROOT = default_substrate_root()

class SubstrateManager:
    """AGY-OS 底座协同与工单管线管理器"""

    def __init__(self, substrate_root: Optional[Path] = None):
        self.root = Path(substrate_root).resolve() if substrate_root else AGY_OS_DEFAULT_ROOT
        self._ensure_sys_path()

    def _ensure_sys_path(self):
        if self.root.exists() and str(self.root) not in sys.path:
            sys.path.insert(0, str(self.root))

    def is_substrate_available(self) -> bool:
        return (self.root / "agy_os" / "kernel.py").exists()

    def get_overview(self) -> Dict[str, Any]:
        """获取底座中枢健康大盘"""
        if not self.is_substrate_available():
            return {"status": "unavailable", "message": f"底座路径未找到: {self.root}"}
        try:
            from agy_os.kernel import AGYKernel, SysCall
            kernel = AGYKernel(root_dir=self.root)
            return kernel.syscall(SysCall.GET_OVERVIEW)
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def list_feedbacks(self, unconsumed_only: bool = False) -> List[Dict[str, Any]]:
        """从飞地总线拉取所有业务 App 提报的底层需求工单"""
        if not self.is_substrate_available():
            return []
        try:
            from agy_os.kernel import AGYKernel, SysCall
            kernel = AGYKernel(root_dir=self.root)
            res = kernel.syscall(SysCall.LIST_FEEDBACK, unconsumed_only=unconsumed_only)
            return res.get("feedbacks", [])
        except Exception as e:
            return []

    def auto_mount_app(self, app_name: str, app_path: Path, category: str = "general_app", description: str = "") -> Dict[str, Any]:
        """在构建新应用时，自动软挂载至底座注册表"""
        if not self.is_substrate_available():
            return {"status": "skipped", "reason": "substrate_unavailable"}
        resolved_path = Path(app_path).resolve()
        path_lower = str(resolved_path).lower()
        if self.root.resolve() == AGY_OS_DEFAULT_ROOT.resolve() and any(
            m in path_lower for m in ("\\temp\\", "/tmp/", "pytest", "agy_test_")
        ):
            return {"status": "skipped", "reason": "temp_or_test_path_blocked"}
        try:
            from agy_os.registry import AppRegistry
            reg = AppRegistry(self.root / "apps_registry.json")
            app = reg.mount_app(
                name=app_name,
                path=resolved_path,
                category=category,
                channels=[f"{category}_chain", "enclave_common"],
                description=description
            )
            return {"status": "mounted", "app_name": app.name, "category": app.category}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def verify_substrate(self) -> Dict[str, Any]:
        """执行底座 100% 满绿回归测试，确保底座绝对健康"""
        import subprocess
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "tests/"],
                cwd=str(self.root),
                capture_output=True,
                text=True,
                timeout=30
            )
            return {
                "status": "pass" if proc.returncode == 0 else "failed",
                "returncode": proc.returncode,
                "stdout": proc.stdout[-500:] if proc.stdout else "",
                "stderr": proc.stderr[-500:] if proc.stderr else ""
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}
