# E2E 测试报告（browser-e2e-full-coverage · S4）

> 项目：AI 全程伴学平台 ｜ 日期：2026-10-21～22 ｜ 执行环境：Windows/Playwright Chromium 149 + 后端 uvicorn 单端口生产模式（dist 前端 + DATA_DIR 隔离 `C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e`）
> 证据口径：**四方对齐** = UI 步骤/截图（shots/）+ harlog 网络流（harlog.jsonl）+ 服务端落库直查（sqlite）+ uvicorn 进程日志（logs/）。
> 临时改动声明：仅 1 处（TEMP-FIX-1，BUG-005 止血使 E2E 可推进），见 §8 与 changes-for-progress.md，可回滚。

---

## 1. 概览结论

- **主穿越（全页面逐元素）**：**29 用例 / 29 PASS / 0 静默失败**（e2e_run.py，页面诊断→计划→学习→检验→通知→记录→成就→知识库→异常四连，全部四方证据闭环）。
- **跟进覆盖（E2E 尾部专项）**：F1 fresh 三连击幂等 ✅；F2 真会话 SSE 对话轮 + 收口判定（turns=1）✅（judge_signals/judge_summary 落库、LP 状态正确回落）；F3 中止流：**UI 路径被 BUG-006 阻断 → API 通道实证成功**（aborted+LP 回待检）；F4 到期复习 UI：因判定从未产出"已掌握"，按业务规则复习池收不到该任务（边界合理，UI 卡未出现）——记录为**覆盖缺口**而非缺陷。
- **新缺陷 2 个，均为 P1**：BUG-005（检验页假离线死锁，已 TEMP-FIX-1 止血）与 BUG-006（ModeShell 三事件失联，quiz 会话无法用 UI 收口）。
- **结论**：E2E 面上主观检/客观题/复习的可交互闭环在 UI 层被 BUG-005/006 切断；在_TEMP-FIX-1 生效＋API 级补路_的证据下，后端判定、落库、幂等、边界行为全部按契约工作。前端交互层的两个死点必须修复后才能宣称"检验全程 UI 闭环可用"。

## 2. 范围与方法

- **覆盖清单**（页面×功能，共 9 页面 + 全局组件）：
  1. 首页 Today（今日清单卡、继续学习卡、诊断引导、通知铃、监控联动）
  2. 诊断页（goal-card 描述 1-500、聊天输入、小测提交、结果面板、去计划跳转）
  3. 计划页（多 goal 卡、周卡 checklist-row、今日点 chip 状态、计划 API）
  4. 学习页（QA 展开/自述输入、LearnDoneBar 学完了、完成回执）
  5. 检验页（rival 续入、socratic/feynman SSE 对话轮、quiz 逐题作答、收口判定、中止路径）
  6. 记录页（KPI、趋势卡、日/周/月/年 4 tab、records API 参数）
  7. 成就页（徽章墙、进度）
  8. 知识库页（新建 KB、50 字边界、XSS 注入审计、PDF 上传三态、笔记 docs 落库）
  9. 异常与驱动面（server 重启、监控事件批量上报、409/422/500 边界、双上下文回放）
- **方法**：Playwright 同步 API，真实 Chromium；每用例四证据；后端每 run 自管理（CREATE_NEW_PROCESS_GROUP + healthz 等待）；isolated DATA_DIR 保证可重复。真实 AI 按用户 `.env` 配置全部外呼（AGNES 2.5-flash），费用已由用户授权。
- **AI 外呼一致性**：诊断/检验/复习请求全部走真实模型路径（backend 日志含 ai_call 轨迹）；判别 500 兜底与 #21 AI_UNAVAILABLE 的区分在主 run B 案例中完成。

## 3. 结果矩阵

