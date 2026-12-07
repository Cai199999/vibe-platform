"""A2A 越权事件的跨副本归档。

进程内 ``A2AFeedbackLog._violations`` 只能看到本副本；多副本部署时
违规列表会各看各的。这里用 Redis List（默认可用时）做租户级归档：

- 写入：``LPUSH`` + ``LTRIM`` 保留最近 N 条 + 7 天 TTL；
- 读取：按租户取最新 N 条，与本副本内存结果去重合并。

Redis 不可用时完全回退到进程内列表，不阻断门禁。
"""

from __future__ import annotations

import json
import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

ARCHIVE_MAX = 200
ARCHIVE_TTL_SECONDS = 7 * 86400


class A2AViolationArchive:
    def __init__(
        self,
        *,
        enabled: bool = True,
        prefix: str = "vibe:a2a:violations",
        client: Any | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._client = client
        self._prefix = str(prefix or "vibe:a2a:violations").rstrip(":")
        if client is None and enabled:
            self._client = self._connect()

    def _connect(self) -> Any | None:
        try:
            import redis

            from ai_core.config import get_settings

            settings = get_settings()
            client = redis.Redis(
                host=settings.redis_host,
                port=settings.redis_port,
                password=settings.redis_password or None,
                db=settings.redis_db,
                socket_connect_timeout=1,
                socket_timeout=1,
                decode_responses=True,
            )
            client.ping()
            return client
        except Exception:  # noqa: BLE001 - 归档不可用不影响门禁
            logger.info("A2A violation archive unavailable, using process memory")
            return None

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def _key(self, tenant: str) -> str:
        return f"{self._prefix}:{str(tenant or 'default')}"

    def push(self, tenant: str, violation: dict[str, Any]) -> bool:
        if self._client is None:
            return False
        key = self._key(tenant)
        try:
            with self._lock:
                pipe = self._client.pipeline()
                pipe.lpush(key, json.dumps(violation, ensure_ascii=False))
                pipe.ltrim(key, 0, ARCHIVE_MAX - 1)
                pipe.expire(key, ARCHIVE_TTL_SECONDS)
                pipe.execute()
            return True
        except Exception:  # noqa: BLE001
            logger.warning("A2A violation archive push failed", exc_info=True)
            return False

    def list(self, tenant: str, limit: int = 50) -> list[dict[str, Any]]:
        if self._client is None:
            return []
        try:
            with self._lock:
                raw = self._client.lrange(self._key(tenant), 0, max(0, int(limit) - 1))
        except Exception:  # noqa: BLE001
            logger.warning("A2A violation archive read failed", exc_info=True)
            return []
        items: list[dict[str, Any]] = []
        for line in raw or []:
            try:
                payload = json.loads(line)
            except (TypeError, ValueError):
                continue
            if isinstance(payload, dict):
                items.append(payload)
        return items


__all__ = [
    "A2AViolationArchive",
    "ARCHIVE_MAX",
    "ARCHIVE_TTL_SECONDS",
]
