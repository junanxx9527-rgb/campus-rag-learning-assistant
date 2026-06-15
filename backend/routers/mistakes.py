"""错题薄弱点诊断路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..config import settings
from ..database import get_pilot_course_id
from ..deps import get_current_user
from ..models import MistakeRequest, MistakeStatusRequest, PracticeRequest
from ..ratelimit import enforce_rate_limit
from ..services import mistakes

router = APIRouter(prefix="/api/mistakes", tags=["mistakes"])


@router.post("")
def add(req: MistakeRequest, user: dict = Depends(get_current_user)):
    content = req.content.strip()        # 各字段长度上限由 MistakeRequest(max_length) 在模型层校验
    if not content:
        raise HTTPException(400, "错题内容不能为空")
    enforce_rate_limit(f"mistake:{user['id']}", limit=settings.LLM_RATE_LIMIT, window_s=settings.LLM_RATE_WINDOW_S)
    course_id = req.course_id or get_pilot_course_id()
    return mistakes.add_mistake(user["id"], course_id, content, req.my_answer or "", req.correct_answer or "")


@router.get("")
def list_(course_id: int | None = None, status: str | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    return mistakes.list_mistakes(user["id"], course_id, status=status)


@router.patch("/{mistake_id}/status")
def update_status(mistake_id: int, req: MistakeStatusRequest, user: dict = Depends(get_current_user)):
    try:
        ok = mistakes.set_review_status(user["id"], mistake_id, req.status)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not ok:
        raise HTTPException(404, "错题不存在或无权操作")
    return {"ok": True, "status": req.status}


@router.get("/report")
def report(course_id: int | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    return mistakes.weak_point_report(user["id"], course_id)


@router.post("/practice")
def practice(req: PracticeRequest, user: dict = Depends(get_current_user)):
    # 出题可能触发在线大模型，按用户限流防滥用 / 控成本
    enforce_rate_limit(f"practice:{user['id']}", limit=settings.LLM_RATE_LIMIT, window_s=settings.LLM_RATE_WINDOW_S)
    course_id = req.course_id or get_pilot_course_id()
    return mistakes.generate_practice(user["id"], course_id, req.knowledge_point)
