"""FastAPI 入口：/api 路由挂载、前端静态托管（SPA fallback）、单机单端口运行。

对应设计：architecture.md §4.1（127.0.0.1 单端口部署）、§8（目录结构）。
红线：监听地址固定 127.0.0.1，禁止通配地址（constitution）。
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import FileResponse, Response

from app.config import settings
from app.core import logging as app_logging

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
# 业务路由由各域任务挂载；scaffold 期含 users（T-005）与 jobs 状态查询（T-008）。
from app.modules.users.router import router as users_router  # noqa: E402
from app.modules.jobs.router import router as jobs_router  # noqa: E402
from app.modules.push.router import router as push_router  # noqa: E402  # T-013：VAPID 公钥下发
from app.modules.diagnostics.router import router as diagnostics_router  # noqa: E402  # T-021：定域诊断
from app.modules.goals.router import router as goals_router  # noqa: E402  # T-024：goals API
from app.modules.plans.router import router as plans_router  # noqa: E402  # T-025：today/plans/checklist
from app.modules.points.router import router as points_router  # noqa: E402  # T-026：points/complete
from app.modules.check.router import router as check_router  # noqa: E402  # T-051：检域开检
from app.modules.records.router import router as records_router  # noqa: E402  # T-061：记录聚合
from app.modules.review.router import router as review_router  # noqa: E402  # T-073：复习完成 retune
from app.modules.events.router import router as events_router  # noqa: E402  # T-081：行为批量上报
from app.modules.monitoring.router import router as monitoring_router  # noqa: E402  # T-082：失焦分级决策
from app.modules.achievement.router import router as achievement_router  # noqa: E402  # T-062：成就
from app.modules.notifications.router import router as notifications_router  # noqa: E402  # T-091：站内通知（导入即注册 on_review_due 钩子）
from app.modules.kbs.router import router as kbs_router  # noqa: E402  # T-031：知识库 CRUD
from app.modules.files.router import router as files_router  # noqa: E402  # T-042：媒体文件下载（契约外 +1=55 登记）
from app.modules.data.router import router as data_router  # noqa: E402  # T-101：数据导出（§11）
from app.modules.admin.router import router as admin_router  # noqa: E402  # T-105：本机运维（§12）
from app.modules.learner.router import router as learner_router  # noqa: E402  # S1：学习者模型（只读域面）
from app.modules.agent.router import router as agent_router  # noqa: E402  # S2：影子提案核对面
import app.modules.agent.tools  # noqa: E402,F401  # S3：工具注册表导入即订阅复检池化钩子
from app.jobs.worker import run_worker  # noqa: E402  # T-008：lifespan 启动后台 worker
import app.jobs.tasks.decompose  # noqa: E402,F401  # T-023：decompose 任务体，导入即 register
import app.jobs.tasks.parse_doc  # noqa: E402,F401  # T-032：parse_doc 任务体，导入即 register
import app.jobs.tasks.expand_doc  # noqa: E402,F401  # T-033：expand_doc 任务体，导入即 register
import app.jobs.tasks.gen_media  # noqa: E402,F401  # T-042：gen_text/gen_video/gen_animation 任务体，导入即 register
import app.jobs.tasks.review_schedule  # noqa: E402,F401  # T-071：复习排期钩子，导入即 register
import app.jobs.tasks.review_dispatch  # noqa: E402,F401  # T-072：到期扫描自续任务体，导入即 register
import app.jobs.tasks.notice_dispatch  # noqa: E402,F401  # T-092：督学提醒派发自续任务体，导入即 register
import app.jobs.tasks.backup  # noqa: E402,F401  # T-104：每日备份自续任务体，导入即 register
import app.jobs.tasks.purge_soft_deleted  # noqa: E402,F401  # T-103：软删 30 天物理清理任务体，导入即 register
import app.jobs.tasks.health_print  # noqa: E402,F401  # T-106：10min 控制台摘要自续任务体，导入即 register

api_router.include_router(users_router)
api_router.include_router(review_router)
api_router.include_router(jobs_router)
api_router.include_router(push_router)
api_router.include_router(diagnostics_router)
api_router.include_router(goals_router)
api_router.include_router(plans_router)
api_router.include_router(points_router)
api_router.include_router(check_router)
api_router.include_router(records_router)
api_router.include_router(events_router)
api_router.include_router(monitoring_router)
api_router.include_router(achievement_router)
api_router.include_router(notifications_router)
api_router.include_router(kbs_router)
api_router.include_router(files_router)
api_router.include_router(data_router)
api_router.include_router(admin_router)
api_router.include_router(learner_router)
api_router.include_router(agent_router)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ensure_data_dirs()
    app_logging.set_log_dir(DATA_DIR)  # T-009：日志落 data/logs
    app_logging.purge_old_logs()  # T-009：清理 14 天前日志
    from app.core import db
    from app.core.migrate import run_migrations
    from app.core.vapid import ensure_vapid_keys
    from app.modules.users.service import ensure_local_user

    ensure_vapid_keys()  # T-013：首运行生成 VAPID 密钥对写 .env，重启不变（ops §7）
    run_migrations(DB_PATH)  # T-003：启动自动跑迁移（幂等）
    await db.open_db(DB_PATH)  # T-004：data 层单连接
    await ensure_local_user()  # T-005：首访建号 + LOCAL_USER_ID 绑定（security §2）
    from app.jobs.tasks.review_dispatch import ensure_schedule as ensure_dispatch

    await ensure_dispatch()  # T-072：无 in-flight 则补一期（重启不重复）
    from app.jobs.tasks.notice_dispatch import ensure_schedule as ensure_notice

    await ensure_notice()  # T-092：督学 tick 每分钟自续；重启恢复当日已发窗口
    from app.jobs.tasks.backup import ensure_schedule as ensure_backup

    await ensure_backup()  # T-104：每日 03:00±5min 窗型备份；重启补跑（同日幂等）
    from app.jobs.tasks.purge_soft_deleted import ensure_schedule as ensure_purge

    await ensure_purge()  # T-103：启动 purge 一次 + 自续每日；软删 30 天过期物理清
    from app.jobs.tasks.health_print import ensure_schedule as ensure_health

    await ensure_health()  # T-106：启动首印一行 [health] 摘要 + 自续 10min
    from app.jobs.tasks.agent_cycle import ensure_schedule as ensure_agent

    await ensure_agent()  # S2：智能体影子循环 10min 自续；重启恢复 in-flight 不重复
    worker_stop = asyncio.Event()
    worker_task = asyncio.create_task(run_worker(stop_event=worker_stop))  # T-008：启动后台 worker
    yield
    worker_stop.set()  # 优雅停机：等待在飞任务 ≤30s
    try:
        await asyncio.wait_for(worker_task, timeout=30)
    except asyncio.TimeoutError:
        worker_task.cancel()
    await db.close_db()


app = FastAPI(title="AI 全程伴学平台", version="0.1.0", lifespan=lifespan)

from app.core.errors import register_handlers  # noqa: E402
from app.core.auth_middleware import LocalIdentityMiddleware  # noqa: E402

register_handlers(app)  # T-006：统一错误框架（先日志后响应）


async def request_logging_middleware(request: Request, call_next):
    """T-009：每请求落一条 JSON 日志（time/level/code/trace_id/duration_ms/msg）。

    trace_id/duration_ms 由 T-006 的 trace_middleware 写入 request.state；
    error_code 由 T-006 错误 handler 写入 request.state（成功请求留空→记 200）。
    """
    response = await call_next(request)
    trace_id = getattr(request.state, "trace_id", None)
    duration_ms = getattr(request.state, "duration_ms", None)
    error_code = getattr(request.state, "error_code", None)
    code = error_code if error_code is not None else response.status_code
    level = "error" if error_code is not None else "info"
    app_logging.log_event(level, code, f"{request.method} {request.url.path}",
                          trace_id=trace_id, duration_ms=duration_ms)
    return response


app.add_middleware(BaseHTTPMiddleware, dispatch=request_logging_middleware)  # T-009
app.add_middleware(LocalIdentityMiddleware)  # T-005：签名 cookie 身份（HttpOnly+Lax）

app.include_router(api_router)

if FRONTEND_DIST.is_dir():
    app.mount("/", SPAStaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


def main() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=True)


if __name__ == "__main__":
    main()
