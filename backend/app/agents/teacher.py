import logging

from app.agents.base import BaseAgent
from app.agents.shared.context import AgentContext, context_to_text

logger = logging.getLogger(__name__)


class TeacherAgent(BaseAgent):
    name = "teacher"
    description = "教学导师：生成学习卡片、动画配置、盲盒文案、智能答疑"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        task = kwargs.get("task", "generate_cards")
        if task == "generate_cards":
            return await self.generate_cards(
                context,
                kwargs.get("goal_id", ""),
                kwargs.get("goal_title", ""),
                kwargs.get("node_content", ""),
            )
        if task == "qa":
            return await self.answer_question(
                context,
                kwargs.get("question", ""),
                kwargs.get("goal_id", ""),
                kwargs.get("history", []),
            )
        if task == "blind_box_hook":
            return await self.generate_blind_box_hook(
                context,
                kwargs.get("title", ""),
            )
        return {"error": f"Unknown task: {task}"}

    async def generate_cards(
        self,
        context: AgentContext,
        goal_id: str,
        goal_title: str,
        node_content: str,
    ) -> dict:
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)
        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"当前学习上下文：\n{context_text}\n\n"
                    f"学习目标：{goal_title}\n"
                    f"目标ID：{goal_id}\n"
                    f"知识点内容：\n{node_content}\n\n"
                    "请为这个知识点生成4类学习卡片（original原文、ppt通透讲解、animation动画演示、summary总结），"
                    "每类可以有多张卡片。"
                    '返回JSON格式：{"cards": [{"type": "original|ppt|animation|summary", "title": "...", "html": "..."}]}'
                ),
            },
        ]
        try:
            result = await self._call_llm_json(messages)
            cards = result.get("cards", [])
            if not cards:
                raise ValueError("No cards in LLM response")
            for card in cards:
                if "type" not in card or "html" not in card:
                    raise ValueError("Card missing required fields")
            return {"cards": cards}
        except Exception as e:
            logger.warning(f"Teacher generate_cards failed, using fallback: {e}")
            fallback_cards = [
                {
                    "type": "original",
                    "title": f"原文 - {goal_title}",
                    "html": (
                        f'<div class="prose prose-slate max-w-none">'
                        f"<h2>{goal_title}</h2>"
                        f"<p>{node_content}</p>"
                        f"</div>"
                    ),
                },
                {
                    "type": "ppt",
                    "title": f"通透讲解 - {goal_title}",
                    "html": (
                        f'<div class="min-h-[400px] bg-gradient-to-br from-indigo-50 to-white rounded-xl p-8 flex flex-col justify-center">'
                        f'<div class="mb-6">'
                        f'<span class="inline-block px-3 py-1 bg-indigo-500 text-white text-xs font-bold rounded-full mb-3">核心概念</span>'
                        f'<h2 class="text-3xl font-black text-gray-900 mb-4">{goal_title}</h2>'
                        f"</div>"
                        f'<div class="space-y-4">'
                        f'<div class="flex items-start gap-4">'
                        f'<div class="flex-shrink-0 w-10 h-10 bg-indigo-100 rounded-lg flex items-center justify-center">'
                        f'<span class="text-indigo-600 font-bold">1</span>'
                        f"</div>"
                        f"<div>"
                        f'<h3 class="font-bold text-gray-800 text-lg">核心含义</h3>'
                        f'<p class="text-gray-600">请仔细阅读原文内容理解核心概念</p>'
                        f"</div></div>"
                        f"</div>"
                        f'<div class="mt-6 p-4 bg-yellow-50 border-l-4 border-yellow-400 rounded-r-lg">'
                        f'<p class="text-yellow-800 font-semibold">💡 结合原文理解这个知识点的核心</p>'
                        f"</div>"
                        f"</div>"
                    ),
                },
                {
                    "type": "summary",
                    "title": f"总结 - {goal_title}",
                    "html": (
                        f'<div class="p-6 space-y-4">'
                        f'<div class="bg-gradient-to-r from-blue-500 to-purple-500 text-white p-4 rounded-xl">'
                        f'<h3 class="text-xl font-black mb-2">{goal_title} - 核心总结</h3>'
                        f'<p class="text-blue-100">请回顾原文内容，提炼核心要点</p>'
                        f"</div>"
                        f'<div class="bg-red-50 border-l-4 border-red-400 p-3 rounded-r-lg">'
                        f'<p class="text-red-800 text-sm font-semibold">⚠️ 注意理解关键概念和易混淆点</p>'
                        f"</div>"
                        f"</div>"
                    ),
                },
            ]
            return {"cards": fallback_cards}

    async def answer_question(
        self,
        context: AgentContext,
        question: str,
        goal_id: str,
        history: list,
    ) -> dict:
        system_prompt = self._load_prompt()
        context_text = context_to_text(context)
        messages = [{"role": "system", "content": system_prompt}]
        if context_text:
            messages.append(
                {"role": "system", "content": f"当前学习上下文：\n{context_text}"}
            )
        if goal_id:
            messages.append(
                {"role": "system", "content": f"当前学习目标ID：{goal_id}"}
            )
        for entry in history:
            role = entry.get("role", "user")
            content = entry.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": question})
        try:
            reply = await self._call_llm(messages)
            return {"reply": reply}
        except Exception as e:
            logger.warning(f"Teacher answer_question failed: {e}")
            return {"reply": "抱歉，我暂时无法回答这个问题，请稍后再试。"}

    async def generate_blind_box_hook(
        self,
        context: AgentContext,
        title: str,
    ) -> dict:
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
                    f"请为以下知识点生成一个盲盒钩子文案，"
                    f"制造好奇心缺口，激发学习动力：\n"
                    f"知识点标题：{title}"
                ),
            }
        )
        try:
            hook = await self._call_llm(messages)
            return {"hook": hook}
        except Exception as e:
            logger.warning(f"Teacher generate_blind_box_hook failed: {e}")
            return {"hook": f"关于{title}，90%的人都忽略了这个致命细节..."}
