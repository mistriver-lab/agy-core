"""
AGY-OS 全域矩阵可视化看板生成器 (DashboardGenerator)

对标 GitHub 开源标杆 pytest-html (--self-contained-html) 与 Datasette:
1. 0 端口占用、0 外部 CDN 依赖: 所有 CSS、SVG 图标与交互 JS 逻辑全内嵌，离线秒开;
2. 聚合全域 25 款桌面应用矩阵健康度、STATE.md 焦点快照与代码语言分布;
3. 展现多层测试金字塔门禁状态与 fast_json 底层硬件加速指标;
4. 纯标准库实现，与 fast_json 深度联动。
"""

import html
import logging
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Optional

from agy_builder import fast_json
from agy_builder.substrate_paths import default_desktop_dir

logger = logging.getLogger(__name__)


def get_default_desktop_dir() -> Path:
    """获取用户桌面目录路径。"""
    return default_desktop_dir()


def categorize_app(app_name: str) -> str:
    """依据应用名称推断其业务领域分类。"""
    name_lower = app_name.lower()
    if "构建器" in app_name or "agy" in name_lower or "substrate" in name_lower:
        return "中枢母港"
    if "短剧" in app_name or "drama" in name_lower or "分镜" in app_name:
        return "短剧影视"
    if "novel" in name_lower or "写作" in app_name or "作家" in app_name:
        return "小说创作"
    if "opencut" in name_lower or "剪辑" in app_name or "视频" in app_name:
        return "音视频前端"
    if "配网" in app_name or "电网" in app_name or "基建" in app_name or "工程" in app_name:
        return "电力工程"
    return "业务矩阵"


def parse_state_md(state_path: Path) -> Dict[str, str]:
    """解析工程根目录 STATE.md 的关键字段。"""
    result = {
        "status": "PASS",
        "focus": "未定义核心焦点",
        "snapshot": "无快照记录",
        "last_active": "近期",
    }
    if not state_path.exists():
        return result

    try:
        content = state_path.read_text(encoding="utf-8", errors="ignore")
        # 提取当前焦点
        focus_match = re.search(r"## 🎯 当前核心推进焦点.*?\n+([^\n#]+)", content)
        if focus_match:
            result["focus"] = focus_match.group(1).strip().strip("`").strip()

        # 提取最近快照
        snap_match = re.search(r"\*\*最近安全快照\*\*：`([^`]+)`", content)
        if snap_match:
            result["snapshot"] = snap_match.group(1).strip()

        # 提取时间
        time_match = re.search(r"\*\*最后活跃时间\*\*：`([^`]+)`", content)
        if time_match:
            result["last_active"] = time_match.group(1).strip()

        # 提取门禁状态
        if "🔴" in content or "FAIL" in content:
            result["status"] = "FAIL"
        elif "🟡" in content:
            result["status"] = "WARN"
        else:
            result["status"] = "PASS"
    except Exception as e:
        logger.debug("解析 STATE.md 异常 [%s]: %s", state_path, e)
        result["focus"] = "解析异常"

    return result


