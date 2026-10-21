# 错误码覆盖矩阵（T-903 · hardening）

> 权威：error-handling.md §2 总表 1~50（D1 扩 45~50、D7 #20/#22 语义项已重签）。
> 脚本：`backend\.venv\Scripts\python.exe -X utf8 scripts\check_error_codes.py`（2026-10-21 终检输出原样粘贴）。
> 判定：`[a]` 1~50 连续无缺号；`[b]` 名称=§2 签字版；`[c]` 50/50 码有实现点（0 死码）；`[d]` 0 表外码。
> 口径注记：#4 NETWORK_OFFLINE=前端本地码（error_codes.py 模块注释=设计自述，后端无抛出点为合法形态）；
> #24 OUT_OF_KB_SCOPE=SSE event 通道码（pts/qa.py code= 赋值下发，无 HTTP 语义）；
> #18/#19/#44 以 gen_media job 内 ErrorCode 赋值/字符串码常量下发（媒体失败码经 job last_error 提面）；
> #44 的首个字符串点位=gen_media.py:38 `_TEXT_FAILED_CODE`（gen_text 失败展示面）。

```
[a] OK 枚举 1~50 连续无缺号无重号
[b] OK 50 码名称与 §2 签字版一致
[c] OK 50/50 码均有抛出点（0 死码）
[d] OK 0 表外码（code 字面量均出自 §2）
```

