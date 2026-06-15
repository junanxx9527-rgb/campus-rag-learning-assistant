"""FastAPI 应用入口。

挂载 REST API（/api/*）与前端静态资源（前后端分离）。
启动时初始化数据库与默认数据。
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders

from .config import FRONTEND_DIR, settings
from .database import init_db
from .rag.vectorstore import get_store
from .routers import analytics, auth, documents, mistakes, qa


class SecurityHeadersMiddleware:
    """纯 ASGI 中间件：仅追加安全响应头，不触碰请求体。

    刻意不用 BaseHTTPMiddleware（@app.middleware("http")）—— 它会包装 receive
    通道，在当前 Starlette 版本下会破坏带 body 的请求解析。
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "SAMEORIGIN")
                headers.setdefault("Referrer-Policy", "same-origin")
            await send(message)

        await self.app(scope, receive, send_wrapper)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    mode = settings.mode_summary()
    print("=" * 60)
    print(" 校园智能学习辅助平台 已启动")
    print(f"  大模型生成 : {mode['llm']}  ({mode['llm_model']})")
    print(f"  Embedding  : {mode['embedding']}  ({mode['embed_model']})")
    print(f"  向量库     : {mode['vector_store']}")
    print(f"  访问地址   : http://{settings.HOST}:{settings.PORT}")
    print("=" * 60)
    yield


app = FastAPI(title="校园智能学习辅助平台", version="1.0", description="基于大模型与RAG技术", lifespan=lifespan)

app.add_middleware(SecurityHeadersMiddleware)

# 前后端分离：跨域来源收敛为白名单（默认本机同源，可经 CORS_ORIGINS 配置）
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/system")
def system():
    return {
        "mode": settings.mode_summary(),
        "vector_store": get_store().stats(),
        "max_upload_mb": settings.MAX_UPLOAD_MB,
    }


@app.get("/api/health")
def health():
    return {"status": "ok"}


# 路由
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(qa.router)
app.include_router(mistakes.router)
app.include_router(analytics.router)

# 前端静态资源（放在最后，避免拦截 /api）
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
