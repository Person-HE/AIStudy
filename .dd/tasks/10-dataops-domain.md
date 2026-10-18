# 10 · 数据与运维域（导出 · 清除 · 软删 · 备份 · 监控）

> 出口：数据自主权三件套+自动备份+本地监控可用；交付顺序第 9 位（⑨ 横切，随 hardening 收口）。

## T-101 数据导出

### 业务背景
用户一键导出全部数据（契约 §11），PRD 数据自主权承诺。

### 业务规则
1. `GET /data/export`：响应 200 `application/json`，附件名 `aistudy-export-{date}.json`；**顶层结构=契约 §11 `{schema_version, exported_at, tables:{…}}`**——**无 device_fp（B19 契约外字段，删除）**；失败→500 `EXPORT_FAILED`(#41)。
2. 内容：tables 键含全量业务表每表全行（含软删行）。
3. lesson 媒体导出为解析文本与引用路径清单，不内嵌二进制（ops §6 口径：file_path 列出+文件名）。
4. 隐私处理：ai_call_log 不含 prompt 全文（T-007 已约束）；不导出密钥/cookie（表外数据禁入）。
5. 大小守卫：>50MB → 流式分块输出（generator，不用内存拼接）。

### 技术动作
1. 文件：`modules/data/{router,service}.py`、`core/exporter.py`。

### 关联设计文档
- interaction-spec §11；ops-design §6；error-handling #41

### 边界
- 清除 T-102；备份 T-104。

### 验收
- [ ] 导出 JSON 可 parse，含 schema_version/exported_at/tables 三键且行数=DB 计数
- [ ] 无 api_key/cookie/device_fp 字符串（grep 断言）
- [ ] 50MB+ 场景流式（generator 实现断言峰值内存不整包驻留）

## T-102 一键清除行为数据

### 业务背景
清除行为类数据但保学习成果（契约 §11 clear-events），前置备份快照。

### 业务规则
1. `POST /data/clear-events`：body `{confirm:true}`（**契约体——非 {confirm:"CLEAR"} 字符串，B17**），非 true→400 `CONFIRM_REQUIRED`(#39，CLEAR_CONFIRM_REQUIRED 复用 B13)。
2. 执行序（单事务）：
   a. **清前快照**：先跑 T-104 备份函数生成快照 `data/backups/preclear-{ts}.db`（同步落盘成功才继续——失败→500 `BACKUP_FAILED`(#43) 不清除）。
   b. 物理 DELETE **仅 behavior_event**（security §5 唯一权威：clear-events=behavior_event 物理删，Achievement 等保留——AC-016-2；**ai_conversation/intervention_log 不在清除清单**：B27② 定死=行为清除仅 behavior_event 一表，转写与介入留痕属学习过程档案不动）。
   c. 响应 `{deleted_count:int}`（契约 §11 体——非 {behavior_event:n} 嵌套，B17）。
3. 语义：物理删不可恢复（快照文件用户可自取）。
4. 错误：CONFIRM_REQUIRED #39 / BACKUP_FAILED #43。

### 技术动作
1. 文件：`modules/data/clear.py`；调用 T-104 的 `create_backup(tag="preclear")`。

### 关联设计文档
- interaction-spec §11；security-design §5；error-handling #39/#43；constitution 数据边界

### 边界
- 学习档案删除 T-107；软删恢复 T-103。

### 验收
- [ ] 缺 confirm→400 #39；正确→快照存在+behavior_event 0 行+成就/记录/check_session 行数不变
- [ ] 快照失败（目录只读 mock）→不删任何行
- [ ] 删除范围断言：恰 behavior_event 一表（比对测试）

## T-103 软删恢复与过期清理

### 业务背景
30 天恢复窗口（D2）+软删数据 30 天后物理清理。

### 业务规则
1. `POST /data/restore`（契约 §11）：body `{target_id:int, table:str}`（**非 {target, id}——B17 契约体**）：将该行及其级联软删行（T-037 cascade 逆操作）deleted_at→NULL；204；**超窗口→410 `RESTORE_WINDOW_EXPIRED`(#40)**；同名唯一索引冲突（恢复的 KB 与现用同名）→422 `VALIDATION_ERROR`(#1，RESTORE_NAME_CONFLICT 复用 B13)；无 `GET /data/deleted` 端点（B19 契约外——可恢复列表=前端展示软删对象经既有查询接口过滤 deleted_at，不设新端点）。
2. purge job（`purge_soft_deleted`，ops §3：自续每日 1 次+启动时跑一次）：`deleted_at < now-30d` 的软删行**物理删除**，按 FK 顺序（lp→kp→doc→kb→path→plan→checklist→goal→lesson_media→…依 domain FK 表）；破坏 FK 的父行未删时子行保留至下轮（容错不报错）。
3. 窗口常量 SOFT_DELETE_WINDOW_DAYS=30（constants，R8 冻结）。
4. 彻底删对用户可见语义：purge 前不提示（恢复窗口已过）。

### 技术动作
1. 文件：`modules/data/restore.py`、`jobs/tasks/purge_soft_deleted.py`、`core/cascade.py`（扩展 reverse）。
2. 单测：恢复幂等、同名冲突 422、超窗 410、30 天边界（时钟注入）、FK 顺序。

### 关联设计文档
- interaction-spec §11；security-design §5；ops-design §3；error-handling #1/#40；D2 决策

### 边界
- —。

### 验收
- [ ] 29 天软删恢复成功、31 天被 purge 且恢复 410 #40
- [ ] 同名恢复 422 #1；二次恢复 no-op 204
- [ ] purge 不触碰未过窗行；无 GET /data/deleted 路由

## T-104 自动备份

### 业务背景
每日 SQLite 快照 7 份滚动（ops §6）。

### 业务规则
1. `create_backup(tag="daily")`：用 sqlite backup API（在线安全拷贝）到 `data/backups/aistudy-{YYYYMMDD}{-tag}.db`；同日重复 tag 幂等覆盖（同名不叠加）。
2. 滚动保留：`aistudy-*` 按 mtime 留最近 7 份，超出删除（preclear-* 快照单独留 7 份）。
3. schedule：backup job 自续每日 03:00±5min（常量窗口，错过后首个可跑时机补跑一次）。
4. 失败：退避重试 3 次→failed+日志 error（ops §4 告警在 T-106 计数）。
5. 大小守衡：备份不含 data/files 二进制（文件已按 uuid 存储，文档原件用户可重传；**导出含路径**——备份=DB-only 口径，写入 ops 运行手册 README 补充说明）。

### 技术动作
1. 文件：`jobs/tasks/backup.py`、`core/backup.py`（可被 T-102 复用）。
2. 单测：滚动 7、幂等、preclear 隔离计数。

### 关联设计文档
- ops §3/§6；constitution 二.6

### 边界
- —。

### 验收
- [ ] 造 9 份旧备份 → 余 7
- [ ] preclear 快照不被 daily 滚动误删（两池独立）
- [ ] 在线备份期间写入不损坏（并发单测）

## T-105 AI 运维统计端点

### 业务背景
admin/ai-stats 本地可观测（契约 §12，仅 127.0.0.1 回环）。

### 业务规则
1. `GET /admin/ai-stats`（契约 §12）：query `days:int(1..30)` 默认 7；响应 `{window_days:int, calls:int, success_rate:0..1, p95_latency_ms:int, tokens_total:int, by_purpose:[{purpose, calls, success_rate, p95_latency_ms}], top_error_codes:[{code, count}]}`——**响应结构=契约（B17：非自造 {purpose,calls,ok,err,p50_ms,tokens_out} 五元组）**。
2. 数据源=ai_call_log SQL 聚合；无鉴权增强（v1 本机回环），响应不含 prompt/key/model key 类字段。
3. 契约路径唯一（无第二统计口）。

### 技术动作
1. 文件：`modules/admin/{router,service}.py`。

### 关联设计文档
- interaction-spec §12；ops-design §4

### 边界
- —。

### 验收
- [ ] mock 10 调用含 2 失败 → 聚合值与契约键逐项对
- [ ] 响应键白名单断言（无敏感字段）；days=31→422 #1

## T-106 本地监控三件套

### 业务背景
错误码计数、job 队列健康、备份状态——全本地，无外部服务。

### 业务规则
1. `GET /admin/health`（契约 §12）：`{uptime_s:int, db_ok:bool, worker:{pending:int, running:int, failed_24h:int}, errors_24h:{code:int}, backups:{latest:str, count:int}, push:{subs:int}, warnings:[str]}`——**含 warnings 字段（D4/D6 回改契约后任务直接消费）**；聚合读，无缓存库。
2. warnings 规则：failed job≥1 或 backup 超 36h 未成功 → warnings 非空（契约 §12 注）。
3. 控制台打印（D6 已回改 ops §8）：start.bat 控制台**每 10 分钟打印一行定值摘要**：`[health] uptime_s=… db_ok=… pending=… running=… failed_24h=… warnings=[…]`——health 端点为数据源（T-009 日志通道）。
4. 错误码计数来源：日志 JSON 聚合（滚动扫当日 log 文件，行数上限保护只扫最近 20k 行）。
5. 无外部上报（红线：纯本地）。

### 技术动作
1. 文件：`modules/admin/health.py`、worker 内 10min 摘要任务（并入 notice_dispatch tick 或独立轻任务）。

### 关联设计文档
- interaction-spec §12；ops-design §4/§8；architecture §4.1

### 边界
- —。

### 验收
- [ ] 制造 1 次 500+1 failed job → health warnings 出现
- [ ] 备份停摆 mock（改 mtime）→ backup warning
- [ ] 控制台摘要每 10min 一行且格式与 D6 定值一致
- [ ] 无出网调用（mock socket 断言零外部连接）

## T-107 数据档案删除入口（scope 三档）

### 业务背景
DELETE /data/records 为契约 §11 端点但任务阶段漏建（B19），本任务补建；承载 security §5「删除学习档案」软删入口。

### 业务规则
1. `DELETE /data/records`（契约 §11）：body `{confirm:true, scope:"all"|"behavior"|"learning"}`；非 true→400 `CONFIRM_REQUIRED`(#39)；200 `{soft_deleted:{…counts}, restore_until:str}`（restore_until=now+30d，D2 窗口）。
2. scope 三档语义（security §5 权威）：
   a. `learning`：学习档案**软删**（deleted_at=now），级联清单=security §5 表列（check_session、review_task、learning_record、achievement、diagnostic_result、ai_conversation、notification 及业务主表 KB/goal/path/plan/checklist/learning_point/lesson_media/doc 按 domain FK 级联）；进 30 天恢复窗口（POST /data/restore 可撤销）。
   b. `behavior`：behavior_event **物理删**（语义同 clear-events，清前同样落 preclear 快照——复用 T-102 函数）；成就等保留（AC-016-2）。
   c. `all`：learning+behavior 两档合并（快照+软删+物理删），响应 soft_deleted 含两部分计数。
3. 恢复：learning 档经 POST /data/restore {target_id, table} 逐行恢复（T-103）；behavior 物理删不可恢复（快照自取）。
4. 错误：CONFIRM_REQUIRED #39；scope 枚举外→422 #1。

### 技术动作
1. 文件：`modules/data/delete_records.py`；复用 T-102 快照与 T-037 cascade。

### 关联设计文档
- interaction-spec §11；security-design §5；error-handling #39/#1；domain-model §0 软删约定

### 边界
- clear-events（仅 behavior 一表物理删）在 T-102；恢复在 T-103。

### 验收
- [ ] scope=learning→学习档案全软删、行数可 restore、behavior_event 不动
- [ ] scope=behavior→快照存在+behavior_event 物理删、成就不动
- [ ] scope=all→两档合并；缺 confirm→400 #39；scope=x→422 #1
- [ ] soft_deleted 计数与实际写入行一致；restore_until 为 now+30d
