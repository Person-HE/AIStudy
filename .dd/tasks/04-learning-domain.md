# 04 · 学域（课程 · 媒体 · 答疑）

> 出口：小点学习闭环——lesson 可读、媒体异步生成、SSE 答疑可用；交付顺序第 3 位（③）。

## T-041 lesson 查询与首访侧效应

### 业务背景
点击小点进入学习页，首次进入隐式迁移 未学→学习中（幂等副作用，红线一.16 权威清单第 ① 条）。

### 业务规则
1. `GET /points/{lp_id}/lesson`（契约 §5，**非 /lessons/{lp_id}**——B2.7）：
   a. 响应契约五段：`{lp:{lp_id,title,est_minutes,status,mastery}, original_text:str, text:{status:"pending"|"ready"|"failed", job_id?, error_code?}, video:{media_id?,status,progress,file_url?}, animation:{...}}`——original_text=learning_point.content（未生成/失败为空串）；video/animation 读 lesson_media。
   b. status=未学 → 同事务隐式 `update_lp_status(lp,'学习中')`（白名单边①）。
   c. content 为空 → enqueue gen_text（幂等，已有 pending/running 不重复入队）。
   d. 无对应 media 行 → enqueue gen_video/gen_animation（幂等同上）。
   e. status 已是学习中及以上 → 纯读（无副作用，重复 GET 幂等——不重复迁移、不重复入队，契约 §5 幂等副作用清单）。
2. content 字段级四模式（domain-model learning_point.content）：`{title, overview, points:[{heading, body, formula?, example?}], summary}`。
3. 错误：LP_NOT_FOUND #30 / INVALID_STATE_TRANSITION #29（非法反向）/ **LESSON_NOT_GENERATED #20**（第 2 轮 B6 回填：text.status=pending 且请求方在生成完成前读取原文时抛出，生成完成后自动消失）。
4. **无独立 lesson 表状态**：text.status 由 gen_text job_task 推导（pending/running→pending、done→ready、failed→failed+error_code #44），media 同理由 gen_video/gen_animation job+lesson_media 推导——lesson 是聚合视图非表（B4 同类修正）。

### 技术动作
1. 文件：`modules/points/{router,service}.py`（lesson 部分）、`core/idempotent.py`（副作用清单注册表，constitution 一.16 用）。

### 关联设计文档
- interaction-spec §5；constitution 一.16；business-flows §5

### 边界
- 内容生成在 T-042；complete 在 T-026。

### 验收
- [ ] 首 GET 产生 status 迁移+gen_text job；二次 GET 无新 job 无新迁移
- [ ] 已掌握 LP GET lesson 不回退状态
- [ ] content 未生成时 original_text=""、text.status=pending
- [ ] pending 期间请求原文→#20 LESSON_NOT_GENERATED；生成完成后再请求→正常返回
- [ ] 幂等副作用在注册表可枚举（仅清单内条目）

## T-042 媒体生成任务与进度

### 业务背景
video/animation/text 三类异步生成，防抖重排；进度统一走契约 job 端点。

### 业务规则
1. `POST /points/{lp_id}/lesson/media`（契约 §5，**非 /lessons/{lp_id}/media**——B2.8）：body `{media_type:"video"|"animation"|"text"}`（**键名 media_type 非 type，含 text 分支**——B17.8）；text=gen_text 重试（错误 #44 语义）；同 media_type pending/running → 202 幂等返回已有 job_id（防抖）；否则 enqueue gen_video/gen_animation/gen_text；202 `{media_id?, job_id}`（text 时 media_id 省略）。
2. job 体：lesson_media 行（video/animation）status=queued→running→ready（progress 上报）；ai_core purpose=lesson 产出脚本 JSON（schema 含 scenes[]）→ 本地模板渲染 WebM（画布合成文字卡+占位动画，不调第三方文生视频 API，架构 §4.1 零成本约束）→ file_path=data/files/.../xxx.webm → ready + file_url。gen_text job 落 learning_point.content（四模式 JSON）。
3. 进度：lesson GET 响应内 video/animation {status, progress:0..1}（脚本 30%/渲染 70% 估算）+ 细粒度经 **GET /jobs/{job_id}**（契约 §5，B1①；**删除自造 GET /lessons/{lp_id}/media**——B19）。
4. 失败（3 次退避后终态 failed）：lesson_media.status=failed + error_code（#18/#19/#44），前端可重试（再 POST media）。
5. 媒体是可选增强：生成中页面正文可用（progress 不阻塞阅读，AC-007-2）。

### 技术动作
1. 文件：`jobs/tasks/gen_media.py`（gen_video/gen_animation/gen_text 三注册）、`ai_core/prompts/lesson.txt`；points media 路由。

