import logging

from app.agents.base import BaseAgent, _get_field, _get_list_field
from app.agents.shared.context import AgentContext, context_to_text

logger = logging.getLogger(__name__)


class CompanionAgent(BaseAgent):
    name = "companion"
    description = "伴学伙伴：分析用户行为，生成个性化情绪价值反馈"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        action_type = kwargs.get("action_type", "")
        combo = kwargs.get("combo", 0)
        return await self.analyze_and_respond(context, action_type, combo)

    async def analyze_and_respond(self, context: AgentContext, action_type: str, combo: int) -> dict:
        system_prompt = self._load_prompt()

        behaviors = context.behavior_summary.get("action_counts", {}) if context.behavior_summary else {}

        detected_state = await self.detect_state(
            [],
            combo,
        )

        user_parts = []

        user_parts.append(f"== Current Action ==\naction_type: {action_type}\ncombo: {combo}")
        user_parts.append(f"== Detected State ==\n{detected_state}")

        if behaviors:
            user_parts.append(f"== Behavior Summary ==\n{behaviors}")

        if context.user_profile:
            user_parts.append(f"== User Profile ==\n{context.user_profile}")

        if context.learning_history:
            history_lines = []
            for r in context.learning_history[:5]:
                history_lines.append(
                    f"- Node {r.get('node_id')}: {r.get('status')} ({r.get('time_spent', 0)}s)"
                )
            user_parts.append("== Recent Learning ==\n" + "\n".join(history_lines))

        if context.assessment_history:
            recent_assessments = context.assessment_history[:3]
            assessment_lines = []
            for a in recent_assessments:
                assessment_lines.append(f"- {a.get('mode')} score={a.get('score')}")
            user_parts.append("== Recent Assessments ==\n" + "\n".join(assessment_lines))

        if context.companion_state:
            user_parts.append(f"== Companion State ==\n{context.companion_state}")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]

        try:
            result = await self._call_llm_json(messages)

            raw_actions = _get_list_field(result, "actions", "action_list", "suggestions")
            normalized_actions = []
            for action in raw_actions:
                if not isinstance(action, dict):
                    continue
                normalized = {
                    "label": _get_field(action, "label", "text", "name", default=""),
                    "actionType": _get_field(action, "actionType", "action_type", "type", "action", default=""),
                }
                primary = _get_field(action, "primary", "isPrimary", default=None)
                if primary is not None:
                    normalized["primary"] = primary
                payload = _get_field(action, "payload", "data", default=None)
                if payload is not None:
                    normalized["payload"] = payload
                normalized_actions.append(normalized)

            return {
                "type": _get_field(result, "type", "responseType", "response_type", default="encouragement"),
                "message": _get_field(result, "message", "msg", "text", "content", default=""),
                "actions": normalized_actions,
                "tone": _get_field(result, "tone", "mood", "emotion", default="calm"),
            }
        except Exception as e:
            logger.warning(f"Companion LLM call failed: {e}")
            return {
                "type": "encouragement",
                "message": "继续加油，每一步都在进步！",
                "actions": [],
                "tone": "warm",
            }

    async def detect_state(self, behaviors: list, combo: int) -> str:
        if not behaviors:
            if combo >= 3:
                return "STREAK"
            return "normal"

        recent = behaviors[-5:] if len(behaviors) > 5 else behaviors

        if "idle_long" in recent:
            return "IDLE"

        wrong_count = sum(1 for b in recent if b == "wrong_answer")
        if wrong_count >= 2:
            return "STRUGGLING"

        rush_count = sum(
            1 for b in recent
            if isinstance(b, dict) and b.get("action") == "complete_goal" and b.get("duration", 999) < 10
        )
        if rush_count >= 2:
            return "RUSHING"

        navigate_count = sum(1 for b in recent if b == "navigate")
        complete_count = sum(1 for b in recent if b == "complete_goal")
        if navigate_count >= 3 and complete_count == 0:
            return "LOST"

        if complete_count >= 3 or combo >= 3:
            return "STREAK"

        view_long = sum(
            1 for b in recent
            if isinstance(b, dict) and b.get("action") == "view_node" and b.get("duration", 0) > 300
        )
        if view_long >= 1:
            return "BORED"

        return "normal"
