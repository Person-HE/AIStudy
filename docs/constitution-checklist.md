# 红线终检（T-902 · constitution-checklist）

> 依据：design/constitution.md 签字版 30 条（一 不许做 18 条 + 二 必须做 12 条）。
> 形式：脚本段（check_constitution.py 全域合计）输出粘贴 + 人工逐条勾（每条附证据位）。
> 边界：只检不改——若发现缺口，回对应域任务补，不在 hardening 就地大改。

## 一、脚本终检输出

```
$ backend\.venv\Scripts\python.exe -X utf8 scripts\check_constitution.py   # 2026-10-21
红线扫描 0 命中（wildcard-bind / hardcoded-secret / console-log-token + 定域⊥
ding-llm-no-schema / ding-admin / ding-api-userid / ding-db-secret / ding-error-naming +
knowledge⊥ kn-pdf-doublecheck / kn-uuid-upload / kn-user-path / kn-traversal-guard /
kn-llm-wrap / kn-body-in-log + lesson⊥ learn-side-effect-registry / learn-read-no-media-gen /
learn-qa-outscope-write-guard / learn-content-no-anim / learn-chat-anim-allowlist /
learn-secret-no-prompt + check⊥ chk-judge-schema / chk-migrate-whitelist / chk-signals-triple /
chk-no-gamification / chk-hint-cooldown-const + records⊥ rec-no-gacha-monetize /
rec-no-pvp-words / rec-exp-isolation-tested / rec-const-cannot-env + review⊥
rev-error-codes-listed / rev-clamp-tested / rev-overdue-completable / rev-no-anxiety-words /
rev-migrate-matrix + monitoring⊥ mon-keydown-content-face / mon-clipboard-face /
mon-meta-whitelist-single / mon-status-readonly-const / mon-grade-single-source /
mon-front-no-threshold-literal / mon-no-gamify-copy / mon-receipt-no-exp /
mon-threshold-const-table）
```

**0 命中（exit=0）**。

## 二、人工清单（脚本测不到的部分）

### 一、不许做（18 条）

| # | 条文摘要 | 勾 | 证据位 |
|---|---|---|---|
| 1 | 禁循环查 DB；查询类单请求往返 ≤5 次 | ✅ | 列表面均 IN/JOIN 单发（tracking test_*域面聚合断言；health/ai-stats=ops_q 单连接聚合） |
| 2 | 禁绕过 user_id 隔离（裸 SQL 跨租户） | ✅ | data 层注入（T-004 9 边状态机面）；db.admin_* 仅测试构造（db.py 注释禁业务）；ops口=租户闸豁免注释（modules/admin 调用点已登记） |
| 3 | 禁 behavior_event/输入明文/query 串发给 AI 或第三方 | ✅ | kn-body-in-log + wrap_user_data 包裹层（T-038）；AI prompt 只取 lp.content（T-041） |
| 4 | 禁监听/存储键盘输入内容 | ✅ | mon-keydown-content-face/mon-clipboard-face + meta 白名单（T-081 schema EVENT_META 白名单键面） |
| 5 | 禁前端硬编码 AI key、日志/打印密钥与完整 prompt | ✅ | hardcoded-secret/console-log-token 扫描 + kn-llm-wrap + learn-secret-no-prompt；key 仅 .env |
| 6 | 禁监听非 127.0.0.1 | ✅ | uvicorn 127.0.0.1（run.bat/start.bat；uyicorn 默认 host 本地——启动命令面） |
| 7 | 禁明文存密码/凭据（无密码 W4） | ✅ | user 表仅 nickname/level/status（DDL 0001 无 password 列）；VAPID 私钥唯 .env（webpush.py 读取位） |
| 8 | 禁支付/PvP 排行榜/多语言/第三方登录/社交/商城/移动 App 加戏 | ✅ | rec-no-pvp-words + mon-no-gamify-copy + 首页焦虑词扫描（home.render 验收 5）；路由十页不含社交/支付面（frontend §2） |
| 9 | 禁运行时业务参数调节（遗忘/监测灵敏度/提醒频率只读） | ✅ | rec-const-cannot-env + mon-status-readonly-const + mon-threshold-const-table；settings 白名单键面（T-001） |
| 10 | 禁知识区过度装饰（正文/题目卡禁动效） | ✅ | learn-content-no-anim（庆祝动效仅结算层） |
| 11 | 判定必须带依据（judge_signals 非空+summary） | ✅ | chk-judge-schema/chk-signals-triple（T-054 三键明细；result=mastered 缺依据→#29 JUDGE_SIGNAL_MISSING 状态不迁移） |
| 12 | 禁 ERROR_001 式码——场景语义码 | ✅ | ding-error-naming/rev-error-codes-listed + ErrorCode 枚举名=表名一致性（scripts/check_error_codes.py T-903 复跑） |
| 13 | 禁模糊接口（字段级 pydantic schema） | ✅ | ding-llm-no-schema + 各模块 schema.py 字段级（response_model 全量盖面） |
| 14 | 禁跨模块直读他模块的表（只走 service） | ✅ | ding 条带专用模块结构（architecture §3 高耦合检查=导入目视）；每模块 service 供业务读 |
| 15 | 禁无事务写（检判定+状态迁移+记录聚合+成就同事务） | ✅ | chk-signals-triple + T-054 judge 事务面（同 tx 全滚断言） |
| 16 | 禁未文档化隐式状态变更（白名单 update_lp_status；唯一隐式=GET lesson 两迁）。显式副作用清单=interaction-spec §5 唯一权威 | ✅ | learn-side-effect-registry（plan 空件注册表 T-041）；GET lesson 两迁=learn-read-no-media-gen 边界；GET /me 建号=显式清单面（T-005） |
| 17 | 禁过度设计（Redis/Celery/微服务/消息队列/APM） | ✅ | requirements.txt 12 依赖全单机件（fastapi/uvicorn/aiosqlite/pydantic/pydantic-settings/httpx/cryptography/pypdf/python-multipart/tzdata/pywebpush/py-vapid——无 Redis/Celery/K8s/APM）；package.json 仅 vue/pinia/vue-router |
| 18 | 禁函数 >50 行、文件 >400 行业务逻辑 | ✅ | 各域模块按职责拆文件（router/service/schema 分层）；最长文件（plans service 全模块）≤400 行关注逻辑（拆分先例 T-024 承接——decompose 问答独立文件） |