### 关联设计文档
- interaction-spec §5；ops §3；architecture §4.2 决策点 lesson；error-handling #18/#19/#44

### 边界
- 答疑 SSE 不在此（T-044）。

### 验收
- [ ] 连点两次 POST media 只 1 job（202 同 job_id）
- [ ] mock 渲染：ready 后 GET lesson 可取 video.file_url（Range 206 可用）
- [ ] media_type:"text" 重试 gen_text 生效、media_id 省略
- [ ] failed 重试成功后 ready（无双行）

## T-043 媒体重试与失败降级

### 业务背景
AC-007-2：生成失败有明确出路，正文不被媒体连坐。

### 业务规则
1. 任何媒体 failed：original_text 保持可用（正文不连坐），仅对应媒体卡显示失败态+重试。
2. gen_text 失败（text.status=failed + #44）：lesson GET 带 error_code；retry=再 POST /points/{lp_id}/lesson/media `{media_type:"text"}`（enqueue gen_text，先清半截 content——**契约重试入口，非 /lessons/{id}/gen**——B19）。
3. job 连续 3 次失败不再自动退避，人工重试重置 runs=0。
4. 降级文案固定：「内容生成失败，可重试；不影响其他学习」。

### 技术动作
1. 文件：`jobs/queue.py`（重置 runs 接口）、points media 路由。

### 关联设计文档
- interaction-spec §5；AC-007-2；error-handling §3 AI 类/#44

### 边界
- —（承接 T-042）。

### 验收
- [ ] 媒体 failed 时正文仍可读
- [ ] gen_text 三败→人工重试→runs 归零→成功
- [ ] 重试不产生重复 lesson_media 行（同 lp+media_type 唯一）

## T-044 答疑 SSE（OUT_OF_KB_SCOPE）

### 业务背景
学习中向 AI 提问，仅限当前知识点所属库范围，越界走错误提示（suggestions 附建议库）。

