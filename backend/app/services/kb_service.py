import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.kb import KBNode, KnowledgeBase
from app.schemas.kb import KBNodeCreate, KBNodeUpdate, KnowledgeBaseCreate, KnowledgeBaseUpdate


class KBService:
    @staticmethod
    async def get_knowledge_bases(db: AsyncSession, user_id: uuid.UUID) -> list[KnowledgeBase]:
        result = await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.user_id == user_id).order_by(KnowledgeBase.updated_at.desc())
        )
        return list(result.scalars().all())

    @staticmethod
    async def create_knowledge_base(db: AsyncSession, user_id: uuid.UUID, data: KnowledgeBaseCreate) -> KnowledgeBase:
        kb = KnowledgeBase(
            user_id=user_id,
            title=data.title,
            description=data.description,
        )
        db.add(kb)
        await db.commit()
        await db.refresh(kb)
        return kb

    @staticmethod
    async def update_knowledge_base(db: AsyncSession, kb_id: uuid.UUID, data: KnowledgeBaseUpdate) -> KnowledgeBase:
        result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
        kb = result.scalar_one_or_none()
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(kb, field, value)
        await db.commit()
        await db.refresh(kb)
        return kb

    @staticmethod
    async def delete_knowledge_base(db: AsyncSession, kb_id: uuid.UUID) -> None:
        result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
        kb = result.scalar_one_or_none()
        await db.delete(kb)
        await db.commit()

    @staticmethod
    async def get_kb_nodes_tree(db: AsyncSession, kb_id: uuid.UUID) -> list[KBNode]:
        result = await db.execute(
            select(KBNode).where(KBNode.kb_id == kb_id).order_by(KBNode.sort_order)
        )
        all_nodes = list(result.scalars().all())

        def remove_content(node_dict: dict) -> dict:
            node_dict.pop("content", None)
            children = node_dict.get("children", [])
            if children:
                node_dict["children"] = [remove_content(c) for c in children]
            return node_dict

        node_map: dict[uuid.UUID, dict] = {}
        root_nodes: list[dict] = []

        for node in all_nodes:
            node_dict = {
                "id": str(node.id),
                "kbId": str(node.kb_id),
                "parentId": str(node.parent_id) if node.parent_id else None,
                "title": node.title,
                "importance": node.importance,
                "difficulty": node.difficulty,
                "status": node.status,
                "tags": node.tags if node.tags else [],
                "children": [],
            }
            node_map[node.id] = node_dict

        for node in all_nodes:
            node_dict = node_map[node.id]
            if node.parent_id and node.parent_id in node_map:
                node_map[node.parent_id]["children"].append(node_dict)
            else:
                root_nodes.append(node_dict)

        return [remove_content(n) for n in root_nodes]

    @staticmethod
    async def get_kb_node(db: AsyncSession, node_id: uuid.UUID) -> KBNode | None:
        result = await db.execute(select(KBNode).where(KBNode.id == node_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def create_kb_node(db: AsyncSession, kb_id: uuid.UUID, data: KBNodeCreate) -> KBNode:
        node = KBNode(
            kb_id=kb_id,
            parent_id=uuid.UUID(data.parentId) if data.parentId else None,
            title=data.title,
            content=data.content,
            importance=data.importance,
            difficulty=data.difficulty,
            status=data.status,
            tags=data.tags,
        )
        db.add(node)
        await db.commit()
        await db.refresh(node)
        return node

    @staticmethod
    async def update_kb_node(db: AsyncSession, node_id: uuid.UUID, data: KBNodeUpdate) -> KBNode:
        result = await db.execute(select(KBNode).where(KBNode.id == node_id))
        node = result.scalar_one_or_none()
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(node, field, value)
        await db.commit()
        await db.refresh(node)
        return node

    @staticmethod
    async def delete_kb_node(db: AsyncSession, node_id: uuid.UUID) -> None:
        result = await db.execute(select(KBNode).where(KBNode.id == node_id))
        node = result.scalar_one_or_none()
        await db.delete(node)
        await db.commit()

    @staticmethod
    async def get_kb_graph(db: AsyncSession, kb_id: uuid.UUID) -> dict:
        result = await db.execute(select(KBNode).where(KBNode.kb_id == kb_id))
        all_nodes = list(result.scalars().all())

        graph_nodes = []
        for node in all_nodes:
            graph_nodes.append({
                "id": str(node.id),
                "name": node.title,
                "val": node.importance,
            })

        tag_to_nodes: dict[str, list[str]] = defaultdict(list)
        for node in all_nodes:
            if node.tags:
                for tag in node.tags:
                    tag_to_nodes[tag].append(str(node.id))

        links = []
        seen_pairs: set[tuple[str, str]] = set()
        for tag, node_ids in tag_to_nodes.items():
            for i in range(len(node_ids)):
                for j in range(i + 1, len(node_ids)):
                    pair = tuple(sorted([node_ids[i], node_ids[j]]))
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        links.append({
                            "source": pair[0],
                            "target": pair[1],
                            "tag": tag,
                        })

        return {"nodes": graph_nodes, "links": links}
