# 代码红线（constitution.md）

> **覆盖清单**：#3 AI 调用超时/兜底（必须做）；#5 知识区不许过度装饰；#41 Won't 红线；#57 判定须带依据；#77 参数不许开放调节；#92 无支付红线。
> 本文件是实现阶段（doc-dd-implement）与代码评审的唯一裁决依据：**违者打回，不讨论**。

## 一、不许做（绝对禁止）

### 数据与安全
1. **禁止在循环里查 DB**——列表查询走 `IN`/`JOIN` 一次取回；单请求 DB 往返次数有上限（查询类 ≤5 次）。
2. **禁止绕过 user_id 隔离**——任何 SELECT/UPDATE/DELETE 必须经 data 层注入 `user_id`，禁止手写裸 SQL 跨租户条件。
3. **禁止把 behavior_event、输入明文、页面 query 串发给 AI 或任何第三方**（security-design §3/§4；违者=隐私事故）。
4. **禁止监听/存储键盘输入内容本身**——tracker 只允许 meta 白名单键（security §3.1），服务端 `EVENT_META_FORBIDDEN` 必须保留。
5. **禁止前端硬编码 AI API key；禁止日志/console 打印密钥与完整 prompt**。
6. **禁止监听非 127.0.0.1 地址**（v1；放开=安全设计作废）。
7. **禁止明文存密码/凭据**——本产品无密码（W4）；VAPID/cookie 密钥仅 `.env`（权限 0600）。

### 范围红线（W1~W7，PRD 锁定）
8. **禁止实现**：支付/交易、PvP 对战排行榜、多语言、第三方账号登录、社交/好友、内容商城、移动 App——出现即视为加戏打回（#41、#92）。

### 产品与配置
9. **禁止开放业务参数调节**：遗忘基线、监测灵敏度（idle/strong/冷却）、提醒频率只读（ops §2 冻结表）；设置表只收 UI 白名单 key，违者返回 `SETTING_KEY_LOCKED`（#77）。
10. **禁止知识区过度装饰**：正文/原文/题目卡片禁止背景动效、弹跳、遮挡阅读的特效；庆祝动效只允许在结算层（P2，#5）。
11. **禁止无依据判定**：`result=mastered` 必须伴随非空 `judge_signals` + `judge_summary`，否则抛 `JUDGE_SIGNAL_MISSING`，状态不迁移（R2，#57）。

### 工程纪律
12. **禁止 ERROR_001 式错误码**——一律场景语义码（error-handling §2 表内；表外新码须先补表）。
13. **禁止模糊接口**——响应/请求必须字段级 pydantic schema；禁止"返回订单信息"式注释（契约=代码，改契约先改 interaction-spec）。
14. **禁止跨模块直读他模块的表**——只经对方 service 接口（architecture §3 高内聚低耦合）。
15. **禁止无事务写操作**——检判定+状态迁移+记录聚合+成就必须同事务；失败全滚。
16. **禁止未文档化的隐式状态变更**——状态迁移白名单在 `update_lp_status()`（domain-model §4）；唯一允许的**隐式状态迁移** = GET lesson 的两种（首访 未学→学习中、点「重新学」需复习→学习中）；**其他幂等副作用必须显式文档化，未文档化即违例**：GET /me 首访建号（security §2、architecture §3 `get_or_create_local_user`）、GET lesson 的 gen_text/gen_video/gen_animation 入队（flows §5）。两者完整清单以 interaction-spec §5「幂等副作用完整清单」为唯一权威。
17. **禁止过度设计**：不引入微服务、Redis、Celery/K8s、消息队列、外部 APM（ADR-001 否掉方案 C 的全部理由；单用户 SQLite 足够）。
18. **禁止函数超 50 行**；禁止一个文件超过 400 行业务逻辑（拆模块，不拆需求）。

## 二、必须做

1. **每个外部调用必须有超时与重试上限**——LLM 单轮 30s/SSE 首字 5s、内部 HTTP 15s、job 媒体类 10min（error-handling §4 矩阵）；重试必带退避。
2. **每个写操作必须有事务**（与 #15 配套：写=事务是默认形态）。
3. **所有 AI 判定/决策类输出必须过 pydantic 结构校验**，不合契约自动重试 1 次，仍失败不落库（AI_OUTPUT_INVALID）。
4. **所有 AI 调用必须落 ai_call_log**（purpose/latency/tokens/ok），purpose 枚举=8 项用途（I1）。
5. **错误必须先落日志（code/trace_id/duration）再给用户 message**；用户 message 必须是可直接展示的中文。
6. **异常分支必须对照 error-handling §5 的 AC 落位表逐一实现**——该表是验收异常路径的清单。
7. **用户内容进 prompt 必须用数据分隔符包裹**（security §6），系统指令声明其非指令。
8. **新增表必须带** `user_id NOT NULL, created_at, deleted_at`（行为事件表按设计物理删，除外并注明）。
9. **schema 变更必须走版本化迁移**，向前兼容（老备份可恢复——ops §1）。
10. **危险操作必须 confirm 校验**（清数据/删档案/export 之外的删除类）。
11. **前端状态变更后必须定向失效对应 store**；上报必须 batch_id 幂等；SSE 必须在路由离开时关闭。
12. **每个 PRD 异常 AC 必须有对应实现与错误码引用**（实现完成后可对照 acceptance-criteria 自查）。

## 三、裁决方式
- 实现阶段发现红线冲突/不可行：**停**，回到设计阶段改文档（走 doc-dd-fix 流程），禁止现场发明方案绕过。
- 红线修订需用户签字，改 REGISTRY 变更日志。
