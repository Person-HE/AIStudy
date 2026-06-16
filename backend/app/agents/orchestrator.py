from __future__ import annotations

import uuid
from langgraph.graph import StateGraph, END

from app.agents.shared.state import CompanionStatus, CompanionState
from app.agents.shared.context import build_agent_context, AgentContext
from app.agents.parser import ParserAgent
from app.agents.planner import PlannerAgent
from app.agents.teacher import TeacherAgent
from app.agents.examiner import ExaminerAgent
from app.agents.healer import HealerAgent
from app.agents.reviewer import ReviewerAgent
from app.agents.companion import CompanionAgent


# 循环上限
MAX_GAP_FILL_LOOPS = 3
MAX_NOTE_REVIEW_LOOPS = 2


class Orchestrator:
    def __init__(self):
        self.planner = PlannerAgent()
        self.teacher = TeacherAgent()
        self.examiner = ExaminerAgent()
        self.healer = HealerAgent()
        self.reviewer = ReviewerAgent()
        self.companion = CompanionAgent()
        self.parser = ParserAgent()
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(dict)

        graph.add_node("planning", self._planning_node)
        graph.add_node("learning", self._learning_node)
        graph.add_node("assessing", self._assessing_node)
        graph.add_node("gap_filling", self._gap_filling_node)
        graph.add_node("summary", self._summary_node)
        graph.add_node("note_creation", self._note_creation_node)
        graph.add_node("note_review", self._note_review_node)
        graph.add_node("settlement", self._settlement_node)
        graph.add_node("done", self._done_node)

        graph.set_entry_point("planning")

        graph.add_edge("planning", "learning")
        graph.add_edge("learning", "assessing")

        graph.add_conditional_edges(
            "assessing",
            self._route_after_assessment,
            {"gap_filling": "gap_filling", "summary": "summary"},
        )

        graph.add_conditional_edges(
            "gap_filling",
            self._route_after_gap_fill,
            {"learning": "learning", "summary": "summary"},
        )

        graph.add_edge("summary", "note_creation")
        graph.add_edge("note_creation", "note_review")

        graph.add_conditional_edges(
            "note_review",
            self._route_after_review,
            {"note_creation": "note_creation", "settlement": "settlement"},
        )

        graph.add_edge("settlement", "done")
        graph.add_edge("done", END)

        return graph.compile()

    async def _planning_node(self, state: dict) -> dict:
        db = state.get("_db")
        context = await build_agent_context(state, db) if db else None
        if context:
            result = await self.planner.execute(context, task="generate_path", kb_id=state.get("kb_id", ""))
            state["learning_path"] = result
            state["daily_plan"] = result
            state["status"] = CompanionStatus.LEARNING
            if result.get("documents"):
                first_doc = result["documents"][0]
                state["current_node_id"] = first_doc.get("id")
                state["current_focus"] = first_doc.get("title", "")
        return state

    async def _learning_node(self, state: dict) -> dict:
        db = state.get("_db")
        context = await build_agent_context(state, db) if db else None
        if context:
            result = await self.teacher.execute(
                context,
                task="generate_cards",
                goal_id=state.get("current_node_id", ""),
                goal_title=state.get("current_focus", ""),
                node_content="",
            )
            state["learning_cards"] = result.get("cards", [])
            state["status"] = CompanionStatus.ASSESSING
        return state

    async def _assessing_node(self, state: dict) -> dict:
        db = state.get("_db")
        context = await build_agent_context(state, db) if db else None
        if context:
            result = await self.examiner.execute(
                context,
                task="generate_quiz",
                document_ids=[state.get("current_node_id", "")],
                difficulty_level="medium",
                question_count=5,
            )
            state["assessment_session_id"] = result.get("sessionId", "")
            state["assessment_details"] = result
            # 不再硬编码分数，等待用户通过 /action 提交真实分数
            if state.get("assessment_score") is None:
                state["assessment_score"] = None  # 明确标记为待提交
        return state

    async def _gap_filling_node(self, state: dict) -> dict:
        db = state.get("_db")
        context = await build_agent_context(state, db) if db else None
        if context:
            result = await self.healer.execute(context, assessment_results=state.get("assessment_details", {}))
            gap_nodes = result.get("gap_nodes", [])
            state["gap_nodes"] = gap_nodes

            # 将 gap_nodes 持久化到知识库
            if db and gap_nodes:
                from app.models.kb import KBNode
                kb_id = state.get("kb_id")
                for gn in gap_nodes:
                    try:
                        node = KBNode(
                            kb_id=uuid.UUID(kb_id) if kb_id else uuid.UUID(state.get("kb_id", "")),
                            title=gn.get("title", "补缺知识点"),
                            content=gn.get("content", ""),
                            importance=gn.get("importance", 5),
                            difficulty=gn.get("difficulty", 2),
                            status="learning",
                            tags=gn.get("tags", ["gap-filling"]),
                        )
                        db.add(node)
                    except Exception:
                        pass
                await db.flush()

            # 更新当前学习焦点到补缺内容
            if gap_nodes:
                state["current_focus"] = gap_nodes[0].get("title", state.get("current_focus", ""))
                if gap_nodes[0].get("id"):
                    state["current_node_id"] = gap_nodes[0]["id"]

            # 记录循环次数
            state["gap_fill_count"] = state.get("gap_fill_count", 0) + 1
            state["status"] = CompanionStatus.LEARNING
        return state

    async def _summary_node(self, state: dict) -> dict:
        db = state.get("_db")
        context = await build_agent_context(state, db) if db else None
        if context:
            result = await self.reviewer.execute(context, task="summarize", kb_id=state.get("kb_id", ""))
            state["learning_summary"] = result.get("summary", "")
            state["status"] = CompanionStatus.NOTE_CREATION
        return state

    async def _note_creation_node(self, state: dict) -> dict:
        state["status"] = CompanionStatus.NOTE_REVIEW
        return state

    async def _note_review_node(self, state: dict) -> dict:
        db = state.get("_db")
        context = await build_agent_context(state, db) if db else None
        if context and state.get("user_note"):
            result = await self.reviewer.execute(
                context,
                task="review_note",
                note_content=state.get("user_note", ""),
                node_content="",
            )
            state["note_review"] = result
        else:
            state["note_review"] = {"isAdequate": True, "feedback": "No note to review, auto-passing."}
        return state

    async def _settlement_node(self, state: dict) -> dict:
        """会话结算：将学习成果写回业务表"""
        db = state.get("_db")
        if not db:
            state["status"] = CompanionStatus.DONE
            return state

        user_id = state.get("user_id")
        kb_id = state.get("kb_id")

        try:
            # 1. 更新 KBNode.status（基于掌握度）
            if user_id and state.get("current_node_id"):
                from app.services.mastery_service import MasteryModel
                await MasteryModel.update_node_status(
                    db, uuid.UUID(state["current_node_id"]), uuid.UUID(user_id)
                )

            # 2. 更新 ReviewSchedule（SM-2 间隔重复）
            if user_id and state.get("assessment_score") is not None:
                from app.services.srs_service import SRSService
                node_id = state.get("current_node_id")
                if node_id:
                    await SRSService.update_mastery_from_assessment(
                        db,
                        uuid.UUID(user_id),
                        uuid.UUID(node_id),
                        state["assessment_score"],
                        state.get("assessment_mode", "quiz"),
                    )

            # 3. 保存笔记到知识库
            if user_id and state.get("user_note") and state.get("current_node_id"):
                from app.services.learning_service import LearningService
                await LearningService.save_note(
                    db,
                    uuid.UUID(user_id),
                    uuid.UUID(state["current_node_id"]),
                    state["user_note"],
                )

            # 4. 更新 LearningRecord
            if user_id and state.get("current_node_id"):
                from app.services.learning_service import LearningService
                await LearningService.update_learning_record(
                    db,
                    uuid.UUID(user_id),
                    uuid.UUID(state["current_node_id"]),
                    "completed" if (state.get("assessment_score") or 0) >= 80 else "learning",
                    state.get("time_spent", 0),
                )

            # 5. 更新 DailyTask
            if user_id:
                from app.services.daily_task_service import DailyTaskService, StreakService
                today_task = await DailyTaskService.get_today_task(db, uuid.UUID(user_id))
                if today_task and state.get("current_node_id"):
                    await DailyTaskService.complete_node_in_task(
                        db, today_task.id, uuid.UUID(state["current_node_id"]),
                        state.get("time_spent", 0),
                    )
                # 更新学习连续天数
                await StreakService.record_study_day(db, uuid.UUID(user_id))

            # 6. 更新 StudyPlan 进度
            if user_id and kb_id:
                from app.services.daily_task_service import StudyPlanService
                plan = await StudyPlanService.get_active_plan(db, uuid.UUID(user_id), uuid.UUID(kb_id))
                if plan:
                    await StudyPlanService.update_progress(db, plan.id)

            await db.commit()

        except Exception as e:
            # 结算失败不应阻塞流程
            import logging
            logging.getLogger(__name__).error(f"Settlement error: {e}")

        state["status"] = CompanionStatus.DONE
        return state

    async def _done_node(self, state: dict) -> dict:
        state["status"] = CompanionStatus.DONE
        return state

    def _route_after_assessment(self, state: dict) -> str:
        score = state.get("assessment_score")
        if score is not None and score < 80:
            return "gap_filling"
        return "summary"

    def _route_after_gap_fill(self, state: dict) -> str:
        """补缺后路由：超过循环上限则强制进入 summary"""
        count = state.get("gap_fill_count", 0)
        if count >= MAX_GAP_FILL_LOOPS:
            return "summary"
        return "learning"

    def _route_after_review(self, state: dict) -> str:
        review = state.get("note_review", {})
        note_review_count = state.get("note_review_count", 0)
        if review and not review.get("isAdequate", True) and note_review_count < MAX_NOTE_REVIEW_LOOPS:
            return "note_creation"
        return "settlement"

    async def run_step(self, state: dict) -> dict:
        current_status = state.get("status", CompanionStatus.PLANNING)
        status_to_node = {
            CompanionStatus.PLANNING: "planning",
            CompanionStatus.LEARNING: "learning",
            CompanionStatus.ASSESSING: "assessing",
            CompanionStatus.GAP_FILLING: "gap_filling",
            CompanionStatus.SUMMARY: "summary",
            CompanionStatus.NOTE_CREATION: "note_creation",
            CompanionStatus.NOTE_REVIEW: "note_review",
            CompanionStatus.SETTLEMENT: "settlement",
        }
        node_name = status_to_node.get(current_status)
        if node_name and hasattr(self, f"_{node_name}_node"):
            node_func = getattr(self, f"_{node_name}_node")
            state = await node_func(state)
        return state

    async def advance(self, state: dict) -> dict:
        current_status = state.get("status", CompanionStatus.PLANNING)

        transitions = {
            CompanionStatus.PLANNING: CompanionStatus.LEARNING,
            CompanionStatus.LEARNING: CompanionStatus.ASSESSING,
            CompanionStatus.GAP_FILLING: CompanionStatus.LEARNING,
            CompanionStatus.SUMMARY: CompanionStatus.NOTE_CREATION,
            CompanionStatus.NOTE_CREATION: CompanionStatus.NOTE_REVIEW,
        }

        if current_status == CompanionStatus.ASSESSING:
            score = state.get("assessment_score")
            if score is not None and score < 80:
                state["status"] = CompanionStatus.GAP_FILLING
            else:
                state["status"] = CompanionStatus.SUMMARY
        elif current_status == CompanionStatus.NOTE_REVIEW:
            review = state.get("note_review", {})
            note_review_count = state.get("note_review_count", 0)
            if review and not review.get("isAdequate", True) and note_review_count < MAX_NOTE_REVIEW_LOOPS:
                state["status"] = CompanionStatus.NOTE_CREATION
                state["note_review_count"] = note_review_count + 1
            else:
                state["status"] = CompanionStatus.SETTLEMENT
        elif current_status in transitions:
            state["status"] = transitions[current_status]

        return state
