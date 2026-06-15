"""鉴权路由：登录、注册、获取当前用户、登出。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from ..config import settings
from ..database import create_session, get_conn, hash_password, now, verify_password
from ..deps import get_current_user
from ..models import LoginRequest, LoginResponse, RegisterRequest, UserOut
from ..ratelimit import client_ip, enforce_rate_limit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    # 防爆破：同一来源短时间内限制登录尝试次数
    enforce_rate_limit(f"login:{client_ip(request)}", limit=8, window_s=60)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (req.username,)).fetchone()
        iters = row["pw_iterations"] if row else settings.PBKDF2_ITERATIONS
        if not row or not verify_password(req.password, row["password_hash"], row["salt"], iters):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
        # 透明升级：旧迭代数的口令在成功登录时按当前强度重新哈希
        if iters < settings.PBKDF2_ITERATIONS:
            h, s, it = hash_password(req.password)
            conn.execute("UPDATE users SET password_hash=?, salt=?, pw_iterations=? WHERE id=?",
                         (h, s, it, row["id"]))
        token = create_session(conn, row["id"])
        user = UserOut(id=row["id"], username=row["username"], role=row["role"], display_name=row["display_name"])
    return LoginResponse(token=token, user=user)


@router.post("/register", response_model=LoginResponse)
def register(req: RegisterRequest, request: Request):
    enforce_rate_limit(f"register:{client_ip(request)}", limit=5, window_s=60)
    username = req.username.strip()
    if len(username) < 3 or len(req.password) < 6:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "用户名至少3位，密码至少6位")
    # 防提权：自助注册一律为学生，教师账号只能由管理员/种子创建
    role = "student"
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise HTTPException(status.HTTP_409_CONFLICT, "用户名已存在")
        h, s, it = hash_password(req.password)
        display = (req.display_name or "").strip() or username
        cur = conn.execute(
            "INSERT INTO users(username, password_hash, salt, pw_iterations, role, display_name, created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (username, h, s, it, role, display, now()),
        )
        uid = cur.lastrowid
        token = create_session(conn, uid)
        user = UserOut(id=uid, username=username, role=role, display_name=display)
    return LoginResponse(token=token, user=user)


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)):
    return UserOut(**user)


@router.post("/logout")
def logout(authorization: str = Header(default=""), user: dict = Depends(get_current_user)):
    # 仅注销当前会话（不影响该用户其它设备的登录）
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token=? AND user_id=?", (token, user["id"]))
    return {"ok": True}
