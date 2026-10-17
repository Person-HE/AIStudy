# 领域模型（domain-model.md）

> **覆盖清单**：E1 17 实体→§2；F2 层级关系→§1/§3；R1 状态字段→§4；R6 user_id→§5（#40/#74）；R7 软删 deleted_at（#76）；F9 周期字段（#58）；F11 采集字段（#62）；D4 user_id 生成落位（#97，方案详见 security-design）。
> 支撑表（6 张）为业务跑起来的最小必需，各由 PRD 条目直接倒逼：lesson_media←F5、intervention_log←F12、push_subscription←I2、ai_call_log←I1、job_task←F5、user_setting←User 设置(默认)。

## 0. 通用约定
- 存储：SQLite。`id INTEGER PRIMARY KEY AUTOINCREMENT`；`user_id INTEGER NOT NULL`（全表，多租户位）。
- 时间：`TEXT`，ISO8601 UTC（`2026-10-16T03:16:00Z`）；日期粒度 `TEXT 'YYYY-MM-DD'`。
- 软删：业务表统一 `deleted_at TEXT NULL`（R7，恢复窗口周期见 security-design D2）；查询默认过滤 `deleted_at IS NULL`。
- 枚举：`TEXT + CHECK(...)`；JSON 列仅存展示/回放型数据（transcript、meta），**禁止**用 JSON 替代可查询的关系列。
- 租户注入：data 层所有查询强制拼 `user_id = LOCAL_USER_ID`（v1 固定），调用方不传 user_id。

## 1. 核心实体列表（17 PRD 实体）

| 实体 | 一句话说明 | 关键属性 | 和谁有关系 |
|---|---|---|---|
| User | 使用本产品的唯一角色 | id, nickname, level, device_fp | 1:N 几乎所有实体 |
| KnowledgeBase | 用户的知识库 | name, description | 含 N KnowledgeDoc/KnowledgePoint；**目标专属库**：decompose 为目标自动创建 1 个 KB（name="目标：{desc}"），拆解产出的 KP/LP 全部挂此库（flows §3） |
| KnowledgeDoc | 资料源（上传/AI 生成） | type, content, status | 属 1 KB |
| KnowledgePoint | 概念单元（可含多小点） | title, summary, order | 属 1 KB，含 N LearningPoint |
| LearningPoint ★ | 不可再分小点，检的触发对象 | est_minutes, status, mastery, content | 属 1 KP，触发 N CheckSession/ReviewTask |
| Goal | 目标 | description, source_text | 属 1 User，下挂 1 LearningPath |
| LearningPath | 路线 | kp_order(JSON) | 属 1 Goal，下挂 N Plan |
| Plan | 周计划 | week_start | 属 1 Path，含 N ChecklistItem |
| ChecklistItem | 日清单 | date, done | 属 1 Plan，关联 N LearningPoint |
| CheckSession | 一次检 | mode, result, judge_signals | 属 1 LearningPoint |
| ReviewTask | 复习任务 | due_at, ai_adjust, status | 属 1 LearningPoint |
| BehaviorEvent | 行为事件 | event_type, page_path, meta | 属 1 User |
| LearningRecord | 周期聚合 | period_type/value, 指标 | 属 1 User |
| Achievement | 养成成就 | level, exp, badges | 属 1 User（单行） |
| DiagnosticResult | 诊断结果 | level_assess, advice | 属 1 User，作为 Goal 输入 |
| AIConversation | AI 对话消息 | session_id, role, content | 属 1 User，挂 lp/kb/diag/check |
| Notification | 通知记录 | channel, status | 属 1 User |

## 2. 表结构设计（字段级）

### user（User）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | 即 user_id |
| tenant_id | INTEGER | NULL | 多租户预留位（S1），v1 恒 NULL |
| nickname | TEXT | NOT NULL DEFAULT '学习者' | 昵称 |
| level | INTEGER | NOT NULL DEFAULT 1 | 当前角色等级（冗余自 achievement，读多写少） |
| device_fp | TEXT | NOT NULL | 本地设备标识（D4 生成方案见 security §2） |
| status | TEXT | CHECK(active/disabled) DEFAULT 'active' | 预留 |
| created_at | TEXT | NOT NULL | |

### user_setting
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL, FK user.id | |
| key | TEXT | NOT NULL, UNIQUE(user_id,key) | 仅 UI 级设置（昵称、Push 总开关）；**业务参数不入此表**（R8 锁死） |
| value | TEXT | | |
| created_at | TEXT | NOT NULL | 生命周期字段（constitution 二.8） |
| deleted_at | TEXT | NULL | 软删（§0 通用约定） |

