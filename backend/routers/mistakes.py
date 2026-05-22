"""错题薄弱点诊断路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..database import get_pilot_course_id
from ..deps import get_current_user
from ..models import MistakeRequest
from ..services import mistakes

router = APIRouter(prefix="/api/mistakes", tags=["mistakes"])


@router.post("")
def add(req: MistakeRequest, user: dict = Depends(get_current_user)):
    if not req.content.strip():
        raise HTTPException(400, "错题内容不能为空")
    course_id = req.course_id or get_pilot_course_id()
    return mistakes.add_mistake(
        user["id"], course_id, req.content.strip(), req.my_answer or "", req.correct_answer or ""
    )


@router.get("")
def list_(course_id: int | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    return mistakes.list_mistakes(user["id"], course_id)


@router.get("/report")
def report(course_id: int | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    return mistakes.weak_point_report(user["id"], course_id)