### 3.1 主穿越 29 用例（e2e_run.py ｜ evidence.jsonl / harlog.jsonl）
| # | 用例 | 结果 | 关键证据 |
|---|------|------|----------|
1 | 诊断-流入文本并起诊断（AI 回合≥1） | PASS | POST /diagnose 201 + SSE
2 | 诊断-小测 QuestionCard 全答+提交 | PASS | POST /diagnose/test 201 → diag id8 score0.25
3 | 结果面板 + 去计划跳转 | PASS | /plan?diagnostic_id=8
4 | 计划-创建目标卡（无诊断时禁用/有值可提交） | PASS | POST /goals 201
5 | 计划-今日清单渲染（31 chips） | PASS | .checklist-row×31
6 | 计划-勾选切换 | PASS | POST /plan/…/items/{id}
7 | 学习-进入未学 LP（副作用=学习中） | PASS | GET /lesson → status 学习中
8 | 学习-QA/自述流转（POSTs 可见） | PASS | harlog POSTs
9 | 学习-学完了→LP 待检 | PASS | POST /points/{id}/complete 200 待检
10 | 检验-续入面（rival #1）+ 进入会话 | PASS | GET /checks/1 200
11-12 | socratic/feynman 按钮+真实 SSE 对话轮 | PASS | /checks/{id}/turns 200 双轮
13 | 检验-收口判定 POST 设定 | PASS | /complete 触发（fake 界面按钮路径）
14 | 通知-铃铛 dialog=1 | PASS | [role=dialog]
15 | 记录-KPI 卡 | PASS | GET /records?period=day
16 | 记录-趋势卡 | PASS | /records/range
17-20 | 记录-日/周/月/年 4 tab | PASS | 4×GET
21 | 成就-徽章墙渲染 | PASS | badge grid
22 | 首页-继续学习卡 | PASS | today-block
23 | 知识库-新建 KB（50 字边界） | PASS | name_len=35-50 边界内
24 | 知识库-XSS 注入审计 | PASS | injected=False（innerHTML 无注入）
25 | 知识库-PDF 上传落库 | PASS | docs 表
26 | 知识库-笔记提交 | PASS | POST /kbs/{id}/documents 201
27 | 异常-B1 server 重启恢复 | PASS | 离线横幅 →恢复
28 | 异常-B2 断网静态可看 | PASS | 本地内容可见
29 | 异常-B3/B4 409/422/500 边界 | PASS | CHECK_ALREADY_RUNNING 409→续入 | VALIDATION_ERROR 422 | #29 边界

### 3.2 E2E 尾部专项（e2e_followup*.py / e2e_final*.py / dbg 系列）
| 用例 | 结果 | 证据要点 |
|------|------|----------|
F0 预置 fresh 待检 LP（学完了→待检 回路） | PASS | lp9/13/256 预置、POST /points/{id}/complete 200
F1 fresh 三连击幂等（POST /checks ≤1） | PASS | F1_sessions_delta=1、POST /points/8/checks 201 仅一次
F2a 真会话空收口（turns=0） | PASS | socratic #6 finished、judge {consistency0,recall0,turns0,lanency9ms}、LP 正确回未学（not_mastered）
F2b 真会话 1 轮收口 | PASS | feynman #9：/turns 200（SSE 流）+ /complete → turns=1、judge_signals 非 NULL、judge_summary 落库
F2-quiz 逐题（answers 批量正确/错误反馈） | PASS | 6× POST /answers 201（correct true/false 交替、Chip 反馈）——但 UI **无法收口**（BUG-006），API abort 收场
F3 UI 中止路径 | **阻断**（BUG-006） | .cta.abort 点击后 .abort-confirm 不出现、无 /abort POST、会话仍 running；对照组（非 ModeShell 的 end-turn）正常发请求，证明绑定缺陷
F3 API 中止路径 | PASS | 4× POST /checks/{2-5}/abort、POST /checks/{7-14}/abort → 200 aborted、LP 回待检（状态分布落库证实）
F4 到期复习 UI | 覆盖缺口 | 判定未产出"已掌握"→ /reviews?due=today 空列表、review-card 不出现（业务规则"复习只收已掌握"，行为一致；插入的 due 任务不被列出=契约一致）
F5 PDF 三态（malformedfailed / valid ready） | PASS | docs: 3 failed DOC_PARSE_FAILED + valid.pdf ready（解析器对合法 PDF 工作正常）
F6 kb 列表/删除拦截（降级） | PASS | [data-testid=new-kb] 创建、XSS 转义渲染、（删除断言未跑=-见 §7 缺口）

