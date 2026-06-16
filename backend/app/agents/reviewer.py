import logging

from app.agents.base import BaseAgent, _get_field, _get_list_field
from app.agents.shared.context import AgentContext, context_to_text

logger = logging.getLogger(__name__)


class ReviewerAgent(BaseAgent):
    name = "reviewer"
    description = "审查官：审查用户笔记、总结学习历程、生成知识库全局摘要"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        task = kwargs.get("task", "review_note")
        if task == "review_note":
            return await self.review_note(context, kwargs)
        if task == "summarize":
            return await self.summarize_journey(context, kwargs)
        if task == "kb_summary":
            return await self.generate_kb_summary(context, kwargs)
        return {"error": f"Unknown task: {task}"}

    async def review_note(self, context: AgentContext, kwargs: dict) -> dict:
        system_prompt = self._load_prompt()

        note_content = kwargs.get("note_content", "")
        node_content = kwargs.get("node_content", "")

        user_parts = []
        user_parts.append(f"== User Note ==\n{note_content}")
        user_parts.append(f"== Original Node Content ==\n{node_content}")

        if context.current_node:
            n = context.current_node
            user_parts.append(
                f"== Current Node ==\nTitle: {n.get('title', '')}\n"
                f"Content: {n.get('content', '')}\n"
                f"Importance: {n.get('importance')}, Difficulty: {n.get('difficulty')}"
            )

        if context.learning_history:
            history_lines = []
            for r in context.learning_history:
                history_lines.append(
                    f"- Node {r.get('node_id')}: {r.get('status')} ({r.get('time_spent', 0)}s)"
                )
            user_parts.append("== Learning History ==\n" + "\n".join(history_lines))

        if context.assessment_history:
            assessment_lines = []
            for a in context.assessment_history:
                assessment_lines.append(
                    f"- {a.get('mode')} score={a.get('score')} difficulty={a.get('difficulty')}"
                )
            user_parts.append("== Assessment History ==\n" + "\n".join(assessment_lines))

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]

        try:
            result = await self._call_llm_json(messages)

            # Unwrap nested structures
            if isinstance(result, dict):
                for wrapper_key in ("review", "result", "data", "noteReview"):
                    if wrapper_key in result and isinstance(result[wrapper_key], dict):
                        result = result[wrapper_key]
                        break

            is_adequate = _get_field(result, "isAdequate", "is_adequate", "adequate", "pass", default=False)
            # Force boolean conversion
            if isinstance(is_adequate, str):
                is_adequate = is_adequate.lower() in ("true", "yes", "pass", "1", "adequate")
            elif isinstance(is_adequate, (int, float)):
                is_adequate = bool(is_adequate)
            elif not isinstance(is_adequate, bool):
                is_adequate = False

            feedback = _get_field(result, "feedback", "review", "comments", "suggestions", default="")
            # If feedback is a dict, flatten it to string
            if isinstance(feedback, dict):
                parts = []
                strengths = feedback.get("strengths", [])
                if strengths:
                    parts.append("优点：" + "; ".join(str(s) for s in strengths))
                improvements = feedback.get("improvements", [])
                if improvements:
                    parts.append("改进点：" + "; ".join(str(i) for i in improvements))
                suggestions = feedback.get("suggestions", [])
                if suggestions:
                    parts.append("建议：" + "; ".join(str(s) for s in suggestions))
                feedback = "\n".join(parts) if parts else str(feedback)
            elif not isinstance(feedback, str):
                feedback = str(feedback)

            return {"isAdequate": is_adequate, "feedback": feedback}
        except Exception as e:
            logger.warning(f"Reviewer review_note failed: {e}")
            return {"isAdequate": False, "feedback": "审查失败，请重试。"}

    async def summarize_journey(self, context: AgentContext, kwargs: dict) -> dict:
        system_prompt = self._load_prompt()

        user_parts = []

        if context.learning_history:
            history_lines = []
            for r in context.learning_history:
                history_lines.append(
                    f"- Node {r.get('node_id')}: {r.get('status')} ({r.get('time_spent', 0)}s)"
                )
            user_parts.append("== Learning History ==\n" + "\n".join(history_lines))

        if context.assessment_history:
            assessment_lines = []
            for a in context.assessment_history:
                assessment_lines.append(
                    f"- {a.get('mode')} score={a.get('score')} difficulty={a.get('difficulty')} details={a.get('details')}"
                )
            user_parts.append("== Assessment History ==\n" + "\n".join(assessment_lines))

        if context.kb_nodes:
            node_lines = []
            for node in context.kb_nodes:
                node_lines.append(
                    f"- [{node.get('status', '?')}] {node.get('title', '')} "
                    f"(importance={node.get('importance')}, difficulty={node.get('difficulty')})"
                )
            user_parts.append("== KB Nodes ==\n" + "\n".join(node_lines))

        time_spent = kwargs.get("time_spent", 0)
        if time_spent:
            user_parts.append(f"== Total Time Spent ==\n{time_spent} seconds")

        if context.user_profile:
            user_parts.append(f"== User Profile ==\n{context.user_profile}")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]

        try:
            result = await self._call_llm_json(messages)

            return {
                "summary": _get_field(result, "overallEvaluation", "summary", "overall_evaluation", "evaluation", "conclusion", default=""),
                "keyGrowthPoints": _get_field(result, "keyGrowthPoints", "key_growth_points", "growthPoints", "achievements", default=[]),
                "areasForImprovement": _get_field(result, "areasForImprovement", "areas_for_improvement", "improvements", "weaknesses", default=[]),
                "nextSteps": _get_field(result, "nextStepRecommendation", "nextSteps", "next_steps", "recommendations", "suggestions", default=[]),
            }
        except Exception as e:
            logger.warning(f"Reviewer summarize_journey failed: {e}")
            return {"summary": "", "keyGrowthPoints": [], "areasForImprovement": [], "nextSteps": []}

    async def generate_kb_summary(self, context: AgentContext, kwargs: dict) -> dict:
        system_prompt = self._load_prompt()

        kb_content = kwargs.get("kb_content", "")

        user_parts = []

        if kb_content:
            user_parts.append(f"== KB Content ==\n{kb_content}")

        if context.kb_nodes:
            node_lines = []
            for node in context.kb_nodes:
                node_lines.append(
                    f"- [{node.get('status', '?')}] {node.get('title', '')} "
                    f"(importance={node.get('importance')}, difficulty={node.get('difficulty')}, "
                    f"tags={node.get('tags', [])})"
                )
            user_parts.append("== KB Nodes Overview ==\n" + "\n".join(node_lines))

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]

        try:
            result = await self._call_llm_json(messages)

            return {
                "summary": _get_field(result, "summary", "overview", "description", default=""),
                "recommendedOrder": _get_field(result, "recommendedOrder", "recommended_order", "order", default=[]),
                "keyPoints": _get_field(result, "highlights", "keyPoints", "key_points", "importantPoints", default=[]),
                "difficultPoints": _get_field(result, "difficultNodes", "difficultPoints", "difficult_points", "challenges", default=[]),
            }
        except Exception as e:
            logger.warning(f"Reviewer generate_kb_summary failed: {e}")
            return {"summary": "", "recommendedOrder": [], "keyPoints": [], "difficultPoints": []}
