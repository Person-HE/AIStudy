"""
AIStudy 全量 AI 功能测试脚本 (修正版)
测试所有8个AI Agent的每一个功能，以及LLM Core的所有API
输出每个AI功能正常调用的返回结果
"""
import asyncio
import json
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.llm import call_llm, call_llm_json, get_llm, PRIMARY_MODEL, FALLBACK_MODEL
from app.agents.shared.context import AgentContext, context_to_text
from app.agents.teacher import TeacherAgent
from app.agents.examiner import ExaminerAgent
from app.agents.planner import PlannerAgent
from app.agents.companion import CompanionAgent
from app.agents.healer import HealerAgent
from app.agents.reviewer import ReviewerAgent
from app.agents.parser import ParserAgent
from app.agents.orchestrator import Orchestrator

results = []


def make_test_context():
    return AgentContext(
        user_profile={"level": "beginner", "goal": "学习Python基础", "name": "测试用户"},
        kb_nodes=[
            {
                "id": "node-1",
                "title": "Python变量与数据类型",
                "content": "Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。",
                "importance": 5,
                "difficulty": 2,
                "status": "learning",
                "tags": ["Python", "基础"],
            },
            {
                "id": "node-2",
                "title": "Python条件语句",
                "content": "Python使用if/elif/else进行条件判断，使用缩进表示代码块。条件表达式不需要括号。",
                "importance": 4,
                "difficulty": 3,
                "status": "new",
                "tags": ["Python", "控制流"],
            },
        ],
        current_node={
            "id": "node-1",
            "title": "Python变量与数据类型",
            "content": "Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。",
            "importance": 5,
            "difficulty": 2,
            "status": "learning",
            "tags": ["Python", "基础"],
        },
        learning_history=[
            {"node_id": "node-1", "status": "learning", "time_spent": 120},
        ],
        assessment_history=[
            {"mode": "quiz", "score": 70, "difficulty": "medium", "details": "2/3 correct"},
        ],
        qa_history=[],
        behavior_summary={"action_counts": {"view_node": 5, "answer_question": 3, "complete_goal": 1}},
        rag_context=[],
        companion_state=None,
    )


def record(name, passed, detail="", duration=0, response_data=None):
    entry = {
        "name": name,
        "passed": passed,
        "detail": str(detail)[:500],
        "duration": round(duration, 2),
    }
    if response_data is not None:
        entry["response_data"] = response_data
    results.append(entry)
    status = "PASS" if passed else "FAIL"
    print(f"\n  [{status}] {name} ({duration:.2f}s)")
    if response_data is not None:
        print(f"      响应数据: {json.dumps(response_data, ensure_ascii=False, indent=2)[:1000]}")
    elif detail:
        print(f"      详情: {str(detail)[:300]}")


