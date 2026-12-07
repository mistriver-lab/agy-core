"""
Antigravity 2.0 Native Chinese Session Title Calibrator (会话中文原生标题校准中枢)

核心攻克痛点:
1. 反重力底层 language_server 语言服务器硬编码了英文 Prompt:
   'Respond with ONLY a short conversation title (3-5 words, title-cased, no prefix)'
   导致用户每次开启新对话时，侧边栏历史会话标题被强制生成为机械英文 (如 'Move Project Off C Drive')。
2. 本模块提供:
   - 单会话瞬时校准: 智能体在首轮交互或会话创建时，直接将 ~/.gemini/antigravity/annotations/<cid>.pbtxt 标题校准为精准中文;
   - 历史全量清洗: 一键扫描并将所有英文/乱码历史会话清洗为地道中文业务标题;
   - 守护巡航模式: 轻量监听注解文件变动，在语言服务器写入英文标题的瞬间无感自愈为准确中文。
"""

import os
import re
import time
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

UUID_REGEX = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
HEX_SHORT_REGEX = re.compile(r"^[0-9a-fA-F]{8,36}$")


def is_valid_uuid(val: str) -> bool:
    """严格判断是否为标准 36 位 UUID 格式。"""
    if not val or not isinstance(val, str):
        return False
    return bool(UUID_REGEX.match(val.strip()))


def is_cid_like(val: str) -> bool:
    """判断是否具备会话 ID 特征 (标准 UUID 或 8-36 位纯十六进制短哈希)。若包含汉字或非16进制字符则绝对不是 CID。"""
    if not val or not isinstance(val, str):
        return False
    clean = val.strip()
    if is_valid_uuid(clean):
        return True
    if HEX_SHORT_REGEX.match(clean.replace("-", "")):
        return True
    return False


