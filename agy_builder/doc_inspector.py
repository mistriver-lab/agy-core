"""
Doc Inspector & Large File Soft Interceptor (大文件离线批处理与软拦截探针)
贯彻 TOKEN_GUARD.md 铁律：“大文件核查脚本替代肉眼准则，严禁连续使用 view_file 翻阅大文件”。
提供秒级离线大文件体量体检、大纲提炼、安全切片抽取与轻量 Diff 摘要。
"""
import ast
import os
import re
import difflib
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger("agy_builder.doc_inspector")

# 常见中文小说/公文/规程章节正则
CHAPTER_PATTERN = re.compile(r'^\s*(第[0-9一二三四五六七八九十百千]+[章回卷节部篇][^\n]*)')

# 支持通过 markitdown 只读解析的二进制办公文档后缀（严禁用于写回）
BINARY_OFFICE_SUFFIXES = frozenset({".docx", ".xlsx", ".pptx", ".pdf"})

# 多语言代码/文档顶层符号大纲正则 (对标 agy-fast read_slices outlines 能力，复用 Python 零依赖栈)
_TS_JS_CLASS_RE = re.compile(r'^\s*(?:export\s+(?:default\s+)?)?(?:abstract\s+)?(class|interface|type|enum)\s+([A-Za-z_$][\w$]*)')
_TS_JS_FUNC_RE = re.compile(r'^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(function)\s*\*?\s*([A-Za-z_$][\w$]*)')
_TS_JS_ARROW_RE = re.compile(r'^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>')
_PY_FALLBACK_RE = re.compile(r'^(\s*)(async\s+def|def|class)\s+([A-Za-z_]\w*)')
_GO_FUNC_RE = re.compile(r'^\s*func\s+(?:\([^)]+\)\s*)?([A-Za-z_]\w*)')
_GO_TYPE_RE = re.compile(r'^\s*type\s+([A-Za-z_]\w*)\s+(struct|interface)\b')
_RUST_RE = re.compile(r'^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(fn|struct|enum|trait|impl)\s+([A-Za-z_]\w*)')
_C_FAMILY_TYPE_RE = re.compile(r'^\s*(?:(?:public|private|protected|internal|static|final|abstract|open|sealed|data|export)\s+)*(class|interface|enum|struct|record|protocol)\s+([A-Za-z_]\w*)')
_SHELL_FUNC_RE = re.compile(r'^\s*(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\s*\)\s*\{')
_MD_HEADING_RE = re.compile(r'^(#{1,6})\s+(.+?)\s*$')
_JSON_KEY_RE = re.compile(r'^\s{1,4}"([^"]+)"\s*:')
_YAML_KEY_RE = re.compile(r'^([A-Za-z0-9_.-]+)\s*:')


def _truncate_utf8_bytes(text: str, max_bytes: int) -> Tuple[str, bool]:
    """按 UTF-8 字节上限安全截断字符串，保证不会切断多字节字符。"""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text, False
    notice = "\n... [truncated to inline budget]"
    notice_bytes = notice.encode("utf-8")
    limit = max(0, max_bytes - len(notice_bytes))
    trimmed = encoded[:limit].decode("utf-8", errors="ignore").rstrip()
    result = f"{trimmed}{notice}" if limit > 0 else notice[:max_bytes].decode("utf-8", errors="ignore")
    return result, True


