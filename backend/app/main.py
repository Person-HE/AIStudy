"""FastAPI 入口：/api 路由挂载、前端静态托管（SPA fallback）、单机单端口运行。

对应设计：architecture.md §4.1（127.0.0.1 单端口部署）、§8（目录结构）。
红线：监听地址固定 127.0.0.1，禁止通配地址（constitution）。
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse, Response

from app.config import settings

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(settings.data_dir)
DB_PATH = DATA_DIR / "aistudy.db"  # ops §1：SQLite 单文件位于数据目录
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"

HOST = "127.0.0.1"  # 红线：固定回环，禁止通配地址
PORT = settings.port

DATA_SUBDIRS = ("files", "backups", "logs")


def ensure_data_dirs(base: Path | None = None) -> Path:
    """首次运行自动创建 data/ 与 files/、backups/、logs/ 三子目录（T-001 规则 6）。"""
    root = base if base is not None else DATA_DIR
    for sub in DATA_SUBDIRS:
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


class SPAStaticFiles(StaticFiles):
    """静态托管 + SPA fallback：非 /api 前缀的未知路径回退 index.html（T-001 规则 2）。

    /api 前缀必须回 404（走统一错误格式，由 T-006 全局 handler 承接），
    否则未匹配的业务路径会被壳页吞掉。
    """

    async def get_response(self, path: str, scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except Exception:
            norm = path.replace("\\", "/")
            if norm.startswith("api/") or norm == "api":
                raise
            index = Path(self.directory) / "index.html"
            if index.exists():
                return FileResponse(index)
            raise


api_router = APIRouter(prefix="/api/v1")
# 业务路由由各域任务挂载（本任务边界：不写任何业务路由）。


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ensure_data_dirs()
    from app.core.migrate import run_migrations

    run_migrations(DB_PATH)  # T-003：启动自动跑迁移（幂等）
    yield


app = FastAPI(title="AI 全程伴学平台", version="0.1.0", lifespan=lifespan)

from app.core.errors import register_handlers  # noqa: E402

register_handlers(app)  # T-006：统一错误框架（先日志后响应）

app.include_router(api_router)

if FRONTEND_DIST.is_dir():
    app.mount("/", SPAStaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


def main() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=True)


if __name__ == "__main__":
    main()
