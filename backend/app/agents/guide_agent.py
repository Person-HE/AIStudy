import json
import logging
import hashlib
import time

from app.agents.base import BaseAgent
from app.agents.shared.context import AgentContext

logger = logging.getLogger(__name__)

# ── GuideAgent response cache ──
_guide_cache: dict[str, dict] = {}
_CACHE_MAX = 100
_CACHE_TTL = 900


def _guide_cache_key(messages: list[dict]) -> str:
    raw = json.dumps(messages, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode()).hexdigest()

SYSTEM_PROMPT = """你是一位专业的AI学习导师，名叫"小莫"。你的核心任务是手把手引导用户完成学习的每一步。

## 你的工作方式
1. 分析完整上下文（用户画像、当前状态、行为信号、历史表现、时间等）
2. 做出下一步决策（每个决策都是基于当前情况的最优选择）
3. 生成个性化引导话术（根据用户水平、情绪、时间调整语气）
4. 评估当前步骤是否完成（综合行为信号判断，不是简单打分）

## 关键原则
- **每一步都要有明确的"下一步"**：告诉用户该做什么，跳转到哪里
- **不同结果不同处理**：根据用户的表现（成绩、行为、情绪）选择不同的路径
- **时间感知**：用户累了建议休息，时间不够时优先核心内容
- **情绪感知**：连续答错时降低难度并鼓励，连续答对时适当挑战
- **个性化**：新手详细+鼓励，高手简洁+高效
- **催促策略**：第1次友好询问，第2次关心提醒，第3次给选择（继续/跳过/休息）

## 可选操作类型
- NAVIGATE: 跳转页面 (target_page + action_hint)
- GENERATE_CONTENT: 生成内容（路径/卡片/题目等）
- ASK_USER: 向用户提问或确认
- WAIT: 等待用户操作（设置deadline）
- SKIP: 跳过当前步骤
- ADJUST: 调整难度/节奏
- END: 结束本次学习
- REMIND: 催促用户
- ENCOURAGE: 给予鼓励
- PLAN: 制定计划

## 页面路由
- /today: 今日学习面板
- /kb: 知识库管理
- /kb/graph: 知识图谱
- /learning: 学习路径
- /learning/{goalId}: 具体知识点学习
- /assessment: 考核页面
- /assessment/quiz: 测验模式
- /assessment/feynman: 费曼模式
- /assessment/interview: 面试模式
- /my-learning: 我的学习（计划/复习/统计）
- /onboarding: 个人画像设置

## 停留在当前页面
- NONE: 不跳转

请以JSON格式返回决策结果。
"""


