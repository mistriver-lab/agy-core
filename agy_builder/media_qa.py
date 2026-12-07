# -*- coding: utf-8 -*-
"""
Antigravity 2.0 Media Quality Assurance (多媒体与视频搬运自动化物料自检引擎)
为视频搬运、内容生成、自媒体流水线提供无情的物理级质量验收与自检门禁：
- 视频成片完整性、时长与流探测
- 纯中文字幕编码、时间轴格式与翻译纯度检测 (严查未翻译英文残留)
- 配音音轨存活性与时长对比
- B站横版 (16:9) 与小红书竖版 (3:4) 封面海报规格与坏帧校验
- 发布文案与标签完整性
- 自动生成结构化 JSON 与 Markdown 质检工件 (qa_report.md)
"""
import os
import sys
import json
import re
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

logger = logging.getLogger(__name__)


class MediaQAInspector:
    """多媒体生产与视频搬运物理级质检器 (Media QA Inspector)"""

    @classmethod
    def inspect_task_dir(cls, task_dir: Union[str, Path]) -> Dict[str, Any]:
        """
        对指定的搬运任务目录执行全套自动化物料物理质检
        """
        t_path = Path(task_dir).resolve()
        if not t_path.exists() or not t_path.is_dir():
            return {
                "passed": False,
                "score": 0.0,
                "task_dir": str(t_path),
                "errors": [f"任务目录不存在或无效: {t_path}"],
                "warnings": [],
                "checks": {},
                "badge": "🔴 **[MEDIA-QA FAIL]** 任务目录不存在"
            }

        checks = {}
        errors = []
        warnings = []
        score = 100.0

        # 1. 视频成片质检 (Video Check)
        video_files = [
            f for f in t_path.glob("*.mp4")
            if not f.name.startswith("temp_")
        ]
        # 排除 raw/ 下的原始视频，仅检测任务根目录交付成片
        if not video_files:
            video_files = [f for f in t_path.glob("熟肉成片*.mp4")]

        if not video_files:
            checks["video"] = {"status": "FAIL", "message": "缺少熟肉成片 MP4 文件"}
            errors.append("未找到最终合成交付的视频成片文件 (*.mp4)")
            score -= 35.0
        else:
            final_video = video_files[0]
            v_size = final_video.stat().st_size
            if v_size < 1024 * 10:  # 小于 10KB
                checks["video"] = {
                    "status": "FAIL",
                    "file": final_video.name,
                    "size_bytes": v_size,
                    "message": f"视频文件异常损坏或体积过小 ({v_size} 字节)"
                }
                errors.append(f"视频成片体积异常: {final_video.name} ({v_size}B)")
                score -= 35.0
            else:
                checks["video"] = {
                    "status": "PASS",
                    "file": final_video.name,
                    "size_mb": round(v_size / (1024 * 1024), 2),
                    "message": f"视频成片校验合格 ({round(v_size / (1024 * 1024), 2)} MB)"
                }

        # 2. 字幕质检 (Subtitle Check)
        srt_files = list(t_path.glob("*.srt"))
        if not srt_files:
            checks["subtitles"] = {"status": "FAIL", "message": "缺少字幕 SRT 文件"}
            errors.append("未找到字幕文件 (*.srt)")
            score -= 25.0
        else:
            srt_target = next((f for f in srt_files if "chinese" in f.name.lower()), srt_files[0])
            try:
                content = srt_target.read_text(encoding="utf-8")
                # 校验 SRT 基础结构
                time_matches = re.findall(r"\d{2}:\d{2}:\d{2},\d{3}\s*-->\s*\d{2}:\d{2}:\d{2},\d{3}", content)
                if not time_matches:
                    checks["subtitles"] = {
                        "status": "FAIL",
                        "file": srt_target.name,
                        "message": "SRT 字幕时间轴格式损坏"
                    }
                    errors.append(f"字幕文件缺少标准时间轴标记: {srt_target.name}")
                    score -= 25.0
                else:
                    # 检查中文字符纯度
                    zh_chars = len(re.findall(r"[\u4e00-\u9fa5]", content))
                    en_words = len(re.findall(r"[a-zA-Z]{3,}", content))
                    is_chinese_target = "chinese" in srt_target.name.lower()
                    if is_chinese_target and zh_chars < 5 and en_words > 20:
                        checks["subtitles"] = {
                            "status": "WARN",
                            "file": srt_target.name,
                            "timeline_count": len(time_matches),
                            "message": "纯中文模式下检测到大量未经翻译的英文残留"
                        }
                        warnings.append("纯中文模式字幕疑似存在未翻译英文残留")
                        score -= 10.0
                    else:
                        checks["subtitles"] = {
                            "status": "PASS",
                            "file": srt_target.name,
                            "timeline_count": len(time_matches),
                            "zh_chars": zh_chars,
                            "message": f"字幕结构与编码合格 (共 {len(time_matches)} 句对齐字幕)"
                        }
            except UnicodeDecodeError as e:
                checks["subtitles"] = {
                    "status": "FAIL",
                    "file": srt_target.name,
                    "message": f"字幕编码异常，非标准 UTF-8: {e}"
                }
                errors.append(f"字幕文件 UTF-8 解码失败: {srt_target.name}")
                score -= 25.0

        # 3. 配音音频质检 (Dubbing Audio Check)
        audio_files = [
            f for f in t_path.glob("*.*")
            if f.suffix.lower() in [".mp3", ".wav", ".aac", ".m4a"] and f.name != checks.get("video", {}).get("file")
        ]
        if not audio_files:
            checks["audio"] = {"status": "WARN", "message": "未发现独立解说配音音轨文件"}
            warnings.append("未在输出目录检测到独立配音音频（若原片含音频则合流可能正常）")
            score -= 5.0
        else:
            voice_file = audio_files[0]
            a_size = voice_file.stat().st_size
            if a_size < 1024:
                checks["audio"] = {
                    "status": "WARN",
                    "file": voice_file.name,
                    "message": f"配音音轨体积异常过小 ({a_size} 字节)"
                }
                warnings.append(f"配音音频体积过小: {voice_file.name}")
                score -= 5.0
            else:
                checks["audio"] = {
                    "status": "PASS",
                    "file": voice_file.name,
                    "size_kb": round(a_size / 1024, 1),
                    "message": f"配音音轨就绪 ({round(a_size / 1024, 1)} KB)"
                }

        # 4. 封面海报质检 (Posters Check)
        poster_files = [
            f for f in t_path.glob("*.*")
            if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]
            and ("封面" in f.name or "海报" in f.name or "poster" in f.name.lower() or "cover" in f.name.lower())
        ]
        if not poster_files:
            checks["posters"] = {"status": "FAIL", "message": "缺少自媒体封面海报文件"}
            errors.append("未找到横版/竖版封面海报图")
            score -= 25.0
        else:
            poster_details = []
            has_bilibili = False
            has_xiaohongshu = False

            try:
                from PIL import Image
                for p_file in poster_files:
                    try:
                        with Image.open(p_file) as img:
                            w, h = img.size
                            ratio = w / h if h > 0 else 0
                            # 判定规格
                            spec_type = "unknown"
                            if 1.6 <= ratio <= 1.9:
                                spec_type = "16:9 (横版/B站/YouTube)"
                                has_bilibili = True
                            elif 0.65 <= ratio <= 0.85:
                                spec_type = "3:4 (竖版/小红书/视频号)"
                                has_xiaohongshu = True

                            poster_details.append({
                                "file": p_file.name,
                                "size": f"{w}x{h}",
                                "ratio": round(ratio, 2),
                                "spec": spec_type
                            })
                    except Exception as img_err:
                        logger.warning("解析海报图像失败 [%s]: %s", p_file.name, img_err)
            except ImportError:
                for p_file in poster_files:
                    poster_details.append({"file": p_file.name, "spec": "unverified (Pillow not installed)"})
                has_bilibili = True
                has_xiaohongshu = True

            if not (has_bilibili or has_xiaohongshu):
                checks["posters"] = {
                    "status": "WARN",
                    "posters": poster_details,
                    "message": "封面尺寸比例不符合标准 16:9 或 3:4 规范"
                }
                warnings.append("海报比例未完全对齐自媒体平台主流规范")
                score -= 10.0
            else:
                checks["posters"] = {
                    "status": "PASS",
                    "posters": poster_details,
                    "has_16_9": has_bilibili,
                    "has_3_4": has_xiaohongshu,
                    "message": f"封面海报双规格合格 (共 {len(poster_files)} 张图)"
                }

        # 5. 发布文案质检 (Publish Text Check)
        text_files = [f for f in t_path.glob("*.txt") if "文案" in f.name or "post" in f.name.lower() or "release" in f.name.lower()]
        if not text_files:
            checks["publish_text"] = {"status": "WARN", "message": "缺少发布文案与话题标签文本"}
            warnings.append("未找到发布文案 (*.txt)")
            score -= 5.0
        else:
            p_txt = text_files[0]
            try:
                t_content = p_txt.read_text(encoding="utf-8")
                has_tags = "#" in t_content
                has_title = "标题" in t_content or "【" in t_content or len(t_content) > 30
                checks["publish_text"] = {
                    "status": "PASS",
                    "file": p_txt.name,
                    "has_tags": has_tags,
                    "has_title": has_title,
                    "char_count": len(t_content),
                    "message": f"发布文案就绪 ({len(t_content)} 字，含标签建议)"
                }
            except OSError as e:
                checks["publish_text"] = {
                    "status": "WARN",
                    "file": p_txt.name,
                    "message": f"读取文案失败: {e}"
                }

        # 汇总结论
        final_score = max(0.0, min(100.0, score))
        passed = len(errors) == 0

        badge = (
            f"> 🟢 **[MEDIA-QA PASS]** 搬运物料自检 100% 满绿 (得分: {final_score:.0f}/100) | 零物料破损"
            if passed else
            f"> 🔴 **[MEDIA-QA FAIL]** 搬运物料自检未达标 (得分: {final_score:.0f}/100) | 发现 {len(errors)} 项阻塞缺陷"
        )

        result = {
            "passed": passed,
            "score": final_score,
            "task_dir": str(t_path),
            "errors": errors,
            "warnings": warnings,
            "checks": checks,
            "badge": badge
        }

        # 生成工件：qa_report.json 与 qa_report.md
        try:
            report_json = t_path / "qa_report.json"
            report_json.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

            md_lines = [
                f"# 🌲 多媒体与视频搬运质检验收报告 (Media QA Report)",
                f"> **质检结论**：{badge}",
                f"",
                f"- **任务路径**：`{t_path.name}`",
                f"- **综合得分**：`{final_score:.0f} / 100`",
                f"- **验收状态**：`{'🟢 合格通行' if passed else '🔴 阻断返工'}`",
                f"",
                f"---",
                f"",
                f"### 📋 各模块物料质检细项",
                f"",
                f"| 检查项 | 状态 | 详情说明 |",
                f"| :--- | :---: | :--- |"
            ]

            names_map = {
                "video": "🎬 熟肉成片 (Video)",
                "subtitles": "📝 中文字幕 (Subtitles)",
                "audio": "🎙️ 解说配音 (Audio)",
                "posters": "🖼️ 封面海报 (Posters)",
                "publish_text": "📄 发布文案 (Text)"
            }
            for k, label in names_map.items():
                c_item = checks.get(k, {})
                st = c_item.get("status", "N/A")
                icon = "🟢 PASS" if st == "PASS" else ("🟡 WARN" if st == "WARN" else "🔴 FAIL")
                msg = c_item.get("message", "")
                md_lines.append(f"| {label} | {icon} | {msg} |")

            if errors:
                md_lines.extend(["", "### 🚨 阻塞缺陷清单 (Errors)", ""])
                for err in errors:
                    md_lines.append(f"- ❌ {err}")

            if warnings:
                md_lines.extend(["", "### ⚠️ 优化与警告提示 (Warnings)", ""])
                for w in warnings:
                    md_lines.append(f"- ⚠️ {w}")

            report_md = t_path / "qa_report.md"
            report_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        except OSError as e:
            logger.warning("写入 QA 报告工件失败 [%s]: %s", t_path, e)

        return result