### knowledge_base
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL | |
| name | TEXT | NOT NULL | 同名冲突校验（AC-005-2） |
| description | TEXT | NULL | |
| created_at / deleted_at | TEXT | | 软删 |

部分唯一索引：`UNIQUE(user_id, name) WHERE deleted_at IS NULL`。

### knowledge_doc
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / kb_id | INTEGER | NOT NULL, FK | kb→knowledge_base |
| type | TEXT | CHECK(pdf/note/link/ai_generated) | 上传三类 + AI 扩写生成 |
| title | TEXT | NOT NULL | |
| content | TEXT | | 原文（笔记直存；PDF 存提取文本） |
| source_url | TEXT | NULL | link 类型 |
| file_path | TEXT | NULL | pdf 原文件本地路径 |
| status | TEXT | CHECK(parsing/ready/failed) DEFAULT 'parsing' | F5 异步解析 |
| error_code | TEXT | NULL | 见 error-handling |
| created_at / deleted_at | TEXT | | |

### knowledge_point
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / kb_id | INTEGER | NOT NULL, FK | |
| doc_id | INTEGER | NULL, FK | 来源资料；AI 汇总生成时可空 |
| title / summary | TEXT | NOT NULL | |
| order_index | INTEGER | NOT NULL | KB 内顺序 |
| created_at / deleted_at | TEXT | | |

### learning_point ★（检的触发对象）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / kp_id | INTEGER | NOT NULL, FK | |
| title | TEXT | NOT NULL | |
| content | TEXT | NULL | **讲解原文**（PRD M3 交付物；gen_text job 落库，交互契约 §5 `original_text` 数据源）；空=未生成，状态由 `job_task(type=gen_text, payload.lp_id)` 推导 |
| est_minutes | INTEGER | NOT NULL, CHECK(3<=x<=10) | 3-10 分钟（F2） |
| status | TEXT | NOT NULL, CHECK(...) | 见 §4 状态机 |
| mastery | REAL | NOT NULL DEFAULT 0 | 0~1，复习微调输入（R4） |
| order_index | INTEGER | NOT NULL | KP 内顺序 |
| learned_at / last_check_at | TEXT | NULL | |
| created_at / updated_at / deleted_at | TEXT | | |

### goal
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL | |
| description | TEXT | NOT NULL | 目标描述 |
| source_text | TEXT | | 用户原话（PRD：来源=用户原话） |
| diagnostic_id | INTEGER | NULL, FK diagnostic_result.id | 诊断→目标追溯（interaction-spec §3 请求体落位） |
| kb_id | INTEGER | NULL, FK knowledge_base.id | 目标专属 KB（decompose 自动创建，flows §3）；非拆解目标可空 |
| status | TEXT | CHECK(active/done/archived) DEFAULT 'active' | |
| created_at / deleted_at | TEXT | | |

### learning_path
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / goal_id | INTEGER | NOT NULL, FK | |
| kp_order | TEXT(JSON) | NOT NULL | 有序 kp_id 数组（F2 路线顺序） |
| created_at / deleted_at | TEXT | | |

### plan（周计划）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / path_id | INTEGER | NOT NULL, FK | |
| week_start | TEXT | NOT NULL, CHECK 周一 | 'YYYY-MM-DD'，UNIQUE(user_id, path_id, week_start) |
| created_at / deleted_at | TEXT | | |

### checklist_item（日清单）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / plan_id | INTEGER | NOT NULL, FK | |
| date | TEXT | NOT NULL | 'YYYY-MM-DD' |
| done | INTEGER | NOT NULL DEFAULT 0 | 日清单整体完成 |
| created_at / deleted_at | TEXT | | |

关联表 `checklist_item_lp`：`(checklist_item_id, learning_point_id, order_index)`，PK 联合；点位完成以 learning_point.status 为准，不重复存。

### check_session（一次检）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / lp_id | INTEGER | NOT NULL, FK | |
| mode | TEXT | CHECK(socratic/feynman/quiz/game) | 四模式（F7） |
| mode_source | TEXT | CHECK(ai/user) DEFAULT 'ai' | 用户覆盖留痕（R3） |
| status | TEXT | CHECK(running/finished/aborted) DEFAULT 'running' | aborted=游戏中途退出（AC-010-2） |
| content | TEXT(JSON) | | 题目/对话脚本（quiz/game 含 answer_index 判定键，**不下发**——契约见 interaction-spec §6 注） |
| transcript | TEXT(JSON) | | 作答回放 |
| result | TEXT | CHECK(mastered/not_mastered) NULL | finished 时必填（R2） |
| judge_signals | TEXT(JSON) | NULL | **可量化信号**：{consistency, recall_completeness, turns, latency_ms}（F8/R2） |
| judge_summary | TEXT | NULL | AI 判定依据说明（禁止无依据放行留痕） |
| started_at / finished_at | TEXT | | 会话起止时间
| created_at / deleted_at | TEXT | | 软删（§0 通用约定） |

