"""T-062 成就、等级与经验成长单测（06-records-domain.md T-062）。

映射表（任务→用例落点）：
- rule 1 常量表逐值比对（exp 两源/阈值表/三属性系数/徽章集合）。
- rule 2 apply_exp：跨级余量 + progress（L1..L10、exact 阈值恰好跨级）、
  徽章去重（badges_new 只在首次出现）、三属性推导（固定输入→固定输出）。
- rule 3 GET /achievement 响应形（progress+badges 字符串数组）。
- rule 4 隔离：exp 抛错 → 学习 tx 状态已生效（complete 全链 harness 断言），
  achievement 行未建、records 账不丢。
"""
from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.config import constants as cfg
from app.core import db
from app.modules.achievement import service as ach
from app.modules.check import complete as check_complete
from app.modules.check import service as check_service
from tests.conftest import UNREACHABLE, make_lp


async def _one(sql: str) -> dict[str, Any]:
    rows = await db.admin_q(sql)
    assert rows, sql
    return rows[0]


def test_constants_match_flows_table():
    """验收 1：exp 两源+8 徽章集合+三属性公式与 flows §7.1 逐值一致。"""
    assert cfg.EXP_PER_POINT == 10
    assert cfg.EXP_PER_KEEP == 2
    assert cfg.LEVEL_THRESHOLDS == (100, 250, 500, 900, 1400, 2000, 2800, 3800, 5000)
    assert cfg.MAX_LEVEL == 10
    assert cfg.MEMORY_PER_POINT == 2
    assert cfg.LOGIC_PER_QUIZ == 4
    assert cfg.FOCUS_PER_DAY == 5
    assert cfg.ATTRIBUTE_MAX == 100
    assert ach.BADGE_IDS == (
        "first_master", "master_10", "master_50", "master_100",
        "streak_7", "check_pass_50", "review_keep_20", "goal_done",
    )


# --------------------------------------------------------------------------- #
# 徽章/属性纯函数（阈值/公式同 flows §7.1 逐值）
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("master", "quiz", "streak", "kept", "goal", "expect"),
    [
        (0, 0, 0, 0, 0, []),
        (1, 0, 0, 0, 0, ["first_master"]),
        (10, 0, 0, 0, 0, ["first_master", "master_10"]),
        (50, 0, 0, 0, 0, ["first_master", "master_10", "master_50"]),
        (100, 0, 0, 0, 0, ["first_master", "master_10", "master_50", "master_100"]),
        (0, 49, 0, 0, 0, []),
        (0, 50, 0, 0, 0, ["check_pass_50"]),
        (0, 0, 6, 0, 0, []),
        (0, 0, 7, 0, 0, ["streak_7"]),
        (0, 0, 0, 19, 0, []),
        (0, 0, 0, 20, 0, ["review_keep_20"]),
        (0, 0, 0, 0, 1, ["goal_done"]),
    ],
)
def test_evaluate_badges_cell(master, quiz, streak, kept, goal, expect):
    assert ach.evaluate_badges(master, quiz, streak, kept, goal) == expect


def test_evaluate_badges_all_in_order():
    assert ach.evaluate_badges(120, 60, 9, 25, 2) == list(ach.BADGE_IDS)  # 有序且去重


@pytest.mark.parametrize(
    ("master", "quiz", "streak", "expect"),
    [
        (0, 0, 0, {"memory": 0, "logic": 0, "focus": 0}),
        (10, 5, 3, {"memory": 20, "logic": 20, "focus": 15}),
        (51, 26, 21, {"memory": 100, "logic": 100, "focus": 100}),  # min 封顶
    ],
)
def test_derive_attributes(master, quiz, streak, expect):
    assert ach.derive_attributes(master, quiz, streak) == expect


@pytest.mark.parametrize(
    ("days", "expect"),
    [
        ([], 0),
        (["2026-10-10"], 1),
        (["2026-10-10", "2026-10-12"], 1),  # 断档归 1（锚定最新行向前数）
        (["2026-10-10", "2026-10-11", "2026-10-12"], 3),
        (["2026-10-12", "2026-10-11", "2026-10-10"], 3),  # 乱序同链
    ],
)
def test_streak_days(days, expect):
    assert ach._streak_days(days) == expect


# --------------------------------------------------------------------------- #
# apply_exp / GET 面集成
# --------------------------------------------------------------------------- #


async def test_apply_exp_creates_row_and_progress(db_conn):
    out = await ach.apply_exp("review_keep", float(cfg.EXP_PER_KEEP))
    assert out == {
        "level_up": False,
        "badges_new": [],
        "attributes": {"memory": 0, "logic": 0, "focus": 0},
    }
    row = await _one("SELECT level, exp, progress, badges FROM achievement WHERE user_id = 1")
    assert row["level"] == 1 and row["exp"] == 2.0
    assert row["progress"] == pytest.approx(0.02)
    assert json.loads(row["badges"]) == []

    body = await ach.get_achievement()
    assert set(body.keys()) == {"level", "exp", "attributes", "badges", "progress", "updated_at"}
    assert set(body["attributes"].keys()) == {"focus", "memory", "logic"}
    assert isinstance(body["badges"], list)  # 字符串数组形态（验收 4）


