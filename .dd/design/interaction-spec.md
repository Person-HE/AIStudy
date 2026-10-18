# 交互契约（interaction-spec.md）

> **覆盖清单**：#8/#43 诊断拆解 API；#12/#47 知识 API；#16/#52 学习答疑 SSE；#21/#55 检 API；#25 记录成就；#28 复习；#32 行为上报与介入；#80 SSE 契约；#86 通知与 Push；#101 数据导出/清除 API（见文末补录）。
> 通用规则：Base `/api/v1`；无鉴权（v1 不登录，I3），服务端恒取 LOCAL_USER_ID；错误统一 `{code, message, details?}` + HTTP 状态（详见 error-handling.md）；时间为 ISO8601 UTC；分页默认 `limit=50&offset=0`。
> 变更记录（2026-10-18 任务阶段修复回改，已重新签字）：§3 新增 `GET /goals` 列表端点（任务/计划页所需，报告 B19 判定为设计遗漏）；§9 focus 响应补 `intervention_id`（B27③，消除任务自造机制）；§12 新增 `GET /admin/health`（ops §8 控制台/hardening 数据源，任务已有实现体）；§13 计数 52→54；§6 补 D7 模式切换例外条款（第 2 轮 B8 回改）。详见 REGISTRY 变更日志。

## 1. 用户与设置

| 方法 | 路径 | 说明 | 请求体 | 响应体 | 鉴权 |
|---|---|---|---|---|---|
| GET | /me | 当前本地用户 | — | `{user_id:int, nickname:str, level:int, created_at:str}` | 公开 |
| PATCH | /me | 改昵称 | `{nickname:str(1..20)}` | 同上 | 公开 |
| GET | /settings | 全部设置 | — | `{items:[{key:str, value:str}]}` | 公开 |
| PUT | /settings/{key} | 改设置（仅白名单 key：nickname/push_enabled） | `{value:str}` | `{key, value}`；非白名单→400 `SETTING_KEY_LOCKED` | 公开 |

## 2. 诊断（F1、#43）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| POST | /diagnostics | 开始诊断 | `{goal_text:str(1..1000)}` | 201 `{session_id:str, first_question:str}`；空/纯空白→400 `DIAGNOSIS_INPUT_INSUFFICIENT`（表单级拦截）；非空但模糊（AC-003-2）→ 正常建会话、AI 追问澄清（flows §3），不报错 |
| POST | /diagnostics/{session_id}/turns | 诊断对话（SSE） | `{content:str(1..2000)}` | SSE：`token{t:str}`×N → `done{kind:"question"\|"test_ready", test?:[{qid:str, stem:str, options:[str]}]}` |
| POST | /diagnostics/{session_id}/complete | 提交测试题，出结果 | `{test_answers:[{qid:str, answer:str}]}` | `{diagnostic_id:int, level_assess:str, score:float(0..1), advice:str}`；会话不完整→409 `DIAGNOSIS_NOT_READY` |
| GET | /diagnostics/latest | 最近一次诊断 | — | 同上 + `{created_at}`；无→404 `DIAGNOSTIC_NOT_FOUND` |

