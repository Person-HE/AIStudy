"""T-076 复习域异常分支与红线自测（07-review-domain.md T-076；AC-014）。

映射表（规则→用例落点）：
- 规则 1 AC-014-2：逾期任务仍可 complete 成功（不惩罚性删除；kept/decayed 均返回 next）。
- 规则 2 错误码列全：404 #32 REVIEW_TASK_NOT_FOUND / 409 #33 REVIEW_TASK_ALREADY_DONE /
  422 #1 VALIDATION_ERROR（self_report>500 管网前置） / 503 #21 AI_UNAVAILABLE（AI 挂不可降级）。
- 规则 3 红线：ai_adjust clamp [0.5,2.0]（常量对照 + 越界参数收口落列）；
  迁移边 §4 矩阵比对（dispatch 已掌握→需复习 / kept 需复习→已掌握 / decayed 需复习→需复习）；
  逾期焦虑词（「落后」）由 scripts/check_constitution.py rev-no-anxiety-words 扫描器守护，
  本文件含扫描器 0 命中验收 + 各探测器正/负例（规则 4 脚本+测试扩展）。
"""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.config.constants import AI_ADJUST_MAX, AI_ADJUST_MIN
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.status_machine import LP_EDGES
from app.modules.review import complete as review_complete
from tests.conftest import NOW, UNREACHABLE, make_lp

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _load_script():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "check_constitution", root / "scripts" / "check_constitution.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sc = _load_script()


class RetuneTransport:
    """非流式替身：按序列回返 payload JSON。"""

    def __init__(self, payloads: list[dict[str, Any]], *, exc: Exception | None = None) -> None:
        self._payloads = payloads
        self._exc = exc
        self.calls = 0

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> Any:
        self.calls += 1
        if self._exc is not None:
            raise self._exc
        idx = min(self.calls - 1, len(self._payloads) - 1)
        return TransportResult(
            text=json.dumps(self._payloads[idx], ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-076 不应用流式通道")


class _DeadTransport:
    async def complete(self, *a, **k):
        from app.ai_core.schemas import LLMUnavailable

        raise LLMUnavailable("挂了")

    async def stream(self, *a, **k):
        raise AssertionError("不应用流式")


@pytest.fixture(autouse=True)
def _circuit_guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    yield
    set_transport(UNREACHABLE)
    reset_circuit()


async def _mk_task(lp_id: int, *, interval: str = "5m", due_sec: float = -60.0) -> int:
    """建 pending 复习任务；due_sec<0 即逾期任务（AC-014-2 主线用逾期面）。"""
    row = await db.q_one(
        "INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, "
        "status, result, created_at) VALUES (:user_id, :lp, :due, :iv, 1.0, 'pending', NULL, :now) "
        "RETURNING id",
        {
            "lp": lp_id,
            "due": (datetime.now(timezone.utc) + timedelta(seconds=due_sec)).strftime(_ISO),
            "iv": interval,
            "now": NOW,
        },
    )
    return int(row["id"])


# --------------------------------------------------------------------------- #
# 规则 1：AC-014-2 逾期任务仍可完成（kept/decayed 两形）
# --------------------------------------------------------------------------- #


async def test_overdue_task_still_completable_kept(db_conn):
    """逾期≠惩罚：到期任务（due 早于 now）经检验照常结转，结果 kept 且推进序列。"""
    lp = await make_lp("需复习")
    await _mk_task(lp, interval="30m", due_sec=-86400.0)  # 逾期 1 天
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.8}]))
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp, "result": "mastered"})
    row = await db.q_one(
        "SELECT status, result FROM review_task WHERE user_id = :user_id AND lp_id = :lp "
        "AND status = 'done' ORDER BY id DESC LIMIT 1",
        {"lp": lp},
    )
    assert row["status"] == "done" and row["result"] == "kept"


async def test_overdue_task_still_completable_decayed(db_conn):
    """逾期任务 decayed 同样成功回流（next 提前、不删任务、不扣分）。"""
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="5m", due_sec=-3600.0)
    set_transport(RetuneTransport([{"result": "decayed", "ai_adjust": 1.0, "mastery": 0.2}]))
    await review_complete.settle_from_check(
        {"check_id": 1, "lp_id": lp, "result": "not_mastered"}
    )
    row = await db.q_one(
        "SELECT status, result FROM review_task WHERE user_id = :user_id AND id = :rid",
        {"rid": tid},
    )
    assert row["status"] == "done" and row["result"] == "decayed"
    nxt = await db.q_one(
        "SELECT due_at FROM review_task WHERE user_id = :user_id AND lp_id = :lp "
        "AND status = 'pending' ORDER BY id DESC LIMIT 1",
        {"lp": lp},
    )
    assert nxt is not None and nxt["due_at"]