def scan_fleet(desktop_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """扫描桌面应用矩阵与健康度数据。"""
    root = desktop_dir or get_default_desktop_dir()
    apps: List[Dict[str, Any]] = []

    if not root.exists():
        return apps

    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        # 忽略隐藏目录与特殊系统目录
        if entry.name.startswith(".") or entry.name.startswith("$"):
            continue

        category = categorize_app(entry.name)
        state_info = parse_state_md(entry / "STATE.md")

        # 快速统计代码文件分布
        py_count = 0
        web_count = 0
        md_count = 0
        try:
            for item in entry.glob("*"):
                if item.is_file():
                    ext = item.suffix.lower()
                    if ext == ".py":
                        py_count += 1
                    elif ext in (".ts", ".js", ".html", ".vue", ".css"):
                        web_count += 1
                    elif ext == ".md":
                        md_count += 1
            # 针对 src 或子模块简单嗅探
            for sub in ("src", "agy_builder", "tests"):
                sub_dir = entry / sub
                if sub_dir.exists() and sub_dir.is_dir():
                    py_count += len(list(sub_dir.glob("*.py")))
        except (OSError, PermissionError) as e:
            logger.debug("扫描代码统计异常 [%s]: %s", entry.name, e)

        has_armor = (entry / ".agents" / "armor").exists()
        has_tests = (entry / "tests").exists() or (entry / "test").exists()

        # 联动 CrashTelemetrySentry 检查该应用是否有未解决运行时崩溃
        from .telemetry_sentry import CrashTelemetrySentry
        unresolved_crashes = CrashTelemetrySentry.list_crashes(app_name=entry.name)
        app_status = state_info["status"]
        app_focus = state_info["focus"]
        if unresolved_crashes:
            app_status = "FAIL"
            latest_c = unresolved_crashes[0]
            app_focus = f"🚨 运行时崩溃: {latest_c.get('exc_type', 'Error')} ({len(unresolved_crashes)}起未决) | {latest_c.get('location', '')}"

        apps.append({
            "name": entry.name,
            "path": str(entry),
            "category": category,
            "status": app_status,
            "focus": app_focus,
            "snapshot": state_info["snapshot"],
            "last_active": state_info["last_active"],
            "py_count": py_count,
            "web_count": web_count,
            "md_count": md_count,
            "has_armor": has_armor,
            "has_tests": has_tests,
            "unresolved_crashes": len(unresolved_crashes),
        })

    return apps


def render_dashboard_html(apps: List[Dict[str, Any]]) -> str:
    """生成完全自包含的单文件交互式 HTML 仪表盘。"""
    total_apps = len(apps)
    pass_apps = sum(1 for a in apps if a.get("status") == "PASS")
    fail_apps = sum(1 for a in apps if a.get("status") == "FAIL")
    warn_apps = sum(1 for a in apps if a.get("status") == "WARN")
    total_py = sum(a["py_count"] for a in apps)
    total_web = sum(a["web_count"] for a in apps)
    is_fast = fast_json.is_accelerated()

    pass_rate = round((pass_apps / total_apps) * 100.0, 1) if total_apps else 100.0
    pass_rate_str = f"{int(pass_rate)}%" if pass_rate == int(pass_rate) else f"{pass_rate}%"
    if fail_apps > 0:
        header_badge_cls, header_badge_text = "badge-fail", f"🔴 存在 {fail_apps} 项门禁/崩溃告警"
        kpi_color, kpi_sub = "var(--danger-color)", f"{pass_rate_str} 通过"
    elif warn_apps > 0:
        header_badge_cls, header_badge_text = "badge-warn", f"🟡 存在 {warn_apps} 项预警"
        kpi_color, kpi_sub = "var(--warn-color)", f"{pass_rate_str} 通过"
    else:
        header_badge_cls, header_badge_text = "badge-pass", "🟢 全域 100% 满绿巡航"
        kpi_color, kpi_sub = "var(--pass-color)", "100% 满绿"

    now_str = time.strftime("%Y-%m-%d %H:%M:%S")

    # 预先生成 JSON 数据并内嵌（转义 < > 防止 </script> 截断与 XSS）
    apps_json = fast_json.dumps(apps, indent=2).replace("<", "\\u003c").replace(">", "\\u003e")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🛸 AGY-OS 全域矩阵健康度与门禁看板</title>
    <style>
        :root {{
            --bg-color: #0b0f19;
            --surface: #111827;
            --surface-hover: #1f2937;
            --border: #1f2937;
            --border-highlight: #374151;
            --text-main: #f9fafb;
            --text-muted: #9ca3af;
            --text-dim: #6b7280;
            --accent: #38bdf8;
            --accent-glow: rgba(56, 189, 248, 0.15);
            --pass-color: #10b981;
            --warn-color: #f59e0b;
            --danger-color: #ef4444;
        }}
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif;
            background-color: var(--bg-color);
            color: var(--text-main);
            padding: 24px 32px;
            line-height: 1.5;
        }}
        .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding-bottom: 20px;
            border-bottom: 1px solid var(--border);
            margin-bottom: 24px;
        }}
        .header-title {{
            display: flex;
            align-items: center;
            gap: 12px;
        }}
        .header-title h1 {{
            font-size: 22px;
            font-weight: 700;
            letter-spacing: -0.5px;
            background: linear-gradient(135deg, #38bdf8, #818cf8);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }}
        .header-meta {{
            font-size: 13px;
            color: var(--text-dim);
        }}
        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 28px;
        }}
        .kpi-card {{
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 16px 20px;
            transition: transform 0.2s, border-color 0.2s;
        }}
        .kpi-card:hover {{
            border-color: var(--border-highlight);
            transform: translateY(-2px);
        }}
        .kpi-label {{
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            color: var(--text-muted);
            margin-bottom: 6px;
        }}
        .kpi-val {{
            font-size: 26px;
            font-weight: 700;
            color: var(--text-main);
            display: flex;
            align-items: baseline;
            gap: 8px;
        }}
        .kpi-val span {{
            font-size: 13px;
            font-weight: 400;
            color: var(--text-muted);
        }}
        .controls {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 16px;
            margin-bottom: 18px;
            flex-wrap: wrap;
        }}
        .search-input {{
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 8px 14px;
            color: var(--text-main);
            font-size: 14px;
            min-width: 260px;
            outline: none;
            transition: border-color 0.2s;
        }}
        .search-input:focus {{
            border-color: var(--accent);
        }}
        .filters {{
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
        }}
        .filter-btn {{
            background: var(--surface);
            border: 1px solid var(--border);
            color: var(--text-muted);
            padding: 6px 12px;
            border-radius: 6px;
            font-size: 13px;
            cursor: pointer;
            transition: all 0.2s;
        }}
        .filter-btn.active, .filter-btn:hover {{
            background: var(--accent-glow);
            color: var(--accent);
            border-color: var(--accent);
        }}
        .fleet-table {{
            width: 100%;
            border-collapse: collapse;
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 10px;
            overflow: hidden;
        }}
        .fleet-table th, .fleet-table td {{
            padding: 12px 18px;
            text-align: left;
            font-size: 13.5px;
            border-bottom: 1px solid var(--border);
        }}
        .fleet-table th {{
            background: #161f30;
            color: var(--text-muted);
            font-weight: 600;
            font-size: 12.5px;
            text-transform: uppercase;
        }}
        .fleet-table tr:hover {{
            background: var(--surface-hover);
        }}
        .badge {{
            display: inline-block;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 11.5px;
            font-weight: 600;
        }}
        .badge-pass {{
            background: rgba(16, 185, 129, 0.15);
            color: var(--pass-color);
            border: 1px solid rgba(16, 185, 129, 0.3);
        }}
        .badge-warn {{
            background: rgba(245, 158, 11, 0.15);
            color: var(--warn-color);
            border: 1px solid rgba(245, 158, 11, 0.3);
        }}
        .badge-fail {{
            background: rgba(239, 68, 68, 0.15);
            color: var(--danger-color);
            border: 1px solid rgba(239, 68, 68, 0.35);
        }}
        .badge-category {{
            background: rgba(56, 189, 248, 0.1);
            color: var(--accent);
            border: 1px solid rgba(56, 189, 248, 0.25);
        }}
        .tag-armor {{
            font-size: 11px;
            color: #a78bfa;
            background: rgba(167, 139, 250, 0.1);
            padding: 2px 6px;
            border-radius: 4px;
            margin-left: 6px;
        }}
        .focus-text {{
            max-width: 420px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            color: var(--text-muted);
        }}
        .code-stats {{
            font-family: Consolas, monospace;
            font-size: 12px;
            color: var(--text-dim);
        }}
        .footer {{
            margin-top: 32px;
            padding-top: 16px;
            border-top: 1px solid var(--border);
            display: flex;
            justify-content: space-between;
            font-size: 12px;
            color: var(--text-dim);
        }}
    </style>
