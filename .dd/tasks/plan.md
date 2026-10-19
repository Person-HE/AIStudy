# 项目实施计划（plan.md）

> 阶段：doc-dd-tasks ｜ 档位：深 ｜ 输入：已签字设计包（commit a4a0a95）+ 已签字需求包（commit a310676）
> 技术栈：Vue3 + Vite + TS + Pinia ｜ FastAPI + Python3.12 + aiosqlite ｜ SQLite 单文件
> **2026-10-18 任务阶段修复**：按 validation-report B1~B27 完成任务文档修复 + 设计回改 D1~D6（已重新签字）；计数口径修正：端点 **54**、错误码 **1~50**、任务 **88**。

## 1. 实施策略
- **垂直切片**：每个业务域一次交付到"可用闭环"（API+事务+前端页+异常分支），水平层不单独成段（scaffold 除外）。
- **交付顺序**（architecture §6 + B15 补首页）：scaffold → 定 → 知识 → 学 → 检 → 记录 → 复习 → 监测 → 通知 → 数据运维 → **首页** → hardening。
- **AI 全程**：ai_core 在 scaffold 建好出口（call_llm/结构化/SSE/降级），各域只消费不直连。
- **红线前置**：constitution 18 不许 + 12 必须是每个任务验收的默认门禁（99 做终检，任务内不重复抄全文）。

## 2. 阶段与任务规模

| 阶段文件 | 域 | 任务 ID 段 | 任务数 | 出口 |
|---|---|---|---|---|
| 01-scaffold.md | 工程骨架/横切件 | T-001~T-014 | 14 | 后端起服务、前端出壳、空库可迁移、AI/任务/错误/身份骨架可调用 |
| 02-ding-domain.md | 定（诊断+拆解+计划） | T-021~T-030 | 10 | 诊断→拆解→今日清单可用 |
| 03-knowledge-domain.md | 知识 | T-031~T-038 | 8 | 建库上传解析扩写、知识点可见 |
| 04-learning-domain.md | 学 | T-041~T-048 | 8 | 小点学习+媒体异步+答疑 SSE |
| 05-checking-domain.md | 检 | T-051~T-059 | 9 | 四模式检+判定事务+回流 |
| 06-records-domain.md | 记录+养成 | T-061~T-066 | 6 | 聚合/成就/页面 |
| 07-review-domain.md | 复习 | T-071~T-076 | 6 | 调度+回流+页面 |
| 08-monitoring-domain.md | 监测+介入 | T-081~T-088 | 8 | 采集/分级介入/微游戏闭环 |
| 09-notifications-domain.md | 通知 | T-091~T-095 | 5 | 站内+Web Push |
| 10-dataops-domain.md | 数据与运维 | T-101~T-107 | 7 | 导出/清除/软删/备份/监控/档案删除 |
| 11-home-domain.md | 首页（督学驾驶舱） | T-111 | 1 | 首页聚合+AC-002 可验 |
| 99-hardening.md | 硬化验收 | T-901~T-906 | 6 | AC 16×2 全走查+红线终检+发布 |
| **合计** | | | **88** | |

- 粒度守恒：单任务 **100~300 行**（含测，标尺一致 B26）、改动文件 <10、域内 5~15 任务。

## 3. 里程碑与依赖

```
M0 scaffold ─┬─→ M1 定 ─→ M2 知识 ─→ M3 学 ─→ M4 检 ─┬─→ M5 记录 ─→ M6 复习 ─→ M7 监测 ─→ M8 通知 ─→ M9 数据运维 ─→ M10 首页 ─→ M11 hardening
             └─（ai_core/jobs/data/user 横切被所有域依赖，必须先合入）
```
- 域内任务串行编号即可并行度：M1 与 M2 无数据依赖可并行（都只依赖 scaffold）；M10 首页依赖 M1(today)/M5(achievement/records)/M6(reviews)/M8(bell)。

## 4. 设计条目 → 任务映射表

