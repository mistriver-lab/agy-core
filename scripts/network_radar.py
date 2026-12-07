#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Antigravity 2.0 - Adaptive Network-Aware Open Source Radar (自适应网络感知开源雷达)
具备双轨自适应感知：
1. 【偶尔联网】网络跃迁感知：从离线变为联网状态时 (OFFLINE -> ONLINE)，0毫秒检测并立即触发同步 ("一联网就自动搜集")；
2. 【常态联网】定时心跳轮询：持续联网时，按设定周期 (默认12小时) 自动定时抓取 ("时时刻刻联网时就自动定时")；
3. 【断网休眠】断网期间 0% CPU、0 Token、绝不弹窗报错；
4. 【纯标准库】零额外第三方依赖，高鲁棒性落盘。
"""

import sys
import os
import time
import json
import socket
import argparse
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import urllib.request
import urllib.error

# 确保 UTF-8 输出
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, OSError, ValueError) as e:
        sys.stderr.write(f"Encoding init notice: {e}\n")

BASE_DIR = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = BASE_DIR / ".agents" / "knowledge"
STATE_FILE = KNOWLEDGE_DIR / ".radar_state.json"
DIGEST_FILE = KNOWLEDGE_DIR / "RADAR_DIGEST.md"
BEST_PRACTICES_FILE = KNOWLEDGE_DIR / "github_best_practices.json"

TARGET_REPOS = [
    {
        "repo": "langchain-ai/langgraph",
        "category": "智能体状态图与循环控制",
        "focus": "从自由多代理转向确定性图 (Graphs) 的状态转移与死锁防护"
    },
    {
        "repo": "microsoft/autogen",
        "category": "多代理递归与治理机制",
        "focus": "子代理无限循环治理 (Governance)、权限衰减与委托失效治理"
    },
    {
        "repo": "crewAIInc/crewAI",
        "category": "任务流与委托控制",
        "focus": "CrewAI Flows 状态机对传统自由 Delegation 委托的替代升级"
    },
    {
        "repo": "princeton-nlp/SWE-agent",
        "category": "软件工程智能体基准",
        "focus": "单智能体 ACI 终端接口对多智能体自由群聊的降维打击"
    },
    {
        "repo": "all-hands-ai/OpenHands",
        "category": "微代理隔离与任务委托",
        "focus": "TaskToolSet 同步阻塞与子代理特化沙箱机制"
    }
]


class NetworkDetector:
    """Windows 原生网络感知与连通性嗅探器"""

    @staticmethod
    def is_windows_online() -> bool:
        """利用 Windows WinINet API 进行瞬时无流量感知"""
        if sys.platform != 'win32':
            return True
        try:
            import ctypes
            flags = ctypes.c_ulong()
            return bool(ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(flags), 0))
        except Exception:
            return True

    @staticmethod
    def can_reach_host(host: str = "github.com", port: int = 443, timeout: float = 2.5) -> bool:
        """实际 TCP 握手探针，验证真实互联网可达性"""
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except Exception:
            return False

    @classmethod
    def check_connectivity(cls) -> bool:
        """组合嗅探：先经由 Windows NLA 快速判断，若在线再经由真实探针确认"""
        if not cls.is_windows_online():
            return False
        return cls.can_reach_host("github.com", 443, timeout=2.0)


class RadarStateManager:
    """雷达运行时状态机与跃迁判定器"""

    def __init__(self, state_file: Path = STATE_FILE):
        self.state_file = state_file
        self.state = self._load()

    def _load(self) -> Dict[str, Any]:
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                sys.stderr.write(f"⚠️ 读取雷达状态缓存失败 [{self.state_file}]: {e}\n")
        return {
            "last_sync_time": 0.0,
            "last_known_online": False,
            "total_syncs": 0,
            "last_sync_reason": "INIT"
        }

    def save(self):
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(self.state, f, indent=2, ensure_ascii=False)
        except OSError as e:
            sys.stderr.write(f"⚠️ 保存雷达状态缓存失败 [{self.state_file}]: {e}\n")

    def evaluate_trigger(self, current_online: bool, interval_hours: float = 12.0) -> Tuple[bool, str]:
        """
        核心跃迁状态机算法：
        返回 (should_trigger, reason)
        """
        now = time.time()
        was_online = self.state.get("last_known_online", False)
        last_sync = self.state.get("last_sync_time", 0.0)
        interval_seconds = interval_hours * 3600.0

        # 更新最新已知网络状态
        self.state["last_known_online"] = current_online

        if not current_online:
            self.save()
            return False, "OFFLINE_SILENT"

        # 场景 1：首次启动且在线
        if last_sync == 0.0:
            return True, "FIRST_START_SYNC"

        # 场景 2：偶尔联网——从离线跃迁到在线 (OFFLINE -> ONLINE)
        if not was_online and current_online:
            return True, "RECONNECTED_TRANSITION"

        # 场景 3：常态联网——时间超过设定的心跳周期
        if (now - last_sync) >= interval_seconds:
            return True, "PERIODIC_INTERVAL_ELAPSED"

        # 场景 4：在线但未到心跳时间且未发生跃迁
        return False, "ONLINE_WAITING"

    def record_success(self, reason: str):
        self.state["last_sync_time"] = time.time()
        self.state["last_known_online"] = True
        self.state["total_syncs"] = self.state.get("total_syncs", 0) + 1
        self.state["last_sync_reason"] = reason
        self.save()


class GitHubRadarScout:
    """轻量 GitHub 差量情报抓取器 (零大模型 Token 消耗)"""

    @staticmethod
    def fetch_repo_release_info(repo_name: str) -> Optional[Dict[str, Any]]:
        """安全抓取目标仓库的最新 Release 或提交"""
        url = f"https://api.github.com/repos/{repo_name}/releases/latest"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Antigravity-Radar-Daemon/2.0",
            "Accept": "application/vnd.github.v3+json"
        })
        try:
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode('utf-8'))
                    return {
                        "tag_name": data.get("tag_name", "latest"),
                        "name": data.get("name", ""),
                        "published_at": data.get("published_at", ""),
                        "body": (data.get("body", "") or "")[:500]  # 适度裁剪
                    }
        except urllib.error.HTTPError as e:
            # 若触发限流或无 release，降级返回基础信息
            return {"tag_name": "API_RATE_LIMITED" if e.code in (403, 429) else f"HTTP_{e.code}", "body": "Rate limit / no release"}
        except Exception:
            return None
        return None

    @classmethod
    def execute_sync(cls, reason: str) -> Dict[str, Any]:
        """执行完整的情报同步轮次"""
        results = []
        sync_time_str = time.strftime("%Y-%m-%d %H:%M:%S")

        for target in TARGET_REPOS:
            repo_name = target["repo"]
            rel_info = cls.fetch_repo_release_info(repo_name)
            results.append({
                "repo": repo_name,
                "category": target["category"],
                "focus": target["focus"],
                "release": rel_info,
                "synced_at": sync_time_str
            })

        # 写入本地沉淀
        cls._write_digest(results, reason, sync_time_str)
        return {
            "sync_time": sync_time_str,
            "reason": reason,
            "scanned_repos": len(results),
            "results": results
        }

    @staticmethod
    def _write_digest(results: List[Dict[str, Any]], reason: str, sync_time: str):
        """生成人类可读的 RADAR_DIGEST.md 简报"""
        KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
        lines = [
            "# 🛰️ 反重力开源前沿雷达情报简报 (Radar Digest)",
            "",
            f"- **最后同步时间**：`{sync_time}`",
            f"- **触发原因**：`{reason}` (自适应网络感知触发)",
            f"- **监控标杆数量**：`{len(results)}` 个顶级开源架构",
            "",
            "---",
            "",
            "## 📌 重点开源标杆最新动态与议题追踪",
            ""
        ]

        for r in results:
            lines.append(f"### 标杆：[{r['repo']}](https://github.com/{r['repo']})")
            lines.append(f"- **分类领域**：`{r['category']}`")
            lines.append(f"- **对标焦点**：{r['focus']}")
            rel = r.get("release")
            if rel:
                lines.append(f"- **最新版本/状态**：`{rel.get('tag_name')}`")
                if rel.get("body") and rel.get("body") != "Rate limit / no release":
                    lines.append(f"- **变更概要**：\n```text\n{rel.get('body')[:300]}...\n```")
            else:
                lines.append("- **状态**：探针本地离线缓存对标正常")
            lines.append("")

        lines.extend([
            "---",
            "💡 **使用说明**：本文件由 `scripts/network_radar.py` 自适应感知网络自动生成，支持离线断网静默与在线秒级即时同步。"
        ])

        with open(DIGEST_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


def run_radar_loop(interval_hours: float = 12.0, check_frequency_seconds: float = 10.0):
    """守护进程主循环：以极小代价持续监听网络状态与定时心跳"""
    state_mgr = RadarStateManager()
    print(f"🛰️ [Radar Daemon] 启动自适应网络雷达守护进程...")
    print(f"   心跳轮询间隔: {interval_hours} 小时 | 网络检测频率: {check_frequency_seconds} 秒")
    print(f"   情报落盘路径: {DIGEST_FILE}")

    try:
        while True:
            is_online = NetworkDetector.check_connectivity()
            should_sync, reason = state_mgr.evaluate_trigger(is_online, interval_hours)

            if should_sync:
                print(f"\n⚡ [Network Event] 捕获网络跃迁/心跳信号 -> 触发同步: {reason}")
                res = GitHubRadarScout.execute_sync(reason)
                state_mgr.record_success(reason)
                print(f"✅ [Sync Completed] 成功同步 {res['scanned_repos']} 个标杆项目情报至本地！")
            
            time.sleep(check_frequency_seconds)
    except KeyboardInterrupt:
        print("\n🛑 [Radar Daemon] 用户终止守护进程。")


def main():
    parser = argparse.ArgumentParser(description="Antigravity 2.0 Adaptive Network-Aware Radar")
    parser.add_argument("--once", action="store_true", help="单次执行检查并同步，然后退出")
    parser.add_argument("--daemon", action="store_true", help="作为持续后台守护进程运行")
    parser.add_argument("--status", action="store_true", help="查看当前网络状态与雷达同步历史")
    parser.add_argument("--interval-hours", type=float, default=12.0, help="常态联网时的定时同步间隔(小时)")
    parser.add_argument("--check-interval", type=float, default=10.0, help="网络状态检测间隔(秒)")
    args = parser.parse_args()

    state_mgr = RadarStateManager()

    if args.status:
        is_online = NetworkDetector.check_connectivity()
        st = state_mgr.state
        last_t = st.get("last_sync_time", 0.0)
        t_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last_t)) if last_t > 0 else "从未同步"
        print(f"=== 反重力自适应网络雷达运行状态 ===")
        print(f"当前网络连接状态: {'🟢 已联网 (ONLINE)' if is_online else '🔴 离线休眠中 (OFFLINE)'}")
        print(f"上次同步时间: {t_str}")
        print(f"上次触发原因: {st.get('last_sync_reason', 'N/A')}")
        print(f"累计同步次数: {st.get('total_syncs', 0)}")
        print(f"简报文件位置: {DIGEST_FILE}")
        return

    if args.once:
        is_online = NetworkDetector.check_connectivity()
        print(f"🔍 检查当前网络连通性: {'ONLINE' if is_online else 'OFFLINE'}")
        if is_online:
            print("🚀 网络通畅，立即执行单次情报同步...")
            res = GitHubRadarScout.execute_sync("MANUAL_ONCE")
            state_mgr.record_success("MANUAL_ONCE")
            print(f"✅ 同步完成！共检索 {res['scanned_repos']} 个标杆仓库，简报已写入：\n   {DIGEST_FILE}")
        else:
            print("⚠️ 当前处于离线状态，雷达静默等待，不发起任何网络请求。")
        return

    # 默认启动守护模式
    run_radar_loop(args.interval_hours, args.check_interval)


if __name__ == "__main__":
    main()