### review_task
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id / lp_id | INTEGER | NOT NULL, FK | |
| due_at | TEXT | NOT NULL | 基线 + AI 微调后的下次时间（R4） |
| baseline_interval | TEXT | NOT NULL | 命中的基线档位（如 '1d'） |
| ai_adjust | REAL | NOT NULL DEFAULT 1.0 | 微调系数（>1 延后 / <1 提前） |
| status | TEXT | CHECK(pending/done) DEFAULT 'pending' | |
| result | TEXT | CHECK(kept/decayed) NULL | 复习判定：保持/遗忘 |
| created_at / completed_at | TEXT | |
| deleted_at | TEXT | NULL | 软删（§0 通用约定） |

### behavior_event（BehaviorEvent）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL | |
| event_type | TEXT | CHECK(click/dwell/scroll/page_view/focus_loss/focus_gain/idle_tick/intervention) | F11 全量类型 + 介入完成回执（intervention，键白名单见 security §3.1） |
| page_path | TEXT | NOT NULL | 页面路径 |
| ts | TEXT | NOT NULL | 时间戳 |
| meta | TEXT(JSON) | | **白名单元数据：以 security §3.1 为唯一权威（按 event_type 分键：click={x,y,target_tag}、dwell={duration_ms}、scroll={scroll_ratio}、page_view={from}、focus_*/idle_tick={duration_ms,trigger}）**；禁止出现输入内容/输入框值（AC-013-2） |
| batch_id | TEXT | | 批量上报分组 |

一键清除 = `DELETE FROM behavior_event WHERE user_id=?`（物理删，不走软删，PRD §5.7 语义为"清除"）。

### learning_record
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL | |
| period_type | TEXT | CHECK(day/week/month/year) | F9 四周期 |
| period_value | TEXT | NOT NULL | day:'2026-10-16'；week:'2026-W42'；month:'2026-10'；year:'2026' |
| points_mastered | INTEGER | DEFAULT 0 | |
| checks_done | INTEGER | DEFAULT 0 | |
| check_pass_rate | REAL | DEFAULT 0 | |
| study_minutes | INTEGER | DEFAULT 0 | |
| status_snapshot | TEXT(JSON) | | 该周期"实时状态"摘要（PRD §3.2 记录） |
| created_at | TEXT | NOT NULL | |
| updated_at / deleted_at | TEXT | | UNIQUE(user_id, period_type, period_value) WHERE deleted_at IS NULL |

### achievement（单行/用户）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL, UNIQUE WHERE deleted_at IS NULL | |
| level | INTEGER | DEFAULT 1 | 打怪升级式等级（F13） |
| exp | REAL | DEFAULT 0 | 由 mastery 聚合（掌握度=属性成长） |
| attributes | TEXT(JSON) | | 养成属性集 {focus, memory, logic…} |
| badges | TEXT(JSON) | | 徽章 id 列表 |
| progress | REAL | DEFAULT 0 | 升级进度 0~1 |
| updated_at | TEXT | |
| created_at / deleted_at | TEXT | | 软删（§0 通用约定） |

### diagnostic_result
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL | |
| goal_text | TEXT | NOT NULL | 用户想学什么 |
| dialogue | TEXT(JSON) | | 诊断对话（AIConversation 另存全量） |
| test_answers | TEXT(JSON) | | 少量测试题作答 |
| level_assess | TEXT | NOT NULL | 水平评估结论 |
| score | REAL | | 量化评估值 |
| advice | TEXT | | 建议（Goal 生成输入） |
| created_at / deleted_at | TEXT | | 软删（§0 通用约定） |

### ai_conversation
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL | |
| session_id | TEXT | NOT NULL, INDEX | 一轮会话分组 |
| ref_type | TEXT | CHECK(diagnosis/learning_point/kb/check) | 挂载对象（Glossary：关联 lp/kb） |
| ref_id | INTEGER | NOT NULL | |
| role | TEXT | CHECK(user/ai) | |
| content | TEXT | NOT NULL | |
| created_at / deleted_at | TEXT | | 软删（§0 通用约定） |

