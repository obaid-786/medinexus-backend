"""Persistent (Redis) handoff alert store with in-memory fallback."""
import json
import logging
from collections import deque
from typing import List

from ..config import settings

logger = logging.getLogger("medicare.handoff")


class HandoffStore:
    KEY = "medicare:handoffs"

    def __init__(self) -> None:
        self._redis = None
        self._memory: deque = deque(maxlen=100)
        try:
            import redis

            client = redis.Redis.from_url(
                settings.REDIS_URL, decode_responses=True, socket_connect_timeout=1
            )
            client.ping()
            self._redis = client
            logger.info("Handoff store using Redis.")
        except Exception as exc:  # pragma: no cover - infra fallback
            logger.warning("Redis unavailable (%s). Using in-memory handoff store.", exc)

    def add(self, payload: dict) -> None:
        if self._redis is not None:
            try:
                self._redis.lpush(self.KEY, json.dumps(payload))
                self._redis.ltrim(self.KEY, 0, 99)
                return
            except Exception as exc:  # pragma: no cover
                logger.warning("Redis push failed (%s), using memory.", exc)
        self._memory.appendleft(payload)

    def recent(self, limit: int = 25) -> List[dict]:
        if self._redis is not None:
            try:
                return [json.loads(x) for x in self._redis.lrange(self.KEY, 0, limit - 1)]
            except Exception:  # pragma: no cover
                pass
        return list(self._memory)[:limit]


handoff_store = HandoffStore()