import json
import logging
import uuid
import hashlib
import time
import asyncio

from app.agents.base import BaseAgent, _get_field, _get_list_field
from app.agents.shared.context import AgentContext, context_to_text

logger = logging.getLogger(__name__)

# ── LLM response cache ──
_llm_cache: dict[str, dict] = {}
_CACHE_MAX = 200
_CACHE_TTL = 1800


def _cache_key(messages: list[dict]) -> str:
    raw = json.dumps(messages, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode()).hexdigest()


def _get_cached(key: str) -> dict | None:
    entry = _llm_cache.get(key)
    if entry and time.time() - entry["ts"] < _CACHE_TTL:
        return entry["data"]
    if entry:
        del _llm_cache[key]
    return None


def _set_cached(key: str, data: dict):
    if len(_llm_cache) > _CACHE_MAX:
        oldest = min(_llm_cache, key=lambda k: _llm_cache[k]["ts"])
        del _llm_cache[oldest]
    _llm_cache[key] = {"data": data, "ts": time.time()}


# ── Chunking config ──
_PATH_CHUNK_SIZE = 15       # docs per LLM call for path generation
_GOAL_CHUNK_SIZE = 5        # nodes per LLM call for goal generation
_DAILY_CHUNK_SIZE = 20      # nodes per LLM call for daily plan


