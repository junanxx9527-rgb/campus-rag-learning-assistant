"""错题薄弱点诊断。

三步处理：
  1. 错误类型分类：规则/关键词（可选大模型增强）→ 概念混淆型 / 计算失误型 / 逻辑断链型。
  2. 知识点映射：错题文本与课程知识点做语义相似度 + 关键词匹配，定位对应知识点。
  3. 薄弱点诊断：统计各知识点错误频次生成报告，并从知识库检索复习片段（与问答同源溯源）。
"""
from __future__ import annotations

import json
from typing import Optional

import numpy as np

from ..database import get_conn, now
from ..rag import llm, retriever
from ..rag.embeddings import get_embedder
from . import qa

ERROR_TYPES = {
    "概念混淆型": "概念 区别 混淆 定义 是什么 含义 误以为 不理解 特性 可变 不可变 引用 拷贝 区分 理解错 用法 作用".split(),
    "计算失误型": "计算 算错 结果 数值 求值 运算 取余 取整 进位 精度 小数 表达式 优先级 输出值 得数 算出".split(),
    "逻辑断链型": "逻辑 流程 顺序 步骤 死循环 条件 缩进 边界 漏掉 没有考虑 思路 分支 循环 越界 判断 终止 初始化".split(),
}


# --------------------------------------------------------------------------- 错误类型
def classify_error_type(text: str) -> tuple[str, str]:
    scores: dict[str, int] = {}
    hits: dict[str, list[str]] = {}
    for etype, kws in ERROR_TYPES.items():
        matched = [kw for kw in kws if kw in text]
        scores[etype] = len(matched)
        hits[etype] = matched
    best = max(scores, key=lambda k: scores[k])
    if scores[best] == 0:
        return "概念混淆型", "未匹配到明显的错误线索词，默认归类为概念混淆型，建议人工复核。"
    reason = f"命中「{best}」线索词：{ '、'.join(hits[best][:6]) }。"
    return best, reason


# --------------------------------------------------------------------------- 知识点映射
def _load_knowledge_points(course_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, keywords, description FROM knowledge_points WHERE course_id=?",
            (course_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def map_knowledge_point(course_id: int, text: str) -> tuple[Optional[int], str, float]:
    kps = _load_knowledge_points(course_id)
    if not kps:
        return None, "", 0.0

    emb = get_embedder()
    kp_texts = [f"{k['name']} {k['keywords']} {k['description']}" for k in kps]
    kp_vecs = emb.embed_documents(kp_texts)
    q_vec = emb.embed_query(text)
    sims = kp_vecs @ q_vec                       # 已归一化 → 余弦相似度

    # 关键词命中加权
    boosts = np.zeros(len(kps), dtype=np.float32)
    for i, k in enumerate(kps):
        kws = k["keywords"].split()
        boosts[i] = sum(1 for kw in kws if kw and kw in text) * 0.05

    final = sims + boosts
    best = int(np.argmax(final))
    return kps[best]["id"], kps[best]["name"], float(final[best])


# --------------------------------------------------------------------------- 录入 + 诊断
def add_mistake(user_id: int, course_id: int, content: str, my_answer: str = "", correct_answer: str = "") -> dict:
    combined = " ".join(filter(None, [content, my_answer, correct_answer]))
    error_type, reason = classify_error_type(combined)
    kp_id, kp_name, kp_score = map_knowledge_point(course_id, combined)

    # 复习片段：与问答模块共用知识库与溯源逻辑
    query = f"{kp_name} {content}".strip()
    chunk_scores = retriever.retrieve(query, course_id=course_id)
    contexts = qa._hydrate(chunk_scores)
    review = qa._to_citations(contexts)

    diagnosis = {
        "error_type": error_type,
        "error_type_reason": reason,
        "knowledge_point": kp_name,
        "knowledge_point_id": kp_id,
        "kp_score": round(kp_score, 4),
        "review_snippets": review,
    }

    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO mistakes(user_id, course_id, content, my_answer, correct_answer, error_type,"
            " knowledge_point_id, kp_name, diagnosis_json, created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (user_id, course_id, content, my_answer, correct_answer, error_type, kp_id, kp_name,
             json.dumps(diagnosis, ensure_ascii=False), now()),
        )
        mistake_id = int(cur.lastrowid)
        # 仅记录活动事件（minutes=0）；真实学习时长由前端心跳上报
        conn.execute(
            "INSERT INTO study_logs(user_id, course_id, activity, minutes, created_at) VALUES(?,?,?,?,?)",
            (user_id, course_id, "mistake", 0.0, now()),
        )

    return {
        "id": mistake_id,
        "content": content,
        "error_type": error_type,
        "error_type_reason": reason,
        "knowledge_point": kp_name,
        "knowledge_point_id": kp_id,
        "review_snippets": review,
        "created_at": now(),
    }


def list_mistakes(user_id: int, course_id: int, status: Optional[str] = None, limit: int = 50) -> list[dict]:
    sql = (
        "SELECT id, content, my_answer, correct_answer, error_type, kp_name, diagnosis_json,"
        " review_status, reviewed_at, created_at"
        " FROM mistakes WHERE user_id=? AND course_id=?"
    )
    params: list = [user_id, course_id]
    if status in ("pending", "mastered"):
        sql += " AND review_status=?"
        params.append(status)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        diag = json.loads(d.pop("diagnosis_json") or "{}")
        d["review_snippets"] = diag.get("review_snippets", [])
        d["error_type_reason"] = diag.get("error_type_reason", "")
        d["knowledge_point"] = d.pop("kp_name")
        out.append(d)
    return out


def set_review_status(user_id: int, mistake_id: int, status: str) -> bool:
    """标记错题复习状态：mastered（已掌握）/ pending（待复习）。

    仅本人可改（带 user_id 校验）。标记已掌握后，该错题不再计入掌握度扣分与薄弱点排名，
    从而把「诊断 → 复习 → 掌握」闭环合上。
    """
    if status not in ("pending", "mastered"):
        raise ValueError("status 取值需为 pending 或 mastered")
    reviewed_at = now() if status == "mastered" else None
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE mistakes SET review_status=?, reviewed_at=? WHERE id=? AND user_id=?",
            (status, reviewed_at, mistake_id, user_id),
        )
        if cur.rowcount == 0:
            return False
        # 记一次复习活动事件（minutes=0，真实时长仍由心跳统计）
        row = conn.execute("SELECT course_id FROM mistakes WHERE id=?", (mistake_id,)).fetchone()
        if row:
            conn.execute(
                "INSERT INTO study_logs(user_id, course_id, activity, minutes, created_at) VALUES(?,?,?,?,?)",
                (user_id, row["course_id"], "review", 0.0, now()),
            )
    return True


