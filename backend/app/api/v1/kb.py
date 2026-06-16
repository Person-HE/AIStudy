import uuid
import re

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.models.kb import KBNode
from app.schemas.kb import (
    AIGenerateRequest,
    KBGraphResponse,
    KBNodeCreate,
    KBNodeResponse,
    KBNodeTreeResponse,
    KBNodeUpdate,
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)
from app.services.kb_service import KBService
from app.agents.parser import ParserAgent
from app.agents.shared.context import build_agent_context

router = APIRouter(prefix="/kb", tags=["knowledge-base"])


@router.get("/", response_model=list[KnowledgeBaseResponse])
async def list_knowledge_bases(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    kbs = await KBService.get_knowledge_bases(db, current_user.id)
    return [
        KnowledgeBaseResponse(
            id=str(kb.id),
            userId=str(kb.user_id),
            title=kb.title,
            description=kb.description,
            createdAt=kb.created_at.isoformat(),
            updatedAt=kb.updated_at.isoformat(),
        )
        for kb in kbs
    ]


@router.post("/", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    data: KnowledgeBaseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    kb = await KBService.create_knowledge_base(db, current_user.id, data)
    return KnowledgeBaseResponse(
        id=str(kb.id),
        userId=str(kb.user_id),
        title=kb.title,
        description=kb.description,
        createdAt=kb.created_at.isoformat(),
        updatedAt=kb.updated_at.isoformat(),
    )


@router.put("/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    kb_id: uuid.UUID,
    data: KnowledgeBaseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    kb = await KBService.update_knowledge_base(db, kb_id, data)
    if kb is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found",
        )
    return KnowledgeBaseResponse(
        id=str(kb.id),
        userId=str(kb.user_id),
        title=kb.title,
        description=kb.description,
        createdAt=kb.created_at.isoformat(),
        updatedAt=kb.updated_at.isoformat(),
    )


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_base(
    kb_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await KBService.delete_knowledge_base(db, kb_id)


@router.get("/{kb_id}/nodes/tree", response_model=list[KBNodeTreeResponse])
async def get_nodes_tree(
    kb_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await KBService.get_kb_nodes_tree(db, kb_id)


@router.get("/nodes/{node_id}", response_model=KBNodeResponse)
async def get_node(
    node_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    node = await KBService.get_kb_node(db, node_id)
    if node is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Node not found",
        )
    return KBNodeResponse(
        id=str(node.id),
        kbId=str(node.kb_id),
        parentId=str(node.parent_id) if node.parent_id else None,
        title=node.title,
        content=node.content,
        importance=node.importance,
        difficulty=node.difficulty,
        status=node.status,
        tags=node.tags if node.tags else [],
    )


@router.post("/{kb_id}/nodes", response_model=KBNodeResponse, status_code=status.HTTP_201_CREATED)
async def create_node(
    kb_id: uuid.UUID,
    data: KBNodeCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    node = await KBService.create_kb_node(db, kb_id, data)
    return KBNodeResponse(
        id=str(node.id),
        kbId=str(node.kb_id),
        parentId=str(node.parent_id) if node.parent_id else None,
        title=node.title,
        content=node.content,
        importance=node.importance,
        difficulty=node.difficulty,
        status=node.status,
        tags=node.tags if node.tags else [],
    )


@router.put("/nodes/{node_id}", response_model=KBNodeResponse)
async def update_node(
    node_id: uuid.UUID,
    data: KBNodeUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    node = await KBService.update_kb_node(db, node_id, data)
    if node is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Node not found",
        )
    return KBNodeResponse(
        id=str(node.id),
        kbId=str(node.kb_id),
        parentId=str(node.parent_id) if node.parent_id else None,
        title=node.title,
        content=node.content,
        importance=node.importance,
        difficulty=node.difficulty,
        status=node.status,
        tags=node.tags if node.tags else [],
    )


@router.delete("/nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_node(
    node_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await KBService.delete_kb_node(db, node_id)


@router.get("/{kb_id}/graph", response_model=KBGraphResponse)
async def get_graph(
    kb_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await KBService.get_kb_graph(db, kb_id)


@router.post("/{kb_id}/ai/generate", response_model=list[KBNodeResponse])
async def ai_generate(
    kb_id: uuid.UUID,
    data: AIGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    state = {"user_id": str(current_user.id), "kb_id": str(kb_id)}
    context = await build_agent_context(state, db)
    parser = ParserAgent()
    result = await parser.execute(context, task="generate", topic=data.topic, kb_id=str(kb_id))

    created_nodes = []
    for node_data in result.get("nodes", []):
        node_create = KBNodeCreate(
            title=node_data.get("title", ""),
            content=node_data.get("content", ""),
            importance=node_data.get("importance", 3),
            difficulty=node_data.get("difficulty", 3),
            status=node_data.get("status", "new"),
            tags=node_data.get("tags", []),
        )
        node = await KBService.create_kb_node(db, kb_id, node_create)
        created_nodes.append(
            KBNodeResponse(
                id=str(node.id),
                kbId=str(node.kb_id),
                parentId=str(node.parent_id) if node.parent_id else None,
                title=node.title,
                content=node.content,
                importance=node.importance,
                difficulty=node.difficulty,
                status=node.status,
                tags=node.tags if node.tags else [],
            )
        )
    return created_nodes


def _parse_md_to_nodes(md_content: str) -> list[dict]:
    """Parse markdown content into KB nodes based on heading structure.

    Rules:
    - H1 (# ) → used as KB title hint (not a node)
    - H2 (## ) → parent node
    - H3 (### ) → child node under nearest H2
    - Content between headings → node content
    """
    lines = md_content.split("\n")
    nodes: list[dict] = []
    current_h2: dict | None = None
    current_h3: dict | None = None
    content_buffer: list[str] = []

    def flush_content():
        nonlocal content_buffer
        text = "\n".join(content_buffer).strip()
        content_buffer = []
        return text

    def get_tags_from_heading(heading: str) -> list[str]:
        tags = []
        if re.search(r"[A-Za-z]", heading):
            tags.append("英文")
        if any(kw in heading for kw in ["原理", "机制", "理论", "算法"]):
            tags.append("核心概念")
        if any(kw in heading for kw in ["实践", "实战", "应用", "案例"]):
            tags.append("实践")
        if any(kw in heading for kw in ["数学", "公式", "推导"]):
            tags.append("数学基础")
        return tags if tags else ["未分类"]

    for line in lines:
        h3_match = re.match(r"^###\s+(.+)$", line)
        h2_match = re.match(r"^##\s+(.+)$", line)
        h1_match = re.match(r"^#\s+(.+)$", line)

        if h1_match:
            continue  # skip H1, used as title

        if h2_match:
            # Flush previous content
            text = flush_content()
            if current_h3 and text:
                current_h3["content"] = text
                current_h3 = None
            elif current_h2 and text:
                current_h2["content"] = text

            title = h2_match.group(1).strip()
            current_h2 = {
                "title": title,
                "content": "",
                "importance": 4,
                "difficulty": 3,
                "tags": get_tags_from_heading(title),
                "children": [],
            }
            current_h3 = None
            nodes.append(current_h2)

        elif h3_match:
            # Flush previous content
            text = flush_content()
            if current_h3 and text:
                current_h3["content"] = text

            title = h3_match.group(1).strip()
            current_h3 = {
                "title": title,
                "content": "",
                "importance": 3,
                "difficulty": 2,
                "tags": get_tags_from_heading(title),
            }
            if current_h2:
                current_h2["children"].append(current_h3)
            else:
                # No H2 parent, create a wrapper
                current_h2 = {
                    "title": title,
                    "content": "",
                    "importance": 3,
                    "difficulty": 3,
                    "tags": get_tags_from_heading(title),
                    "children": [],
                }
                nodes.append(current_h2)
                current_h3 = None  # content goes to H2

        else:
            content_buffer.append(line)

    # Flush remaining content
    text = flush_content()
    if current_h3 and text:
        current_h3["content"] = text
    elif current_h2 and text:
        current_h2["content"] = text

    # If no headings found, treat entire content as a single node
    if not nodes and md_content.strip():
        title_match = re.match(r"^#\s+(.+)$", md_content, re.MULTILINE)
        title = title_match.group(1).strip() if title_match else "导入的文档"
        content = re.sub(r"^#\s+.+\n?", "", md_content, count=1).strip() if title_match else md_content.strip()
        nodes.append({
            "title": title,
            "content": content,
            "importance": 3,
            "difficulty": 3,
            "tags": ["导入文档"],
            "children": [],
        })

    return nodes


@router.post("/{kb_id}/import-md", response_model=list[KBNodeResponse])
async def import_markdown(
    kb_id: uuid.UUID,
    data: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Import markdown content and create KB nodes from heading structure."""
    md_content = data.get("content", "")
    if not md_content.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Markdown content is empty",
        )

    parsed_nodes = _parse_md_to_nodes(md_content)
    created_nodes: list[KBNodeResponse] = []

    for node_data in parsed_nodes:
        children = node_data.pop("children", [])

        # Create parent node
        parent_create = KBNodeCreate(
            title=node_data["title"],
            content=node_data.get("content", ""),
            importance=node_data.get("importance", 3),
            difficulty=node_data.get("difficulty", 3),
            status="new",
            tags=node_data.get("tags", ["导入"]),
        )
        parent_node = await KBService.create_kb_node(db, kb_id, parent_create)
        created_nodes.append(
            KBNodeResponse(
                id=str(parent_node.id),
                kbId=str(parent_node.kb_id),
                parentId=str(parent_node.parent_id) if parent_node.parent_id else None,
                title=parent_node.title,
                content=parent_node.content,
                importance=parent_node.importance,
                difficulty=parent_node.difficulty,
                status=parent_node.status,
                tags=parent_node.tags if parent_node.tags else [],
            )
        )

        # Create child nodes
        for child_data in children:
            child_create = KBNodeCreate(
                parentId=str(parent_node.id),
                title=child_data["title"],
                content=child_data.get("content", ""),
                importance=child_data.get("importance", 3),
                difficulty=child_data.get("difficulty", 2),
                status="new",
                tags=child_data.get("tags", ["导入"]),
            )
            child_node = await KBService.create_kb_node(db, kb_id, child_create)
            created_nodes.append(
                KBNodeResponse(
                    id=str(child_node.id),
                    kbId=str(child_node.kb_id),
                    parentId=str(child_node.parent_id) if child_node.parent_id else None,
                    title=child_node.title,
                    content=child_node.content,
                    importance=child_node.importance,
                    difficulty=child_node.difficulty,
                    status=child_node.status,
                    tags=child_node.tags if child_node.tags else [],
                )
            )

    return created_nodes