# ============================================================
# 1. LLM Core 基础调用测试
# ============================================================
async def test_1_llm_core():
    print("\n" + "=" * 70)
    print("  1. LLM Core 基础调用测试 (Agnes AI - agnes-2.0-flash)")
    print("=" * 70)

    # 1.1 get_llm - 获取Agent模型配置
    t0 = time.time()
    try:
        model = await get_llm("teacher")
        record("1.1 get_llm(teacher)", model == PRIMARY_MODEL, f"model={model}", time.time() - t0,
               {"model": model, "primary": PRIMARY_MODEL})
    except Exception as e:
        record("1.1 get_llm(teacher)", False, str(e), time.time() - t0)

    # 1.2 get_llm - 所有Agent模型
    t0 = time.time()
    try:
        agents = ["orchestrator", "parser", "planner", "teacher", "examiner", "healer", "reviewer", "companion"]
        agent_models = {}
        for agent in agents:
            agent_models[agent] = await get_llm(agent)
        all_ok = all(v == PRIMARY_MODEL for v in agent_models.values())
        record("1.2 get_llm(所有Agent)", all_ok, f"models={agent_models}", time.time() - t0,
               {"agent_models": agent_models})
    except Exception as e:
        record("1.2 get_llm(所有Agent)", False, str(e), time.time() - t0)

    # 1.3 call_llm - 基础对话
    t0 = time.time()
    try:
        reply = await call_llm(
            PRIMARY_MODEL,
            [{"role": "user", "content": "请用一句话解释什么是Python变量"}],
            temperature=0.3,
            max_tokens=200,
        )
        record("1.3 call_llm(基础对话)", bool(reply and len(reply) > 5),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"model": PRIMARY_MODEL, "reply": reply})
    except Exception as e:
        record("1.3 call_llm(基础对话)", False, str(e), time.time() - t0)

    # 1.4 call_llm - System + User 双角色
    t0 = time.time()
    try:
        reply = await call_llm(
            PRIMARY_MODEL,
            [
                {"role": "system", "content": "你是一个Python编程专家，用简洁的语言回答。"},
                {"role": "user", "content": "Python的list和tuple有什么区别？"},
            ],
            temperature=0.3,
            max_tokens=300,
        )
        record("1.4 call_llm(双角色对话)", bool(reply and len(reply) > 5),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"model": PRIMARY_MODEL, "system": "Python编程专家", "reply": reply})
    except Exception as e:
        record("1.4 call_llm(双角色对话)", False, str(e), time.time() - t0)

    # 1.5 call_llm_json - JSON输出
    t0 = time.time()
    try:
        result = await call_llm_json(
            PRIMARY_MODEL,
            [
                {"role": "system", "content": "你是一个JSON生成器，只返回合法JSON，不要包含任何其他文字。"},
                {"role": "user", "content": '返回一个JSON: {"language": "Python", "version": "3.11", "features": ["简单", "强大", "可读性高"]}'},
            ],
            temperature=0.1,
        )
        is_valid = isinstance(result, dict) and "language" in result
        record("1.5 call_llm_json(JSON解析)", is_valid,
               f"结果类型: {type(result).__name__}", time.time() - t0,
               {"model": PRIMARY_MODEL, "parsed_json": result})
    except Exception as e:
        record("1.5 call_llm_json(JSON解析)", False, str(e), time.time() - t0)

    # 1.6 call_llm - 多轮对话上下文
    t0 = time.time()
    try:
        reply = await call_llm(
            PRIMARY_MODEL,
            [
                {"role": "user", "content": "我在学Python"},
                {"role": "assistant", "content": "好的，Python是一门很棒的语言！"},
                {"role": "user", "content": "list怎么排序？"},
            ],
            temperature=0.3,
            max_tokens=300,
        )
        record("1.6 call_llm(多轮对话)", bool(reply and len(reply) > 5),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"model": PRIMARY_MODEL, "context_turns": 3, "reply": reply})
    except Exception as e:
        record("1.6 call_llm(多轮对话)", False, str(e), time.time() - t0)


# ============================================================
# 2. Parser Agent (知识架构师)
# ============================================================
async def test_2_parser_agent():
    print("\n" + "=" * 70)
    print("  2. Parser Agent 测试 (知识架构师)")
    print("=" * 70)
    ctx = make_test_context()
    parser = ParserAgent()

    # 2.1 generate - 根据主题生成知识节点
    t0 = time.time()
    try:
        result = await parser.execute(ctx, task="generate", topic="Python面向对象编程", kb_id="kb-test-001")
        nodes = result.get("nodes", [])
        record("2.1 Parser.generate(主题生成)", len(nodes) > 0,
               f"生成{len(nodes)}个节点", time.time() - t0,
               {"topic": "Python面向对象编程", "nodes_count": len(nodes),
                "nodes": nodes[:3] if nodes else []})
    except Exception as e:
        record("2.1 Parser.generate(主题生成)", False, str(e), time.time() - t0)

    # 2.2 parse - 解析文档内容为知识节点
    t0 = time.time()
    try:
        result = await parser.execute(
            ctx, task="parse",
            document_content="Python函数：def关键字定义函数，支持默认参数、可变参数*args和**kwargs。lambda表达式用于创建匿名函数。装饰器是修改函数行为的高级特性。",
        )
        nodes = result.get("nodes", [])
        record("2.2 Parser.parse(文档解析)", len(nodes) > 0,
               f"解析出{len(nodes)}个节点", time.time() - t0,
               {"content_preview": "Python函数...", "nodes_count": len(nodes),
                "nodes": nodes[:3] if nodes else []})
    except Exception as e:
        record("2.2 Parser.parse(文档解析)", False, str(e), time.time() - t0)


