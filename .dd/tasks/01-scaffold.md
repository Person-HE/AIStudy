# 01 · 工程骨架（scaffold）

> 出口：后端 8787 起服务、前端壳可打开、空库迁移成功、ai_core/jobs/错误/身份骨架可调用。
> 全部任务默认受 constitution 门禁约束（红线全文见 design/constitution.md，任务内不重复）。

## T-001 工程骨架与运行脚本

### 业务背景
项目从零启动，需要按 architecture §8 建立前后端目录与单机单端口运行方式。

### 业务规则
1. 目录严格按 architecture §8：`backend/app/{main,config,core,modules,ai_core,jobs}`、`backend/migrations`、`backend/tests`、`frontend/src/{pages,stores,services,components,sw}`、`data/`（gitignore）。
2. `main.py` 创建 FastAPI 实例：挂载 `/api` 路由（暂空）、托管 `frontend/dist` 静态文件（SPA fallback 到 index.html）。
3. 监听固定 `127.0.0.1:8787`（红线：禁止 0.0.0.0）。
4. `run.bat`：并行起 `uvicorn --reload`（8787）与 `vite`（5173，proxy /api→8787）；`start.bat`：先 build 前端再单端口起后端。
5. `.gitignore`：`data/`、`.env`、`__pycache__`、`node_modules`、`dist`、`*.db`。
6. `data/` 目录首次运行自动创建（含 `files/`、`backups/`、`logs/`）。

### 技术动作
1. 文件：`backend/app/main.py`、`run.bat`、`start.bat`、`frontend/vite.config.ts`（proxy 配置）、`.gitignore`。
2. main.py：`app.mount("/", StaticFiles(directory=..., html=True))` 仅在 dist 存在时挂载。

### 关联设计文档
- architecture.md §4.1、§8

### 边界
- 不写任何业务路由；不装 AI SDK。

