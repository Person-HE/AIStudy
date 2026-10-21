"""admin 路由（T-105/T-106，契约 §12）：本机运维接口，仅 127.0.0.1 回环。

- v1 无鉴权（依赖回环部署，start.bat 监听 127.0.0.1 红线）。
- 路径面恰契约 §12 两端点（ai-stats=T-105、health=T-106）；无第三统计口。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.modules.admin import health, service

router = APIRouter(tags=["admin"])


@router.get("/admin/ai-stats")
async def ai_stats(days: str | None = None) -> dict[str, Any]:
    """AI 调用统计（ops §4）：query days:int(1..30) 默认 7；非法 → 422 #1 field=days。

    响应键=契约白名单（window_days/calls/success_rate/p95_latency_ms/tokens_total/
    by_purpose/top_error_codes）——零 prompt/key/model 字段（B17 对比旧五元组）。
    """
    parsed = service.parse_days(days)
    return await service.ai_stats(parsed)


@router.get("/admin/health")
async def health_endpoint() -> dict[str, Any]:
    """聚合健康（T-106）：契约 §12 键面；warnings 两规则（failed>0 / 备份超 36h）。

    无鉴权（回环部署）；聚合读不经缓存；零出网（纯本地）。控制台 10min 摘要
    由 jobs/tasks/health_print 复用本端点同源数据。
    """
    return await health.health_snapshot()