</head>
<body>
    <div class="header">
        <div class="header-title">
            <h1>🛸 AGY-OS 全域矩阵健康度与门禁看板</h1>
            <span class="badge {header_badge_cls}">{header_badge_text}</span>
        </div>
        <div class="header-meta">
            <span>生成时间: {now_str}</span> | <span>单文件零依赖自包含</span>
        </div>
    </div>

    <div class="kpi-grid">
        <div class="kpi-card">
            <div class="kpi-label">活跃桌面应用矩阵</div>
            <div class="kpi-val">{total_apps} <span>款物理工程</span></div>
        </div>
        <div class="kpi-card">
            <div class="kpi-label">门禁合规满绿率</div>
            <div class="kpi-val" style="color: {kpi_color};">{pass_apps} / {total_apps} <span>{kpi_sub}</span></div>
        </div>
        <div class="kpi-card">
            <div class="kpi-label">底层透明加速状态</div>
            <div class="kpi-val" style="color: var(--accent);">
                {"orjson (Rust 4.6x)" if is_fast else "标准库 json (安全降级)"}
            </div>
        </div>
        <div class="kpi-card">
            <div class="kpi-label">全域代码模块规模</div>
            <div class="kpi-val">{total_py + total_web} <span>(Py: {total_py} | Web: {total_web})</span></div>
        </div>
    </div>

    <div class="controls">
        <input type="text" id="searchInput" class="search-input" placeholder="🔍 检索应用名称、分类或焦点待办..." oninput="filterApps()">
        <div class="filters">
            <button class="filter-btn active" onclick="setCategory('ALL')">全部应用 ({total_apps})</button>
            <button class="filter-btn" onclick="setCategory('中枢母港')">中枢母港</button>
            <button class="filter-btn" onclick="setCategory('短剧影视')">短剧影视</button>
            <button class="filter-btn" onclick="setCategory('小说创作')">小说创作</button>
            <button class="filter-btn" onclick="setCategory('音视频前端')">音视频前端</button>
            <button class="filter-btn" onclick="setCategory('电力工程')">电力工程</button>
            <button class="filter-btn" onclick="setCategory('业务矩阵')">业务矩阵</button>
        </div>
    </div>

    <table class="fleet-table">
        <thead>
            <tr>
                <th style="width: 220px;">应用名称</th>
                <th style="width: 100px;">领域分类</th>
                <th style="width: 80px;">门禁状态</th>
                <th>当前核心推进焦点 (STATE.md)</th>
                <th style="width: 130px;">代码统计</th>
                <th style="width: 180px;">安全物理快照</th>
            </tr>
        </thead>
        <tbody id="appTableBody">
            <!-- 由内嵌 JS 动态渲染 -->
        </tbody>
    </table>

    <div class="footer">
        <div>反重力智能体底座系统 (AGY-OS) | 项目构建器母港出品</div>
        <div>对标 GitHub 标杆: pytest-html (--self-contained-html) & ijl/orjson (⭐8.2k)</div>
    </div>

    <script>
        const APPS_DATA = {apps_json};
        let currentCategory = "ALL";

        function renderApps(apps) {{
            const tbody = document.getElementById("appTableBody");
            if (apps.length === 0) {{
                tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding: 24px; color: var(--text-dim);">未找到匹配的应用</td></tr>';
                return;
            }}
            tbody.innerHTML = apps.map(app => `
                <tr>
                    <td>
                        <strong style="color: var(--text-main); font-size: 14px;">${{escapeHtml(app.name)}}</strong>
                        ${{app.has_armor ? '<span class="tag-armor" title="已挂载反虚伪防爆装甲">ARMOR</span>' : ''}}
                    </td>
                    <td><span class="badge badge-category">${{escapeHtml(app.category)}}</span></td>
                    <td><span class="badge ${{app.status === 'FAIL' ? 'badge-fail' : (app.status === 'WARN' ? 'badge-warn' : 'badge-pass')}}">${{escapeHtml(app.status)}}</span></td>
                    <td><div class="focus-text" title="${{escapeHtml(app.focus)}}">${{escapeHtml(app.focus)}}</div></td>
                    <td><span class="code-stats">Py: ${{app.py_count}} | Web: ${{app.web_count}}</span></td>
                    <td><code style="font-size: 12px; color: var(--text-muted);">${{escapeHtml(app.snapshot)}}</code></td>
                </tr>
            `).join("");
        }}

        function filterApps() {{
            const query = document.getElementById("searchInput").value.trim().toLowerCase();
            const filtered = APPS_DATA.filter(app => {{
                const matchCategory = (currentCategory === "ALL" || app.category === currentCategory);
                const matchQuery = !query || 
                    app.name.toLowerCase().includes(query) ||
                    app.category.toLowerCase().includes(query) ||
                    app.focus.toLowerCase().includes(query);
                return matchCategory && matchQuery;
            }});
            renderApps(filtered);
        }}

        function setCategory(cat) {{
            currentCategory = cat;
            document.querySelectorAll(".filter-btn").forEach(btn => {{
                if (btn.innerText.startsWith(cat) || (cat === "ALL" && btn.innerText.startsWith("全部应用"))) {{
                    btn.classList.add("active");
                }} else {{
                    btn.classList.remove("active");
                }}
            }});
            filterApps();
        }}

        function escapeHtml(str) {{
            if (!str) return "";
            return str.replace(/[&<>'"]/g, 
                tag => ({{
                    '&': '&amp;',
                    '<': '&lt;',
                    '>': '&gt;',
                    "'": '&#39;',
                    '"': '&quot;'
                }}[tag] || tag)
            );
        }}

        // 初始化渲染
        renderApps(APPS_DATA);
    </script>
</body>
</html>
"""


def generate(output_path: Optional[Path] = None, open_browser: bool = False) -> Path:
    """执行大盘全链路生成并输出到指定文件。"""
    if output_path is None:
        target = Path.cwd() / "dist" / "agy_fleet_dashboard.html"
    else:
        target = output_path

    target.parent.mkdir(parents=True, exist_ok=True)

    from agy_builder.atomic_fs import atomic_write_text

    apps = scan_fleet()
    content = render_dashboard_html(apps)
    atomic_write_text(target, content, encoding="utf-8")

    if open_browser:
        try:
            import webbrowser
            webbrowser.open(target.as_uri())
        except Exception as e:
            logger.warning("调用系统默认浏览器打开看板失败: %s", e)

    return target
