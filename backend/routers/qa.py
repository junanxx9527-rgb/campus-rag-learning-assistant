"""智能问答路由（RAG + 引用溯源）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..database import get_pilot_course_id
from ..deps import get_current_user
from ..models import AskRequest, AskResponse
from ..services import qa

router = APIRouter(prefix="/api/qa", tags=["qa"])


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, user: dict = Depends(get_current_user)):
    if not req.question.strip():
        raise HTTPException(400, "问题不能为空")
    course_id = req.course_id or get_pilot_course_id()
    return qa.ask(user["id"], course_id, req.question.strip(), top_k=req.top_k)


@router.get("/history")
def history(course_id: int | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    return qa.history(user["id"], course_id)
