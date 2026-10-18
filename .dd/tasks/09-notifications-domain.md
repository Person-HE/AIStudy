# 09 · 通知域（站内 · 派发 · Web Push）

> 出口：站内通知+铃铛+到点提醒+Web Push 全链路；交付顺序第 8 位（⑧）。

## T-091 站内通知 API

### 业务背景
通知的写入与读取，供各域钩子调用；字段=domain §2 notification（channel/status/biz_ref）。

### 业务规则
1. 写入服务 `notify(channel, title, body, biz_ref?)`（core 服务，被钩子/job 调用）：**channel ∈ {inapp, webpush}**（domain §2 CHECK——非 type 枚举，B4）；status 默认 unread；biz_ref=JSON `{type, id}`（如 {type:"review", id}）；同 biz_ref+type 未读去重（先查后写，24h 窗口）。
2. `GET /notifications?status=unread|read|all`（契约 §10，**query=status 非 page/unread_only——B17**）：响应 `{items:[{notification_id, channel, title, body, status, biz_ref?, created_at}], unread_count:int}`，倒序。
3. `POST /notifications/{id}/read`：204 幂等（已读再调 204）；通知不存在→404 `RESOURCE_NOT_FOUND`(#2，表内无 NOTIFICATION_NOT_FOUND——B13)；**无 read-all 端点（契约外——B19），批量已读=前端循环调 read**。
4. 钩子接线：`on_review_due`（T-072）→ notify；decompose done/failed（T-023）→ notify；媒体完成（T-042）→ notify。
5. 频率规则 T-092；Push 发送 T-093。

### 技术动作
1. 文件：`modules/notifications/{router,service}.py`、`core/notify.py`。

### 关联设计文档
- interaction-spec §10；domain-model §2 notification；error-handling #2

### 边界
- 频率规则 T-092；Push 发送 T-093。

### 验收
- [ ] 三钩子各触发一条通知（集成）
- [ ] 同 biz_ref 24h 重复 notify 不加行
- [ ] read 幂等 204；unread_count 准确；不存在 id→404 #2
- [ ] 无 read-all 路由（路由表断言）

## T-092 提醒派发 job（notice_dispatch）

### 业务背景
按 ops §2 D3 冻结频率派发站内/Push。

### 业务规则
1. schedule：自续 job，**每分钟 tick**（ops §3 notice_dispatch——非 10min，B 修正）。
2. 规则（ops §2 D3 冻结，**每日站内+Push 合计 ≤4 条**）：
   a. 到期复习：**即时 1 条**（由 on_review_due 钩子触发，T-072，不等 tick 窗口）；
   b. 每日督学：**仅当「当日学习分钟=0」时**，**10:00 与 20:00 各 1 条**（Q20 锁死——无 09:00/18:00 streak 挽回档，B 修正：非 ops §2 原文的窗口均为自造）；
   c. 当日计数（notification 表当日行数）≥4 → 本日停止。
3. 开关：`user_setting push_enabled=0` → **不推 Push（静默跳过，无错误码——PUSH_DISABLED 已删，B20）**；站内 channel=inapp 行仍落库。
4. 每日首跑记 last_run=今日（幂等防重复窗口）。

### 技术动作
1. 文件：`jobs/tasks/notice_dispatch.py`、常量入 constants。
2. 单测：窗口幂等、上限 4、开关关断（站内照落+push 0 条）。

### 关联设计文档
- ops-design §3 notice_dispatch；§2 D3（Q20 锁死）

### 边界
- —。

### 验收
- [ ] 同窗口重跑不双发；第 5 条被限
- [ ] 当日分钟>0 时 10:00/20:00 不发督学
- [ ] push_enabled=0 时零 push（站内照落）

## T-093 Web Push 全链路

### 业务背景
订阅→服务端加密→浏览器收到通知。

### 业务规则
1. `POST /push/subscriptions`（契约 §10）：body `{endpoint:str, keys:{p256dh, auth}}`；204，upsert by endpoint 幂等；**`DELETE /push/subscriptions/{id}` 取消订阅**（契约 §10——低危可逆，无需 confirm，204；B1 确认任务漏建）。
2. `POST /push/test`（契约 §10）：202 `{notification_id}`；未订阅→409 `PUSH_NOT_SUBSCRIBED`(#37)——**非 GET、非 PUSH_DISABLED（B17/B20）**。
3. 发送：pywebpush（VAPID 读 .env，T-013）；payload `{title, body, url}`（url=biz_ref 路由，sw click 打开）。
4. 失败处理（ops §7）：410 Gone/404 → 置 `push_subscription.disabled_at=now()`（**软禁用，非物理删行**——domain §2 列职责）；其他错误重试 1 次→status=failed + `PUSH_DELIVERY_FAILED`(#38)→**降级站内**（channel=inapp 行保证可达）。
5. 触发源：notice_dispatch 的 push 步（T-092 调 `push_send(notification)`）；push_enabled=0 静默跳过（无码）。

### 技术动作
1. 文件：`modules/push/{router,service}.py`、`core/webpush.py`（+依赖 pywebpush）。

### 关联设计文档
- interaction-spec §10；ops-design §7；error-handling #37/#38；domain-model §2 push_subscription

### 边界
- SW 已在 T-013。

### 验收
- [ ] test 端点端到端（mock transport）触发 sw push 事件；未订阅 409 #37
- [ ] 410 响应后 disabled_at 被置、后续发送跳过该订阅
- [ ] 投递失败重试 1 次→#38 且站内降级行存在
- [ ] DELETE /push/subscriptions/{id}→204 后不再推送

## T-094 通知异常分支与单测

### 业务背景
AC-012 异常面。

### 业务规则
1. AC-012-1：到点提醒可见（站内+push 链路）；AC-012-2：关闭开关后不再推送（站内仍可看）；**未授权/未订阅=静默降级站内，不报错**（error §5 AC-012-2 行——仅 /push/test 显式调用时 409 #37）。
2. 错误码（列全）：PUSH_NOT_SUBSCRIBED #37（仅 /push/test）/ PUSH_DELIVERY_FAILED #38 / RESOURCE_NOT_FOUND #2（read 不存在 id）/ VALIDATION_ERROR #1（订阅缺 keys）——**PUSH_DISABLED 已删（B20）**。
3. 频率上限断言：D3 计数跨窗口正确（T-092 集成补测）。
4. 订阅坏结构（缺 keys）→422 #1。

### 技术动作
1. 文件：`backend/tests/test_notifications.py`、`test_push.py`。

### 关联设计文档
- acceptance-criteria AC-012；interaction-spec §10；error-handling #2/#1/#37/#38

### 边界
- —。

### 验收
- [ ] 每码断言；坏结构 422；开关关断后 push 0 条、站内照落

## T-095 通知前端（铃铛 + 通知页）

### 业务背景
铃铛角标、下拉列表、通知中心页。

### 业务规则
1. 顶栏铃铛：unread_count>0 显示数字角标（≤99 显示 99+）；点击下拉最近 10 条（notification store `fetchRecent`，轮询 60s+刚操作即时刷新）。
2. 列表项：title/body/time/biz_ref 点击 → 跳对应路由（biz_ref.type=review→/review、media→**/learn/{lp_id}**、decompose→**/plan**——路由与 frontend §2 一致，第 2 轮 B4 修正 /plans→/plan）并标记已读（POST read）。
3. **下拉内 tab 过滤**（status=unread|read|all，非独立路由——对齐 T-111「铃铛非独立路由」；第 2 轮 B4 修正：删 /notifications 全页，frontend §2 无此路由）；**无「全部已读」按钮**（契约无端点——B19，改为逐条已读）。
4. 空态 EmptyState「暂无通知」。
5. push 开关：铃铛下拉内设置入口（push_enabled toggle，settings API T-001）→ 关时提示「站内通知仍会保留」——**非独立设置页**（frontend §2 无 /settings，第 2 轮 B4 修正）。

### 技术动作
1. 文件：`components/notification/{BellButton,NoticeItem}.vue`、`stores/notice.ts`（填充）——**无 pages/Notifications.vue**（非路由页）。

### 关联设计文档
- frontend-design §2/通知铃铛；interaction-spec §10

### 边界
- —。

### 验收
- [ ] 角标计数与已读联动正确
- [ ] biz_ref 跳转路由正确（各类型样例，decompose→/plan）
- [ ] 空态与下拉内 status tab 过滤可用；无 read-all 按钮；无独立 /notifications 路由
