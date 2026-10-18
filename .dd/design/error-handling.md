# 错误处理规范（error-handling.md）

> **覆盖清单**：#19 学模块错误（VIDEO_GENERATION_FAILED 等）；#49 上传错误（UNSUPPORTED_FILE_TYPE 等）；#53 答疑范围（OUT_OF_KB_SCOPE）；#98 全模块错误码总表；含 AC 全部异常分支落位（§5 对照表）。
> 禁止 `ERROR_001` 式命名（铁律 5）：错误码=场景语义大写下划线；序号列仅作**连续性校验**用（L1：错误码 ID 连续，1~50 无缺号）。
> 变更记录（2026-10-18 任务阶段修复回改，已重新签字）：1~44 扩至 1~50，新增 45~50 六码（配额/并发保护类）；D7 #20 改 LESSON_NOT_GENERATED 独立语义、#22/#21 超时分流（2026-10-18 第 2 轮 B6/B7 回改）。详见 REGISTRY 变更日志。

## 1. 统一响应格式与原则
- 失败响应：`{"code": "KB_NAME_EXISTS", "message": "知识库已存在", "details": {…}}`，HTTP 状态见表。
- 原则：
  1. **不吞错**：任何异常必落 `logs/`（含 code、trace_id），再决定用户看到什么。
  2. **两层消息**：`message` 是给用户看的中文（可直接 UI 展示），内部原因进 details/日志。
  3. 4xx 是调用方问题，前端表单级提示；5xx 统一 toast + 可重试入口。
  4. AI 类错误必须降级可继续（核心铁律：AI 挂了，已生成内容仍可学——AC-001-2/AC-007-2）。

## 2. 错误码总表（1~50 连续）