## 3. 定：目标/拆解/清单（M1、F2、#8）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| POST | /goals | 建目标并触发起拆解（异步）；同步自动创建目标专属 KB | `{description:str(1..500), source_text:str, diagnostic_id:int}` | 201 `{goal_id:int, job_id:int, kb_id:int}`（kb_id=目标专属 KB，decompose 产出的 KP 全部挂此库） |
| GET | /goals | 目标列表（计划页/首页所需） | query `status:"active"\|"done"\|"archived"\|"all"`（默认 active） | `{items:[{goal_id, description, status, kb_id:int?, decompose:{status:"pending/running/ready/failed"}}]}`（decompose 同 §3 GET /goals/{id} 语义，由 decompose job 状态推导） |
| GET | /goals/{goal_id} | 目标全量（含拆解进度） | — | `{goal_id, description, status, kb_id:int?, decompose:{status:"pending/running/ready/failed", error_code?}, path?:{path_id, kp_order:[int]}, plans?:[{plan_id, week_start}]}` |
| POST | /goals/{goal_id}/refine | 要求拆更细（AC-004-2） | `{target_depth:"learning_point"}` | 202 `{job_id:int}`（重拆异步） |
| GET | /plans | 周计划列表 | query `week:str 'YYYY-Www'` | `{items:[{plan_id, path_id, week_start, checklist_count:int}]}` |
| GET | /today | 今日日清单 | — | `{date:str, items:[{checklist_item_id:int, done:bool, points:[{lp_id:int, title:str, est_minutes:int(3..10), status:enum, kb_id:int}]}]}` |
| PATCH | /checklist-items/{id} | 整日勾选 | `{done:bool}` | `{checklist_item_id, done}` |

> 拆解层级校验（F2）：`decompose` job 完成前 `GET /goals/{id}.decompose.status != ready` 时，`/today` 对该目标返回空列表 + `decompose.status`，前端呈现"生成中"。