# ============================================================
# 3. Planner Agent (学习规划师)
# ============================================================
async def test_3_planner_agent():
    print("\n" + "=" * 70)
    print("  3. Planner Agent 测试 (学习规划师)")
    print("=" * 70)
    ctx = make_test_context()
    planner = PlannerAgent()

    # 3.1 generate_path - 生成学习路径
    t0 = time.time()
    try:
        result = await planner.execute(ctx, task="generate_path", kb_id="kb-test-001")
        has_docs = bool(result.get("documents"))
        record("3.1 Planner.generate_path(学习路径)", has_docs,
               f"路径标题: {result.get('title', 'N/A')}", time.time() - t0,
               {"kb_id": "kb-test-001", "result": result})
    except Exception as e:
        record("3.1 Planner.generate_path(学习路径)", False, str(e), time.time() - t0)

    # 3.2 generate_goals - 生成微粒化目标
    t0 = time.time()
    try:
        result = await planner.execute(
            ctx, task="generate_goals",
            document_id="node-1",
            document_title="Python变量与数据类型",
        )
        goals = result.get("goals", [])
        record("3.2 Planner.generate_goals(微粒化目标)", len(goals) > 0,
               f"生成{len(goals)}个目标", time.time() - t0,
               {"document_id": "node-1", "goals": goals})
    except Exception as e:
        record("3.2 Planner.generate_goals(微粒化目标)", False, str(e), time.time() - t0)

    # 3.3 daily_plan - 生成每日学习计划
    t0 = time.time()
    try:
        result = await planner.execute(ctx, task="daily_plan", kb_id="kb-test-001")
        record("3.3 Planner.daily_plan(每日计划)", bool(result),
               f"消息: {result.get('message', 'N/A')[:100]}", time.time() - t0,
               {"kb_id": "kb-test-001", "result": result})
    except Exception as e:
        record("3.3 Planner.daily_plan(每日计划)", False, str(e), time.time() - t0)


# ============================================================
# 4. Teacher Agent (教学导师)
# ============================================================
async def test_4_teacher_agent():
    print("\n" + "=" * 70)
    print("  4. Teacher Agent 测试 (教学导师)")
    print("=" * 70)
    ctx = make_test_context()
    teacher = TeacherAgent()

    # 4.1 generate_cards - 生成学习卡片
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx, task="generate_cards",
            goal_id="node-1",
            goal_title="Python变量与数据类型",
            node_content="Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。",
        )
        cards = result.get("cards", [])
        card_types = [c.get("type", "?") for c in cards]
        record("4.1 Teacher.generate_cards(学习卡片)", len(cards) > 0,
               f"生成{len(cards)}张卡片, 类型: {card_types}", time.time() - t0,
               {"cards_count": len(cards), "card_types": card_types,
                "first_card": cards[0] if cards else None})
    except Exception as e:
        record("4.1 Teacher.generate_cards(学习卡片)", False, str(e), time.time() - t0)

    # 4.2 answer_question - 智能答疑
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx, task="qa",
            question="Python中list和dict有什么区别？",
            goal_id="node-1",
            history=[],
        )
        reply = result.get("reply", "")
        record("4.2 Teacher.answer_question(智能答疑)", bool(reply and len(reply) > 10),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"question": "Python中list和dict有什么区别？", "reply": reply})
    except Exception as e:
        record("4.2 Teacher.answer_question(智能答疑)", False, str(e), time.time() - t0)

    # 4.3 answer_question - 带历史对话的答疑
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx, task="qa",
            question="那set呢？",
            goal_id="node-1",
            history=[
                {"role": "user", "content": "Python中list和dict有什么区别？"},
                {"role": "assistant", "content": "list是有序序列，dict是键值对映射。"},
            ],
        )
        reply = result.get("reply", "")
        record("4.3 Teacher.answer_question(带历史)", bool(reply and len(reply) > 10),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"question": "那set呢？", "history_turns": 2, "reply": reply})
    except Exception as e:
        record("4.3 Teacher.answer_question(带历史)", False, str(e), time.time() - t0)

    # 4.4 generate_blind_box_hook - 盲盒钩子文案
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx, task="blind_box_hook",
            title="Python变量与数据类型",
        )
        hook = result.get("hook", "")
        record("4.4 Teacher.generate_blind_box_hook(盲盒钩子)", bool(hook),
               f"钩子: {hook[:100]}", time.time() - t0,
               {"title": "Python变量与数据类型", "hook": hook})
    except Exception as e:
        record("4.4 Teacher.generate_blind_box_hook(盲盒钩子)", False, str(e), time.time() - t0)


