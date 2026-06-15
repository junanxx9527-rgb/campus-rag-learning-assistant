"""课程资料入库：解析 → 分块 → 写库 → 向量化。"""
from __future__ import annotations

import re
import secrets
from pathlib import Path
from typing import Optional

from ..config import UPLOAD_DIR
from ..database import get_conn, now
from ..rag import chunking, retriever


def _safe_filename(name: str) -> str:
    """重新生成安全的存储文件名，防路径穿越/特殊字符/超长。"""
    base = Path(name).name                              # 去掉任何目录成分
    base = base.replace("\x00", "")
    # 仅保留常见安全字符，其余替换为下划线
    base = re.sub(r"[^A-Za-z0-9._一-鿿-]", "_", base)
    base = base.lstrip(".") or "file"                   # 防止以点开头（隐藏/遍历）
    return base[:120]


def _persist_document(course_id: int, filename: str, stored_path: str, size: int, uploaded_by: Optional[int]) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO documents(course_id, filename, stored_path, size, num_chunks, uploaded_by, created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (course_id, filename, stored_path, size, 0, uploaded_by, now()),
        )
        return int(cur.lastrowid)


def _index_chunks(doc_id: int, course_id: int, chunks: list[chunking.Chunk]) -> int:
    if not chunks:
        return 0
    chunk_ids: list[int] = []
    texts: list[str] = []
    with get_conn() as conn:
        for ch in chunks:
            cur = conn.execute(
                "INSERT INTO chunks(document_id, course_id, section, ord, text) VALUES(?,?,?,?,?)",
                (doc_id, course_id, ch.section, ch.order, ch.text),
            )
            chunk_ids.append(int(cur.lastrowid))
            texts.append(ch.text)
        conn.execute("UPDATE documents SET num_chunks=? WHERE id=?", (len(chunks), doc_id))
    # 向量化入库
    retriever.index_chunks(texts, chunk_ids, doc_id, course_id)
    return len(chunks)


def ingest_text(course_id: int, filename: str, text: str, uploaded_by: Optional[int] = None) -> dict:
    """从纯文本入库（用于示例资料种子）。"""
    doc_id = _persist_document(course_id, filename, f"(seed):{filename}", len(text.encode("utf-8")), uploaded_by)
    chunks = chunking.chunk_text(text, default_section=Path(filename).stem)
    n = _index_chunks(doc_id, course_id, chunks)
    return {"document_id": doc_id, "filename": filename, "num_chunks": n}


def ingest_file(course_id: int, src_path: Path, original_name: str, uploaded_by: Optional[int] = None) -> dict:
    """从已落盘文件入库。"""
    text = chunking.parse_file(src_path)
    doc_id = _persist_document(course_id, original_name, str(src_path), src_path.stat().st_size, uploaded_by)
    chunks = chunking.chunk_text(text, default_section=Path(original_name).stem)
    n = _index_chunks(doc_id, course_id, chunks)
    return {"document_id": doc_id, "filename": original_name, "num_chunks": n}


def save_upload(course_id: int, original_name: str, data: bytes, uploaded_by: Optional[int] = None) -> dict:
    """保存上传内容到磁盘后入库。存储文件名重新生成，并加随机串避免碰撞覆盖。"""
    safe = _safe_filename(original_name)
    dest = UPLOAD_DIR / f"c{course_id}_{now().replace(':', '')}_{secrets.token_hex(4)}_{safe}"
    dest.write_bytes(data)
    try:
        return ingest_file(course_id, dest, original_name, uploaded_by)
    except Exception:
        # 入库（解析/分块/向量化）失败时清理已落盘文件，避免磁盘孤儿
        dest.unlink(missing_ok=True)
        raise


def list_documents(course_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT d.id, d.filename, d.size, d.num_chunks, d.created_at, u.display_name uploader"
            " FROM documents d LEFT JOIN users u ON d.uploaded_by=u.id"
            " WHERE d.course_id=? ORDER BY d.id DESC",
            (course_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def delete_document(doc_id: int) -> bool:
    from ..rag.vectorstore import get_store

    with get_conn() as conn:
        row = conn.execute("SELECT id FROM documents WHERE id=?", (doc_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM chunks WHERE document_id=?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    get_store().delete_document(doc_id)
    return True