| 码 | 名称 | 首个抛出点 | HTTP | 已走查联动（测试/AC 面） |
|---|---|---|---|---|
| 1 | VALIDATION_ERROR | backend/app/core/errors.py:92 | 422 | 各端点 pydantic 面（实机 days=0/scope=x 422） |
| 2 | RESOURCE_NOT_FOUND | backend/app/core/errors.py:105 | 404 | 实机 /notifications/99999/read 404 |
| 3 | INTERNAL_ERROR | backend/app/core/errors.py:109 | 500 | errors handler 兜底面 |
| 4 | NETWORK_OFFLINE | （前端本地码 frontend/src/services/api.ts ApiError.offline） | — | 实机断网 HTTP 000 + 前端 OfflineBanner；AC-001-2 |
| 5 | SETTING_KEY_LOCKED | backend/app/modules/users/service.py:76 | 400 | T-001 settings 白名单面；R8 #77 |
| 6 | DIAGNOSIS_INPUT_INSUFFICIENT | backend/app/modules/diagnostics/service.py:95 | 400 | AC-003-2 追问空话面 |
| 7 | DIAGNOSIS_NOT_READY | backend/app/modules/diagnostics/service.py:162 | 409 | T-021 并发诊断锚 |
| 8 | DIAGNOSTIC_NOT_FOUND | backend/app/modules/diagnostics/service.py:213 | 404 | T-021 未知 session |
| 9 | GOAL_NOT_FOUND | backend/app/jobs/tasks/decompose.py:157 | 404 | T-024 拆解前置 |
| 10 | DECOMPOSE_NOT_ATOMIC | backend/app/jobs/tasks/decompose.py:144 | 500 | AC-004-2 粒度不达回退 |
| 11 | DECOMPOSE_FAILED | backend/app/jobs/tasks/decompose.py:101 | 500 | T-091 故障码单（failed 通知） |
| 12 | KB_NAME_EXISTS | backend/app/modules/kbs/service.py:64 | 409 | AC-005-2 同名冲突 + 实机面 |
| 13 | KB_NOT_FOUND | backend/app/jobs/tasks/expand_doc.py:174 | 404 | T-036 恢复域 |
| 14 | UNSUPPORTED_FILE_TYPE | backend/app/modules/kbs/service.py:118 | 415 | AC-006-2 不支持格式 |
| 15 | FILE_TOO_LARGE | backend/app/modules/kbs/service.py:115 | 413 | AC-006-2 超 20MB |
| 16 | DOC_PARSE_FAILED | backend/app/jobs/tasks/parse_doc.py:53 | 422 | T-032 解析重试面 |
| 17 | EXPAND_NO_POINT | backend/app/jobs/tasks/expand_doc.py:110 | 500 | T-033 零 KP 回滚 |
| 18 | VIDEO_GENERATION_FAILED | backend/app/jobs/tasks/gen_media.py:167 | 500 | AC-007-2 视频失败面 |
| 19 | ANIMATION_GENERATION_FAILED | backend/app/jobs/tasks/gen_media.py:37 | 500 | T-043 动画失败降级 |
| 20 | LESSON_NOT_GENERATED | backend/app/modules/points/service.py:205 | 404 | D7 #20 语义（原文生成中） |
| 21 | AI_UNAVAILABLE | backend/app/ai_core/llm.py:262 | 503 | 实机 503 真响应；AC-001-2 |
| 22 | AI_TIMEOUT | backend/app/ai_core/llm.py:256 | 504 | D7 #22 语义（超时独立于不可用） |
| 23 | AI_OUTPUT_INVALID | backend/app/ai_core/llm.py:352 | 502 | constitution 二.3 重试 1 次面 |
| 24 | OUT_OF_KB_SCOPE | backend/app/modules/points/qa.py:144（SSE code= 下发） | — | AC-008-2 范围外 |
| 25 | CHECK_ALREADY_RUNNING | backend/app/modules/check/service.py:183 | 409 | T-051 单检并发锚 |
| 26 | CHECK_NOT_FOUND | backend/app/modules/check/abort.py:38 | 404 | T-059 未知会话 |
| 27 | CHECK_ABORTED | backend/app/modules/check/answers.py:63 | 409 | AC-010-2 中止面 |
| 28 | JUDGE_SIGNAL_MISSING | backend/app/modules/check/complete.py:167 | 500 | R2 #57 依据缺失不迁移 |
| 29 | INVALID_STATE_TRANSITION | backend/app/core/status_machine.py:45 | 409 | T-054 9 边白名单外 |
| 30 | LP_NOT_FOUND | backend/app/core/status_machine.py:54 | 404 | T-041 未知小点 |
| 31 | RECORD_PERIOD_INVALID | backend/app/modules/records/service.py:69 | 400 | T-061 参数值域面 |
| 32 | REVIEW_TASK_NOT_FOUND | backend/app/modules/review/complete.py:83 | 404 | T-073 未知任务 |
| 33 | REVIEW_TASK_ALREADY_DONE | backend/app/modules/review/complete.py:109 | 409 | T-073 二次完成幂等 |
| 34 | EVENT_META_FORBIDDEN | backend/app/modules/events/service.py:84 | 400 | AC-013-2 禁采集面 |
| 35 | EVENT_TYPE_INVALID | backend/app/modules/events/service.py:75 | 400 | T-081 白名单外类型 |
| 36 | EVENT_BATCH_TOO_LARGE | backend/app/modules/events/service.py:69 | 413 | T-081 批量上限 |
| 37 | PUSH_NOT_SUBSCRIBED | backend/app/modules/push/service.py:66 | 409 | AC-012-2 未授权（/push/test 显式面） |
| 38 | PUSH_DELIVERY_FAILED | backend/app/core/webpush.py:188 | 500 | T-093 重试+孪生降级面 |
| 39 | CONFIRM_REQUIRED | backend/app/modules/data/router.py:25 | 400 | 实机 clear-events 无确认 400 |
| 40 | RESTORE_WINDOW_EXPIRED | backend/app/modules/data/restore.py:46 | 410 | T-103 31 天越窗面 |
| 41 | EXPORT_FAILED | backend/app/modules/data/service.py:21 | 500 | T-101 流前探针 |
| 42 | JOB_NOT_FOUND | backend/app/modules/jobs/router.py:28 | 404 | T-032 轮询未知 job |
| 43 | BACKUP_FAILED | backend/app/modules/data/clear.py:27 | 500 | T-102 快照失败收敛 |
| 44 | TEXT_GENERATION_FAILED | backend/app/jobs/tasks/gen_media.py:38（_TEXT_FAILED_CODE 字符串码下发） | 500 | T-042 gen_text 失败面 |
| 45 | GOAL_LIMIT | backend/app/modules/goals/service.py:95 | 400 | T-024 目标上限 |
| 46 | KB_LIMIT | backend/app/modules/kbs/service.py:58 | 400 | T-031 库上限 20 |
| 47 | EXPAND_IN_PROGRESS | backend/app/modules/kbs/router.py:97 | 409 | T-033 同库并发扩充 |
| 48 | QA_CONCURRENT | backend/app/modules/points/qa.py:162 | 409 | T-046 同点串行 |
| 49 | CHECK_TURN_BUSY | backend/app/modules/check/turns.py:76 | 409 | T-052 逐回合闸 |
| 50 | CHECK_NOT_RUNNING | backend/app/modules/check/abort.py:41 | 409 | T-055 中止后拒绝作答 |