| 序号 | 错误码 | HTTP | 触发场景（具体到业务） | 用户提示 | 可重试 |
|---|---|---|---|---|---|
| 1 | VALIDATION_ERROR | 422 | pydantic 字段校验失败 | 提示具体字段问题（details.field） | 改后重试 |
| 2 | RESOURCE_NOT_FOUND | 404 | 未归类资源不存在 | 资源不存在或已删除 | 否 |
| 3 | INTERNAL_ERROR | 500 | 未捕获异常 | 出错了，请重试；已记录 | 是 |
| 4 | NETWORK_OFFLINE | — | 前端检测 navigator.onLine=false（AC-001-2） | 当前离线，AI 功能不可用，本地已学内容仍可查看 | 自动 |
| 5 | SETTING_KEY_LOCKED | 400 | 改 R8 锁死参数类 key | 该参数不可修改 | 否 |
| 6 | DIAGNOSIS_INPUT_INSUFFICIENT | 400 | 诊断目标描述为空/纯空白（表单级入口校验；非空但模糊的目标不触发本码，落位见 §5 AC-003-2 行） | 请先用大白话说说你想学什么 | 改后重试 |
| 7 | DIAGNOSIS_NOT_READY | 409 | 会话未到 test_ready 即 complete | 诊断还在进行中 | 否 |
| 8 | DIAGNOSTIC_NOT_FOUND | 404 | GET latest 无记录 | 还没做过诊断 | 否 |
| 9 | GOAL_NOT_FOUND | 404 | 目标不存在/已删 | 目标不存在 | 否 |
| 10 | DECOMPOSE_NOT_ATOMIC | 500 | 拆解 job 未达不可再分粒度（est>10min 或层级未拆尽，#46 守卫失败） | 拆解未完成，正在重新生成 | 自动重试 |
| 11 | DECOMPOSE_FAILED | 500 | 拆解 AI 调用最终失败 | 计划生成失败，可点重试 | 是 |
| 12 | KB_NAME_EXISTS | 409 | 同名知识库（AC-005-2） | 知识库已存在 | 否 |
| 13 | KB_NOT_FOUND | 404 | 知识库不存在 | 知识库不存在或已删除 | 否 |
| 14 | UNSUPPORTED_FILE_TYPE | 415 | 上传非 PDF/笔记/链接（AC-006-2） | 不支持该格式（仅 PDF/笔记/链接） | 换文件 |
| 15 | FILE_TOO_LARGE | 413 | PDF >20MB | 文件过大（≤20MB） | 换文件 |
| 16 | DOC_PARSE_FAILED | 422 | PDF 文本提取失败/扫描件 | 资料解析失败，可重试或改传笔记 | 是 |
| 17 | EXPAND_NO_POINT | 500 | AI 扩写 0 个 KnowledgePoint（AC-006-1 反面守卫） | 内容生成失败，可重试 | 是 |
| 18 | VIDEO_GENERATION_FAILED | 500 | 讲解视频异步生成失败（AC-007-2） | 视频生成失败，可重试 | 是（lesson 页入口） |
| 19 | ANIMATION_GENERATION_FAILED | 500 | 动画图解异步生成失败 | 动画生成失败，可重试 | 是 |
| 20 | LESSON_NOT_GENERATED | 404 | 原文尚未生成完（text.status=pending），请求方在生成完成前读取原文（第 2 轮 B6 回改 D7：原 LESSON_NOT_FOUND 与 #30 语义重复，改独立语义） | 原文生成中，请稍候或重试 | 是（生成完成后自动消失） |
| 21 | AI_UNAVAILABLE | 503 | 云端/本地模型均不可达或超时后熔断 | AI 暂不可用，本地已学内容仍可查看（AC-001-2 语义） | 是 |
| 22 | AI_TIMEOUT | 504 | 单轮 LLM 超时（§4 超时矩阵）——**仅指单次请求超时**，与 #21 不可达/熔断分流（第 2 轮 B7 回改 D7） | AI 响应超时，请重试 | 是 |
| 23 | AI_OUTPUT_INVALID | 502 | 结构化 JSON 不合 pydantic 契约（判定/决策类） | AI 回复异常，已重试仍失败 | 自动 1 次 |
| 24 | OUT_OF_KB_SCOPE | —（SSE event） | 答疑超当前知识库范围（AC-008-2） | 超出当前知识库范围，可建议切换/新建知识库（附 suggestions） | 换问题/换库 |
| 25 | CHECK_ALREADY_RUNNING | 409 | 该小点已有 running 检 | 有一次检验还没完成 | 否 |
| 26 | CHECK_NOT_FOUND | 404 | 检记录不存在 | 检验记录不存在 | 否 |
| 27 | CHECK_ABORTED | 409 | 对 aborted 检提交 complete/answers | 本次检验已中止，请重新开始（AC-010-2） | 重开检 |
| 28 | JUDGE_SIGNAL_MISSING | 500 | 判定结果缺 judge_signals（R2 禁止无依据放行的兜底） | 判定数据异常，本次结果不生效 | 自动重判 |
| 29 | INVALID_STATE_TRANSITION | 409 | LearningPoint 非法状态迁移 | 当前状态不允许该操作 | 否 |
| 30 | LP_NOT_FOUND | 404 | 小点不存在 | 学习点不存在 | 否 |
| 31 | RECORD_PERIOD_INVALID | 400 | period/value 格式不符（F9） | 查询参数不正确 | 改后重试 |
| 32 | REVIEW_TASK_NOT_FOUND | 404 | 复习任务不存在 | 复习任务不存在 | 否 |
| 33 | REVIEW_TASK_ALREADY_DONE | 409 | 重复提交完成 | 该复习已完成 | 否 |
| 34 | EVENT_META_FORBIDDEN | 400 | meta 含禁键（value/text/…输入明文类，AC-013-2） | 上报数据包含禁止采集内容（拒绝入库，不落任何行） | 否（前端 bug） |
| 35 | EVENT_TYPE_INVALID | 400 | event_type 不在枚举 | 上报类型非法 | 否（前端 bug） |
| 36 | EVENT_BATCH_TOO_LARGE | 413 | 单批 >200 条 | 上报批次过大（前端应分批） | 分批 |
| 37 | PUSH_NOT_SUBSCRIBED | 409 | 未授权/无订阅发测试推送 | 尚未授权浏览器通知 | 否（AC-012-2：静默降级不报错，仅站内） |
| 38 | PUSH_DELIVERY_FAILED | 500 | Web Push 投递失败（endpoint 失效等） | 推送失败，已降级站内通知 | 自动 |
| 39 | CONFIRM_REQUIRED | 400 | 危险操作 confirm≠true | 请确认操作 | 改后重试 |
| 40 | RESTORE_WINDOW_EXPIRED | 410 | 超软删恢复窗口（D2） | 已超过可恢复期限，无法撤销 | 否 |
| 41 | EXPORT_FAILED | 500 | JSON 导出生成失败 | 导出失败，请重试 | 是 |
| 42 | JOB_NOT_FOUND | 404 | 任务不存在 | 任务不存在 | 否 |
| 43 | BACKUP_FAILED | 500 | 本地自动备份失败（N5） | 备份失败（静默重试 3 次后站内提醒） | 自动 |
| 44 | TEXT_GENERATION_FAILED | 500 | 小点讲解原文异步生成失败（gen_text job 终态 failed，learning_point.content 仍为空） | 原文生成失败，可重试（视频/动画/答疑不受影响） | 是（lesson 页入口） |
| 45 | GOAL_LIMIT | 400 | 单用户 active 目标数超 v1 配额（quota=50） | 目标数量已达上限，先完成或归档一些目标 | 否 |
| 46 | KB_LIMIT | 400 | 单用户知识库数超 v1 配额（quota=20） | 知识库数量已达上限，先归档或删除部分 | 否 |
| 47 | EXPAND_IN_PROGRESS | 409 | 同一知识库已有 running 扩写 job，重复触发（AC-006 防并发） | 该库正在生成内容，请稍后再试 | 否 |
| 48 | QA_CONCURRENT | 409 | 同一小点已有 running 答疑流，第二个 qa 请求进入 | 该小点答疑进行中，请等待或刷新 | 否 |
| 49 | CHECK_TURN_BUSY | 409 | 同一检已有在飞 turn（turns 未 complete 再次 turns） | 上一回合还没完成，请先作答 | 否 |
| 50 | CHECK_NOT_RUNNING | 409 | 对非 running 检提交 turns/answers/complete/abort（已 complete/aborted 再操作） | 本次检验已结束，请重新开始 | 重开检 |

