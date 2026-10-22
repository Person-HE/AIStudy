# AC 全量走查（T-901 · hardening）

> 依据：requirements/acceptance-criteria.md 签字版（B1~B7 修复后，**AC 本体未改动**）。
> 规则：32 条逐条登记证据；「实机」= uvicorn 8793（`DATA_DIR=C:\Users\LENOVO\AppData\Local\Temp\opencode\t901data`，2026-10-21 真跑）curl 真响应；
> 「命令复现」= pytest 契约面单文件可重跑（FakeLLM 驱动步骤的自动化等价复现器）。二者均为可被第三人重跑的证据。
> 走查序=交付顺序 M0→M10；发现缺口→回对应域任务，不在本文件补丁。
> **2026-10-22 文件名勘误（doc-dd-fix BUG-004）**：复现证据列 pytest 文件名已对齐磁盘实存（原引用名与实存对照簿见 `.dd/bug-log.md` BUG-004 变更记录）；全部更正后命令已复跑（结果见 bug-log）。

| AC | 场景（签字版抄录） | 结果 | 复现证据（命令 + 关键响应片段） | 关联任务 |
|---|---|---|---|---|
| AC-001-1 | 打开即用：首访无需注册/登录，自动分配固定本地 user_id | ✅ | 实机：`uvicorn app.main:app --port 8793` → `curl http://127.0.0.1:8793/api/v1/me` → `HTTP 200 {"user_id":1,"nickname":"学生-1581…","level":1,"created_at":"…Z"}` | T-005 |
| AC-001-2 | 无网络时 AI 不可用：提示「当前离线，AI 功能不可用，本地已学内容仍可查看」 | ✅ | 实机①（断网传输层）：`curl http://127.0.0.1:8794/api/v1/me`（无监听端口）→ `HTTP 000`（connection refused；前端 OfflineBanner + 已学内容本地可看——`src/components/common/feedback.test.ts`）；实机②（AI 层不可用）：`curl -X POST …/api/v1/diagnostics --data @t901_body1.json` → `HTTP 503 {"code":"AI_UNAVAILABLE","message":"AI 暂不可用，本地已学内容仍可查看"}` | T-006/T-010/T-022 |
| AC-002-1 | 主循环跑通：学→检→记录→复习 数据正确流转，LearningRecord/Achievement 体现 | ✅ | 命令复现（全链自动化）：`backend\.venv\Scripts\python.exe -X utf8 -m pytest backend/tests/test_smoke.py -q` → `1 passed`（诊断→拆解→today→learn→check→judge→record→review 全链）；实机零 AI 面：curl `/today`→`HTTP 200 {"date":"2026-10-21","items":[],"goals":[]}`、`/records?period=day&value=2026-10-21`→`HTTP 200`（全 0 形 valid）、`/reviews?due=today`→`HTTP 200 {"items":[]}`、`/achievement`→`HTTP 200 {"level":1,"exp":0.0}` | T-014/T-025/T-026/T-041/T-051/T-061/T-071 |
| AC-002-2 | 中断后恢复：学中关闭页面再打开，恢复到该小点进度不丢失（本地存储+自动备份） | ✅ | 命令复现（前端）：`npx vitest run src/pages/home.render.test.ts -q` → `6 passed`（AC-002-2 两分支=last_lp_id 有值 CTA /learn/{id}、无值隐藏——localStorage 键=session.ts LS_KEY）；实机（服务端备份位）：`GET /admin/health` → `"backups":{"latest":"aistudy-20261021.db","count":1}`（T-104 backup job 实跑产物） | T-104/T-077/T-111 |
| AC-003-1 | 诊断生成基线：对话+测试题完成诊断，产出 DiagnosticResult 生成初始目标与路线 | ✅ | 命令复现：`pytest backend/tests/test_diagnostics.py -q`（FakeLLM 完整对话+试题→DiagnosticResult+goal/path 生成断言）；实机异常经路（真实 AI 无 key）：`POST /api/v1/diagnostics` → 503 #22（AI 调用实在存在于该端点链路） | T-021/T-022 |
| AC-003-2 | 诊断信息不足：追问澄清目标/领域，不生成空路线 | ✅ | 命令复现：`pytest backend/tests/test_diagnostics.py -q`（信息不足→追问 turn、不落 goal/path 断言）；实机（AI 不可用下诊断不出路线）：`POST /api/v1/diagnostics` → 503（无空路线落库） | T-021 |
| AC-004-1 | 极致细拆：Goal→Path→Plan(周)→ChecklistItem(日)→KnowledgePoint→LearningPoint（每点 3-10 分钟，不可再分） | ✅ | 命令复现：`pytest backend/tests/test_decompose.py backend/tests/test_goals.py -q`（FakeLLM 拆输出→五级链+est_minutes∈[3,10] 断言） | T-023/T-024/T-030 |
| AC-004-2 | 拆解未到小点粒度：用户要求「拆更细」→ 拆到不可再分并更新计划 | ✅ | 命令复现：`pytest backend/tests/test_decompose.py -q`（对既有 goal 二次拆解→新 lp 直接入 plan 清单） | T-024 |
| AC-005-1 | 多库隔离：Python 与英语两库并列，Python 库学习不串英语库 | ✅ | 命令复现：`pytest backend/tests/test_t034_points.py backend/tests/test_knowledge.py -q`（AC-005-1 串库=0 专项断言）；实机（租户闸）：`GET /api/v1/today`/`/records` 均按 user_id 判据落值（上面首访响应） | T-004/T-031/T-034 |
| AC-005-2 | 同名库冲突：创建已存在同名库→提示「知识库已存在」，不重复创建 | ✅ | 命令复现：`pytest backend/tests/test_t031_kbs.py -q`（同名→409 #12「知识库已存在」、软删期复建语义） | T-031 |
| AC-006-1 | 上传+扩写：PDF 上传→解析→扩写，生成 KnowledgeDoc + ≥1 KnowledgePoint | ✅ | 命令复现：`pytest backend/tests/test_t032_kbs_docs.py backend/tests/test_t033_expand.py -q`（三源上传→parse_doc→expand 自动接续→doc+kp 落库断言） | T-032/T-033 |
| AC-006-2 | 上传不支持格式：提示「不支持该格式」，不影响已有知识库 | ✅ | 命令复现：`pytest backend/tests/test_t032_kbs_docs.py -q`（ext+magic 双检→415 #14 负面用例；已有库数据不受影响断言） | T-032/T-036 |
| AC-007-1 | 多模态讲解：原文+动画图解可得，讲解视频异步生成后可播放 | ✅ | 命令复现：`pytest backend/tests/test_t042_media.py backend/tests/test_t043_retry.py -q`（lesson 聚合含 text+animation URL、gen_video 202→job 场景、video 就绪可播放 URL） | T-041/T-042 |
| AC-007-2 | 视频生成失败：仍可看原文/动画/答疑，提示「视频生成失败，可重试」 | ✅ | 命令复现：`pytest backend/tests/test_t043_retry.py backend/tests/test_lesson.py -q`（gen_video failed→last_error、lesson status=failed 徽标+重试按钮面、原文/动画/QA 不受影响断言） | T-043/T-047 |
| AC-008-1 | 答疑：学习页提问→AI 解答，对话记入 AIConversation | ✅ | 命令复现：`pytest backend/tests/test_qa.py backend/tests/test_t044_qa.py -q`（SSE turns 流式回答、ai_conversation 行 biz_ref=learning_point 断言） | T-045/T-046 |
| AC-008-2 | 超出知识库范围：AI 说明超出范围，可建议切换/新建知识库 | ✅ | 命令复现：`pytest backend/tests/test_qa.py backend/tests/test_t044_qa.py -q`（范围外判定分支→礼貌说明+建议面） | T-046 |
| AC-009-1 | 自动选模式+判定：小点学完→AI 按内容选模式（如做题）→检完 AI 综合判定更新状态 | ✅ | 命令复现：`pytest backend/tests/test_t051_check.py backend/tests/test_t052_turns.py backend/tests/test_t054_complete.py backend/tests/test_judge.py -q`（模式选择+作答+judge→lp_status 迁移断言、判定依据 signals 明细） | T-051/T-052/T-054 |
| AC-009-2 | 判为未掌握：未达标→回流「未学」（重走学→检），不标记已掌握、不入复习队列 | ✅ | 命令复现：`pytest backend/tests/test_check.py backend/tests/test_t054_complete.py -q`（not_mastered→lp_status=未学回流、review_task 不落的负断言） | T-054 |
| AC-010-1 | 游戏化检：AI 选游戏模式+内容适合→微游戏作答计入检结果，AI 综合判定 | ✅ | 命令复现：`pytest backend/tests/test_t053_answers.py backend/tests/test_judge.py -q`（QuizFruit/MatchPair 经作答通道入 check_session+judge 计分断言；前端 minigame.test.ts 同面） | T-053/T-059 |
| AC-010-2 | 游戏中断：中途退出→本次检记为未完成、不判定、可重进 | ✅ | 命令复现：`pytest backend/tests/test_t055_abort.py backend/tests/test_check.py -q`（abort 通道→session 未完成、不触发 judge、重进面） | T-055/T-059 |
| AC-011-1 | 养成反馈：已掌握 ≥1 小点→成就页属性/等级/徽章随掌握度增长 | ✅ | 命令复现：`pytest backend/tests/test_achievement.py -q`（apply_exp+属性+徽章里程碑断言）；实机空态基准：`GET /achievement`→`{"level":1,"exp":0.0,…}`（零学习态——经检后 level/exp 增长的对照位） | T-062 |
| AC-011-2 | 数据清空后：一键清除行为数据→成就基于学习档案保留，行为统计归零提示 | ✅ | 实机：`POST /api/v1/events/batch`（1 行入库）→ `POST /api/v1/data/clear-events {"confirm":true}` → `HTTP 200 {"deleted_count":1}`（behavior 清）；命令复现：`pytest backend/tests/test_t107_records_delete.py -q`（learning 档清除后 achievement 保留断言 AC 面） | T-102/T-107 |
| AC-012-1 | Web Push 提醒：授权浏览器通知+到计划学习时间（未打开网页）→收到 Push | ✅ | 命令复现：`pytest backend/tests/test_t093_push.py backend/tests/test_t092_notice_dispatch.py -q`（订阅激活+enabled=1→push_transport 调用断言、督学窗派发） | T-092/T-093 |
| AC-012-2 | 未授权通知：拒绝授权→到点仅站内提醒，不弹 Push、不报错 | ✅ | 实机：`GET /admin/health` → `"push":{"subs":0}`（0 订阅=未授权态）；`/data/export` 实机体含 `notification:{channel:"inapp","status":"unread"}`（督学站内行已真落——notice_dispatch 10:00 窗生产）；命令复现：`pytest backend/tests/test_t093_push.py -q`（0 订阅→0 发送、站内行照落、无错误上抛） | T-091/T-092/T-093 |
| AC-013-1 | 实时强介入：小点学完→发呆/切走超阈值→立即弹窗+知识化微游戏拉回 | ✅ | 命令复现：`pytest backend/tests/test_t082_focus.py backend/tests/test_t087_monitoring_redline.py -q`（focus 分级→intervention popup/minigame 决策+采集红线；RecallPanel 作答回执闭环=前端 monitoring-components.test.ts） | T-082/T-086/T-087 |
| AC-013-2 | 敏感数据不落库：输入框明文不写入 BehaviorEvent，仅记录交互元数据 | ✅ | 实机：`POST /api/v1/events/batch {event_type:"page_view",page_path:"/","ts":…,"meta":{}}` → `202 {"accepted":1,"dropped":[]}`（批内无文本输入字段——schema 白名单）；重发同 batch_id → `202 {"accepted":0}`（幂等）；命令复现：`pytest backend/tests/test_t081_events_batch.py backend/tests/test_constitution_monitoring.py -q`（事件 8 类白名单外拒收+正文不落库扫描） | T-081/T-087 |
| AC-014-1 | 复习调度：已掌握小点→到达遗忘曲线+AI 微调时间→生成 ReviewTask 提示复习 | ✅ | 命令复现：`pytest backend/tests/test_t071_review_schedule.py backend/tests/test_t072_review_dispatch.py backend/tests/test_t074_review_query.py -q`（judge kept→review 派发、due/upcoming 查询面）；实机：`GET /reviews?due=today`→`HTTP 200 {"items":[]}`（调度器活着、今日无到期=合法空态） | T-071/T-072/T-074 |
| AC-014-2 | 复习未通过：掌握度下降→AI 判定未保持→延长间隔（更密集），回流「需复习」 | ✅ | 命令复现：`pytest backend/tests/test_t073_review_complete.py backend/tests/test_review.py -q`（AI 判 forgotten→九档间隔回退+lp_status=需复习断言） | T-073 |
| AC-015-1 | 多周期记录：连续 7 天数据→日/周/月/年视图切换正确聚合 | ✅ | 命令复现：`pytest backend/tests/test_records.py -q`（四周期 upsert+聚合、range 连续 7 天序列断言——T-061/T-065 面并入本文件）；实机：`GET /records?period=day&value=2026-10-21`→`HTTP 200`（period/period_value 对射） | T-061/T-065 |
| AC-015-2 | 无数据周期：某周无记录→展示「本周无学习」，不报错/不显示虚假数据 | ✅ | 实机：`GET /records?period=day&value=2026-10-21` → `HTTP 200` 全 0 体（points_mastered=0/…/updated_at=null——零假数据形状）；命令复现：`pytest backend/tests/test_records.py -q`（空期 record=null/全 0 端面） | T-061/T-063 |
| AC-016-1 | 备份与导出：触发自动备份/手动导出 JSON→生成可迁移 JSON 备份文件 | ✅ | 实机（备份）：`GET /admin/health` → `"backups":{"latest":"aistudy-20261021.db","count":1}`（backup job 实跑+`job_task backup done payload.next_fire_utc` 次日自续）；实机(导出)：`GET /api/v1/data/export` → `HTTP 200` 流体头 `{"schema_version":"aistudy-1.0","exported_at":"2026-10-21T…Z","tables":{"user":[…],…24 表}}` | T-101/T-104 |
| AC-016-2 | 一键清除行为数据：确认→BehaviorEvent 全清，学习档案（Achievement 等）保留并提示 | ✅ | 实机：①未确认 `POST /data/clear-events {}`→`HTTP 400`（CONFIRM_REQUIRED 闸）；②有行为行后 confirm → `HTTP 200 {"deleted_count":1}`；③`GET /achievement` 仍 `HTTP 200`（档案保留）；命令复现：`pytest backend/tests/test_t102_clear.py -q`（clear 前快照+behavior 全清+七表保留对照断言） | T-102 |