| 设计条目 | 任务文件 | 任务 ID | 状态 |
|---|---|---|---|
| 架构 §8 目录结构 / §4.1 部署（127.0.0.1 单端口+静态托管） | 01-scaffold.md | T-001 工程骨架+run 脚本 | ✅ |
| 架构 §4.1 配置 .env（AI_BACKEND/VAPID/数据目录）+ config.py | 01-scaffold.md | T-002 配置层（含九档遗忘基线/level_thresholds 常量对账） | ✅ |
| domain-model §0 约定 + §2 全部 23 表迁移 | 01-scaffold.md | T-003 全量迁移（23 表+索引+部分唯一；event_type 8 类 CHECK） | ✅ |
| domain-model §5 租户注入（data 层强制 user_id） | 01-scaffold.md | T-004 data 层（aiosqlite+租户注入+事务 ctx） | ✅ |
| security §2 首访建号+签名 cookie+device_fp（D4） | 01-scaffold.md | T-005 本地身份（GET /me+cookie） | ✅ |
| error-handling §1~§2 错误框架+**50 码**注册表 | 01-scaffold.md | T-006 错误框架与错误码注册 | ✅ |
| architecture §4.2 ai_core（call_llm/SSE/结构化/降级/ai_call_log） | 01-scaffold.md | T-007 ai_core 客户端 | ✅ |
| architecture §4.3 + ops §3 job_task+worker 循环（含 export_* 枚举） | 01-scaffold.md | T-008 jobs worker 骨架 | ✅ |
| ops §8 日志（结构化 JSON 滚动 14 天） | 01-scaffold.md | T-009 日志组件 | ✅ |
| frontend-design §2/§7 路由+Pinia（settings=GET+PUT 白名单）+api 拦截器+SSE 客户端壳 | 01-scaffold.md | T-010 前端骨架 | ✅ |
| frontend-design §6 tracker（8 类事件白名单 meta）+watchdog 壳 | 01-scaffold.md | T-011 tracker+watchdog 壳 | ✅ |
| frontend-design §4 ErrorBanner/OfflineBanner/EmptyState | 01-scaffold.md | T-012 全局反馈组件 | ✅ |
| ops §7 VAPID 生成+sw.js 骨架+推送订阅表 | 01-scaffold.md | T-013 SW+VAPID 骨架 | ✅ |
| constitution 全文（任务内默认门禁）+ ops §9 运行手册 | 01-scaffold.md | T-014 骨架自检（红线+冒烟） | ✅ |
| 契约 §2 诊断 4 端点（对话式含追问澄清=AC-003-2） | 02-ding-domain.md | T-021 诊断 service+路由 | ✅ |
| domain-model §2 diagnostic_result + ai_conversation(诊断 ref_id=0 占位) | 02-ding-domain.md | T-022 诊断落库（决策点② schema） | ✅ |
| flows §3 拆解 job（Goal→Path→Plan→Checklist→KP→LP 3-10min 守卫） | 02-ding-domain.md | T-023 decompose 任务（决策点③；decompose 状态由 job_task 推导） | ✅ |
| 契约 §3 goals（三字段 create/refine/GET 列表；无 DELETE） | 02-ding-domain.md | T-024 goals API + kb_id 关联 | ✅ |
| 契约 §3 plans?week=/today/checklist PATCH | 02-ding-domain.md | T-025 计划查询与日清单 API | ⏳ |
| flows §2 未学→学习中→待检（complete 端点） | 02-ding-domain.md | T-026 points/complete（study_seconds） | ⏳ |
| frontend §3.2 诊断页 | 02-ding-domain.md | T-027 诊断页前端 | ⏳ |
| frontend §3.3 计划页（拆解占位/拆更细） | 02-ding-domain.md | T-028 计划页前端 | ⏳ |
| AC-003-1/2、AC-004-1/2 异常分支（标注按原文） | 02-ding-domain.md | T-029 定域异常分支与单测 | ⏳ |
| constitution 对定域的门禁核查 | 02-ding-domain.md | T-030 定域红线自检 | ⏳ |
| 契约 §4 kbs CRUD（三源上传/同名 409 #12/软删级联） | 03-knowledge-domain.md | T-031 知识库 CRUD | ⏳ |
| 契约 §4 docs 上传（multipart/415 #14/413）+ parse_doc job + 轮询 GET /jobs/{job_id} | 03-knowledge-domain.md | T-032 资料上传与解析 job | ⏳ |
| 契约 §4 库级 expand {scope:"kb"} + flows §4 守卫（#17/#47） | 03-knowledge-domain.md | T-033 AI 扩写 job（决策点④） | ⏳ |
| 契约 §4 points 两查询端点 | 03-knowledge-domain.md | T-034 知识点与小点查询 | ⏳ |
| frontend §3.4 知识页×2（上传/进度/错误态） | 03-knowledge-domain.md | T-035 知识页前端 | ⏳ |
| AC-005-1/2、AC-006-1/2 异常分支（标注按原文） | 03-knowledge-domain.md | T-036 知识域异常分支与单测 | ⏳ |
| domain-model knowledge 三表关系+外键 checklist_item_lp（非 plan_kp） | 03-knowledge-domain.md | T-037 知识域数据完整性约束 | ⏳ |
| constitution 门禁 | 03-knowledge-domain.md | T-038 知识域红线自检 | ⏳ |
| 契约 §5 GET /points/{lp_id}/lesson（五段契约响应+幂等副作用清单） | 04-learning-domain.md | T-041 lesson 查询与首访侧效应 | ⏳ |
| 契约 §5 POST /points/{lp_id}/lesson/media {media_type} 202 + gen job | 04-learning-domain.md | T-042 媒体生成任务与进度 | ⏳ |
| 契约 §5 媒体重试（gen_text 重试=media_type:"text"，#44） | 04-learning-domain.md | T-043 媒体重试与失败降级 | ⏳ |
| 契约 §5 GET /points/{lp_id}/qa SSE（≤2000，OUT_OF_KB_SCOPE，#48） | 04-learning-domain.md | T-044 答疑 SSE（决策点答疑） | ⏳ |
| frontend §4 SSEChat+AsyncPlaceholder 组件 | 04-learning-domain.md | T-045 通用对话/占位组件 | ⏳ |
| frontend §3.5 学习页（路由 /learn/:lpId；last_lp_id 持久化=D5） | 04-learning-domain.md | T-046 学习页前端 | ⏳ |
| AC-007-1/2、AC-008-1/2、AC-001-2 离线降级（8 码列全） | 04-learning-domain.md | T-047 学域异常分支与单测 | ⏳ |
| constitution 门禁 | 04-learning-domain.md | T-048 学域红线自检 | ⏳ |
| 契约 §6 POST /points/{lp_id}/checks（单 lp；mode 可切=B21） | 05-checking-domain.md | T-051 开检与模式选用（决策点⑤） | ⏳ |
| 契约 §6 turns SSE（body content；done 帧 signals；#49） | 05-checking-domain.md | T-052 对话检 turns | ⏳ |
| 契约 §6 answers（{qid, answer_index}→201 四字段） | 05-checking-domain.md | T-053 客观题/游戏作答通道 | ⏳ |
| 契约 §6 complete（judge_signals 四字段+judge_summary+#28）+ GET /checks/{id} | 05-checking-domain.md | T-054 判定与状态迁移事务（决策点⑥） | ⏳ |
| 契约 §6 abort（同事务 lp 检中→待检；#26/#50） | 05-checking-domain.md | T-055 中止与恢复 | ⏳ |
| frontend §3.6 检页四模式壳（mode chip 可切） | 05-checking-domain.md | T-056 检页壳与模式组件 | ⏳ |
| frontend §4 MiniGame quiz_fruit/match（game_type 由 content 下发） | 05-checking-domain.md | T-057 知识化微游戏组件 | ⏳ |
| AC-009-1/2、AC-010-1/2 异常分支 + R2 禁无依据（#28） | 05-checking-domain.md | T-058 检域异常分支与单测 | ⏳ |
| constitution 门禁（含判定依据红线） | 05-checking-domain.md | T-059 检域红线自检 | ⏳ |
| 契约 §7 records（day/week/month/year；#31 唯一码）+ domain learning_record 五字段 | 06-records-domain.md | T-061 记录 upsert 与查询 API | ⏳ |
| 契约 §7 achievement（progress+badges 数组）+ flows §7.1（exp 两源/三属性/8 徽章/D2 阈值表） | 06-records-domain.md | T-062 成就成长 | ⏳ |
| frontend §3.7 记录页/成就页（/achieve 路由；AC-011-2 隔离） | 06-records-domain.md | T-063 记录+成就页前端 | ⏳ |
| AC-015-1/2、AC-011-1/2 异常分支 | 06-records-domain.md | T-064 记录域异常分支与单测 | ⏳ |
| 契约 §7 /records/range（{period,from,to}→items+total） | 06-records-domain.md | T-065 趋势查询 | ⏳ |
| constitution 门禁 | 06-records-domain.md | T-066 记录域红线自检 | ⏳ |
| flows §8 九档基线 5m→30d + domain review_task 列集 | 07-review-domain.md | T-071 复习任务生成 | ⏳ |
| ops §3 review_dispatch job（5min 扫描 lp→需复习+通知） | 07-review-domain.md | T-072 到期派发 job | ⏳ |
| 契约 §8 complete（self_report；AI 判 kept/decayed；ai_adjust 0.5~2.0） | 07-review-domain.md | T-073 复习完成与微调（决策点⑦'） | ⏳ |
| 契约 §8 reviews?due= + upcoming {items} | 07-review-domain.md | T-074 复习查询 API | ⏳ |
| frontend §3.8 复习页 | 07-review-domain.md | T-075 复习页前端 | ⏳ |
| AC-014-1/2 + constitution 门禁 | 07-review-domain.md | T-076 复习域异常分支+红线自检 | ⏳ |
| 契约 §9 events/batch（8 类事件/白名单/202 dropped/batch_id 去重） | 08-monitoring-domain.md | T-081 事件上报 API 与校验 | ⏳ |
| 契约 §9 POST /monitoring/focus（action 四值+intervention_id=D4+game payload） | 08-monitoring-domain.md | T-082 失焦决策 API（决策点⑧） | ⏳ |
| 契约 §9 GET /monitoring/status 只读下发 | 08-monitoring-domain.md | T-083 监测参数只读下发 | ⏳ |
| frontend §6 tracker 全量（8 类事件） | 08-monitoring-domain.md | T-084 tracker 全量实现 | ⏳ |
| frontend §6 watchdog（3min/5min/切走）+ FocusToast/Overlay（intervention_id 消费） | 08-monitoring-domain.md | T-085 watchdog 与介入 UI | ⏳ |
| 契约 §9 game payload 复用为拉回（回执 meta.correct） | 08-monitoring-domain.md | T-086 知识化微游戏拉回 | ⏳ |
| AC-013-1/2 异常分支（#34/#35/#36） | 08-monitoring-domain.md | T-087 监测域异常分支与单测 | ⏳ |
| constitution 门禁（采集/参数红线） | 08-monitoring-domain.md | T-088 监测域红线自检 | ⏳ |
| 契约 §10 notifications（status 过滤；无 read-all） | 09-notifications-domain.md | T-091 站内通知 API | ⏳ |
| ops §3 notice_dispatch（每分钟 tick；D3：10:00/20:00 督学 ≤4 条） | 09-notifications-domain.md | T-092 提醒派发 job | ⏳ |
| 契约 §10 push 订阅/DELETE 退订/POST test（#37/#38） | 09-notifications-domain.md | T-093 Web Push 全链路 | ⏳ |
| AC-012-1/2 异常分支（静默降级） | 09-notifications-domain.md | T-094 通知异常分支与单测 | ⏳ |
| frontend 通知铃铛+铃铛 store（/learn 跳转） | 09-notifications-domain.md | T-095 通知前端 | ⏳ |
| 契约 §11 export（{schema_version, exported_at, tables}） | 10-dataops-domain.md | T-101 数据导出 | ⏳ |
| 契约 §11 clear-events（{confirm:true}→deleted_count；仅 behavior_event） | 10-dataops-domain.md | T-102 一键清除行为数据（B27② 定死） | ⏳ |
| 契约 §11 restore（{target_id, table}；#40/#1）+ purge job | 10-dataops-domain.md | T-103 软删恢复与过期清理 | ⏳ |
| ops §6 backup job（每日快照 7 份滚动） | 10-dataops-domain.md | T-104 自动备份 | ⏳ |
| 契约 §12 admin/ai-stats（days 参数+契约响应体） | 10-dataops-domain.md | T-105 AI 运维统计端点 | ⏳ |
| 契约 §12 admin/health（warnings；D6 控制台 10min 定值打印） | 10-dataops-domain.md | T-106 本地监控三件套 | ⏳ |
| 契约 §11 DELETE /data/records（scope 三档+restore_until；security §5） | 10-dataops-domain.md | T-107 数据档案删除入口 | ⏳ |
| frontend §3.1 首页督学驾驶舱（today/achievement/records/reviews/last_lp_id） | 11-home-domain.md | T-111 首页督学驾驶舱（AC-002-1/2） | ⏳ |
| 验收总则 + acceptance-criteria 16×2（32 条） | 99-hardening.md | T-901 AC 全量走查 | ⏳ |
| constitution 18 不许+12 必须终检 | 99-hardening.md | T-902 红线终检 | ⏳ |
| error-handling §2 错误码 **1~50** 对照实现 | 99-hardening.md | T-903 错误码覆盖核对 | ⏳ |
| ops §5 性能指标实测（首字/接口/上报） | 99-hardening.md | T-904 性能达标实测 | ⏳ |
| ops §2 参数冻结核查（/monitoring/status 只读） | 99-hardening.md | T-905 参数锁死核查 | ⏳ |
| ops §9 发布（start.bat/迁移/备份恢复演练） | 99-hardening.md | T-906 发布与恢复演练 | ⏳ |

