"""极简进程内限流（固定窗口计数）。

用于登录/注册等敏感接口的防爆破。无外部依赖，适配原型单进程部署；
若将来多进程/多实例部署，应替换为 Redis 等共享存储实现。
"""
from __future__ import annotations

import threading
import time

from fastapi import HTTPException, Request, status

from .config import settings

_lock = threading.Lock()
_buckets: dict[str, tuple[int, float]] = {}     # key -> (count, window_start)


def client_ip(request: Request) -> str:
    """识别真实客户端 IP，用于按来源限流。

    默认（TRUST_PROXY=False）只用 TCP 对端地址，X-Forwarded-For 一概不信——
    否则任何人都能伪造该头来绕过限流。仅当确实部署在可信反代之后才开启。

    开启后，取 XFF 链中「距离本服务 TRUSTED_PROXY_HOPS 跳」的地址：可信反代会把它
    实际看到的来源追加到链尾，因此从右往左数第 hops 个才是不可伪造的真实客户端，
    链尾左侧的条目均由客户端自填、不可信。
    """
    peer = request.client.host if request.client else "-"
    if not settings.TRUST_PROXY:
        return peer
    xff = request.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    hops = settings.TRUSTED_PROXY_HOPS
    if len(parts) >= hops:
        return parts[-hops]
    # 链比预期短（可能绕过了反代直连）：退回对端地址，不信任残缺的伪造链
    return peer


def enforce_rate_limit(key: str, limit: int, window_s: int) -> None:
    """同一 key 在 window_s 秒内最多 limit 次，超出抛 429。"""
    now = time.monotonic()
    with _lock:
        count, start = _buckets.get(key, (0, now))
        if now - start >= window_s:
            count, start = 0, now            # 窗口过期，重置
        count += 1
        _buckets[key] = (count, start)
        # 顺带清理过期桶，避免无界增长
        if len(_buckets) > 4096:
            for k in [k for k, (_, s) in _buckets.items() if now - s >= window_s]:
                _buckets.pop(k, None)
    if count > limit:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "操作过于频繁，请稍后再试。",
        )
