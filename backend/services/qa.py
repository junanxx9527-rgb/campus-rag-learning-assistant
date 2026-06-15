"""RAG 智能问答 + 引用溯源。

流程：语义检索 Top-K → 回查片段原文与元数据 → 大模型/抽取式生成答案 →
返回答案的同时附带「参考来源」（来源文档、章节、原文摘录），实现可追溯。
"""
from __future__ import annotations

import json
from typing import Optional

from ..database import get_conn, now
from ..rag import llm, retriever


def _hydrate(chunk_scores: list[tuple[int, float]]) -> list[dict]:
    """根据 chunk_id 回查原文与来源元数据。"""
    if not chunk_scores:
        return []
    ids = [cid for cid, _ in chunk_scores]
    score_map = {cid: sc for cid, sc in chunk_scores}
    placeholders = ",".join("?" * len(ids))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT c.id chunk_id, c.text, c.section, c.document_id, d.filename"
            f" FROM chunks c JOIN documents d ON c.document_id=d.id"
            f" WHERE c.id IN ({placeholders})",
            ids,
        ).fetchall()
    by_id = {r["chunk_id"]: r for r in rows}
    contexts: list[dict] = []
    for cid, _ in chunk_scores:
        r = by_id.get(cid)
        if not r:
            continue
        contexts.append(
            {
                "chunk_id": cid,
                "text": r["text"],
                "section": r["section"] or "正文",
                "source": r["filename"],
                "document_id": r["document_id"],
                "score": round(float(score_map[cid]), 4),
            }
        )
    return contexts


def _to_citations(contexts: list[dict]) -> list[dict]:
    cites = []
    for i, c in enumerate(contexts, 1):
        excerpt = c["text"].strip()
        if len(excerpt) > 220:
            excerpt = excerpt[:220] + "…"
        cites.append(
            {
                "index": i,
                "source": c["source"],
                "section": c["section"],
                "excerpt": excerpt,
                "score": c["score"],
                "document_id": c["document_id"],
                "chunk_id": c["chunk_id"],
            }
        )
    return cites


def ask(user_id: int, course_id: int, question: str, top_k: Optional[int] = None) -> dict:
    chunk_scores = retriever.retrieve(question, top_k=top_k, course_id=course_id)
    contexts = _hydrate(chunk_scores)
    answer, mode = llm.generate_answer(question, contexts)
    citations = _to_citations(contexts)

    with get_conn() as conn:
        conn.execute(
            "INSERT INTO qa_history(user_id, course_id, question, answer, mode, citations_json, created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (user_id, course_id, question, answer, mode, json.dumps(citations, ensure_ascii=False), now()),
        )
        # 仅记录活动事件（minutes=0）；真实学习时长由前端心跳上报，不再硬编码估算
        conn.execute(
            "INSERT INTO study_logs(user_id, course_id, activity, minutes, created_at) VALUES(?,?,?,?,?)",
            (user_id, course_id, "ask", 0.0, now()),
        )

    return {"answer": answer, "mode": mode, "citations": citations}


def history(user_id: int, course_id: int, limit: int = 20) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, question, answer, mode, citations_json, created_at FROM qa_history"
            " WHERE user_id=? AND course_id=? ORDER BY id DESC LIMIT ?",
            (user_id, course_id, limit),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["citations"] = json.loads(d.pop("citations_json") or "[]")
        out.append(d)
    return out