## 4.1 用户故事 → 任务映射表

| US | 标题 | 落点任务 | 状态 |
|---|---|---|---|
| US-001 | 打开即学（零门槛进入） | T-005（首访建号）、T-010/T-012（壳+离线态）、T-014 冒烟、T-111 首页 | ⏳ |
| US-002 | 跑通督学主循环 | T-026→T-041→T-054→T-061→T-071 主链条任务；异常 T-047/058；首页聚合 T-111 | ⏳ |
| US-003 | 水平诊断 | T-021、T-022、T-027（含 AC-003-2 追问澄清） | ⏳ |
| US-004 | AI 定目标与极致细拆 | T-023、T-024、T-025、T-028 | ⏳ |
| US-005 | 多知识库管理 | T-031、T-035、T-037 | ⏳ |
| US-006 | 上传资料 + AI 扩写体系 | T-032、T-033、T-034、T-036 | ⏳ |
| US-007 | AI 讲解交付 | T-041、T-042、T-043、T-046 | ⏳ |
| US-008 | AI 答疑 | T-044、T-045、T-047 | ⏳ |
| US-009 | 小点学完即检（AI 自动选模式） | T-051、T-052、T-054、T-056 | ⏳ |
| US-010 | 游戏化检（知识化微游戏） | T-053、T-057、T-058（中断 T-055） | ⏳ |
| US-011 | 角色养成与成就 | T-062、T-063、T-064 | ⏳ |
| US-012 | 督学提醒（站内 + Web Push） | T-091~T-095 | ⏳ |
| US-013 | 全量监测 + AI 实时强介入 | T-081~T-088 | ⏳ |
| US-014 | 遗忘曲线复习 | T-071~T-076 | ⏳ |
| US-015 | 学习记录（日/周/月/年，周期以契约为准） | T-061、T-065、T-063 | ⏳ |
| US-016 | 备份 / 导出 / 清除 | T-101~T-104、T-107、T-906 | ⏳ |

