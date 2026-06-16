import asyncio
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import AsyncSessionLocal
from app.models.user import User, UserProfile
from app.models.kb import KnowledgeBase, KBNode
from app.core.security import get_password_hash


async def seed():
    async with AsyncSessionLocal() as db:
        user_id = uuid4()
        user = User(
            id=user_id,
            username="testuser",
            email="test@moji.study",
            hashed_password=get_password_hash("test123"),
        )
        db.add(user)
        await db.flush()

        profile = UserProfile(
            user_id=user_id,
            learning_status={"role": "学生", "currentLevel": "入门", "primaryGoal": "考试考证"},
            pain_points=["注意力不集中", "难以坚持"],
            schedule={"availableDays": ["Monday", "Wednesday", "Weekend"], "dailyHours": 2, "preferredTime": "Evening"},
            preferences={"learningStyle": "视觉型", "difficultyPreference": "循序渐进"},
        )
        db.add(profile)

        kb_id = uuid4()
        kb = KnowledgeBase(id=kb_id, user_id=user_id, title="前端架构体系", description="记录前端工程化与架构设计的相关知识")
        db.add(kb)
        await db.flush()

        nodes = [
            KBNode(id=uuid4(), kb_id=kb_id, title="网络协议基础", content="# 网络协议基础\n\nTCP/IP 是互联网的基础协议...", importance=5, difficulty=4, status="new", tags=["网络", "基础"]),
            KBNode(id=uuid4(), kb_id=kb_id, title="React 组件设计", content="# React 组件设计\n\n组件是 React 的核心概念...", importance=5, difficulty=3, status="new", tags=["React", "组件"]),
            KBNode(id=uuid4(), kb_id=kb_id, title="TypeScript 类型系统", content="# TypeScript 类型系统\n\nTypeScript 为 JavaScript 添加了静态类型...", importance=4, difficulty=4, status="new", tags=["TypeScript", "类型"]),
        ]
        for node in nodes:
            db.add(node)

        await db.commit()
        print(f"Seed data created successfully!")
        print(f"  User: testuser / test123")
        print(f"  KB: {kb_id}")


if __name__ == "__main__":
    asyncio.run(seed())
