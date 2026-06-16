"""知识掌握度模型 - 多维度量化掌握程度"""
import uuid
from datetime import datetime

from sqlalchemy import select, func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.kb import KBNode
from app.models.assessment import AssessmentSession
from app.models.learning import LearningRecord
from app.models.study import ReviewSchedule


# 掌握度维度权重
DIMENSION_WEIGHTS = {
    "memory": 0.25,
    "understanding": 0.35,
    "application": 0.25,
    "retention": 0.15,
}


def mastery_to_level(mastery: float) -> str:
    """掌握度分数 → KBNode.status 映射"""
    if mastery < 0.2:
        return "new"
    elif mastery < 0.5:
        return "learning"
    elif mastery < 0.8:
        return "review"
    return "mastered"


def recommend_next_action(mastery: float, dimensions: dict) -> dict:
    """根据掌握度短板推荐下一步行动"""
    weakest = min(dimensions, key=dimensions.get)
    actions = {
        "memory": {"action": "quiz_review", "reason": "记忆不够牢固，建议刷题巩固"},
        "understanding": {"action": "feynman_explain", "reason": "理解不够深入，建议用费曼法复述"},
        "application": {"action": "interview_practice", "reason": "应用能力不足，建议模拟实战"},
        "retention": {"action": "spaced_review", "reason": "记忆在衰退，建议立即复习"},
    }
    return actions.get(weakest, {"action": "continue_learning", "reason": "继续学习"})


class MasteryModel:
    """知识掌握度量化模型"""

    @staticmethod
    async def calculate_mastery(
        db: AsyncSession,
        user_id: uuid.UUID,
        node_id: uuid.UUID,
    ) -> dict:
        """计算某节点的综合掌握度，返回各维度分数和总掌握度"""
        memory_score = await MasteryModel._calc_memory_score(db, user_id, node_id)
        understanding_score = await MasteryModel._calc_understanding_score(db, user_id, node_id)
        application_score = await MasteryModel._calc_application_score(db, user_id, node_id)
        retention_score = await MasteryModel._calc_retention_score(db, user_id, node_id)

        dimensions = {
            "memory": memory_score,
            "understanding": understanding_score,
            "application": application_score,
            "retention": retention_score,
        }

        mastery = sum(
            dimensions[k] * DIMENSION_WEIGHTS[k] for k in DIMENSION_WEIGHTS
        )

        return {
            "nodeId": str(node_id),
            "overall": round(mastery, 3),
            "dimensions": {k: round(v, 3) for k, v in dimensions.items()},
            "level": mastery_to_level(mastery),
            "nextAction": recommend_next_action(mastery, dimensions),
        }

    @staticmethod
    async def _calc_memory_score(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID) -> float:
        """记忆性掌握：基于 quiz 模式的正确率"""
        result = await db.execute(
            select(AssessmentSession).where(
                AssessmentSession.user_id == user_id,
                AssessmentSession.mode == "quiz",
            )
        )
        sessions = result.scalars().all()
        if not sessions:
            return 0.0
        scores = [s.score for s in sessions if s.score is not None]
        return sum(scores) / len(scores) / 100 if scores else 0.0

    @staticmethod
    async def _calc_understanding_score(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID) -> float:
        """理解性掌握：基于 feynman 模式的评分"""
        result = await db.execute(
            select(AssessmentSession).where(
                AssessmentSession.user_id == user_id,
                AssessmentSession.mode == "feynman",
            )
        )
        sessions = result.scalars().all()
        if not sessions:
            # 如果没有费曼评估，用 quiz 分数打折
            quiz_result = await db.execute(
                select(AssessmentSession).where(
                    AssessmentSession.user_id == user_id,
                    AssessmentSession.mode == "quiz",
                )
            )
            quiz_sessions = quiz_result.scalars().all()
            if not quiz_sessions:
                return 0.0
            scores = [s.score for s in quiz_sessions if s.score is not None]
            return (sum(scores) / len(scores) / 100) * 0.7 if scores else 0.0
        scores = [s.score for s in sessions if s.score is not None]
        return sum(scores) / len(scores) / 100 if scores else 0.0

    @staticmethod
    async def _calc_application_score(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID) -> float:
        """应用性掌握：基于 interview 模式的评分"""
        result = await db.execute(
            select(AssessmentSession).where(
                AssessmentSession.user_id == user_id,
                AssessmentSession.mode == "interview",
            )
        )
        sessions = result.scalars().all()
        if not sessions:
            # 没有面试评估，用 quiz 分数打折
            quiz_result = await db.execute(
                select(AssessmentSession).where(
                    AssessmentSession.user_id == user_id,
                    AssessmentSession.mode == "quiz",
                )
            )
            quiz_sessions = quiz_result.scalars().all()
            if not quiz_sessions:
                return 0.0
            scores = [s.score for s in quiz_sessions if s.score is not None]
            return (sum(scores) / len(scores) / 100) * 0.5 if scores else 0.0
        scores = [s.score for s in sessions if s.score is not None]
        return sum(scores) / len(scores) / 100 if scores else 0.0

    @staticmethod
    async def _calc_retention_score(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID) -> float:
        """保持性掌握：基于遗忘曲线的当前保持率"""
        result = await db.execute(
            select(ReviewSchedule).where(
                ReviewSchedule.user_id == user_id,
                ReviewSchedule.node_id == node_id,
            )
        )
        schedule = result.scalar_one_or_none()
        if schedule is None:
            return 0.0
        from app.services.srs_service import estimate_retention
        return estimate_retention(schedule)

    @staticmethod
    async def get_kb_overview(db: AsyncSession, user_id: uuid.UUID, kb_id: uuid.UUID) -> dict:
        """获取知识库掌握度总览"""
        result = await db.execute(select(KBNode).where(KBNode.kb_id == kb_id))
        nodes = result.scalars().all()

        status_counts = {"new": 0, "learning": 0, "review": 0, "mastered": 0, "pending": 0}
        for node in nodes:
            status_counts[node.status] = status_counts.get(node.status, 0) + 1

        total = len(nodes)
        mastered = status_counts.get("mastered", 0)
        learning = status_counts.get("learning", 0)
        review = status_counts.get("review", 0)
        return {
            "kbId": str(kb_id),
            "totalNodes": total,
            "statusDistribution": status_counts,
            "masteredRate": round(mastered / total, 3) if total else 0,
            "learningRate": round(
                (mastered + learning + review) / total, 3
            ) if total else 0,
        }

    @staticmethod
    async def update_node_status(db: AsyncSession, node_id: uuid.UUID, user_id: uuid.UUID) -> KBNode:
        """根据掌握度自动更新 KBNode.status"""
        mastery_result = await MasteryModel.calculate_mastery(db, user_id, node_id)
        new_status = mastery_result["level"]

        result = await db.execute(select(KBNode).where(KBNode.id == node_id))
        node = result.scalar_one_or_none()
        if node and node.status != new_status:
            node.status = new_status
            node.updated_at = datetime.utcnow()
            await db.commit()
            await db.refresh(node)
        return node