# ============================================================
# 5. Examiner Agent (考核官)
# ============================================================
async def test_5_examiner_agent():
    print("\n" + "=" * 70)
    print("  5. Examiner Agent 测试 (考核官)")
    print("=" * 70)
    ctx = make_test_context()
    examiner = ExaminerAgent()

    # 5.1 generate_quiz - 生成测验题目
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="generate_quiz",
            document_ids=["node-1"],
            difficulty_level="medium",
            question_count=3,
        )
        questions = result.get("questions", [])
        session_id = result.get("sessionId", "")
        record("5.1 Examiner.generate_quiz(生成测验)", len(questions) > 0 and bool(session_id),
               f"生成{len(questions)}道题, sessionId={session_id[:16]}...", time.time() - t0,
               {"questions_count": len(questions), "sessionId": session_id,
                "totalTimeLimit": result.get("totalTimeLimit"),
                "questions_sample": questions[:2] if questions else []})
    except Exception as e:
        record("5.1 Examiner.generate_quiz(生成测验)", False, str(e), time.time() - t0)

    # 5.2 verify_answer - 验证答案
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="verify_answer",
            question_id="q_1",
            user_answer=["Python是动态类型语言"],
        )
        record("5.2 Examiner.verify_answer(验证答案)", result.get("isCorrect") is not None,
               f"正确: {result.get('isCorrect')}", time.time() - t0,
               {"question_id": "q_1", "user_answer": ["Python是动态类型语言"],
                "isCorrect": result.get("isCorrect"),
                "correctAnswer": result.get("correctAnswer", []),
                "explanation": result.get("explanation", "")})
    except Exception as e:
        record("5.2 Examiner.verify_answer(验证答案)", False, str(e), time.time() - t0)

    # 5.3 submit_quiz - 提交测验
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="submit_quiz",
            session_id="test-quiz-session",
            answers=[{"questionId": "q_1", "answer": ["A"]}, {"questionId": "q_2", "answer": ["B"]}],
        )
        record("5.3 Examiner.submit_quiz(提交测验)", result.get("score") is not None,
               f"得分: {result.get('score')}", time.time() - t0,
               {"session_id": "test-quiz-session", "score": result.get("score"),
                "summary": result.get("summary", ""),
                "correctCount": result.get("correctCount", 0),
                "totalCount": result.get("totalCount", 0)})
    except Exception as e:
        record("5.3 Examiner.submit_quiz(提交测验)", False, str(e), time.time() - t0)

    # 5.4 start_chat(feynman) - 费曼学习法对话
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="start_chat",
            mode="feynman",
            document_ids=["node-1"],
            difficulty_level="easy",
        )
        msg = result.get("initialMessage", "")
        record("5.4 Examiner.start_chat(feynman)", bool(msg),
               f"开场白: {msg[:100]}", time.time() - t0,
               {"mode": "feynman", "sessionId": result.get("sessionId", ""),
                "initialMessage": msg,
                "timeLimitPerTurn": result.get("timeLimitPerTurn")})
    except Exception as e:
        record("5.4 Examiner.start_chat(feynman)", False, str(e), time.time() - t0)

    # 5.5 start_chat(interview) - 面试对话
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="start_chat",
            mode="interview",
            document_ids=["node-1"],
            difficulty_level="medium",
        )
        msg = result.get("initialMessage", "")
        record("5.5 Examiner.start_chat(interview)", bool(msg),
               f"开场白: {msg[:100]}", time.time() - t0,
               {"mode": "interview", "sessionId": result.get("sessionId", ""),
                "initialMessage": msg,
                "timeLimitPerTurn": result.get("timeLimitPerTurn")})
    except Exception as e:
        record("5.5 Examiner.start_chat(interview)", False, str(e), time.time() - t0)

    # 5.6 chat_message - 对话消息
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="chat_message",
            session_id="test-session-123",
            message="Python变量不需要声明类型，直接赋值就行，比如 x = 10",
        )
        reply = result.get("reply", "")
        record("5.6 Examiner.chat_message(对话消息)", bool(reply),
               f"回复: {reply[:100]}", time.time() - t0,
               {"message": "Python变量不需要声明类型...", "reply": reply,
                "suggestEnd": result.get("suggestEnd")})
    except Exception as e:
        record("5.6 Examiner.chat_message(对话消息)", False, str(e), time.time() - t0)

    # 5.7 end_chat - 结束对话并生成报告
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="end_chat",
            session_id="test-session-123",
        )
        score = result.get("score", None)
        record("5.7 Examiner.end_chat(对话报告)", score is not None,
               f"得分: {score}", time.time() - t0,
               {"sessionId": "test-session-123", "score": score,
                "summary": result.get("summary", ""),
                "strengths": result.get("strengths", []),
                "weaknesses": result.get("weaknesses", []),
                "detailedAnalysis": result.get("detailedAnalysis", ""),
                "suggestedReviewNodes": result.get("suggestedReviewNodes", [])})
    except Exception as e:
        record("5.7 Examiner.end_chat(对话报告)", False, str(e), time.time() - t0)


