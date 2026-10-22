"""data 层（T-004）：aiosqlite 单连接 + 强制租户注入 + 事务上下文。

红线依据：constitution 一.1/一.2/一.15、domain-model §0/§4/§5、architecture §5。
- 所有业务读写 SQL 必须含 `:user_id` 占位；本层自动绑定 LOCAL_USER_ID——
  调用方**无法**传入 user_id（防越权接口形态，R6）。
- 不含 `:user_id` 的 SQL 一律拒绝执行（不存在绕过 user_id 的业务入口）。
- `admin_*` 函数仅供测试库断言使用，业务代码禁止调用（L1 扫描项）。
"""
from __future__ import annotations

import asyncio
import weakref
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Mapping, Optional

import aiosqlite

# 模块级本位用户 id：T-005 首访建号后赋值；v1 恒为 1（architecture §5）。
LOCAL_USER_ID: Optional[int] = None


def set_local_user_id(user_id: int) -> None:
    global LOCAL_USER_ID
    LOCAL_USER_ID = user_id


_db: Optional[aiosqlite.Connection] = None
_db_path: Optional[Path] = None


async def open_db(db_path: Path) -> aiosqlite.Connection:
    """打开（或复用）单连接；PRAGMA foreign_keys=ON + WAL（T-003 规则 5）。"""
    global _db, _db_path
    if _db is not None:
        if _db_path == db_path:
            return _db
        await _db.close()
    # isolation_level=None → 自动提交模式：业务单语句（db.execute）即时落盘，
    # 不再遗留隐式事务；db.tx() 显式 BEGIN IMMEDIATE 时单语句仍归入该事务，退出时 commit。
    # 解决后台 worker 单连接并发下“cannot start a transaction within a transaction”问题。
    _db = await aiosqlite.connect(db_path, isolation_level=None)
    _db.row_factory = aiosqlite.Row
    await _db.execute("PRAGMA foreign_keys=ON;")
    await _db.execute("PRAGMA journal_mode=WAL;")
    _db_path = db_path
    return _db


async def close_db() -> None:
    global _db, _db_path
    if _db is not None:
        await _db.close()
        _db = None
        _db_path = None


def _conn() -> aiosqlite.Connection:
    if _db is None:
        raise RuntimeError("data 层未初始化（open_db 未调用）")
    return _db


def db_path() -> Optional[Path]:
    """当前打开的库文件路径（未初始化=None）；core/backup 以其父目录锚定 backups/。

    测试 tmp_path 库自动获得同侧 backups 隔离，真库 data/aistudy.db → data/backups
    （测试零触碰红线不断链）。
    """
    return _db_path


def _guard(sql: str, params: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    """租户注入闸：SQL 必须声明 :user_id；调用方 params 里禁止出现 user_id。

    业务 SQL 统一使用命名参数（`:name`）——sqlite3 不允许命名与位置参数混用，
    因此业务入口只接受 Mapping；位置元组是测试构造入口（admin_*）的形态。
    """
    if params is not None and not isinstance(params, Mapping):
        raise ValueError(
            "业务 SQL 参数必须是 Mapping（命名参数形态）；"
            "位置元组仅供 admin_* 测试入口使用"
        )
    if ":user_id" not in sql:
        raise ValueError(
            "裸 SQL 禁令：业务 SQL 必须含 :user_id 占位（data 层强制租户注入，R6）："
            f"{sql[:120]}"
        )
    if params and "user_id" in params:
        raise ValueError("调用方不得传入 user_id（防越权接口形态）")
    return {**(params or {}), "user_id": LOCAL_USER_ID}


async def execute(sql: str, params: Optional[Mapping[str, Any]] = None) -> aiosqlite.Cursor:
    return await _conn().execute(sql, _guard(sql, dict(params or {})))


async def q(sql: str, params: Optional[Mapping[str, Any]] = None) -> list[dict[str, Any]]:
    """查询列表（自动租户过滤）。"""
    cur = await execute(sql, params)
    return [dict(row) for row in await cur.fetchall()]


async def q_one(sql: str, params: Optional[Mapping[str, Any]] = None) -> Optional[dict[str, Any]]:
    rows = await q(sql, params)
    return rows[0] if rows else None


async def scalar(sql: str, params: Optional[Mapping[str, Any]] = None) -> Any:
    cur = await execute(sql, params)
    row = await cur.fetchone()
    return row[0] if row else None


# BUG-002 方案 A：同进程同连接的写事务串行化锁，按事件循环缓存。
# asyncio.Lock 首次争用时会把等待者绑定到当届事件循环；测试（pytest-asyncio
# 每用例独立循环）与 TestClient portal 会先后存活多个循环，跨循环复用同一把
# Lock 会在第二次争用时抛 "is bound to a different event loop"。而争用只在
# 单个循环内有意义（aiosqlite 连接本就归属打开它的循环），因此按循环取锁
# 与"全局串行化"语义等价。
_TX_LOCKS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = (
    weakref.WeakKeyDictionary()
)


def _tx_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _TX_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _TX_LOCKS[loop] = lock
    return lock


@asynccontextmanager
async def tx() -> AsyncIterator[aiosqlite.Connection]:
    """写事务边界（constitution 二.2）：BEGIN IMMEDIATE → COMMIT / ROLLBACK。

    所有多写操作必须用本上下文包裹；嵌套使用被禁止（BEGIN 已在事务中会报错）。
    同进程同连接的并发事务经 _tx_lock() 串行化（BUG-002 方案 A）：先到者
    COMMIT/ROLLBACK 后，后到者再 BEGIN——"cannot start a transaction within
    a transaction" 在 BEGIN 阶段即不再可能，rowcount 幂等护栏照常生效。
    """
    conn = _conn()
    async with _tx_lock():
        await conn.execute("BEGIN IMMEDIATE;")
        try:
            yield conn
        except BaseException:
            await conn.rollback()
            raise
        else:
            await conn.commit()


# ---------- 运维统计只读（契约 §12 admin/*：127.0.0.1 回环、无租户谓词豁免） ----------

async def ops_q(
    sql: str,
    params: Optional[Mapping[str, Any]] = None,
) -> list[dict[str, Any]]:
    """全局聚合只读（T-105/T-106 运维视图专用）。

    与 admin_* 测试口分离：admin_* 是构造跨用户数据的测试专用口（业务代码禁用）；
    ops_* 是本地运维面板的正式读路径——聚合无单一用户维度（ops §4 成功率/成本
    视角），R6 租户闸在此按回环部署口径豁免（调用点仅限 modules/admin）。
    """
    cur = await _conn().execute(sql, params if params is not None else {})
    return [dict(row) for row in await cur.fetchall()]


async def ops_q_one(
    sql: str,
    params: Optional[Mapping[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    rows = await ops_q(sql, params)
    return rows[0] if rows else None


# ---------- 仅测试库使用（L1 红线扫描：业务代码出现 admin_ 调用即阻断） ----------

async def admin_q(
    sql: str,
    params: Optional[Mapping[str, Any] | tuple] = None,
) -> list[dict[str, Any]]:
    """绕过租户注入的只读断言入口——仅供 backend/tests 对测试库核验。"""
    cur = await _conn().execute(sql, params if params is not None else {})
    return [dict(row) for row in await cur.fetchall()]


async def admin_execute(
    sql: str,
    params: Optional[Mapping[str, Any] | tuple] = None,
) -> aiosqlite.Cursor:
    """仅供测试构造跨用户数据（业务代码禁止调用）；接受命名 Mapping 或位置元组。"""
    return await _conn().execute(sql, params if params is not None else {})
