"""学习数据分析路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..database import get_pilot_course_id
from ..deps import get_current_user
from ..services import analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/dashboard")
def dashboard(course_id: int | None = None, days: int = 14, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    uid = user["id"]
    return {
        "overview": analytics.overview(uid, course_id),
        "study_trend": analytics.study_time_trend(uid, course_id, days=days),
        "knowledge_mastery": analytics.knowledge_mastery(uid, course_id),
        "mistake_distribution": analytics.mistake_type_distribution(uid, course_id),
    }
