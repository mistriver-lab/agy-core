"""
Antigravity Official Sidecar Scaffold & Validator (SPEC-36)
支撑宿主客户端 v2.29.0 Sidecar 扩展机制：脚手架生成、契约校验与全域发现。
"""
import os
import re
import json
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# 官方规范约束
VALID_RESTART_POLICIES = {"always", "on-failure", "never"}
NAME_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DEFAULT_SCHEMA = "https://antigravity.google/schemas/sidecar.json"


class SidecarScaffold:
    """Sidecar 自动化脚手架与契约门禁校验器"""

    @classmethod
    def get_default_sidecars_dir(cls) -> Path:
        """获取官方全局 Sidecar 目录 (~/.gemini/config/sidecars)"""
        return Path(os.path.expanduser(r"~/.gemini/config/sidecars"))

    @classmethod
    def scaffold(
        cls,
        name: str,
        display_name: Optional[str] = None,
        description: Optional[str] = None,
        has_ui: bool = True,
        target_dir: Optional[str] = None,
        restart_policy: str = "on-failure",
        permissions: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        生成标准化的 Sidecar 目录与代码骨架。
        """
        name = name.strip().lower()
        if not NAME_PATTERN.match(name):
            raise ValueError(f"Invalid sidecar name '{name}': must be kebab-case (a-z, 0-9, hyphens)")

        display_name = display_name or name.replace("-", " ").title()
        description = description or f"Antigravity Sidecar Extension: {display_name}"
        permissions = permissions or ["agent:read", "agent:write"]

        if restart_policy not in VALID_RESTART_POLICIES:
            raise ValueError(f"Invalid restart policy '{restart_policy}'. Allowed: {sorted(VALID_RESTART_POLICIES)}")

        base_dir = Path(target_dir) if target_dir else (cls.get_default_sidecars_dir() / name)
        base_dir.mkdir(parents=True, exist_ok=True)

        manifest = {
            "$schema": DEFAULT_SCHEMA,
            "name": name,
            "displayName": display_name,
            "description": description,
            "version": "1.0.0",
            "entrypoint": "node index.mjs",
            "has_web_ui": has_ui,
            "entrypoints": ["SIDECAR_UI_ENTRYPOINT_AUX_PANE"] if has_ui else [],
            "restartPolicy": restart_policy,
            "permissions": permissions,
        }

        # 写入 sidecar.json
        manifest_file = base_dir / "sidecar.json"
        manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        # 写入 index.mjs (使用官方 sidecar_sdk)
        index_mjs = base_dir / "index.mjs"
        index_code = cls._generate_index_mjs(has_ui=has_ui)
        index_mjs.write_text(index_code, encoding="utf-8")

        # 写入 package.json
        pkg_json = base_dir / "package.json"
        pkg_data = {
            "name": name,
            "version": "1.0.0",
            "type": "module",
            "private": True,
            "scripts": {
                "start": "node index.mjs"
            }
        }
        pkg_json.write_text(json.dumps(pkg_data, ensure_ascii=False, indent=2), encoding="utf-8")

        created_files = [str(manifest_file), str(index_mjs), str(pkg_json)]

        # 若包含 Web UI，生成前端模板
        if has_ui:
            public_dir = base_dir / "public"
            public_dir.mkdir(exist_ok=True)
            html_file = public_dir / "index.html"
            html_content = cls._generate_html(display_name=display_name, name=name)
            html_file.write_text(html_content, encoding="utf-8")
            created_files.append(str(html_file))

        return {
            "name": name,
            "path": str(base_dir),
            "manifest": manifest,
            "files": created_files,
            "status": "CREATED",
        }

    @classmethod
    def validate(cls, sidecar_path: str) -> Dict[str, Any]:
        """
        物理级契约门禁核验：
        1. 清单文件 sidecar.json 合规性与必填字段
        2. name 格式与 restartPolicy 校验
        3. entrypoint 脚本存在性与 Node.js 语法校验 (node --check)
        4. Web UI 挂载点有效性
        """
        p = Path(sidecar_path).resolve()
        errors: List[str] = []
        warnings: List[str] = []

        if not p.exists() or not p.is_dir():
            return {
                "valid": False,
                "path": str(p),
                "errors": [f"Sidecar directory does not exist: {p}"],
                "warnings": [],
                "manifest": {}
            }

        manifest_file = p / "sidecar.json"
        if not manifest_file.exists():
            return {
                "valid": False,
                "path": str(p),
                "errors": [f"Missing required manifest file: {manifest_file}"],
                "warnings": [],
                "manifest": {}
            }

        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except Exception as e:
            return {
                "valid": False,
                "path": str(p),
                "errors": [f"Malformed JSON in sidecar.json: {e}"],
                "warnings": [],
                "manifest": {}
            }

        # 必填字段
        for field in ["name", "displayName", "description", "entrypoint", "restartPolicy"]:
            if field not in manifest or not manifest[field]:
                errors.append(f"Missing required field in sidecar.json: '{field}'")

        name = manifest.get("name", "")
        if name and not NAME_PATTERN.match(name):
            errors.append(f"Invalid 'name' format '{name}': must be kebab-case")

        rp = manifest.get("restartPolicy", "")
        if rp and rp not in VALID_RESTART_POLICIES:
            errors.append(f"Invalid 'restartPolicy' '{rp}'. Must be one of: {sorted(VALID_RESTART_POLICIES)}")

        # entrypoint 检查
        entrypoint = manifest.get("entrypoint", "")
        entry_script = None
        if entrypoint:
            parts = entrypoint.split()
            script_candidate = parts[-1]
            candidate_path = p / script_candidate
            if candidate_path.exists():
                entry_script = candidate_path
            else:
                errors.append(f"Entrypoint script not found: {candidate_path}")

        # Web UI 检查
        has_ui = manifest.get("has_web_ui", False)
        if has_ui:
            eps = manifest.get("entrypoints", [])
            if not eps:
                warnings.append("has_web_ui is true, but 'entrypoints' list is empty")
            pub_html = p / "public" / "index.html"
            if not pub_html.exists():
                warnings.append("Web UI declared but public/index.html not found (fallback to inline HTML)")

        # Node.js 语法校验
        if entry_script and entry_script.suffix in {".js", ".mjs"}:
            try:
                proc = subprocess.run(
                    ["node", "--check", str(entry_script)],
                    capture_output=True,
                    text=True,
                    timeout=4
                )
                if proc.returncode != 0:
                    errors.append(f"JavaScript syntax error in {entry_script.name}: {proc.stderr.strip()}")
            except FileNotFoundError:
                warnings.append("Node.js runtime not found on PATH; skipped syntax verification")
            except subprocess.TimeoutExpired:
                warnings.append("Node.js syntax check timed out")

        return {
            "valid": len(errors) == 0,
            "path": str(p),
            "errors": errors,
            "warnings": warnings,
            "manifest": manifest
        }

    @classmethod
    def list_sidecars(cls, search_roots: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """发现全域已安装的 Sidecar (全局 / 插件 / 工作区)"""
        if search_roots is None:
            roots = [
                cls.get_default_sidecars_dir(),
                Path(os.path.expanduser(r"~/.gemini/config/plugins")),
                Path(".agents/sidecars").resolve(),
            ]
        else:
            roots = [Path(r) for r in search_roots]

        discovered = []
        seen_paths = set()

        for root in roots:
            if not root.exists():
                continue

            # 直接子目录带 sidecar.json
            candidates = []
            if (root / "sidecar.json").exists():
                candidates.append(root)
            else:
                try:
                    for sub in root.iterdir():
                        if sub.is_dir():
                            if (sub / "sidecar.json").exists():
                                candidates.append(sub)
                            # 插件下 sidecars/ 目录
                            sub_sc = sub / "sidecars"
                            if sub_sc.exists() and sub_sc.is_dir():
                                for sc in sub_sc.iterdir():
                                    if sc.is_dir() and (sc / "sidecar.json").exists():
                                        candidates.append(sc)
                except OSError:
                    continue

            for cand in candidates:
                cand_str = str(cand.resolve())
                if cand_str in seen_paths:
                    continue
                seen_paths.add(cand_str)
                val = cls.validate(cand_str)
                m = val.get("manifest", {})
                discovered.append({
                    "name": m.get("name", cand.name),
                    "displayName": m.get("displayName", cand.name),
                    "path": cand_str,
                    "valid": val["valid"],
                    "has_web_ui": m.get("has_web_ui", False),
                    "restartPolicy": m.get("restartPolicy", "unknown"),
                    "version": m.get("version", "unknown"),
                    "errors": val["errors"],
                    "warnings": val["warnings"],
                })

        return discovered

    @classmethod
    def _generate_index_mjs(cls, has_ui: bool = True) -> str:
        """生成合规的 Node.js ESM 入口脚本"""
        return '''import { SidecarApp } from 'sidecar_sdk';
import { readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const app = new SidecarApp();

// 1. 注册 Web UI 页面视图
app.page('/', () => {
  const htmlPath = join(__dirname, 'public', 'index.html');
  if (existsSync(htmlPath)) {
    return readFileSync(htmlPath, 'utf-8');
  }
  return '<!DOCTYPE html><html><body><h1>Antigravity Sidecar Ready</h1></body></html>';
});

// 2. 注册业务 REST API
app.api('/api/status', () => {
  return {
    status: 'ok',
    timestamp: new Date().toISOString(),
    config: app.config
  };
}, 'GET');

// 3. 启动监听
app.run();
'''

    @classmethod
    def _generate_html(cls, display_name: str, name: str) -> str:
        """生成优雅的内嵌前端 HTML 界面"""
        return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{display_name}</title>
  <style>
    :root {{
      --bg: #0f172a;
      --card-bg: #1e293b;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --border: #334155;
    }}
    body {{
      margin: 0;
      padding: 16px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    .card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 16px;
      box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
    }}
    h2 {{
      margin: 0 0 8px 0;
      font-size: 1.1rem;
      color: var(--accent);
    }}
    p {{
      margin: 0 0 12px 0;
      font-size: 0.85rem;
      color: var(--muted);
    }}
    .status-badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 4px;
      font-size: 0.75rem;
      background: rgba(56, 189, 248, 0.15);
      color: var(--accent);
      border: 1px solid rgba(56, 189, 248, 0.3);
    }}
    button {{
      margin-top: 12px;
      padding: 6px 12px;
      border-radius: 4px;
      border: none;
      background: var(--accent);
      color: #0f172a;
      font-weight: 600;
      font-size: 0.8rem;
      cursor: pointer;
    }}
    button:hover {{ opacity: 0.9; }}
    #output {{
      margin-top: 12px;
      font-family: monospace;
      font-size: 0.75rem;
      white-space: pre-wrap;
      color: #a5f3fc;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div style="display: flex; justify-content: space-between; align-items: center;">
      <h2>{display_name}</h2>
      <span class="status-badge">Sidecar v1.0.0</span>
    </div>
    <p>ID: <code>{name}</code> | 宿主: Antigravity v2.29.0</p>
    <button onclick="checkHealth()">检查健康状态</button>
    <div id="output"></div>
  </div>

  <script>
    async function checkHealth() {{
      const out = document.getElementById('output');
      out.textContent = '请求中...';
      try {{
        const res = await fetch('/api/status');
        const data = await res.json();
        out.textContent = JSON.stringify(data, null, 2);
      }} catch (e) {{
        out.textContent = '请求失败: ' + e.message;
      }}
    }}
  </script>
</body>
</html>
'''
