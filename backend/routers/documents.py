"""课程资料管理路由：课程、文档上传/列表/删除、知识点。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..database import get_conn, get_pilot_course_id
from ..deps import get_current_user
from ..services import ingest

router = APIRouter(prefix="/api", tags=["documents"])

ALLOWED = {".pdf", ".txt", ".md", ".markdown", ".pptx", ".docx"}


@router.get("/courses")
def list_courses(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute("SELECT id, name, description FROM courses ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@router.get("/knowledge-points")
def knowledge_points(course_id: int | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, description FROM knowledge_points WHERE course_id=? ORDER BY id",
            (course_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/documents")
def documents(course_id: int | None = None, user: dict = Depends(get_current_user)):
    course_id = course_id or get_pilot_course_id()
    return ingest.list_documents(course_id)


@router.post("/documents/upload")
async def upload(
    file: UploadFile = File(...),
    course_id: int = Form(default=0),
    user: dict = Depends(get_current_user),
):
    name = file.filename or "未命名"
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED:
        raise HTTPException(400, f"不支持的文件类型：{ext or '未知'}。支持 {', '.join(sorted(ALLOWED))}")
    data = await file.read()
    if not data:
        raise HTTPException(400, "文件内容为空")
    cid = course_id or get_pilot_course_id()
    try:
        result = ingest.save_upload(cid, name, data, uploaded_by=user["id"])
    except RuntimeError as exc:                # 缺少可选解析依赖等
        raise HTTPException(400, str(exc))
    return result


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, user: dict = Depends(get_current_user)):
    if not ingest.delete_document(doc_id):
        raise HTTPException(404, "文档不存在")
    return {"ok": True}
