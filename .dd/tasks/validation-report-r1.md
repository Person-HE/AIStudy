# 任务阶段校验报告（stage=tasks）

- 校验模块：doc-dd-validator（L1 形式校验 + L2 语义评审）
- 校验轮次：任务阶段第 1 轮（干净上下文独立评审，不带生成期上下文偏见）
- 校验对象：`.dd/tasks/`（plan.md + 01~10 + 99 共 12 份任务文档，86 个任务）
- 上游权威：需求四件套（PRD / user-stories / acceptance-criteria / domain-glossary）+ 已签字设计包（architecture / domain-model / interaction-spec / business-flows / error-handling / security-design / ops-design / frontend-design / constitution / prd-design-mapping / ADR-001）
- 校验时间：2026-10-17

---

## 结论

# 🔴 阻断（共 27 项：B1~B27）

**不能进入实现阶段。** 任务包在「端点契约、数据库枚举、错误码、AI 决策点、复习与养成核心规则、AC 承接」六个面上与已签字设计包系统性不一致。其中 B3/B4/B5/B13 属于按现有任务文本写代码会**直接触发 SQL CHECK 约束失败、列不存在、或产生表外错误码**的硬冲突。

---

## 一、L1 形式校验结果

| 检查项 | 判定 | 证据 |
|---|---|---|
| 文件存在性 / 登记 | 🔴 阻断 | 12 份任务文档实际存在，但 `REGISTRY.md:44` 任务阶段仍登记「未开始 / —」，变更日志 `REGISTRY.md:46-68` 无任何任务阶段条目 → **B24** |
| 章节完整性（每任务 6 段） | 🟢 通过 | 86/86 任务均含 `业务背景 / 业务规则 / 技术动作 / 关联设计文档 / 边界 / 验收` 全 6 段（逐任务核对，0 缺失）。规范写「关联文档」、任务写「关联设计文档」，语义等同，不计阻断 |
| ID 连续性 | 🟢 通过 | T-001~014(14)、021~030(10)、031~038(8)、041~048(8)、051~059(9)、061~066(6)、071~076(6)、081~088(8)、091~095(5)、101~106(6)、901~906(6)＝86，无缺号无重复，与 `plan.md:14-27` 计数表逐行一致 |
| 模糊词扫描 | 🟢 通过（1 非实质命中） | 全量仅 1 处：`02-ding-domain.md:229`「定域**相关**码」，其后紧跟 7 个码名枚举，非待补语义。「待定/TBD/若干/适当/合理/大概/友好」0 命中 |
| tasks 专有项：每任务 6 段 | 🟢 通过 | 见上 |
| 表格/ID 格式 | 🟢 通过 | 未发现表格内未转义管道符、断列；错误码连续性由 T-903 在实现期执行 |

> L1 结论：形式层合格，仅登记项（B24）阻断。**本轮阻断主要来自 L2 语义层。**

---

## 二、L2 语义评审结果（按 stage=tasks 标尺）

| 维度 | 结果 |
|---|---|
| 漏（设计 → 任务承接） | 🔴 **4 个契约端点**零承接；AI 决策点②⑧零承接；首页页面零承接；AC-003-2、AC-005-1 零承接 |
| 加戏（任务 → 设计溯源） | 🔴 9 个契约外端点 + 2 个加戏页面；exp 三源、设计外属性与徽章集、多 LP session、7 天逾期阈值、自造扫尾 job 等 |
| 曲解（上游原话 ↔ 任务表述） | 🔴 路径/方法 14 处；字段级 13 类；AC-003-1/2、AC-004-1、AC-005-1/2、AC-006-2 内容读错；D3、判定主体、上传来源、模式覆盖被改写 |
| 矛盾（文档内 / 文档间） | 🔴 DB CHECK 枚举 3 组冲突；T-002↔T-071 基线序列互斥；T-082↔T-086↔ops §2 阈值三方互斥；24 个表外错误码 |
| 业务规则可执行性（AI 还要问人吗） | 🔴 6 处「实现期自行裁定」式开放语句 → **B27** |
| 任务粒度（标尺 100~300 行） | 🔴 `plan.md:29` 自定 50~200 行，与标尺不一致 → **B26** |

---

## 三、阻断项清单

### B1（问题类型：L2-漏）

- **哪里不对**：`interaction-spec.md:58` `GET /jobs/{job_id}`、`:71` `GET /checks/{check_id}`、`:110` `DELETE /push/subscriptions/{id}`、`:119` `DELETE /data/records` **四个**已签字契约端点，在 `.dd/tasks/` 全 11 份文档中 0 次出现（全量检索 `/jobs/`、`GET /checks`、`取消订阅`、`DELETE /data/records` 均 0 命中；09 域只实现了 `POST /push/subscriptions`）。
- **怎么改**：补 4 个承接——① `GET /jobs/{job_id}` 承接 T-032/T-042 的进度轮询（现任务自造 `GET /kbs/{id}/docs/{docId}`、`GET /lessons/{lpId}/media`，改为契约 job 端点统一承载，`JOB_NOT_FOUND #42` 同步有抛出点）；② `GET /checks/{check_id}` 并入 05 检域，返回契约 §6 `{check_id, lp_id, mode, mode_source, status, result?, judge_signals?, started_at, finished_at?}`；③ `DELETE /push/subscriptions/{id}` 补退订（契约 §10:110 明确低危可逆、无需 confirm，顺带解决任务侧订阅 upsert 无法移除的缺口）；④ `DELETE /data/records` 新增任务：security §5 删除学习档案（软删级联 check_session/review_task/learning_record/achievement/diagnostic_result/ai_conversation/notification）+ 契约 `{confirm:true, scope:"all"|"behavior"|"learning"}` → `{soft_deleted, restore_until}`，接 T-103 restore 与 `RESTORE_WINDOW_EXPIRED #40`。
- **关联标识符**：`GET /jobs/{job_id}`、`GET /checks/{check_id}`、`DELETE /push/subscriptions/{id}`、`DELETE /data/records`、`JOB_NOT_FOUND`、`RESTORE_WINDOW_EXPIRED`、`scope`、`soft_deleted`、`restore_until`
- **关联文档**：`03-knowledge-domain.md`、`04-learning-domain.md`、`05-checking-domain.md`、`10-dataops-domain.md`、`plan.md` §4 映射表、`security-design.md §5`
- **对应需求条目**：PRD §5.7/§6.5；AC-016-1、AC-016-2；constitution 二.10
- **参考严重度**：高

### B2（问题类型：L2-曲解）

- **哪里不对**：14 个端点路径/方法与契约不符（任务 ↔ `interaction-spec.md`）：
  1. `02:11` `POST /diagnosis/start` ↔ `:19` `POST /diagnostics`
  2. `02:13` `POST /diagnosis/{id}/turns` ↔ `:20` `POST /diagnostics/{session_id}/turns`
  3. `02:14` `POST /diagnosis/{id}/complete` ↔ `:21` `POST /diagnostics/{session_id}/complete`
  4. `02:15` `GET /diagnosis/latest` ↔ `:22` `GET /diagnostics/latest`
  5. `02:123` `GET /plans/today` ↔ `:32` `GET /today`
  6. `02:125` `PATCH /checklist/{id}` ↔ `:33` `PATCH /checklist-items/{id}`
  7. `04:11` `GET /lessons/{lp_id}` ↔ `:54` `GET /points/{lp_id}/lesson`
  8. `04:41` `POST /lessons/{lp_id}/media` ↔ `:56` `POST /points/{lp_id}/lesson/media`
  9. `04:92` **`POST`** `/lessons/{lp_id}/qa`（body `question`≤500）↔ `:57` **`GET`** `/points/{lp_id}/qa`（query `q`≤2000）
  10. `05:11` `POST /checks`（body `{lp_ids:[..]}`）↔ `:66` `POST /points/{lp_id}/checks`（单 lp 在路径，body `{mode?}`）
  11. `08:41` `POST /focus/check` ↔ `:100` `POST /monitoring/focus`
  12. `08:72` `GET /focus/config` ↔ `:101` `GET /monitoring/status`
  13. `09:66` **`GET`** `/push/test` ↔ `:111` **`POST`** `/push/test`
  14. `03:64` `POST /kbs/{id}/points/{pid}/expand`（KP 级）↔ `:48` `POST /kbs/{kb_id}/expand` `{scope:"kb", focus?}`（**库级**，产出新 Doc/Point）
  另：`03:91` `GET /points/{id}`（kp/lp 同路径按 kind 区分）、`03:92` `GET /points?status=` 契约无对应行。