## 4. 知识（M2、F3、F4、#12、#47）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| GET | /kbs | 知识库列表 | — | `{items:[{kb_id, name, description?, doc_count:int, point_count:int}]}` |
| POST | /kbs | 新建 | `{name:str(1..50), description?:str(1..200)}` | 201 `{kb_id, name, created_at}`；同名→409 `KB_NAME_EXISTS`（AC-005-2） |
| DELETE | /kbs/{kb_id} | 删库（软删，级联软删下属；危险删除类，constitution 二.10） | `{confirm:true}` | 204；confirm 缺失/非 true→400 `CONFIRM_REQUIRED`(#39) |
| POST | /kbs/{kb_id}/docs | 上传/录入资料（异步解析） | multipart `file`（PDF ≤20MB）或 `{type:"note", content:str}` 或 `{type:"link", url:str}` | 202 `{doc_id:int, job_id:int}`；类型不符→415 `UNSUPPORTED_FILE_TYPE`（AC-006-2）；超限→413 `FILE_TOO_LARGE` |
| GET | /kbs/{kb_id}/docs | 资料列表 | — | `{items:[{doc_id, type:enum, title, status:enum, error_code?}]}` |
| GET | /kbs/{kb_id}/points | 知识点列表（F3 学时任选库） | — | `{items:[{kp_id, title, summary, order_index, lp_count:int}]}` |
| GET | /kbs/{kb_id}/points/{kp_id} | 知识点下小点 | — | `{kp_id, title, summary, points:[{lp_id, title, est_minutes, status, mastery}]}` |
| POST | /kbs/{kb_id}/expand | AI 扩写补体系（对该库） | `{scope:"kb", focus?:str}` | 202 `{job_id}`（生成新 Doc/Point） |

## 5. 学（M3、F5、F6、N2、#16、#52）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| GET | /points/{lp_id}/lesson | 小点学习页数据 | — | `{lp:{lp_id, title, est_minutes, status, mastery}, original_text:str（=learning_point.content；未生成/生成失败时为空串）, text:{status:"pending"\|"ready"\|"failed", job_id?:int, error_code?:44}, video:{media_id?, status, progress:0..1, file_url?}, animation:{media_id?, status, progress, file_url?}}`。**幂等副作用完整清单（constitution 一.16 所指清单，缺一即为未文档化副作用）**：① 状态迁移：首访 未学→学习中、点「重新学」需复习→学习中（白名单见 domain-model §4）；② `content` 为空 → enqueue `gen_text`；③ 无 media → enqueue `gen_video/gen_animation`；④ GET /me 首访建号（security §2、architecture §3 `get_or_create_local_user`）。重复访问不重复迁移、不重复入队；`text.status=failed` 时按 #44 由 lesson 页提供重试入口 |
| POST | /points/{lp_id}/complete | 标记学完（学习中→待检，R1） | `{study_seconds:int}` | `{lp_id, status:"待检"}`；非法迁移→409 `INVALID_STATE_TRANSITION` |
| POST | /points/{lp_id}/lesson/media | 重试生成（AC-007-2；`text` 为原文 gen_text 重试，错误 #44） | `{media_type:"video"\|"animation"\|"text"}` | 202 `{media_id?, job_id}`（text 时 media_id 省略） |
| GET | /points/{lp_id}/qa | 答疑（SSE 流式，F6） | query `q:str`（≤2000） | SSE：`token{t:str}`×N → `done{conversation_id:int}`；超范围→SSE `error{code:"OUT_OF_KB_SCOPE", message, suggestions:[{kb_id, name}]}`（AC-008-2） |
| GET | /jobs/{job_id} | 异步任务状态（F5 占位进度） | — | `{job_id, type:enum, status:enum, progress:0..1, error_code?}`；不存在→404 `JOB_NOT_FOUND` |

**SSE 契约（#80）**：`Content-Type: text/event-stream`；event ∈ {token, done, error}；payload 为单行 JSON；15s 心跳注释帧；连接断开即终止、不自动续传（客户端带 `Last-Event-ID` 重连续写同一 session）。首字延迟目标见 ops-design §5 指标。

## 6. 检（M4、F7、F8、R3、#21、#55）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| POST | /points/{lp_id}/checks | 开检（省略 mode=AI 自动选；传 mode=用户覆盖，F7/R3） | `{mode?: "socratic"\|"feynman"\|"quiz"\|"game"}` | 201 `{check_id, mode:enum, mode_source:"ai"\|"user", content:四模式结构见表后注}`；前一检 running→409 `CHECK_ALREADY_RUNNING`；**例外（第 2 轮 B8 回改 D7）：带 `mode` 且与当前 running 会话 mode 不同→更新该 session 的 mode/mode_source="user"，返回同一 check_id（200 幂等更新，不新建、不报 409）；不带 mode 或 mode 相同→409 `CHECK_ALREADY_RUNNING`** |
| POST | /checks/{check_id}/turns | 对话作答（苏格拉底、费曼；SSE 流式） | `{content:str(1..2000)}` | SSE：`token{t:str}`×N → `done{turn_index:int, signals:{consistency:0..1, recall_completeness:0..1}}` |
| POST | /checks/{check_id}/answers | 逐题作答（quiz/game；计入 transcript） | `{qid:str, answer_index:int}` | 201 `{check_id, qid, correct:bool, turn_index:int}`（correct 服务端比对判定键，供游戏即时反馈）；检不存在→404 `CHECK_NOT_FOUND`；aborted→409 `CHECK_ABORTED` |
| POST | /checks/{check_id}/complete | 提交判定（对话类可补终局作答；quiz/game 于题目作答完毕后提交） | `{final_answer?:str}` | `{check_id, result:"mastered"\|"not_mastered", judge_signals:{consistency:0..1, recall_completeness:0..1, turns:int, latency_ms:int}, judge_summary:str, lp_status:enum}`（AC-009-1/2；R2 信号必填；判定输入=transcript[turns+answers]+signals，`final_answer` 仅对话类终局补充、入 transcript） |
| POST | /checks/{check_id}/abort | 中途退出（AC-010-2） | — | 200 `{check_id, status:"aborted"}`（不判定；同事务 lp 检中→待检，可重开检） |
| GET | /checks/{check_id} | 查询 | — | `{check_id, lp_id, mode, mode_source, status, result?, judge_signals?, started_at, finished_at?}` |

> **`content` 四模式字段级结构（开检响应下发；B1）**：
> - socratic / feynman：`{opening:str}`（首轮问题，后续走 turns SSE 流式生成）
> - quiz：`{questions:[{qid:str, stem:str, options:[str]}]}`
> - game：`{game_type:"quiz_fruit"|"match", questions:[{qid, stem, options:[str]}]}`（与 quiz 同构，game_type 控制呈现）
> - 判定键 `answer_index` 只存服务端 `check_session.content`（逐题判分与 AI 判定用），**不下发客户端**（防作弊）。

## 7. 记录与成就（M5、F9、#25）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| GET | /records | 周期聚合（F9 四周期） | query `period:"day"\|"week"\|"month"\|"year", value:str`（day:'2026-10-16'/week:'2026-W42'/month:'2026-10'/year:'2026'） | `{period_type, period_value, points_mastered:int, checks_done:int, check_pass_rate:0..1, study_minutes:int, status_snapshot:json, updated_at}`；无数据→200 全 0（AC-015-2 不报错） |
| GET | /records/range | 趋势（图表） | query `period, from, to` | `{items:[同上], total:{…}}` |
| GET | /achievement | 养成状态 | — | `{level:int, exp:float, attributes:{str:number}, badges:[str], progress:0..1, updated_at}` |

## 8. 复习（M6、R4、#28）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| GET | /reviews | 到期复习列表 | query `due:"today"\|"overdue"\|"all"` | `{items:[{review_task_id, lp:{lp_id, title, kb_id}, due_at, baseline_interval, ai_adjust}]}` |
| POST | /reviews/{review_task_id}/complete | 完成复习（AI 判 kept/decayed） | `{self_report?:str(0..500)}` | `{result:"kept"\|"decayed", mastery:0..1, lp_status:enum, next:{review_task_id, due_at}\|null}`；**状态机与 flows §2/§8、domain-model §4 一致**：decayed → lp 维持「需复习」不变（矩阵对角 —）+ due_at 提前（更密集，AC-014-2）；kept → lp **需复习→已掌握**（同事务）并生成下一档任务 |
| GET | /reviews/upcoming | 未来 7 天排期 | — | `{items:[{lp_id, title, due_at}]}` |

## 9. 监测与介入（M7、F11、F12、#32）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| POST | /events/batch | 行为批量上报（F11）+ 介入完成回执（F12） | `{events:[{event_type:enum, page_path:str(1..200), ts:str, meta?:json}], batch_id:str}` | 202 `{accepted:int, dropped:[{index, reason}]}`；meta 含禁键→400 `EVENT_META_FORBIDDEN`（AC-013-2）；event_type 非法→400 `EVENT_TYPE_INVALID`。**介入完成回执约定**：`event_type:"intervention"` 的 meta 键仅 `intervention_id/correct/game_type`（白名单见 security §3.1），服务端据 `meta.intervention_id` 回写 `intervention_log.resolved=1`；intervention_id 无效则忽略（仅记日志，不报错、不影响同批其余事件） |
| POST | /monitoring/focus | 失焦上报→AI 决策（P1） | `{trigger:"idle"\|"switch_tab", duration_ms:int, page_path:str}` | `{action:"none"\|"hint"\|"popup"\|"minigame", reason:str, cooldown_remaining_ms:int, intervention_id?:int, game?:{game_type:"quiz_fruit"\|"match", payload:{question, options:[str], answer_index:int}}}`；action 为 popup/minigame 时服务端建 intervention_log 并返回 `intervention_id`（前端回执 §9 events 时经 meta 回传），none/hint 不建 log、省略该字段；冷却内重复→`action:"none"`（R5 护栏：日常小提示/强介入分级）。**介入游戏 payload 单列规则**：`payload.answer_index` 允许下发（与 §6 check_session 不下发 answer_index 不冲突——介入游戏非检会话、不产生掌握判定、不写 check_session）；answer_index 不落 behavior_event，正确性由前端比对后经 §9 intervention 回执 `meta.correct` 上报 |
| GET | /monitoring/status | 当前监测状态（只读，R8 锁死） | — | `{last_event_at, thresholds:{idle_ms:int, strong_ms:int}, hint_cooldown_ms:int, adjustable:false}` |

## 10. 通知（I2、N5、#86）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| GET | /notifications | 站内通知列表 | query `status:"unread"\|"read"\|"all"` | `{items:[{notification_id, channel, title, body, status, biz_ref?, created_at}], unread_count:int}` |
| POST | /notifications/{id}/read | 标记已读 | — | 204 |
| POST | /push/subscriptions | 注册 Web Push | `{endpoint:str, keys:{p256dh:str, auth:str}}` | 204；重复注册幂等 |
| DELETE | /push/subscriptions/{id} | 取消订阅（低危可逆：重新 POST 即重订，非 constitution 二.10 危险删除类，无需 confirm） | — | 204 |
| POST | /push/test | 发测试推送（自检） | — | 202 `{notification_id}`；未订阅→409 `PUSH_NOT_SUBSCRIBED` |

## 11. 数据与隐私（N5、R7、#101 补录）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| GET | /data/export | 手动导出 JSON（§6.5） | — | 200 `application/json` 全量备份包 `{schema_version, exported_at, tables:{…}}` |
| POST | /data/clear-events | 一键清除行为数据（§5.7）；**清前同步落一份本地备份快照（复用 backup 逻辑，写 `data/backups/`）** | `{confirm:true}` | `{deleted_count:int}`（behavior_event 物理删；Achievement 等保留，AC-016-2） |
| DELETE | /data/records | 删除学习档案（软删，进恢复窗口） | `{confirm:true, scope:"all"\|"behavior"\|"learning"}` | `{soft_deleted:{…counts}, restore_until:str}` |
| POST | /data/restore | 恢复窗口内撤销删除 | `{target_id:int, table:str}` | 204；超窗口→410 `RESTORE_WINDOW_EXPIRED` |

> **补录映射**：#101（新增）PRD §5.7/§6.5 删除导出 → 本文 §11；security-design 描述策略，ops-design 描述备份任务，字段契约以此为准。

---

## 12. 本机运维接口（v1 仅回环）

| 方法 | 路径 | 说明 | 请求体 | 响应体 |
|---|---|---|---|---|
| GET | /admin/ai-stats | AI 调用统计视图（ops §4/§8；仅 127.0.0.1 可达，无鉴权依赖回环部署） | query `days:int(1..30)，默认 7` | `{window_days:int, calls:int, success_rate:0..1, p95_latency_ms:int, tokens_total:int, by_purpose:[{purpose:enum, calls:int, success_rate:0..1, p95_latency_ms:int}], top_error_codes:[{code:str, count:int}]}` |
| GET | /admin/health | 聚合健康检查（ops §8 控制台打印与 hardening 核查数据源；仅 127.0.0.1） | — | `{uptime_s:int, db_ok:bool, worker:{pending:int, running:int, failed_24h:int}, errors_24h:{code:int}, backups:{latest:str, count:int}, push:{subs:int}, warnings:[str]}`；failed job≥1 或 backup 超 36h 未成功 → warnings 非空 |

## 13. 接口总览计数
- REST 端点：54 个（§1:4 §2:4 §3:7 §4:8 §5:5 §6:6 §7:3 §8:3 §9:3 §10:5 §11:4 §12:2），其中 SSE 3 个（诊断 turns、答疑 qa、检 turns）。
- 作答通道（四模式）：对话类（socratic/feynman）走 `turns`（SSE）；做题/游戏逐题走 `answers`（JSON）；`complete` 统一终局判定——transcript 同源。
- 所有写操作幂等性：POST 以业务唯一键/会话态防重（如 CHECK_ALREADY_RUNNING）；批量上报以 batch_id 去重（同 batch_id 重复上报返回 accepted=0）。
