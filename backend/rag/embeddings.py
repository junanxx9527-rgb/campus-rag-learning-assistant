"""可插拔 Embedding 向量化模块。

两种后端，自动选择：
  1. 在线模式：配置了 EMBED_BASE_URL/KEY/MODEL 时，调用 OpenAI 兼容
     /embeddings 接口（通义千问 DashScope、本地服务等）。
  2. 离线模式（默认）：内置「特征哈希 Embedding」。对中文按字 + 字二元组、
     对英文按词切分，用带符号特征哈希映射到固定维度并做 sublinear-tf 加权，
     最后 L2 归一化。完全本地、确定性、无需任何下载或 Key，足以支撑原型
     的语义相似度检索演示。

对外接口统一：embed_documents / embed_query / dim。
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import List

import numpy as np

from ..config import settings

# 中文（含常用扩展）字符范围
_CJK = re.compile(r"[一-鿿㐀-䶿]")
# 英文/数字词
_WORD = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*|\d+(?:\.\d+)?")


def _stable_hash(token: str) -> int:
    """跨进程稳定的哈希（Python 内置 hash 带随机种子，不可用于持久化向量）。"""
    h = hashlib.md5(token.encode("utf-8")).digest()
    return int.from_bytes(h[:8], "little", signed=False)


# 极常见单字停用表：作为单字特征噪声大，仅保留其参与的二元组
_STOP_CHARS = set("的了是在和与也都把被让对于其之及以为这那个们不有就要会着过吗呢啊吧或而且但")

# 特征类型权重：二元组与英文词更具区分度，单字权重低
_TYPE_WEIGHT = {"w": 1.0, "b": 1.0, "c": 0.35}


def _tokenize(text: str) -> List[str]:
    """混合中英文分词，产出用于特征哈希的 token 列表（带类型前缀）。"""
    text = text.lower()
    tokens: List[str] = []

    # 英文词 / 数字
    for m in _WORD.finditer(text):
        tokens.append("w:" + m.group(0))

    # 连续中文片段 -> 单字（去停用） + 相邻二元组
    for run in re.findall(r"[一-鿿㐀-䶿]+", text):
        chars = list(run)
        for c in chars:
            if c not in _STOP_CHARS:
                tokens.append("c:" + c)
        for i in range(len(chars) - 1):
            tokens.append("b:" + chars[i] + chars[i + 1])

    return tokens


class _LocalHashEmbedder:
    """离线特征哈希 Embedding。"""

    def __init__(self, dim: int):
        self.dim = max(64, int(dim))

    def _embed_one(self, text: str) -> np.ndarray:
        """正向特征哈希 + sublinear-tf 的 bag-of-ngrams 余弦向量。

        采用正向（非符号）哈希以避免相反符号相互抵消，更贴近词袋余弦相似度；
        按特征类型加权，使二元组/英文词主导、单字噪声被抑制。
        """
        vec = np.zeros(self.dim, dtype=np.float32)
        if not text:
            return vec
        # 先按 token 统计词频，做 sublinear-tf，再按类型权重累加到桶
        freq: dict[str, int] = {}
        for tok in _tokenize(text):
            freq[tok] = freq.get(tok, 0) + 1
        for tok, cnt in freq.items():
            weight = _TYPE_WEIGHT.get(tok[0], 1.0) * (1.0 + math.log(cnt))
            idx = _stable_hash(tok) % self.dim
            vec[idx] += weight
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack([self._embed_one(t) for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed_one(text)


class _ApiEmbedder:
    """OpenAI 兼容 /embeddings 接口。"""

    def __init__(self, base_url: str, api_key: str, model: str):
        import httpx  # 延迟导入：仅在线模式需要

        self._httpx = httpx
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._dim: int | None = None

    def _call(self, inputs: List[str]) -> np.ndarray:
        resp = self._httpx.post(
            f"{self.base_url}/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": inputs},
            timeout=60.0,
        )
        resp.raise_for_status()
        data = resp.json()["data"]
        arr = np.array([d["embedding"] for d in data], dtype=np.float32)
        # L2 归一化以便用点积做余弦相似度
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return arr / norms

    @property
    def dim(self) -> int:
        if self._dim is None:
            self._dim = int(self._call(["维度探测"]).shape[1])
        return self._dim

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        out: List[np.ndarray] = []
        for i in range(0, len(texts), 16):          # 分批，避免单次请求过大
            out.append(self._call(texts[i : i + 16]))
        return np.vstack(out)

    def embed_query(self, text: str) -> np.ndarray:
        return self._call([text])[0]


_embedder = None


def get_embedder():
    """返回全局单例 Embedder（按配置选择在线/离线）。"""
    global _embedder
    if _embedder is not None:
        return _embedder
    if settings.embed_online:
        try:
            _embedder = _ApiEmbedder(
                settings.EMBED_BASE_URL, settings.EMBED_API_KEY, settings.EMBED_MODEL
            )
            _ = _embedder.dim                        # 触发一次校验
            return _embedder
        except Exception as exc:  # 在线失败则自动降级，保证可用
            print(f"[embeddings] 在线 Embedding 不可用，降级为本地模式：{exc}")
    _embedder = _LocalHashEmbedder(settings.EMBED_DIM)
    return _embedder
