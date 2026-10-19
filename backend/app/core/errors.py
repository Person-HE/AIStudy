"""错误框架（T-006 规则 1/3/4）：AppError + 全局 handler + SSE 错误事件。

原则（error-handling §1）：
1. 不吞错——任何异常先落结构化日志（code/trace_id/duration_ms）再回用户；
2. 两层消息——message 给用户看中文，内部原因进 details/日志；
3. 失败响应格式统一 {"code","message","details"}；5xx 不回 traceback。
"""
from __future__ import annotations

import json
import traceback
import uuid
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core import logging as app_logging
from app.core.error_codes import ALL_CODES, ErrorCode, check_registry_continuous

BODY_FIELDS = ("code", "message", "details")


class AppError(Exception):
    """场景错误：码必查 error-handling §2 注册表，禁止私加。"""

    def __init__(
        self,
        code: ErrorCode | str,
        *,
        details: Optional[dict[str, Any]] = None,
        message: Optional[str] = None,
        http_status: Optional[int] = None,
    ) -> None:
        self.code = ErrorCode.by_name(code) if isinstance(code, str) else code
        self.details = details or {}
        self.message = message or self.code.message
        self.http_status = http_status if http_status is not None else self.code.http_status
        super().__init__(f"{self.code.name}: {self.message}")

    def to_body(self) -> dict[str, Any]:
        return {"code": self.code.name, "message": self.message, "details": self.details}

    def to_sse_event(self) -> str:
        """SSE 通道错误（契约）：event: error + data:{code,message,...}，复用同一码表。"""
        return f"event: error\ndata: {json.dumps(self.to_body(), ensure_ascii=False)}\n\n"


def _log_error(request: Request, err: AppError) -> None:
    """先日志后响应（§1 原则 1）。trace_id/duration_ms 由中间件写入 state。

    经 T-009 `log_event` 落结构化 JSON 行（域末 L2 审计修正：stdlib logger 无
    Handler，details 内部原因此前不落盘）；details 走 sanitize 脱敏。
    """
    trace_id = getattr(request.state, "trace_id", "")
    duration_ms = getattr(request.state, "duration_ms", None)
    app_logging.log_event(
        "error",
        err.code.name,
        err.message,
        trace_id=trace_id,
        duration_ms=duration_ms,
        **{"path": request.url.path, "details": err.details},
    )


def register_handlers(app: FastAPI) -> None:
    check_registry_continuous()

    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        # trace_id + 耗时打点（T-009 日志组件消费同名字段）
        request.state.trace_id = uuid.uuid4().hex[:16]
        import time

        start = time.perf_counter()
        response = await call_next(request)
        request.state.duration_ms = round((time.perf_counter() - start) * 1000, 1)
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        request.state.error_code = exc.code.name  # 供 T-009 请求日志中间件读取
        _log_error(request, exc)
        status = exc.http_status if exc.http_status is not None else 500
        return JSONResponse(status_code=status, content=exc.to_body())

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        err = AppError(
            ErrorCode.VALIDATION_ERROR,
            details={"field": [f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors()]},
        )
        request.state.error_code = err.code.name
        _log_error(request, err)
        return JSONResponse(status_code=err.http_status, content=err.to_body())

    @app.exception_handler(StarletteHTTPException)
    async def http_exc_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # /api 前缀的裸 HTTPException（如路由未匹配）→ 统一格式；未归类资源=RESOURCE_NOT_FOUND #2
        if request.url.path.startswith("/api"):
            if exc.status_code == 404:
                err = AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"path": request.url.path})
            elif exc.status_code == 405:
                err = AppError(ErrorCode.VALIDATION_ERROR, message="请求方法不被支持", details={"path": request.url.path})
            else:
                err = AppError(ErrorCode.INTERNAL_ERROR, details={"http_status": exc.status_code})
            request.state.error_code = err.code.name
            _log_error(request, err)
            return JSONResponse(status_code=exc.status_code if exc.status_code >= 400 else 500, content=err.to_body())
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        # 兜底 INTERNAL_ERROR #3：中文文案 + 不泄堆栈（堆栈只进日志——JSON 行 details.traceback）
        err = AppError(ErrorCode.INTERNAL_ERROR)
        request.state.error_code = err.code.name
        trace_id = getattr(request.state, "trace_id", "")
        err.details = {"trace_id": trace_id}
        app_logging.log_event(
            "error",
            "INTERNAL_ERROR",
            f"unhandled exception: {type(exc).__name__}: {exc}"[:500],
            trace_id=trace_id,
            duration_ms=getattr(request.state, "duration_ms", None),
            **{
                "path": request.url.path,
                "traceback": traceback.format_exc(limit=20)[-4000:],
            },
        )
        return JSONResponse(status_code=500, content=err.to_body())


__all__ = ["AppError", "ErrorCode", "register_handlers", "BODY_FIELDS", "ALL_CODES"]
