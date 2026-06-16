from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.api.v1.router import api_router

connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_async_engine(settings.DATABASE_URL, echo=False, connect_args=connect_args)
async_session = async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from sqlalchemy import text
    from app.models.base import Base
    from app.config import settings
    # 确保所有模型被导入，create_all 才能创建对应表
    import app.models.user  # noqa: F401
    import app.models.kb  # noqa: F401
    import app.models.learning  # noqa: F401
    import app.models.assessment  # noqa: F401
    import app.models.note  # noqa: F401
    import app.models.behavior  # noqa: F401
    import app.models.study  # noqa: F401
    import app.models.guide  # noqa: F401

    async with engine.begin() as conn:
        if settings.DATABASE_URL.startswith("sqlite"):
            # For SQLite: drop old tables that have changed schema, then recreate
            # Check if micro_goals table has the old foreign key (kb_nodes instead of path_documents)
            try:
                result = await conn.execute(text(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='micro_goals'"
                ))
                row = result.fetchone()
                if row and 'kb_nodes' in row[0]:
                    # Old schema detected - drop tables that need schema changes
                    await conn.execute(text("DROP TABLE IF EXISTS knowledge_cards"))
                    await conn.execute(text("DROP TABLE IF EXISTS micro_goals"))
                    await conn.execute(text("DROP TABLE IF EXISTS path_documents"))
                    await conn.execute(text("DROP TABLE IF EXISTS learning_paths"))
            except Exception:
                pass
            await conn.run_sync(Base.metadata.create_all)
        else:
            await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title="MOJI AI Study", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
async def health_check():
    return {"status": "ok"}
