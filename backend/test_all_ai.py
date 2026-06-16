"""
AIStudy 全量 AI 功能测试脚本
测试所有接入AI的功能和API，输出返回响应数据
"""
import asyncio
import json
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.llm import call_llm, call_llm_json, get_llm, PRIMARY_MODEL
from app.agents.shared.context import AgentContext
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
            {"id": "node-1", "title": "Python变量与数据类型",
             "content": "Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。"},
            {"id": "node-2", "title": "Python条件语句",
             "content": "Python使用if/elif/else进行条件判断，使用缩进表示代码块。"},
        ],
        current_node={"id": "node-1", "title": "Python变量与数据类型"},
        learning_history=[],
        assessment_history=[],
        qa_history=[],
        behavior_summary={"streak": 3, "total_time": 120},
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
        print(f"      响应数据: {json.dumps(response_data, ensure_ascii=False, indent=2)[:800]}")
    elif detail:
        print(f"      详情: {str(detail)[:300]}")


async def test_1_llm_core():
    print("\n" + "=" * 70)
    print("  1. LLM Core 基础调用测试 (Agnes AI - agnes-2.0-flash)")
    print("=" * 70)

    # Test 1.1: get_llm
    t0 = time.time()
    try:
        model = await get_llm("teacher")
        record("1.1 get_llm(teacher)", model == PRIMARY_MODEL, f"model={model}", time.time() - t0,
               {"model": model, "primary": PRIMARY_MODEL})
    except Exception as e:
        record("1.1 get_llm(teacher)", False, str(e), time.time() - t0)

    # Test 1.2: call_llm - 基础对话
    t0 = time.time()
    try:
        reply = await call_llm(
            PRIMARY_MODEL,
            [{"role": "user", "content": "请用一句话解释什么是Python变量"}],
            temperature=0.3,
            max_tokens=200,
        )
        record("1.2 call_llm(基础对话)", bool(reply and len(reply) > 5),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"model": PRIMARY_MODEL, "reply": reply})
    except Exception as e:
        record("1.2 call_llm(基础对话)", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 1.3: call_llm - System + User 双角色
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
        record("1.3 call_llm(双角色对话)", bool(reply and len(reply) > 5),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"model": PRIMARY_MODEL, "system": "Python编程专家", "reply": reply})
    except Exception as e:
        record("1.3 call_llm(双角色对话)", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 1.4: call_llm_json - JSON输出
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
        record("1.4 call_llm_json(JSON解析)", is_valid,
               f"结果类型: {type(result).__name__}", time.time() - t0,
               {"model": PRIMARY_MODEL, "parsed_json": result})
    except Exception as e:
        record("1.4 call_llm_json(JSON解析)", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 1.5: call_llm - 多轮对话上下文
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
        record("1.5 call_llm(多轮对话)", bool(reply and len(reply) > 5),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"model": PRIMARY_MODEL, "context_turns": 3, "reply": reply})
    except Exception as e:
        record("1.5 call_llm(多轮对话)", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_2_teacher_agent():
    print("\n" + "=" * 70)
    print("  2. Teacher Agent 测试 (教学导师)")
    print("=" * 70)
    ctx = make_test_context()
    teacher = TeacherAgent()

    # Test 2.1: generate_cards
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx, task="generate_cards",
            goal_id="node-1", goal_title="Python变量与数据类型",
            node_content="Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。",
        )
        cards = result.get("cards", [])
        card_types = [c.get("type", "?") for c in cards]
        record("2.1 Teacher.generate_cards", len(cards) > 0,
               f"生成{len(cards)}张卡片, 类型: {card_types}", time.time() - t0,
               {"cards_count": len(cards), "card_types": card_types,
                "first_card": cards[0] if cards else None})
    except Exception as e:
        record("2.1 Teacher.generate_cards", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 2.2: answer_question
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx, task="qa",
            question="Python中list和dict有什么区别？",
            goal_id="node-1", history=[],
        )
        reply = result.get("reply", "")
        record("2.2 Teacher.answer_question", bool(reply and len(reply) > 10),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"question": "Python中list和dict有什么区别？", "reply": reply})
    except Exception as e:
        record("2.2 Teacher.answer_question", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 2.3: answer_question 带历史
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
        record("2.3 Teacher.answer_question(带历史)", bool(reply and len(reply) > 10),
               f"回复长度: {len(reply)}", time.time() - t0,
               {"question": "那set呢？", "history_turns": 2, "reply": reply})
    except Exception as e:
        record("2.3 Teacher.answer_question(带历史)", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 2.4: generate_blind_box_hook
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx, task="blind_box_hook",
            title="Python变量与数据类型",
        )
        hook = result.get("hook", "")
        record("2.4 Teacher.generate_blind_box_hook", bool(hook),
               f"钩子: {hook[:100]}", time.time() - t0,
               {"title": "Python变量与数据类型", "hook": hook})
    except Exception as e:
        record("2.4 Teacher.generate_blind_box_hook", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_3_examiner_agent():
    print("\n" + "=" * 70)
    print("  3. Examiner Agent 测试 (考核官)")
    print("=" * 70)
    ctx = make_test_context()
    examiner = ExaminerAgent()

    # Test 3.1: generate_quiz
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="generate_quiz",
            document_ids=["node-1"], difficulty_level="medium", question_count=3,
        )
        questions = result.get("questions", [])
        session_id = result.get("sessionId", "")
        record("3.1 Examiner.generate_quiz", len(questions) > 0 and bool(session_id),
               f"生成{len(questions)}道题, sessionId={session_id[:16]}...", time.time() - t0,
               {"questions_count": len(questions), "sessionId": session_id,
                "questions": questions[:2] if questions else [],
                "totalTimeLimit": result.get("totalTimeLimit")})
    except Exception as e:
        record("3.1 Examiner.generate_quiz", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 3.2: verify_answer
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="verify_answer",
            question_id="q_1", user_answer=["Python是动态类型语言"],
        )
        record("3.2 Examiner.verify_answer", result.get("isCorrect") is not None,
               f"正确: {result.get('isCorrect')}", time.time() - t0,
               {"question_id": "q_1", "user_answer": ["Python是动态类型语言"],
                "isCorrect": result.get("isCorrect"),
                "explanation": result.get("explanation", "")})
    except Exception as e:
        record("3.2 Examiner.verify_answer", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 3.3: start_chat (Feynman mode)
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="start_chat", mode="feynman",
            document_ids=["node-1"], difficulty_level="easy",
        )
        msg = result.get("initialMessage", "")
        record("3.3 Examiner.start_chat(feynman)", bool(msg),
               f"开场白: {msg[:100]}", time.time() - t0,
               {"mode": "feynman", "sessionId": result.get("sessionId", ""),
                "initialMessage": msg})
    except Exception as e:
        record("3.3 Examiner.start_chat(feynman)", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 3.4: start_chat (Interview mode)
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="start_chat", mode="interview",
            document_ids=["node-1"], difficulty_level="medium",
        )
        msg = result.get("initialMessage", "")
        record("3.4 Examiner.start_chat(interview)", bool(msg),
               f"开场白: {msg[:100]}", time.time() - t0,
               {"mode": "interview", "sessionId": result.get("sessionId", ""),
                "initialMessage": msg})
    except Exception as e:
        record("3.4 Examiner.start_chat(interview)", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 3.5: chat_message
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="chat_message", session_id="test-session-123",
            message="Python变量不需要声明类型，直接赋值就行，比如 x = 10",
        )
        reply = result.get("reply", "")
        record("3.5 Examiner.chat_message", bool(reply),
               f"回复: {reply[:100]}", time.time() - t0,
               {"message": "Python变量不需要声明类型...", "reply": reply,
                "followUpQuestion": result.get("followUpQuestion", "")})
    except Exception as e:
        record("3.5 Examiner.chat_message", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 3.6: end_chat
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="end_chat", session_id="test-session-123",
        )
        score = result.get("score", None)
        record("3.6 Examiner.end_chat", score is not None,
               f"得分: {score}", time.time() - t0,
               {"sessionId": "test-session-123", "score": score,
                "summary": result.get("summary", ""),
                "strengths": result.get("strengths", []),
                "weaknesses": result.get("weaknesses", []),
                "suggestions": result.get("suggestions", [])})
    except Exception as e:
        record("3.6 Examiner.end_chat", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 3.7: submit_quiz
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx, task="submit_quiz", session_id="test-quiz-session",
            answers={"q_1": ["A"], "q_2": ["B", "C"]},
            time_spent=60,
        )
        record("3.7 Examiner.submit_quiz", result.get("score") is not None,
               f"得分: {result.get('score')}", time.time() - t0,
               {"session_id": "test-quiz-session", "score": result.get("score"),
                "total": result.get("total"),
                "summary": result.get("summary", ""),
                "weakAreas": result.get("weakAreas", [])})
    except Exception as e:
        record("3.7 Examiner.submit_quiz", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_4_planner_agent():
    print("\n" + "=" * 70)
    print("  4. Planner Agent 测试 (学习路径规划)")
    print("=" * 70)
    ctx = make_test_context()
    planner = PlannerAgent()

    # Test 4.1: generate_path
    t0 = time.time()
    try:
        result = await planner.execute(
            ctx, task="generate_path", kb_id="kb-test-001",
        )
        record("4.1 Planner.generate_path", bool(result),
               f"结果类型: {type(result).__name__}", time.time() - t0,
               {"kb_id": "kb-test-001", "result": result})
    except Exception as e:
        record("4.1 Planner.generate_path", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 4.2: generate_goals
    t0 = time.time()
    try:
        result = await planner.execute(
            ctx, task="generate_goals",
            document={"id": "node-1", "title": "Python变量与数据类型",
                      "content": "Python中变量不需要声明类型，直接赋值即可。"},
        )
        goals = result.get("goals", []) if isinstance(result, dict) else result
        record("4.2 Planner.generate_goals", bool(goals),
               f"生成目标数: {len(goals) if isinstance(goals, list) else 'N/A'}", time.time() - t0,
               {"document_id": "node-1", "goals": goals})
    except Exception as e:
        record("4.2 Planner.generate_goals", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 4.3: daily_plan
    t0 = time.time()
    try:
        result = await planner.execute(
            ctx, task="daily_plan", kb_id="kb-test-001",
        )
        record("4.3 Planner.daily_plan", bool(result),
               f"结果类型: {type(result).__name__}", time.time() - t0,
               {"kb_id": "kb-test-001", "result": result})
    except Exception as e:
        record("4.3 Planner.daily_plan", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_5_companion_agent():
    print("\n" + "=" * 70)
    print("  5. Companion Agent 测试 (学习伙伴)")
    print("=" * 70)
    ctx = make_test_context()
    companion = CompanionAgent()

    # Test 5.1: greet
    t0 = time.time()
    try:
        result = await companion.execute(ctx, task="greet")
        record("5.1 Companion.greet", bool(result),
               f"类型: {type(result).__name__}", time.time() - t0,
               {"response": result})
    except Exception as e:
        record("5.1 Companion.greet", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 5.2: analyze_and_respond (streak state)
    t0 = time.time()
    try:
        ctx_streak = make_test_context()
        ctx_streak.behavior_summary = {"streak": 10, "total_time": 600, "recent_behaviors": ["answer_correct", "answer_correct", "answer_correct"]}
        result = await companion.execute(ctx_streak, task="analyze_and_respond",
                                          behaviors=ctx_streak.behavior_summary.get("recent_behaviors", []))
        record("5.2 Companion.analyze(streak)", bool(result),
               f"类型: {type(result).__name__}", time.time() - t0,
               {"state": "streak", "behavior_summary": ctx_streak.behavior_summary,
                "response": result})
    except Exception as e:
        record("5.2 Companion.analyze(streak)", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 5.3: analyze_and_respond (struggling state)
    t0 = time.time()
    try:
        ctx_struggle = make_test_context()
        ctx_struggle.behavior_summary = {"streak": 0, "total_time": 300, "recent_behaviors": ["answer_wrong", "answer_wrong", "pause_long"]}
        result = await companion.execute(ctx_struggle, task="analyze_and_respond",
                                          behaviors=ctx_struggle.behavior_summary.get("recent_behaviors", []))
        record("5.3 Companion.analyze(struggling)", bool(result),
               f"类型: {type(result).__name__}", time.time() - t0,
               {"state": "struggling", "behavior_summary": ctx_struggle.behavior_summary,
                "response": result})
    except Exception as e:
        record("5.3 Companion.analyze(struggling)", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_6_healer_agent():
    print("\n" + "=" * 70)
    print("  6. Healer Agent 测试 (查漏补缺)")
    print("=" * 70)
    ctx = make_test_context()
    healer = HealerAgent()

    t0 = time.time()
    try:
        result = await healer.execute(
            ctx,
            assessment_results={"score": 60, "wrong_questions": ["q_1", "q_3"],
                                "weak_areas": ["变量类型", "条件判断"]},
        )
        record("6.1 Healer.execute", bool(result),
               f"结果类型: {type(result).__name__}", time.time() - t0,
               {"assessment_score": 60, "weak_areas": ["变量类型", "条件判断"],
                "result": result})
    except Exception as e:
        record("6.1 Healer.execute", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_7_reviewer_agent():
    print("\n" + "=" * 70)
    print("  7. Reviewer Agent 测试 (总结与审查)")
    print("=" * 70)
    ctx = make_test_context()
    reviewer = ReviewerAgent()

    # Test 7.1: summarize
    t0 = time.time()
    try:
        result = await reviewer.execute(
            ctx, task="summarize", kb_id="kb-test-001",
        )
        record("7.1 Reviewer.summarize", bool(result),
               f"结果类型: {type(result).__name__}", time.time() - t0,
               {"kb_id": "kb-test-001", "result": result})
    except Exception as e:
        record("7.1 Reviewer.summarize", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 7.2: review_note
    t0 = time.time()
    try:
        result = await reviewer.execute(
            ctx, task="review_note",
            note_content="Python变量不需要声明类型，赋值即创建。数据类型有int, float, str, bool, list, dict等。list有序可重复，dict键值对映射。",
            node_content="Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。",
        )
        record("7.2 Reviewer.review_note", result.get("isAdequate") is not None,
               f"合格: {result.get('isAdequate')}", time.time() - t0,
               {"note_preview": "Python变量不需要声明类型...",
                "isAdequate": result.get("isAdequate"),
                "feedback": result.get("feedback", "")})
    except Exception as e:
        record("7.2 Reviewer.review_note", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 7.3: kb_summary
    t0 = time.time()
    try:
        result = await reviewer.execute(
            ctx, task="kb_summary",
            kb_content="Python变量与数据类型：int, float, str, bool, list, dict。条件语句：if/elif/else。",
        )
        record("7.3 Reviewer.kb_summary", bool(result),
               f"结果类型: {type(result).__name__}", time.time() - t0,
               {"result": result})
    except Exception as e:
        record("7.3 Reviewer.kb_summary", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_8_parser_agent():
    print("\n" + "=" * 70)
    print("  8. Parser Agent 测试 (文档解析)")
    print("=" * 70)
    ctx = make_test_context()
    parser = ParserAgent()

    # Test 8.1: generate
    t0 = time.time()
    try:
        result = await parser.execute(
            ctx, task="generate", topic="Python面向对象编程",
        )
        nodes = result.get("nodes", []) if isinstance(result, dict) else []
        record("8.1 Parser.generate", len(nodes) > 0,
               f"生成{len(nodes)}个节点", time.time() - t0,
               {"topic": "Python面向对象编程", "nodes_count": len(nodes),
                "nodes": nodes[:2] if nodes else []})
    except Exception as e:
        record("8.1 Parser.generate", False, str(e), time.time() - t0,
               {"error": str(e)})

    # Test 8.2: parse
    t0 = time.time()
    try:
        result = await parser.execute(
            ctx, task="parse",
            content="Python函数：def关键字定义函数，支持默认参数、可变参数*args和**kwargs。lambda表达式用于创建匿名函数。",
        )
        nodes = result.get("nodes", []) if isinstance(result, dict) else []
        record("8.2 Parser.parse", len(nodes) > 0,
               f"解析出{len(nodes)}个节点", time.time() - t0,
               {"content_preview": "Python函数...", "nodes_count": len(nodes),
                "nodes": nodes[:2] if nodes else []})
    except Exception as e:
        record("8.2 Parser.parse", False, str(e), time.time() - t0,
               {"error": str(e)})


async def test_9_orchestrator():
    print("\n" + "=" * 70)
    print("  9. Orchestrator 编排测试 (全流程)")
    print("=" * 70)
    orchestrator = Orchestrator()

    # Test 9.1: planning step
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
        record("9.1 Orchestrator(planning)", False, str(e), time.time() - t0,
               {"error": str(e)})


async def main():
    print("=" * 70)
    print("  MOJI AI Study - 全量 AI 功能测试")
    print("  测试所有接入AI的功能和API，输出返回响应数据")
    print("=" * 70)
    print(f"  LLM Provider: Agnes AI (OpenAI compatible)")
    print(f"  Primary Model: {PRIMARY_MODEL}")
    print(f"  Base URL: https://api.agnes-ai.com/api/v1")

    total_start = time.time()

    await test_1_llm_core()
    await test_2_teacher_agent()
    await test_3_examiner_agent()
    await test_4_planner_agent()
    await test_5_companion_agent()
    await test_6_healer_agent()
    await test_7_reviewer_agent()
    await test_8_parser_agent()
    await test_9_orchestrator()

    total_time = time.time() - total_start

    print("\n" + "=" * 70)
    print("  测试结果汇总")
    print("=" * 70)

    passed = sum(1 for r in results if r["passed"])
    failed = sum(1 for r in results if not r["passed"])

    for r in results:
        status = "✅" if r["passed"] else "❌"
        print(f"  {status} {r['name']} ({r['duration']}s)")
        if not r["passed"]:
            print(f"       错误: {r['detail'][:200]}")

    print(f"\n  总计: {len(results)} 项 | 通过: {passed} | 失败: {failed} | 总耗时: {total_time:.2f}s")
    print(f"  通过率: {passed}/{len(results)} ({passed/len(results)*100:.1f}%)")

    with open("ai_full_test_results.json", "w", encoding="utf-8") as f:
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
    print(f"\n  结果已保存到: ai_full_test_results.json")


if __name__ == "__main__":
    asyncio.run(main())
