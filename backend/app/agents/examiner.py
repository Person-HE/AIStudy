import logging
import uuid

from app.agents.base import BaseAgent, _get_field, _get_list_field
from app.agents.shared.context import AgentContext, context_to_text

logger = logging.getLogger(__name__)


class ExaminerAgent(BaseAgent):
    name = "examiner"
    description = "考察官：生成测验题目、评估主观回答、主持费曼/面试对话"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        task = kwargs.get("task", "generate_quiz")
        if task == "generate_quiz":
            return await self.generate_quiz(context, kwargs)
        if task == "verify_answer":
            return await self.verify_answer(context, kwargs)
        if task == "submit_quiz":
            return await self.submit_quiz(context, kwargs)
        if task == "start_chat":
            return await self.start_chat(context, kwargs)
        if task == "chat_message":
            return await self.chat_message(context, kwargs)
        if task == "end_chat":
            return await self.end_chat(context, kwargs)
        return {"error": f"Unknown task: {task}"}

    async def generate_quiz(self, context: AgentContext, kwargs: dict) -> dict:
        document_ids = kwargs.get("document_ids", [])
        difficulty = kwargs.get("difficulty_level", "medium")
        count = kwargs.get("question_count", 5)
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)

        node_contents = []
        for node in context.kb_nodes:
            if str(node.get("id", "")) in document_ids or not document_ids:
                node_contents.append(
                    f"节点：{node.get('title', '')}\n内容：{node.get('content', '')}"
                )

        messages = [
            {"role": "system", "content": system_prompt},
        ]
        if context_text:
            messages.append(
                {"role": "system", "content": f"当前学习上下文：\n{context_text}"}
            )
        messages.append(
            {
                "role": "user",
                "content": (
                    f"请根据以下知识点生成{count}道测验题目，难度为{difficulty}。\n\n"
                    f"知识点内容：\n{chr(10).join(node_contents)}\n\n"
                    "返回JSON格式：\n"
                    '{"sessionId": "自动生成", "totalTimeLimit": 总秒数, '
                    '"questions": [{"id": "q_1", "type": "single_choice/multiple_choice/fill_blank", '
                    '"content": "题目内容", "options": ["选项1", "选项2", "选项3", "选项4"], '
                    '"difficulty": 1-5, "errorProneLevel": 1-5, "importanceLevel": 1-5, '
                    '"timeLimit": 秒数}]}\n\n'
                    "注意：不要在返回中包含正确答案或解析（防作弊）。"
                ),
            }
        )
        try:
            result = await self._call_llm_json(messages)
            session_id = str(uuid.uuid4())
            result["sessionId"] = session_id
            if "totalTimeLimit" not in result:
                total = 0
                for q in result.get("questions", []):
                    total += q.get("timeLimit", 60)
                result["totalTimeLimit"] = total
            return result
        except Exception as e:
            logger.warning(f"Examiner generate_quiz failed: {e}")
            session_id = str(uuid.uuid4())
            return {
                "sessionId": session_id,
                "totalTimeLimit": 300,
                "questions": [],
            }

    async def verify_answer(self, context: AgentContext, kwargs: dict) -> dict:
        question_id = kwargs.get("question_id", "")
        user_answer = kwargs.get("user_answer", [])
        question_content = kwargs.get("question_content", "")
        question_type = kwargs.get("question_type", "")
        options = kwargs.get("options", None)
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)

        messages = [
            {"role": "system", "content": system_prompt},
        ]
        if context_text:
            messages.append(
                {"role": "system", "content": f"当前学习上下文：\n{context_text}"}
            )

        # Build question context
        question_parts = []
        if question_content:
            question_parts.append(f"题目内容：{question_content}")
        else:
            question_parts.append(f"题目ID：{question_id}")
        if question_type:
            question_parts.append(f"题目类型：{question_type}")
        if options:
            question_parts.append(f"选项：{options}")
        question_parts.append(f"用户答案：{user_answer}")

        messages.append(
            {
                "role": "user",
                "content": (
                    "\n".join(question_parts) + "\n\n"
                    "请判断用户答案是否正确，返回JSON格式：\n"
                    '{"isCorrect": true/false, '
                    '"correctAnswer": ["正确答案"], '
                    '"explanation": "解析说明"}'
                ),
            }
        )
        try:
            result = await self._call_llm_json(messages)
            return {
                "isCorrect": _get_field(result, "isCorrect", "is_correct", "correct", default=False),
                "correctAnswer": _get_field(result, "correctAnswer", "correct_answer", "answer", default=[]),
                "explanation": _get_field(result, "explanation", "explain", "reason", default=""),
            }
        except Exception as e:
            logger.warning(f"Examiner verify_answer failed: {e}")
            return {
                "isCorrect": False,
                "correctAnswer": [],
                "explanation": "评估失败，请重试。",
            }

    async def submit_quiz(self, context: AgentContext, kwargs: dict) -> dict:
        session_id = kwargs.get("session_id", "")
        answers = kwargs.get("answers", [])
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)

        messages = [
            {"role": "system", "content": system_prompt},
        ]
        if context_text:
            messages.append(
                {"role": "system", "content": f"当前学习上下文：\n{context_text}"}
            )
        messages.append(
            {
                "role": "user",
                "content": (
                    f"测验会话ID：{session_id}\n"
                    f"用户提交的答案：{answers}\n\n"
                    "请根据答案生成测验报告，返回JSON格式：\n"
                    '{"score": 0-100, "summary": "总结", '
                    '"correctCount": 正确数, "totalCount": 总题数}'
                ),
            }
        )
        try:
            result = await self._call_llm_json(messages)
            return {
                "score": _get_field(result, "score", "totalScore", "total_score", default=0),
                "summary": _get_field(result, "summary", "summarization", "feedback", default=""),
                "correctCount": _get_field(result, "correctCount", "correct_count", default=0),
                "totalCount": _get_field(result, "totalCount", "total_count", "total", default=len(answers)),
            }
        except Exception as e:
            logger.warning(f"Examiner submit_quiz failed: {e}")
            return {
                "score": 0,
                "summary": "报告生成失败，请重试。",
                "correctCount": 0,
                "totalCount": len(answers),
            }

    async def start_chat(self, context: AgentContext, kwargs: dict) -> dict:
        mode = kwargs.get("mode", "feynman")
        document_ids = kwargs.get("document_ids", [])
        difficulty = kwargs.get("difficulty_level", "medium")
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)

        node_contents = []
        for node in context.kb_nodes:
            if str(node.get("id", "")) in document_ids or not document_ids:
                node_contents.append(
                    f"节点：{node.get('title', '')}\n内容：{node.get('content', '')}"
                )

        time_limits = {"easy": 90, "medium": 60, "hard": 45}
        time_limit_per_turn = time_limits.get(difficulty, 60)

        mode_desc = "费曼学习法" if mode == "feynman" else "面试对话"
        messages = [
            {"role": "system", "content": system_prompt},
        ]
        if context_text:
            messages.append(
                {"role": "system", "content": f"当前学习上下文：\n{context_text}"}
            )
        messages.append(
            {
                "role": "user",
                "content": (
                    f"请以{mode_desc}模式开始对话，难度为{difficulty}。\n\n"
                    f"知识点内容：\n{chr(10).join(node_contents)}\n\n"
                    "返回JSON格式：\n"
                    '{"initialMessage": "开场白", '
                    '"sessionId": "自动生成"}'
                ),
            }
        )
        try:
            result = await self._call_llm_json(messages)
            session_id = str(uuid.uuid4())
            return {
                "sessionId": session_id,
                "initialMessage": _get_field(
                    result, "initialMessage", "initial_message", "message", "greeting",
                    default="请用你自己的话解释一下这个概念。",
                ),
                "timeLimitPerTurn": time_limit_per_turn,
            }
        except Exception as e:
            logger.warning(f"Examiner start_chat failed: {e}")
            session_id = str(uuid.uuid4())
            return {
                "sessionId": session_id,
                "initialMessage": "请用你自己的话解释一下这个概念。",
                "timeLimitPerTurn": time_limit_per_turn,
            }

    async def chat_message(self, context: AgentContext, kwargs: dict) -> dict:
        session_id = kwargs.get("session_id", "")
        message = kwargs.get("message", "")
        is_timeout = kwargs.get("is_timeout", False)
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)

        messages = [
            {"role": "system", "content": system_prompt},
        ]
        if context_text:
            messages.append(
                {"role": "system", "content": f"当前学习上下文：\n{context_text}"}
            )
        timeout_hint = "（用户超时未回答）" if is_timeout else ""
        messages.append(
            {
                "role": "user",
                "content": (
                    f"对话会话ID：{session_id}\n"
                    f"用户消息{timeout_hint}：{message}\n\n"
                    "请继续对话，返回JSON格式：\n"
                    '{"reply": "你的回复", "suggestEnd": false}'
                ),
            }
        )
        try:
            result = await self._call_llm_json(messages)
            return {
                "reply": _get_field(result, "reply", "response", "message", "content", default=""),
                "suggestEnd": _get_field(result, "suggestEnd", "suggest_end", "shouldEnd", "should_end", default=False),
            }
        except Exception as e:
            logger.warning(f"Examiner chat_message failed: {e}")
            return {
                "reply": "请继续解释你的理解。",
                "suggestEnd": False,
            }

    async def end_chat(self, context: AgentContext, kwargs: dict) -> dict:
        session_id = kwargs.get("session_id", "")
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)

        messages = [
            {"role": "system", "content": system_prompt},
        ]
        if context_text:
            messages.append(
                {"role": "system", "content": f"当前学习上下文：\n{context_text}"}
            )
        messages.append(
            {
                "role": "user",
                "content": (
                    f"对话会话ID：{session_id}\n"
                    "对话已结束，请生成最终评估报告，返回JSON格式：\n"
                    '{"score": 0-100, "summary": "总结", '
                    '"strengths": ["优点1"], "weaknesses": ["不足1"], '
                    '"detailedAnalysis": "详细分析", '
                    '"suggestedReviewNodes": ["节点ID1"]}'
                ),
            }
        )
        try:
            result = await self._call_llm_json(messages)
            return {
                "score": _get_field(result, "score", "totalScore", "total_score", default=0),
                "summary": _get_field(result, "summary", "overallEvaluation", "overall_evaluation", "feedback", default=""),
                "strengths": _get_field(result, "strengths", "strong_points", default=[]),
                "weaknesses": _get_field(result, "weaknesses", "weak_points", "improvements", default=[]),
                "detailedAnalysis": _get_field(result, "detailedAnalysis", "detailed_analysis", "analysis", default=""),
                "suggestedReviewNodes": _get_field(result, "suggestedReviewNodes", "suggested_review_nodes", "reviewNodes", default=[]),
            }
        except Exception as e:
            logger.warning(f"Examiner end_chat failed: {e}")
            return {
                "score": 0,
                "summary": "评估报告生成失败，请重试。",
                "strengths": [],
                "weaknesses": [],
                "detailedAnalysis": "",
                "suggestedReviewNodes": [],
            }