- **怎么改**：任务侧全部改为契约路径/方法/请求体；`expand` 按契约为库级 `POST /kbs/{kb_id}/expand {scope:"kb"}`，若确需 KP 级扩写，先走 doc-dd-fix 回改 interaction-spec 补端点，**禁止任务自行发明端点**；`GET /points/{id}`、`GET /points?status=` 同样先补契约或删除。
- **关联标识符**：`/diagnostics*`、`/today`、`/checklist-items/{id}`、`/points/{lp_id}/lesson|complete|lesson/media|qa|checks`、`/monitoring/focus`、`/monitoring/status`、`POST /push/test`、`POST /kbs/{kb_id}/expand`、`scope`、`q`、`mode`
- **关联文档**：`02/03/04/05/08/09` 各任务「业务规则/技术动作/验收」段、`frontend-design.md §2 主端点列`、`business-flows.md §1 时序`、`plan.md §4`
- **对应需求条目**：interaction-spec §2~§6、§9~§11（constitution 一.13 模糊接口禁令）；AC-003-1、AC-007-1、AC-008-1、AC-009-1
- **参考严重度**：高

### B3（问题类型：L2-矛盾 · 与 DB CHECK 硬冲突）

- **哪里不对**：任务要求写入的枚举值不在已签字 `domain-model §2` 的 CHECK 内，按任务实现 INSERT 即报错：
  1. `05:14,15,44,93,122,123` 全用 `check_session.status=in_progress` ↔ `domain-model.md:153` `CHECK(running/finished/aborted)`；
  2. `07:14,16,94` 用 `review_task.status ∈ {due, pending_review}` 与字段 `next_due_at` ↔ `domain-model.md:170` `CHECK(pending/done)`、`:167` 字段名 `due_at`；
  3. `08:13`（T-081）声明「event_type ∈ **CHECK 7 类**：page_view/lesson_read/answer_response/media_dislike/focus/idle/intervention（与 domain §2 CHECK 完全一致——以表 CHECK 为唯一权威）」、`01:68`（T-003 迁移）同样写「CHECK(7 类…)」↔ `domain-model.md:180` 实为 **8 类** `click/dwell/scroll/page_view/focus_loss/focus_gain/idle_tick/intervention` —— 任务**自称对齐却完全不一致**，7 个事件名有 6 个不在表内。
- **怎么改**：① 全量把 `in_progress` 改为 `running`（`aborted`、`finished` 保持），同步改互斥判断与单测断言；② `review_task` 改用 `due_at` + `status ∈ {pending, done}`，删 `pending_review`/`due` 两个自造态，列表分组改由 `due_at` 与 `result` 表达；③ `event_type` 与迁移 CHECK 一律改为表内 8 类，tracker 事件名同步改（见 B5）。
- **关联标识符**：`check_session.status`、`review_task.status`、`review_task.due_at`、`behavior_event.event_type`、`running/finished/aborted`、`pending/done`、`click/dwell/scroll/page_view/focus_loss/focus_gain/idle_tick/intervention`
- **关联文档**：`01-scaffold.md T-003`、`05-checking-domain.md`、`07-review-domain.md`、`08-monitoring-domain.md`、`domain-model.md §2`、`frontend-design.md §6`
- **对应需求条目**：domain-model §0/§2（枚举=TEXT+CHECK 为唯一权威）；PRD §5.1 状态机
- **参考严重度**：高

### B4（问题类型：L2-曲解 · 引用设计中不存在的字段/表）

- **哪里不对**：任务要求的列/表在已签字 `domain-model §2` 中不存在，按任务建表或写列即失败：
  - `05:67,69` `check_session.answers` JSON 累积、`score_draft`、`05:122` `from_status`、`05:14` 多 LP「主 LP=首个 + lp 列表 JSON」——`domain-model.md:146-154` check_session 仅 `id/user_id/lp_id/kb_id/mode/mode_source/status/content/transcript/check_item/started_at/finished_at/created_at/deleted_at`，无上述四列（且 `POST /points/{lp_id}/checks` 契约本身单 lp，B2.10）；
  - `07:14,16,94` `review_task.next_due_at`、`interval_days`、`sequence_index` ↔ `domain-model.md:167-171` `due_at/baseline_interval/ai_adjust/result`；
  - `02:11,40` `diagnostic_result` 使用 `status/index/answers/final_score/diagnostic` 列 ↔ `domain-model.md:216-227` 实为 `id/user_id/level_assess/score(0..1)/advice/test_answers(仅 turn)/created_at`，无 status、无 0~100 分；
  - `02:71` `goal.target_minutes`（「>0，0→默认 600」，另见 `02:97`）、`02:71,98` `plan.over_budget` ↔ `domain-model.md:107-117` goal 无 target_minutes、`:127-133` plan 仅 `id/user_id/path_id/week_start/created_at/deleted_at`；
  - `02:123`（「按 plan_kp 排序」）、`03:164`（外键 `plan_kp→kp/plan`）的 **`plan_kp`** 关联表 ↔ `domain-model.md:144` 关联表实为 **`checklist_item_lp`**（`plan_kp` 全表不存在，T-003 还宣称「23 表严格按 domain-model §2」，实为第 24 张自造表）；
  - `09:11` `notification.type`（并注明「表 CHECK 为准」）↔ `domain-model.md:241-250` notification 无 type 列也无 CHECK；
  - `02:151` `learning_point` 状态值「**已衰减**」↔ `domain-model.md` learning_point CHECK 不含该值（复习失败走 `review_task.result=decay` 与 `needs_review` 路径，B10）。
- **怎么改**：逐项二选一——(a) 任务删除该字段/表，改用设计已有列的等价表达；(b) 确需该字段则先走 doc-dd-fix 回改 domain-model（迁移 + §2 字段表 + 状态机矩阵同步），**签字版通过后才能写进任务**。本批建议优先 (a)：`answers`→复用 `check_item/transcript`，`final_score(0..100)`→`score(0..1)`，`target_minutes/over_budget`→契约 §3 请求体与前端提示位，`plan_kp`→`checklist_item_lp`，`type`→设计既有 `template_id/kb_id` 维度，`已衰减`→`review_task.result=decay` + `learning_point.status=needs_review`。
- **关联标识符**：`check_session.answers|score_draft|from_status|lp_ids`、`review_task.next_due_at|interval_days|sequence_index`、`diagnostic_result.status|index|answers|final_score`、`goal.target_minutes`、`plan.over_budget`、`plan_kp`、`notification.type`、`learning_point.status=已衰减`、`checklist_item_lp`
- **关联文档**：`02/05/07/09` 相关任务「技术动作/边界/验收」、`01-scaffold.md T-003`、`domain-model.md §2`、`interaction-spec §3/§6`、`prd-design-mapping.md`
- **对应需求条目**：domain-model §0（字段与 CHECK 为唯一权威）；PRD §6.2 诊断；§4.1 检验；AC-010-1、AC-014-1
- **参考严重度**：高

### B5（问题类型：L2-矛盾 · 事件类型 + meta 白名单双错）

- **哪里不对**：① 事件名（承 B3.3）：`08:96-102`（T-084 真实行为契约）六事件 `{page_view, lesson_read, answer_response, media_dislike, focus, idle}`，`08:13` 七类，`01:68`（T-003 迁移）也写「`behavior_event.event_type CHECK(7 类含 intervention 回执类按契约 §9)`」，而 `domain-model.md:180` 实为 **8 类** `click/dwell/scroll/page_view/focus_loss/focus_gain/idle_tick/intervention` —— 任务**自称与表 CHECK 完全一致却三处互不相同**，`lesson_read/answer_response/media_dislike/focus/idle` 全部不在表内。② `08:102` `meta:{intervention_id, action}`、`08:135` `meta:{action:"open"}` ↔ `interaction-spec.md:99` 与 `domain-model.md:183`、`security-design.md:20-27 §3.1` 白名单仅 `{intervention_id, correct, game_type}`，**`action` 不在白名单 → 按任务实现整批 `EVENT_META_FORBIDDEN #34` 被拒**；`08:14` 还把 §3.1 语义读成「出现禁键才拒」的黑名单（契约是正向白名单）。③ `08:11` 事件体缺 `page_path` ↔ 契约 `:99` `{event_type, page_path(1..200), ts, meta?}`，`page_path` 为必填列（`domain-model.md:177` NOT NULL）。
- **怎么改**：事件类型枚举统一为表内 8 类，tracker 事件映射改写（如 `answer_response→click`+`dwell`、`media_dislike→click`、`focus→focus_loss/focus_gain`、`idle→idle_tick`，`lesson_read` 若确需独立语义先回改 domain-model）；`intervention` 的 meta 严格改为 `{intervention_id, correct, game_type}`；所有事件体补 `page_path`。
- **关联标识符**：`behavior_event.event_type`、`EVENT_META_FORBIDDEN`、`intervention_id/correct/game_type`、`page_path`、`click/dwell/scroll/focus_loss/focus_gain/idle_tick`
- **关联文档**：`08-monitoring-domain.md T-081/T-084/T-086`、`01-scaffold.md T-003`、`domain-model.md §2 behavior_event`、`security-design.md §3.1`
- **对应需求条目**：AC-013-1/2；constitution 一.6（事件流驱动 dashboard）
- **参考严重度**：高