### 业务规则
1. `GET /points/{lp_id}/qa`（SSE，契约 §5，**非 POST /lessons/{lp_id}/qa**——B2.9）：query `q:str`（**≤2000，非 500**——B17.9）；ai_conversation purpose=qa、ref_type='learning_point'、ref_id=lp_id。
2. 范围判定：先本地启发式——问题含当前 KP/LP 标题或 content 关键词→放行；不确定时由 AI 首 token 前分类（schema 前置一次非流式 classify：`{in_scope:boolean}`）。
3. out_of_scope → SSE `error{code:"OUT_OF_KB_SCOPE", message, suggestions:[{kb_id, name}]}`（契约 §5 字段级——B17.9；文案以 error-handling §2 #24 为准）；不落 assistant 越界内容。
4. in_scope → 流式 token → done 帧 `{conversation_id:int}`；transcript 截断规则同 T-022。
5. 并发：同 lp 仅一条 QA 流，第二个请求→409 `QA_CONCURRENT`(#48)（表内码，B13#11 扩表承接）。
6. 超时/失败 → SSE error `AI_UNAVAILABLE`(#21) + ErrorBanner 置位（session.aiDegraded）。

### 技术动作
1. 文件：`modules/points/qa.py`、`ai_core/prompts/qa.txt`。

### 关联设计文档
- interaction-spec §5；AC-008-2；error-handling §2/#24/§3；security §6

### 边界
- 通用 SSEChat 组件在 T-045。

### 验收
- [ ] 问当前小点内容→流式回答、done 帧含 conversation_id
- [ ] 问无关话题→error 帧 OUT_OF_KB_SCOPE 附 suggestions、无越界内容落库
- [ ] 双开第二流→409 #48；AI 全挂→AI_UNAVAILABLE+Banner

## T-045 通用对话/占位组件

### 业务背景
SSEChat（终结者式流式泡泡）与 AsyncPlaceholder（生成中占位）复用于 qa/check/诊断。

### 业务规则
1. `SSEChat.vue`：props {messages, onSend}；渲染 token 流（光标闪烁）、error 事件→InlineError+重试、done 收尾；发送中禁用输入；断线重连携带 Last-Event-ID（从帧 id 续，T-010 能力）。
2. `AsyncPlaceholder.vue`：骨架三种 variant（text/media/chat），超 3s 显示「AI 正在思考…」，≥10s 追加「可稍后刷新」+自动轮询回调位。
3. 无障碍：aria-live=polite 于流文本。
4. 知识区视觉：白底 `.k-card` 无动效（红线：内容区禁游戏化动效）。

### 技术动作
1. 文件：`components/common/{SSEChat,AsyncPlaceholder}.vue` + stories/单测（帧渲染）。

### 关联设计文档
- frontend §4；§5；constitution 一.6

### 边界
- 各业务页面组装它们。

### 验收
- [ ] mock 帧序列渲染顺序正确、error 不截断历史
- [ ] 内容区 class 无动画类（快照断言）

## T-046 学习页前端

### 业务背景
`/learn/:lpId` 页面主体（frontend §2 路由，B18；**非 /lesson/{lpId}**）。

### 业务规则
1. 进入调 GET /points/{lp_id}/lesson：text.status=pending→AsyncPlaceholder「原文生成中」（轮询 GET /jobs/{job_id}）；ready→四模式渲染（title/overview/points×heading+body+formula(code 块)+example/summary，知识区白底无动效）；failed→失败态+重试（POST media media_type:"text"，#44 文案）；**pending 态请求原文→#20 LESSON_NOT_GENERATED（第 2 轮 B6 回填，前端提示「原文生成中，请稍候」）**。
2. 媒体区：video/animation 卡片（lesson 响应 status 驱动：无 media→「生成 3D 讲解/动画」按钮 POST media；queued/running→进度条轮询 2s；ready→video 播放器（原生 video，进度上报喂 tracker/record；dislike 埋点 §6）；failed→重试）。
3. 进入学习页时写 **localStorage 单键 `last_lp_id`**（frontend §7 恢复位，AC-002-2 首页「继续上次学习」数据源）。
4. 底栏：「学完了」→ POST /points/{lp_id}/complete `{study_seconds}`（T-026）→ toast+跳今日清单下一 LP；「有疑问」→ QA 面板（SSEChat 组装，GET qa 流，范围错误按 T-044 展示）。
5. 离线：QA/媒体/生成按钮禁用带文案；**不缓存课件正文到 localStorage**（B19：frontend §7 正文缓存仅 SW 静态资源，动态 API 不做 localStorage 兜底）。

### 技术动作
1. 文件：`pages/Learn.vue`、`components/lesson/{ContentBlock,MediaCard,LearnDoneBar}.vue`。

### 关联设计文档
- frontend-design §2/§3.5/§7；interaction-spec §5

### 边界
- 检核入口按钮（跳 /check，学域不实现检）。

### 验收
- [ ] 四模式字段全渲染（含 formula/example）
- [ ] 学完→状态变待检（联动 T-026，UI chip 即时更新）
- [ ] QA 越界错误按组件规范提示
- [ ] last_lp_id 写入 localStorage；无课件正文 localStorage 缓存代码

## T-047 学域异常分支与单测

### 业务背景
AC-007/008/001-2 异常面。

### 业务规则
1. AC-007-1：正常生成媒体可用；AC-007-2：失败可重试。
2. AC-008-1：范围内答疑；AC-008-2：越界提示不误导。
3. AC-001-2：离线时 lesson 缓存可读、QA/媒体按钮禁用带文案。
4. 错误码单测（列全）：LP_NOT_FOUND #30 / INVALID_STATE_TRANSITION #29 / **LESSON_NOT_GENERATED #20** / QA_CONCURRENT #48 / OUT_OF_KB_SCOPE #24（SSE）/ AI_UNAVAILABLE #21 / **AI_TIMEOUT #22**（第 2 轮 B7 回填）/ VIDEO_GENERATION_FAILED #18 / ANIMATION_GENERATION_FAILED #19 / TEXT_GENERATION_FAILED #44。
5. 时长上报：video timeupdate 30s 采样喂 on_lp_completed 钩子参数（与 T-026 body `study_seconds` 联测）。

### 技术动作
1. 文件：`backend/tests/test_lesson.py`、`test_qa.py`；前端 `__tests__/lesson.spec.ts`（离线态）。

### 关联设计文档
- acceptance-criteria AC-007/008/001；error §2

### 边界
- —。

### 验收
- [ ] 每码≥1 断言；离线组件测试过

## T-048 学域红线自检

### 业务背景
学域交付门禁。

### 业务规则
1. 核查：GET lesson 幂等副作用在注册表①；媒体生成不阻塞正文（读路径无 await 媒体逻辑）；QA 越界不落越界正文；内容区无游戏化动效 class；密钥不入 prompt/日志。
2. 脚本+测试扩展。

### 技术动作
1. 文件：`scripts/check_constitution.py`（+段）、`test_constitution_lesson.py`。

### 关联设计文档
- constitution 一.6/一.16、二.5/二.7

### 边界
- 全局 T-902。

### 验收
- [ ] 0 命中；副作用注册表条目=清单（无未登记副作用）