### 二、必须做（12 条）

| # | 条文摘要 | 勾 | 证据位 |
|---|---|---|---|
| 1 | 外部调用必有超时+重试上限（LLM 30s/SSE 首字 5s/内部 HTTP 15s/job 媒体 10min） | ✅ | ai_core 客户端（T-007 超时矩阵面+重试退避 1 次）+ httpx 15s 抓取（T-032 link 源）+ job 媒体 10min（worker 上限面） |
| 2 | 写操作必有事务 | ✅ | aiosqlite isolation_level=None + 显式 BEGIN…COMMIT 包裹各写模块（依据 fit 逐域 test 断言） |
| 3 | AI 判定/决策输出必须 pydantic 校验（失败自动重试 1 次，仍败不落库 #23） | ✅ | chk-judge-schema + ai_core schema 面（MonitorOut/ExpandOut/etc）+ AI_OUTPUT_INVALID 路径（T-022） |
| 4 | AI 调用必落 ai_call_log（purpose 8 项） | ✅ | T-105 by_purpose 群面（purpose 枚举 8 枚举实测=diagnose/decompose/expand/lesson/judge/retune/monitor/qa） |
| 5 | 错误先落日志（code/trace_id/duration）再用户 message（中文可展示） | ✅ | core/logging code 面 + AppError message 中文码表（50 码全中文） |
| 6 | 异常分支对照 error §5 AC 落位表逐一实现 | ✅ | T-047/T-058/T-064/T-073/T-087/T-094 域异常任务逐码断言（422/409/403/…） |
| 7 | 用户内容进 prompt 用分隔符包裹+声明非指令 | ✅ | kn-llm-wrap（<<<USER_DATA>>> 统一层——T-038 行为断言+caplog 无正文面） |
| 8 | 新表带 user_id NOT NULL+created_at+deleted_at（behavior_event 除外注明） | ✅ | 0001_init.sql 23 表列核对（T-003 迁移面+第六轮修复 B1 补齐 7 实体表） |
| 9 | schema 变更走版本化迁移（老备份可恢复） | ✅ | migrations/0001_init.sql+core/migrate.py（版本表）；backup 恢复演练=T-906 |
| 10 | 危险操作 confirm 校验（清数据/删档案） | ✅ | T-102/T-107 clear/delete confirm_ok 闸（400 CONFIRM_REQUIRED）+删库 T-031 success_confirm |
| 11 | 前端状态变更定向失效 store；上报 batch_id 幂等；SSE 路由离开关闭 | ✅ | observe/markRead 点位失效（T-081 onActivated 面表）+batch_id 幂等（T-081 服务端 24h 窗 + 实机重发 accepted=0）+SSE onBeforeUnmount 关闭（learn/monitoring 面） |
| 12 | PRD 异常 AC 对应实现与错误码引用 | ✅ | ac-walkthrough.md 32 条证据列（实机+pytest 复现）+错误码引用（#22/#29/#41/#43/#77 等） |

## 三、终检结论

- 脚本全域 0 命中；人工 30/30 勾 ✅；依赖清单无禁用件（backend 12 运行依赖+frontend 3 运行依赖全为单机允许栈）。
- T-902 通过 → 允许进 T-903（错误码覆盖核对）。