### B6（问题类型：L2-曲解 · 失焦接口契约 §9 全不符）

- **哪里不对**：`08:41-48`、`08:72-76` 与 `interaction-spec.md:99-101 §9` 完全对不上：请求体任务 `{state:"idle"|"away"|"back", observed_ms}`（`08:41`）↔ 契约 `{trigger:"idle"|"switch_tab", duration_ms, page_path}`；响应任务 `{level: none/hint/strong, text?, cooldown_remaining_ms?, daily_strong_left}` ↔ 契约 `{action: none/hint/popup/minigame, reason, cooldown_remaining_ms, game?}`。且契约 `:100` 明确 **minigame 由 AI 出题**（`game:{game_type, payload:{question, options, answer_index}}`，`business-flows.md:176-181 §9.1` 同），而 `08:160`（T-086）写成「题目来自待检/需复习 LP 题集，否则**本地拼题，不为此调 AI 阻塞**」——出题方被降级为本地拼题，`answer_index` 下发与 `meta.correct` 回执链（契约 `:99/:100` 尾注）全程未承接。
- **怎么改**：T-083/T-086 改为契约 §9 形态：`POST /monitoring/focus {trigger, duration_ms, page_path}` → `{action, reason, cooldown_remaining_ms, game?}`；`game` 结构与出题链路回填 decision 点⑧（并入 **B8** 一并补），前端处置改为按 `action` 分派（hint 文案 / popup / minigame 组件），回执 `meta.correct` 按 §3.1 白名单（B5）。
- **关联标识符**：`trigger`、`duration_ms`、`page_path`、`action`、`reason`、`game`、`cooldown_remaining_ms`、`none/hint/popup/minigame`
- **关联文档**：`08-monitoring-domain.md T-083/T-086`、`interaction-spec §9`、`business-flows §9.1`、`acceptance-criteria AC-013`
- **对应需求条目**：AC-013-1（立即弹窗 + 微游戏拉回）、AC-013-2（关闭不报错）；PRD §5.4 专注保持
- **参考严重度**：高

### B7（问题类型：L2-矛盾 · 强介入阈值三处打架）

- **哪里不对**：① `08:44`（T-082 决策点）「`idle_ms≥5min` **或 离开标签页（visibility hidden≥3min）** → level=strong」；② `08:126,131-132`（watchdog）「3min/5min/切走 检测」「`visibility=hidden` 持续 ≥`strong_ms`（默认 5min，用户可调）」；③ `business-flows.md` 与 `ops-design.md §2` 规定「切走（switch_tab）**立即**强介入」。同一场景三套阈值（3min / 5min / 立即），且 `08:43` 的 `idle_ms≥3min(<5min)→hint` 与 `08:72` config 默认 `idle_ms:180000`（3min）叠加出「3 分钟即 hint、切走再 3 分钟即 strong」的自定梯度，与 ops §2 冻结的分级参数不一致。
- **怎么改**：以 `ops-design §2`（12 决策点参数冻结表，constitution 二.11）为唯一权威重写 T-082：`idle` 走 `strong_ms`（5min 可调）分支、`switch_tab` 走立即分支，删除自造的 3min；单测两条断言分别覆盖。
- **关联标识符**：`strong_ms`、`idle`、`switch_tab`、`visibilitychange`、`hint_cooldown_ms`、`daily_strong_max`、决策点⑧
- **关联文档**：`08-monitoring-domain.md T-082/T-086`、`business-flows §9.1`、`ops-design §2`、`acceptance-criteria AC-013-1`
- **对应需求条目**：AC-013-1；PRD §5.4；constitution 二.11（参数来自 ops §2）
- **参考严重度**：高

### B8（问题类型：L2-漏 · AI 决策点②⑧无承接）

- **哪里不对**：① **决策点⑧（T-082 强介入由 AI 复核出题）**：`08:38-49` 全程为本地阈值判断，**0 次调用 ai_core**，`purpose:"monitor"` 因此无任何 AI 落点（死用途）；而 `plan.md:86` 映射表却写「决策点⑧ | T-082 ✅」，自检不成立。② **决策点②（水平评估）**：全任务文档 0 命中「决策点②」，`domain-model`/`business-flows` 要求的 level_assess 生成链（诊断完成时按 test_answers 评定）未作为独立任务承接（T-027 仅落库，无评估策略）。
- **怎么改**：① T-082 增加「调 ai_core 复核是否真需强介入 + minigame 出题」的技术动作与失败降级规则（本地阈值为兜底，AI 超时→按本地阈值执行并记 `AI_UNAVAILABLE #21`）；② 在 02 域新增/扩展任务承接决策点②（评估 prompt、输出 schema、`AI_OUTPUT_INVALID #23` 校验、与 `diagnostic_result.level_assess/score` 对齐）；③ 修正 `plan.md §4/§5` 映射表状态。
- **关联标识符**：决策点②、决策点⑧、`purpose:"monitor"`、`level_assess`、`ai_core`、`AI_UNAVAILABLE`、`AI_OUTPUT_INVALID`
- **关联文档**：`08-monitoring-domain.md T-082`、`02-ding-domain.md T-021/T-027`、`business-flows §2/§9.1`、`plan.md §4/§5`、`prd-design-mapping.md`
- **对应需求条目**：AC-003-1、AC-013-1；PRD §6.2、§5.4
- **参考严重度**：高

### B9（问题类型：L2-矛盾 · 遗忘基线序列互斥）

- **哪里不对**：`07:11-18`（T-071）基线序列 `[1,3,7,15,30]` 天、封顶 60 天；`01:42`（T-002）冻结表要求「常量与 `ops-design §2` **完全一致**并有单测断言」；而 `ops-design.md:18` 与 `business-flows.md §8` 冻结序列为 **`5m→30m→12h→1d→2d→4d→7d→15d→30d`、封顶 30d**（共 9 档）。T-002 与 T-071 **互斥**：按 T-071 实现则 T-002 的单测必失败。
- **怎么改**：T-071 全面改为 ops §2 的 9 档序列（含 5m/30m/12h 三个亚日档）与封顶 30d；`baseline_interval` 存储格式需同时满足 `domain-model` 的 `baseline_interval` 语义（先回改 domain-model 说明或按分/秒规范化后写入，走 doc-dd-fix 裁定）；T-002 单测断言值同步。
- **关联标识符**：`baseline_interval`、`5m/30m/12h/1d/2d/4d/7d/15d/30d`、封顶 30d、`ai_adjust 0.5~2.0`、决策点⑦、T-002、T-071
- **关联文档**：`07-review-domain.md T-071/T-072`、`01-scaffold.md T-002`、`ops-design §2`、`business-flows §8`、`interaction-spec §8`
- **对应需求条目**：AC-014-1（更密集/更长）、AC-014-2；constitution 二.11（必须参数表来自 ops §2）
- **参考严重度**：高

### B10（问题类型：L2-曲解 · 复习判定主体/时点/微调）

- **哪里不对**：与 `business-flows.md:151-159 §8`、`interaction-spec.md:83-85 §8`、`domain-model.md:157-158` 相悖四处：
  1. 判定主体：任务为**本地规则**判定 kept/decay（`07:67`「本批全部 correct 且 response_ms≤est×60% 的占比≥70% → kept=true」，`07:63` 自述「决策点⑦」）↔ 设计为 **AI 判定**（`domain-model.md:157-158` / `interaction-spec.md:69` `judge_signals{consistency, recall_completeness, turns, latency_ms}` + `judge_summary`，`business-flows.md §8`），decision 点⑦' 已签字；
  2. 到期迁移：任务「`decay` 才迁 `needs_review`」（`07:71` kept=false→需复习、kept=true→保持已掌握）↔ 设计「到期时若 lp 已掌握（kept）→ 置 `needs_review` **进入复习态**」，decay 才是打回未学；
  3. 微调：任务 `suggest_interval_days` clamp 到「[序列下界, **60**]」（`07:68,84`）↔ 表字段 `ai_adjust ∈ [0.5, 2.0]`（`domain-model.md:171`）与契约 §8 `ai_adjust`；
  4. 调度：任务「到期才重建 index=0 前移」（`07:16`）↔ 设计「按 `due_at` 调度、`review_task` 预生成序列行」。
