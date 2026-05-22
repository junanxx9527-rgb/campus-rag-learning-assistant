"""文档解析与分块。

支持：PDF（PyMuPDF）、TXT/Markdown，及可选的 PPTX/DOCX。
解析时识别章节标题（Markdown #、"第X章/节"、"1.2 标题" 等），
使每个文本块携带「来源章节」元数据，为引用溯源提供章节级定位。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List

from ..config import settings

# 章节标题启发式
_HEADING_PATTERNS = [
    re.compile(r"^#{1,6}\s+(.*)$"),                                  # Markdown 标题
    re.compile(r"^(第[一二三四五六七八九十百零0-9]+[章节讲篇].*)$"),     # 第3章 / 第二节
    re.compile(r"^(\d+(?:\.\d+){0,3}\s+\S.*)$"),                     # 1 / 1.2 / 3.2.1 标题
    re.compile(r"^([（(]?[一二三四五六七八九十]+[）)、.]\s*\S.*)$"),     # （一）/ 二、
]


@dataclass
class Chunk:
    text: str
    section: str       # 所属章节标题
    order: int         # 在文档内的顺序


def _is_heading(line: str) -> str | None:
    s = line.strip()
    if not s or len(s) > 40:
        return None
    for pat in _HEADING_PATTERNS:
        m = pat.match(s)
        if m:
            return re.sub(r"^#{1,6}\s+", "", s).strip()
    return None


# --------------------------------------------------------------------------- 解析
def parse_file(path: Path) -> str:
    """把文件解析为纯文本（保留换行，供章节识别）。"""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(path)
    if suffix in (".pptx", ".ppt"):
        return _parse_pptx(path)
    if suffix in (".docx", ".doc"):
        return _parse_docx(path)
    # 纯文本 / markdown / 其它
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="gbk", errors="ignore")


def _parse_pdf(path: Path) -> str:
    import fitz  # PyMuPDF

    parts: List[str] = []
    with fitz.open(path) as doc:
        for page in doc:
            parts.append(page.get_text("text"))
    return "\n".join(parts)


def _parse_pptx(path: Path) -> str:
    try:
        from pptx import Presentation
    except ImportError:
        raise RuntimeError("解析 PPT 需要安装 python-pptx：pip install python-pptx")
    prs = Presentation(str(path))
    parts: List[str] = []
    for i, slide in enumerate(prs.slides, 1):
        parts.append(f"第{i}页")
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
    return "\n".join(parts)


def _parse_docx(path: Path) -> str:
    try:
        import docx
    except ImportError:
        raise RuntimeError("解析 Word 需要安装 python-docx：pip install python-docx")
    d = docx.Document(str(path))
    return "\n".join(p.text for p in d.paragraphs)


# --------------------------------------------------------------------------- 分块
def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, default_section: str = "正文") -> List[Chunk]:
    """按章节切段，再按目标长度（含重叠）切块。"""
    text = _normalize(text)
    if not text:
        return []

    size = settings.RAG_CHUNK_SIZE
    overlap = settings.RAG_CHUNK_OVERLAP

    # 1) 先按章节标题切成 (section, body) 段
    segments: List[tuple[str, str]] = []
    current_section = default_section
    buffer: List[str] = []
    for line in text.split("\n"):
        heading = _is_heading(line)
        if heading is not None:
            if buffer:
                segments.append((current_section, "\n".join(buffer).strip()))
                buffer = []
            current_section = heading
        else:
            buffer.append(line)
    if buffer:
        segments.append((current_section, "\n".join(buffer).strip()))

    # 2) 段内按长度+重叠切块
    chunks: List[Chunk] = []
    order = 0
    for section, body in segments:
        body = body.strip()
        if not body:
            continue
        # 以段落/句子边界为单位累积
        units = re.split(r"(?<=[。！？；\n])", body)
        units = [u.strip() for u in units if u.strip()]
        cur = ""
        for u in units:
            if len(cur) + len(u) <= size or not cur:
                cur += u
            else:
                chunks.append(Chunk(text=cur.strip(), section=section, order=order))
                order += 1
                tail = cur[-overlap:] if overlap and len(cur) > overlap else ""
                cur = tail + u
        if cur.strip():
            chunks.append(Chunk(text=cur.strip(), section=section, order=order))
            order += 1

    return chunks