# ============================================================
# 6. Healer Agent (补缺师)
# ============================================================
async def test_6_healer_agent():
    print("\n" + "=" * 70)
    print("  6. Healer Agent 测试 (补缺师)")
    print("=" * 70)
    ctx = make_test_context()
    healer = HealerAgent()

    # 6.1 generate_gap_content - 分析薄弱点并生成补充材料
    t0 = time.time()
    try:
        result = await healer.execute(
            ctx,
            assessment_results={
                "score": 60,
                "wrong_questions": ["q_1", "q_3"],
                "weak_areas": ["变量类型", "条件判断"],
            },
        )
        gap_nodes = result.get("gap_nodes", [])
        record("6.1 Healer.generate_gap_content(补缺)", len(gap_nodes) >= 0,
               f"生成{len(gap_nodes)}个补缺节点", time.time() - t0,
               {"assessment_score": 60, "weak_areas": ["变量类型", "条件判断"],
                "gap_nodes_count": len(gap_nodes),
                "gap_nodes": gap_nodes[:3] if gap_nodes else []})
    except Exception as e:
        record("6.1 Healer.generate_gap_content(补缺)", False, str(e), time.time() - t0)


# ============================================================
# 7. Reviewer Agent (审查官)
# ============================================================
async def test_7_reviewer_agent():
    print("\n" + "=" * 70)
    print("  7. Reviewer Agent 测试 (审查官)")
    print("=" * 70)
    ctx = make_test_context()
    reviewer = ReviewerAgent()

    # 7.1 review_note - 审查用户笔记
    t0 = time.time()
    try:
        result = await reviewer.execute(
            ctx, task="review_note",
            note_content="Python变量不需要声明类型，赋值即创建。数据类型有int, float, str, bool, list, dict等。list有序可重复，dict键值对映射。",
            node_content="Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。",
        )
        record("7.1 Reviewer.review_note(笔记审查)", result.get("isAdequate") is not None,
               f"合格: {result.get('isAdequate')}", time.time() - t0,
               {"note_preview": "Python变量不需要声明类型...",
                "isAdequate": result.get("isAdequate"),
                "feedback": result.get("feedback", "")})
    except Exception as e:
        record("7.1 Reviewer.review_note(笔记审查)", False, str(e), time.time() - t0)

    # 7.2 summarize - 总结学习历程
    t0 = time.time()
    try:
        result = await reviewer.execute(ctx, task="summarize", kb_id="kb-test-001")
        record("7.2 Reviewer.summarize(学习总结)", bool(result.get("summary")),
               f"总结长度: {len(result.get('summary', ''))}", time.time() - t0,
               {"kb_id": "kb-test-001",
                "summary": result.get("summary", ""),
                "keyGrowthPoints": result.get("keyGrowthPoints", []),
                "areasForImprovement": result.get("areasForImprovement", []),
                "nextSteps": result.get("nextSteps", [])})
    except Exception as e:
        record("7.2 Reviewer.summarize(学习总结)", False, str(e), time.time() - t0)

    # 7.3 kb_summary - 知识库全局摘要
    t0 = time.time()
    try:
        result = await reviewer.execute(
            ctx, task="kb_summary",
            kb_content="Python变量与数据类型：int, float, str, bool, list, dict。条件语句：if/elif/else。",
        )
        record("7.3 Reviewer.kb_summary(知识库摘要)", bool(result),
               f"摘要: {result.get('summary', 'N/A')[:100]}", time.time() - t0,
               {"result": result})
    except Exception as e:
        record("7.3 Reviewer.kb_summary(知识库摘要)", False, str(e), time.time() - t0)