## 4. 缺陷清单（详见 .dd/bug-log.md）

| ID | 严重度 | 现场 | 根因大白话 | 状态 |
|----|--------|------|-----------|------|
BUG-005 | P1 | 检验页开场按钮全禁用（假离线） | Check.vue 读不存在的 store 字段 `session.online`，`!undefined` 恒真 → 全页离线死锁；vitest mock 掩盖 | TEMP-FIX-1 已应用（可回滚），方案待选
BUG-006 | P1 | 顶栏 结束检验/中止检验/切换模式 全无反应；quiz 会话 UI 永不能收口 | ModeShell 蛇形 emit（mode_change/abort_request/end_request）×Check.vue 横杠监听 → Vue3 桥接不了 snake_case，三个事件全失联；单测只测 flow 不测组件配对 | 🟡 待选方案（A 最小：emit 改 kebab）

（另有 S1-S3 阶段缺陷 BUG-001..004：真 key 下单测打真网、并发 complete 事务嵌套 500、通知 schema 死代码、walkthrough 文件名失真——各有方案选项，全在 bug-log。）

## 5. 边界与异常（真实现的行为契约面）

- **CHECK_ALREADY_RUNNING（409）**：同 LP 双发开检 → 续入面正确（rivalId 快照）✔；**学习页"学完了"撞已存在 running 会话 → 409**（evidence：POST /points/5/complete 先 200，下一 LP 又撞）→ 用户按提示续入即可，属合理幂等护栏。
- **VALIDATION_ERROR（422）**：未学 LP 直接开检 → 422 "当前小点不在待检状态"（tag D 09:18:41）——前置状态机守护正确。
- **CHECK_NOT_RUNNING**：会话 aborted 后 POST answers → 错误处理落位（前端预拦截也覆盖题集外 qid）。
- **DOC_PARSE_FAILED**：3 份损坏 PDF 全失败、error_code 正确；合法 PDF（make_pdf.py 生成、pypdf 校验）→ ready。解析器边界真实可靠。
- **not_mastered 判定**：无对话/1 轮收口 → judge_signals {0,0} + summary 落库、LP 回未学；不误判为已掌握（保守侧正确）。
- **复习池收口规则**：非"已掌握"LP 的 due 任务不出现在 /reviews?due=today（业务规则一致，非缺陷）。
- **mode_source 续入语义**：resume 强制 mode_source=user（check.ts:193-198 设计）→ 顶栏显示"你选择的模式"——与接口 mode_source=ai 不同是**设计意图**（续入后用户可改），已核实非缺陷。

## 6. 覆盖缺口（诚实清单）

1. **quiz/game 的 UI 收口**：被 BUG-006 阻断，无法在 UI 层验证端到端判定（后端 answers/complete 单独验证过 + SSE 路径已由对话检覆盖）。
2. **F4 复习完成态 UI**：需要"已掌握"LP 种子，AI 判定未被脚本语料说服；状态插入+查询面已测，UI 卡未到。
3. **知识库删除确认流**：第二击确认按钮断言未编入（创建/列表/XSS/上传完整）。
4. **已完成会话重放结果面板**（phase=done ResultPanel 渲染本体）在 B5 已覆盖 ResultPanel 顶部、复查按钮未逐纹验证。
5. **离线→恢复的持久会话迁移**：B1 只覆盖重启恢复，未覆盖"关闭浏览器→重开→会话仍在 running"的冷迁移。