class PlannerAgent(BaseAgent):
    name = "planner"
    description = "学习规划师：分片并行生成学习路径、目标和计划"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        task = kwargs.get("task", "generate_path")
        if task == "generate_path":
            return await self.generate_path(context, kwargs.get("kb_id", ""))
        if task == "generate_goals":
            return await self.generate_micro_goals(
                context,
                kwargs.get("document_id", ""),
                kwargs.get("document_title", ""),
            )
        if task == "daily_plan":
            return await self.generate_daily_plan(context, kwargs.get("kb_id", ""))
        return {}

    async def _cached_llm_call(self, messages: list[dict], temperature: float = 0.3) -> dict:
        key = _cache_key(messages)
        cached = _get_cached(key)
        if cached:
            logger.info(f"PlannerAgent cache hit: {key[:8]}")
            return cached
        result = await self._call_llm_json(messages, temperature)
        _set_cached(key, result)
        return result

    # ══════════════════════════════════════════════════════
    # 1. 学习路径生成 — 分片并行
    # ══════════════════════════════════════════════════════

    async def generate_path(self, context: AgentContext, kb_id: str) -> dict:
        system_prompt = self._load_prompt()
        all_nodes = context.kb_nodes or []

        if not all_nodes:
            return {"pathId": str(uuid.uuid4()), "kbId": kb_id, "title": "", "documents": []}

        # Split nodes into chunks
        chunks = [all_nodes[i:i+_PATH_CHUNK_SIZE] for i in range(0, len(all_nodes), _PATH_CHUNK_SIZE)]

        if len(chunks) == 1:
            # Single chunk — one LLM call
            return await self._generate_path_chunk(system_prompt, context, kb_id, all_nodes)

        # Multiple chunks — parallel LLM calls
        logger.info(f"PlannerAgent: splitting {len(all_nodes)} nodes into {len(chunks)} chunks")
        tasks = [
            self._generate_path_chunk(system_prompt, context, kb_id, chunk, chunk_idx=i, total_chunks=len(chunks))
            for i, chunk in enumerate(chunks)
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Merge results
        all_documents = []
        seen_titles = set()
        for result in results:
            if isinstance(result, Exception):
                logger.warning(f"PlannerAgent chunk failed: {result}")
                continue
            for doc in result.get("documents", []):
                title = doc.get("title", "")
                if title and title not in seen_titles:
                    seen_titles.add(title)
                    all_documents.append(doc)

        return {
            "pathId": str(uuid.uuid4()),
            "kbId": kb_id,
            "title": f"学习计划（共{len(all_documents)}个任务）",
            "documents": all_documents,
        }

    async def _generate_path_chunk(
        self, system_prompt: str, context: AgentContext, kb_id: str,
        nodes: list[dict], chunk_idx: int = 0, total_chunks: int = 1
    ) -> dict:
        user_parts = [f"知识库ID：{kb_id}"]
        user_parts.append("知识节点列表：\n" + "\n".join(
            f"- {n.get('title', '')} (importance={n.get('importance')}, difficulty={n.get('difficulty')}, status={n.get('status')})"
            for n in nodes
        ))
        if context.user_profile:
            user_parts.append(f"用户画像：{json.dumps(context.user_profile, ensure_ascii=False)}")
        if total_chunks > 1:
            user_parts.append(f"这是第{chunk_idx+1}/{total_chunks}批节点，请为这批节点生成学习路径。")
        user_parts.append("只输出这批节点对应的学习路径，不要包含其他批次的节点。")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]
        try:
            result = await self._cached_llm_call(messages)
            return self._normalize_path(result, kb_id)
        except Exception as e:
            logger.warning(f"PlannerAgent path chunk {chunk_idx} failed: {e}")
            return {"documents": []}

    # ══════════════════════════════════════════════════════
    # 2. 每日计划生成 — 分片并行
    # ══════════════════════════════════════════════════════

    async def generate_daily_plan(self, context: AgentContext, kb_id: str) -> dict:
        system_prompt = self._load_prompt()
        all_nodes = context.kb_nodes or []

        if not all_nodes:
            return {"message": "", "nodesToLearn": []}

        chunks = [all_nodes[i:i+_DAILY_CHUNK_SIZE] for i in range(0, len(all_nodes), _DAILY_CHUNK_SIZE)]

        if len(chunks) == 1:
            return await self._generate_daily_chunk(system_prompt, context, kb_id, all_nodes)

        logger.info(f"PlannerAgent: splitting {len(all_nodes)} daily nodes into {len(chunks)} chunks")
        tasks = [
            self._generate_daily_chunk(system_prompt, context, kb_id, chunk)
            for chunk in chunks
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_nodes_to_learn = []
        seen_ids = set()
        for result in results:
            if isinstance(result, Exception):
                continue
            for node in result.get("nodesToLearn", []):
                nid = node.get("nodeId", "")
                if nid and nid not in seen_ids:
                    seen_ids.add(nid)
                    all_nodes_to_learn.append(node)

        # Sort by order
        all_nodes_to_learn.sort(key=lambda n: n.get("order", 999))
        total_minutes = sum(n.get("estimatedMinutes", 15) for n in all_nodes_to_learn)

        return {
            "message": f"今日计划：{len(all_nodes_to_learn)}个知识点，约{total_minutes}分钟",
            "nodesToLearn": all_nodes_to_learn,
        }

    async def _generate_daily_chunk(
        self, system_prompt: str, context: AgentContext, kb_id: str, nodes: list[dict]
    ) -> dict:
        user_parts = [f"知识库ID：{kb_id}"]
        if context.user_profile:
            user_parts.append(f"用户画像：{json.dumps(context.user_profile, ensure_ascii=False)}")
            schedule = context.user_profile.get("schedule", {})
            if schedule:
                user_parts.append(f"时间安排：{json.dumps(schedule, ensure_ascii=False)}")
        user_parts.append("知识节点列表：\n" + "\n".join(
            f"- id={n.get('id', '')} title={n.get('title', '')} "
            f"(importance={n.get('importance')}, difficulty={n.get('difficulty')}, status={n.get('status')})"
            for n in nodes
        ))
        if context.learning_history:
            user_parts.append(f"学习历史：{json.dumps(context.learning_history, ensure_ascii=False)}")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]
        try:
            result = await self._cached_llm_call(messages)
            return self._normalize_daily_plan(result)
        except Exception as e:
            logger.warning(f"PlannerAgent daily chunk failed: {e}")
            return {"nodesToLearn": []}

    # ══════════════════════════════════════════════════════
    # 3. 微粒化目标 — 单文档，无需分片
    # ══════════════════════════════════════════════════════

    async def generate_micro_goals(
        self, context: AgentContext, document_id: str, document_title: str
    ) -> dict:
        system_prompt = self._load_prompt()
        user_parts = []
        if document_id:
            user_parts.append(f"文档ID：{document_id}")
        if document_title:
            user_parts.append(f"文档标题：{document_title}")
        if context.current_node:
            content = context.current_node.get("content", "")
            user_parts.append(f"文档内容：\n{content}")
        if context.user_profile:
            user_parts.append(f"用户画像：{json.dumps(context.user_profile, ensure_ascii=False)}")
        user_parts.append("重要：每个微粒化目标必须包含对应的知识内容片段。从文档原文中提取与该目标直接相关的段落，放入content字段。")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]
        try:
            result = await self._cached_llm_call(messages)
            return self._normalize_micro_goals(result, document_id)
        except Exception as e:
            logger.warning(f"Planner generate_micro_goals failed: {e}")
            return {"goals": []}

    # ══════════════════════════════════════════════════════
    # Normalizers
    # ══════════════════════════════════════════════════════

    def _normalize_path(self, raw: dict, kb_id: str) -> dict:
        try:
            if isinstance(raw, dict):
                for key in ("learningPath", "path", "learning_path", "result", "data"):
                    if key in raw and isinstance(raw[key], dict):
                        raw = raw[key]
                        break
            path_id = _get_field(raw, "pathId", "path_id", default=str(uuid.uuid4()))
            title = _get_field(raw, "title", "name", default="")
            documents = []
            for doc in _get_list_field(raw, "documents", "docs", "items"):
                if not isinstance(doc, dict):
                    continue
                documents.append({
                    "id": _get_field(doc, "id", "docId", default=str(uuid.uuid4())),
                    "title": _get_field(doc, "title", "name", default=""),
                    "isCompleted": _get_field(doc, "isCompleted", "completed", default=False),
                })
            return {"pathId": path_id, "kbId": kb_id, "title": title, "documents": documents}
        except Exception as e:
            logger.warning(f"_normalize_path failed: {e}")
            return {"pathId": str(uuid.uuid4()), "kbId": kb_id, "title": "", "documents": []}

    def _normalize_micro_goals(self, raw: dict | list, document_id: str) -> dict:
        try:
            if isinstance(raw, list):
                items = raw
            elif isinstance(raw, dict):
                items = _get_list_field(raw, "microGoals", "goals", "items", "steps")
                if not items and _get_field(raw, "title", default=None):
                    items = [raw]
            else:
                items = []
            goals = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                goals.append({
                    "id": _get_field(item, "id", "goalId", default=str(uuid.uuid4())),
                    "documentId": _get_field(item, "documentId", "docId", default=document_id),
                    "title": _get_field(item, "title", "name", default=""),
                    "content": _get_field(item, "content", "text", "excerpt", default=""),
                    "isCompleted": _get_field(item, "isCompleted", "completed", default=False),
                })
            return {"goals": goals}
        except Exception as e:
            logger.warning(f"_normalize_micro_goals failed: {e}")
            return {"goals": []}

    def _normalize_daily_plan(self, raw: dict) -> dict:
        try:
            message = _get_field(raw, "message", "msg", default="")
            nodes_to_learn = []
            for node in _get_list_field(raw, "nodesToLearn", "nodes", "items", "plan"):
                if not isinstance(node, dict):
                    continue
                nodes_to_learn.append({
                    "nodeId": _get_field(node, "nodeId", "node_id", "id", default=""),
                    "title": _get_field(node, "title", "name", default=""),
                    "estimatedMinutes": _get_field(node, "estimatedMinutes", "minutes", default=15),
                    "order": _get_field(node, "order", "index", default=len(nodes_to_learn) + 1),
                })
            return {"message": message, "nodesToLearn": nodes_to_learn}
        except Exception as e:
            logger.warning(f"_normalize_daily_plan failed: {e}")
            return {"message": "", "nodesToLearn": []}
