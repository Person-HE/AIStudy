# 02 · 定域（诊断 + 目标拆解 + 计划）

> 出口：诊断 → AI 拆解 → 今日清单可用；交付顺序第 1 位（architecture §6 ①）。

## T-021 诊断 service 与路由

### 业务背景
用户进入应用先做对话式诊断：AI 追问澄清目标 → 出测试题 → 水平评估，产出 diagnostic_result 供拆解引用（flows §3 全流程）。

### 业务规则
1. `POST /api/v1/diagnostics`：body `{goal_text:str(1..1000)}`；空/纯空白→400 `DIAGNOSIS_INPUT_INSUFFICIENT`(#6，表单级拦截)；非空但模糊（AC-003-2）→ 正常建会话不报错。成功 201 `{session_id:str, first_question:str}`：session_id=新 uuid；first_question 由 ai_core 决策点① 依据 goal_text 生成。
2. 会话记录：ai_conversation 逐条落 role=assistant/user + content（≤2000 字符超长截断存 hash+尾部），purpose=diagnose、session_id=该会话、ref_type='diagnosis'、ref_id=0（会话期占位，complete 时同事务绑定 diagnostic_result.id——见 T-022）。
3. `POST /diagnostics/{session_id}/turns`（SSE）：body `{content:str(1..2000)}`；ai_core 决策点① 对话评估。分支：AI 认为目标模糊→追问澄清，done 帧 `kind:"question"`（不生成路线，AC-003-2）；澄清充分→done 帧 `kind:"test_ready"` + test 题（≤10 题 `{qid, stem, options:[str]}`，AI 生成，无本地组卷）。
4. `POST /diagnostics/{session_id}/complete`：body `{test_answers:[{qid, answer}]}`；仅会话已到 test_ready 可提交，否则 409 `DIAGNOSIS_NOT_READY`(#7)；ai_core 决策点② 评分+水平评估（schema 必带，见 T-022）→ 响应 `{diagnostic_id:int, level_assess:str, score:float(0..1), advice:str}`。
5. `GET /diagnostics/latest`：返回最近一次完成的 diagnostic_result；无→404 `DIAGNOSTIC_NOT_FOUND`(#8)。
6. 无 start 幂等语义：每次 POST /diagnostics 新建会话；前端持有 session_id，SSE 断线重试沿用原 session_id 续 turns（frontend §3.2 重试复测同会话）。
7. 全部路由 data 层强制 user_id；错误码按契约 §2 与 error-handling §2。

### 技术动作
1. 文件：`modules/diagnostics/{router,service,schema}.py`。
2. `SSEChat` 帧格式复用 T-007/T-010 的 token/done/error。

### 关联设计文档
- interaction-spec §2；business-flows §3；architecture §4.2（决策点①②）

### 边界
- 不写拆解 job（T-023）；不建 goal；不落 diagnostic_result 行（T-022 complete 事务）。

### 验收
- [ ] goal_text 空串 POST /diagnostics → 400 #6，非空→201 带 first_question
- [ ] 模糊目标（如"我想学点东西"）→ turns 返回追问（done kind=question），不产生 goal/path（AC-003-2）
- [ ] 澄清充分 → done kind=test_ready 附 ≤10 题
- [ ] 未 test_ready 就 complete → 409 #7
- [ ] GET latest 无记录 → 404 #8

## T-022 诊断落库与决策点②（水平评估）

### 业务背景
诊断对话与结果按 domain-model §2 落库；complete 时由 AI 决策点② 产出水平评估（level_assess/score/advice）。

### 业务规则
1. 表字段严格按 domain-model §2 diagnostic_result：id/user_id/goal_text/dialogue/test_answers/level_assess/score(0..1)/advice/created_at/deleted_at——**无 status、无 index、无 final_score、无 0~100 分**（B4 修正）。
2. 落库时序：会话期不建 diagnostic_result 行（对话全量在 ai_conversation，ref_id=0 占位）；complete 事务（tx）内：建 diagnostic_result 行（goal_text=会话起点 goal_text、dialogue=全量对话 JSON 快照、test_answers=提交作答、level_assess/score/advice=决策点② 输出），并把该 session 的 ai_conversation.ref_id 更新为新行 id（同 tx 绑定，会话期占位清除）。
3. **AI 决策点② 承接**（B8）：ai_core purpose=diagnose，schema `{level_assess:str, score:float(0..1), advice:str}`——**必须带 schema**；JSON 解析失败自动重试 1 次→仍失败 502 `AI_OUTPUT_INVALID`(#23) 且**不落 diagnostic_result 行**（对话保留，用户可重试 complete）。
4. 会话完成态判定：该 session 已绑定 diagnostic_result（ref_id>0）即完成；重复 complete 同 session→幂等返回已存在结果（200，不新建行）。
5. 中途断线：会话留在 ai_conversation；前端沿用 session_id 续 turns（无 status 列，完成态按 rule 4 判定）。

### 技术动作
1. 文件：同 T-021（service 内）；单测：截断、事务回滚、幂等、决策点② 失败路径。

### 关联设计文档
- domain-model §2 diagnostic_result/ai_conversation；interaction-spec §2；business-flows §3/§10 决策点②

### 边界
- 不涉及 plans/checklist/goal。

### 验收
- [ ] 10000 字对话截断落库无异常（hash+尾部）
- [ ] complete 中途抛错→无 diagnostic_result 行、ref_id 仍 0（事务回滚断言）
- [ ] 二次 complete 返回已存在结果（幂等 200，不新建行）
- [ ] 决策点② schema 失败重试仍坏→502 #23 且 0 行残留、对话保留

## T-023 decompose 拆解任务

### 业务背景
goal → learning path → plan(checklist+KP+LP) 全 AI 生成，异步 job；同步为目标自动创建专属 KnowledgeBase（flows §3）。

### 业务规则
1. 入口：`POST /goals`（T-024）成功后 `enqueue('decompose',{goal_id})`；返回 201 含 job_id。
2. worker 内事务（tx 整体）：
   a. ai_core purpose=decompose（决策点③），schema：`{kp_list:[{kp_title, lp_list:[{lp_title, est_minutes}]}]}`，AI 忽略 est_minutes（R1：按 3/5/10 默认节奏取 3）。
   b. 校验：KP≥1、每 KP 下 LP≥1；每 LP est_minutes∈[3,10]（domain-model est_minutes CHECK 3..10）；0 KP 或 0 LP → job failed（DECOMPOSE_FAILED #11），事务回滚不落半截数据。
   c. 落 learning_path（kp_order 按 AI 顺序）、plan（week_start=本周一）、checklist_item（日清单）、knowledge_point（**挂目标专属 KB**，kb_id=POST /goals 同步创建的库——flows §3）、learning_point（status=未学）、关联表 **checklist_item_lp**（domain-model §2，**非 plan_kp**；周一..周日平铺）。
   d. **拆解完成守卫（#46）**：若某 lp est_minutes>10 或 kp 仍可拆→ai_core 强制继续拆（浓缩重试 1 次）；仍不达标→job failed + `DECOMPOSE_NOT_ATOMIC`(#10)。
3. job 失败（连错 3 次退避后终态 failed）→ 契约 §3 `GET /goals/{id}` 的 `decompose.status=failed` + error_code（#10/#11）——**decompose 状态由 job_task 推导**（goal 表无 decompose_status 列，B4 修正）：type=decompose 且 payload.goal_id 匹配的最新 job，pending/running/done→pending/running/ready、failed→failed。
4. 防重：同 goal 已有 pending/running decompose job 时重复 enqueue 不产生双 path（事务内先查后写，复用原 job_id）。
5. 守卫时序：decompose 未 ready 前 `GET /today` 对该目标返回空列表+decompose.status（契约 §3 注，T-025 实现）。

### 技术动作
1. 文件：`jobs/tasks/decompose.py`、`ai_core/prompts/decompose.txt`、goals router 触发。
2. 单测：schema 校验、守卫、失败退避、状态推导、防重。

### 关联设计文档
- business-flows §3；interaction-spec §3；architecture §4.2 决策点③；domain-model §2/§3

### 边界
- 不做 refine（T-024）；不碰学习状态。

### 验收
- [ ] mock AI：1 KP/1 LP 合法产物全表落库（含目标专属 KB、checklist_item_lp 关联）
- [ ] AI 返回 0 KP → job failed #11、事务回滚 0 行残留、goal 保留
- [ ] est_minutes>10 且浓缩重试仍超 → job failed #10
- [ ] 同 goal 重复 enqueue 不产生双 path（复用原 job）
- [ ] GET /goals/{id} 的 decompose.status 随 job 状态正确推导（pending→running→ready/failed）

## T-024 goals API

### 业务背景
目标创建、列表/详情查询（含拆解进度推导）、拆更细（refine）。

### 业务规则
1. `POST /goals`：body 契约 §3 `{description:str(1..500), source_text:str, diagnostic_id:int}`（**无 title、无 target_minutes**——B4/B17.2 修正）；同步创建目标专属 KB（name="目标：{description 前 30 字}"，flows §3）并 enqueue decompose；active 目标数超配额→400 `GOAL_LIMIT`(#45，quota=50)；diagnostic_id 无效→404 `DIAGNOSTIC_NOT_FOUND`(#8)；201 `{goal_id, job_id, kb_id}`。
2. `GET /goals`：query `status:"active"|"done"|"archived"|"all"`（默认 active）→ `{items:[{goal_id, description, status, kb_id, decompose:{status}}]}`（decompose 按 T-023 rule 3 由 job_task 推导；契约 §3 列表端点）。
3. `GET /goals/{goal_id}`：`{goal_id, description, status, kb_id, decompose:{status, error_code?}, path?:{path_id, kp_order}, plans?:[{plan_id, week_start}]}`；不存在→404 `GOAL_NOT_FOUND`(#9)。
4. `POST /goals/{goal_id}/refine`：body 契约 `{target_depth:"learning_point"}`（**无 refine_kp_id**——B17.2）；同 job 重拆（enqueue decompose 全树重拆，flows §3 AC-004-2）；守卫：该 goal 下任何 LP status≠未学→409 `INVALID_STATE_TRANSITION`(#29，REFINE_LOCKED 复用此码 B13#3)；202 `{job_id}`。
5. `DELETE /goals`：**契约 §3 无此端点，删除该规则**（B19 同类顺带发现；goal 软删/归档 API 不在 v1 契约内，如需后续走 doc-dd-fix 补契约再实现）。
6. 错误汇总：GOAL_NOT_FOUND #9 / GOAL_LIMIT #45 / INVALID_STATE_TRANSITION #29 / DIAGNOSTIC_NOT_FOUND #8 / VALIDATION_ERROR #1。

### 技术动作
1. 文件：`modules/goals/{router,service,schema}.py`。

### 关联设计文档
- interaction-spec §3；domain-model §2；business-flows §3；AC-004

### 边界
- 不写 checklist PATCH（T-025）；不实现归档/删除 API。

### 验收
- [ ] 同名 goal 允许（无唯一约束）；第 51 个 active goal →400 #45
- [ ] goal 下有 status≠未学 的 LP → refine 409 #29
- [ ] GET /goals 列表按 status 过滤正确、decompose 状态推导正确
- [ ] refine 返回 202 {job_id} 且重拆完成后 LP 树更新

## T-025 计划查询与日清单 API

### 业务背景
today 视图与 checklist 手动勾选（学习入口）。

### 业务规则
1. `GET /today`（契约 §3，**非 /plans/today**——B2.5）：`{date:str, items:[{checklist_item_id:int, done:bool, points:[{lp_id:int, title:str, est_minutes:int(3..10), status:enum, kb_id:int}]}]}`；item 按 checklist_item 顺序、points 按 checklist_item_lp 关联顺序（**非 plan_kp**——B4）；decompose 未 ready 的目标→该目标空列表+decompose.status（契约 §3 注）。
2. `GET /plans`：query `week:str('YYYY-Www')` → `{items:[{plan_id, path_id, week_start, checklist_count}]}`（契约 §3）。
3. `PATCH /checklist-items/{id}`（**非 /checklist/{id}**——B2.6）：body `{done:bool}`；幂等；不存在→404 `RESOURCE_NOT_FOUND`(#2，CHECKLIST_NOT_FOUND 复用 B13#4)；done 翻转时调 `on_checklist_changed()` 钩子（T-062 填充，本任务空实现占位）。**无 checklist 锁**（CHECKLIST_LOCKED 无设计场景，删除——B13#5；plan 表无完成锁概念）。
4. checklist 与 KP 级联：KP 全部 LP→已掌握时对应 checklist item 自动 done（T-054 判定事务内调同一钩子）。
5. 契约 /today 响应无 session_today 计数等附加字段，严格按契约五字段输出。

### 技术动作
1. 文件：`modules/plans/{router,service,schema}.py`。

### 关联设计文档
- interaction-spec §3；business-flows §1/§3；domain-model §2 checklist_item_lp

### 边界
- 不建 plan（T-023 产物）。

### 验收
- [ ] today 按当日切片返回，跨日不串（单测固定 now）
- [ ] PATCH 幂等：连发两次 done=true 计数+1（不+2）
- [ ] PATCH 不存在 id →404 #2
- [ ] 无 plan 时 today 返回空 items（200，非 404）；decompose 未 ready 目标带 decompose.status

## T-026 points/complete（学习中→待检）

### 业务背景
「学完」侧效应：未学/学习中 → 待检 的唯一入口。

### 业务规则
1. `POST /points/{lp_id}/complete`（契约 §5）：body `{study_seconds:int}`；当前 status=学习中 → tx 内 `update_lp_status(lp_id,'待检')` + 学习时长汇总（learning_record upsert 钩子 `on_lp_completed(lp_id, minutes)`，T-061 填充）。
2. status≠学习中 → 一律 409 `INVALID_STATE_TRANSITION`(#29)（契约 §5「非法迁移→409」；第 2 轮 B3 修正：删隐式两跳迁移与 200 幂等——constitution 一.16 隐式迁移清单仅 GET lesson 首访条目，complete 非清单内；客户端刷新场景由 GET lesson 幂等副作用承接）。
3. 实际学习时长以 body study_seconds 为准（缺省=est_minutes×60）。

### 技术动作
1. 文件：`modules/points/{router,service}.py`（points 查询在 T-034，本任务只做 complete）。

### 关联设计文档
- interaction-spec §5；domain-model §2/§4；constitution 一.13/一.16；business-flows §1

### 边界
- 不判定（判定在 T-054）。

### 验收
- [ ] 学习中 complete → 待检
- [ ] 未学/待检/检中/已掌握/需复习 complete → 409 #29（状态不变）
- [ ] 非法反向（已掌握→待检）不发生（complete 不触碰已掌握）

## T-027 诊断页前端

### 业务背景
`/diagnose` 页面（frontend §2/§3.2）：目标输入→对话澄清→测试题→结果。

### 业务规则
1. 布局：左=对话流（SSE 流式气泡），右=目标输入卡+进度（frontend §3.2）。前端状态机 `idle→chatting→test→done`。
2. 流程：用户输入 goal_text 提交→POST /diagnostics（空输入表单级提示 #6）→收 first_question 渲染；此后每轮用户输入→POST /diagnostics/{session_id}/turns（SSE）；done kind=question→继续对话（AI 追问澄清，AC-003-2）；done kind=test_ready→渲染测试题列表→提交 POST complete→done 页。
3. done 页：展示 level_assess/score/advice（等级评估大字+建议）+CTA「生成我的计划」（跳 `/plan`，goal 创建表单预填 diagnostic_id——frontend §3.2）。
4. SSE error → 空态+「重试」按钮（复测沿用同一 session_id）。
5. 离线→发起按钮禁用+OfflineBanner 文案（AC-001-2）。

### 技术动作
1. 文件：`pages/Diagnose.vue`、`components/diagnosis/{QuestionCard,ChatBubble}.vue`。

### 关联设计文档
- frontend-design §2/§3.2；interaction-spec §2

### 边界
- 不做计划生成调用（T-028 表单提交，本页只跳转传参）。

### 验收
- [ ] 空输入提交→表单级提示不发请求；非空→对话流开始
- [ ] 模糊目标→追问轮次≥1 且不跳转（AC-003-2）
- [ ] 澄清后出测试题→提交→done 页展示 level_assess/score/advice
- [ ] SSE error 显示可重试空态（沿用原 session_id）
- [ ] CTA 带 diagnostic_id 到 /plan 页

## T-028 计划页前端

### 业务背景
`/plan` 页面（frontend §2/§3.3）：创建/查看目标、拆解占位、today 清单。

### 业务规则
1. 无 goal → 创建表单（**description 1..500 / source_text / diagnostic_id 预填**，无 title/target_minutes——契约 §3）；提交→POST /goals。
2. decompose.status∈{pending,running} → 骨架屏+「AI 拆解中」，前端 3s 轮询 GET /goals/{id} 至 ready/failed（≤60s 超时转 failed 展示，frontend §3.3）。
3. failed → EmptyState+「重试」CTA→POST /goals/{id}/refine `{target_depth:"learning_point"}`（重拆，AC-004-2）；**无 over_budget 提示机制**（设计无此字段/文案，删除——B4/B19）。
4. ready → 目标卡片（GET /goals 列表）+plan 周视（GET /plans?week）+checklist 勾选（PATCH /checklist-items/{id}）+LP 列表（跳 `/learn/{lpId}`——frontend §2 路由）。
5. 今日段置顶（GET /today），已完成勾灰。

### 技术动作
1. 文件：`pages/Plan.vue`、`components/plans/{GoalCreateCard,ChecklistRow,DecomposePlaceholder}.vue`。

### 关联设计文档
- frontend-design §2/§3.3；interaction-spec §3；AC-004

### 边界
- 不做诊断（T-027）。

### 验收
- [ ] pending 轮询到 ready 后无需刷新整页出卡片
- [ ] failed 可 refine 重试且不产生第二个 goal
- [ ] 勾选 PATCH 成功后本地态同步、失败回滚并 toast
- [ ] 创建表单字段=契约三字段（description/source_text/diagnostic_id）

## T-029 定域异常分支与单测

### 业务背景
PRD AC-003/004 异常面全覆盖（AC 编号-内容严格按 acceptance-criteria 原文——B23.1 修正）。

### 业务规则
1. AC-003-1（正常诊断生成基线）：goal_text→对话→测试→complete 产出 diagnostic_result（level_assess/score/advice 齐全）集成测试。
2. AC-003-2（AI 追问澄清）：模糊目标→追问轮次≥1、不产生 goal/path；空/纯空白输入→400 #6 表单级拦截（不建会话）。
3. AC-004-1（正常极致细拆）：mock AI→KP/LP 树全落库、est_minutes∈[3,10]、checklist_item_lp 关联齐全。
4. AC-004-2（拆更细）：POST /goals/{id}/refine→202 job→重拆完成 LP 树更新（T-024/028 联调）。
5. 实现性验收（无 AC 编号，不误挂）：拆解超时→job 退避 3 次→failed 状态可见（T-023）；0 KP/0 LP→job failed 事务回滚 0 行残留。
6. 单测覆盖定域全量错误码（**列全，B27⑤**）：`DIAGNOSIS_INPUT_INSUFFICIENT`(#6)/`DIAGNOSIS_NOT_READY`(#7)/`DIAGNOSTIC_NOT_FOUND`(#8)/`GOAL_NOT_FOUND`(#9)/`DECOMPOSE_NOT_ATOMIC`(#10)/`DECOMPOSE_FAILED`(#11)/`GOAL_LIMIT`(#45)/`INVALID_STATE_TRANSITION`(#29)/`AI_OUTPUT_INVALID`(#23)/`AI_UNAVAILABLE`(#21)/`VALIDATION_ERROR`(#1)。
7. 测试均用 TestClient+内存库，mock ai_core transport。

### 技术动作
1. 文件：`backend/tests/test_diagnostics.py`、`test_goals.py`、`test_decompose.py`。

### 关联设计文档
- acceptance-criteria AC-003/004；error-handling §2/§5

### 边界
- 不测前端 E2E（hardening 走查）。

### 验收
- [ ] 上列 11 码各至少 1 断言
- [ ] 事务回滚断言：decompose 失败后 0 行残留
- [ ] AC-003-2 追问澄清集成测试通过（模糊目标不产生 goal）

## T-030 定域红线自检

### 业务背景
交付门禁：定域触碰的红线核查。

### 业务规则
1. 核查项：AI 决策点①②③ 带 schema、评估/判定类 schema 失败不落业务数据；无密钥入库；租户恒 LOCAL；checklist PATCH 幂等；无 `ERROR_001` 式命名（错误码枚举=表序号名）。
2. 用 `scripts/check_constitution.py` 扩展定域规则段，跑通 0 命中。

### 技术动作
1. 文件：`scripts/check_constitution.py`（追加 rules）+ `backend/tests/test_constitution_ding.py`。

### 关联设计文档
- constitution 一/二

### 边界
- 全局终检在 T-902（不重复）。

### 验收
- [ ] 检查脚本过；测试断言 6 条核查项