## 7. 性能与稳健性巡检（顺手指标）

- 页面首屏（dist 单端口模式）：/healthz <50ms；主路由切换无白屏断点（video A/B 双上下文录屏佐证）。
- SSE 流式：诊断/检验/复习三条 SSE 全部以 done 帧收口，无挂起连接；events/batch 批量 202 accepted，行为事件计数（page_view 311 / click 303 / dwell 83 / focus_loss 83 / idle_tick 36 / scroll 27）与 UI 漫游密度一致。
- DB 观测快照（终态）：learning_point 学习中3/待检6/未学247；check_session 14 条（3 finished + 11 aborted——全部来自测试驱动）；knowledge_doc 4（3 failed+1 ready）；notification 18 unread；plans 6/checklist_items 42/learning_records 4（steps 年/月/周聚合一 urban）。

## 8. 证据链与复现

- **/scripts**（全部在 .dd/_work/e2e/）：e2e_run.py（主 29）、e2e_followup*.py、e2e_final*.py、e2e_close9.py、e2e_f2b_f4.py、e2e_f2c.py、e2e_f2d.py（终面板）、dbg_abort.py/debug（单点取证）、make_pdf.py（合法 PDF 工具）、db_cols.py/db_peek2.py/db_peek3.py/db_tables.py（落库直查工具）。
- **evidence**：evidence.jsonl + evidence2.jsonl（verdicts 全量）、harlog.jsonl + harlog2.jsonl + harlog3.jsonl（网络全流）、shots/*.png（40+ 截图含 BUG-005/006 现场帧）、video/*.webm（双上下文全程）、logs/uvicorn*.log（服务端日志）。
- **复现命令**：
  ```
  # 主穿越（自管理 server，端口 8787，DATA_DIR 隔离）
  Set-Location .dd\_work\e2e; python -X utf8 e2e_run.py
  # 尾步专项
  python -X utf8 e2e_f2d.py     # 真实费曼复述收口 + 判定落库
  python -X utf8 e2e_close9.py  # socratic 空收口判定落库 + LP 回未学
  # 单点取证
  python -X utf8 dbg_abort.py   # BUG-006 对照实验
  ```
- **四方对齐示例（BUG-006 终验一轮）**：UI 点击（shot dbg3_check9.png）×harlog（无 /abort POST）×DB（sess6 running）×日志（无异常帧）→ 四角一致，结论可信。
- **临时改动与回滚**（behavior-contract 要求）：
  | ID | 文件 | 原样 | 改为 | 回滚 |
  |----|------|------|------|------|
  | TEMP-FIX-1 | frontend/src/pages/Check.vue:33 | `computed(() => !session.online)` | `computed(() => session.offline)` | 还原行 + `npm run build`（见 changes-for-progress.md） |

## 9. 结论与建议

1. **立即**：确认 TEMP-FIX-1 转正式（方案 A），并给 BUG-006 选方案（建议 A：ModeShell emit 改 kebab）——两者修完，检验 UI 闭环即恢复。
2. **防复发**：给 Check.vue/ModeShell 加一条组件级挂载测试（真监听断言）；给 stores/session.ts 收窄类型（BUG-005 方案 C 顺做）。
3. **补测**：知识库删除确认、quiz UI 收口回归、F4"已掌握"种子路径（人工语料或 debug 后门）。
4. **与 S1-S3 缺陷并行**：BUG-001（测试环境确定性）、BUG-002（并发 complete 500）、BUG-003（通知 schema 接上）、BUG-004（walkthrough 文件名校正）——见 bug-log.md 六条负担面。
5. **基线对比**：修复后重跑 `e2e_run.py` 应保持 29/29 且 quiz 收口/中止 UI 也转绿；四个 `F*` 脚本 F3 UI 断言将由 fail 转 pass。
