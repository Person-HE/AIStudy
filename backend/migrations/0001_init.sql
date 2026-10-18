-- 0001_init.sql —— 全量 23 表迁移（T-003）
-- 权威：domain-model.md §0 通用约定、§2 字段级表结构（23 表=17 实体+6 支撑）、
--       §2 checklist_item 段内关联表 checklist_item_lp、§5 索引。
-- 约定：id INTEGER PRIMARY KEY AUTOINCREMENT；user_id INTEGER NOT NULL（全表）；
--       时间 TEXT ISO8601 UTC；软删 deleted_at TEXT NULL（逐表以 §2 为准）。

-- ===== 实体表（17）=====

CREATE TABLE IF NOT EXISTS user (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   INTEGER NULL,                          -- 多租户预留位（S1），v1 恒 NULL
    nickname    TEXT NOT NULL DEFAULT '学习者',
    level       INTEGER NOT NULL DEFAULT 1,
    device_fp   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_base (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    name        TEXT NOT NULL,
    description TEXT NULL,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_kb_user_name_active
    ON knowledge_base (user_id, name) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS knowledge_doc (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    kb_id       INTEGER NOT NULL REFERENCES knowledge_base(id),
    type        TEXT NOT NULL CHECK (type IN ('pdf', 'note', 'link', 'ai_generated')),
    title       TEXT NOT NULL,
    content     TEXT NULL,
    source_url  TEXT NULL,
    file_path   TEXT NULL,
    status      TEXT NOT NULL DEFAULT 'parsing' CHECK (status IN ('parsing', 'ready', 'failed')),
    error_code  TEXT NULL,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_point (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    kb_id       INTEGER NOT NULL REFERENCES knowledge_base(id),
    doc_id      INTEGER NULL REFERENCES knowledge_doc(id),
    title       TEXT NOT NULL,
    summary     TEXT NOT NULL,
    order_index INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT NULL
);

CREATE TABLE IF NOT EXISTS learning_point (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES user(id),
    kp_id        INTEGER NOT NULL REFERENCES knowledge_point(id),
    title        TEXT NOT NULL,
    content      TEXT NULL,                 -- 讲解原文（gen_text job 落库；空=未生成）
    est_minutes  INTEGER NOT NULL CHECK (est_minutes >= 3 AND est_minutes <= 10),
    status       TEXT NOT NULL DEFAULT '未学'
                 CHECK (status IN ('未学', '学习中', '待检', '检中', '已掌握', '需复习')),
    mastery      REAL NOT NULL DEFAULT 0,
    order_index  INTEGER NOT NULL,
    learned_at   TEXT NULL,
    last_check_at TEXT NULL,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NULL,
    deleted_at   TEXT NULL
);

CREATE TABLE IF NOT EXISTS check_session (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES user(id),
    lp_id          INTEGER NOT NULL REFERENCES learning_point(id),
    mode           TEXT NOT NULL CHECK (mode IN ('socratic', 'feynman', 'quiz', 'game')),
    mode_source    TEXT NOT NULL DEFAULT 'ai' CHECK (mode_source IN ('ai', 'user')),
    status         TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'finished', 'aborted')),
    content        TEXT NULL,               -- 题目/对话脚本 JSON（判定键不下发）
    transcript     TEXT NULL,               -- 作答回放 JSON
    result         TEXT NULL CHECK (result IS NULL OR result IN ('mastered', 'not_mastered')),
    judge_signals  TEXT NULL,               -- {consistency, recall_completeness, turns, latency_ms}
    judge_summary  TEXT NULL,
    started_at     TEXT NULL,
    finished_at    TEXT NULL,
    created_at     TEXT NOT NULL,
    deleted_at     TEXT NULL
);

CREATE TABLE IF NOT EXISTS review_task (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES user(id),
    lp_id             INTEGER NOT NULL REFERENCES learning_point(id),
    due_at            TEXT NOT NULL,
    baseline_interval TEXT NOT NULL,
    ai_adjust         REAL NOT NULL DEFAULT 1.0,
    status            TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done')),
    result            TEXT NULL CHECK (result IS NULL OR result IN ('kept', 'decayed')),
    created_at        TEXT NOT NULL,
    completed_at      TEXT NULL,
    deleted_at        TEXT NULL
);

CREATE TABLE IF NOT EXISTS behavior_event (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    event_type  TEXT NOT NULL
                CHECK (event_type IN ('click', 'dwell', 'scroll', 'page_view',
                                       'focus_loss', 'focus_gain', 'idle_tick', 'intervention')),
    page_path   TEXT NOT NULL,
    ts          TEXT NOT NULL,
    meta        TEXT NULL,                  -- 白名单 JSON（security §3.1）
    batch_id    TEXT NULL
);
-- 注：behavior_event 无 created_at/deleted_at——§2 逐表如此（ts 即时间；一键清除物理删）。

CREATE TABLE IF NOT EXISTS learning_record (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES user(id),
    period_type      TEXT NOT NULL CHECK (period_type IN ('day', 'week', 'month', 'year')),
    period_value     TEXT NOT NULL,
    points_mastered  INTEGER NOT NULL DEFAULT 0,
    checks_done      INTEGER NOT NULL DEFAULT 0,
    check_pass_rate  REAL NOT NULL DEFAULT 0,
    study_minutes    INTEGER NOT NULL DEFAULT 0,
    status_snapshot  TEXT NULL,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NULL,
    deleted_at       TEXT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_learning_record_period_active
    ON learning_record (user_id, period_type, period_value) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS achievement (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    level       INTEGER NOT NULL DEFAULT 1,
    exp         REAL NOT NULL DEFAULT 0,
    attributes  TEXT NULL,
    badges      TEXT NULL,
    progress    REAL NOT NULL DEFAULT 0,
    updated_at  TEXT NULL,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_achievement_user_active
    ON achievement (user_id) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS diagnostic_result (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES user(id),
    goal_text    TEXT NOT NULL,
    dialogue     TEXT NULL,
    test_answers TEXT NULL,
    level_assess TEXT NOT NULL,
    score        REAL NULL,
    advice       TEXT NULL,
    created_at   TEXT NOT NULL,
    deleted_at   TEXT NULL
);

CREATE TABLE IF NOT EXISTS goal (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES user(id),
    description    TEXT NOT NULL,
    source_text    TEXT NULL,
    diagnostic_id  INTEGER NULL REFERENCES diagnostic_result(id),
    kb_id          INTEGER NULL REFERENCES knowledge_base(id),
    status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'done', 'archived')),
    created_at     TEXT NOT NULL,
    deleted_at     TEXT NULL
);

CREATE TABLE IF NOT EXISTS learning_path (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    goal_id    INTEGER NOT NULL REFERENCES goal(id),
    kp_order   TEXT NOT NULL,               -- 有序 kp_id 数组 JSON
    created_at TEXT NOT NULL,
    deleted_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS plan (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    path_id    INTEGER NOT NULL REFERENCES learning_path(id),
    week_start TEXT NOT NULL CHECK (strftime('%w', week_start) = '1'),  -- 周一
    created_at TEXT NOT NULL,
    deleted_at TEXT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_plan_week
    ON plan (user_id, path_id, week_start);

CREATE TABLE IF NOT EXISTS checklist_item (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    plan_id    INTEGER NOT NULL REFERENCES plan(id),
    date       TEXT NOT NULL,
    done       INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    deleted_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS checklist_item_lp (
    user_id             INTEGER NOT NULL REFERENCES user(id),
    checklist_item_id   INTEGER NOT NULL REFERENCES checklist_item(id),
    learning_point_id   INTEGER NOT NULL REFERENCES learning_point(id),
    order_index         INTEGER NOT NULL,
    PRIMARY KEY (checklist_item_id, learning_point_id)
);

CREATE TABLE IF NOT EXISTS ai_conversation (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    session_id TEXT NOT NULL,
    ref_type   TEXT NOT NULL CHECK (ref_type IN ('diagnosis', 'learning_point', 'kb', 'check')),
    ref_id     INTEGER NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('user', 'ai')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deleted_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS notification (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    channel    TEXT NOT NULL CHECK (channel IN ('inapp', 'webpush')),
    title      TEXT NOT NULL,
    body       TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'unread' CHECK (status IN ('unread', 'read', 'pushed', 'failed')),
    biz_ref    TEXT NULL,
    created_at TEXT NOT NULL,
    read_at    TEXT NULL,
    deleted_at TEXT NULL
);

-- ===== 支撑表（6；user_setting 已在上文，余 5）=====

CREATE TABLE IF NOT EXISTS user_setting (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    key        TEXT NOT NULL,
    value      TEXT NULL,
    created_at TEXT NOT NULL,
    deleted_at TEXT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_user_setting_key ON user_setting (user_id, key);

CREATE TABLE IF NOT EXISTS lesson_media (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    lp_id      INTEGER NOT NULL REFERENCES learning_point(id),
    media_type TEXT NOT NULL CHECK (media_type IN ('video', 'animation')),
    status     TEXT NOT NULL CHECK (status IN ('queued', 'running', 'ready', 'failed')),
    progress   REAL NULL,
    file_path  TEXT NULL,
    error_code TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NULL,
    deleted_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS intervention_log (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER NOT NULL REFERENCES user(id),
    trigger            TEXT NOT NULL CHECK (trigger IN ('idle', 'switch_tab')),
    threshold_applied  REAL NOT NULL,
    action             TEXT NOT NULL CHECK (action IN ('hint', 'popup', 'minigame')),
    ai_decision        TEXT NULL,
    resolved           INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT NOT NULL,
    deleted_at         TEXT NULL
);

CREATE TABLE IF NOT EXISTS push_subscription (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    endpoint    TEXT NOT NULL,
    p256dh      TEXT NOT NULL,
    auth        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    disabled_at TEXT NULL,
    deleted_at  TEXT NULL
);

CREATE TABLE IF NOT EXISTS ai_call_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    purpose     TEXT NOT NULL
                CHECK (purpose IN ('diagnose', 'decompose', 'expand', 'lesson',
                                   'judge', 'retune', 'monitor', 'qa')),
    model       TEXT NULL,
    backend     TEXT NOT NULL CHECK (backend IN ('cloud', 'local')),
    latency_ms  INTEGER NULL,
    tokens_in   INTEGER NULL,
    tokens_out  INTEGER NULL,
    ok          INTEGER NOT NULL,
    error_code  TEXT NULL,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT NULL
);

CREATE TABLE IF NOT EXISTS job_task (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    type        TEXT NOT NULL,
    payload     TEXT NULL,
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'done', 'failed')),
    runs        INTEGER NOT NULL DEFAULT 0,
    next_run_at TEXT NOT NULL,
    last_error  TEXT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NULL,
    deleted_at  TEXT NULL
);

-- ===== §5 索引（每表首查索引，user_id 前缀）=====
CREATE INDEX IF NOT EXISTS ix_behavior_event_user_ts ON behavior_event (user_id, ts);
CREATE INDEX IF NOT EXISTS ix_learning_point_user_kp_status ON learning_point (user_id, kp_id, status);
CREATE INDEX IF NOT EXISTS ix_review_task_user_status_due ON review_task (user_id, status, due_at);
CREATE INDEX IF NOT EXISTS ix_checklist_item_user_date ON checklist_item (user_id, date);
CREATE INDEX IF NOT EXISTS ix_ai_conversation_user_session ON ai_conversation (user_id, session_id);
CREATE INDEX IF NOT EXISTS ix_notification_user_status ON notification (user_id, status);