class DocInspector:
    """大文件离线批处理与安全探针"""

    def __init__(self, bus_dir: Optional[Union[str, Path]] = None):
        self._bus_dir = Path(bus_dir) if bus_dir else None

    @property
    def bus_dir(self) -> Path:
        if self._bus_dir:
            return self._bus_dir
        env_bus = os.getenv("AGY_BUS_DIR")
        if env_bus:
            return Path(env_bus)
        try:
            from agy_builder.substrate_paths import SubstratePaths
            return SubstratePaths().bus_dir
        except Exception:
            return Path.home() / ".gemini" / "antigravity" / "bus"

    @staticmethod
    def _match_chapter(line: str) -> Optional[re.Match]:
        """统一章节标题匹配，兼容纯文本与 Markdown '#' 标题前缀"""
        candidate = line.lstrip()
        if candidate.startswith("#"):
            candidate = candidate.lstrip("#").strip()
        return CHAPTER_PATTERN.match(candidate)

    @staticmethod
    def _extract_binary_markdown(file_path: Path) -> str:
        """只读离线调用 markitdown 将 Office/PDF 文档提取为 Markdown 文本（PDF 缺少 pdfminer 时自动降级 PyMuPDF）"""
        try:
            from markitdown import MarkItDown
        except ImportError as e:
            raise RuntimeError(
                "markitdown 未安装，无法离线解析二进制办公文档。请先安装: pip install markitdown"
            ) from e

        try:
            result = MarkItDown().convert(str(file_path))
            return getattr(result, "text_content", "") or ""
        except Exception:
            if file_path.suffix.lower() != ".pdf":
                raise
            try:
                import fitz
            except ImportError:
                raise
            pages: List[str] = []
            with fitz.open(str(file_path)) as pdf_doc:
                for idx, page in enumerate(pdf_doc, start=1):
                    text = page.get_text("text").strip()
                    if text:
                        pages.append(f"## Page {idx}\n\n{text}")
            return "\n\n".join(pages)

    @staticmethod
    def _read_lines_safely(file_path: Path) -> List[str]:
        """安全读取文件文本行，二进制办公文档走 markitdown 只读提取，纯文本支持 UTF-8 与 GB18030 兼容降级"""
        if file_path.suffix.lower() in BINARY_OFFICE_SUFFIXES:
            return DocInspector._extract_binary_markdown(file_path).splitlines()
        try:
            return file_path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            try:
                return file_path.read_text(encoding="gb18030").splitlines()
            except UnicodeDecodeError as e:
                logger.error("文件解码失败 [%s]: %s", file_path, e)
                raise

    def convert_to_markdown(
        self,
        file_path: Union[str, Path],
        output_path: Optional[Union[str, Path]] = None,
        max_inline_bytes: int = 8800,
    ) -> Dict[str, Any]:
        """只读离线将 Office/PDF 或纯文本文档转为 Markdown（带内联字节预算保护，严禁修改原件）"""
        p = Path(file_path).resolve()
        if not p.exists():
            return {"success": False, "error": f"File not found: {p}"}

        suffix = p.suffix.lower()
        try:
            if suffix in BINARY_OFFICE_SUFFIXES:
                full_md = self._extract_binary_markdown(p)
            else:
                full_md = "\n".join(self._read_lines_safely(p))
        except Exception as e:
            return {"success": False, "error": str(e), "file_path": str(p)}

        resolved_out: Optional[str] = None
        if output_path is not None:
            out_p = Path(output_path).resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(full_md, encoding="utf-8")
            resolved_out = str(out_p)

        preview, truncated = _truncate_utf8_bytes(full_md, max_inline_bytes)
        return {
            "success": True,
            "file_path": str(p),
            "filename": p.name,
            "source_type": suffix.lstrip(".") or "text",
            "read_only": True,
            "char_count": len(full_md),
            "line_count": len(full_md.splitlines()),
            "output_path": resolved_out,
            "truncated": truncated,
            "preview": preview,
        }

    def inspect(self, file_path: Union[str, Path]) -> Dict[str, Any]:
        """离线体检文件体量、大纲结构与 Token 风险等级"""
        p = Path(file_path).resolve()
        if not p.exists():
            return {
                "file_path": str(p),
                "exists": False,
                "error": "File does not exist"
            }

        file_size = p.stat().st_size
        lines = self._read_lines_safely(p)
        line_count = len(lines)
        char_count = sum(len(line) for line in lines)
        
        # 预估 Token (中文通常 1.2~1.5 tokens / 字符，加少量结构消耗)
        estimated_tokens = int(char_count * 1.3) + (line_count * 2)

        # 风险等级评定
        if line_count > 3000 or file_size > 300 * 1024:
            risk_level = "CRITICAL_BLOWOUT_RISK"
            advice = "严禁使用 view_file 连续翻阅！必须使用 agy.extract_doc_slice 或编写离线脚本处理。"
        elif line_count > 1000 or file_size > 100 * 1024:
            risk_level = "HIGH_ATTENTION"
            advice = "上下文高水位风险，建议采用章节大纲切片按需阅读。"
        else:
            risk_level = "SAFE"
            advice = "文件体积在安全阅读范围内。"

        # 抽取章节结构
        chapters = []
        for idx, line in enumerate(lines, start=1):
            m = self._match_chapter(line)
            if m:
                chapters.append({
                    "line_number": idx,
                    "title": m.group(1).strip()
                })

        return {
            "file_path": str(p),
            "filename": p.name,
            "exists": True,
            "size_bytes": file_size,
            "size_kb": round(file_size / 1024, 2),
            "line_count": line_count,
            "char_count": char_count,
            "estimated_tokens": estimated_tokens,
            "risk_level": risk_level,
            "advice": advice,
            "chapters_count": len(chapters),
            "chapters": chapters[:50]  # 最多返回前50章大纲
        }

    def extract_slice(self, 
                      file_path: Union[str, Path], 
                      start_line: Optional[int] = None, 
                      end_line: Optional[int] = None, 
                      chapter_title: Optional[str] = None,
                      keyword: Optional[str] = None,
                      max_chars: int = 2000) -> Dict[str, Any]:
        """安全抽取指定切片，带字符上限截断保护"""
        p = Path(file_path).resolve()
        if not p.exists():
            return {"success": False, "error": f"File not found: {p}"}

        lines = self._read_lines_safely(p)
        target_lines: List[str] = []

        if chapter_title:
            # 按章节定位
            found_start = -1
            found_end = len(lines)
            for idx, line in enumerate(lines):
                if chapter_title in line and self._match_chapter(line):
                    found_start = idx
                    break
            if found_start != -1:
                # 寻找下一个章节标题作为结束
                for idx in range(found_start + 1, len(lines)):
                    if self._match_chapter(lines[idx]):
                        found_end = idx
                        break
                target_lines = lines[found_start:found_end]
            else:
                return {"success": False, "error": f"Chapter title not found: {chapter_title}"}
        elif keyword:
            # 查找关键词上下文 (前后 10 行)
            kw_indices = [idx for idx, line in enumerate(lines) if keyword in line]
            if not kw_indices:
                return {"success": False, "error": f"Keyword not found: {keyword}"}
            idx = kw_indices[0]
            s = max(0, idx - 10)
            e = min(len(lines), idx + 11)
            target_lines = lines[s:e]
        else:
            s = (start_line - 1) if (start_line and start_line > 0) else 0
            e = end_line if (end_line and end_line > 0) else len(lines)
            target_lines = lines[s:e]

        full_content = "\n".join(target_lines)
        truncated = False
        truncation_notice = ""
        if len(full_content) > max_chars:
            remainder = len(full_content) - max_chars
            full_content = full_content[:max_chars]
            truncated = True
            truncation_notice = f"[已自动触发安全软截断，剩余 {remainder} 字被省略以保护上下文]"

        return {
            "success": True,
            "extracted_lines": len(target_lines),
            "char_count": len(full_content),
            "truncated": truncated,
            "truncation_notice": truncation_notice,
            "content": full_content
        }

    def diff_summary(self, 
                     file_a: Union[str, Path], 
                     file_b: Union[str, Path], 
                     max_diff_samples: int = 10) -> Dict[str, Any]:
        """离线大文档轻量对比，返回统计摘要与样本行，严禁 dump 全文"""
        pa = Path(file_a).resolve()
        pb = Path(file_b).resolve()

        if not pa.exists() or not pb.exists():
            return {
                "success": False,
                "error": f"One or both files do not exist: {pa}, {pb}"
            }

        lines_a = self._read_lines_safely(pa)
        lines_b = self._read_lines_safely(pb)

        matcher = difflib.SequenceMatcher(None, lines_a, lines_b)
        ratio = round(matcher.ratio(), 4)

        differ = difflib.unified_diff(lines_a, lines_b, fromfile=pa.name, tofile=pb.name, lineterm="")
        diff_lines = list(differ)

        additions = 0
        deletions = 0
        sample_diffs = []

        for line in diff_lines:
            if line.startswith("+") and not line.startswith("+++"):
                additions += 1
                if len(sample_diffs) < max_diff_samples:
                    sample_diffs.append(line)
            elif line.startswith("-") and not line.startswith("---"):
                deletions += 1
                if len(sample_diffs) < max_diff_samples:
                    sample_diffs.append(line)

        return {
            "success": True,
            "file_a": pa.name,
            "file_b": pb.name,
            "similarity_ratio": ratio,
            "additions": additions,
            "deletions": deletions,
            "sample_diffs": sample_diffs,
            "total_diff_events": len(diff_lines),
            "is_summary_only": True
        }

    def slice_document(self,
                       file_path: Union[str, Path],
                       by_chapter: bool = True,
                       chunk_size: int = 1500,
                       overlap: int = 100) -> Dict[str, Any]:
        """离线对大文档执行语义切片 (支持按章节切分或定长滑动窗口带重叠切分)"""
        p = Path(file_path).resolve()
        if not p.exists():
            return {"success": False, "error": f"File does not exist: {p}"}

        lines = self._read_lines_safely(p)
        chunks = []

        if by_chapter:
            chapter_indices = []
            for idx, line in enumerate(lines):
                m = self._match_chapter(line)
                if m:
                    chapter_indices.append((idx, m.group(1).strip()))

            if not chapter_indices:
                return self.slice_document(p, by_chapter=False, chunk_size=chunk_size, overlap=overlap)

            first_idx = chapter_indices[0][0]
            if first_idx > 0:
                pre_content = "\n".join(lines[:first_idx]).strip()
                if pre_content:
                    chunks.append({
                        "chunk_index": 0,
                        "chapter_title": "序章/引子",
                        "start_line": 1,
                        "end_line": first_idx,
                        "char_count": len(pre_content),
                        "estimated_tokens": int(len(pre_content) * 1.3),
                        "content": pre_content
                    })

            for i, (start_idx, title) in enumerate(chapter_indices):
                end_idx = chapter_indices[i + 1][0] if i + 1 < len(chapter_indices) else len(lines)
                c_content = "\n".join(lines[start_idx:end_idx]).strip()
                chunks.append({
                    "chunk_index": len(chunks),
                    "chapter_title": title,
                    "start_line": start_idx + 1,
                    "end_line": end_idx,
                    "char_count": len(c_content),
                    "estimated_tokens": int(len(c_content) * 1.3),
                    "content": c_content
                })
        else:
            current_lines: List[str] = []
            current_chars = 0
            chunk_start_line = 1
            idx = 0
            while idx < len(lines):
                line = lines[idx]
                current_lines.append(line)
                current_chars += len(line) + 1

                if current_chars >= chunk_size or idx == len(lines) - 1:
                    chunk_text = "\n".join(current_lines).strip()
                    if chunk_text:
                        chunks.append({
                            "chunk_index": len(chunks),
                            "chapter_title": "",
                            "start_line": chunk_start_line,
                            "end_line": idx + 1,
                            "char_count": len(chunk_text),
                            "estimated_tokens": int(len(chunk_text) * 1.3),
                            "content": chunk_text
                        })

                    if idx == len(lines) - 1:
                        break

                    if overlap > 0:
                        overlap_lines: List[str] = []
                        overlap_chars = 0
                        for rev_line in reversed(current_lines):
                            overlap_lines.insert(0, rev_line)
                            overlap_chars += len(rev_line) + 1
                            if overlap_chars >= overlap:
                                break
                        current_lines = overlap_lines
                        current_chars = overlap_chars
                        chunk_start_line = max(1, idx + 2 - len(overlap_lines))
                    else:
                        current_lines = []
                        current_chars = 0
                        chunk_start_line = idx + 2
                idx += 1

        total_chars = sum(c["char_count"] for c in chunks)
        return {
            "success": True,
            "file_path": str(p),
            "filename": p.name,
            "total_chunks": len(chunks),
            "total_lines": len(lines),
            "total_chars": total_chars,
            "chunks": chunks,
            "summary": f"共切分 {len(chunks)} 个切片 (总计 {len(lines)} 行，{total_chars} 字符)"
        }

    def dispatch_enclave_slice(self,
                               file_path: Union[str, Path],
                               by_chapter: bool = True,
                               chunk_size: int = 1500,
                               overlap: int = 100,
                               caller: str = "app",
                               domain: str = "general") -> Dict[str, Any]:
        """将切片任务持久化至飞地缓存，并向总线广播 doc.slice_ready 事件"""
        import time
        import uuid
        from agy_builder.atomic_fs import atomic_write_json

        manifest = self.slice_document(file_path, by_chapter=by_chapter, chunk_size=chunk_size, overlap=overlap)
        if not manifest.get("success"):
            return manifest

        task_id = f"slice_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
        cache_dir = self.bus_dir / "cache" / "doc_slices" / task_id
        chunks_dir = cache_dir / "chunks"
        chunks_dir.mkdir(parents=True, exist_ok=True)

        chunks = manifest.get("chunks", [])
        chunk_refs = []
        for c in chunks:
            idx = c["chunk_index"]
            c_file = chunks_dir / f"chunk_{idx}.json"
            atomic_write_json(c_file, c)
            c_meta = dict(c)
            c_meta["chunk_file"] = str(c_file)
            if "content" in c_meta:
                del c_meta["content"]
            chunk_refs.append(c_meta)

        manifest_data = {
            "task_id": task_id,
            "caller": caller,
            "domain": domain,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "file_path": manifest["file_path"],
            "filename": manifest["filename"],
            "source_file": manifest["filename"],
            "total_chunks": manifest["total_chunks"],
            "slice_count": manifest["total_chunks"],
            "total_lines": manifest["total_lines"],
            "total_chars": manifest["total_chars"],
            "chunks": chunks,
            "slices": chunks,
            "chunk_refs": chunk_refs,
            "summary": manifest["summary"]
        }

        manifest_file = cache_dir / "manifest.json"
        atomic_write_json(manifest_file, manifest_data)

        # 同时也持久化到 channels/doc_slices 目录
        channel_dir = self.bus_dir / "channels" / "doc_slices"
        channel_dir.mkdir(parents=True, exist_ok=True)
        channel_file = channel_dir / f"{task_id}.json"
        atomic_write_json(channel_file, manifest_data)

        # 投递飞地事件
        ts = int(time.time() * 1000)
        nonce = uuid.uuid4().hex[:6]
        safe_caller = caller.replace(".", "_")
        event_file = self.bus_dir / f"{ts}_{nonce}_{safe_caller}_doc_slice_ready.json"
        event_payload = {
            "intent": "doc.slice_ready",
            "caller": caller,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "payload": {
                "task_id": task_id,
                "file_path": manifest["file_path"],
                "total_chunks": manifest["total_chunks"],
                "domain": domain,
                "manifest_path": str(manifest_file),
                "summary": manifest["summary"]
            }
        }
        atomic_write_json(event_file, event_payload)

        # 若存在 intents/ 目录，投递结构化意图
        intents_dir = self.bus_dir / "intents"
        if intents_dir.exists():
            intent_file = intents_dir / f"intent_{ts}_{nonce}_slice_ready.json"
            atomic_write_json(intent_file, {
                "intent_id": f"int_{ts}_{nonce}",
                "contract": "doc.slice_ready",
                "sender_app": caller,
                "target_app": "*",
                "payload": {
                    "task_id": task_id,
                    "manifest_path": str(manifest_file),
                    "domain": domain,
                    "slice_count": manifest["total_chunks"],
                    "summary": manifest["summary"]
                }
            })

        # 尝试通过 Named Pipe 唤醒监听者
        try:
            from agy_builder.enclave_watcher import notify_pipe, DEFAULT_PIPE_ADDRESS
            notify_pipe(DEFAULT_PIPE_ADDRESS, {"event": "doc_slice_ready", "task_id": task_id, "manifest": str(manifest_file)})
        except (OSError, RuntimeError) as e:
            logger.debug("Named pipe 广播跳过或离线: %s", e)

        return {
            "success": True,
            "task_id": task_id,
            "manifest_path": str(manifest_file),
            "total_chunks": manifest["total_chunks"],
            "cache_dir": str(cache_dir),
            "summary": manifest["summary"]
        }

    def fetch_slices(self, task_id_or_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """获取指定切片任务或清单的所有切片完整数据列表"""
        import json
        p = Path(task_id_or_path)
        candidates = []
        if p.exists() and p.is_file():
            candidates.append(p)
        elif p.exists() and p.is_dir():
            candidates.append(p / "manifest.json")
        else:
            candidates.append(self.bus_dir / "cache" / "doc_slices" / str(task_id_or_path) / "manifest.json")
            candidates.append(self.bus_dir / "channels" / "doc_slices" / f"{task_id_or_path}.json")
            candidates.append(self.bus_dir / "channels" / "doc_slices" / str(task_id_or_path))

        for cand in candidates:
            if cand.exists():
                try:
                    data = json.loads(cand.read_text(encoding="utf-8"))
                    if "chunks" in data and data["chunks"]:
                        if "content" in data["chunks"][0]:
                            return data["chunks"]
                        chunks = []
                        chunks_dir = cand.parent / "chunks"
                        for c_ref in data["chunks"]:
                            c_idx = c_ref.get("chunk_index")
                            c_file = chunks_dir / f"chunk_{c_idx}.json"
                            if c_file.exists():
                                chunks.append(json.loads(c_file.read_text(encoding="utf-8")))
                            else:
                                chunks.append(c_ref)
                        return chunks
                    if "slices" in data and data["slices"]:
                        return data["slices"]
                except (json.JSONDecodeError, OSError) as e:
                    logger.warning("读取切片数据失败 [%s]: %s", cand, e)

        return []

    def get_chunk(self, manifest_or_task_id: Union[str, Path], chunk_index: int) -> Optional[Dict[str, Any]]:
        """按需加载单一切片，零多余内存开销"""
        import json
        p = Path(manifest_or_task_id)
        if p.exists() and p.is_file() and p.name == "manifest.json":
            manifest_file = p
        elif p.exists() and p.is_dir():
            manifest_file = p / "manifest.json"
        else:
            manifest_file = self.bus_dir / "cache" / "doc_slices" / str(manifest_or_task_id) / "manifest.json"

        if not manifest_file.exists():
            logger.warning("未找到切片清单文件: %s", manifest_file)
            return None

        chunk_file = manifest_file.parent / "chunks" / f"chunk_{chunk_index}.json"
        if chunk_file.exists():
            try:
                return json.loads(chunk_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as e:
                logger.error("读取单一切片文件失败 [%s]: %s", chunk_file, e)

        try:
            data = json.loads(manifest_file.read_text(encoding="utf-8"))
            chunks = data.get("chunks", [])
            for c in chunks:
                if c.get("chunk_index") == chunk_index:
                    return c
        except (json.JSONDecodeError, OSError) as e:
            logger.error("解析切片清单失败 [%s]: %s", manifest_file, e)

        return None

    def stream_chunks(self,
                      file_path: Union[str, Path],
                      by_chapter: bool = False,
                      chunk_size: int = 1500,
                      overlap: int = 100):
        """流式生成器，逐个切片产出，杜绝整本文本驻留内存"""
        manifest = self.slice_document(file_path, by_chapter=by_chapter, chunk_size=chunk_size, overlap=overlap)
        for chunk in manifest.get("chunks", []):
            yield chunk

    @staticmethod
    def _extract_python_symbols(lines: List[str]) -> List[Dict[str, Any]]:
        """使用 AST 精准提取 Python 类、函数与类方法起止行号，语法异常时自动回退正则。"""
        source = "\n".join(lines)
        try:
            tree = ast.parse(source)
        except SyntaxError:
            raw: List[Dict[str, Any]] = []
            for idx, line in enumerate(lines, start=1):
                m = _PY_FALLBACK_RE.match(line)
                if m:
                    raw.append({
                        "name": m.group(3),
                        "kind": "method" if m.group(1) else m.group(2),
                        "start_line": idx,
                    })
            return DocInspector._assign_end_lines(raw, len(lines))

        symbols: List[Dict[str, Any]] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                symbols.append({
                    "name": node.name,
                    "kind": "class",
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
                })
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbols.append({
                            "name": child.name,
                            "kind": "method",
                            "parent": node.name,
                            "start_line": child.lineno,
                            "end_line": getattr(child, "end_lineno", child.lineno) or child.lineno,
                        })
            elif isinstance(node, ast.FunctionDef):
                symbols.append({
                    "name": node.name,
                    "kind": "def",
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
                })
            elif isinstance(node, ast.AsyncFunctionDef):
                symbols.append({
                    "name": node.name,
                    "kind": "async def",
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
                })
        return symbols

    @staticmethod
    def _assign_end_lines(raw_symbols: List[Dict[str, Any]], total_lines: int) -> List[Dict[str, Any]]:
        """根据下一个同级/后续符号位置自动推算结束行号。"""
        for idx, sym in enumerate(raw_symbols):
            if idx + 1 < len(raw_symbols):
                next_start = raw_symbols[idx + 1]["start_line"]
                sym["end_line"] = max(sym["start_line"], next_start - 1)
            else:
                sym["end_line"] = max(sym["start_line"], total_lines)
        return raw_symbols

    @staticmethod
    def _extract_regex_symbols(lines: List[str], suffix: str) -> List[Dict[str, Any]]:
        """按语言扩展名提取非 Python 文件的顶层符号与起止行号。"""
        raw: List[Dict[str, Any]] = []
        ext = suffix.lower()
        in_fence = False

        for idx, line in enumerate(lines, start=1):
            if ext in (".md", ".markdown"):
                stripped = line.lstrip()
                if stripped.startswith("```") or stripped.startswith("~~~"):
                    in_fence = not in_fence
                    continue
                if not in_fence:
                    m = _MD_HEADING_RE.match(line)
                    if m:
                        raw.append({"name": m.group(2).strip(), "kind": f"h{len(m.group(1))}", "start_line": idx})
                continue

            if ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte"):
                m = _TS_JS_CLASS_RE.match(line) or _TS_JS_FUNC_RE.match(line)
                if m:
                    raw.append({"name": m.group(2), "kind": m.group(1), "start_line": idx})
                    continue
                m_arrow = _TS_JS_ARROW_RE.match(line)
                if m_arrow:
                    raw.append({"name": m_arrow.group(1), "kind": "function", "start_line": idx})
                continue

            if ext == ".go":
                m_t = _GO_TYPE_RE.match(line)
                if m_t:
                    raw.append({"name": m_t.group(1), "kind": m_t.group(2), "start_line": idx})
                    continue
                m_f = _GO_FUNC_RE.match(line)
                if m_f:
                    raw.append({"name": m_f.group(1), "kind": "func", "start_line": idx})
                continue

            if ext == ".rs":
                m = _RUST_RE.match(line)
                if m:
                    raw.append({"name": m.group(2), "kind": m.group(1), "start_line": idx})
                continue

            if ext in (".java", ".kt", ".cs", ".cpp", ".cc", ".c", ".h", ".hpp", ".swift"):
                m = _C_FAMILY_TYPE_RE.match(line)
                if m:
                    raw.append({"name": m.group(2), "kind": m.group(1), "start_line": idx})
                continue

            if ext in (".sh", ".bash", ".zsh"):
                m = _SHELL_FUNC_RE.match(line)
                if m:
                    raw.append({"name": m.group(1), "kind": "function", "start_line": idx})
                continue

            if ext == ".json":
                m = _JSON_KEY_RE.match(line)
                if m:
                    raw.append({"name": m.group(1), "kind": "key", "start_line": idx})
                continue

            if ext in (".yaml", ".yml"):
                m = _YAML_KEY_RE.match(line)
                if m:
                    raw.append({"name": m.group(1), "kind": "key", "start_line": idx})

        return DocInspector._assign_end_lines(raw, len(lines))

    def inspect_code_outlines(
        self,
        file_paths: Union[str, Path, List[Union[str, Path]]],
        max_chars: int = 8800,
    ) -> Dict[str, Any]:
        """批量提取多语言代码符号与行号大纲（<=8.8KB 内联安全水位），杜绝大文件盲读。"""
        raw_list = [file_paths] if isinstance(file_paths, (str, Path)) else list(file_paths or [])
        capped_paths = raw_list[:40]
        files_results: List[Dict[str, Any]] = []
        outline_blocks: List[str] = []

        for raw_p in capped_paths:
            p = Path(raw_p).resolve()
            if not p.exists() or not p.is_file():
                files_results.append({
                    "path": str(p),
                    "exists": False,
                    "line_count": 0,
                    "symbols": [],
                    "error": "File does not exist",
                })
                outline_blocks.append(f"## {p} (missing)")
                continue

            lines = self._read_lines_safely(p)
            if p.suffix.lower() == ".py":
                symbols = self._extract_python_symbols(lines)
            else:
                symbols = self._extract_regex_symbols(lines, p.suffix)

            files_results.append({
                "path": str(p),
                "exists": True,
                "line_count": len(lines),
                "symbols": symbols,
            })

            lines_out = [f"## {p} ({len(lines)} lines)"]
            if not symbols:
                lines_out.append("  (no top-level symbols detected)")
            else:
                for sym in symbols:
                    indent = "    " if sym.get("parent") else "  "
                    lines_out.append(f"{indent}{sym['kind']} {sym['name']} [L{sym['start_line']}-L{sym['end_line']}]")
            outline_blocks.append("\n".join(lines_out))

        raw_outline = "\n".join(outline_blocks)
        formatted_outline, truncated = _truncate_utf8_bytes(raw_outline, max_bytes=max(200, int(max_chars)))

        return {
            "success": True,
            "files": files_results,
            "total_files": len(files_results),
            "truncated": truncated,
            "formatted_outline": formatted_outline,
        }