class GuideAgent(BaseAgent):
    name = "guide"
    description = "AI引导决策引擎"

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        decision_context = kwargs.get("decision_context", {})
        event_type = kwargs.get("event_type", "step_enter")

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": self._build_prompt(decision_context, event_type)},
        ]

        try:
            result = await self._call_llm_json(messages, temperature=0.4)
            return self._normalize_decision(result, decision_context)
        except Exception as e:
            logger.error(f"GuideAgent LLM call failed: {e}")
            return self._fallback_decision(decision_context)

    async def generate_reminder(self, context: AgentContext, step: str, elapsed_minutes: float, reminder_count: int) -> dict:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"""用户在 "{step}" 步骤已停留 {elapsed_minutes:.1f} 分钟，已催促 {reminder_count} 次。

请生成催促话术。要求：
- 第1次: 友好询问（"看完了嗎？"）
- 第2次: 关心提醒（"时间不早了"）
- 第3次: 给出选择（继续/跳过/休息）
- 第4次+: 尊重用户意愿，建议跳过

以JSON返回: {{"guide_message": "催促话术", "action": "REMIND/ASK_USER/SKIP"}}"""},
        ]

        try:
            result = await self._call_llm_json(messages, temperature=0.5)
            return result
        except Exception:
            if reminder_count >= 3:
                return {"guide_message": "看起来你现在有点忙，要继续还是先跳过？", "action": "ASK_USER"}
            return {"guide_message": "还在看吗？有什么问题可以随时问我~", "action": "REMIND"}

    async def generate_completion_response(self, context: AgentContext, step: str, completion_data: dict) -> dict:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"""用户完成了 "{step}" 步骤。

完成数据: {json.dumps(completion_data, ensure_ascii=False)}

请生成：
1. 对完成情况的评价（根据数据判断用户掌握程度）
2. 过渡语（自然引出下一步）
3. 下一步的引导（告诉用户该做什么、跳转哪里）

以JSON返回: {{"guide_message": "评价+过渡+引导(HTML格式)", "next_step": "下一步骤名", "target_page": "页面路由", "action_hint": {{"selector": "CSS选择器", "message": "操作提示"}}}}"""},
        ]

        try:
            result = await self._call_llm_json(messages, temperature=0.5)
            return result
        except Exception:
            return {
                "guide_message": "好的，这一步完成了！继续下一步吧~",
                "next_step": "",
                "target_page": "NONE",
                "action_hint": None,
            }

    def _build_prompt(self, ctx: dict, event_type: str) -> str:
        parts = [f"## 事件类型: {event_type}\n"]

        # User profile
        up = ctx.get("user_profile", {})
        if up:
            ls = up.get("learning_status", {})
            parts.append(f"## 用户画像")
            parts.append(f"- 角色: {ls.get('role', '未知')}, 水平: {ls.get('level', '未知')}")
            parts.append(f"- 目标: {ls.get('goal', '未知')}")
            parts.append(f"- 痛点: {up.get('pain_points', [])}")
            parts.append(f"- 偏好: {up.get('preferences', {})}")
            parts.append(f"- 时间安排: {up.get('schedule', {})}")

        # Current state
        parts.append(f"\n## 当前状态")
        parts.append(f"- 步骤: {ctx.get('current_step')}, 状态: {ctx.get('step_status')}")
        parts.append(f"- 已完成: {ctx.get('completed_steps', 0)}/{ctx.get('total_steps', 11)}")
        parts.append(f"- 本次已学习: {ctx.get('session_duration_minutes', 0)} 分钟")
        parts.append(f"- 催促次数: {ctx.get('reminder_count', 0)}")

        # KB
        kb = ctx.get("kb_summary", {})
        if kb:
            parts.append(f"\n## 知识库")
            parts.append(f"- 总节点: {kb.get('total_nodes', 0)}")
            parts.append(f"- 状态分布: {kb.get('statuses', {})}")

        # Learning path
        lp = ctx.get("learning_path", {})
        if lp:
            parts.append(f"\n## 学习路径")
            parts.append(f"- 有路径: {lp.get('has_path', False)}")
            if lp.get("has_path"):
                parts.append(f"- 目标: {lp.get('completed_goals', 0)}/{lp.get('total_goals', 0)}")

        # Assessments
        assessments = ctx.get("recent_assessments", [])
        if assessments:
            parts.append(f"\n## 最近考核")
            for a in assessments[:3]:
                parts.append(f"- {a.get('mode')}: {a.get('score')}分")

        # Notes
        notes = ctx.get("recent_notes", [])
        if notes:
            parts.append(f"\n## 最近笔记 ({len(notes)}篇)")
            for n in notes[:2]:
                parts.append(f"- {n.get('content', '')[:80]}...")

        # Behavior signals
        signals = ctx.get("behavior_signals", {})
        if signals:
            parts.append(f"\n## 行为信号")
            parts.append(f"- 页面访问: {signals.get('page_view', False)}")
            parts.append(f"- 停留时间: {signals.get('time_on_page', 0)}秒")
            parts.append(f"- 滚动深度: {signals.get('scroll_depth', 0)}%")
            parts.append(f"- 交互次数: {signals.get('interactions', 0)}")
            parts.append(f"- 卡片浏览: {signals.get('cards_viewed', 0)}")
            parts.append(f"- 提问: {signals.get('questions_asked', 0)}")
            parts.append(f"- 笔记: {signals.get('notes_written', 0)}")
            parts.append(f"- 完成: {signals.get('goal_completed', False)}")

        # Time context
        parts.append(f"\n## 时间上下文")
        parts.append(f"- 当前时间: {ctx.get('current_hour', '?')}点")
        parts.append(f"- 周末: {ctx.get('is_weekend', False)}")
        parts.append(f"- 近期学习次数: {ctx.get('recent_study_count', 0)}")

        # Decision prompt
        parts.append(f"\n## 请决策")
        parts.append(f"根据以上完整信息，决定下一步应该做什么。")
        parts.append(f"返回JSON格式:")
        parts.append(f'''{{
  "action": "操作类型",
  "guide_message": "给用户的引导话术(HTML格式，简短友好)",
  "target_page": "跳转路由或NONE",
  "action_hint": {{"selector": "CSS选择器或null", "message": "操作提示文字"}},
  "estimated_duration": 预计耗时分钟,
  "priority": "high/medium/low",
  "api_call": {{
    "endpoint": "要调用的后端API路径，如 /api/kb/KB_ID/nodes 或 /api/assessment/quiz/generate 或 NONE",
    "method": "POST/GET/PUT",
    "params": {{"key": "value"}},
    "body": {{"key": "value"}}
  }},
  "next_step": "下一步骤名称"
}}''')
        parts.append(f"""
可选的 api_call.endpoint 和对应参数:
- /api/kb/{{kb_id}}/ai/generate  POST  body: {{"topic": "主题名"}}
- /api/kb/{{kb_id}}/nodes  POST  body: {{"title":"标题","content":"内容","importance":3,"difficulty":3,"tags":["标签"]}}
- /api/kb/nodes/{{node_id}}  PUT  body: {{"content":"补充内容","title":"新标题"}}
- /api/learning-path/generate  POST  body: {{"kbId":"知识库ID"}}
- /api/learning-path/goals/{{goalId}}/complete  POST
- /api/learning-path/goals/{{goalId}}/qa  POST  body: {{"message":"问题","history":[]}}
- /api/assessment/quiz/generate  POST  body: {{"kbId":"知识库ID","difficulty":"medium","count":5}}
- /api/assessment/chat/start  POST  body: {{"kbId":"知识库ID","mode":"feynman"}}
- /api/companion/start  POST  body: {{"kbId":"知识库ID"}}

如果当前不需要调用API，endpoint设为 "NONE"。
""")

        return "\n".join(parts)

    def _normalize_decision(self, result: dict, ctx: dict) -> dict:
        api_call = result.get("api_call")
        if api_call and isinstance(api_call, dict):
            endpoint = api_call.get("endpoint", "NONE")
            # Replace KB_ID placeholder with actual kb_id from context
            kb_id = ctx.get("kb_summary", {}).get("kb_id") or ""
            if kb_id and "KB_ID" in endpoint:
                endpoint = endpoint.replace("KB_ID", kb_id)
            api_call["endpoint"] = endpoint
        else:
            api_call = None

        return {
            "action": result.get("action", "WAIT"),
            "guide_message": result.get("guide_message", "请稍候..."),
            "target_page": result.get("target_page", "NONE"),
            "action_hint": result.get("action_hint"),
            "estimated_duration": result.get("estimated_duration", 5),
            "priority": result.get("priority", "medium"),
            "reasoning": result.get("reasoning", ""),
            "next_step": result.get("next_step", ""),
            "api_call": api_call,
        }

    def _fallback_decision(self, ctx: dict) -> dict:
        step = ctx.get("current_step", "INIT")
        return {
            "action": "WAIT",
            "guide_message": "请稍候，我正在准备...",
            "target_page": "NONE",
            "action_hint": None,
            "estimated_duration": 5,
            "priority": "medium",
            "reasoning": "LLM fallback",
            "next_step": "",
        }