- **怎么改**：T-073/T-074/T-075 全面按 flows §8 重写：① 复习完成调 ai_core 产 `judge_signals` 四字段 + `judge_summary`，按 `signals` 判 kept/decay；② kept→`learning_point.status=needs_review`（复习态）、decay→回 `未学`/`未掌握`；③ 只写 `ai_adjust`（0.5~2.0）不改基线；④ 由 `due_at` 驱动到期重排。缺 AI 信号时降级规则（`JUDGE_SIGNAL_MISSING #28`）须显式写出（并入 B12）。
- **关联标识符**：`judge_signals`、`judge_summary`、`ai_adjust`、`needs_review`、`kept/decay`、`due_at`、`baseline_interval`、决策点⑦'
- **关联文档**：`07-review-domain.md T-073/T-074/T-075`、`business-flows §8`、`interaction-spec §8`、`domain-model §2/§4`
- **对应需求条目**：AC-014-1/2；PRD §4.4 智能复习；error-handling §5 AC-014 落位
- **参考严重度**：高

### B11（问题类型：L2-矛盾 · 养成常量表与 flows §7.1 不符）

- **哪里不对**：`06:38`（T-061 起点常量）与 `06:65-67`（T-063 推导）逐条对不上 `business-flows.md:132-146 §7.1`（12 条固定）：
  - exp 来源：任务 `per_check=5`、`per_streak_day=20`（三源）↔ 设计仅 `per_point=10`（首次掌握）、`per_keep=2`（复习保住）两源；
  - 属性：任务「**力量/智慧/专注/坚持** 四属性随机/累加」↔ 设计「`memory/logic/focus` **三属性、0~100 推导公式**」（`domain-model.md:210` `attributes={focus,memory,logic}`）；
  - 徽章：任务 `{first_master, 10_master, 50_master, 7day_streak, 30day_streak, first_check}` ↔ 设计 `{first_master, master_10, master_50, master_100, streak_7, check_pass_50, review_keep_20, goal_done}`（8 枚，集合与命名双不同）；
  - 等级阈值：`06:38` 自拟 `L2..L10=[100,250,500,900,1400,2000,2800,3800,5000]` ↔ `business-flows §7.1` 等级表若未冻结，须按 constitution 一.15 先写入设计（现任务无依据引用）；`achievement.progress` 字段（`domain-model §2`）任务响应缺失；
- **怎么改**：T-061/T-063/T-064 按 flows §7.1 常量表逐项重写（exp 两源、三属性推导公式、8 枚徽章集合、阈值表补引用），响应补 `progress`；等级阈值若设计确未给，按 constitution 一.15「设计没写的实现期自行补齐→提出→写入设计再实现」回改 flows §7.1 后再落地。
- **关联标识符**：`exp_per_point`、`exp_per_keep`、`memory/logic/focus`、`attributes`、`progress`、`first_master/master_10/master_50/master_100/streak_7/check_pass_50/review_keep_20/goal_done`
- **关联文档**：`06-records-domain.md T-061/T-063/T-064`、`business-flows §7.1`、`domain-model §2 achievement`、`interaction-spec §7`、`error-handling §5 AC-011`
- **对应需求条目**：AC-011-1（等级/属性随掌握成长）、AC-011-2（徽章达成）；PRD §5.6 成就激励
- **参考严重度**：高

### B12（问题类型：L2-曲解 · judge_signals 与判据结构）

- **哪里不对**：`05:93-96`（T-054 判定）任务 `judge_signals = {missed_kps[], evidence[], confidence}`、响应另带 `suggested_status` ↔ `domain-model.md:157-158` 与 `interaction-spec.md:69` **`{consistency:0..1, recall_completeness:0..1, turns:int, latency_ms:int}` + `judge_summary:str`**；任务全程无 `judge_summary`，也无 `JUDGE_SIGNAL_MISSING #28` 的抛出/降级规则（该码在 44 码表内、`error-handling.md §5` 明确落位 AC-009）。
- **怎么改**：T-054 判定输出结构改为契约四字段（含类型与取值域），补 `judge_summary` 生成与落库、补 #28 缺信号降级规则（本地证据兜底并记日志），与 B10 判定链使用同一套结构；`suggested_status` 若设计未收录则删除或先补契约。
- **关联标识符**：`judge_signals.consistency|recall_completeness|turns|latency_ms`、`judge_summary`、`JUDGE_SIGNAL_MISSING`
- **关联文档**：`05-checking-domain.md T-053/T-056`、`domain-model §2 judge_signals`、`interaction-spec §6`、`error-handling §2 码表/§5`
- **对应需求条目**：AC-009-1/2；PRD §4.3 检验与错题
- **参考严重度**：高

### B13（问题类型：L2-矛盾 · 24 个表外错误码 + HTTP 状态不符）

- **哪里不对**：任务使用 `error-handling.md §2` 44 码表之外的自造码 **24 个**，按任务实现即造码（违反 constitution 一.9「error-handling 为错误码唯一权威」、一.16「码不重复占用」）；另 HTTP 状态与码表不符 3 处：

  | # | 自造码（任务行号） | 处置建议（能复用就复用） |
  |---|---|---|
  | 1 | `DIAGNOSIS_NOT_FOUND`（02:32,229） | → `DIAGNOSTIC_NOT_FOUND #8`（表内已有） |
  | 2 | `GOAL_LIMIT`（02:101,229） | 扩表（配额类，连带 §5 落位表） |
  | 3 | `REFINE_LOCKED`（02:99,114） | → `INVALID_STATE_TRANSITION #29` |
  | 4 | `CHECKLIST_NOT_FOUND`（02:127） | → `RESOURCE_NOT_FOUND #2` |
  | 5 | `CHECKLIST_LOCKED`（02:127） | → `INVALID_STATE_TRANSITION #29` |
  | 6 | `KB_NAME_CONFLICT`（03:11,142） | → `KB_NAME_EXISTS #12`（且 HTTP 409，见下） |
  | 7 | `KB_LIMIT`（03:15,29） | 扩表 |
  | 8 | `UNSUPPORTED_MEDIA`（03:37） | → `UNSUPPORTED_FILE_TYPE #14` |
  | 9 | `PARSE_EMPTY`（03:39,56） | → `DOC_PARSE_FAILED #16` 或扩表 |
  | 10 | `EXPAND_IN_PROGRESS`（03:64） | 扩表（并发保护类） |
  | 11 | `QA_CONCURRENT`（04:96） | 扩表 |
  | 12 | `CHECK_STATUS_INVALID`（05:11,28） | → `VALIDATION_ERROR #1` |
  | 13 | `CHECK_TURN_BUSY`（05:43,203） | 扩表（或 `INVALID_STATE_TRANSITION #29`） |
  | 14 | `CHECK_MODE_MISMATCH`（05:84,203） | → `VALIDATION_ERROR #1` |
  | 15 | `CHECK_NOT_RUNNING`（05:203） | → `CHECK_NOT_FOUND #26` / 扩表 |
  | 16 | `SESSION_NOT_FOUND`（05:125,203） | → `CHECK_NOT_FOUND #26` |
  | 17 | `RECORD_NOT_FOUND`（06:93） | → `RESOURCE_NOT_FOUND #2`（period 非法另有 #31，任务同处给两码，见 B27④） |
  | 18 | `RANGE_TOO_LARGE`（06:115,130） | → `VALIDATION_ERROR #1` |
  | 19 | `REVIEW_ALREADY_COMPLETED`（07:144） | → `REVIEW_TASK_ALREADY_DONE #33` |
  | 20 | `EVENT_STORE_FAILED`（08:18,187） | → `INTERNAL_ERROR #3` |
  | 21 | `NOTIFICATION_NOT_FOUND`（09:15,93） | → `RESOURCE_NOT_FOUND #2` |
  | 22 | `PUSH_DISABLED`（09:70,76,93） | 按 AC-012-2 **不报错、静默降级**（见 B20.4），删码 |
  | 23 | `CLEAR_CONFIRM_REQUIRED`（10:37,43） | → `CONFIRM_REQUIRED #39` |
  | 24 | `RESTORE_NAME_CONFLICT`（10:65） | → `KB_NAME_EXISTS #12` / 扩表 |

  HTTP 状态不符 3 处：`03:11` 同名建库 **400** ↔ 契约 `:42` 与码 #12 的 **409**；`06:106`「period=x → **422**」↔ 码 #31 `RECORD_PERIOD_INVALID` 的 **400**；`10:65,82` 恢复超窗口用 **404**（「31 天被 purge 且恢复 404」）↔ 契约 `:120` 的 **410 `RESTORE_WINDOW_EXPIRED #40`**（表有 `restore_until`，任务未用）。