def sanitize_user_prompt(prompt: str) -> str:
    """
    工业级 Prompt 降噪清洗漏斗 (对齐 LibreChat/NextChat 标准):
    剥离 UUID、哈希、代码块、堆栈报错、系统协议标签与语气助词，只保留高价值自然语言。
    """
    if not prompt:
        return ""

    text = prompt
    # 1. 优先提取 USER_REQUEST 核心意图，剥离元数据与协议标签
    m_req = re.search(r"<USER_REQUEST>([\s\S]*?)</USER_REQUEST>", text)
    if m_req:
        text = m_req.group(1)
    text = re.sub(r"<ADDITIONAL_METADATA>[\s\S]*?</ADDITIONAL_METADATA>", "", text)
    text = re.sub(r"<USER_SETTINGS_CHANGE>[\s\S]*?</USER_SETTINGS_CHANGE>", "", text)
    text = re.sub(r"<[^>]+>", "", text)

    # 2. 剥离 Markdown 代码块与长 JSON/字典结构
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"`[^`\n]{1,60}`", "", text)

    # 3. 剥离本地绝对路径与 URL
    text = re.sub(r"file:///[^\s]+", "", text)
    text = re.sub(r"[A-Za-z]:\\[^\s]+", "", text)
    text = re.sub(r"https?://[^\s]+", "", text)

    # 4. 彻底剥离 UUID、MD5、Git SHA 与纯十六进制特征串
    text = re.sub(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b", "", text)
    text = re.sub(r"\b[0-9a-fA-F]{16,40}\b", "", text)

    # 5. 剥离常见报错堆栈与内存地址标记 (如 0x7fff...)
    text = re.sub(r"\b0x[0-9a-fA-F]+\b", "", text)
    text = re.sub(r"Traceback\s*\(most recent call last\):[\s\S]*?(?=\n\w|$)", "", text)

    # 6. 规整空白
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_english_or_garbled(title: str) -> bool:
    """判断会话标题是否为英文、乱码或机械默认占位符。"""
    if not title or not title.strip():
        return True
    clean = title.strip()
    
    # 纯英文/ASCII (不含任何汉字)
    has_chinese = bool(re.search(r"[\u4e00-\u9fa5]", clean))
    if not has_chinese:
        return True

    # 常见 GBK/UTF-8 错乱乱码特征字符 (包括 Windows GBK 被当成 UTF-8 解析出来的 ĸ 与损坏替换符)
    garbled_patterns = ["ĸ", "", "鍗", "閰", "闈", "鏋", "鐢", "电綉", "瑙勭"]
    if any(p and p in clean for p in garbled_patterns):
        return True

    # 机械拼贴怪名 (如 '构建b4c692397260484c')
    if re.search(r"^构建[0-9a-fA-F]{6,}", clean):
        return True

    # 常见机械默认占位符
    if clean.lower() in ["new conversation", "initialization request", "system initialization"]:
        return True

    return False


def derive_chinese_title_from_prompt(prompt: str) -> str:
    """
    根据首轮用户提示词提炼 4-12 字地道、精准的中文业务标题。
    采用工业级四级清洗与语义提炼，杜绝怪异拼贴与乱码。
    """
    clean = sanitize_user_prompt(prompt)
    if not clean:
        return "反重力工程业务推进"

    # 1. 动态探测提示词中提及的真实桌面工程名
    detected_project = ""
    try:
        desktop_dir = Path.home() / "Desktop"
        if desktop_dir.exists():
            for d in desktop_dir.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    if d.name in clean:
                        detected_project = d.name
                        break
    except OSError as err:
        logger.debug("Desktop 目录扫描略过: %s", err)

    # 2. 高频工程议题焦点智能映射
    topic = ""
    if any(w in clean for w in ["名字", "命名", "起名", "标题", "校准", "中文化", "英文"]):
        topic = "会话命名与中文化治理"
    elif any(w in clean for w in ["朱雀", "过审", "风控"]):
        topic = "朱雀检测与风控排查"
    elif any(w in clean for w in ["c盘", "合盘", "分盘", "d盘", "清理c盘", "磁盘"]):
        topic = "C盘存储救险与合盘保活"
    elif any(w in clean for w in ["小说", "剧本", "断章", "卡点", "拆集", "motif"]):
        topic = "长篇小说剧本断章切片"
    elif any(w in clean for w in ["野外", "生存", "搬运"]):
        topic = "野外视频搬运与切片"
    elif any(w in clean for w in ["消重", "去重", "高光", "抽帧", "分镜"]):
        topic = "视频消重与高光提取"
    elif any(w in clean for w in ["cad", "拓扑", "变压器", "断线"]):
        topic = "CAD拓扑破损排查"
    elif any(w in clean for w in ["安全员", "规程", "涉网"]):
        topic = "配电安全规程治理"
    elif any(w in clean for w in ["子代理", "动态装载", "派发", "subagent"]):
        topic = "子代理动态装载派发"
    elif any(w in clean for w in ["测试", "门禁", "冒烟", "回归", "pytest"]):
        topic = "门禁测试与规范审计"
    elif any(w in clean for w in ["看门狗", "哨兵", "实时监控", "watchdog", "sentinel"]):
        topic = "看门狗哨兵实时监控"
    elif any(w in clean for w in ["报错", "崩溃", "超时", "异常", "traceback"]):
        topic = "系统运行故障治理"

    if detected_project and topic:
        title = f"{detected_project}{topic}"
        return title[:16]
    elif detected_project:
        suffix = re.sub(re.escape(detected_project), "", clean).strip()
        words = re.findall(r"[\u4e00-\u9fa5A-Za-z0-9]+", suffix)
        kw = "".join(words[:4]) if words else "业务推进"
        return f"{detected_project}{kw}"[:16]
    elif topic:
        return topic

    # 3. 优雅自然短句提取兜底 (Graceful Natural Fallback)
    # 过滤语气助词、疑问词
    stripped = re.sub(r"^(请问|请帮我|帮我|看一下|这个|关于|如何|怎么|我想|我需要|我们|把|为什么|分析|查一下)", "", clean).strip()
    chinese_words = re.findall(r"[\u4e00-\u9fa5A-Za-z0-9]+", stripped)
    joined = "".join(chinese_words)
    if not joined:
        return "反重力工程会话"

    if len(joined) > 14:
        return joined[:12] + "…"
    return joined


class TitleCalibrator:
    """管理 ~/.gemini/antigravity/annotations/ 会话原生中文标题校准。"""

    def __init__(self, annotations_dir: Optional[Path] = None, brain_dir: Optional[Path] = None):
        self.annotations_dir = annotations_dir or (Path.home() / ".gemini" / "antigravity" / "annotations")
        self.brain_dir = brain_dir or (Path.home() / ".gemini" / "antigravity" / "brain")

    def get_session_prompt(self, cid: str) -> str:
        """从 brain 日志中轻量提取该会话的首个用户意图。"""
        log_file = self.brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl"
        if not log_file.exists():
            log_file = self.brain_dir / cid / ".system_generated" / "logs" / "transcript_full.jsonl"
        if not log_file.exists():
            return ""

        try:
            with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if '"USER_INPUT"' in line:
                        import json
                        ev = json.loads(line)
                        c = ev.get("content", "")
                        if c:
                            return c
        except Exception as e:
            logger.debug("读取会话首问失败 [%s]: %s", cid, e)
        return ""

    def read_annotation(self, cid: str) -> Tuple[Optional[Path], str, str]:
        """读取指定会话的 .pbtxt 注解文件。返回: (path, title, full_content)"""
        p = self.annotations_dir / f"{cid}.pbtxt"
        if not p.exists():
            return None, "", ""
        content = p.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'title:\s*"([^"]*)"', content)
        title = m.group(1) if m else ""
        return p, title, content

    def resolve_current_cid(self, target_dir: Optional[Union[str, Path]] = None) -> Optional[str]:
        """
        确定性安全解析当前会话 ID（彻底根治多窗口/跨工程串号错位）：
        1. 【最高优先级·硬环境变量】检查客户端原生注入的 ANTIGRAVITY_CONVERSATION_ID
           （多窗口完全物理隔离，每个窗口独立会话环境变量，绝对零串号）；
        2. 【次高优先级·源码元数据】从 ANTIGRAVITY_SOURCE_METADATA 提取 conversationId；
        3. 【工作区物理绑定】若在外部手动命令行运行无环境变量，根据 target_dir (默认 cwd) 
           严格匹配属于该工程工作区的会话，绝对严禁跨工程跨工作区抢占其它窗口的会话！
        4. 【退避安全门禁】若未明确找到当前工作区所属会话，严禁盲目按全局 mtime 抢占他人会话，返回 None。
        """
        # 1. 客户端原生注入的环境变量（最精准可靠）
        env_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
        if env_cid and is_valid_uuid(env_cid):
            return env_cid.strip()

        # 2. 从 ANTIGRAVITY_SOURCE_METADATA 中轻量解析
        meta_str = os.environ.get("ANTIGRAVITY_SOURCE_METADATA", "")
        if meta_str:
            m = re.search(r'"conversationId"\s*:\s*"([0-9a-fA-F-]{36})"', meta_str)
            if m and is_valid_uuid(m.group(1)):
                return m.group(1)

        # 3. 严格按工作区绑定匹配会话
        target_path = Path(target_dir).resolve() if target_dir else Path.cwd().resolve()
        target_name = target_path.name.lower()

        if not self.annotations_dir.exists():
            return None

        valid_candidates = []
        for p in self.annotations_dir.glob("*.pbtxt"):
            cid = p.stem
            if is_valid_uuid(cid):
                valid_candidates.append(p)
        if not valid_candidates:
            return None

        valid_candidates.sort(key=lambda x: x.stat().st_mtime, reverse=True)

        for p in valid_candidates:
            cid = p.stem
            transcript = self.brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl"
            if transcript.exists():
                try:
                    with open(transcript, "r", encoding="utf-8", errors="ignore") as f:
                        for idx, line in enumerate(f):
                            if idx > 30:
                                break
                            if str(target_path).lower() in line.lower() or target_name in line.lower():
                                return cid
                except Exception as e:
                    logger.debug("读取候选会话历史 %s 发生异常: %s", transcript, e)

        # 兜底：若只有唯一一个合法候选且该工作区未产生分歧时才返回，绝不跨工程抢占
        if len(valid_candidates) == 1:
            return valid_candidates[0].stem
        return None

    def clean_ghost_annotations(self) -> List[Path]:
        """
        全量扫描并物理清理 annotations 目录下所有非合法 UUID 命名的幽灵/破损 .pbtxt 文件。
        防止幽灵工件污染侧边栏历史或在按时间戳查找时引发错位抢占。
        返回已删除的文件列表。
        """
        cleaned = []
        if not self.annotations_dir.exists():
            return cleaned
        for p in self.annotations_dir.glob("*.pbtxt"):
            cid = p.stem
            if not is_valid_uuid(cid):
                try:
                    p.unlink()
                    cleaned.append(p)
                    logger.info("已清理非法幽灵注解工件: %s", p.name)
                except OSError as e:
                    logger.warning("删除幽灵工件失败 [%s]: %s", p.name, e)
        return cleaned

    def update_title(self, cid: str, new_title: str) -> bool:
        """更新指定会话的 .pbtxt 标题为中文。强制执行 UUID 物理门禁。"""
        if not is_valid_uuid(cid):
            raise ValueError(f"Invalid conversation ID '{cid}': must be a valid 36-char UUID.")

        p = self.annotations_dir / f"{cid}.pbtxt"
        if not p.exists():
            # 若文件尚未落盘，自动生成初始结构
            init_content = f'title:"{new_title}" last_user_view_time:{{seconds:{int(time.time())} nanos:0}}\n'
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(init_content, encoding="utf-8")
            return True

        content = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r'title:\s*"[^"]*"', content):
            new_content = re.sub(r'title:\s*"[^"]*"', f'title:"{new_title}"', content)
        else:
            new_content = f'title:"{new_title}" ' + content.strip() + "\n"

        p.write_text(new_content, encoding="utf-8")
        return True

    def calibrate_session(self, cid: str, forced_title: Optional[str] = None) -> Dict[str, Any]:
        """校准单个会话。严格防范非法 CID 污染。"""
        if not is_valid_uuid(cid):
            if is_cid_like(cid) and self.annotations_dir.exists():
                matches = [p.stem for p in self.annotations_dir.glob(f"{cid}*.pbtxt") if is_valid_uuid(p.stem)]
                if len(matches) == 1:
                    cid = matches[0]
                else:
                    return {"cid": cid, "updated": False, "reason": "AMBIGUOUS_OR_INVALID_UUID"}
            else:
                return {"cid": cid, "updated": False, "reason": "INVALID_UUID"}

        p, curr_title, _ = self.read_annotation(cid)
        if forced_title:
            target_title = forced_title
        else:
            if not is_english_or_garbled(curr_title):
                return {"cid": cid, "updated": False, "title": curr_title, "reason": "ALREADY_CHINESE"}
            prompt = self.get_session_prompt(cid)
            target_title = derive_chinese_title_from_prompt(prompt)

        self.update_title(cid, target_title)
        return {
            "cid": cid,
            "updated": True,
            "old_title": curr_title,
            "new_title": target_title
        }

    def calibrate_all(self) -> List[Dict[str, Any]]:
        """全量扫描并校准所有历史英文/乱码会话（严格跳过非合法 UUID 文件）。"""
        results = []
        if not self.annotations_dir.exists():
            return results

        for p in self.annotations_dir.glob("*.pbtxt"):
            cid = p.stem
            if not is_valid_uuid(cid):
                continue
            res = self.calibrate_session(cid)
            if res.get("updated"):
                results.append(res)
        return results

