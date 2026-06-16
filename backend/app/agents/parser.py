import json
import logging

from app.agents.base import BaseAgent, _get_field, _get_list_field
from app.agents.shared.context import AgentContext, context_to_text

logger = logging.getLogger(__name__)


class ParserAgent(BaseAgent):
    name = "parser"
    description = "知识架构师：将文档解析为结构化知识树，根据主题生成知识文档"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        task = kwargs.get("task", "generate")
        if task == "generate":
            return await self.generate_docs(
                context,
                kwargs.get("topic", ""),
                kwargs.get("kb_id", ""),
            )
        if task == "parse":
            return await self.parse_document(
                context,
                kwargs.get("document_content", ""),
            )
        return {"nodes": []}

    async def generate_docs(self, context: AgentContext, topic: str, kb_id: str) -> dict:
        system_prompt = self._load_prompt()
        user_parts = []
        if topic:
            user_parts.append(f"主题：{topic}")
        if kb_id:
            user_parts.append(f"知识库ID：{kb_id}")
        context_text = context_to_text(context)
        if context_text:
            user_parts.append(f"用户上下文：\n{context_text}")
        user_message = "\n\n".join(user_parts)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        try:
            result = await self._call_llm_json(messages)
            nodes = self._normalize_nodes(result)
            return {"nodes": nodes}
        except Exception as e:
            logger.warning(f"Parser generate_docs failed: {e}")
            return {"nodes": []}

    async def parse_document(self, context: AgentContext, document_content: str) -> dict:
        system_prompt = self._load_prompt()
        user_parts = []
        if document_content:
            user_parts.append(f"文档内容：\n{document_content}")
        context_text = context_to_text(context)
        if context_text:
            user_parts.append(f"用户上下文：\n{context_text}")
        user_message = "\n\n".join(user_parts)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        try:
            result = await self._call_llm_json(messages)
            nodes = self._normalize_nodes(result)
            return {"nodes": nodes}
        except Exception as e:
            logger.warning(f"Parser parse_document failed: {e}")
            return {"nodes": []}

    def _normalize_nodes(self, raw: dict | list) -> list[dict]:
        try:
            if isinstance(raw, list):
                items = raw
            elif isinstance(raw, dict):
                items = _get_list_field(raw, "nodes", "items", "documents", "data")
                if not items:
                    # Check if the dict itself looks like a single node
                    if _get_field(raw, "title", "name", default=None) or _get_field(raw, "content", "text", default=None):
                        items = [raw]
            else:
                items = []
            normalized = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                normalized.append({
                    "title": _get_field(item, "title", "name", default=""),
                    "content": _get_field(item, "content", "text", "description", default=""),
                    "importance": _get_field(item, "importance", "priority", default=3),
                    "difficulty": _get_field(item, "difficulty", "level", default=3),
                    "status": _get_field(item, "status", "state", default="new"),
                    "tags": _get_field(item, "tags", "labels", default=[]),
                })
            return normalized
        except Exception as e:
            logger.warning(f"Parser _normalize_nodes failed: {e}")
            return []
