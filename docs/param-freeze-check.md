# 参数锁死核查（T-905 · R8/D1/D3）

> 权威：ops-design §2 冻结表 + constitution 一.9（监测灵敏度只读）+一.17（禁过度设计）。
> 脚本：`backend\.venv\Scripts\python.exe -X utf8 scripts\check_param_freeze.py`（2026-10-21 输出原样粘贴）。
> 判定面六项（任务规则 2 扫描逐面落实）：

```
1) env 读取唯一面(config/__init__.py)：OK
2) frontend import.meta.env：OK 0 命中
3) settings 字段×业务键相交：OK 0 相交
4) env/.env.example 白名单外键：OK 0 违例
5) PUT 白名单（['nickname', 'push_enabled']）×业务键：OK 0 相交
6) /monitoring/status 端点方法：OK唯 GET

constants 业务键总数=52
清单: FORGET_BASELINE_SECONDS, FORGET_CAP_SECONDS, FORGET_BASELINE_LABELS, AI_ADJUST_MIN,
AI_ADJUST_MAX, REVIEW_DISPATCH_INTERVAL_MIN, NOTICE_DISPATCH_INTERVAL_MIN, BACKUP_MAX_KEEP,
SOFT_DELETE_WINDOW_DAYS, BACKUP_FIRE_HOUR, BACKUP_JITTER_MAX_S, BACKUP_HEALTH_MAX_H,
HEALTH_PRINT_INTERVAL_S, IDLE_MS, STRONG_MS, SWITCH_TAB_IMMEDIATE, HINT_COOLDOWN_MS,
STRONG_COOLDOWN_MS, STRONG_MAX_PER_DAY, HINT_TEXTS, STRONG_DEGRADE_REASON,
NOTIFY_REVIEW_DUE_IMMEDIATE, NOTIFY_SUPERVISE_TIMES, NOTIFY_SUPERVISE_WHEN_ZERO_MINUTES,
NOTIFY_DAILY_TOTAL_MAX, EVENT_BATCH_MAX, EVENT_TS_WINDOW_S, EVENT_META_VALUE_MAX,
EVENT_DEDUP_WINDOW_S, FRONT_FLUSH_INTERVAL_MS, FRONT_FLUSH_SIZE, PDF_MAX_BYTES,
DOC_CONTENT_MAX_CHARS, GOAL_ACTIVE_QUOTA, KB_ACTIVE_QUOTA, UPLOAD_ALLOWED_KINDS,
MEDIA_DEGRADE_NOTICE, QA_SUGGEST_KB_LIMIT, QA_QUESTION_MAX, QA_PROMPT_CTX_MAX,
QA_CONTENT_MAX, QA_TAIL_KEEP, CHECK_TURN_MAX, EXP_PER_POINT, EXP_PER_KEEP,
LEVEL_THRESHOLDS, MAX_LEVEL, MEMORY_PER_POINT, LOGIC_PER_QUIZ, FOCUS_PER_DAY,
ATTRIBUTE_MAX, BADGE_RULES
```

## 矩阵（52 业务键 × 四列口径全 ✅）

| 列 | 口径 | 结果 |
|---|---|---|
| env 无读取点 | `os.environ / os.getenv` 全仓**唯一**读取面=config/__init__.py（pydantic-settings 白名单 8 字段：ai_backend/ai_api_key/ai_base_url/ai_model/data_dir/port/vapid_*/cookie_secret——运行/部署层配置，非业务参数）；其余 0 命中 | ✅ |
| settings 无 key | Settings 模型字段与 52 业务键**零相交**（业务参数全在 constants.py Final 声明——编译期定值） | ✅ |
| 无 PUT 端点 | settings PUT 白名单（T-001 SETTING_WHITELIST={nickname,push_enabled}）与业务键零相交；PUT 白名单外的 key → #5 SETTING_KEY_LOCKED（T-001 契约闸） | ✅ |
| 前端无设置 UI | 业务键零进 frontend/src 的 env 读取面（import.meta.env **0 命中**——前端阈值面=**接口下发**（GET /monitoring/status 只读下发 IDLE_MS/STRONG_MS 等运行态，mon-front-no-threshold-literal 扫描器已证前端无字面篡改通路）；监测阈值调节无 UI（T-083 只读状态位——客户端无写回点） | ✅ |

## 口径注记

- 扫描规则 2（`grep os.environ|import.meta.env`）：backend 命中仅 config/__init__.py（settings 8 字段白名单=任务允许清单内）；frontend **0 命中**。白名单外 env 键（.env.example 面）0 违例。
- 前端引用 IDLE_MS/STRONG_MS/HINT_COOLDOWN_MS/PDF_MAX_BYTES 等键**名**=服务的运行值消费面（status 只读下发或本地预检上限=设计契约面——T-001/T-082/T-083），**非 env/调节通路**——不属于违例（const mon-front-no-threshold-literal=前端无阈值字面量自造——本地文件仅 fallback 默认与**只读状态位**）。此判定由 constitution-checklist（T-902）人工项 9 承接：监测灵敏度只读。
- `/monitoring/status` 端点方法=唯 GET（monitoring 模块另含 POST /monitoring/focus=ocus 上报位=契约 §9 设计端点，与只读状态区分）。
- 违例数：0 → 全冻结结论=T-905 通过。