## 3. AI 专项处理（P1 依赖 AI 的兜底）

| 场景 | 策略 |
|---|---|
| 云端 API 不可达/超时 | 重试 1 次（指数退避 1s）→ 熔断 60s → **单轮请求超时返回 AI_TIMEOUT(#22)、不可达/熔断返回 AI_UNAVAILABLE(#21)**（第 2 轮 B7 回改 D7：分流两码，超时不再吞入 #21）；**降级清单**：答疑/检/诊断不可用，lesson 原文/已生成媒体/记录/复习队列仍可用 |
| SSE 中途断开 | 服务端写入已产出内容不回滚；客户端收 error 事件提示重试，带 Last-Event-ID 续传 |
| 判定类输出不合契约 | 自动重试 1 次 → 仍失败则本次操作不落库（状态不迁移），返回 AI_OUTPUT_INVALID；检场景不产生假"已掌握" |
| 异步媒体任务失败 | job runs≤3（1min/5min/15min 退避）→ 终态 failed + error_code(18/19/44)，前端占位显示重试按钮（AC-007-2；原文失败同语义，原文空不阻断视频/动画/答疑） |
| AI 成本/配额异常 | ai_call_log 记录 tokens；连续失败进熔断（ops-design 监控告警项） |

## 4. 超时与重试矩阵（设计常量）

| 调用 | 超时 | 重试 |
|---|---|---|
| LLM 单轮（文本/判定） | 30s（SSE 首字 5s） | 1 次，1s 退避 |
| LLM 媒体脚本生成 | 120s | job 框架 3 次 |
| 内部 HTTP 客户端默认 | 15s | 仅 5xx/网络错 ×1 |
| 任务 job 终态 | 媒体类 10min；解析/扩写 5min | 见 §3 |
| 前端批量上报 | 10s | 失败保留内存队列，下次补发（batch_id 幂等） |

## 5. AC 异常分支落位对照（全覆盖校验）

| AC | 异常 | 落位 |
|---|---|---|
| AC-001-2 离线 | #4 NETWORK_OFFLINE + 降级文案 | ✅ |
| AC-002-2 中断恢复 | 非错误：SQLite 持久化 + WAL（ops §1）；首页「继续上次学习」CTA（frontend §3.1/§7） | ✅ |
| AC-003-2 目标模糊 | 非错误：flows §3 AI 追问澄清（#6 仅拦空/纯空白输入，不涉本条） | ✅ |
| AC-004-2 拆解更细 | 非错误：POST /goals/{id}/refine → 202 重拆（flows §3） | ✅ |
| AC-005-2 同名库 | #12 | ✅ |
| AC-006-2 格式不支持 | #14/#15 | ✅ |
| AC-007-2 视频失败 | #18 + 可看原文/动画/答疑 | ✅ |
| AC-008-2 超范围答疑 | #24 SSE event | ✅ |
| AC-009-2 判未掌握 | 非错误：flows §6.2 回流未学，不入复习队列 | ✅ |
| AC-010-2 游戏中断 | #27（aborted 不判定）+ 同事务 lp 检中→待检（domain §4） | ✅ |
| AC-011-2 清空后成就 | 非错误：security §5 成就与行为数据无外键，保留 | ✅ |
| AC-012-2 未授权通知 | #37 静默降级站内 | ✅ |
| AC-013-2 明文不落库 | #34 EVENT_META_FORBIDDEN（整批拒收）+ security §3 双层边界 | ✅ |
| AC-014-2 复习未通过 | 非错误：flows §8 decayed 分支 | ✅ |
| AC-015-2 空周期 | 非错误：records 返回全 0（200） | ✅ |
| AC-016-2 清除数据 | 非错误：200 + deleted_count，成就保留 | ✅ |
