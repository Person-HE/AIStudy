# 05 · 检域（四模式检核 · 判定 · 回流）

> 出口：开检→作答→判定事务→状态回流/掌握；交付顺序第 4 位（④）。

## T-051 开检与模式选用

### 业务背景
待检小点进入检核，模式默认 AI 自动、用户可覆盖且进行中可切（R3/AC-010-1——B21 修正）；单 LP 单 session（契约 §6，B2.10）。

### 业务规则
1. `POST /points/{lp_id}/checks`（契约 §6，**单 lp 在路径、body `{mode?}`**——B2.10/B4）：校验 lp status=待检（复习检走 reviews 通道不走本端点）；非待检→422 `VALIDATION_ERROR`(#1，CHECK_STATUS_INVALID 复用 B13#12)。
2. mode 省略→ai_core purpose=judge（决策点⑤）按 LP 内容类型自动选（flows §6.1：概念类→费曼/苏格拉底、技能类→quiz、枯燥/低动机→game），响应 `mode_source:"ai"`；传 mode→用户覆盖，`mode_source:"user"`。
3. 互斥：同 lp 已有 status=running 会话→409 `CHECK_ALREADY_RUNNING`(#25，附 check_id 供续）。
4. 建 check_session：**status=running**（domain CHECK：running/finished/aborted，**无 in_progress**——B3.1）、judge_signals=NULL、mode_source 按来源；ai_conversation purpose=judge 记录对话。
5. **模式可切**（B21，frontend §3.6 覆盖入口；**契约 §6 例外条款=D7 回改背书**——第 2 轮 B8 修正）：同 lp 已有 running 会话且本次请求**带 mode 且与当前不同**→更新该 session 的 mode/mode_source="user"，返回同一 check_id（200，幂等更新、不新建、不报 409）；不带 mode 或 mode 相同的重复开检→409 #25。切换仅更新模式与来源，已产生的 transcript 不回滚（前端提示已答题保留）。
6. 已出分（finished）后不回改模式（边界）。

### 技术动作
1. 文件：`modules/check/{router,service}.py`、`ai_core/prompts/judge.txt`（会话分类段）。

### 关联设计文档
- interaction-spec §6；business-flows §6.1；architecture §4.2 决策点⑤；domain-model §2/§4；frontend §3.6

### 边界
- 作答通道 T-053；判定 T-054。

### 验收
- [ ] 待检 1 LP 开检 201；学习中 LP →422 #1
- [ ] 双开同 LP（不带 mode）→409 #25+可续 check_id
- [ ] running 中带新 mode 再请求→mode/mode_source 更新、同一 check_id、200
- [ ] auto 路由：概念 LP→feynman/socratic、技能→quiz（判定表单测）
- [ ] mode_source 正确（ai vs user）；session.status=running（非 in_progress）

## T-052 对话检 turns（socratic/feynman）

### 业务背景
对话类模式逐轮交互，AI 引导，作答信号实时返回。

### 业务规则
1. `POST /checks/{check_id}/turns`（SSE，契约 §6）：body `{content:str(1..2000)}`（**非 {message}**——B17 契约体）；ai_core purpose=judge 流式（模板按 mode：socratic=反问引导不直接给答案；feynman=要求复述后指出卡点）。
2. SSE 帧：token 流 → done `{turn_index:int, signals:{consistency:0..1, recall_completeness:0..1}}`（**契约 §6 done 帧字段**——B12 同构：本帧 signals 为实时信号，完整四字段判定在 complete）。
3. 引导层级：连续 2 轮用户答未命中关键词→第 3 轮自动 hint level+1（ai prompt 规则，同 session 内 AI 只能给 level≤当前+1；冷却参数来自 ops §2 常量表）。
4. 单 session 单在飞 turn：第二个 turns 请求→409 `CHECK_TURN_BUSY`(#49，表内码 B13#13)。
5. AI 失败：error 帧 AI_UNAVAILABLE(#21)，session 保持 running（可续）。
6. 对话记录：ai_conversation purpose=judge、ref_type='check'、ref_id=check_id 逐轮落库；signals 滚动更新到内存/会话缓存（complete 时聚合入 judge_signals.turns/latency_ms）。

### 技术动作
1. 文件：`modules/check/turns.py`；prompt judge 模板按 mode 分支。

### 关联设计文档
- interaction-spec §6；business-flows §6.2；error-handling §3/§4

### 边界
- /answers T-053。

### 验收
- [ ] SSE token 连续、done 帧含 turn_index+signals 两字段
- [ ] 连续未中触发 hint level+1（mock AI 两轮错）
- [ ] 双 turn 并发 409 #49；AI 挂→error 且 session 可续

## T-053 客观题/游戏作答通道

### 业务背景
quiz/game 的作答统一收口 POST /answers（契约 §6 逐题 JSON 通道）。

### 业务规则
1. `POST /checks/{check_id}/answers`（契约 §6）：body `{qid:str, answer_index:int}`（**非 {question_id, payload}**——B17.7）；201 `{check_id, qid, correct:bool, turn_index:int}`（correct=服务端比对 check_session.content 内判定键，供游戏即时反馈）。
2. 校验：session 必须 status=running 且 mode∈{quiz, game}（socratic/feynman 走 turns）；mode 不符→422 `VALIDATION_ERROR`(#1，CHECK_MODE_MISMATCH 复用 B13#14)；qid 不在已下发题集→422 #1；检不存在→404 `CHECK_NOT_FOUND`(#26)；aborted→409 `CHECK_ABORTED`(#27)。
3. 重复 qid 覆盖式幂等（以最后一次为准，不重复计分）。
4. 作答累计：追加到 **check_session.transcript JSON**（[{qid, answer_index, correct, turn_index}]——**复用设计已有列，删除自造 answers/score_draft 列**，B4）；不触发状态迁移（判定只在 complete）。
5. 判定键 answer_index 只存服务端 check_session.content，**不下发客户端**（契约 §6 注防作弊）。

### 技术动作
1. 文件：`modules/check/answers.py`。

### 关联设计文档
- interaction-spec §6；business-flows §6.1；domain-model §2 check_session

### 边界
- 游戏组件 T-057；判定 T-054。

### 验收
- [ ] 乱写 qid →422 #1；检不存在→404 #26
- [ ] 同题重答幂等不双计
- [ ] socratic mode 调 /answers →422 #1
- [ ] 响应 201 含 check_id/qid/correct/turn_index 四字段

## T-054 判定与状态迁移事务

### 业务背景
complete：AI 判定+信号落库+状态回流，唯一状态判定点（决策点⑥）。

### 业务规则
1. `POST /checks/{check_id}/complete`（契约 §6）：body `{final_answer?:str}`（对话类终局补充，入 transcript）。
2. 事务（tx 整体）内：
   a. 拉 session 全量 transcript（turns+answers）→ ai_core purpose=judge 结构化输出（**必须 schema**）：
      `{result:"mastered"|"not_mastered", judge_signals:{consistency:0..1, recall_completeness:0..1, turns:int, latency_ms:int}, judge_summary:str}`——**四字段+judge_summary（domain-model §2/契约 §6，B12）；无 suggested_status、无 missed_kps/evidence/confidence 旧结构**。
   b. 落 check_session.judge_signals（四字段 JSON）+ judge_summary + result（CHECK 枚举 mastered/not_mastered）+ status=finished + finished_at。
   c. 状态迁移：mastered→lp `update_lp_status(lp,'已掌握')` + `on_check_mastered(lp)` 钩子（T-071 复习排期、T-061 记录、checklist 级联 T-025——全部注册钩子各跑一次）；not_mastered→lp 回流 `未学`（AC-009-2，flows §6.2）。
   d. R2 无依据守卫：judge_signals 缺失/空→重试 1 次→仍缺→500 `JUDGE_SIGNAL_MISSING`(#28，**不写 result、不迁移**——无信号不得判过)。
   e. AI 输出不合 schema→自动重试 1 次→仍失败 502 `AI_OUTPUT_INVALID`(#23) 且不落判定（session 保持 running 可重 complete）。
3. 响应契约 §6：`{check_id, result, judge_signals, judge_summary, lp_status}`。
4. 幂等：session 已 finished→返回已有 result（200 不重放迁移/钩子，钩子幂等守卫）。
5. `GET /checks/{check_id}`（契约 §6——B19 补承接）：响应 `{check_id, lp_id, mode, mode_source, status, result?, judge_signals?, started_at, finished_at?}`；不存在→404 `CHECK_NOT_FOUND`(#26)。

### 技术动作
1. 文件：`modules/check/complete.py`、`core/hooks.py`（check hooks 注册表）。
2. 单测：判定三路径（AI 正常/#23/#28）+钩子只跑一次+GET 查询结构。

### 关联设计文档
- interaction-spec §6；business-flows §6.2；domain-model §2/§4；error-handling #23/#28

### 边界
- 复习建任务体在 T-071（此处只调钩子）。

### 验收
- [ ] mastered：LP→已掌握+钩子全跑一次；再 complete 200 不重跑
- [ ] not_mastered：LP→未学（回流断言）
- [ ] judge_signals 落库恰含四字段+judge_summary 非空
- [ ] signals 缺失→#28 且不写 result、session 仍 running
- [ ] schema 失败重试仍坏→#23 且不落判定

## T-055 中止与恢复

### 业务背景
AC-010-2：中止检核不留僵尸会话，可回待检续学。

### 业务规则
1. `POST /checks/{check_id}/abort`：status=running→aborted（记 finished_at 语义时间戳）；**同事务 lp 检中→待检**（flows §2 唯一边——检仅从待检开启，无 from_status 列/多来源场景，B4）；不判定不落 result/judge_signals。
2. aborted 后同 lp 可重开（互斥检查只看 running）。
3. 前端离开页面前 confirm；aborted 会话保留原样供审计（**无扫尾 job**——B19：自造 cleanup_aborted_stale 删除，ops §3 无此任务类型；aborted 行不占互斥）。
4. 错误：检不存在→404 `CHECK_NOT_FOUND`(#26)；已 finished/aborted 再 abort→409 `CHECK_NOT_RUNNING`(#50，表内码 B13#15)。

### 技术动作
1. 文件：`modules/check/abort.py`。

### 关联设计文档
- interaction-spec §6；AC-010-2；business-flows §2；domain-model §2/§4

### 边界
- —。

### 验收
- [ ] abort→status=aborted、LP 回待检（同事务断言）
- [ ] 已 finished 再 abort→409 #50；重开无互斥冲突
- [ ] 无 cleanup_aborted_stale 任务注册（ops §3 枚举一致）

## T-056 检页壳与模式组件

### 业务背景
`/check/:lpId` 页（frontend §2）：模式壳（顶栏进度/计时）+ 四模式视图组件。

### 业务规则
1. 从计划/记录「去检核」带 **单 lp** 进入（路由 /check/:lpId）；开检 POST /points/{lp_id}/checks→按 mode 渲染：
   - `QuizMode`：题面+选项（开检响应 content.questions），逐题 POST answers（{qid, answer_index}），correct 即时反馈。
   - `SocraticMode`：SSEChat 组装（turns 流，done 帧 signals）。
   - `FeynmanMode`：文本复述框+「讲完了」提交→AI 卡点。
   - `GameMode`：MiniGame 组件（T-057，game_type=quiz_fruit/match 由 content.game_type 决定）。
2. 顶栏：mode chip——**「你选择的模式 ▾ 可改」**（mode_source=user 时，R3 覆盖入口，B21；切换按 T-051 rule 5 更新 session）；否则「AI 为你选择：{mode}」；abort 按钮、离线态禁用开检。
3. complete→结果页：mastered=徽章彩带（动效可）、not_mastered=回流说明+「重新学」CTA（跳 /learn/{lpId}）；展示 judge_signals/judge_summary 依据小字（R2 可视化）。
4. CHECK_ALREADY_RUNNING(#25)→确认续入进行中会话（同一 check_id）。

### 技术动作
1. 文件：`pages/Check.vue`、`components/check/{ModeShell,QuizMode,SocraticMode,FeynmanMode,ResultPanel}.vue`。

### 关联设计文档
- frontend-design §2/§3.6；business-flows §6.1；interaction-spec §6

### 边界
- 游戏卡 T-057（game 模式引用）。

### 验收
- [ ] 四模式可达且 mode 与 response 一致；mode chip 可切（user 覆盖生效）
- [ ] abort 后确认回待检并退出
- [ ] 未中回流 CTA 真跳对应 LP 的 /learn 页
- [ ] 结果页展示 judge_summary

## T-057 知识化微游戏组件

### 业务背景
quiz_fruit/match 两游戏复用为 game/match 模式载体，考核知识内核。

### 业务规则
1. `MiniGame.vue` 外壳 + 两实现（game_type 按开检 content.game_type）：`quiz_fruit`（选项=摘果子，题面即小点问题，选中果子=POST answers {qid, answer_index}）、`match`（概念-解释配对游戏化，配对题转为选择 answer_index）。
2. **知识内核约束**：题目/选项全部来自开检下发题集（check_session.content，AI 生成），禁无关装饰题；error 渲染走 EmptyState 不硬编码。
3. 视觉：入场微动效可用（非内容区），得分反馈 300ms 级；无积分货币（红线不给学习加游戏化数值激励——仅对错反馈）。
4. 复用位：检域 game 模式用；监测拉回（T-086）复用同一组件、payload 协议见契约 §9。

### 技术动作
1. 文件：`components/minigame/{MiniGame,QuizFruit,MatchPair}.vue`。

### 关联设计文档
- frontend §4；constitution 一.6/一.7

### 边界
- 监测接入在 T-086。

### 验收
- [ ] 题集外 qid 被前端预拦截+后端 422 #1（T-053 联测）
- [ ] 无学习内容外的装饰题面
- [ ] 快照：内容区无持续动画类

## T-058 检域异常分支与单测

### 业务背景
AC-009/010 异常面与 R2。

### 业务规则
1. AC-009-1：正常判过→已掌握；AC-009-2：未过→未学回流+重新学 CTA。
2. AC-010-1：进行中互斥；AC-010-2：中止恢复待检。
3. R2：无 evidence→不判过（T-054 已实现，集成断言）。
4. 错误码（列全）：CHECK_ALREADY_RUNNING #25 / CHECK_NOT_FOUND #26 / CHECK_ABORTED #27 / JUDGE_SIGNAL_MISSING #28 / INVALID_STATE_TRANSITION #29 / VALIDATION_ERROR #1 / CHECK_TURN_BUSY #49 / CHECK_NOT_RUNNING #50 / AI_OUTPUT_INVALID #23 / AI_UNAVAILABLE #21。
5. judge_signals JSON 落库字段级断言：**恰含 consistency/recall_completeness/turns/latency_ms 四字段** + judge_summary 非空（B12）。

### 技术动作
1. 文件：`backend/tests/test_check.py`、`test_judge.py`；前端 `__tests__/check.spec.ts`。

### 关联设计文档
- acceptance-criteria AC-009/010；contract §6；error §2

### 边界
- —。

### 验收
- [ ] 每码≥1 断言；R2 断言在
- [ ] 事务回滚：complete 中途钩子抛错→状态不半迁（回滚到 running 前快照）

## T-059 检域红线自检

### 业务背景
检域交付门禁。

### 业务规则
1. 核查：判定必经 schema+judge_summary 可查；迁移仅 T-054 白名单路径；judge_signals 四字段缺失不 mastered（prompt+schema+#28 三重）；四模式无积分/排行榜/货币数值；hint 冷却来自常量表非可配。
2. 脚本+测试扩展。

### 技术动作
1. 文件：`scripts/check_constitution.py`（+段）、`test_constitution_check.py`。

### 关联设计文档
- constitution 一.7/一.15、二.11

### 边界
- 全局 T-902。

### 验收
- [ ] 0 命中；judge prompt 含「必须输出 judge_signals 四字段与 judge_summary」断言
