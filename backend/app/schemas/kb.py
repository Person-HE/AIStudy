from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class KnowledgeBaseCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    title: str
    description: str = ""


class KnowledgeBaseUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    title: str | None = None
    description: str | None = None


class KnowledgeBaseResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    userId: str
    title: str
    description: str
    createdAt: str
    updatedAt: str


class KBNodeCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    parentId: str | None = None
    title: str
    content: str = ""
    importance: int = 3
    difficulty: int = 3
    status: str = "new"
    tags: list[str] = []


class KBNodeUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    title: str | None = None
    content: str | None = None
    importance: int | None = None
    difficulty: int | None = None
    status: str | None = None
    tags: list[str] | None = None


class KBNodeTreeResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    kbId: str
    parentId: str | None
    title: str
    importance: int
    difficulty: int
    status: str
    tags: list[str]
    children: list[KBNodeTreeResponse]


class KBNodeResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    kbId: str
    parentId: str | None
    title: str
    content: str
    importance: int
    difficulty: int
    status: str
    tags: list[str]
    children: list[KBNodeResponse] | None = None


class KBGraphResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    nodes: list[dict]
    links: list[dict]


class AIGenerateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    topic: str
    count: int = 3
