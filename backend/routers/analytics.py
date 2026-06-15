"""学习数据分析路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..database import get_pilot_course_id
from ..deps import get_current_user
from ..services import analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


class HeartbeatRequest(BaseModel):
    seconds: float
    course_id: int | None = None


@router.get("/dashboard")
def dashboard(course_id: int | None = None, days: int = 14, user: dict = Depends(get_current_user)):
    if not 1 <= days <= 90:
        raise HTTPException(400, "days 取值需在 1–90 之间")
    course_id = course_id or get_pilot_course_id()
    uid = user["id"]
    return {
        "overview": analytics.overview(uid, course_id),
        "study_trend": analytics.study_time_trend(uid, course_id, days=days),
        "knowledge_mastery": analytics.knowledge_mastery(uid, course_id),
        "mistake_distribution": analytics.mistake_type_distribution(uid, course_id),
    }


@router.post("/heartbeat")
def heartbeat(req: HeartbeatRequest, user: dict = Depends(get_current_user)):
    """前端在页面活跃时按间隔上报，累积真实学习时长。"""
    if req.seconds < 0 or req.seconds > 3600:
        raise HTTPException(400, "seconds 取值非法")
    course_id = req.course_id or get_pilot_course_id()
    return analytics.record_heartbeat(user["id"], course_id, req.seconds)
