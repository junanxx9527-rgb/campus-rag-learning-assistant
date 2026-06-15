"""学习数据分析：学习时长趋势、知识点掌握度、错题类型分布、学习时长心跳。"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from ..config import settings
from ..database import get_conn, now


def record_heartbeat(user_id: int, course_id: int, seconds: float) -> dict:
    """记录一次真实学习时长心跳。

    单次计入分钟数封顶（STUDY_HEARTBEAT_MAX_MIN），防止挂机/伪造刷时长：
    前端按固定间隔在页面可见且有交互时上报，异常大的值一律截断。
    """
    cap_min = max(0.5, float(settings.STUDY_HEARTBEAT_MAX_MIN))
    minutes = max(0.0, min(seconds / 60.0, cap_min))
    if minutes <= 0:
        return {"recorded_minutes": 0.0}
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO study_logs(user_id, course_id, activity, minutes, created_at) VALUES(?,?,?,?,?)",
            (user_id, course_id, "study", round(minutes, 3), now()),
        )
    return {"recorded_minutes": round(minutes, 3)}


def study_time_trend(user_id: int, course_id: int, days: int = 14) -> list[dict]:
    today = date.today()
    start = today - timedelta(days=days - 1)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT substr(created_at,1,10) d, SUM(minutes) m FROM study_logs"
            " WHERE user_id=? AND course_id=? AND substr(created_at,1,10) >= ?"
            " GROUP BY d",
            (user_id, course_id, start.isoformat()),
        ).fetchall()
    by_day = {r["d"]: round(float(r["m"] or 0), 1) for r in rows}
    out = []
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        out.append({"date": d[5:], "minutes": by_day.get(d, 0.0)})
    return out


def knowledge_mastery(user_id: int, course_id: int) -> list[dict]:
    with get_conn() as conn:
        kps = conn.execute(
            "SELECT id, name FROM knowledge_points WHERE course_id=? ORDER BY id", (course_id,)
        ).fetchall()
        # 仅「待复习」错题计入扣分；已掌握的错题视为已攻克，不再拉低掌握度
        err_rows = conn.execute(
            "SELECT kp_name, COUNT(*) c FROM mistakes"
            " WHERE user_id=? AND course_id=? AND review_status='pending' GROUP BY kp_name",
            (user_id, course_id),
        ).fetchall()
        ask_rows = conn.execute(
            "SELECT COUNT(*) c FROM qa_history WHERE user_id=? AND course_id=?",
            (user_id, course_id),
        ).fetchone()
        # 是否有学习活动（含已掌握错题）：用于决定掌握度基线，避免已复习完的学生被当作未学习
        any_mistakes = conn.execute(
            "SELECT COUNT(*) c FROM mistakes WHERE user_id=? AND course_id=?",
            (user_id, course_id),
        ).fetchone()["c"]
    errors = {r["kp_name"]: r["c"] for r in err_rows}
    has_activity = (ask_rows["c"] or 0) > 0 or any_mistakes > 0
    out = []
    for k in kps:
        e = errors.get(k["name"], 0)
        # 掌握度：无错题默认较高基线；每个错题扣 15 分，下限 10
        base = 85 if has_activity else 60
        mastery = max(10, base - e * 15) if e else base
        out.append({"knowledge_point": k["name"], "mastery": int(mastery), "errors": e})
    return out


def mistake_type_distribution(user_id: int, course_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT error_type, COUNT(*) c FROM mistakes WHERE user_id=? AND course_id=?"
            " GROUP BY error_type ORDER BY c DESC",
            (user_id, course_id),
        ).fetchall()
    return [{"error_type": r["error_type"] or "未分类", "count": r["c"]} for r in rows]


def overview(user_id: int, course_id: int) -> dict:
    with get_conn() as conn:
        docs = conn.execute("SELECT COUNT(*) c FROM documents WHERE course_id=?", (course_id,)).fetchone()["c"]
        chunks = conn.execute("SELECT COUNT(*) c FROM chunks WHERE course_id=?", (course_id,)).fetchone()["c"]
        asks = conn.execute(
            "SELECT COUNT(*) c FROM qa_history WHERE user_id=? AND course_id=?", (user_id, course_id)
        ).fetchone()["c"]
        mistakes = conn.execute(
            "SELECT COUNT(*) c FROM mistakes WHERE user_id=? AND course_id=?", (user_id, course_id)
        ).fetchone()["c"]
        minutes = conn.execute(
            "SELECT COALESCE(SUM(minutes),0) m FROM study_logs WHERE user_id=? AND course_id=?",
            (user_id, course_id),
        ).fetchone()["m"]
    return {
        "documents": docs,
        "chunks": chunks,
        "questions": asks,
        "mistakes": mistakes,
        "study_minutes": round(float(minutes or 0), 1),
    }