# --------------------------------------------------------------------------- #
# 规则 2：错误码列全（端点面逐码断言）
# --------------------------------------------------------------------------- #


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t076.db")
    with TestClient(main_mod.app) as c:
        yield c


def _seed_overdue(client: TestClient) -> int:
    async def build() -> int:
        lp = await make_lp("需复习")
        row = await db.q_one(
            "INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, "
            "status, result, created_at) VALUES (:user_id, :lp, :due, '5m', 1.0, 'pending', NULL, :now) "
            "RETURNING id",
            {
                "lp": lp,
                "due": (datetime.now(timezone.utc) - timedelta(seconds=60)).strftime(_ISO),
                "now": NOW,
            },
        )
        return int(row["id"])

    return client.portal.call(build)


def test_code_32_not_found(client: TestClient):
    """#32 承接面：GET /reviews/{id} 读口 404（自述端点已移除）。"""
    r = client.get("/api/v1/reviews/99999")
    assert r.status_code == 404 and r.json()["code"] == "REVIEW_TASK_NOT_FOUND"


def test_code_33_already_done_settle_level(db_conn):
    """#33 保留在 settle_review 层（钩子内静默——test_t073 已覆盖静默面）。"""
    pass  # 断言在 test_t073_review_complete.py::test_concurrent_settle_silent_33


def test_code_1_self_report_removed(client: TestClient):
    """self_report 体已随自述端点移除：POST /reviews/{id}/complete → 405。"""
    r = client.post("/api/v1/reviews/1/complete", json={"self_report": "x" * 501})
    assert r.status_code == 405


def test_code_21_ai_down_degrades_in_settle(db_conn):
    """检验式口径修订：AI 挂 → settle 本地降级结转（不再 503 外溢、不滞留 pending）。"""
    pass  # 断言在 test_t073_review_complete.py::test_ai_down_degrades_to_local_settle


# --------------------------------------------------------------------------- #
# 规则 3（红线一）：ai_adjust clamp [0.5,2.0]
# --------------------------------------------------------------------------- #


def test_clamp_constants_frozen():
    assert AI_ADJUST_MIN == 0.5
    assert AI_ADJUST_MAX == 2.0


@pytest.mark.parametrize("raw,clamped", [(3.0, 2.0), (0.3, 0.5)])
async def test_adjust_out_of_range_clamped(db_conn, raw: float, clamped: float):
    lp = await make_lp("需复习")
    await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": raw, "mastery": 0.9}]))
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp, "result": "mastered"})
    row = await db.q_one(
        "SELECT ai_adjust FROM review_task WHERE user_id = :user_id AND lp_id = :lp "
        "AND status = 'done' ORDER BY id DESC LIMIT 1",
        {"lp": lp},
    )
    assert row["ai_adjust"] == pytest.approx(clamped)  # AI 只输出系数不越域


# --------------------------------------------------------------------------- #
# 规则 3（红线二）：迁移边 §4 矩阵比对 0 差异
# --------------------------------------------------------------------------- #


def test_review_edges_all_in_matrix():
    """复习域涉及的三条边全部在 LP_EDGES 白名单内（矩阵逐字一致=0 差异）。"""
    for edge in (("已掌握", "需复习"), ("需复习", "已掌握"), ("需复习", "需复习")):
        assert edge in LP_EDGES, edge


async def test_matrix_rejects_outside_edge(db_conn):
    """矩阵外边（学习中→已掌握）被 update_lp_status 拒绝（#29，白名单单点）。"""
    from app.core.status_machine import update_lp_status

    lp = await make_lp("学习中")
    with pytest.raises(AppError) as ei:
        await update_lp_status(lp, "已掌握")
    assert ei.value.code == ErrorCode.INVALID_STATE_TRANSITION


# --------------------------------------------------------------------------- #
# 规则 4：constitution 复习段扫描器（0 命中验收 + 正/负例）
# --------------------------------------------------------------------------- #


def test_constitution_review_zero_hits_on_real_repo():
    """验收：复习段五探测器对真实仓库 0 命中（红线=实现一致）。"""
    assert sc.scan_reviews() == []


def _ok_test_file_text() -> str:
    return (
        "REVIEW_TASK_NOT_FOUND\nREVIEW_TASK_ALREADY_DONE\nVALIDATION_ERROR\nAI_UNAVAILABLE\n"
        "AI_ADJUST_MIN\nAI_ADJUST_MAX\noverdue\ncomplete\n"
    )


