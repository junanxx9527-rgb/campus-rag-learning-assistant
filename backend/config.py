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
# 数据目录可经 CAMPUS_DATA_DIR 覆盖（便于测试隔离与自定义部署路径）
DATA_DIR = Path(os.environ.get("CAMPUS_DATA_DIR", str(BASE_DIR / "data")))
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


def _get_bool(name: str, default: bool = False) -> bool:
    v = _get(name).lower()
    if not v:
        return default
    return v in ("1", "true", "yes", "on")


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

    # 安全 / 限额
    SESSION_TTL_HOURS = _get_int("SESSION_TTL_HOURS", 168)      # 会话有效期（默认 7 天）
    MAX_UPLOAD_MB = _get_int("MAX_UPLOAD_MB", 20)               # 单文件上传上限（MB）
    PBKDF2_ITERATIONS = _get_int("PBKDF2_ITERATIONS", 600_000)  # 口令哈希迭代数（OWASP 推荐 ≥600k）

    # 学习时长统计：单次心跳计入的分钟上限，防止挂机刷时长
    STUDY_HEARTBEAT_MAX_MIN = _get_int("STUDY_HEARTBEAT_MAX_MIN", 2)

    # 在线大模型调用：超时与重试
    LLM_TIMEOUT_S = _get_int("LLM_TIMEOUT_S", 60)
    LLM_MAX_RETRIES = _get_int("LLM_MAX_RETRIES", 2)

    # 输入长度上限（字符）：防止超大文本撑爆 token / 拖慢在线大模型
    MAX_QUESTION_CHARS = _get_int("MAX_QUESTION_CHARS", 2000)   # 单次提问
    MAX_MISTAKE_CHARS = _get_int("MAX_MISTAKE_CHARS", 4000)     # 错题题干
    MAX_ANSWER_CHARS = _get_int("MAX_ANSWER_CHARS", 2000)       # 我的答案 / 正确答案

    # 昂贵接口（问答 / 错题诊断）按用户限流：window_s 秒内最多 limit 次
    LLM_RATE_LIMIT = _get_int("LLM_RATE_LIMIT", 20)
    LLM_RATE_WINDOW_S = _get_int("LLM_RATE_WINDOW_S", 60)

    # 反向代理：仅当部署在可信反代（nginx 等）之后才开启，否则 X-Forwarded-For 可被伪造绕过限流。
    # 开启后，按 XFF 链中「距离本服务 TRUSTED_PROXY_HOPS 跳」的地址作为真实客户端 IP（防伪造）。
    TRUST_PROXY = _get_bool("TRUST_PROXY", False)
    TRUSTED_PROXY_HOPS = max(1, _get_int("TRUSTED_PROXY_HOPS", 1))

    @property
    def cors_origins(self) -> list[str]:
        """允许的跨域来源。默认仅本机同源；可用 CORS_ORIGINS 配置（逗号分隔，或 * 放开）。"""
        raw = _get("CORS_ORIGINS")
        if raw:
            return ["*"] if raw.strip() == "*" else [o.strip() for o in raw.split(",") if o.strip()]
        return [
            f"http://{self.HOST}:{self.PORT}",
            f"http://127.0.0.1:{self.PORT}",
            f"http://localhost:{self.PORT}",
        ]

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