- **怎么改**：按上表「能复用就复用」逐个改名（同义码一律用 44 码表内的，禁止新增近义码）；确需新语义的（`GOAL_LIMIT`/`KB_LIMIT`/`EXPAND_IN_PROGRESS`/`QA_CONCURRENT`/`CHECK_TURN_BUSY` 等）必须**先走 doc-dd-fix 扩 `error-handling §2` 码表**（连带 §5 AC 落位表与 `T-903` 连续性断言基线一起更新），再回填任务；3 处 HTTP 状态按码表 HTTP 列校正（409 / 400 / 410）；`PUSH_DISABLED` 按 AC-012-2 直接删除该报错路径。
- **关联标识符**：上列 24 个自造码、`KB_NAME_EXISTS`、`UNSUPPORTED_FILE_TYPE`、`DIAGNOSTIC_NOT_FOUND`、`REVIEW_TASK_ALREADY_DONE`、`RECORD_PERIOD_INVALID #31`、`T-903`
- **关联文档**：`01~10` 各任务「边界/验收」段、`error-handling.md §2/§5`、`interaction-spec` 各端点错误列、`T-903`
- **对应需求条目**：constitution 一.9/一.16；AC-005-2、AC-006-2、AC-009-2、AC-014-2、AC-016-1
- **参考严重度**：高

### B14（问题类型：L2-漏 + 加戏 · 上传来源白名单被替换）

- **哪里不对**：`03:37,142`（T-032/T-036）上传来源白名单为 `pdf/docx/txt`（不支持→`UNSUPPORTED_MEDIA`）↔ 契约 `interaction-spec.md:44` 为 **multipart PDF ≤20MB 或 `{type:"note", content}` 或 `{type:"link", url}`**；`ops-design.md:26`、`error-handling.md` #14、`frontend-design.md:49 accept`、`AC-006-2` 一致为 **PDF/笔记/链接** 三源。→ 漏 `note`/`link` 两源（契约 `POST /kbs/{kb_id}/docs` 体无任务承接，笔记不入库的判据链断），加戏 `docx/txt` 两类（错误码名也随之错成 `UNSUPPORTED_MEDIA`，见 B13）。
- **怎么改**：T-032/T-034/T-035 改为三源：`multipart file`（扩展名/魔数双验，仅 PDF）+ `{type:"note"}` + `{type:"link"}`；`note/link` 分支补入库路径（type/title/content 或 url、不走 parse job 的即时可用规则）与各自的超限/失败规则；前端 `accept` 与 `frontend-design §3.6` 同步。
- **关联标识符**：`type:"note"|"link"`、`UNSUPPORTED_FILE_TYPE #14`、`FILE_TOO_LARGE #15`、`PARSE_FAILED/DOC_PARSE_FAILED #16`、`accept="application/pdf"`
- **关联文档**：`03-knowledge-domain.md T-032/T-034/T-035`、`interaction-spec §4`、`ops-design §2`、`frontend-design §3.6`、`error-handling §5 AC-006`
- **对应需求条目**：AC-006-1（PDF/笔记/链接生成 Doc+KP）、AC-006-2；PRD §4.2 知识库
- **参考严重度**：高

### B15（问题类型：L2-漏 · 首页与 AC-002 零承接）

- **哪里不对**：`frontend-design.md:16-25 §2` 首条路由 **`/` 督学驾驶舱**（推荐计划卡、继续上次学习、成长速览、消息入口）在全部 86 个任务中 **0 承接**（任务文档无任何首页/`Dashboard`/`督学驾驶舱` 实装任务；T-016~020 仅 shell 路由占位）。连带 `AC-002-1`（按计划推进今日清单）与 `AC-002-2`（`last_lp_id`「继续上次学习」直跳）在 tasks 中 0 命中 → 走查期 AC-002 两条无法验。
- **怎么改**：在 02（或新增 11-home）域补 1 个 6 段任务：首页聚合 `GET /today` + 成长速览（§7 指标）+ `last_lp_id` 读取与「继续上次学习」CTA、消息入口链接；`last_lp_id` 持久化位置需与 `frontend-design §7 状态管理` 对齐（若设计未定义，回改设计后落地）；`plan.md §4` 映射表补行，`§5` 自检状态改「补后通过」。
- **关联标识符**：`/`、`督学驾驶舱`、`last_lp_id`、`继续上次学习`、`GET /today`、`AC-002-1`、`AC-002-2`
- **关联文档**：`02-ding-domain.md`（或新任务文件）、`frontend-design §2/§3.1/§7`、`plan.md §4/§5`、`user-stories.md US-002`
- **对应需求条目**：AC-002-1、AC-002-2；PRD §5.1 计划中心
- **参考严重度**：高

### B16（问题类型：L2-曲解 · 记录周期与字段）

- **哪里不对**：`06:13-14`（T-064）、`06:65`、`06:115`（T-065）与契约 §7、`domain-model.md:193-201` 相悖：
  - `06:13` `period=day|week|month|**term**` ↔ 契约 `interaction-spec.md:83` 与表 `CHECK(day/week/month/year)`、`AC-015-1`（日/周/月/年）——`term` 为表外值，INSERT 即失败（`06:65` 周期 tab 也写「学期」）；
  - `week` 返回值「**本周一**」（`06:13`）↔ 表注释 `'2026-W42'`（ISO 周格式）；
  - 指标字段 `06:12` 白名单 `learned_count/mastered_count/check_count/session_count/...` ↔ 契约 §7 `{period, points_mastered, checks_done, check_pass_rate, study_minutes, status_snapshot}`（表列一致）——**字段名全不同且漏 `status_snapshot`**，`06:65` 四指标卡名（学会了/待检/已掌握/学习次数）亦与 `frontend-design §2` 指标名不对齐；
  - `06:115` `GET /records/range?metric=&from=&to=&granularity=`（metric 白名单 4+session_count）契约 §7 无 range 端点（加戏/待补契约，见 B19）。
- **怎么改**：T-064/T-065 改为 `period ∈ day|week|month|year`（week=`YYYY-Www`）、指标字段按契约 §7 五字段 + `status_snapshot`、范围接口按契约体（若设计无 `from/to` 端点则删）；422→400（`RECORD_PERIOD_INVALID #31`）随 B13 一并校正；`frontend-design §2` 四指标与 `check_pass_rate`/`study_minutes` 的映射写清楚。
- **关联标识符**：`period`、`day/week/month/year`、`2026-W42`、`points_mastered`、`checks_done`、`check_pass_rate`、`study_minutes`、`status_snapshot`、`RECORD_PERIOD_INVALID`
- **关联文档**：`06-records-domain.md T-064/T-065`、`interaction-spec §7`、`domain-model §2 learning_record`、`frontend-design §2`、`acceptance-criteria AC-015`
- **对应需求条目**：AC-015-1（日/周/月/年报表）、AC-015-2、AC-011-1；PRD §5.5 成长记录
- **参考严重度**：高

### B17（问题类型：L2-曲解 · 请求/响应字段级与通用规则）

- **哪里不对**：13 类字段级/通用规则与契约不符（任务 ↔ `interaction-spec`）：
  1. 分页：多处「20/页」（`03:13`、`03:90`、`07:94`、`09:12`）↔ `:4` 通用 `limit=50&offset=0`；
  2. `POST /goals` body：`02:97` `{title(1..50), target_minutes>0(0→600), diagnostic_id}`（含自造 `target_minutes`、`title` vs 契约 `description(1..500)/source_text`）↔ `:28`；`refine` body `02:99`（`refine_kp_id`）↔ `:30`；
  3. `03:14` `DELETE /kbs/{id}` 无 `confirm` 即删 ↔ `:43` 缺/非 true → 400 `CONFIRM_REQUIRED`（constitution 二.10 危险删除类）；
  4. `10:37` 清空 `confirm:"CLEAR"` ↔ `:118` `confirm:true`；`10:41` 响应 `{deleted:{...}}` ↔ `:118` `{deleted_count:int}`；
  5. `10:65` restore body `{target:"kb"|"goal"|"lesson", id}` ↔ `:120` `{target_id:int, table:str}`；`10:66` 自造 `GET /data/deleted` 契约外；超窗口走 404 而非 410 #40（见 B13）；
  6. `05:14` 开检多 LP 单 session（`lp_ids` 数组）↔ `:66` 单 lp 在路径（见 B4）；
  7. `05:66,70` 逐题作答 body `{question_id, payload}`、响应 `{accepted, running_score}` ↔ `:68` `{qid, answer_index}` → 201 `{check_id, qid, correct, turn_index}`；`05:93` 判定入参/出参亦含 `suggested_status`（B12）；
  8. `04:41` media body `{type:"video"|"animation"}`、幂等 200 ↔ `:56` **`{media_type:"video"|"animation"|"text"}`** → 202 `{media_id?, job_id}`（键名、text 分支、状态码三处不同）；
  9. `04:94-103` QA 响应无契约 `:57` 的 `suggestions`、`q` 上限 500 vs 2000（见 B2.9）；
  10. `10:92` 备份文件名 `aistudy-{YYYYMMDD}{-tag}.db` 缺 `ops-design.md:60` 的 `.gz` 后缀与「**滚动 7 份**」保留策略（任务仅 `10:94` 定了 03:00±5min 窗口）；
  11. `09:12-13` 查询 `?page=&unread_only=` 与 `POST /notifications/read-all` ↔ `:107` `?status="unread"|"read"|"all"`（read-all 契约外，见 B19）；`09:12` 响应 `unread_count` ✓ 但 items 字段未按契约核对；
  12. `01:122` `GET/PUT /settings`（无 `{key}` 段）且白名单**仅 `push_enabled`** ↔ `:12-13` `GET /settings` + **`PUT /settings/{key}`**、白名单 `nickname/push_enabled`；
  13. `07:94` 复习列表 `?status=due|pending_review|done&page=`、20/页 ↔ `:91` `?due="today"|"overdue"|"all"` + `limit/offset`，响应字段 `{review_task_id, lp:{lp_id,title,kb_id}, due_at, baseline_interval, ai_adjust}`。
