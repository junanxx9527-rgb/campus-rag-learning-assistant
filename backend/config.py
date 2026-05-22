"""集中式配置。

从项目根目录的 .env 文件（若存在）加载配置；任何配置项均可缺省。
设计原则：无需任何外部 Key 也能完整运行（离线模式）。
"""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent      # 项目根目录
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
VECTOR_DIR = DATA_DIR / "vectors"
SAMPLE_DIR = DATA_DIR / "sample"
FRONTEND_DIR = BASE_DIR / "frontend"
DB_PATH = DATA_DIR / "app.db"

for _d in (DATA_DIR, UPLOAD_DIR, VECTOR_DIR, SAMPLE_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _load_dotenv(path: Path) -> None:
    """极简 .env 加载器（避免强依赖 python-dotenv）。"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        # 不覆盖已存在的真实环境变量
        os.environ.setdefault(key, val)


_load_dotenv(BASE_DIR / ".env")


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _get_int(name: str, default: int) -> int:
    try:
        return int(_get(name) or default)
    except ValueError:
        return default


class Settings:
    # 大语言模型（OpenAI 兼容）
    LLM_BASE_URL = _get("LLM_BASE_URL")
    LLM_API_KEY = _get("LLM_API_KEY")
    LLM_MODEL = _get("LLM_MODEL", "deepseek-chat")

    # Embedding（OpenAI 兼容，可选）
    EMBED_BASE_URL = _get("EMBED_BASE_URL")
    EMBED_API_KEY = _get("EMBED_API_KEY")
    EMBED_MODEL = _get("EMBED_MODEL")
    EMBED_DIM = _get_int("EMBED_DIM", 768)

    # 检索参数
    RAG_TOP_K = _get_int("RAG_TOP_K", 4)
    RAG_CHUNK_SIZE = _get_int("RAG_CHUNK_SIZE", 420)
    RAG_CHUNK_OVERLAP = _get_int("RAG_CHUNK_OVERLAP", 80)

    # 服务
    HOST = _get("HOST", "127.0.0.1")
    PORT = _get_int("PORT", 8000)
    SECRET_KEY = _get("SECRET_KEY", "campus-rag-dev-secret")

    @property
    def llm_online(self) -> bool:
        """是否配置了可用的在线大模型。"""
        return bool(self.LLM_BASE_URL and self.LLM_API_KEY)

    @property
    def embed_online(self) -> bool:
        """是否配置了可用的在线 Embedding 服务。"""
        return bool(self.EMBED_BASE_URL and self.EMBED_API_KEY and self.EMBED_MODEL)

    def mode_summary(self) -> dict:
        return {
            "llm": "online" if self.llm_online else "offline",
            "llm_model": self.LLM_MODEL if self.llm_online else "内置抽取式生成",
            "embedding": "online" if self.embed_online else "offline",
            "embed_model": self.EMBED_MODEL if self.embed_online else f"本地哈希 Embedding (dim={self.EMBED_DIM})",
            "vector_store": "numpy 余弦相似度",
        }


settings = Settings()
