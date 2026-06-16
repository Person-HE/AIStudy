import logging

from app.agents.base import BaseAgent, _get_field, _get_list_field
from app.agents.shared.context import AgentContext, context_to_text

logger = logging.getLogger(__name__)


class HealerAgent(BaseAgent):
    name = "healer"
    description = "补缺师：分析考察结果，识别知识薄弱点，生成补充学习材料"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        assessment_results = kwargs.get("assessment_results", {})
        return await self.generate_gap_content(context, assessment_results)

    async def generate_gap_content(self, context: AgentContext, assessment_results: dict) -> dict:
        system_prompt = self._load_prompt()

        user_parts = []
        user_parts.append(f"== Assessment Results ==\n{assessment_results}")

        if context.current_node:
            n = context.current_node
            user_parts.append(
                f"== Current Node ==\nTitle: {n.get('title', '')}\n"
                f"Content: {n.get('content', '')}\n"
                f"Difficulty: {n.get('difficulty')}, Tags: {n.get('tags', [])}"
            )

        if context.kb_nodes:
            related = []
            for node in context.kb_nodes:
                related.append(
                    f"- [{node.get('status', '?')}] {node.get('title', '')} "
                    f"(importance={node.get('importance')}, difficulty={node.get('difficulty')}, "
                    f"tags={node.get('tags', [])})"
                )
            user_parts.append("== Related KB Nodes ==\n" + "\n".join(related))

        if context.assessment_history:
            history_lines = []
            for a in context.assessment_history:
                history_lines.append(
                    f"- {a.get('mode')} score={a.get('score')} difficulty={a.get('difficulty')} details={a.get('details')}"
                )
            user_parts.append("== Assessment History ==\n" + "\n".join(history_lines))

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]

        try:
            result = await self._call_llm_json(messages)

            gap_nodes = []
            raw_nodes = result if isinstance(result, list) else _get_list_field(result, "gap_nodes", "nodes", "items", "gapNodes")

            for node in raw_nodes:
                if not isinstance(node, dict):
                    continue
                original_difficulty = _get_field(node, "originalDifficulty", "original_difficulty", "difficulty", "level", default=3)
                if isinstance(original_difficulty, str):
                    try:
                        original_difficulty = int(original_difficulty)
                    except (ValueError, TypeError):
                        original_difficulty = 3

                gap_difficulty = max(1, original_difficulty - 1)

                existing_tags = _get_field(node, "tags", "labels", default=[])
                if "gap-filling" not in existing_tags:
                    existing_tags.append("gap-filling")

                gap_node = {
                    "title": _get_field(node, "title", "name", default=""),
                    "content": _get_field(node, "content", "text", "description", default=""),
                    "importance": 5,
                    "difficulty": gap_difficulty,
                    "status": "new",
                    "tags": existing_tags,
                }

                parent_id = _get_field(node, "parentId", "parent_id", default=None)
                if parent_id:
                    gap_node["parentId"] = parent_id
                error_type = _get_field(node, "errorType", "error_type", "type", default=None)
                if error_type:
                    gap_node["errorType"] = error_type
                related_error = _get_field(node, "relatedErrorNodeId", "related_error_node_id", default=None)
                if related_error:
                    gap_node["relatedErrorNodeId"] = related_error

                gap_nodes.append(gap_node)

            return {"gap_nodes": gap_nodes}
        except Exception as e:
            logger.warning(f"Healer generate_gap_content failed: {e}")
            return {"gap_nodes": []}