- **怎么改**：逐条以契约为准改写任务的请求/响应/参数；设计未覆盖处（settings 白名单键集合）按 constitution 一.15 回改设计后落地；备份按 `ops-design.md:60` 补 `.gz` + 滚动 7 份；分页统一 `limit/offset`（默认 50）。
- **关联标识符**：`limit/offset`、`confirm`、`CONFIRM_REQUIRED`、`RESTORE_WINDOW_EXPIRED`、`target_id/table`、`suggestions`、`q≤2000`、`.gz`、`due=today|overdue|all`、`days 默认 7`、`nickname`、`read-all`
- **关联文档**：`02/03/04/05/07/09/10` 相关任务「业务规则/技术动作/验收」、`interaction-spec §1/§3/§4/§5/§8/§10~§12`、`ops-design §6/§7`、`security-design §5`
- **对应需求条目**：constitution 二.10（危险操作 confirm）、一.13（模糊接口禁令）；AC-016-1、AC-012-1
- **参考严重度**：高

### B18（问题类型：L2-曲解 · 前端路由与页面）

- **哪里不对**：`frontend-design.md:16-25 §2` 十条路由与任务不一致：
  - `02:171` `/diagnosis` 页面 ↔ `/diagnose`；`02:196` `/plans` 页面 ↔ `/plan`；
  - `03:112` `/kbs` 与 `/kbs/{id}` 两页 ↔ `/knowledge`、`/knowledge/:kbId`；
  - `04:140` `/lesson/{lpId}` ↔ `/learn/:lpId`；`06:62` `/records`、`/achievements` ↔ `/records`、`/achieve`；
  - 加戏整页：`09:117` `/notifications` 全页与「全部已读」按钮、`09:119` 设置页（push_enabled toggle），均不在 §2 十条路由内。
- **怎么改**：任务路由字符串改为 §2 规定值；`/notifications` 与设置入口按 §2（消息为首页入口 + 抽屉/弹层）改为非路由形态，或先回改 frontend-design §2 增补路由再落地（constitution 一.15）；`plan.md §4` 映射同步。
- **关联标识符**：`/diagnose`、`/plan`、`/knowledge/:kbId`、`/learn/:lpId`、`/check/:lpId`、`/achieve`、`/notifications`、`/settings`
- **关联文档**：`02/03/04/06/09` 各任务「业务规则（页面）/验收」段、`frontend-design §2/§3`、`plan.md §4`
- **对应需求条目**：PRD §5.1~§5.6 页面导航；frontend-design §2（路由=已签字）
- **参考严重度**：中

### B19（问题类型：L2-加戏 · 契约外端点与机制）

- **哪里不对**：任务新增契约未定义的端点 **9 个**、页面 2 个、机制 5 项（全量与 `interaction-spec.md §2~§12` 端点表比对无对应行）：
  - 端点：`GET /goals`（列表，`02:98`；契约仅 `GET /goals/{goal_id}`）、`GET /kbs/{id}`（`03:13`）、`GET /kbs/{id}/docs/{docId}`（`03:41`）、`GET /points?status=`（`03:92`）、`GET /points/{id}`（`03:91`）、`POST /lessons/{lp_id}/gen`（`04:68`，契约用 `POST /points/{lp_id}/lesson/media {media_type:"text"}`）、`GET /records/range`（`06:115`）、`GET /data/deleted`（`10:66`）、`POST /notifications/read-all`（`09:13`）；
  - 页面：`/notifications` 整页、`/settings` 整页（见 B18）；
  - 机制：exp 三源与四属性/自拟徽章（B11）、多 LP 单 session（B4）、`05:124` 自造扫尾任务 `cleanup_aborted_stale`（挂 `purge_soft_deleted` 低频扩展，`ops-design §3` job 类型表无此类）、`07:143,149`「中断=超过 next_due_at **7 天**未处理」的逾期阈值（`frontend-design §3.8` 只有红标、无 7 天阈值）、`04:146` `localStorage` 缓存课件正文（`frontend-design §7` 与 T-013 仅 SW 静态缓存）。
- **怎么改**：① 契约外端点逐一判定「是设计遗漏还是任务加戏」——确属遗漏（如 `GET /goals` 列表为任务/计划页所需）走 doc-dd-fix 补进 interaction-spec §3 后保留；否则删除并改用既有端点（`GET /kbs/{id}` 改并入 `GET /kbs` 过滤、doc 详情改 `GET /jobs/{id}` 见 B1、课件重生成改 `POST /points/{lp_id}/lesson/media {media_type:"text"}`）。② 7 天逾期、localStorage 正文两处按「设计为准」删除或回改设计。
- **关联标识符**：`GET /goals`、`GET /kbs/{id}`、`docs/{docId}`、`GET /points?status=`、`POST /lessons/{id}/gen`、`media_type:"text"`、`read-all`、`next_due_at 7 天`、`localStorage`
- **关联文档**：`02/03/04/07/09` 相关任务、`interaction-spec 全端点表`、`frontend-design §7/§3.8`、`prd-design-mapping.md`
- **对应需求条目**：constitution 一.13（禁止发明未在设计出现的接口）、一.15（先补设计再实现）；AC-007-1、AC-014-1
- **参考严重度**：中

### B20（问题类型：L2-曲解 · D3 提醒与 push 降级）

- **哪里不对**：与 `ops-design.md` §2/§3/§7 相悖：
  1. `09:39-40`（T-092 规则 a/b）触发为「今日有到期复习未完成 → **上午 09:00±10min 第一条**」+「连续 3 天 streak 断链风险 → **18:00±10min 第二条**」↔ `ops-design.md:24` D3 规则「**到期复习即时 1 条** + **当日学习分钟=0 时 10:00/20:00 各 1 条**」——触发条件、时机、条数分配全不同（`09:40` 的 streak 挽回为设计外；ops 的「学习分钟=0」条件缺失），仅当日上限 4 条（`09:42`）与 ops 一致；
  2. `09:37` `notice_dispatch` 轮询 **每 10min tick**（`NOTICE_TICK=600000`）↔ `ops-design.md:37` **每分钟**；
  3. `09:68` 推送 410 Gone/404 → **直接删除订阅行**（`09:84` 以此为验收断言）↔ `ops-design.md:67` 连续 **2 次失败置 `disabled_at`**（表已有 `disabled_at` 列）；
  4. `09:70,84` `push_enabled=0` → 服务端拒发 `PUSH_DISABLED`（并列为断言）↔ `AC-012-2`（`acceptance-criteria.md`）**关闭后静默降级**（站内仍可看，不应报错）；
  5. `GET /push/test` 方法错（见 B2.13）。
- **怎么改**：D3 规则、dispatch 周期、失效降级三处按 ops §2/§3/§7 原文重写；`disabled_at` 分支补进 T-091（含恢复推送时清位）；`push_enabled=0` 改为不报错、静默降级并保留本地通知；`/push/test` 改 `POST`。
- **关联标识符**：`D3`、`notice_dispatch`、`disabled_at`、`push_enabled`、`daily_cap ≤4`、`10:00/20:00`、`POST /push/test`、`PUSH_NOT_SUBSCRIBED #37`
- **关联文档**：`09-notifications-domain.md T-091/T-092`、`ops-design §2/§3/§7`、`interaction-spec §10`、`error-handling §5 AC-012`
- **对应需求条目**：AC-012-1（计划提醒）、AC-012-2（可关、静默降级）；PRD §5.1/§6.4
- **参考严重度**：中

### B21（问题类型：L2-曲解 · 检模式不可切取消 R3 覆盖入口）