# ============================================================
# 8. Companion Agent (伴学伙伴)
# ============================================================
async def test_8_companion_agent():
    print("\n" + "=" * 70)
    print("  8. Companion Agent 测试 (伴学伙伴)")
    print("=" * 70)
    companion = CompanionAgent()

    # 8.1 正常学习状态反馈
    t0 = time.time()
    try:
        ctx = make_test_context()
        result = await companion.execute(ctx, action_type="complete_goal", combo=0)
        record("8.1 Companion(正常学习)", bool(result.get("message")),
               f"消息: {result.get('message', '')[:100]}", time.time() - t0,
               {"action_type": "complete_goal", "combo": 0,
                "type": result.get("type", ""),
                "message": result.get("message", ""),
                "tone": result.get("tone", ""),
                "actions": result.get("actions", [])})
    except Exception as e:
        record("8.1 Companion(正常学习)", False, str(e), time.time() - t0)

    # 8.2 连击状态反馈
    t0 = time.time()
    try:
        ctx = make_test_context()
        result = await companion.execute(ctx, action_type="answer_correct", combo=5)
        record("8.2 Companion(连击状态)", bool(result.get("message")),
               f"消息: {result.get('message', '')[:100]}", time.time() - t0,
               {"action_type": "answer_correct", "combo": 5,
                "type": result.get("type", ""),
                "message": result.get("message", ""),
                "tone": result.get("tone", ""),
                "actions": result.get("actions", [])})
    except Exception as e:
        record("8.2 Companion(连击状态)", False, str(e), time.time() - t0)

    # 8.3 detect_state - 状态检测
    t0 = time.time()
    try:
        state = await companion.detect_state([], combo=3)
        record("8.3 Companion.detect_state(连击检测)", state == "STREAK",
               f"检测状态: {state}", time.time() - t0,
               {"combo": 3, "detected_state": state})
    except Exception as e:
        record("8.3 Companion.detect_state(连击检测)", False, str(e), time.time() - t0)

    # 8.4 detect_state - 正常状态
    t0 = time.time()
    try:
        state = await companion.detect_state([], combo=0)
        record("8.4 Companion.detect_state(正常状态)", state == "normal",
               f"检测状态: {state}", time.time() - t0,
               {"combo": 0, "detected_state": state})
    except Exception as e:
        record("8.4 Companion.detect_state(正常状态)", False, str(e), time.time() - t0)


