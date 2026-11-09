# AC → 测试用例映射表（S1 · doc-dd-testing）

> 来源：`.dd/requirements/acceptance-criteria.md`（32 条 = 16 故事 ×2）。
> 校验（writing.md 第三步）：32/32 每条都在表内；无 AC 外加戏映射。
> 证据核验注记：docs/ac-walkthrough.md 引用的测试文件名与磁盘实存文件存在偏差（详见 bug-log DBG-T-01），本表以磁盘真实文件为准。

| AC | 场景 | 后端测试（pytest） | 前端测试（vitest） | 状态 |
|---|---|---|---|---|
| AC-001-1 | 首访即用/自动固定 user_id | tests/test_smoke.py（/me user_id=1）、test_t005_users.py（首访建号+幂等+Set-Cookie） | —— | ✅ |
| AC-001-2 | 离线→AI 不可用提示逐字 | test_t021_diagnostics.py（#21 503 经路）、test_t007_ai_core.py（不可达→#21 分流） | components/common/feedback.test.ts（OfflineBanner 逐字）、services/api.test.ts（离线短路不出网）、pages/diagnose.render.test.ts（发起 disabled）、__tests__/lesson.spec.ts（NETWORK_OFFLINE 透传） | ✅ |
| AC-002-1 | 学→检→记录→复习主循环 | test_smoke.py（全链 1 条：诊断→拆解→today→学→检→判→记录→复习） | services/learn.test.ts、services/check.test.ts、services/records.test.ts、services/review.test.ts（各段状态机） | ✅ |
| AC-002-2 | 中断恢复（last_lp_id+备份） | ——（服务端无此语义；本地存储面归前端） | pages/home.render.test.ts:111（AC-002-2 两分支）、stores/session.ts（LS 键唯一断言）、test_t104_backup.py（自动备份面） | ✅ |
| AC-003-1 | 诊断产出基线 | tests/test_diagnostics.py:117（金路三字段）、test_t021_diagnostics.py（201 first_question+会话落库）、test_t022_diagnostic_persist.py | services/diagnosis.test.ts（201→chatting→test_ready→done） | ✅ |
| AC-003-2 | 信息不足→追问不产空路线 | test_diagnostics.py:146（追问≥1 断言）、test_t021_diagnostics.py:142（goals/paths=0）、空白 400 #6 | services/diagnosis.test.ts:82（kind=question 停留 chatting） | ✅ |
| AC-004-1 | 五级细拆+est 3~10 | test_decompose.py:129/142（树全落库+est 硬界）、test_t023_decompose.py、test_goals.py（201 KB/job） | services/plans.test.ts（pending→ready 轮询） | ✅ |
| AC-004-2 | 拆更细→refine 更新计划 | test_goals.py:226（refine→202→重拆 ready，旧树保留）、test_t024_goals.py（refine 锁 #29 面+真 worker E2E） | pages/plan.render.test.ts（failed→重试→骨架） | ✅ |
| AC-005-1 | 多库不串 | test_t034_points.py:113/130（串库=0）、test_knowledge.py:112（跨库 doc=0） | services/kbs.test.ts（列表/详情域） | ✅ |
| AC-005-2 | 同名库 409 #12 | test_t031_kbs.py（同名 409+软删复建）、test_knowledge.py:110 | services/kbs.test.ts（409 码表文案表单级） | ✅ |
| AC-006-1 | 上传→解析→扩写 ≥1 KP | test_knowledge.py:122/182（三源→parse→expand→≥1 KP 全链）、test_t032_kbs_docs.py（PDF/note/link）、test_t033_expand.py | pages/knowledge.render.test.ts、components/knowledge/knowledge-components.test.ts | ✅ |
| AC-006-2 | 不支持格式 415 #14 | test_t032_kbs_docs.py（415/413 双检）、test_knowledge.py:200/212 | services/kbs.test.ts:129（front 本地预检 ext+size 不发请求） | ✅ |
| AC-007-1 | 原文+动画+视频可播放 | test_t042_media.py（三型 job+Range 206）、test_t041_lesson.py（五段聚合）、test_lesson.py:169（AC-007-1 可用面） | pages/learn.render.test.ts（四模式渲染）、components/minigame | ✅ |
| AC-007-2 | 视频失败不连坐可重试 | test_lesson.py:100（#44 failed 语义链）、test_t043_retry.py:67（正文不连坐）+:100 附近（重试无双行） | services/learn.test.ts（text 重试 POST media）、chat-placeholder.test.ts:125（AC-007-2 码表文案）、components/common/AsyncPlaceholder（failed 重试） | ✅ |
| AC-008-1 | 答疑入会话 | test_qa.py:137（token→done）、test_t044_qa.py（SSE+截断+ai_conversation 行） | components/common/SSEChat.vue+chat-placeholder.test.ts | ✅ |
| AC-008-2 | 越界→建议+零落库 | test_qa.py:58（#24 suggestions+无落库）、test_t044_qa.py（OUT_OF_KB_SCOPE 顶层帧） | SSEChat InlineError 建议列表（sse 流层 error 透传） | ✅ |
| AC-009-1 | 自动选模式+判定更新 | test_check.py:136（AC-009-1 mastered）、test_t051_check.py（模式三段）、test_t052_turns.py、test_t054_complete.py、test_judge.py | services/check.test.ts、__tests__/check.spec.ts:60（续入） | ✅ |
| AC-009-2 | 未掌握→未学回流不入复习 | test_check.py:164（回流负断言）、test_t054_complete.py:168 | __tests__/check.spec.ts:111（not_mastered 出参） | ✅ |
| AC-010-1 | 游戏作答计入判定 | test_t053_answers.py（quiz/match 即判+events 通道）、test_t055_abort.py 周边面、test_judge.py | components/minigame/minigame.test.ts（QuizFruit/MatchPair） | ✅ |
| AC-010-2 | 中断不判定可重进 | test_t055_abort.py:91（abort→待检）、test_check.py:204/216（#25 互斥+abort 恢复） | services/check.test.ts（abort/close 面） | ✅ |
| AC-011-1 | 属性/等级/徽章增长 | test_achievement.py（29 例：阈值/徽章矩阵/端点形状）、test_records.py（bump→exp 面） | pages/achieve.render.test.ts、components/achievement（LevelRing） | ✅ |
| AC-011-2 | 清行为数据→成就保留 | test_t102_clear.py:130（成就在位）、test_t107_records_delete.py:170 | storefront/records.spec.ts:69（徽章墙无进度数字）、components/achievement/BadgeWall | ✅ |
| AC-012-1 | Push 授权+到点提醒 | test_t093_push.py（订阅→发送真链）、test_t091_notifications.py、test_t092_notice_dispatch.py（督学窗）、test_notifications.py:112（AC-012-1 站内旅程） | services/push.test.ts（订阅链 4 用例）、sw.test.ts（notificationclick） | ✅ |
| AC-012-2 | 未授权→仅站内不报错 | test_push.py:56/89（0 发送+站内照落）、test_t093_push.py:285（静默降级 dispatch 面） | services/push.test.ts（denied/404 静默） | ✅ |
| AC-013-1 | 超阈值→弹窗微游戏 | test_t082_focus.py（20 例：阈值/档位树/冷却/payload）、test_t087_monitoring_redline.py:99（采集落库） | services/watchdog.focus.test.ts（11 例）、components/monitoring/monitoring-components.test.ts（RecallPanel 闭环） | ✅ |
| AC-013-2 | 输入明文不落库 | test_t081_events_batch.py（30 例：8 类白名单/禁键值拒）、test_t087_monitoring_redline.py（零禁键值全表扫）、test_constitution_monitoring.py | services/tracker.test.ts（七禁键本地拒收+不入队） | ✅ |
| AC-014-1 | 遗忘曲线+AI 微调 ReviewsTask | test_t071_review_schedule.py（15 例：首评派发/幂等）、test_t072_review_dispatch.py（到期→需复习）、test_t074_review_query.py（due/upcoming） | services/review.test.ts、pages/review.render.test.ts（大计数/逾期红标） | ✅ |
| AC-014-2 | 未保持→回退一档更密集 | test_review.py:109（逾期仍可完成×2）、test_t073_review_complete.py（clamp/kept/decayed） | pages/review.render.test.ts:130/147（kept/decayed 横幅）、services/review.test.ts:150 | ✅ |
| AC-015-1 | 四周期聚合+range | test_records.py:113（AC-015-1 累计可见）、:163（45 天 zero-fill 序列）、test_records.py:214（越界 422 面） | pages/records.render.test.ts、services/records.test.ts（periodValue 四口径） | ✅ |
| AC-015-2 | 空周期→全 0 零假数据 | test_records.py:99（空态 200 非 404）、test_records.py:190（空 range 形状） | __tests__/records.spec.ts:31（空数据映射）、pages/records.render.test.ts:121（空期 EmptyState） | ✅ |
| AC-016-1 | 备份+导出 JSON | test_t101_export.py（24 表流式+隐私剥离）、test_t104_backup.py（9 例：滚动/并发/payload） | ——（导出为直链下载） | ✅ |
| AC-016-2 | 清行为→档案保留 | test_t102_clear.py（快照+清+保留对照）、test_t107_records_delete.py（三档语义面） | __tests__/records.spec.ts（#31/#1 面） | ✅ |