async def test_level_crossing_exact_threshold_and_leftover(db_conn):
    """跨级余量：exp=100 恰 L2（progress 0）；+150 → 250 恰 L3（progress 0）；
    再 +100 → 350 时 L3 段余量 (350-250)/(500-250)=0.4。"""
    await ach.apply_exp("mastered", 100.0)
    row = await _one("SELECT level, progress FROM achievement WHERE user_id = 1")
    assert row["level"] == 2 and row["progress"] == pytest.approx(0.0)

    out = await ach.apply_exp("mastered", 150.0)
    assert out["level_up"] is True
    row = await _one("SELECT level, exp, progress FROM achievement WHERE user_id = 1")
    assert row["level"] == 3 and row["exp"] == 250.0
    assert row["progress"] == pytest.approx(0.0)  # 恰过线，本段余量 0

    await ach.apply_exp("mastered", 100.0)
    row = await _one("SELECT level, exp, progress FROM achievement WHERE user_id = 1")
    assert row["exp"] == 350.0
    assert row["progress"] == pytest.approx(100 / 250)


async def test_level_cap_progress_one(db_conn):
    await ach.apply_exp("mastered", 6000.0)
    row = await _one("SELECT level, progress FROM achievement WHERE user_id = 1")
    assert row["level"] == 10 and row["progress"] == pytest.approx(1.0)  # L10 封顶


async def test_streak_and_goal_badges_integration(db_conn):
    for raw_pv in ("2026-10-10", "2026-10-11", "2026-10-12", "2026-10-13",
                   "2026-10-14", "2026-10-15", "2026-10-16"):
        await db.execute(
            "INSERT INTO learning_record (user_id, period_type, period_value, "
            "points_mastered, checks_done, check_pass_rate, study_minutes, created_at) "
            "VALUES (:user_id, 'day', :pv, 0, 0, 0, 1, '2026-10-16T00:00:00Z')",
            {"pv": raw_pv},
        )
    await db.execute(
        "INSERT INTO goal (user_id, description, status, created_at) "
        "VALUES (:user_id, 'g', 'done', '2026-10-15T00:00:00Z')"
    )
    out = await ach.apply_exp("mastered", 2.0)
    assert out["badges_new"] == ["streak_7", "goal_done"]
    out2 = await ach.apply_exp("mastered", 2.0)
    assert out2["badges_new"] == []  # 去重只增不减


async def test_review_keep_grant_isolates(db_conn, monkeypatch: pytest.MonkeyPatch):
    """grant_review_keep_exp 抛错仅记日志（不回滚、不触达学习面）。"""
    async def boom(source: str, delta: float) -> dict[str, Any]:
        raise RuntimeError("boom")

    monkeypatch.setattr(ach, "apply_exp", boom)
    await ach.grant_review_keep_exp({"lp_id": 1})
    rows = await db.admin_q("SELECT id FROM achievement WHERE user_id = 1")
    assert rows == []


# --------------------------------------------------------------------------- #
# 验收 3：exp 抛错时 mastered 状态已生效（complete 全链隔离断言）
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def _guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    yield
    set_transport(UNREACHABLE)
    reset_circuit()


class JudgeTransport:
    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = payloads
        self.calls = 0

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        idx = min(self.calls, len(self._payloads) - 1)
        self.calls += 1
        return TransportResult(
            text=json.dumps(self._payloads[idx], ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-062 不应用流式通道")


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "说说你的理解？"}
_JUDGE = {
    "result": "mastered",
    "judge_signals": {"consistency": 0.9, "recall_completeness": 0.8, "turns": 1},
    "judge_summary": "复述完整，判定掌握",
}


async def test_exp_failure_keeps_mastered_state(db_conn, monkeypatch: pytest.MonkeyPatch):
    lp = await make_lp("待检")
    set_transport(JudgeTransport([_SOCRATIC_PLAN]))
    try:
        opened = await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)
    cid = opened["check_id"]

    async def boom(source: str, delta: float) -> dict[str, Any]:
        raise RuntimeError("exp source unavailable")

    monkeypatch.setattr(ach, "apply_exp", boom)

    set_transport(JudgeTransport([_JUDGE]))
    try:
        out = await check_complete.complete_check(cid, "我认为本质是对应关系")
    finally:
        set_transport(UNREACHABLE)

    assert out["result"] == "mastered" and out["lp_status"] == "已掌握"  # 状态已生效
    lp_row = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    assert lp_row["status"] == "已掌握"
    ach_rows = await db.admin_q("SELECT id FROM achievement WHERE user_id = 1")
    assert ach_rows == []  # exp 失败仅记日志，成长侧未落
    rec_rows = await db.admin_q("SELECT id FROM learning_record WHERE user_id = 1")
    assert rec_rows != []  # 记录账不受 exp 故障影响（rule 4 隔离）


# --------------------------------------------------------------------------- #
# 端点形状（GET /achievement）
# --------------------------------------------------------------------------- #


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t062.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_achievement_endpoint_shape(client):
    r = client.get("/api/v1/achievement")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) >= {"level", "exp", "attributes", "badges", "progress"}
    assert body["badges"] == [] and isinstance(body["badges"], list)
    assert body["progress"] == 0.0