# ============================================================
# 9. Orchestrator 编排测试
# ============================================================
async def test_9_orchestrator():
    print("\n" + "=" * 70)
    print("  9. Orchestrator 编排测试 (全流程)")
    print("=" * 70)
    orchestrator = Orchestrator()

    # 9.1 planning step
    t0 = time.time()
    try:
        state = {"status": "PLANNING", "kb_id": "kb-test-001", "_db": None}
        result = await orchestrator.run_step(state)
        record("9.1 Orchestrator(planning)", True,
               f"状态: {result.get('status')}", time.time() - t0,
               {"input_status": "PLANNING", "output_status": result.get("status"),
                "has_learning_path": bool(result.get("learning_path")),
                "learning_path": result.get("learning_path")})
    except Exception as e:
        record("9.1 Orchestrator(planning)", False, str(e), time.time() - t0)

    # 9.2 advance - 状态推进
    t0 = time.time()
    try:
        state = {"status": "PLANNING", "kb_id": "kb-test-001", "_db": None}
        result = await orchestrator.advance(state)
        record("9.2 Orchestrator.advance(状态推进)", True,
               f"推进后状态: {result.get('status')}", time.time() - t0,
               {"before": "PLANNING", "after": result.get("status")})
    except Exception as e:
        record("9.2 Orchestrator.advance(状态推进)", False, str(e), time.time() - t0)


# ============================================================
# 10. context_to_text 测试
# ============================================================
async def test_10_context_utils():
    print("\n" + "=" * 70)
    print("  10. Context Utils 测试 (上下文工具)")
    print("=" * 70)

    # 10.1 context_to_text
    t0 = time.time()
    try:
        ctx = make_test_context()
        text = context_to_text(ctx)
        record("10.1 context_to_text", bool(text and len(text) > 50),
               f"文本长度: {len(text)}", time.time() - t0,
               {"text_length": len(text), "preview": text[:300]})
    except Exception as e:
        record("10.1 context_to_text", False, str(e), time.time() - t0)


# ============================================================
# Main
# ============================================================
async def main():
    print("=" * 70)
    print("  MOJI AI Study - 全量 AI 功能测试 (修正版)")
    print("  测试所有8个AI Agent的每一个功能 + LLM Core API")
    print("=" * 70)
    print(f"  LLM Provider: Agnes AI (OpenAI compatible)")
    print(f"  Primary Model: {PRIMARY_MODEL}")
    print(f"  Fallback Model: {FALLBACK_MODEL}")
    print(f"  Base URL: https://api.agnes-ai.com/api/v1")

    total_start = time.time()

    await test_1_llm_core()
    await test_2_parser_agent()
    await test_3_planner_agent()
    await test_4_teacher_agent()
    await test_5_examiner_agent()
    await test_6_healer_agent()
    await test_7_reviewer_agent()
    await test_8_companion_agent()
    await test_9_orchestrator()
    await test_10_context_utils()

    total_time = time.time() - total_start

    print("\n" + "=" * 70)
    print("  测试结果汇总")
    print("=" * 70)

    passed = sum(1 for r in results if r["passed"])
    failed = sum(1 for r in results if not r["passed"])

    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['name']} ({r['duration']}s)")
        if not r["passed"]:
            print(f"         错误: {r['detail'][:200]}")

    print(f"\n  总计: {len(results)} 项 | 通过: {passed} | 失败: {failed} | 总耗时: {total_time:.2f}s")
    print(f"  通过率: {passed}/{len(results)} ({passed/len(results)*100:.1f}%)")

    output_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_full_test_results.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump({
            "summary": {
                "total": len(results),
                "passed": passed,
                "failed": failed,
                "pass_rate": f"{passed/len(results)*100:.1f}%",
                "total_time": round(total_time, 2),
                "llm_provider": "Agnes AI",
                "model": PRIMARY_MODEL,
            },
            "results": results,
        }, f, ensure_ascii=False, indent=2)
    print(f"\n  结果已保存到: {output_file}")


if __name__ == "__main__":
    asyncio.run(main())
