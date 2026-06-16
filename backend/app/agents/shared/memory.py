import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning import LearningRecord
from app.models.assessment import AssessmentSession
from app.models.behavior import QAHistory, BehaviorLog
from app.models.note import Note

logger = logging.getLogger(__name__)


class WorkingMemory:
    def __init__(self, redis_url: str):
        self._redis_url = redis_url
        self._redis = None
        self._fallback: dict[str, Any] = {}
        self._use_redis = True

    async def _get_redis(self):
        if self._redis is not None:
            return self._redis
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(self._redis_url, decode_responses=True)
            await self._redis.ping()
            return self._redis
        except Exception as e:
            logger.warning(f"Redis unavailable, falling back to in-memory: {e}")
            self._use_redis = False
            return None

    async def get_state(self, user_id: str) -> dict | None:
        redis = await self._get_redis()
        if redis is not None and self._use_redis:
            data = await redis.get(f"companion:state:{user_id}")
            return json.loads(data) if data else None
        return self._fallback.get(f"companion:state:{user_id}")

    async def set_state(self, user_id: str, state: dict, ttl: int = 1800) -> None:
        redis = await self._get_redis()
        if redis is not None and self._use_redis:
            await redis.set(f"companion:state:{user_id}", json.dumps(state), ex=ttl)
        else:
            self._fallback[f"companion:state:{user_id}"] = state

    async def get_dialog_history(self, user_id: str, limit: int = 20) -> list[dict]:
        redis = await self._get_redis()
        if redis is not None and self._use_redis:
            data = await redis.lrange(f"companion:dialog:{user_id}", -limit, -1)
            return [json.loads(item) for item in data]
        key = f"companion:dialog:{user_id}"
        items = self._fallback.get(key, [])
        return items[-limit:]

    async def append_dialog(self, user_id: str, role: str, content: str) -> None:
        redis = await self._get_redis()
        entry = {"role": role, "content": content}
        if redis is not None and self._use_redis:
            await redis.rpush(f"companion:dialog:{user_id}", json.dumps(entry))
            await redis.ltrim(f"companion:dialog:{user_id}", -100, -1)
        else:
            key = f"companion:dialog:{user_id}"
            if key not in self._fallback:
                self._fallback[key] = []
            self._fallback[key].append(entry)
            self._fallback[key] = self._fallback[key][-100:]

    async def get_behavior_buffer(self, user_id: str, limit: int = 100) -> list[dict]:
        redis = await self._get_redis()
        if redis is not None and self._use_redis:
            data = await redis.lrange(f"companion:behavior:{user_id}", -limit, -1)
            return [json.loads(item) for item in data]
        key = f"companion:behavior:{user_id}"
        items = self._fallback.get(key, [])
        return items[-limit:]

    async def append_behavior(self, user_id: str, action: dict) -> None:
        redis = await self._get_redis()
        if redis is not None and self._use_redis:
            await redis.rpush(f"companion:behavior:{user_id}", json.dumps(action))
            await redis.ltrim(f"companion:behavior:{user_id}", -200, -1)
        else:
            key = f"companion:behavior:{user_id}"
            if key not in self._fallback:
                self._fallback[key] = []
            self._fallback[key].append(action)
            self._fallback[key] = self._fallback[key][-200:]

    async def get_combo(self, user_id: str) -> int:
        redis = await self._get_redis()
        if redis is not None and self._use_redis:
            val = await redis.get(f"companion:combo:{user_id}")
            return int(val) if val else 0
        return self._fallback.get(f"companion:combo:{user_id}", 0)

    async def set_combo(self, user_id: str, count: int) -> None:
        redis = await self._get_redis()
        if redis is not None and self._use_redis:
            await redis.set(f"companion:combo:{user_id}", str(count), ex=86400)
        else:
            self._fallback[f"companion:combo:{user_id}"] = count


class EpisodicMemory:
    @staticmethod
    async def get_learning_records(db: AsyncSession, user_id: str, limit: int = 20) -> list:
        import uuid

        uid = uuid.UUID(user_id)
        result = await db.execute(
            select(LearningRecord)
            .where(LearningRecord.user_id == uid)
            .order_by(LearningRecord.last_accessed.desc())
            .limit(limit)
        )
        return result.scalars().all()

    @staticmethod
    async def get_assessment_results(db: AsyncSession, user_id: str, kb_id: str) -> list:
        import uuid

        uid = uuid.UUID(user_id)
        kid = uuid.UUID(kb_id)
        result = await db.execute(
            select(AssessmentSession)
            .where(AssessmentSession.user_id == uid, AssessmentSession.kb_id == kid)
            .order_by(AssessmentSession.created_at.desc())
        )
        return result.scalars().all()

    @staticmethod
    async def get_qa_history(db: AsyncSession, user_id: str, node_id: str, limit: int = 20) -> list:
        import uuid

        uid = uuid.UUID(user_id)
        nid = uuid.UUID(node_id)
        result = await db.execute(
            select(QAHistory)
            .where(QAHistory.user_id == uid, QAHistory.node_id == nid)
            .order_by(QAHistory.timestamp.desc())
            .limit(limit)
        )
        return result.scalars().all()

    @staticmethod
    async def get_notes(db: AsyncSession, user_id: str, node_id: str) -> list:
        import uuid

        uid = uuid.UUID(user_id)
        nid = uuid.UUID(node_id)
        result = await db.execute(
            select(Note).where(Note.user_id == uid, Note.node_id == nid)
        )
        return result.scalars().all()

    @staticmethod
    async def get_behavior_logs(db: AsyncSession, user_id: str, limit: int = 100) -> list:
        import uuid

        uid = uuid.UUID(user_id)
        result = await db.execute(
            select(BehaviorLog)
            .where(BehaviorLog.user_id == uid)
            .order_by(BehaviorLog.timestamp.desc())
            .limit(limit)
        )
        return result.scalars().all()


class SemanticMemory:
    async def search(self, query: str, kb_id: str, limit: int = 5) -> list[str]:
        return []

    async def index_document(
        self, node_id: str, kb_id: str, title: str, content: str, tags: list[str]
    ) -> None:
        pass
