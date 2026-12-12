"""T-030 定域红线自检（02-ding-domain.md T-030 规则 1/2）。

6 条核查项逐条断言 + 检查脚本（scripts/check_constitution.py 定域段）0 命中且整跑 exit 0：
1. AI 决策点①②③ 带 schema（AST 正向：诊断 3 处=①×2+②，decompose 1 处=③；负例探测器可抓）
2. 评估/判定类 schema 失败不落业务数据（garbage transport→#23→诊断面业务表 0 行，对话行按 T-021/T-022 口径非业务数据）
3. 无密钥入库（23 表 DDL 无 api_key/secret/token 列；密钥只进 .env）
4. 租户恒 LOCAL（定域 API 面 schema 无 user_id 字段、入口签名无 user_id 形参；负例探测器可抓）
5. checklist PATCH 幂等（同值两连发钩子仅 +1 不 +2；回切可再触发）
6. 无 ERROR_001 式命名（50 成员、seq 1..50 连续、成员名与前后端枚举无该形态）
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.modules.plans import service as plans_service
from tests.conftest import UNREACHABLE

REPO_ROOT = Path(__file__).resolve().parents[2]
NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

_SCRIPT = REPO_ROOT / "scripts" / "check_constitution.py"
_spec = importlib.util.spec_from_file_location("check_constitution", _SCRIPT)
_cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_cc)

_DIAG_SERVICE = REPO_ROOT / "backend" / "app" / "modules" / "diagnostics" / "service.py"
_DECOMPOSE_TASK = REPO_ROOT / "backend" / "app" / "jobs" / "tasks" / "decompose.py"
_DING_SCHEMAS = (
    REPO_ROOT / "backend" / "app" / "modules" / "diagnostics" / "schema.py",
    REPO_ROOT / "backend" / "app" / "modules" / "goals" / "schema.py",
    REPO_ROOT / "backend" / "app" / "modules" / "plans" / "schema.py",
)


def _callllm_stats(path: Path) -> tuple[int, int]:
    """(调用总数, 缺 schema 数)——AST 直读真实定域文件。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    total = missing = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
            if name == "call_llm":
                total += 1
                if not any(k.arg == "schema" for k in node.keywords):
                    missing += 1
    return total, missing


# --------------------------------------------------------------------------- #
# 规则 1：决策点①②③ 带 schema（structure 强制）
# --------------------------------------------------------------------------- #
def test_rule1_decision_points_carry_schema():
    diag_total, diag_missing = _callllm_stats(_DIAG_SERVICE)
    assert diag_missing == 0
    assert diag_total >= 3  # ①start+①turn+②complete
    dec_total, dec_missing = _callllm_stats(_DECOMPOSE_TASK)
    assert dec_missing == 0
    assert dec_total == 1  # ③ decompose 唯一出口


def test_rule1_detector_catches_missing_schema():
    bad = "resp = await call_llm(Purpose.DIAGNOSE, msgs)"
    good = "resp = await call_llm(Purpose.DIAGNOSE, msgs, schema=TurnDecision)"
    assert _cc._py_callllm_missing_schema(bad) == 1
    assert _cc._py_callllm_missing_schema(good) == 0


def test_rule1_stream_prose_exempt_with_schema_decision():
    """T-044 口径：stream=True 散文流式调用豁免；同域判定调用仍强制 schema。"""
    prose = 's = await call_llm(Purpose.QA, msgs, stream=True)'
    assert _cc._py_callllm_missing_schema(prose) == 0
    judge = "d = await call_llm(Purpose.QA, msgs, schema=KbScopeDecision)"
    assert _cc._py_callllm_missing_schema(judge) == 0
    judge_bad = "d = await call_llm(Purpose.QA, msgs)"
    assert _cc._py_callllm_missing_schema(judge_bad) == 1


# --------------------------------------------------------------------------- #
# 规则 2：评估/判定类 schema 失败不落业务数据（行为断言）
# --------------------------------------------------------------------------- #
class GarbageTransport:
    """schema 层必失败：返回非 JSON 文本（重试 1 次后仍坏→#23）。"""

    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None) -> TransportResult:
        return TransportResult(text="抱歉，我不太确定该怎么回答。", tokens_in=1, tokens_out=1)

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("决策点①②走非流式")
        yield ""


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t030.db")
    reset_circuit()
    with TestClient(main_mod.app) as c:
        yield c
    set_transport(UNREACHABLE)
    reset_circuit()


