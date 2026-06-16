import uuid
import logging
import math
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select, func as sa_func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.kb import KnowledgeBase, KBNode
from app.models.learning import LearningPath, PathDocument, MicroGoal, KnowledgeCard
from app.schemas.learning_path import (
    CompleteGoalResponse,
    GoalCardsResponse,
    KnowledgeCardResponse,
    MicroGoalResponse,
    PathDocumentResponse,
    QARequest,
    QAResponse,
    SaveNoteRequest,
    SaveNoteResponse,
    LearningPathResponse,
    GeneratePathRequest,
    StudyPlanResponse,
    GeneratePlanRequest,
    DailyPlan,
    DailyPlanItem,
)
from app.services import learning_service
from app.agents.planner import PlannerAgent
from app.agents.teacher import TeacherAgent
from app.agents.shared.context import build_agent_context

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/learning-path", tags=["learning-path"])


@router.post("/generate", response_model=LearningPathResponse)
async def generate_learning_path(
    body: GeneratePathRequest = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """生成学习路径：一次性生成完整路径+大任务+小任务，全部持久化"""
    # 1. 确定知识库
    kb_id = ""
    if body and body.kbId:
        kb_id = body.kbId
    else:
        result_db = await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.user_id == user.id).limit(1)
        )
        kb = result_db.scalar_one_or_none()
        kb_id = str(kb.id) if kb else ""

    if not kb_id:
        return LearningPathResponse(id="", kbId="", title="", status="", documents=[])

    # 2. 检查是否已有该知识库的活跃路径，有则直接返回
    existing = await db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user.id,
            LearningPath.kb_id == uuid.UUID(kb_id),
            LearningPath.status == "active",
        )
    )
    existing_path = existing.scalar_one_or_none()
    if existing_path:
        # 返回已有路径
        docs_result = await db.execute(
            select(PathDocument)
            .where(PathDocument.path_id == existing_path.id)
            .order_by(PathDocument.sort_order)
        )
        docs = docs_result.scalars().all()
        return LearningPathResponse(
            id=str(existing_path.id),
            kbId=str(existing_path.kb_id),
            title=existing_path.title,
            status=existing_path.status,
            documents=[
                PathDocumentResponse(
                    id=str(d.id),
                    nodeId=str(d.node_id),
                    title=d.title,
                    sortOrder=d.sort_order,
                    isCompleted=d.is_completed,
                )
                for d in docs
            ],
        )

    # 3. 获取知识库所有节点
    nodes_result = await db.execute(
        select(KBNode).where(KBNode.kb_id == uuid.UUID(kb_id))
    )
    all_nodes = nodes_result.scalars().all()

    if not all_nodes:
        return LearningPathResponse(id="", kbId=kb_id, title="", status="", documents=[])

    # 4. 用AI排序节点
    node_map = {str(n.id): n for n in all_nodes}
    node_info_list = [
        {
            "id": str(n.id),
            "title": n.title,
            "importance": n.importance,
            "difficulty": n.difficulty,
            "status": n.status,
            "parentId": str(n.parent_id) if n.parent_id else None,
        }
        for n in all_nodes
    ]

    state = {"user_id": str(user.id), "kb_id": kb_id}
    context = await build_agent_context(state, db)
    planner = PlannerAgent()
    ai_result = await planner.execute(context, task="generate_path", kb_id=kb_id)

    # 5. 提取AI排序的ID，验证后补充遗漏
    ai_docs = ai_result.get("documents", [])
    ordered_ids = []
    for doc in ai_docs:
        did = doc.get("id", "")
        if did in node_map:
            ordered_ids.append(did)
    existing_set = set(ordered_ids)
    for nid in node_map:
        if nid not in existing_set:
            ordered_ids.append(nid)

    # 6. 获取知识库标题
    kb_result = await db.execute(
        select(KnowledgeBase).where(KnowledgeBase.id == uuid.UUID(kb_id))
    )
    kb = kb_result.scalar_one_or_none()
    kb_title = kb.title if kb else "学习路径"

    # 7. 创建 LearningPath
    path = LearningPath(
        user_id=user.id,
        kb_id=uuid.UUID(kb_id),
        title=f"{kb_title} - 学习路径",
        status="active",
    )
    db.add(path)
    await db.flush()

    # 8. 创建 PathDocument（大任务）
    path_documents = []
    for idx, nid in enumerate(ordered_ids):
        node = node_map[nid]
        pd = PathDocument(
            path_id=path.id,
            node_id=node.id,
            title=node.title,
            sort_order=idx,
            is_completed=node.status == "mastered",
        )
        db.add(pd)
        path_documents.append(pd)
    await db.flush()

    # 9. 为每个大任务生成小任务（MicroGoal）
    for pd in path_documents:
        node = node_map[str(pd.node_id)]
        try:
            goal_context = await build_agent_context(
                {"user_id": str(user.id), "current_node_id": str(pd.node_id)}, db
            )
            goal_result = await planner.execute(
                goal_context,
                task="generate_goals",
                document_id=str(pd.node_id),
                document_title=pd.title,
            )
            goals_data = goal_result.get("goals", [])
        except Exception as e:
            logger.warning(f"Failed to generate goals for {pd.id}: {e}")
            goals_data = []

        if not goals_data:
            # 至少创建一个默认目标
            goals_data = [{"title": pd.title, "content": node.content or ""}]

        for gidx, goal_data in enumerate(goals_data):
            goal = MicroGoal(
                document_id=pd.id,
                title=goal_data.get("title", pd.title),
                content=goal_data.get("content", ""),
                is_completed=False,
                sort_order=gidx,
            )
            db.add(goal)

    await db.commit()
    await db.refresh(path)

    # 10. 重新查询返回
    docs_result = await db.execute(
        select(PathDocument)
        .where(PathDocument.path_id == path.id)
        .order_by(PathDocument.sort_order)
    )
    docs = docs_result.scalars().all()

    return LearningPathResponse(
        id=str(path.id),
        kbId=str(path.kb_id),
        title=path.title,
        status=path.status,
        documents=[
            PathDocumentResponse(
                id=str(d.id),
                nodeId=str(d.node_id),
                title=d.title,
                sortOrder=d.sort_order,
                isCompleted=d.is_completed,
            )
            for d in docs
        ],
    )