- **哪里不对**：`05:16`（T-051）「模式先验不可逆：session.mode 定后不变（换模式=abort 后重开）」与 `frontend-design.md:65 §3.6`「**你选择的模式可改**（R3：模式可切）」直接冲突——任务把 R3 覆盖入口降级为「abort 重开」的绕行路径；`mode_source` 的设计语义（`interaction-spec.md:66`：`mode` 省略=AI 自动选、传值=用户覆盖，`mode_source:"ai"|"user"`）只是记录来源，并非「不可再改」。
- **怎么改**：T-051 改为：会话进行中允许用户切模式（切换即更新 `mode`/`mode_source` 并提示已答题不回滚），仅保留「已出分后不回改」的边界；与 `AC-010-1` 的覆盖语义对齐，单测补切模式用例。
- **关联标识符**：`mode`、`mode_source=session|lp_default`、R3、`AC-010-1`、先验 fallback
- **关联文档**：`05-checking-domain.md T-051`、`frontend-design §3.6/§3.4`、`domain-model §4 状态机矩阵`、`acceptance-criteria AC-010-1`
- **对应需求条目**：AC-010-1（模式选择与先验）；PRD §4.3
- **参考严重度**：中

### B22（问题类型：L2-曲解 · admin/ai-stats 窗口与响应）

- **哪里不对**：`10:119`（T-1003）`GET /admin/ai-stats` 取近 **24h** 并按 purpose 自定义聚合 `{purpose, calls, ok, err, p50_ms, p95_ms, tokens_out}` ↔ `interaction-spec.md:130 §12`（`days:int(1..30)` **默认 7**，响应 `{window_days, calls, success_rate, p95_latency_ms, tokens_total, by_purpose, top_error_codes}`）与 `ops-design.md:44`（近 7 日成功率/P95/tokens）——窗口、字段、聚合维度三处全不同，dashboard 口径与签字号不一致。
- **怎么改**：T-1003 改为 `{days:1|7|30}` 默认 7、响应按契约 §12 字段名；补 `AI_UNAVAILABLE/AI_TIMEOUT/AI_OUTPUT_INVALID` 三码在该视图的聚合展示（`error-handling §5` 落位 AC-015 附近口径）。
- **关联标识符**：`GET /admin/ai-stats`、`days`、`近 7 日`、`AI_UNAVAILABLE #21`、`AI_TIMEOUT #22`、`AI_OUTPUT_INVALID #23`
- **关联文档**：`10-dataops-domain.md T-1003`、`interaction-spec §12`、`ops-design §4`
- **对应需求条目**：PRD §6.6 运营与可观测；constitution 一.9（错误码表口径一致）
- **参考严重度**：中

### B23（问题类型：L2-曲解 · 首页以外的 AC 编号-内容错位）

- **哪里不对**：`03:140-141`（T-036 验收）「AC-005-1＝正常解析出 ≥1 KP；AC-005-2＝不支持格式→415/413；AC-006-1＝扩写产出小点列表；AC-006-2＝扩写失败可重试不重样」与 `acceptance-criteria.md` 原文全错位：
  - `AC-005-1` = **多库隔离**（仅展示所选库内容不串库）——任务内 0 断言承接；
  - `AC-005-2` = **同名库冲突**（409）——被挪作「格式不支持」；
  - `AC-006-2` = **不支持格式/超限**——被挪作「扩写失败可重试」（后者非任何 AC）。
  另 `02:225-227`（T-029 验收）「AC-003-1＝拆解超时 failed、AC-003-2＝断网答题重试、AC-004-1＝0 KP/0 LP 拒绝」三条标签均错：`AC-003-1`＝正常诊断生成基线、**`AC-003-2`＝AI 追问澄清目标/领域、不生成空路线**（`acceptance-criteria.md:36-39`，`error-handling.md §5` 亦如此落位）、`AC-004-1`＝正常极致细拆 → **AC-003-2 的追问澄清流程在 02 域 0 承接**（T-021 `02:11-15` 仅 start→组卷→计分，无对话澄清阶段）。
- **怎么改**：① T-029/T-036 的 AC 标注按 acceptance-criteria 原文重写，拆解超时/扩写重试改挂到无 AC 的实现性验收（或回改 PRD 补 AC 后再引用）；② 在 02 域补 `POST /diagnostics/{session_id}/turns` 的追问澄清任务（输入不足→追问不空转、澄清后才 complete，`DIAGNOSIS_INPUT_INSUFFICIENT #6` 仅拦空输入），承接 AC-003-2；③ T-034/T-035 补 AC-005-1 多库隔离断言（按 `user_id + kb_id` 隔离，串库=0 条）与 AC-005-2 同名 409 断言。
- **关联标识符**：`AC-003-1`、`AC-003-2`、`AC-005-1`、`AC-005-2`、`AC-006-1`、`AC-006-2`、`DIAGNOSIS_INPUT_INSUFFICIENT #6`、`turns`、`KB_NAME_EXISTS #12`
- **关联文档**：`02-ding-domain.md T-029`、`03-knowledge-domain.md T-036`、`acceptance-criteria.md`、`error-handling §5`、`plan.md §4`
- **对应需求条目**：US-003/US-005/US-006 及其 AC 全文
- **参考严重度**：高

### B24（问题类型：L1-格式/登记）

- **哪里不对**：`REGISTRY.md:44`「任务拆解」行仍为「进行中/未开始/—」，`:46-68` 变更日志无任何任务阶段条目；实际 `.dd/tasks/` 已落 12 份文档（plan.md + 01~10 + 99）。按流程规则「每个阶段开工先登记、完成即更新」，任务阶段**未登记即成稿**，下游（doc-dd-impl / 验收）无法从单一入口发现这 12 份文件。
- **怎么改**：① `REGISTRY.md` 任务阶段状态改为本轮结论「🔴 阻断（校验未过）」并补登记 12 份文件清单（含 `validation-report.md` 自身）；② 变更日志追加「2026-10-17 任务包第 1 版生成 + 第 1 轮校验 🔴 阻断 27 项」条目；③ 后续修复每轮重跑后同步更新。
- **关联标识符**：`REGISTRY.md §3/§4`、`任务拆解`、`.dd/tasks/*`
- **关联文档**：`REGISTRY.md`、`plan.md §1`
- **对应需求条目**：`dd-workflow` 流程规则（阶段登记）
- **参考严重度**：中（形式项，但为流程硬要求）

### B25（问题类型：L2-曲解 · ops 冻结参数被改写）

- **哪里不对**：
  1. 性能达标线：`99:91` 本地接口 P95 **<150ms**、`99:92` 200 条 batch **<300ms**、`99:93` 采集落库 **<5s** ↔ `ops-design.md:53-55` 冻结值 **≤200ms / ≤200ms / ≤10s**（batch 被放宽 50%，GET 被收紧——两者都改了 R8 冻结口径，复测报告会与签字号不一致）；
  2. job 类型枚举：`01:202`（T-008）十种 `parse_doc/expand_doc/gen_video/gen_animation/gen_text/decompose/review_dispatch/notice_dispatch/backup/purge_soft_deleted`，**漏 `export_*`** ↔ `ops-design.md:40`（用户触发、同步流式、失败 `EXPORT_FAILED #41`）→ `#41` 在任务包中 0 抛出点；
  3. 调度时刻：`10:67` `purge_soft_deleted` 写「自续**每日 1 次**+启动时跑一次」，未落 `ops-design.md:39` 的**每日 04:00**；`backup` 任务 `10:94`「03:00±5min」可接受（≤ ops §5:57 的 03:10 前），但需与 ops §3 表述统一。
- **怎么改**：性能三项改回 ops §5 冻结值（若确需更严/更松，先回改 ops §5 再测）；`01:202` 枚举补 `export_*` 并在 10 域补对应注册/触发任务（对齐 `GET /data/export` 同步流式口径与 #41）；`10:67` 定死 04:00±5min。
- **关联标识符**：`≤200ms`、`≤10s`、`export_*`、`EXPORT_FAILED #41`、`purge_soft_deleted 04:00`、`backup 03:00`、R8、`T-904`、`T-008`
- **关联文档**：`99-hardening.md T-904`、`01-scaffold.md T-008`、`10-dataops-domain.md T-1001/T-1004`、`ops-design §3/§5`、`prd-design-mapping.md`
- **对应需求条目**：constitution 二.11（必须参数表来自 ops §2）；PRD §6.6；AC-016-1
- **参考严重度**：中

### B26（问题类型：L2-矛盾 · 粒度基线与标尺不一致）

