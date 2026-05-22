"""检索器：串联 Embedding 与向量库。

- 入库：对文本块向量化并写入向量库（保留 chunk_id 以便回查原文与元数据）。
- 检索：对问题向量化，返回 Top-K 的 (chunk_id, 相似度)。
原文与章节等元数据由上层服务依据 chunk_id 从数据库回查（避免循环依赖）。
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from ..config import settings
from .embeddings import get_embedder
from .vectorstore import get_store


def embed_signature() -> str:
    """描述当前 Embedding 后端，用于检测后端切换后清空旧向量。"""
    emb = get_embedder()
    name = type(emb).__name__
    if name == "_ApiEmbedder":
        return f"api:{settings.EMBED_MODEL}:{emb.dim}"
    return f"local:{settings.EMBED_DIM}"


def index_chunks(texts: List[str], chunk_ids: List[int], doc_id: int, course_id: int) -> int:
    """向量化并入库，返回写入的向量数。"""
    if not texts:
        return 0
    store = get_store()
    store.ensure_signature(embed_signature())
    emb = get_embedder()
    vectors = emb.embed_documents(texts)
    store.add(vectors, chunk_ids, doc_id, course_id)
    return int(vectors.shape[0])


def retrieve(
    query: str, top_k: Optional[int] = None, course_id: Optional[int] = None
) -> List[Tuple[int, float]]:
    store = get_store()
    emb = get_embedder()
    qv = emb.embed_query(query)
    return store.search(qv, top_k or settings.RAG_TOP_K, course_id=course_id)