## 5. 映射表校验（任务阶段修复后回填）
- ✅ **漏（B1/B15 已补）**：契约 54 端点全覆盖——含此前零承接 4 端点（GET /jobs/{job_id}→**T-008 路由实现**（第 2 轮 B1 修正：T-032/042 仅为轮询消费方，非实现方）、GET /checks/{check_id}→T-054、DELETE /push/subscriptions/{id}→T-093、DELETE /data/records→T-107）；首页→T-111（B15）；AI 决策点②（T-022）⑧（T-082）已承接；AC-003-2 追问澄清（T-021）、AC-005-1 多库隔离断言（T-036）已承接。
- ✅ **US 覆盖**：US-001~016 逐条有落点（§4.1）。
- ✅ **胶水**：scaffold 14 项含身份/错误/AI/jobs/日志/前端壳/tracker/SW，硬化 6 项收口。
- ✅ **加戏（B19/B13 已清）**：9 个契约外端点与 2 个加戏页面已删；exp 两源、三属性、8 徽章、九档基线、8 类事件、check_session/review_task/learning_record 列集全部对齐设计。
- ✅ **计数口径（B27⑤）**：错误码 1~50（D1 扩 45~50 + **D7 微调 #20/#22 语义**，均已重新签字）、端点 54、任务 88；plan 粒度 100~300 行。
- **结论：修复后通过，设计包 D1~D7 已重新签字，可进入实现阶段。**（第 2 轮 B1~B8 已全部闭合，第 3 轮复检 🟢）
