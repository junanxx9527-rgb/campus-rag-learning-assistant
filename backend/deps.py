"""FastAPI 依赖：基于 Bearer Token 的会话鉴权。"""
from __future__ import annotations

from fastapi import Depends, Header, HTTPException, status

from .database import get_conn, now


def get_current_user(authorization: str = Header(default="")) -> dict:
    token = ""
    if authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录或缺少令牌")
    with get_conn() as conn:
        # 仅接受未过期会话；legacy 无 expires_at 的旧令牌一律视为失效，需重新登录
        row = conn.execute(
            "SELECT u.id, u.username, u.role, u.display_name FROM sessions s"
            " JOIN users u ON s.user_id=u.id"
            " WHERE s.token=? AND s.expires_at IS NOT NULL AND s.expires_at >= ?",
            (token, now()),
        ).fetchone()
        if not row:
            # 清理无效/过期令牌
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    if not row:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "令牌无效或已过期")
    return dict(row)


def require_teacher(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "teacher":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要教师权限")
    return user
