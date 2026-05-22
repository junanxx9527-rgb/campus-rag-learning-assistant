"""FastAPI 应用入口。

挂载 REST API（/api/*）与前端静态资源（前后端分离）。
启动时初始化数据库与默认数据。
"""
from __future__ import annotations

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIR, settings
from .database import init_db
from .deps import get_current_user
from .rag.vectorstore import get_store
from .routers import analytics, auth, documents, mistakes, qa

app = FastAPI(title="校园智能学习辅助平台", version="1.0", description="基于大模型与RAG技术")

# 前后端分离：允许跨域（便于前端独立部署/调试）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()
    mode = settings.mode_summary()
    print("=" * 60)
    print(" 校园智能学习辅助平台 已启动")
    print(f"  大模型生成 : {mode['llm']}  ({mode['llm_model']})")
    print(f"  Embedding  : {mode['embedding']}  ({mode['embed_model']})")
    print(f"  向量库     : {mode['vector_store']}")
    print(f"  访问地址   : http://{settings.HOST}:{settings.PORT}")
    print("=" * 60)


@app.get("/api/system")
def system():
    return {"mode": settings.mode_summary(), "vector_store": get_store().stats()}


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
