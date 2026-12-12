-- 0002_agent_domain.sql —— 智能体适配域 5 表（S1 · S0 修订 1 监测红线 rule 7 v2 授权面）
-- 权威：docs/constitution-checklist.md S0 修订记录 #1/#2/#4（适配域新表白名单唯一来源）。
-- 约定同 0001：id INTEGER PRIMARY KEY AUTOINCREMENT；user_id INTEGER NOT NULL（全表）；
--       时间 TEXT ISO8601 UTC；软删 deleted_at TEXT NULL。
-- S1 口径：5 表全建结构；实际只写 state_snapshot（会话态跃迁追加）与 learner_profile
--       （天级/触发式刷新）；adaptation_log / policy_rule / item_pool 仅 DDL，
--       由 S2（智能体循环+影子模式）/ S3（工具空间）承接。

-- 会话态快照（只追加）：认知向量 ∈ [0,1] + 会话态五值；跃迁才落行（S1 learner 域）。
CREATE TABLE IF NOT EXISTS state_snapshot (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES user(id),
    session_state  TEXT NOT NULL
                   CHECK (session_state IN ('flow', 'normal', 'distracted', 'fatigued', 'frustrated')),
    prev_state     TEXT NULL,
    focus          REAL NOT NULL CHECK (focus >= 0 AND focus <= 1),
    fatigue        REAL NOT NULL CHECK (fatigue >= 0 AND fatigue <= 1),
    engagement     REAL NOT NULL CHECK (engagement >= 0 AND engagement <= 1),
    frustration    REAL NOT NULL CHECK (frustration >= 0 AND frustration <= 1),
    basis          TEXT NULL,                      -- 计算依据摘要（聚合计数 JSON，无正文）
    created_at     TEXT NOT NULL,
    deleted_at     TEXT NULL
);
CREATE INDEX IF NOT EXISTS ix_state_snapshot_user_created
    ON state_snapshot (user_id, created_at);

-- 智能体调节台账（只追加）：三档自主权执行留痕（一.19：所有档执行必写）。
CREATE TABLE IF NOT EXISTS adaptation_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES user(id),
    autonomy_level  TEXT NOT NULL CHECK (autonomy_level IN ('auto', 'confirm', 'forbidden')),
    key_name        TEXT NOT NULL,
    old_value       TEXT NULL,
    new_value       TEXT NULL,
    reason          TEXT NOT NULL,
    trigger_state   TEXT NULL,                     -- 触发时会话态（state_snapshot.session_state 值域）
    executed        INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    deleted_at      TEXT NULL
);
CREATE INDEX IF NOT EXISTS ix_adaptation_log_user_created
    ON adaptation_log (user_id, created_at);

-- 学习者画像（单行 upsert）：短标签 + 聚合指标 + 依据口径（天级/触发式刷新）。
CREATE TABLE IF NOT EXISTS learner_profile (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    tags       TEXT NOT NULL DEFAULT '[]',         -- 短标签 JSON 数组（≤6 枚）
    metrics    TEXT NOT NULL DEFAULT '{}',         -- 聚合指标 JSON（数值）
    basis      TEXT NOT NULL DEFAULT '{}',         -- 依据口径 JSON（来源键面 + 计算时刻）
    created_at TEXT NOT NULL,
    updated_at TEXT NULL,
    deleted_at TEXT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_learner_profile_user_active
    ON learner_profile (user_id) WHERE deleted_at IS NULL;

-- 策略规则（B 轨 17 键承接面，S2 生效）：键值 + 轨道标记；A 轨键禁入本表。
CREATE TABLE IF NOT EXISTS policy_rule (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    key        TEXT NOT NULL,
    value      TEXT NULL,
    track      TEXT NOT NULL DEFAULT 'B' CHECK (track IN ('A', 'B')),
    created_at TEXT NOT NULL,
    updated_at TEXT NULL,
    deleted_at TEXT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_policy_rule_user_key_active
    ON policy_rule (user_id, key) WHERE deleted_at IS NULL;

-- 题项池（S3 工具空间承接）：形态 + 载荷 JSON + 难度 ∈ [0,1]。
CREATE TABLE IF NOT EXISTS item_pool (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    kind       TEXT NOT NULL,                      -- 题项形态（quiz / minigame / …，S3 定枚举）
    payload    TEXT NOT NULL,                      -- 载荷 JSON（结构随 kind）
    difficulty REAL NULL CHECK (difficulty IS NULL OR (difficulty >= 0 AND difficulty <= 1)),
    tags       TEXT NULL,                          -- 知识点关联标签 JSON
    created_at TEXT NOT NULL,
    deleted_at TEXT NULL
);
CREATE INDEX IF NOT EXISTS ix_item_pool_user_kind
    ON item_pool (user_id, kind);