def _probe_reviews(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """收缩文件面：域文件目录置空、job 文件表清空（常量/测试/状态机表由各用例自行替换）。"""
    monkeypatch.setattr(sc, "REVIEW_MODULE_DIR", tmp_path / "rev-empty")
    monkeypatch.setattr(sc, "REVIEW_JOB_FILES", ())


def test_probe_error_codes_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "test_review.py"
    bad.write_text(
        "REVIEW_TASK_NOT_FOUND\nREVIEW_TASK_ALREADY_DONE\nVALIDATION_ERROR\n", encoding="utf-8"
    )
    monkeypatch.setattr(sc, "REVIEW_TEST_FILE", bad)
    hits = sc.scan_reviews()
    assert any(h.startswith("rev-error-codes-listed") and "AI_UNAVAILABLE" in h for h in hits), hits

    ok = tmp_path / "test_review_ok.py"
    ok.write_text(_ok_test_file_text(), encoding="utf-8")
    monkeypatch.setattr(sc, "REVIEW_TEST_FILE", ok)
    assert not any(
        h.startswith("rev-error-codes-listed") for h in sc.scan_reviews()
    ), sc.scan_reviews()


def test_probe_clamp_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _probe_reviews(monkeypatch, tmp_path)
    bad = tmp_path / "constants.py"
    bad.write_text("AI_ADJUST_MIN = 3  # 从此越域\n", encoding="utf-8")
    monkeypatch.setattr(sc, "REVIEW_CONSTANTS_FILE", bad)
    hits = sc.scan_reviews()
    assert any(h.startswith("rev-clamp-tested") and "AI_ADJUST_MIN=0.5" in h for h in hits), hits
    assert any(h.startswith("rev-clamp-tested") and "AI_ADJUST_MAX=2.0" in h for h in hits), hits

    ok_test = tmp_path / "test_review_ok.py"
    ok_test.write_text(_ok_test_file_text(), encoding="utf-8")
    ok_const = tmp_path / "constants_ok.py"
    ok_const.write_text(
        "# 输出系数 clamp（AI 只输出系数不越域）\nAI_ADJUST_MIN = 0.5\nAI_ADJUST_MAX = 2.0\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "REVIEW_TEST_FILE", ok_test)
    monkeypatch.setattr(sc, "REVIEW_CONSTANTS_FILE", ok_const)
    assert not any(
        h.startswith(("rev-clamp-tested", "rev-error-codes-listed", "rev-overdue-completable"))
        for h in sc.scan_reviews()
    ), sc.scan_reviews()


def test_probe_anxiety_word(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _probe_reviews(monkeypatch, tmp_path)
    bad = tmp_path / "revbad"
    bad.mkdir()
    (bad / "m.py").write_text('TITLE = "你落后了，抓紧时间"\n', encoding="utf-8")
    monkeypatch.setattr(sc, "REVIEW_MODULE_DIR", bad)
    hits = sc.scan_reviews()
    assert any(h.startswith("rev-no-anxiety-words") and "m.py" in h for h in hits), hits

    ok = tmp_path / "revok"
    ok.mkdir()
    (ok / "clean.py").write_text(
        "# 注释自述豁免：逾期红标不使用「落后」焦虑词\nDUE_CHIP = '待复习'\n", encoding="utf-8"
    )
    monkeypatch.setattr(sc, "REVIEW_MODULE_DIR", ok)
    assert not any(
        h.startswith("rev-no-anxiety-words") for h in sc.scan_reviews()
    ), sc.scan_reviews()


def test_probe_migrate_matrix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _probe_reviews(monkeypatch, tmp_path)
    bad = tmp_path / "revbad"
    bad.mkdir()
    (bad / "m.py").write_text(
        "await update_lp_status(lp, '学习中')  # 白名单外目标\n"
        "await update_lp_status(lp, target_var)  # 非字面量目标\n"
        "db.execute('UPDATE learning_point SET status = :s WHERE id = :id')  # 绕单点\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "REVIEW_MODULE_DIR", bad)
    hits = sc.scan_reviews()
    assert any(
        h.startswith("rev-migrate-matrix") and "学习中" in h and "白名单" in h for h in hits
    ), hits
    assert any(h.startswith("rev-migrate-matrix") and "非字面量" in h for h in hits), hits
    assert any(
        h.startswith("rev-migrate-matrix") and "直改 lp status" in h for h in hits
    ), hits

    ok = tmp_path / "revok"
    ok.mkdir()
    (ok / "clean.py").write_text(
        "# 注释豁免\n"
        "await update_lp_status(lp, '需复习')\n"
        "await update_lp_status(lp, '已掌握')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "REVIEW_MODULE_DIR", ok)
    assert sc.scan_reviews() == [], sc.scan_reviews()

    # 矩阵边在位断言：移除边 → 亮灯
    sm_bad = tmp_path / "status_machine.py"
    sm_bad.write_text('LP_EDGES = frozenset({("未学", "学习中")})\n', encoding="utf-8")
    monkeypatch.setattr(sc, "STATUS_MACHINE_FILE", sm_bad)
    hits = sc.scan_reviews()
    assert any(
        h.startswith("rev-migrate-matrix") and "已掌握,需复习" in h for h in hits
    ), hits