def weak_point_report(user_id: int, course_id: int) -> dict:
    """薄弱点诊断报告：按知识点统计「待复习」错误频次，并给出复习建议片段。

    已标记「已掌握」的错题视为已攻克，不再计入薄弱点排名（但仍计入 mastered_count 体现进度）。
    """
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT kp_name, knowledge_point_id, error_type, COUNT(*) cnt"
            " FROM mistakes WHERE user_id=? AND course_id=? AND review_status='pending'"
            " GROUP BY kp_name, error_type ORDER BY cnt DESC",
            (user_id, course_id),
        ).fetchall()
        mastered_count = conn.execute(
            "SELECT COUNT(*) c FROM mistakes WHERE user_id=? AND course_id=? AND review_status='mastered'",
            (user_id, course_id),
        ).fetchone()["c"]

    by_kp: dict[str, dict] = {}
    for r in rows:
        name = r["kp_name"] or "未分类"
        entry = by_kp.setdefault(name, {"knowledge_point": name, "kp_id": r["knowledge_point_id"], "total": 0, "by_type": {}})
        entry["total"] += r["cnt"]
        entry["by_type"][r["error_type"]] = entry["by_type"].get(r["error_type"], 0) + r["cnt"]

    ranked = sorted(by_kp.values(), key=lambda x: -x["total"])

    # 为最薄弱的前 3 个知识点附复习片段
    for item in ranked[:3]:
        chunk_scores = retriever.retrieve(item["knowledge_point"], course_id=course_id, top_k=2)
        item["review_snippets"] = qa._to_citations(qa._hydrate(chunk_scores))

    total_pending = sum(i["total"] for i in ranked)
    return {
        "total_mistakes": total_pending,          # 待复习（仍是薄弱点）的错题数
        "mastered_count": mastered_count,         # 已掌握的错题数（复习进度）
        "weak_points": ranked,
        "summary": _summary_text(ranked, total_pending, mastered_count),
    }


def generate_practice(user_id: int, course_id: int, knowledge_point: Optional[str] = None) -> dict:
    """针对薄弱点出一道巩固练习题。

    未指定知识点时，自动取当前最薄弱（待复习错误最多）的知识点；无薄弱点则提示无需练习。
    与问答同源：检索课程知识库片段作为命题/复习依据，并附引用溯源。
    """
    kp = (knowledge_point or "").strip()
    if not kp:
        rep = weak_point_report(user_id, course_id)
        if not rep["weak_points"]:
            return {"available": False, "message": "暂无待复习的薄弱点，继续保持！"}
        kp = rep["weak_points"][0]["knowledge_point"]

    chunk_scores = retriever.retrieve(kp, course_id=course_id, top_k=3)
    contexts = qa._hydrate(chunk_scores)
    practice, mode = llm.generate_practice(kp, contexts)
    citations = qa._to_citations(contexts)

    with get_conn() as conn:                       # 记一次练习活动事件（真实时长由心跳统计）
        conn.execute(
            "INSERT INTO study_logs(user_id, course_id, activity, minutes, created_at) VALUES(?,?,?,?,?)",
            (user_id, course_id, "practice", 0.0, now()),
        )

    return {
        "available": True,
        "knowledge_point": kp,
        "mode": mode,
        "citations": citations,
        **practice,
    }


def _summary_text(ranked: list[dict], total: int, mastered: int = 0) -> str:
    if total == 0:
        if mastered:
            return f"太棒了！已掌握 {mastered} 道错题，当前没有待复习的薄弱点，继续保持。"
        return "暂无错题记录，录入错题后即可生成薄弱点诊断报告。"
    top = ranked[0]
    names = "、".join(i["knowledge_point"] for i in ranked[:3])
    tail = f"已掌握 {mastered} 道。" if mastered else ""
    return (
        f"待复习 {total} 道错题，集中在「{names}」等知识点。"
        f"其中「{top['knowledge_point']}」错误最多（{top['total']} 次），建议优先复习。{tail}"
    )