- **哪里不对**：`plan.md:29` 自定「单任务 **50~200 行**（含测）」，与评审标尺 `l2.md:36`「任务粒度对吗？（**100-300 行**刚好）」不一致——按 50~200 行生成的任务，校验期会被判「过细/过碎」，造成标尺漂移。同时 `plan.md §4/§5` 自查表把 52 端点标为「✅ 按节成组落位」（`plan.md:60-76`），与 B1/B2/B19 的 4 漏 + 14 错 + 9 加戏冲突，属**自检结论不成立**。
- **怎么改**：`plan.md:29` 改为 100~300 行；重写 `plan.md §4/§5` 映射与自检状态（52 端点逐个标 ✅/🔴 并回填 B1/B2/B3 缺口行），修复后随重跑校验同步。
- **关联标识符**：`plan.md:29`、`plan.md §4/§5`、`l2.md:36`、100~300 行
- **关联文档**：`plan.md`、`doc-dd-validator/references/l2.md`、`doc-tasks/writing.md`
- **对应需求条目**：任务生成技能粒度规则
- **参考严重度**：中

### B27（问题类型：L2-曲解/开放 · 存在「实现期自行裁定」式语句，AI 还要问人）

- **哪里不对**：多处把未决问题留给实现期，违反「业务规则写清楚、AI 不再问人」与 constitution 一.15（先补设计再实现）：
  1. `03:66`（T-033）「……对齐 `EXPAND_NO_POINT` 错误语义，**错误表若有此码用之，否则 job failed+last_error**」——44 码表中 `EXPAND_NO_POINT #17` 明确存在，却写成条件句（应直接用 #17）；
  2. `10:40`（T-102）「ai_conversation 转写（**保留**？契约：清除行为数据；……→删；……）以契约 §11 清单为权威逐表实现」——句内问号未决，清/留范围在任务内悬空；
  3. `08:135`（T-086）「`intervention_id` 由 response? **……采用后者：first intervention 事件即建 log，契约不改**」——直接在任务里裁决「改用非契约方式满足契约」，未回改 `interaction-spec §9`（应走 doc-dd-fix，见 B5/B6）；
  4. `06:93`（T-064）「`RECORD_NOT_FOUND`（range 无数据时返回空数组而非错，**此码保留给 period 非法**）/ `VALIDATION_ERROR` period 枚举外」——同一输入（period 非法）给出两个候选码，而表内已有唯一 `RECORD_PERIOD_INVALID #31`；
  5. `02:229`（T-029）「单测覆盖 error-handling **定域相关码**」——引用范围模糊（L1 模糊词命中处），未列全量码名；
  6. `10:143`（T-1006）「前端无独立运维页，**health 供 start.bat 控制台打印与 hardening 核查**；控制台每 10 …」——控制台打印规格未定值（周期/格式未给），实现期需再问。
- **怎么改**：6 处逐条定死：① 直接用 `EXPAND_NO_POINT #17`；② 按 `interaction-spec:118`（behavior_event 物理删，学习成果保留）明确 ai_conversation 的清/留并写死；③ 回改 `interaction-spec §9` 或删除该自造机制，任务不得「契约不改」；④ period 非法唯一用 `RECORD_PERIOD_INVALID #31`（400）；⑤ 列出 T-029 覆盖的全量码名；⑥ 给出控制台打印的周期/格式定值并同步 `ops-design §4`。
- **关联标识符**：`EXPAND_NO_POINT #17`、`RECORD_PERIOD_INVALID #31`、`VALIDATION_ERROR`、`RECORD_NOT_FOUND`、`ai_conversation`、`intervention_id`、`health`、`start.bat`
- **关联文档**：`03-knowledge-domain.md T-033`、`10-dataops-domain.md T-1002/T-1004/T-1006`、`08-monitoring-domain.md T-086`、`06-records-domain.md T-064`、`02-ding-domain.md T-029`、`error-handling.md §2`、`interaction-spec §11/§9`、`constitution 一.15`
- **对应需求条目**：constitution 一.13/一.15/一.16；AC-009-2、AC-016-1
- **参考严重度**：中

---

## 四、结论与下一步

1. **本阶段不可通过**：27 个 B 项全部需修复，其中 B1~B14、B23 属于「照做会写错/会跑崩」的高危项。
2. **下一步**：由修复技能（doc-dd-repair / doc-dd-fix）按本报告逐项处置——**能改任务就改任务，需要改设计的（端点补充、字段新增、常量口径、错误码扩表）必须先回改已签字设计并重新签字，再回填任务**；禁止在任务层单方面发明。
3. **修复后必须重跑本技能复检**（阶段门禁），复检通过并把 `REGISTRY.md` 任务阶段置 🟢 后，方可进入实现阶段。
4. **需回改设计的项清单（先设计后任务）**：B1（如确认端点不删则无需改设计，仅补任务）、B2 的 `GET /points/{id}` 与 `GET /points?status=`、B4 的 `target_minutes/over_budget/plan_kp/answers/score_draft/from_status`、B9 的 `baseline_interval` 存储粒度、B11 的等级阈值表、B13 的 44 码扩表、B18/B19 的路由与端点增删、B22/B25 的 ops 参数口径、B27③。

---

## 五、附录 A：本轮复检清单（修复后逐项打勾）

| # | 复检项 | 关联 B |
|---|---|---|
| A1 | `interaction-spec §1~§12` 52 端点 → 任务承接矩阵全 ✅（4 漏端点补齐、14 处路径/方法改对、9 个端点 + 2 个页面加戏裁定） | B1/B2/B19 |
| A2 | 全任务文档 0 处表外错误码；HTTP 状态与码表一致；`T-903` 连续性基线同步 | B13 |
| A3 | 任务中所有 `status/枚举/字段名` 与 `domain-model §2` 的 CHECK、列名逐字一致（含 8 类 event_type、三态 check_session、二态 review_task） | B3/B4/B5 |
| A4 | `judge_signals` 四字段 + `judge_summary` + `#28` 降级 | B10/B12 |
| A5 | 复习基线 = ops §2 九档 5m~30d 封顶 30d；判定主体/到期迁移/ai_adjust 与 flows §8 一致；T-002 单测与 T-071 同值 | B9/B10 |
| A6 | 养成常量 = flows §7.1（exp 两源、三属性、8 徽章） | B11 |
| A7 | 失焦接口 = 契约 §9（trigger/duration_ms/page_path → action/game）；阈值 = ops §2；AI 决策点②⑧有承接 | B6/B7/B8 |
| A8 | 首页 `/` 任务存在且 AC-002-1/2 有断言 | B15 |
| A9 | 上传三源 PDF/笔记/链接；记录 period=day/week/month/year + 契约五指标 | B14/B16 |
| A10 | 字段级 13 类与契约逐条一致（分页 limit/offset、confirm、settings {key}、media_type 等） | B17 |
| A11 | 路由 = frontend §2 十条；无 /notifications、/settings 加戏页 | B18 |
| A12 | D3 规则、notice_dispatch 每分钟、push disabled_at、静默降级、`POST /push/test` | B20 |
| A13 | AC 编号-内容按 acceptance-criteria 原文重写；AC-003-2 追问澄清、AC-005-1 多库隔离有承接 | B23 |
| A14 | `REGISTRY.md` 任务阶段已登记且状态=本轮结论 | B24 |
| A15 | ops 冻结参数（性能线、job 枚举、调度时刻）与 ops §3/§5 一致 | B25 |
| A16 | `plan.md §4/§5` 映射与自检重写；粒度基线 100~300 行 | B26 |
| A17 | 0 处「若有/否则/保留？/自行裁定」式开放语句 | B27 |

---

## 六、附录 B：本轮校验方法与口径

- **L1**：逐任务解析标题与 6 段结构（86/86 无缺失）；ID 连续性与 `plan.md §2` 计数表逐行比对；模糊词全量正则扫描（命中 1 处非实质）；表格完整性目检。
- **L2**：
  - 端点承接矩阵：`interaction-spec` 端点表（52 行，`:133` 计数自证）× `.dd/tasks/*.md` 全文检索；
  - 数据一致性：`domain-model §2` 的字段名与 CHECK 枚举 × 任务中出现的列名/枚举值；
  - 错误码：`error-handling §2` 44 码表 × 任务中全部 `UPPER_SNAKE` 码名与 HTTP 状态；
  - 常量与规则：`ops-design §2/§3/§5/§6/§7`、`business-flows §7.1/§8/§9.1` 冻结值 × 任务常量段；
  - AC 承接：`acceptance-criteria.md` AC-001~016 × 任务「验收」段引用；
  - AI 决策点：`architecture/business-flows` 决策点编号 × 任务中 `ai_core/purpose` 调用点。
- **口径**：设计包已签字，以设计为唯一事实来源；任务与设计冲突时，一律判任务侧问题；确需改设计者，标注「先回改设计」而不判为可直接改任务。