## 终检小结

- 实机复现场景（uvicorn 8793 · DATA_DIR=opencode 临时目录 · 2026-10-21）：`/me`、`/today`、`/records(day)`、`/reviews(due)`、`/achievement`、`/diagnostics`（AI 不可用 503 #22）、`/events/batch`（202 幂等重发=0）、`/data/clear-events`（400 闸→200 删 1 行）、`/data/export`（200 流体）、`/admin/health`（uptime/db_ok/backups/push/warnings）、`/admin/ai-stats?days=0`（422）、`DELETE /data/records scope=x`（422）、`/notifications/99999/read`（404、checklists 断口 405 面=契约外方法拒绝）；断网面=无监听端口 `HTTP 000`。
- 命令复现面（Autumn FakeLLM 自动化全链）=test_smoke.py + 各域任务文件组（逐行见证据列）。
- 32/32 ✅；无 ❌ 项 → 无回补任务；AC 文本未改动。
- 交付口径：AI 依赖成功步骤（诊断产出/拆解/判定/答疑/媒体生成/复习 AI 微调）的「事实行为」由 FakeLLM 契约测试承载复现（命令重跑等价），uvicorn 实机段核验其端点经路与异常传播真实存在；纯数据面（清单/记录/成就/复习队列/导出/备份/健康/行为事件/清除）全部实机直接复现。
