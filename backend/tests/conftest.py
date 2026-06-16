import asyncio
from uuid import uuid4

import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import event, JSON, String, Text

from app.models.base import Base
from app.models.user import User, UserProfile
from app.core.security import get_password_hash
from app.main import app


TEST_DATABASE_URL = "sqlite+aiosqlite:///./test.db"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestSessionLocal = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@event.listens_for(test_engine.sync_engine, "before_cursor_execute")
def _receive_before_cursor_execute(conn, cursor, statement, params, context, executemany):
    # Replace PostgreSQL-specific type rendering for SQLite
    pass


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(autouse=True)
async def setup_database():
    # Patch PostgreSQL-specific column types for SQLite compatibility
    type_map = {}
    for table in Base.metadata.tables.values():
        for column in table.columns:
            col_type = column.type
            type_name = type(col_type).__name__
            if type_name == "JSONB":
                type_map[column] = column.type
                column.type = JSON()
            elif type_name == "UUID":
                type_map[column] = column.type
                column.type = String(36)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    # Restore original types
    for column, original_type in type_map.items():
        column.type = original_type


@pytest.fixture
async def db_session():
    async with TestSessionLocal() as session:
        yield session


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def auth_token(client):
    user_data = {"username": f"testuser_{uuid4().hex[:8]}", "password": "test123"}
    await client.post("/api/auth/register", json=user_data)
    response = await client.post("/api/auth/login", json=user_data)
    return response.json().get("access_token", "")


@pytest.fixture
async def auth_headers(auth_token):
    return {"Authorization": f"Bearer {auth_token}"}
