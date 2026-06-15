"""基于 numpy 的余弦相似度向量库（带磁盘持久化）。

向量已 L2 归一化，故余弦相似度 == 点积。对原型规模（数千~数万片段）
的暴力检索完全够用，且零原生依赖、可在 Python 3.14 上稳定运行。
可按 course_id 过滤，实现「不同课程资料独立检索」。
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import List, Optional

import numpy as np

from ..config import VECTOR_DIR


class VectorStore:
    def __init__(self, directory: Path = VECTOR_DIR):
        self.dir = directory
        self.dir.mkdir(parents=True, exist_ok=True)
        self._vec_path = self.dir / "vectors.npy"
        self._meta_path = self.dir / "meta.json"
        self._lock = threading.Lock()

        self.vectors: np.ndarray = np.zeros((0, 0), dtype=np.float32)
        self.chunk_ids: List[int] = []
        self.doc_ids: List[int] = []
        self.course_ids: List[int] = []
        self.signature: str = ""
        self._load()

    # ---------------------------------------------------------------- 持久化
    def _load(self) -> None:
        if self._vec_path.exists() and self._meta_path.exists():
            try:
                self.vectors = np.load(self._vec_path)
                meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
                self.chunk_ids = list(meta.get("chunk_ids", []))
                self.doc_ids = list(meta.get("doc_ids", []))
                self.course_ids = list(meta.get("course_ids", []))
                self.signature = meta.get("signature", "")
            except Exception as exc:
                print(f"[vectorstore] 加载失败，重置为空：{exc}")
                self._reset()

    def _reset(self) -> None:
        self.vectors = np.zeros((0, 0), dtype=np.float32)
        self.chunk_ids, self.doc_ids, self.course_ids = [], [], []

    def _save(self) -> None:
        # 原子写：先写临时文件再 os.replace，避免写一半崩溃损坏向量库
        tmp_vec = self.dir / "vectors.tmp.npy"          # np.save 要求 .npy 后缀，显式给全
        tmp_meta = self.dir / "meta.tmp.json"
        with open(tmp_vec, "wb") as f:
            np.save(f, self.vectors)
        tmp_meta.write_text(
            json.dumps(
                {
                    "chunk_ids": self.chunk_ids,
                    "doc_ids": self.doc_ids,
                    "course_ids": self.course_ids,
                    "signature": self.signature,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(tmp_vec, self._vec_path)
        os.replace(tmp_meta, self._meta_path)

    def ensure_signature(self, signature: str) -> None:
        """若 Embedding 后端发生变化（维度/模型不一致），清空旧向量等待重建。"""
        if self.signature and self.signature != signature:
            print(f"[vectorstore] Embedding 签名变化（{self.signature} -> {signature}），清空向量库。")
            self._reset()
        self.signature = signature

    # ---------------------------------------------------------------- 写入
    def add(self, vectors: np.ndarray, chunk_ids: List[int], doc_id: int, course_id: int) -> None:
        if vectors.shape[0] == 0:
            return
        with self._lock:
            if self.vectors.shape[0] == 0:
                self.vectors = vectors.astype(np.float32)
            else:
                if self.vectors.shape[1] != vectors.shape[1]:
                    raise ValueError("向量维度不一致，请重建知识库（删除 data/vectors 后重新入库）。")
                self.vectors = np.vstack([self.vectors, vectors.astype(np.float32)])
            self.chunk_ids.extend(chunk_ids)
            self.doc_ids.extend([doc_id] * len(chunk_ids))
            self.course_ids.extend([course_id] * len(chunk_ids))
            self._save()

    def delete_document(self, doc_id: int) -> None:
        with self._lock:
            keep = [i for i, d in enumerate(self.doc_ids) if d != doc_id]
            if len(keep) == len(self.doc_ids):
                return
            self.vectors = self.vectors[keep] if keep else np.zeros((0, self.vectors.shape[1] if self.vectors.ndim == 2 and self.vectors.shape[1] else 0), dtype=np.float32)
            self.chunk_ids = [self.chunk_ids[i] for i in keep]
            self.doc_ids = [self.doc_ids[i] for i in keep]
            self.course_ids = [self.course_ids[i] for i in keep]
            self._save()

    # ---------------------------------------------------------------- 检索
    def search(
        self, query_vec: np.ndarray, top_k: int = 4, course_id: Optional[int] = None
    ) -> List[tuple[int, float]]:
        """返回 [(chunk_id, score), ...]，按相似度降序。"""
        if self.vectors.shape[0] == 0:
            return []
        q = query_vec.astype(np.float32)
        if q.shape[0] != self.vectors.shape[1]:
            return []
        sims = self.vectors @ q                          # 余弦相似度（均已归一化）

        idx_pool = range(len(self.chunk_ids))
        if course_id is not None:
            idx_pool = [i for i in idx_pool if self.course_ids[i] == course_id]
            if not idx_pool:
                return []
            sub = np.array(idx_pool)
            sub_sims = sims[sub]
            order = np.argsort(-sub_sims)[:top_k]
            return [(self.chunk_ids[int(sub[o])], float(sub_sims[int(o)])) for o in order]

        order = np.argsort(-sims)[:top_k]
        return [(self.chunk_ids[int(o)], float(sims[int(o)])) for o in order]

    def stats(self) -> dict:
        return {
            "total_vectors": int(self.vectors.shape[0]),
            "dim": int(self.vectors.shape[1]) if self.vectors.ndim == 2 else 0,
            "documents": len(set(self.doc_ids)),
            "courses": len(set(self.course_ids)),
        }


_store: Optional[VectorStore] = None


def get_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
