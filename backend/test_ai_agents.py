"""
AI Agent 核心功能测试脚本
直接测试 LLM 调用、Teacher、Examiner、Planner、Companion 等 Agent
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
from app.agents.orchestrator import Orchestrator


def make_test_context():
    return AgentContext(
        user_profile={"level": "beginner", "goal": "学习Python基础"},
        kb_nodes=[
            {"id": "node-1", "title": "Python变量与数据类型", "content": "Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。"},
            {"id": "node-2", "title": "Python条件语句", "content": "Python使用if/elif/else进行条件判断，使用缩进表示代码块。"},
        ],
        current_node={"id": "node-1", "title": "Python变量与数据类型"},
        learning_history=[],
        assessment_history=[],
        qa_history=[],
        behavior_summary={"streak": 3, "total_time": 120},
        rag_context=[],
        companion_state=None,
    )


results = []


def record(name, passed, detail="", duration=0):
    results.append({"name": name, "passed": passed, "detail": detail, "duration": round(duration, 2)})
    status = "PASS" if passed else "FAIL"
    print(f"  [{status}] {name} ({duration:.2f}s) - {detail[:100]}")


async def test_llm_basic():
    print("\n=== 1. LLM 基础调用测试 ===")
    ctx = make_test_context()

    # Test 1: get_llm
    t0 = time.time()
    try:
        model = await get_llm("teacher")
        record("get_llm(teacher)", model == PRIMARY_MODEL, f"model={model}", time.time() - t0)
    except Exception as e:
        record("get_llm(teacher)", False, str(e), time.time() - t0)

    # Test 2: call_llm
    t0 = time.time()
    try:
        reply = await call_llm(
            PRIMARY_MODEL,
            [{"role": "user", "content": "请用一句话解释什么是Python变量"}],
            temperature=0.3,
            max_tokens=200,
        )
        record("call_llm(基础对话)", bool(reply and len(reply) > 5), f"回复: {reply[:80]}", time.time() - t0)
    except Exception as e:
        record("call_llm(基础对话)", False, str(e), time.time() - t0)

    # Test 3: call_llm_json
    t0 = time.time()
    try:
        result = await call_llm_json(
            PRIMARY_MODEL,
            [
                {"role": "system", "content": "你是一个JSON生成器，只返回合法JSON。"},
                {"role": "user", "content": '返回一个JSON: {"language": "Python", "version": "3.11", "features": ["简单", "强大"]}'},
            ],
            temperature=0.1,
        )
        is_valid = isinstance(result, dict) and "language" in result
        record("call_llm_json(JSON解析)", is_valid, f"结果: {json.dumps(result, ensure_ascii=False)[:80]}", time.time() - t0)
    except Exception as e:
        record("call_llm_json(JSON解析)", False, str(e), time.time() - t0)


async def test_teacher_agent():
    print("\n=== 2. Teacher Agent 测试 ===")
    ctx = make_test_context()
    teacher = TeacherAgent()

    # Test: generate_cards
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx,
            task="generate_cards",
            goal_id="node-1",
            goal_title="Python变量与数据类型",
            node_content="Python中变量不需要声明类型，直接赋值即可。基本数据类型包括：int, float, str, bool, list, dict等。",
        )
        cards = result.get("cards", [])
        has_cards = len(cards) > 0
        card_types = [c.get("type", "?") for c in cards]
        record("Teacher.generate_cards", has_cards, f"生成{len(cards)}张卡片, 类型: {card_types}", time.time() - t0)
    except Exception as e:
        record("Teacher.generate_cards", False, str(e), time.time() - t0)

    # Test: answer_question
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx,
            task="qa",
            question="Python中list和dict有什么区别？",
            goal_id="node-1",
            history=[],
        )
        reply = result.get("reply", "")
        record("Teacher.answer_question", bool(reply and len(reply) > 10), f"回复: {reply[:80]}", time.time() - t0)
    except Exception as e:
        record("Teacher.answer_question", False, str(e), time.time() - t0)

    # Test: generate_blind_box_hook
    t0 = time.time()
    try:
        result = await teacher.execute(
            ctx,
            task="blind_box_hook",
            title="Python变量与数据类型",
        )
        hook = result.get("hook", "")
        record("Teacher.generate_blind_box_hook", bool(hook), f"钩子: {hook[:80]}", time.time() - t0)
    except Exception as e:
        record("Teacher.generate_blind_box_hook", False, str(e), time.time() - t0)


async def test_examiner_agent():
    print("\n=== 3. Examiner Agent 测试 ===")
    ctx = make_test_context()
    examiner = ExaminerAgent()

    # Test: generate_quiz
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx,
            task="generate_quiz",
            document_ids=["node-1"],
            difficulty_level="medium",
            question_count=3,
        )
        questions = result.get("questions", [])
        session_id = result.get("sessionId", "")
        record("Examiner.generate_quiz", len(questions) > 0 and bool(session_id),
               f"生成{len(questions)}道题, sessionId={session_id[:8]}...", time.time() - t0)
    except Exception as e:
        record("Examiner.generate_quiz", False, str(e), time.time() - t0)

    # Test: verify_answer
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx,
            task="verify_answer",
            question_id="q_1",
            user_answer=["Python是动态类型语言"],
        )
        is_correct = result.get("isCorrect", None)
        record("Examiner.verify_answer", is_correct is not None,
               f"正确: {is_correct}, 解析: {result.get('explanation', '')[:60]}", time.time() - t0)
    except Exception as e:
        record("Examiner.verify_answer", False, str(e), time.time() - t0)

    # Test: start_chat (Feynman mode)
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx,
            task="start_chat",
            mode="feynman",
            document_ids=["node-1"],
            difficulty_level="easy",
        )
        msg = result.get("initialMessage", "")
        record("Examiner.start_chat(feynman)", bool(msg), f"开场白: {msg[:80]}", time.time() - t0)
    except Exception as e:
        record("Examiner.start_chat(feynman)", False, str(e), time.time() - t0)

    # Test: chat_message
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx,
            task="chat_message",
            session_id="test-session-123",
            message="Python变量不需要声明类型，直接赋值就行，比如 x = 10",
        )
        reply = result.get("reply", "")
        record("Examiner.chat_message", bool(reply), f"回复: {reply[:80]}", time.time() - t0)
    except Exception as e:
        record("Examiner.chat_message", False, str(e), time.time() - t0)

    # Test: end_chat
    t0 = time.time()
    try:
        result = await examiner.execute(
            ctx,
            task="end_chat",
            session_id="test-session-123",
        )
        score = result.get("score", None)
        record("Examiner.end_chat", score is not None,
               f"得分: {score}, 总结: {result.get('summary', '')[:60]}", time.time() - t0)
    except Exception as e:
        record("Examiner.end_chat", False, str(e), time.time() - t0)


async def test_planner_agent():
    print("\n=== 4. Planner Agent 测试 ===")
    ctx = make_test_context()
    planner = PlannerAgent()

    t0 = time.time()
    try:
        result = await planner.execute(
            ctx,
            task="generate_path",
            kb_id="kb-test-001",
        )
        has_path = bool(result)
        record("Planner.generate_path", has_path, f"结果: {json.dumps(result, ensure_ascii=False)[:100]}", time.time() - t0)
    except Exception as e:
        record("Planner.generate_path", False, str(e), time.time() - t0)


async def test_companion_agent():
    print("\n=== 5. Companion Agent 测试 ===")
    ctx = make_test_context()
    companion = CompanionAgent()

    t0 = time.time()
    try:
        result = await companion.execute(
            ctx,
            task="greet",
        )
        has_greeting = bool(result)
        record("Companion.greet", has_greeting, f"结果: {json.dumps(result, ensure_ascii=False)[:100]}", time.time() - t0)
    except Exception as e:
        record("Companion.greet", False, str(e), time.time() - t0)


async def test_healer_agent():
    print("\n=== 6. Healer Agent 测试 ===")
    ctx = make_test_context()
    healer = HealerAgent()

    t0 = time.time()
    try:
        result = await healer.execute(
            ctx,
            assessment_results={"score": 60, "wrong_questions": ["q_1", "q_3"]},
        )
        has_result = bool(result)
        record("Healer.execute", has_result, f"结果: {json.dumps(result, ensure_ascii=False)[:100]}", time.time() - t0)
    except Exception as e:
        record("Healer.execute", False, str(e), time.time() - t0)


async def test_reviewer_agent():
    print("\n=== 7. Reviewer Agent 测试 ===")
    ctx = make_test_context()
    reviewer = ReviewerAgent()

    # Test: summarize
    t0 = time.time()
    try:
        result = await reviewer.execute(
            ctx,
            task="summarize",
            kb_id="kb-test-001",
        )
        summary = result.get("summary", "")
        record("Reviewer.summarize", bool(summary), f"摘要: {summary[:80]}", time.time() - t0)
    except Exception as e:
        record("Reviewer.summarize", False, str(e), time.time() - t0)

    # Test: review_note
    t0 = time.time()
    try:
        result = await reviewer.execute(
            ctx,
            task="review_note",
            note_content="Python变量不需要声明类型，赋值即创建。数据类型有int, float, str, bool等。",
            node_content="Python中变量不需要声明类型",
        )
        is_adequate = result.get("isAdequate", None)
        record("Reviewer.review_note", is_adequate is not None,
               f"合格: {is_adequate}, 反馈: {result.get('feedback', '')[:60]}", time.time() - t0)
    except Exception as e:
        record("Reviewer.review_note", False, str(e), time.time() - t0)


async def test_orchestrator():
    print("\n=== 8. Orchestrator 编排测试 ===")
    orchestrator = Orchestrator()

    # Test: run_step (planning)
    t0 = time.time()
    try:
        state = {
            "status": "PLANNING",
            "kb_id": "kb-test-001",
            "_db": None,
        }
        result = await orchestrator.run_step(state)
        new_status = result.get("status", "")
        record("Orchestrator.run_step(planning)", True,
               f"状态: {new_status}, learning_path: {bool(result.get('learning_path'))}", time.time() - t0)
    except Exception as e:
        record("Orchestrator.run_step(planning)", False, str(e), time.time() - t0)


async def main():
    print("=" * 60)
    print("  MOJI AI Study - AI Agent 核心功能测试")
    print("=" * 60)

    await test_llm_basic()
    await test_teacher_agent()
    await test_examiner_agent()
    await test_planner_agent()
    await test_companion_agent()
    await test_healer_agent()
    await test_reviewer_agent()
    await test_orchestrator()

    print("\n" + "=" * 60)
    print("  测试结果汇总")
    print("=" * 60)

    passed = sum(1 for r in results if r["passed"])
    failed = sum(1 for r in results if not r["passed"])
    total_time = sum(r["duration"] for r in results)

    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['name']} ({r['duration']}s)")
        if not r["passed"]:
            print(f"         错误: {r['detail'][:200]}")
        elif r["detail"]:
            print(f"         详情: {r['detail'][:200]}")

    print(f"\n  总计: {len(results)} 项 | 通过: {passed} | 失败: {failed} | 总耗时: {total_time:.2f}s")

    # Save results to file
    with open("ai_test_results.json", "w", encoding="utf-8") as f:
        json.dump({"total": len(results), "passed": passed, "failed": failed, "total_time": total_time, "results": results}, f, ensure_ascii=False, indent=2)
    print(f"\n  结果已保存到: ai_test_results.json")


if __name__ == "__main__":
    asyncio.run(main())
