"""智能问答路由（RAG + 引用溯源）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..config import settings
from ..database import get_pilot_course_id
from ..deps import get_current_user
from ..models import AskRequest, AskResponse
from ..ratelimit import enforce_rate_limit
from ..services import qa

router = APIRouter(prefix="/api/qa", tags=["qa"])


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, user: dict = Depends(get_current_user)):
    question = req.question.strip()      # 长度上限由 AskRequest(max_length) 在模型层校验
    if not question:
        raise HTTPException(400, "问题不能为空")
    # 昂贵接口按用户限流，防滥用 / 防刷在线大模型费用
    enforce_rate_limit(f"ask:{user['id']}", limit=settings.LLM_RATE_LIMIT, window_s=settings.LLM_RATE_WINDOW_S)
    course_id = req.course_id or get_pilot_course_id()
    return qa.ask(user["id"], course_id, question, top_k=req.top_k)


@router.get("/history")
def history(course_id: int | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    return qa.history(user["id"], course_id)