### notification
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK | |
| user_id | INTEGER | NOT NULL | |
| channel | TEXT | CHECK(inapp/webpush) | 双渠道（I2） |
| title / body | TEXT | NOT NULL | |
| status | TEXT | CHECK(unread/read/pushed/failed) DEFAULT 'unread' | |
| biz_ref | TEXT(JSON) | NULL | 跳转引用 {type, id}（如到期 ReviewTask） |
| created_at / read_at / deleted_at | TEXT | | 软删（§0 通用约定） |

### 支撑表（6）

> 生命周期字段对齐 constitution 二.8：全部带 `user_id NOT NULL, created_at, deleted_at`（软删，§0 通用约定）；push_subscription 另有 `disabled_at` 承载订阅端点失效生命周期（ops §7），与 `deleted_at` 职责不冲突；lesson_media 带 `deleted_at` 后可被 security §5「DELETE /data/records 级联业务表」覆盖。

| 表 | 字段 | 说明 |
|---|---|---|
| lesson_media | id, user_id, lp_id, media_type(video/animation), status(queued/running/ready/failed), progress REAL, file_path, error_code, created_at, updated_at, deleted_at | F5 异步生成物状态与进度 |
| intervention_log | id, user_id, trigger(idle/switch_tab), threshold_applied REAL, action(hint/popup/minigame), ai_decision JSON, resolved INTEGER NOT NULL DEFAULT 0（由 behavior_event event_type=intervention 回执置 1，契约 §9）, created_at, deleted_at | F12 介入留痕（防劝退复盘、护栏调参依据） |
| push_subscription | id, user_id, endpoint, p256dh, auth, created_at, disabled_at, deleted_at | I2 Web Push 端点 |
| ai_call_log | id, user_id, purpose(8 用途枚举), model, backend(cloud/local), latency_ms, tokens_in/out, ok, error_code, created_at, deleted_at | I1 调用审计/成本/降级分析 |
| job_task | id, user_id, type, payload JSON, status(pending/running/done/failed), runs, next_run_at, last_error, created_at, updated_at, deleted_at | F5/F10 异步与定时任务 |
| user_setting | 见 §2 | User 设置(默认) |

## 3. 层级关系图（F2、E1）

```
User ─1:N─ KnowledgeBase ─1:N─ KnowledgeDoc
                    └────1:N─ KnowledgePoint ─1:N─ LearningPoint★
User ─1:N─ DiagnosticResult ─(输入)→ Goal ─1:1─ LearningPath(kp_order) ─1:N─ Plan ─1:N─ ChecklistItem ─M:N─ LearningPoint★
LearningPoint★ ─1:N─ CheckSession
LearningPoint★ ─1:N─ ReviewTask
LearningPoint★ ─1:N─ LessonMedia / CheckSession / AIConversation(ref)
User ─1:N─ BehaviorEvent / LearningRecord / Notification / AIConversation
User ─1:1─ Achievement
```

## 4. LearningPoint 状态机（R1；主干与 PRD §5.1 一致，另含设计增补：检中→待检）

| 从 \ 到 | 未学 | 学习中 | 待检 | 检中 | 已掌握 | 需复习 |
|---|---|---|---|---|---|---|
| 未学 | — | ✅ 开始学习 | | | | |
| 学习中 | | — | ✅ 学完标记 | | | |
| 待检 | | | — | ✅ 进入检 | | |
| 检中 | ✅ **判未掌握回流** | | ✅ 中止回待检（abort） | — | ✅ 判定掌握 | |
| 已掌握 | | | | | — | ✅ 遗忘曲线到期 |
| 需复习 | | ✅ 复习进入重学 | | | ✅ 复习通过 | — |

- 其余迁移一律非法：data 层 `update_lp_status()` 校验白名单，非法即抛 `INVALID_STATE_TRANSITION`（error-handling）。
- 设计增补（AC-010-2，PRD 未列）：`abort` 中止 → 同事务 `检中→待检`（不判定、可重开检）；主干迁移仍与 PRD §5.1 一致。
- 实现约束：状态变更必须与触发事件同事务（检结果落库 + 状态迁移 + 记录聚合一体）。

## 5. user_id 与索引（R6、#74）
- 每表首查索引：`(user_id, ...)` 复合前缀——`behavior_event(user_id, ts)`、`learning_point(user_id, kp_id, status)`、`review_task(user_id, status, due_at)`、`checklist_item(user_id, date)`、`ai_conversation(user_id, session_id)`、`notification(user_id, status)`。
- behavior_event 为最高频表：批量插入（≥5s/20 条），一键清除走整表按 user_id DELETE，按月分区不做（单用户量级，禁止过度设计）。
- 所有对外 SELECT 必须可由 `user_id` 索引覆盖，**禁止全表扫描**（constitution 红线关联项：禁止循环里查 DB）。