### 验收
- [ ] `run.bat` 后 8787 返回前端壳页面，/api/* 404 走统一错误格式
- [ ] data/ 三子目录自动生成
- [ ] 监听地址为 127.0.0.1（telnet 本机外网 IP 不通）

## T-002 配置层

### 业务背景
AI 后端切换、密钥、数据目录等集中配置；业务参数必须冻结在代码常量而非 .env（R8）。

### 业务规则
1. `.env.example` 仅含：`AI_BACKEND=CLOUD`（CLOUD|LOCAL）、`AI_API_KEY`、`AI_BASE_URL`、`DATA_DIR`、`PORT=8787`、VAPID 两项（T-013 写入）。
2. `config.py` 用 pydantic-settings 加载；`DATA_DIR` 默认 `<repo>/data`。
3. **业务常量冻结表**（不可从 env 覆盖）：ops §2 全部默认值（idle_ms=180000、strong_ms=300000、hint_cooldown=600000、strong_cooldown=1800000、每日强介入≤4、提醒规则、遗忘基线序列九档 5m/30m/12h/1d/2d/4d/7d/15d/30d 封顶 30d、单批 200、PDF≤20MB）+ flows §7.1 养成常量表（exp_per_point=10、exp_per_keep=2、level_thresholds[]=[100,250,500,900,1400,2000,2800,3800,5000]、memory_per_point=2、logic_per_quiz=4、focus_per_day=5、8 枚徽章触发条件）——集中 `config/constants.py`。
4. 首次运行若 `.env` 不存在：复制 example 并生成随机 cookie 签名密钥（`COOKIE_SECRET`）写入。

### 技术动作
1. 文件：`backend/app/config.py`、`backend/app/config/constants.py`、`.env.example`。
2. 常量表以不可变结构（frozendict/Enum）暴露。

### 关联设计文档
- ops-design.md §1、§2；constitution 一.9

### 边界
- 不实现任何读取设置的 API。

### 验收
- [ ] 删 .env 可自动重建且服务能起
- [ ] 修改 .env 中业务类 key 无效（不存在该入口）；AI_BACKEND=LOCAL 生效于 T-007 开关
- [ ] 常量表单测：序列长度/数值与 ops §2 完全一致

## T-003 全量数据库迁移

### 业务背景
23 张表（17 实体+6 支撑）一次建齐，带索引与约束，后续任务只加数据不加表。

### 业务规则
1. 迁移框架：版本化 SQL 文件 `migrations/0001_init.sql` + `core/migrate.py`（按文件名序执行、记录 `schema_migrations`）。
2. 23 表字段严格按 domain-model §2；通用列：`user_id INTEGER NOT NULL`、`created_at TEXT NOT NULL`（ISO8601 UTC）、业务表 `deleted_at TEXT NULL`（behavior_event/job_task/ai_call_log/push_subscription 按设计不带或按设计带——以 domain-model §2 逐表为准）。
3. 必建约束（逐条落）：learning_point.est_minutes CHECK(3..10)；learning_point.status CHECK(6 态)；check_session.result CHECK(mastered/not_mastered)；check_session.judge_signals 可空但 complete 时由 service 保证非空；knowledge_base 部分唯一 `UNIQUE(user_id,name) WHERE deleted_at IS NULL`；plan 唯一 (user_id,path_id,week_start)；learning_record 唯一 (user_id,period_type,period_value) WHERE deleted_at IS NULL；achievement UNIQUE(user_id) WHERE deleted_at IS NULL；user_setting UNIQUE(user_id,key)；behavior_event.event_type CHECK(8 类：click/dwell/scroll/page_view/focus_loss/focus_gain/idle_tick/intervention——domain-model §2 表 CHECK 为唯一权威)。
4. 索引按 domain-model §5 全部建齐。
5. SQLite 开启 WAL、`PRAGMA foreign_keys=ON`。

### 技术动作
1. 文件：`migrations/0001_init.sql`（23 表+索引）、`backend/app/core/migrate.py`、启动时自动跑迁移。

### 关联设计文档
- domain-model.md §0、§2、§5

### 边界
- 不建视图/触发器；不做种子数据。

### 验收
- [ ] 空目录首次启动建 23 表，二次启动幂等
- [ ] 脚本断言：表清单=设计 23 表；CHECK 约束逐条可触发报错
- [ ] 部分唯一索引验证：同名软删后可再建同名库

## T-004 data 层（租户注入 + 事务）

### 业务背景
所有读写强制 user_id 隔离（R6），写操作统一事务边界（constitution 二.2）。

### 业务规则
1. `core/db.py`：aiosqlite 连接池（单连接即可，单用户）；`execute(sql, params, user_id=LOCAL)` 默认拼 `AND user_id=?`——提供 `q()`（查询列表/单行）与 `scalar()`。
2. `LOCAL_USER_ID` 模块级变量，T-005 建号后赋值；data 层调用不得接收外部 user_id 参数（防越权接口形态）。
3. `tx()` 异步上下文管理器：BEGIN IMMEDIATE/COMMIT/ROLLBACK；所有多写任务必须用它包裹（各域任务会引用）。
4. `update_lp_status(lp_id, to_status)`：白名单迁移表（domain-model §4 的 **9 条边**+自环 decayed 保持——第 2 轮 B5 修正：含检中→待检 abort 边，AC-010-2），非法抛 INVALID_STATE_TRANSITION。
5. 裸 SQL 禁令辅助：不提供绕过 user_id 的执行入口（测试可用 `admin_*` 仅测试库引用）。

### 技术动作
1. 文件：`backend/app/core/db.py`、`core/status_machine.py`。
2. 单测：迁移白名单正反例。

### 关联设计文档
- domain-model.md §4、§5；constitution 一.1、一.2、一.15

### 边界
- 不实现任何业务 service。

### 验收
- [ ] 迁移表单测 9 边（含检中→待检 abort 边）+非法边全覆盖
- [ ] tx() 异常回滚验证（故意抛错后计数不变）
- [ ] q() 生成 SQL 均含 user_id 条件（断言日志）

## T-005 本地身份（GET /me）

### 业务背景
v1 无登录：首访自动建唯一用户 + 签名 cookie（D4 定值方案）。

### 业务规则
1. 首次启动：user 表无行 → 插入 id=1（LOCAL_USER_ID）、nickname='学习者'、device_fp=secrets.token_hex(16)、level=1、tenant_id NULL。
2. 中间件：无 cookie → 下发 `sid=HMAC(user_id|exp, COOKIE_SECRET)` HttpOnly+SameSite=Lax；带 cookie 校验签名取 user_id（v1 恒=1，签名错→重建）。
3. `GET /api/v1/me` → `{user_id, nickname, level, created_at}`；`PATCH /me` 校验 nickname 1..20。
4. 设置接口按契约 §1：`GET /settings` 返回 `{items:[{key, value}]}` 全量；`PUT /settings/{key}` 仅白名单 key∈{nickname, push_enabled}（value '1'/'0' 或昵称串）；其他 key→ SETTING_KEY_LOCKED #5。
5. 密钥 0600 权限（启动时 chmod，Windows 跳过）。

### 技术动作
1. 文件：`modules/users/{router,service,schema}.py`、`core/auth_middleware.py`。

### 关联设计文档
- security-design.md §2；interaction-spec §1；error #5

### 边界
- 无注册/登录端点；不实现通知业务。

### 验收
- [ ] 首访拿到 Set-Cookie，后续请求解析成功
- [ ] PATCH nickname 30 字→422 VALIDATION_ERROR
- [ ] PUT /settings/{非白名单key} → 400 SETTING_KEY_LOCKED；push_enabled/nickname 正常读写（GET /settings 返回 items 数组）

## T-006 错误框架与错误码注册

### 业务背景
50 个场景错误码集中注册，统一响应格式，先日志后用户消息。

### 业务规则
1. `core/errors.py`：`AppError(code, http_status, message, details=None)`；全局 handler 输出 `{"code","message","details"}`。
2. `core/error_codes.py`：50 码枚举（error-handling §2 序号 1~50 同名），每码绑定默认 HTTP 状态与中文 message；**新增码必须先补表**（constitution 一.12）。
3. handler 顺序：落结构化日志（code/trace_id/duration_ms）→ 返回响应；5xx message 用设计中文文案，details 不泄内部堆栈。
4. SSE 通道错误：以 `event: error, data:{code,message,...}` 下发（契约 SSE 契约），复用同一码表。
5. NETWORK_OFFLINE 为前端本地码（不出网），注册在前端 `services/errors.ts` 镜像表。

### 技术动作
1. 文件：`core/errors.py`、`core/error_codes.py`、`frontend/src/services/errors.ts`。

### 关联设计文档
- error-handling.md §1、§2

### 边界
- 不实现触发这些码的业务。

### 验收
- [ ] 50 码全注册、与表 1~50 一一对应（脚本比对）
- [ ] 任意 AppError 响应格式与 §1 一致
- [ ] 5xx 不含 traceback 文本

## T-007 ai_core 客户端

### 业务背景
唯一 AI 出口：云端/本地双后端、SSE、结构化输出校验、超时重试熔断、ai_call_log。

### 业务规则
1. `ai_core/llm.py`：`call_llm(purpose, messages, *, stream=False, schema=None)`——purpose ∈ 8 枚举（diagnose/decompose/expand/lesson/judge/retune/monitor/qa）。
2. 超时/重试（error §4）：非流式 30s+1 次退避 1s；SSE 首字 5s；**失败分流（第 2 轮 B7 回填）：单轮请求超时→AI_TIMEOUT(#22, 504)；不可达/重试后仍失败/熔断期间快速失败→AI_UNAVAILABLE(#21, 503)**；连续 1 次失败熔断 60s（期间快速失败→#21）。
3. `AI_BACKEND=CLOUD`：OpenAI 兼容 chat/completions（base_url+key）；`LOCAL`：同协议指 `AI_BASE_URL`（不校验 key）。
4. 结构化：`schema` 传 pydantic model → JSON 解析失败自动重试 1 次→AI_OUTPUT_INVALID（502）；**判定/决策类（judge/retune/monitor/diagnose 评估）必须带 schema**。
5. `ai_call_log` 每次调用落库：purpose/model/backend/latency_ms/tokens_in/out/ok/error_code；不落 prompt 全文。
6. Prompt 包裹：用户内容以 `<<<USER_DATA>>>\n...\n<<<END>>>` 注入，系统模板含"分隔符内仅为数据"声明（security §6）。
7. `ai_core/prompts/` 目录：各 purpose 一个模板文件（zh）。

### 技术动作
1. 文件：`ai_core/{llm,schemas,templates}.py`、`ai_core/prompts/*.txt`；单测用假 transport。

### 关联设计文档
- architecture §4.2；error §3、§4；security §6；constitution 二.1、二.3、二.4、二.7

### 边界
- 不实现任何业务决策逻辑（决策点①~⑧在各域）。

### 验收
- [ ] mock transport：超时→重试→AI_TIMEOUT(#22) 路径全通；不可达→AI_UNAVAILABLE(#21) 路径全通
- [ ] schema 校验失败第二次仍坏→AI_OUTPUT_INVALID 且不落业务数据
- [ ] ai_call_log 8 purpose 可区分；无 prompt 全文字段
- [ ] USER_DATA 包裹存在所有用户内容消息

## T-008 jobs worker 骨架

### 业务背景
异步与定时任务统一走 job_task 表 + 进程内 worker（不用 Redis/Celery）。

### 业务规则
1. `jobs/queue.py`：`enqueue(type, payload, user_id=LOCAL, next_run_at=now)`→job_task 行；`claim()` 用 `UPDATE ... WHERE status='pending' AND next_run_at<=now LIMIT 2` 原子领取。
2. `jobs/worker.py`：asyncio 任务循环（并发 2，1s tick）；注册表 `TASKS: dict[str, Callable]`；失败退避 runs=1→+1min、2→+5min、3→+15min、>3→status=failed+last_error。
3. 任务类型枚举（ops §3）：parse_doc/expand_doc/gen_video/gen_animation/gen_text/decompose/review_dispatch/notice_dispatch/backup/purge_soft_deleted/export_*——本任务只注册枚举+空壳，实现分散各域（export_* 为用户触发同步流式口径，不进队列，枚举登记仅为 ops §3 表完整与 #41 可追踪）。
4. main.py 启动时 spawn worker、优雅停机（SIGTERM 等待 running 任务 ≤30s）。
5. **`GET /jobs/{job_id}` 路由**（契约 §5，本任务为唯一实现方——第 2 轮 B1 修正：T-032/042 仅为轮询消费方）：读 `job_task` 行，按契约 §5 响应体返回 `{job_id, type, status, progress:0..1, error_code?}`；不存在→404 `JOB_NOT_FOUND`(#42)；progress 由 worker 上报字段直读（pending=0，running 取 payload.progress，done=1，failed=1）。

### 技术动作
1. 文件：`jobs/{queue,worker,types}.py`、`modules/jobs/router.py`（GET /jobs/{job_id} 路由注册）；单测：领取原子性、退避曲线、#42 抛出点。

### 关联设计文档
- architecture §4.3；ops §3；interaction-spec §5（GET /jobs/{job_id}）；error-handling #42

### 边界
- 不实现具体任务体。

### 验收
- [ ] enqueue→worker 执行假任务→done
- [ ] 3 次失败进 failed 且 last_error 保留
- [ ] 两 worker 不重复领取同一 job（并发单测）
- [ ] GET /jobs/{job_id} 返回契约五字段；不存在 id→404 #42（抛出点）

## T-009 日志组件

### 业务背景
结构化 JSON 日志，滚动 14 天，不含敏感正文。

### 业务规则
1. `core/logging.py`：每天一个 `logs/app-YYYYMMDD.log`；行=JSON（time/level/code/trace_id/duration_ms/msg）。
2. 启动清理 14 天前文件。
3. 脱敏：msg/details 禁含 `AI_API_KEY`、cookie 值、USER_DATA 区内容（过滤函数统一调用）。
4. FastAPI 中间件记录每请求 duration_ms 与响应 code（错误码或 200）。

### 技术动作
1. 文件：`core/logging.py`；中间件在 main.py 挂载。

### 关联设计文档
- ops §8；constitution 二.5

### 边界
- 不做监控查询（T-106）。

### 验收
- [ ] 产生请求后日志文件出现 JSON 行含 duration_ms
- [ ] 注入假密钥的 msg 被脱敏为 ***
- [ ] 超 14 天的假文件被清理

## T-010 前端骨架（壳页+store+拦截器+SSE）

### 业务背景
10 路由壳、Pinia、api 客户端、SSE 客户端就绪，供各域填页面。

### 业务规则
1. 路由表 10 条（frontend §2）先渲染占位组件（「建设中」），导航含 8 主入口+通知铃铛位。
2. `services/api.ts`：fetch 封装、同源 cookie、统一解析 `{code,message}` → 抛 ApiError（对接 errors.ts 镜像）；4xx→组件级、5xx→toast（组件注册全局 toast 队列，本任务做极简版）。
3. `services/sse.ts`：`open(path,{params})` 封装 EventSource 替代品（POST SSE 用 fetch+ReadableStream 解析 token/done/error 三事件，Last-Event-ID 重连支持）。
4. stores：`session.ts`（me/离线态）、`notice.ts`（unread_count 占位）先建。
5. 全局样式 tokens：配色（#FF7A45/#13C2C2/#FAAD14）、知识区白底类 `.k-card`（无动效）。

### 技术动作
1. 文件：`frontend/src/{router.ts,App.vue,main.ts}`、`stores/{session,notice}.ts`、`services/{api,sse,errors}.ts`、`styles/tokens.css`、`pages/**` 占位。

### 关联设计文档
- frontend-design §1、§2、§7

### 边界
- 不接业务接口。

### 验收
- [ ] 10 路由全部可达；404 壳内跳转
- [ ] api 拦截器对 400 错误码抛 ApiError 且 message 中文
- [ ] sse 客户端单测：解析 token/done/error 帧

## T-011 tracker 与 watchdog 壳

### 业务背景
行为采集与失焦检测的骨架先挂上，域阶段填事件语义（全量在 T-084/085）。

### 业务规则
1. `services/tracker.ts`：内存队列+5s/20 条 flush 到 POST /events/batch；**meta 白名单函数**（仅 security §3.1 键放行，禁键含 value/text/keystroke/clipboard/password/content 大小写不敏感）——本任务先完成白名单函数与队列，上报接口 404 时静默丢弃并保留队列（接口 T-081 就绪后生效）。
2. `services/watchdog.ts`：idle 计时（有交互重置）、visibilitychange 钩子——本任务只暴露事件回调，不接介入（T-085）。
3. 两服务在 App 启动挂载。

### 技术动作
1. 文件：`frontend/src/services/{tracker,watchdog}.ts` + 单测（白名单）。

### 关联设计文档
- frontend §6；security §3；constitution 一.4

### 边界
- 不注册键盘内容监听（红线）。

### 验收
- [ ] 白名单单测：禁键 meta 生成 EVENT_META_FORBIDDEN 本地预检
- [ ] 5s 自动 flush；接口失败不丢内存队列
- [ ] 代码扫描：无 keydown/value 采集

## T-012 全局反馈组件

### 业务背景
ErrorBanner/OfflineBanner/EmptyState/全局 toast 就绪。

### 业务规则
1. OfflineBanner：`navigator.onLine`+online/offline 事件；离线文案固定（AC-001-2）：「当前离线，AI 功能不可用，本地已学内容仍可查看」。
2. ErrorBanner：session store `aiDegraded` 置位时显示（AI_UNAVAILABLE 触发，各域设置）。
3. EmptyState：插画位（CSS 占位）+标题+CTA slot。
4. toast 队列：右上、3s、同码去重。

### 技术动作
1. 文件：`components/common/{ErrorBanner,OfflineBanner,EmptyState,ToastHost}.vue`。

### 关联设计文档
- frontend §4

### 边界
- 不接业务。

### 验收
- [ ] 切断网络 OfflineBanner 出现，恢复消失
- [ ] 手动置 aiDegraded 出现 ErrorBanner
- [ ] toast 去重生效

## T-013 SW + VAPID 骨架

### 业务背景
Web Push 基建：VAPID 密钥、sw.js、订阅表可用。

### 业务规则
1. 首次运行生成 VAPID 密钥对（py-vapid 或手写 ECDSA）写入 .env；缺失则生成。
2. `frontend/public/sw.js`：push 事件→notification（title/body 从 payload）；notificationclick→focus 打开对应 biz_ref 路由；版本化 CACHE_VERSION 常量。
3. 前端 `services/push.ts`：`subscribe()` 请求权限→`pushManager.subscribe`→POST /push/subscriptions（端点 T-093 实现前 404 静默）；`push_enabled=0` 时不注册。
4. push_subscription 表由 T-003 已建，本任务只保证 sw 注册链路：App 启动 `navigator.serviceWorker.register('/sw.js')`。

### 技术动作
1. 文件：`sw.js`、`services/push.ts`、`core/vapid.py`（生成/读取）。

### 关联设计文档
- ops §7；契约 §10（订阅端点 T-093）

### 边界
- 不实现发送（T-093）。

### 验收
- [ ] .env 出现两项 VAPID；重启不重新生成
- [ ] localhost 下 sw 注册成功（浏览器 Application 面板可见）
- [ ] push_enabled=0 时 subscribe 直接返回不弹权限

## T-014 骨架自检

### 业务背景
scaffold 出口门禁：红线+冒烟。

### 业务规则
1. 冒烟脚本 `backend/tests/test_smoke.py`：起 app（TestClient）→ 迁移→/me 建号→me 返回→错误格式正确→job enqueue/claim 一轮。
2. 红线扫描脚本 `scripts/check_constitution.py`：grep 禁令（0.0.0.0、key=value 硬编码 key、console.log 含 token）。
3. README 最小化：如何 run.bat、数据在哪、如何切换 LOCAL 模型。

### 技术动作
1. 文件：`backend/tests/test_smoke.py`、`scripts/check_constitution.py`、`README.md`。

### 关联设计文档
- constitution；ops §9

### 边界
- 不写业务。

### 验收
- [ ] 冒烟绿；红线扫描 0 命中
- [ ] README 三步可跑通