@router.get("/active", response_model=LearningPathResponse | None)
async def get_active_learning_path(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取用户当前活跃的学习路径"""
    result = await db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user.id,
            LearningPath.status == "active",
        ).order_by(LearningPath.created_at.desc()).limit(1)
    )
    path = result.scalar_one_or_none()
    if not path:
        return None

    docs_result = await db.execute(
        select(PathDocument)
        .where(PathDocument.path_id == path.id)
        .order_by(PathDocument.sort_order)
    )
    docs = docs_result.scalars().all()

    return LearningPathResponse(
        id=str(path.id),
        kbId=str(path.kb_id),
        title=path.title,
        status=path.status,
        documents=[
            PathDocumentResponse(
                id=str(d.id),
                nodeId=str(d.node_id),
                title=d.title,
                sortOrder=d.sort_order,
                isCompleted=d.is_completed,
            )
            for d in docs
        ],
    )


@router.get("/path/{path_id}", response_model=LearningPathResponse)
async def get_learning_path(
    path_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取已有学习路径详情"""
    path_result = await db.execute(
        select(LearningPath).where(
            LearningPath.id == path_id,
            LearningPath.user_id == user.id,
        )
    )
    path = path_result.scalar_one_or_none()
    if not path:
        return LearningPathResponse(id="", kbId="", title="", status="", documents=[])

    docs_result = await db.execute(
        select(PathDocument)
        .where(PathDocument.path_id == path.id)
        .order_by(PathDocument.sort_order)
    )
    docs = docs_result.scalars().all()

    return LearningPathResponse(
        id=str(path.id),
        kbId=str(path.kb_id),
        title=path.title,
        status=path.status,
        documents=[
            PathDocumentResponse(
                id=str(d.id),
                nodeId=str(d.node_id),
                title=d.title,
                sortOrder=d.sort_order,
                isCompleted=d.is_completed,
            )
            for d in docs
        ],
    )


@router.get("/documents/{document_id}/goals", response_model=list[MicroGoalResponse])
async def get_document_goals(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取大任务下的小任务列表（从数据库读取，已持久化）"""
    goals_result = await db.execute(
        select(MicroGoal)
        .where(MicroGoal.document_id == document_id)
        .order_by(MicroGoal.sort_order)
    )
    goals = goals_result.scalars().all()

    return [
        MicroGoalResponse(
            id=str(g.id),
            documentId=str(g.document_id),
            title=g.title,
            content=g.content,
            isCompleted=g.is_completed,
            sortOrder=g.sort_order,
        )
        for g in goals
    ]


@router.get("/goals/{goal_id}/cards", response_model=GoalCardsResponse)
async def get_goal_cards(
    goal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取小任务的4类知识卡片。如果数据库已有则直接返回，否则AI生成后持久化"""
    # 检查是否已有卡片
    existing_cards = await db.execute(
        select(KnowledgeCard)
        .where(KnowledgeCard.goal_id == goal_id)
        .order_by(KnowledgeCard.sort_order)
    )
    cards = existing_cards.scalars().all()

    if cards:
        return _group_cards(cards)

    # 没有卡片，需要AI生成
    # 获取目标信息
    goal_result = await db.execute(
        select(MicroGoal).where(MicroGoal.id == goal_id)
    )
    goal = goal_result.scalar_one_or_none()
    if not goal:
        return GoalCardsResponse()

    # 获取大任务对应的KBNode内容
    doc_result = await db.execute(
        select(PathDocument).where(PathDocument.id == goal.document_id)
    )
    doc = doc_result.scalar_one_or_none()
    node_content = goal.content or ""
    node_title = goal.title

    if doc and not node_content:
        node_result = await db.execute(
            select(KBNode).where(KBNode.id == doc.node_id)
        )
        node = node_result.scalar_one_or_none()
        if node:
            node_content = node.content or ""
            node_title = node_title or node.title

    # 调用TeacherAgent生成卡片
    state = {"user_id": str(user.id)}
    if doc:
        state["current_node_id"] = str(doc.node_id)
    context = await build_agent_context(state, db)
    teacher = TeacherAgent()
    result = await teacher.execute(
        context,
        task="generate_cards",
        goal_id=str(goal_id),
        goal_title=node_title,
        node_content=node_content,
    )

    # 持久化卡片
    ai_cards = result.get("cards", [])
    order = 0
    valid_types = {"original", "ppt", "animation", "summary"}
    for card_data in ai_cards:
        card_type = card_data.get("type", "original")
        # 确保类型合法
        if card_type not in valid_types:
            # 兼容旧类型映射
            type_mapping = {
                "content": "original",
                "mastery": "summary",
            }
            card_type = type_mapping.get(card_type, "original")

        card = KnowledgeCard(
            goal_id=goal_id,
            card_type=card_type,
            title=card_data.get("title", ""),
            html=card_data.get("html", ""),
            sort_order=order,
        )
        db.add(card)
        order += 1

    await db.commit()

    # 重新查询
    existing_cards = await db.execute(
        select(KnowledgeCard)
        .where(KnowledgeCard.goal_id == goal_id)
        .order_by(KnowledgeCard.sort_order)
    )
    cards = existing_cards.scalars().all()

    return _group_cards(cards)


def _group_cards(cards: list[KnowledgeCard]) -> GoalCardsResponse:
    """将卡片按4类分组"""
    grouped = {"original": [], "ppt": [], "animation": [], "summary": []}
    for c in cards:
        card_resp = KnowledgeCardResponse(
            id=str(c.id),
            goalId=str(c.goal_id),
            cardType=c.card_type,
            title=c.title,
            html=c.html,
            sortOrder=c.sort_order,
        )
        if c.card_type in grouped:
            grouped[c.card_type].append(card_resp)
    return GoalCardsResponse(**grouped)


@router.post("/goals/{goal_id}/complete", response_model=CompleteGoalResponse)
async def complete_goal(
    goal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """完成小任务"""
    goal_result = await db.execute(
        select(MicroGoal).where(MicroGoal.id == goal_id)
    )
    goal = goal_result.scalar_one_or_none()
    if not goal:
        return CompleteGoalResponse(success=False, documentCompleted=False)

    goal.is_completed = True
    await db.flush()

    # 获取文档信息以更新今日任务
    doc_result = await db.execute(
        select(PathDocument).where(PathDocument.id == goal.document_id)
    )
    doc = doc_result.scalar_one_or_none()
    
    # 更新今日任务的完成状态（无论文档是否全部完成）
    if doc:
        from app.services.daily_task_service import DailyTaskService
        await DailyTaskService.update_task_completion(db, user.id, str(doc.node_id))

    # 检查该大任务下是否所有小任务都完成了
    count_result = await db.execute(
        select(sa_func.count()).select_from(MicroGoal).where(
            MicroGoal.document_id == goal.document_id,
            MicroGoal.is_completed == False,
        )
    )
    remaining = count_result.scalar()
    document_completed = remaining == 0

    if document_completed:
        if doc:
            doc.is_completed = True

            # 更新KBNode状态为"learning"（已开始学习）
            from app.models.kb import KBNode
            node_result = await db.execute(
                select(KBNode).where(KBNode.id == doc.node_id)
            )
            node = node_result.scalar_one_or_none()
            if node and node.status == "new":
                node.status = "learning"
                node.updated_at = datetime.utcnow()

            # 检查整条路径是否完成
            path_count = await db.execute(
                select(sa_func.count()).select_from(PathDocument).where(
                    PathDocument.path_id == doc.path_id,
                    PathDocument.is_completed == False,
                )
            )
            if path_count.scalar() == 0:
                path_result = await db.execute(
                    select(LearningPath).where(LearningPath.id == doc.path_id)
                )
                path = path_result.scalar_one_or_none()
                if path:
                    path.status = "completed"

    await db.commit()
    return CompleteGoalResponse(success=True, documentCompleted=document_completed)


@router.post("/goals/{goal_id}/qa", response_model=QAResponse)
async def qa_with_goal(
    goal_id: uuid.UUID,
    body: QARequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """智能答疑"""
    # 获取目标对应的大任务和节点信息
    goal_result = await db.execute(
        select(MicroGoal).where(MicroGoal.id == goal_id)
    )
    goal = goal_result.scalar_one_or_none()

    state = {"user_id": str(user.id)}
    if goal:
        doc_result = await db.execute(
            select(PathDocument).where(PathDocument.id == goal.document_id)
        )
        doc = doc_result.scalar_one_or_none()
        if doc:
            state["current_node_id"] = str(doc.node_id)

    context = await build_agent_context(state, db)
    teacher = TeacherAgent()
    result = await teacher.execute(
        context,
        task="qa",
        question=body.message,
        goal_id=str(goal_id),
        history=body.history,
    )
    return QAResponse(reply=result.get("reply", ""))


@router.post("/goals/{goal_id}/notes", response_model=SaveNoteResponse)
async def save_note(
    goal_id: uuid.UUID,
    body: SaveNoteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """保存笔记"""
    # 获取目标对应的节点ID
    goal_result = await db.execute(
        select(MicroGoal).where(MicroGoal.id == goal_id)
    )
    goal = goal_result.scalar_one_or_none()
    if not goal:
        return SaveNoteResponse(success=False, noteNodeId="", message="Goal not found")

    doc_result = await db.execute(
        select(PathDocument).where(PathDocument.id == goal.document_id)
    )
    doc = doc_result.scalar_one_or_none()
    if not doc:
        return SaveNoteResponse(success=False, noteNodeId="", message="Document not found")

    note = await learning_service.LearningService.save_note(
        db, user.id, doc.node_id, body.content
    )
    return SaveNoteResponse(
        success=True,
        noteNodeId=str(note.node_id),
        message="Note saved successfully",
    )


@router.delete("/path/{path_id}")
async def delete_learning_path(
    path_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除学习路径（级联删除所有关联数据）"""
    path_result = await db.execute(
        select(LearningPath).where(
            LearningPath.id == path_id,
            LearningPath.user_id == user.id,
        )
    )
    path = path_result.scalar_one_or_none()
    if not path:
        return {"success": False, "message": "Path not found"}

    await db.delete(path)
    await db.commit()
    return {"success": True, "message": "Path deleted"}


# ===== 学习计划 API =====

@router.post("/plan/generate", response_model=StudyPlanResponse)
async def generate_study_plan(
    body: GeneratePlanRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据用户情况和知识库生成完整的学习计划"""
    import json
    from datetime import date, timedelta
    from app.models.user import UserProfile
    from app.services.srs_service import SRSService

    kb_id = body.kbId
    daily_minutes = body.dailyMinutes

    # 1. 获取用户画像（用于个性化）
    user_profile = None
    try:
        result = await db.execute(
            select(UserProfile).where(UserProfile.user_id == user.id)
        )
        profile = result.scalar_one_or_none()
        if profile:
            user_profile = {
                "learning_status": profile.learning_status,
                "pain_points": profile.pain_points,
                "schedule": profile.schedule,
                "preferences": profile.preferences,
            }
    except Exception:
        pass

    # 如果没有用户画像，使用默认值
    if not user_profile:
        user_profile = {
            "learning_status": {"role": "学生", "currentLevel": "初级", "primaryGoal": "系统学习"},
            "pain_points": [],
            "schedule": {"dailyHours": daily_minutes / 60, "preferredTime": body.preferredTime},
            "preferences": {"learningStyle": "循序渐进", "difficultyPreference": "适中"},
        }

    # 2. 获取知识库所有节点
    nodes_result = await db.execute(
        select(KBNode).where(KBNode.kb_id == uuid.UUID(kb_id))
    )
    all_nodes = nodes_result.scalars().all()

    if not all_nodes:
        return StudyPlanResponse(
            id="", kbId=kb_id, title="空计划",
            totalDays=0, dailyMinutes=daily_minutes,
            startDate=date.today().isoformat(),
            endDate=date.today().isoformat(),
            overallGoal="知识库为空，请先添加内容",
        )

    # 3. 获取到期复习项
    due_reviews = await SRSService.get_due_reviews(db, user.id, uuid.UUID(kb_id))

    # 4. 按重要性和难度排序节点
    sorted_nodes = sorted(all_nodes, key=lambda n: (n.importance, -n.difficulty), reverse=True)

    # 5. 计算总学习量和天数
    total_new_nodes = len([n for n in all_nodes if n.status == "new"])
    review_count = len(due_reviews)
    total_items = total_new_nodes + review_count
    
    # 每天能学多少个节点（基于用户设置的每日学习时间）
    nodes_per_day = max(1, daily_minutes // 15)  # 假设每个节点约15分钟
    total_days = max(1, math.ceil(total_new_nodes / nodes_per_day))

    # 6. 生成每日计划
    daily_plans = []
    node_index = 0
    review_index = 0

    for day in range(total_days):
        day_date = date.today() + timedelta(days=day)
        day_items = []
        
        # 新学内容
        new_count = min(nodes_per_day, len(sorted_nodes) - node_index)
        for i in range(new_count):
            if node_index < len(sorted_nodes):
                node = sorted_nodes[node_index]
                day_items.append(DailyPlanItem(
                    nodeId=str(node.id),
                    nodeTitle=node.title,
                    type="learn",
                    estimatedMinutes=15,
                    description=f"学习「{node.title}」，理解核心概念",
                ))
                node_index += 1
        
        # 复习内容（均匀分配）
        if due_reviews and day < total_days:
            reviews_per_day = max(1, review_count // total_days)
            for i in range(reviews_per_day):
                if review_index < len(due_reviews):
                    review = due_reviews[review_index]
                    day_items.append(DailyPlanItem(
                        nodeId=str(review.node_id),
                        nodeTitle=f"复习节点",
                        type="review",
                        estimatedMinutes=10,
                        description=f"复习已学内容，巩固记忆（记忆保持率: {int(review.retention_rate * 100)}%）",
                    ))
                    review_index += 1

        total_minutes = sum(item.estimatedMinutes for item in day_items)
        
        daily_plans.append(DailyPlan(
            date=day_date.isoformat(),
            dayNumber=day + 1,
            totalMinutes=total_minutes,
            items=day_items,
            summary=f"第{day + 1}天：学习{new_count}个新知识点" + (f"，复习{reviews_per_day}个知识点" if review_index > 0 else ""),
        ))

    # 7. 生成阶段划分
    phases = []
    if total_days <= 7:
        phases = [
            {"name": "基础学习", "days": f"第1-{total_days}天", "description": "系统学习所有知识点"},
        ]
    elif total_days <= 14:
        phases = [
            {"name": "基础学习", "days": f"第1-{total_days // 2}天", "description": "掌握核心基础知识"},
            {"name": "巩固提升", "days": f"第{total_days // 2 + 1}-{total_days}天", "description": "深入理解和应用"},
        ]
    else:
        phases = [
            {"name": "基础学习", "days": f"第1-{total_days // 3}天", "description": "掌握核心基础知识"},
            {"name": "巩固提升", "days": f"第{total_days // 3 + 1}-{total_days * 2 // 3}天", "description": "深入理解和应用"},
            {"name": "综合复习", "days": f"第{total_days * 2 // 3 + 1}-{total_days}天", "description": "全面复习和查漏补缺"},
        ]

    # 8. 获取知识库标题
    kb_result = await db.execute(
        select(KnowledgeBase).where(KnowledgeBase.id == uuid.UUID(kb_id))
    )
    kb = kb_result.scalar_one_or_none()
    kb_title = kb.title if kb else "学习计划"

    return StudyPlanResponse(
        id=str(uuid.uuid4()),
        kbId=kb_id,
        title=f"{kb_title} - 学习计划",
        totalDays=total_days,
        dailyMinutes=daily_minutes,
        startDate=date.today().isoformat(),
        endDate=(date.today() + timedelta(days=total_days - 1)).isoformat(),
        overallGoal=f"在{total_days}天内掌握{kb_title}的{total_new_nodes}个知识点，每天学习{daily_minutes}分钟",
        phases=phases,
        dailyPlans=daily_plans,
        status="active",
    )


@router.get("/plan/{kb_id}", response_model=StudyPlanResponse)
async def get_study_plan(
    kb_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取学习计划（如果没有则自动生成）"""
    import math
    from datetime import date, timedelta
    from app.models.user import UserProfile
    from app.services.srs_service import SRSService

    # 检查是否已有该KB的活跃计划
    result = await db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user.id,
            LearningPath.kb_id == uuid.UUID(kb_id),
            LearningPath.status == "active",
        )
    )
    existing = result.scalar_one_or_none()
    
    if existing:
        # 返回已有计划
        return StudyPlanResponse(
            id=str(existing.id),
            kbId=kb_id,
            title=existing.title,
            totalDays=0,
            dailyMinutes=30,
            startDate=existing.created_at.date().isoformat() if existing.created_at else date.today().isoformat(),
            endDate=date.today().isoformat(),
            overallGoal="继续完成学习计划",
            phases=[],
            dailyPlans=[],
            status=existing.status,
        )
    
    # 自动生成新计划
    return await generate_study_plan(
        body=GeneratePlanRequest(kbId=kb_id, dailyMinutes=30),
        user=user,
        db=db,
    )
