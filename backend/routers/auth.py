"""鉴权路由：登录、注册、获取当前用户、登出。"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, status

from ..database import get_conn, hash_password, now, verify_password
from ..deps import get_current_user
from ..models import LoginRequest, LoginResponse, RegisterRequest, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (req.username,)).fetchone()
        if not row or not verify_password(req.password, row["password_hash"], row["salt"]):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions(token, user_id, created_at) VALUES(?,?,?)",
            (token, row["id"], now()),
        )
        user = UserOut(id=row["id"], username=row["username"], role=row["role"], display_name=row["display_name"])
    return LoginResponse(token=token, user=user)


@router.post("/register", response_model=LoginResponse)
def register(req: RegisterRequest):
    if len(req.username) < 3 or len(req.password) < 6:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "用户名至少3位，密码至少6位")
    role = req.role if req.role in ("student", "teacher") else "student"
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM users WHERE username=?", (req.username,)).fetchone():
            raise HTTPException(status.HTTP_409_CONFLICT, "用户名已存在")
        h, s = hash_password(req.password)
        cur = conn.execute(
            "INSERT INTO users(username, password_hash, salt, role, display_name, created_at) VALUES(?,?,?,?,?,?)",
            (req.username, h, s, role, req.display_name or req.username, now()),
        )
        uid = cur.lastrowid
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions(token, user_id, created_at) VALUES(?,?,?)", (token, uid, now()))
        user = UserOut(id=uid, username=req.username, role=role, display_name=req.display_name or req.username)
    return LoginResponse(token=token, user=user)


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)):
    return UserOut(**user)


@router.post("/logout")
def logout(authorization: str = "", user: dict = Depends(get_current_user)):
    # 删除该用户全部会话（简单稳妥）
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
    return {"ok": True}
