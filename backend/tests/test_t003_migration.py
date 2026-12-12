"""T-003 全量数据库迁移 —— 验收测试。

覆盖 01-scaffold.md T-003 验收：
- 空目录首次启动建 23 表，二次启动幂等
- 表清单=设计 23 表（17 实体+6 支撑）+关联表 checklist_item_lp+schema_migrations
- CHECK 约束逐条可触发报错
- 部分唯一索引：同名软删后可再建同名库
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.core.migrate import run_migrations

DESIGN_23 = {
    # 实体 17
    "user", "knowledge_base", "knowledge_doc", "knowledge_point", "learning_point",
    "goal", "learning_path", "plan", "checklist_item", "check_session", "review_task",
    "behavior_event", "learning_record", "achievement", "diagnostic_result",
    "ai_conversation", "notification",
    # 支撑 6
    "user_setting", "lesson_media", "intervention_log", "push_subscription",
    "ai_call_log", "job_task",
}

NOW = "2026-10-18T00:00:00Z"


@pytest.fixture()
def db(tmp_path: Path) -> sqlite3.Connection:
    db_path = tmp_path / "aistudy.db"
    # S1 起迁移清单=0001（23 表）+ 0002（适配域 5 表，S0 修订 1 rule 7 v2 授权面）
    applied = run_migrations(db_path)
    assert applied == ["0001_init.sql", "0002_agent_domain.sql", "0003_kb_doc_edit.sql"]
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("INSERT INTO user (id, nickname, level, device_fp, created_at) VALUES (1,'学习者',1,'fp',?)", (NOW,))
    conn.commit()
    yield conn
    conn.close()


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_first_run_creates_all_design_tables(db: sqlite3.Connection) -> None:
    present = _tables(db)
    assert DESIGN_23 <= present, f"缺表: {DESIGN_23 - present}"
    assert len(DESIGN_23) == 23
    assert "checklist_item_lp" in present      # §2 关联表
    assert "schema_migrations" in present      # 迁移框架表


def test_second_run_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "aistudy.db"
    assert run_migrations(db_path) == [
        "0001_init.sql",
        "0002_agent_domain.sql",
        "0003_kb_doc_edit.sql",
    ]
    assert run_migrations(db_path) == []
    conn = sqlite3.connect(db_path)
    n1 = len(_tables(conn))
    run_migrations(db_path)
    assert len(_tables(conn)) == n1
    conn.close()


def test_wal_enabled(tmp_path: Path) -> None:
    run_migrations(tmp_path / "aistudy.db")
    conn = sqlite3.connect(tmp_path / "aistudy.db")
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    conn.close()


def test_est_minutes_check(db: sqlite3.Connection) -> None:
    base = dict(user_id=1, kp_id=None, title="t", est_minutes=5, order_index=1, created_at=NOW)
    db.execute("INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1,'kb',?)", (NOW,))
    kb = db.execute("SELECT id FROM knowledge_base").fetchone()[0]
    db.execute("INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) VALUES (1,?, 'p','s',1,?)", (kb, NOW))
    kp = db.execute("SELECT id FROM knowledge_point").fetchone()[0]
    base["kp_id"] = kp
    for bad in (2, 11):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO learning_point (user_id,kp_id,title,est_minutes,order_index,created_at) VALUES (:user_id,:kp_id,:title,:est_minutes,:order_index,:created_at)",
                {**base, "est_minutes": bad},
            )
    for good in (3, 10):
        db.execute(
            "INSERT INTO learning_point (user_id,kp_id,title,est_minutes,order_index,created_at) VALUES (:user_id,:kp_id,:title,:est_minutes,:order_index,:created_at)",
            {**base, "est_minutes": good},
        )
    db.rollback()


def test_lp_status_check_six_states(db: sqlite3.Connection) -> None:
    cols = db.execute("SELECT sql FROM sqlite_master WHERE name='learning_point'").fetchone()[0]
    for token in ("未学", "学习中", "待检", "检中", "已掌握", "需复习"):
        assert token in cols
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO learning_point (user_id,kp_id,title,est_minutes,status,order_index,created_at) VALUES (1,1,'t',5,'学过啦',1,?)",
            (NOW,),
        )


def test_behavior_event_eight_type_check(db: sqlite3.Connection) -> None:
    for et in ("click", "dwell", "scroll", "page_view", "focus_loss", "focus_gain", "idle_tick", "intervention"):
        db.execute("INSERT INTO behavior_event (user_id,event_type,page_path,ts) VALUES (1,?, '/x', ?)", (et, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO behavior_event (user_id,event_type,page_path,ts) VALUES (1,'keystroke','/x',?)", (NOW,))


def test_check_session_result_check(db: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO check_session (user_id,lp_id,mode,status,result,created_at) VALUES (1,1,'quiz','finished','maybe',?)",
            (NOW,),
        )


def test_kb_partial_unique_after_soft_delete(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO knowledge_base (user_id,name,created_at) VALUES (1,'同名库',?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO knowledge_base (user_id,name,created_at) VALUES (1,'同名库',?)", (NOW,))
    db.execute("UPDATE knowledge_base SET deleted_at=? WHERE name='同名库'", (NOW,))
    db.execute("INSERT INTO knowledge_base (user_id,name,created_at) VALUES (1,'同名库',?)", (NOW,))  # 软删后可再建


def test_plan_unique_and_monday_check(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO goal (user_id,description,created_at) VALUES (1,'g',?)", (NOW,))
    db.execute("INSERT INTO learning_path (user_id,goal_id,kp_order,created_at) VALUES (1,1,'[]',?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO plan (user_id,path_id,week_start,created_at) VALUES (1,1,'2026-10-17',?)", (NOW,))  # 周六
    db.execute("INSERT INTO plan (user_id,path_id,week_start,created_at) VALUES (1,1,'2026-10-19',?)", (NOW,))  # 周一
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO plan (user_id,path_id,week_start,created_at) VALUES (1,1,'2026-10-19',?)", (NOW,))  # 同周重复→UNIQUE(user_id,path_id,week_start)
    db.execute("INSERT INTO plan (user_id,path_id,week_start,created_at) VALUES (1,1,'2026-10-26',?)", (NOW,))  # 下周是新的合法行
    # 但 user/path 维度不同则可建
    db.execute("INSERT INTO goal (user_id,description,created_at) VALUES (1,'g2',?)", (NOW,))
    db.execute("INSERT INTO learning_path (user_id,goal_id,kp_order,created_at) VALUES (1,2,'[]',?)", (NOW,))
    db.execute("INSERT INTO plan (user_id,path_id,week_start,created_at) VALUES (1,2,'2026-10-19',?)", (NOW,))


def test_learning_record_partial_unique(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO learning_record (user_id,period_type,period_value,created_at) VALUES (1,'day','2026-10-18',?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO learning_record (user_id,period_type,period_value,created_at) VALUES (1,'day','2026-10-18',?)", (NOW,))
    db.execute("UPDATE learning_record SET deleted_at=? WHERE period_value='2026-10-18'", (NOW,))
    db.execute("INSERT INTO learning_record (user_id,period_type,period_value,created_at) VALUES (1,'day','2026-10-18',?)", (NOW,))


def test_achievement_single_row_and_user_setting_unique(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO achievement (user_id,created_at) VALUES (1,?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO achievement (user_id,created_at) VALUES (1,?)", (NOW,))
    db.execute("INSERT INTO user_setting (user_id,key,value,created_at) VALUES (1,'nickname','x',?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO user_setting (user_id,key,value,created_at) VALUES (1,'nickname','y',?)", (NOW,))


def test_ai_call_log_purpose_and_backend_checks(db: sqlite3.Connection) -> None:
    for p in ("diagnose", "decompose", "expand", "lesson", "judge", "retune", "monitor", "qa"):
        db.execute("INSERT INTO ai_call_log (user_id,purpose,backend,ok,created_at) VALUES (1,?, 'cloud', 1, ?)", (p, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO ai_call_log (user_id,purpose,backend,ok,created_at) VALUES (1,'chat','cloud',1,?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO ai_call_log (user_id,purpose,backend,ok,created_at) VALUES (1,'qa','CLOUD',1,?)", (NOW,))  # 小写口径（B7）


def test_indexes_per_domain_model_5(db: sqlite3.Connection) -> None:
    idx = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    expected = {
        "ix_behavior_event_user_ts", "ix_learning_point_user_kp_status",
        "ix_review_task_user_status_due", "ix_checklist_item_user_date",
        "ix_ai_conversation_user_session", "ix_notification_user_status",
        "uq_kb_user_name_active", "uq_learning_record_period_active",
        "uq_achievement_user_active", "uq_plan_week", "uq_user_setting_key",
    }
    assert expected <= idx, f"缺索引: {expected - idx}"


def test_foreign_keys_enforced(db: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO knowledge_doc (user_id,kb_id,type,title,created_at) VALUES (1,9999,'note','t',?)", (NOW,))
