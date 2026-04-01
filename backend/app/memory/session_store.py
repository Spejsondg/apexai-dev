"""Redis session store for conversation state and agent workflow persistence.

Stores short-lived conversation state, allowing agents to pause and resume work.
"""

import json
import logging
from typing import Any

import redis.asyncio as redis

from app.config import settings

logger = logging.getLogger(__name__)


class SessionStore:
    """Redis-based session and state management.

    Handles:
    - Conversation history per session
    - Agent workflow state persistence
    - Task queue management
    """

    def __init__(self) -> None:
        self._client: redis.Redis | None = None

    async def connect(self) -> None:
        """Establish connection to Redis."""
        try:
            self._client = redis.from_url(
                settings.redis_url,
                decode_responses=True,
            )
            await self._client.ping()
            logger.info("Connected to Redis at %s", settings.redis_url)
        except Exception as e:
            logger.warning("Redis not available: %s. Using in-memory fallback.", e)
            self._client = None
            self._memory: dict[str, Any] = {}

    async def disconnect(self) -> None:
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None

    @property
    def is_connected(self) -> bool:
        """Check if Redis is available."""
        return self._client is not None

    async def save_session(self, session_id: str, data: dict[str, Any], ttl: int = 3600) -> None:
        """Save session data with TTL (default 1 hour)."""
        serialized = json.dumps(data, default=str)
        if self._client:
            await self._client.setex(f"session:{session_id}", ttl, serialized)
        else:
            self._memory[f"session:{session_id}"] = serialized

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Retrieve session data."""
        if self._client:
            data = await self._client.get(f"session:{session_id}")
        else:
            data = self._memory.get(f"session:{session_id}")

        if data:
            return json.loads(data)
        return None

    async def delete_session(self, session_id: str) -> None:
        """Delete a session."""
        if self._client:
            await self._client.delete(f"session:{session_id}")
        else:
            self._memory.pop(f"session:{session_id}", None)

    async def add_message(
        self, session_id: str, role: str, content: str, agent: str = ""
    ) -> None:
        """Add a message to conversation history."""
        message = json.dumps({"role": role, "content": content, "agent": agent})
        key = f"chat:{session_id}"
        if self._client:
            await self._client.rpush(key, message)
            await self._client.expire(key, 7200)
        else:
            if key not in self._memory:
                self._memory[key] = []
            self._memory[key].append(message)

    async def get_messages(
        self, session_id: str, limit: int = 50
    ) -> list[dict[str, str]]:
        """Get conversation history for a session."""
        key = f"chat:{session_id}"
        if self._client:
            messages = await self._client.lrange(key, -limit, -1)
        else:
            messages = self._memory.get(key, [])[-limit:]

        return [json.loads(m) for m in messages]

    async def save_agent_state(self, task_id: str, state: dict[str, Any]) -> None:
        """Persist agent workflow state (for pause/resume)."""
        serialized = json.dumps(state, default=str)
        if self._client:
            await self._client.setex(f"agent_state:{task_id}", 86400, serialized)
        else:
            self._memory[f"agent_state:{task_id}"] = serialized

    async def get_agent_state(self, task_id: str) -> dict[str, Any] | None:
        """Retrieve persisted agent state."""
        if self._client:
            data = await self._client.get(f"agent_state:{task_id}")
        else:
            data = self._memory.get(f"agent_state:{task_id}")

        if data:
            return json.loads(data)
        return None