def _count(client: TestClient, table: str) -> int:
    rows = client.portal.call(db.admin_q, f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = 1", ())
    return rows[0]["n"]


def test_rule2_schema_failure_leaves_no_business_rows(client: TestClient):
    set_transport(GarbageTransport())
    r = client.post("/api/v1/diagnostics", json={"goal_text": "想学吉他"})
    assert r.status_code == 502 and r.json()["code"] == "AI_OUTPUT_INVALID"  # #23
    for table in ("diagnostic_result", "goal", "learning_path"):
        assert _count(client, table) == 0  # 校验失败不落业务数据


# --------------------------------------------------------------------------- #
# 规则 3：无密钥入库（全表 DDL 列名扫描）
# --------------------------------------------------------------------------- #
def test_rule3_no_secret_columns_in_db(tmp_path: Path):
    from app.core.migrate import run_migrations

    db_path = tmp_path / "t030_schema.db"
    run_migrations(db_path)
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'").fetchall()
    finally:
        conn.close()
    secret_re = re.compile(r"\b(api_key|secret|token)\b", re.IGNORECASE)
    bad = [name for name, ddl in rows if ddl and secret_re.search(ddl)]
    assert bad == []  # 23 张业务/建表 DDL 均无密钥载荷列


# --------------------------------------------------------------------------- #
# 规则 4：租户恒 LOCAL（API 面无 user_id 入参；admin_* 不进业务代码）
# --------------------------------------------------------------------------- #
def test_rule4_tenant_always_local_api_face_clean():
    for path in _DING_SCHEMAS:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                for item in node.body:
                    if isinstance(item, ast.AnnAssign) and item.target.id == "user_id":
                        pytest.fail(f"定域 API 面暴露 user_id：{path.name}.{node.name}")
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for arg in [*node.args.args, *node.args.kwonlyargs]:
                        if arg.arg == "user_id":
                            pytest.fail(f"入口签名出现 user_id：{path.name}.{node.name}")


def test_rule4_detectors_catch_violations():
    assert _cc.DING_API_RE.search("def bad_route(user_id: int):") is not None
    assert _cc.DING_ADMIN_RE.search("rows = await admin_q('x', ())") is not None


# --------------------------------------------------------------------------- #
# 规则 5：checklist PATCH 幂等（同值不重复写库/不重复触发钩子）
# --------------------------------------------------------------------------- #
async def test_rule5_checklist_patch_idempotent(db_conn, monkeypatch: pytest.MonkeyPatch):
    calls: list[tuple[int, bool]] = []

    def hook(checklist_item_id: int, done: bool) -> None:
        calls.append((checklist_item_id, done))

    monkeypatch.setattr(plans_service, "on_checklist_changed", hook)

    async def returning_id(sql: str, params: tuple) -> int:
        cur = await db.admin_execute(sql, params)
        rows = await cur.fetchall()
        assert len(rows) == 1
        return dict(rows[0])["id"]

    gid = await returning_id(
        "INSERT INTO goal (user_id, description, source_text, status, created_at) "
        "VALUES (1, '幂等目标', '', 'active', ?) RETURNING id",
        (NOW,),
    )
    pid = await returning_id(
        "INSERT INTO learning_path (user_id, goal_id, kp_order, created_at) VALUES (1, ?, '[]', ?) RETURNING id",
        (gid, NOW),
    )
    plan_id = await returning_id(
        "INSERT INTO plan (user_id, path_id, week_start, created_at) VALUES (1, ?, '2026-01-05', ?) RETURNING id",
        (pid, NOW),
    )
    item_id = await returning_id(
        "INSERT INTO checklist_item (user_id, plan_id, date, done, created_at) VALUES (1, ?, '2026-10-19', 0, ?) RETURNING id",
        (plan_id, NOW),
    )

    r1 = await plans_service.patch_checklist_item(item_id, True)
    assert r1 == {"checklist_item_id": item_id, "done": True}
    assert calls == [(item_id, True)]  # 首次勾选触发 1 次

    await plans_service.patch_checklist_item(item_id, True)  # 同值重发
    assert calls == [(item_id, True)]  # 幂等：钩子不重复触发

    r3 = await plans_service.patch_checklist_item(item_id, False)
    assert r3 == {"checklist_item_id": item_id, "done": False}
    assert calls == [(item_id, True), (item_id, False)]  # 回切是真实变更，可再触发


# --------------------------------------------------------------------------- #
# 规则 6：无 ERROR_001 式命名（枚举=表序号名）
# --------------------------------------------------------------------------- #
def test_rule6_no_error001_style_names():
    members = list(ErrorCode)
    assert len(members) == 51  # D1 基线 1~50 + #51 DOC_CONTENT_CONFLICT（2026-12-04 需求② 登记）
    assert sorted(m.value[0] for m in members) == list(range(1, 52))  # seq 连续无缺号
    name_re = re.compile(r"^(ERROR_\d+|CODE_\d+|E_\d+)$")
    assert [m.name for m in members if name_re.match(m.name)] == []
    ts = (REPO_ROOT / "frontend" / "src" / "services" / "errors.ts").read_text(encoding="utf-8")
    bad_ts = [ln.strip() for ln in ts.splitlines() if _cc.DING_ERROR_NAMING_RE.match(ln.strip())]
    assert bad_ts == []


def test_rule6_detectors_catch_violations():
    assert _cc.DING_ERROR_NAMING_RE.match("ERROR_001 = (1, 500, 'x')") is not None
    assert _cc.DING_ERROR_NAMING_RE.match("CODE_9: '旧式命名'") is not None
    assert _cc.DING_ERROR_NAMING_RE.match("E_034 = 34") is not None
    assert _cc.DING_ERROR_NAMING_RE.match("DIAGNOSIS_NOT_READY = (7, 409, '诊断还在进行中')") is None


# --------------------------------------------------------------------------- #
# 规则 7：检查脚本定域段 0 命中 + 整跑 exit 0
# --------------------------------------------------------------------------- #
def test_script_ding_scan_clean():
    assert _cc.scan_ding() == []


def test_script_overall_exit_zero():
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT)], capture_output=True, text=True, cwd=str(REPO_ROOT)
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
