# 任务阶段校验报告（stage=tasks）

- 校验模块：doc-dd-validator（L1 形式校验 + L2 语义评审）
- 校验轮次：任务阶段第 2 轮（第 1 轮报告已保留为 `validation-report-r1.md`，本轮按最新设计包重新裁定）
- 校验对象：`.dd/tasks/`（plan.md + 01~11 + 99 共 13 份任务文档，88 个任务）
- 上游权威：需求四件套 + 设计包（其中 interaction-spec / business-flows / error-handling / ops-design / frontend-design 含 D1~D6 任务阶段回改，**待重新签字**）
- 校验时间：2026-10-18

---

## 结论

# 🔴 阻断（共 8 项：B1~B8）

**不能进入实现阶段。** 第 1 轮 27 项阻断中的 23 项已修复闭合，4 项修复不彻底/遗留（B1/B2/B4/B8）。本轮 8 项中 4 项高危（GET /jobs 无实现归属、T-073 幂等自相矛盾、T-026 幂等发明 200 超契约、T-095 加戏页残留），按现有任务文本实现将产生**零抛出点死码（T-903 必失败）、验收断言自相矛盾、或状态机违规被 200 掩盖**。

另：**流程风险（非独立 B 项）**——D1~D6 设计回改（错误码 1~50 扩表、level_thresholds 表、GET /goals、focus.intervention_id、last_lp_id、/admin/health）已落盘但标注「待重新签字」；本轮 B6/B7/B8 若采纳设计回改方案，将新增 D7。🔴 解除前置 = 8 个 B 项修复 + D1~D6（+D7）全部完成签字。

---

## 一、L1 形式校验结果

| 检查项 | 判定 | 证据 |
|---|---|---|
| 文件存在性 / 登记 | 🟢 通过 | 13 份任务文档实际存在；`REGISTRY.md:41-47` 已登记（第 1 轮 B24 闭合） |
| 章节完整性（每任务 6 段） | 🟢 通过 | 88/88 任务均含 `业务背景 / 业务规则 / 技术动作 / 关联设计文档 / 边界 / 验收` 全 6 段（逐任务核对，0 缺失） |
| ID 连续性 | 🟢 通过 | T-001~014(14)、021~030(10)、031~038(8)、041~048(8)、051~059(9)、061~066(6)、071~076(6)、081~088(8)、091~095(5)、101~107(7)、111(1)、901~906(6)＝88，无缺号无重复（逐文件任务头计数复核 14+10+8+8+9+6+6+8+5+7+1+6=88） |
| 模糊词扫描 | 🟢 通过（0 实质命中） | 全量正则扫描 0 实质命中（残留命中均为「非 X」式删除标注如 `03:164`「非 plan_kp」、`05:14`「无 in_progress」，属修复痕迹非待补语义） |
| 任务粒度 | 🟢 通过 | `plan.md:160` 已改「粒度 100~300 行」（对齐 `l2.md:36`，第 1 轮 B26 闭合） |
| 表格/ID 格式 | 🟢 通过 | 未发现表格内未转义管道符、断列 |

> L1 结论：形式层全绿。**本轮阻断全部来自 L2 语义层。**

---

## 二、L2 语义评审结果（按 stage=tasks 标尺）

| 维度 | 结果 |
|---|---|
| 漏（设计 → 任务承接） | 🔴 1 个契约端点（GET /jobs/{job_id}）无实现任务（消费方≠实现方）；#42 零抛出点 |
| 加戏（任务 → 设计溯源） | 🔴 /notifications 全页 + 设置页残留（B18/B19 修复不彻底）；T-026 幂等 200、T-051 模式切换 200 均超契约发明 |
| 曲解（上游原话 ↔ 任务表述） | 🔴 T-004 状态机边数 8≠9（漏计 abort 边）；/plans 路由笔误 2 处 |
| 矛盾（文档内 / 文档间） | 🔴 T-073 rule 5 与同任务验收、error-handling #33 码表三方矛盾；#20 与 #30 场景重复致 #20 死码；#22 与 §3 降级清单吞码致 #22 死码 |
| 业务规则可执行性（AI 还要问人吗） | 🟢 通过（第 1 轮 B27 六处开放语句已全部定死） |
| 任务粒度（标尺 100~300 行） | 🟢 通过（第 1 轮 B26 已闭合） |

---

## 三、第 1 轮阻断复核结果（27 → 23 闭合 / 4 遗留）

| 第 1 轮 B | 复核结论 |
|---|---|
| B1 四端点零承接 | ⚠️ 部分闭合：GET /checks/{check_id}→T-054:104 ✓、DELETE /push/subscriptions/{id}→T-093 ✓、DELETE /data/records→T-107 ✓、首页→T-111 ✓；**GET /jobs/{job_id} 仍无实现任务 → 本轮 B1** |
| B2 路径/方法 14 处 | ✅ 闭合（/diagnostics*、GET /today、PATCH /checklist-items/{id}、media_type、单 lp 开检、monitoring/focus、POST /push/test、库级 expand 等全部对齐契约） |
| B3 DB CHECK 3 组 | ✅ 闭合（check_session running、review_task pending/due_at、事件 8 类=domain:180） |
| B4 字段/表 7 类 | ✅ 闭合（无 target_minutes/over_budget/plan_kp/answers/score_draft/from_status/已衰减） |
| B5 事件 8 类+meta 白名单 | ✅ 闭合（meta 仅 {intervention_id, correct, game_type}、page_path 必填） |
| B6 失焦契约 §9 | ✅ 闭合（trigger/duration_ms/page_path→action/game） |
| B7 阈值三方互斥 | ✅ 闭合（idle≥3min hint、≥5min 或 switch_tab 强介入=ops §2） |
| B8 决策点②⑧ | ✅ 闭合（T-022 决策点②、T-082/086 决策点⑧ AI 出题入 game 字段） |
| B9 九档基线 | ✅ 闭合（T-071:13=ops §2 九档封顶 30d） |
| B10 复习判定主体 | ✅ 闭合（AI 判 kept/decayed、judge_signals 四字段、ai_adjust 0.5~2.0） |
| B11 养成常量 | ✅ 闭合（exp 两源/三属性/8 徽章/D2 阈值表） |
| B12 judge_signals | ✅ 闭合（四字段+judge_summary+#28 降级） |
| B13 24 自造码+HTTP 状态 | ✅ 闭合（45~50 扩表均有抛出点：#45 T-024、#46 T-031、#47 T-033、#48 T-044、#49 T-052、#50 T-055；#20/#22 死码→本轮 B6/B7） |
| B14 上传三源 | ✅ 闭合（PDF/笔记/链接） |
| B15 首页承接 | ✅ 闭合（T-111、AC-002-1/2 断言、last_lp_id=D5） |
| B16 记录周期字段 | ✅ 闭合（day/week/month/year、五字段+status_snapshot、GET /records/range=T-065=契约 §7） |
| B17 字段级 13 类 | ✅ 闭合（limit/offset、confirm、settings {key}、media_type 含 text、q≤2000 等） |
| B18 路由 | ⚠️ 大部分闭合（/diagnose、/plan、/knowledge、/learn、/achieve 对齐）；**/notifications 全页+设置页残留 → 本轮 B4** |
| B19 契约外端点 | ✅ 闭合（9 端点删除或回改设计：GET /goals→D3 契约 §3） |
| B20 D3/push | ✅ 闭合（每分钟 tick、10:00/20:00+到期即时+≤4 条、disabled_at 静默降级） |
| B21 模式可切 | ⚠️ 任务侧已实现（T-051:15 200 更新），**契约 §6 未回改例外 → 本轮 B8** |
| B22 admin/ai-stats | ✅ 闭合（days 默认 7、契约 §12 字段） |
| B23 AC 编号 | ✅ 闭合（AC-003-1/2、AC-005-1/2、AC-006-1/2 与 acceptance-criteria 原文一致） |
| B24 REGISTRY 登记 | ✅ 闭合 |
| B25 ops 冻结参数 | ✅ 闭合（≤200ms/≤200ms/≤10s、export_* 枚举、purge 04:00） |
| B26 粒度 | ✅ 闭合（100~300 行） |
| B27 开放语句 6 处 | ✅ 闭合 |

---

## 四、阻断项清单

### B1（问题类型：L2-漏 + 正确性 · 契约端点无实现归属）

- **哪里不对**：`interaction-spec.md:60` 已签字契约端点 `GET /jobs/{job_id}`（响应 `{job_id, type, status, progress:0..1, error_code?}`，不存在→404 `JOB_NOT_FOUND`）在任务包中**无任何路由实现任务**：`plan.md:156` 自查声称「GET /jobs/{job_id}→T-032/042」，但 `03-knowledge-domain.md:45`（T-032）与 `04-learning-domain.md:44`（T-042）仅为前端**轮询消费方**（「统一轮询 GET /jobs/{job_id}」）；`01-scaffold.md:194-217`（T-008 jobs worker 骨架）仅有 `jobs/{queue,worker,types}.py` 与 worker 循环（queue.py enqueue/claim、worker.py asyncio 循环），**无任何 HTTP 路由注册**。全 88 任务 grep `GET /jobs` 仅得消费方 4 处（03:45、03:125、04:44、04:145），路由实现 0 处。→ `JOB_NOT_FOUND #42` 在任务包中**零抛出点**，`99-hardening.md:65`（T-903 rule 1.b）「每码 grep 有至少一处抛出点——无 → 死码报告」必失败；`plan.md:156` 自查「契约 54 端点全覆盖」对 GET /jobs 为假阳性。
- **怎么改**：在 T-008（或新增任务）补 `GET /jobs/{job_id}` 路由实现：读 `job_task` 行，按契约 §5 响应体返回；不存在→404 `JOB_NOT_FOUND`(#42)；`plan.md §4/§5` 映射改指实现任务（现指消费方 T-032/042）。
- **关联标识符**：`GET /jobs/{job_id}`、`JOB_NOT_FOUND #42`、`job_task`、`progress`、`error_code`
- **关联文档**：`01-scaffold.md T-008`、`plan.md §4/§5:156`、`99-hardening.md T-903:65`、`interaction-spec.md §5:60`
- **对应需求条目**：PRD §4.4/§5.1；AC-006-1/AC-007-1；constitution 一.13
- **参考严重度**：高

### B2（问题类型：L2-矛盾 · T-073 幂等规则三方打架）

- **哪里不对**：`07-review-domain.md:72`（T-073 rule 5）「幂等：task 已 done→**200 返回既有记录**（#33 保留为 409 语义码——error-handling 表：重复提交→`REVIEW_TASK_ALREADY_DONE`(#33)）」——同句内先声明 200 幂等、又括注 #33 为 409；与同任务验收 `07:89`「重复 complete→**409 #33**；不存在→404 #32」直接矛盾；与 `error-handling.md:51`（#33 HTTP=**409**「重复提交完成」）矛盾。契约 §8 未定义幂等语义，错误码表 #33 明确 409。实现者无法确定取 200 还是 409，两个验收断言必有一失败。
- **怎么改**：`07:72` rule 5 删除「200 返回既有记录」句，统一为「重复提交→409 `REVIEW_TASK_ALREADY_DONE`(#33)（error-handling §2 表）」；验收 `07:89` 保持 409 不变。
- **关联标识符**：`REVIEW_TASK_ALREADY_DONE #33`、`review_task.status=done`、幂等、409
- **关联文档**：`07-review-domain.md T-073:72/:89`、`error-handling.md §2:51`、`interaction-spec.md §8`
- **对应需求条目**：AC-014-2；constitution 一.9（错误码表为唯一权威）
- **参考严重度**：高

### B3（问题类型：L2-加戏 + 曲解 · T-026 complete 幂等发明 200 超契约）

- **哪里不对**：`02-ding-domain.md:158-159`（T-026 rule 2/3）：① status=未学→「先隐式转 学习中 再转 待检（同 tx，两条白名单边）」——契约 §5（`interaction-spec.md:57`）`POST /points/{lp_id}/complete` 定义为「**学习中→待检**」单一迁移，未学状态调用属非法迁移→409 `INVALID_STATE_TRANSITION`；任务发明两跳隐式迁移绕过状态机校验，且 constitution 一.16「唯一隐式状态迁移」清单已被 GET lesson 首访（未学→学习中）占用，complete 非清单内条目。② status∈{待检, 检中, 已掌握, 需复习}→「幂等返回当前状态（**200**，不报错——客户端刷新场景）」——契约 §5 明确「非法迁移→**409** `INVALID_STATE_TRANSITION`」，检中/已掌握/需复习调 complete 均为非法迁移（domain-model §4 白名单无这些边）；任务发明 200 幂等掩盖状态机违规，破坏 `domain-model.md:289`「其余迁移一律非法：data 层 `update_lp_status()` 校验白名单，非法即抛 `INVALID_STATE_TRANSITION`」的设计约束。
- **怎么改**：二选一——(a) 任务对齐契约（本报告建议）：rule 2/3 删除，status≠学习中一律 409 `INVALID_STATE_TRANSITION`(#29)（客户端刷新场景由 GET lesson 幂等副作用清单承接，complete 无需幂等）；(b) 确需 200 幂等语义，先走 doc-dd-fix 回改 `interaction-spec §5:57` complete 行补「幂等例外：已终态返回当前状态」，并同步更新 constitution 一.16 清单，签字后回填任务。
- **关联标识符**：`POST /points/{lp_id}/complete`、`INVALID_STATE_TRANSITION #29`、`update_lp_status`、白名单迁移、constitution 一.16
- **关联文档**：`02-ding-domain.md T-026:157-159`、`interaction-spec.md §5:57`、`domain-model.md §4:280-291`、`constitution.md 一.16`
- **对应需求条目**：AC-001-1；PRD §5.1；constitution 一.13/一.16
- **参考严重度**：高

### B4（问题类型：L2-加戏 · T-095 加戏页残留 + 路由笔误）

- **哪里不对**：`frontend-design.md:14-25 §2` 十条路由为 `/ /diagnose /plan /knowledge /knowledge/:kbId /learn/:lpId /check/:lpId /records /review /achieve`，**无 /notifications、无 /settings**；`01-scaffold.md:250`（T-010）「路由表 10 条（frontend §2）先渲染占位组件」与 `11-home-domain.md:16`（T-111）「铃铛**非独立路由**——B22 消息为首页入口」内部矛盾。但 `09-notifications-domain.md:119`（T-095 rule 3）仍保留「`/notifications` 全页：按 status=unread|read|all tab 过滤分页」、`:124` 技术动作仍写 `pages/Notifications.vue`、`:121` rule 5 仍写「设置页 push_enabled toggle」——第 1 轮 B18/B19 已裁定删除加戏页，修复方仅删了「全部已读」按钮（`:119` 已注明无）但保留全页与设置页，属**修复不彻底**。另路由字符串笔误 2 处：`09:118`「decompose→**/plans**」与 `07-review-domain.md:125`「CTA **/plans**」——frontend §2 页面路由为 `/plan`（`/plans` 是 API 路径见 `02:131`，页面与 API 两层不同）。
- **怎么改**：① `09:119` rule 3 与 `:124` `pages/Notifications.vue` 删除，通知列表改铃铛下拉内 tab 过滤（非路由组件，对齐 T-111:16「非独立路由」）；② `09:121` rule 5「设置页」删除，push_enabled toggle 并入铃铛下拉设置入口或首页角标区（§2 无设置页）；③ `09:118`、`07:125` 两处 `/plans`→`/plan`。
- **关联标识符**：`/notifications`、`/settings`、`pages/Notifications.vue`、`/plan`、`/plans`、T-010、T-111
- **关联文档**：`09-notifications-domain.md T-095:119/:121/:124`、`07-review-domain.md T-076:125`、`01-scaffold.md T-010:250`、`11-home-domain.md T-111:16`、`frontend-design.md §2:14-25`
- **对应需求条目**：PRD §5.1~§6.4；constitution 一.15（设计没写的页面不得发明）
- **参考严重度**：高

### B5（问题类型：L2-曲解 · T-004 状态机白名单边数 8≠9）

- **哪里不对**：`01-scaffold.md:95`（T-004 rule 4）「白名单迁移表（domain-model §4 的 **8 条边**+自环 decayed 保持）」与 `:109` 验收「迁移表单测 **8 边**+非法边全覆盖」——`domain-model.md:282-287 §4` 状态机矩阵实为 **9 条 ✅ 边**：①未学→学习中、②学习中→待检、③待检→检中、④检中→未学（判未掌握回流）、⑤**检中→待检（abort 中止，设计增补 AC-010-2，domain-model:290）**、⑥检中→已掌握、⑦已掌握→需复习、⑧需复习→学习中、⑨需复习→已掌握。漏计的第 9 边为设计增补 abort 边——按 8 边实现 `update_lp_status` 会拒绝检中→待检，`05-checking-domain.md:138`（T-055 abort→同事务 lp 检中→待检）与 AC-010-2 必失败。decayed「需复习→需复习」为矩阵对角「—」（自环保持，非 ✅ 边），不计入边数。
- **怎么改**：`01:95` 与 `01:109` 两处「8」改为「9」；单测断言补检中→待检（abort）边用例。
- **关联标识符**：`update_lp_status`、`INVALID_STATE_TRANSITION`、`检中→待检`、abort、AC-010-2、domain-model §4
- **关联文档**：`01-scaffold.md T-004:95/:109`、`domain-model.md §4:280-290`、`05-checking-domain.md T-055`
- **对应需求条目**：AC-010-2；PRD §5.1；constitution 一.1
- **参考严重度**：中

### B6（问题类型：L2-矛盾/死码 · #20 LESSON_NOT_FOUND 与 #30 场景重复）

- **哪里不对**：`error-handling.md:38`（#20 `LESSON_NOT_FOUND` 404「小点不存在」）与 `:48`（#30 `LP_NOT_FOUND` 404「小点不存在」）**场景描述完全重复**（同 HTTP 404、同「小点不存在」）；任务包全 88 任务 grep `LESSON_NOT_FOUND` **0 命中**（全部使用 #30），#20 在任务包中**零抛出点**，`99-hardening.md:65`（T-903）「每码至少一处抛出点，无 → 死码报告」必失败。设计侧两码语义重叠（lesson 聚合 vs learning_point 行同指一个实体的两种视图），任务侧按唯一实体只接 #30 是合理选择，冲突根源在设计码表——属设计内部矛盾，**需先回改设计**。
- **怎么改**：**先回改设计**——`error-handling.md §2` 二选一：(a) 删除 #20 行并将 21~50 前移重编号为 20~49（T-903 基线同步改 1~49，波及面大）；(b) 保留 #20 但改独立语义（如 `LESSON_NOT_GENERATED` 404「原文尚未生成，先点重试」对应 text.status=pending 场景）并回填 T-041/T-046 抛出点。本报告建议 (b)（避免重编号波及全表引用）。任务侧暂不改，待设计回改签字后回填。
- **关联标识符**：`LESSON_NOT_FOUND #20`、`LP_NOT_FOUND #30`、T-903、`error-handling §2`
- **关联文档**：`error-handling.md §2:38/:48`、`99-hardening.md T-903`、`04-learning-domain.md`（如选 (b) 需回填）
- **对应需求条目**：constitution 一.9（错误码表唯一权威）/一.16（码不重复占用）
- **参考严重度**：中

### B7（问题类型：L2-矛盾/死码 · #22 AI_TIMEOUT 被 §3 降级清单吞码）

- **哪里不对**：`error-handling.md:40`（#22 `AI_TIMEOUT` 504「单轮 LLM 超时」，重试=是）与 `:74` §3 降级清单「云端 API 不可达/**超时** → 重试 1 次 → 熔断 60s → 返回 **AI_UNAVAILABLE**」**自相矛盾**——§3 把超时归入 #21 `AI_UNAVAILABLE`；`01-scaffold.md:172`（T-007 rule 2）「超时/重试…失败→**AI_UNAVAILABLE（503）**」按 §3 实现，全 88 任务 grep `AI_TIMEOUT` **0 命中**（仅 `10:119` admin/ai-stats 聚合展示提到三码名），#22 零抛出点，T-903:65 必失败。设计内部两行打架导致任务侧只能二选一，选了 §3 就丢 #22。
- **怎么改**：**先回改设计**——`error-handling.md §2:40` 与 `§3:74` 统一口径二选一：(a) 删除 #22，21~50 前移重编号（同 B6 建议避免）；(b) 保留 #22 并改 §3 行「云端 API 不可达/超时 → 重试 1 次 → 熔断 60s → **单轮超时返回 AI_TIMEOUT(#22)、不可达/熔断返回 AI_UNAVAILABLE(#21)**」（超时与不可达分流两码），随后回填 T-007 rule 2：超时→#22、不可达/熔断→#21。本报告建议 (b)（#22 在 ops §4 超时矩阵、frontend §3.5 首字延迟、admin/ai-stats 聚合均有引用位，分流语义更精确）。
- **关联标识符**：`AI_TIMEOUT #22`、`AI_UNAVAILABLE #21`、`error-handling §3/§4`、T-007、T-903
- **关联文档**：`error-handling.md §2:40/§3:74`、`01-scaffold.md T-007:172`、`99-hardening.md T-903`、`10-dataops-domain.md T-1003`
- **对应需求条目**：constitution 二.1/二.3；AC-003-2；PRD §6.6
- **参考严重度**：中

### B8（问题类型：L2-加戏 + 需回改设计 · T-051 模式可切 200 无契约背书）

- **哪里不对**：`05-checking-domain.md:15`（T-051 rule 5）「同 lp 已有 running 会话且本次请求**带 mode 且与当前不同**→更新该 session 的 mode/mode_source=\"user\"，返回同一 check_id（**200**，幂等更新、不新建、不报 409）」——`interaction-spec.md:68 §6` `POST /points/{lp_id}/checks` 响应明确「前一检 running→**409 `CHECK_ALREADY_RUNNING`**」，**无「带不同 mode 例外」条款**；`frontend-design.md:65 §3.6`「你选择的模式 ▾ 可改（R3 覆盖入口）」支持产品意图（mode 可切是已签字的 R3 语义），但契约 §6 未同步回改例外——任务在设计回改前先行实现例外，属任务层发明语义（对比 D4 修复模式：先回改 `interaction-spec §9` focus.intervention_id 再回填任务）。
- **怎么改**：**先回改设计**——`interaction-spec.md §6:68` 开检行响应补例外条款：「带 `mode` 且与当前 running 会话 mode 不同→更新该 session 的 mode/mode_source=\"user\"，返回同一 check_id（200 幂等更新）；不带 mode 或 mode 相同→409 `CHECK_ALREADY_RUNNING`」；随后 T-051 rule 5 保留并标注「契约 §6 例外（D7 回改）」。禁止在契约回改前按任务文本实现。
- **关联标识符**：`POST /points/{lp_id}/checks`、`CHECK_ALREADY_RUNNING #25`、`mode`、`mode_source`、R3、frontend §3.6
- **关联文档**：`05-checking-domain.md T-051:15`、`interaction-spec.md §6:68`、`frontend-design.md §3.6:65`、`domain-model.md §2 check_session`
- **对应需求条目**：AC-010-1；PRD §4.3；constitution 一.13
- **参考严重度**：中

---

## 五、结论与下一步

1. **本阶段不可通过**：8 个 B 项全部需修复，其中 B1~B4 属于「照做会写错/会跑崩/验收必失败」的高危项。
2. **下一步**：由修复技能（doc-dd-repair / doc-dd-fix）按本报告逐项处置——**B1/B2/B3/B4/B5 任务侧直接改；B6/B7/B8 先回改设计（可合并为 D7：#20 语义调整、#22 分流、契约 §6 模式例外）再回填任务；D1~D6+D7 全部完成后重新签字**；禁止在任务层单方面发明。
3. **修复后必须重跑本技能复检**（第 3 轮，阶段门禁），复检通过并把 `REGISTRY.md` 任务阶段置 🟢 后，方可进入实现阶段。

---

## 六、附录 A：第 3 轮复检清单（修复后逐项打勾）

| # | 复检项 | 关联 B |
|---|---|---|
| A1 | GET /jobs/{job_id} 有实现任务且 #42 有抛出点；plan §5 映射指实现任务 | B1 |
| A2 | T-073 rule 5=409 #33，与验收/码表一致，无 200 幂等句 | B2 |
| A3 | T-026 status≠学习中→409 #29（或契约已回改例外且一.16 清单已更新） | B3 |
| A4 | 无 /notifications 全页、无设置页；铃铛下拉含 tab 过滤与 push toggle；/plans→/plan 两处 | B4 |
| A5 | T-004 两处「9 条边」；单测含检中→待检（abort）用例 | B5 |
| A6 | #20 有独立语义+抛出点（或已重编号且 T-903 基线同步） | B6 |
| A7 | #22 超时分流有抛出点（或已重编号）；T-007 rule 2 分流 #22/#21 | B7 |
| A8 | 契约 §6 含模式切换例外条款（D7 签字）；T-051 rule 5 标注依赖回改 | B8 |
| A9 | D1~D6（+D7）全部重新签字（REGISTRY 设计阶段状态=已签字） | 流程 |
| A10 | T-903 基线与最终码表一致，0 死码 0 表外码 | B1/B6/B7 |

---

## 七、附录 B：本轮校验方法与口径

- **L1**：逐任务解析标题与 6 段结构（88/88 无缺失）；ID 连续性与逐文件任务头计数比对；模糊词全量正则扫描（0 实质命中）；表格完整性目检。
- **L2**：
  - 端点承接矩阵：interaction-spec 54 端点 × `.dd/tasks/*.md` 全文检索（区分「实现任务」与「轮询消费方」——B1 根因）；
  - 错误码抛出点扫描：error-handling 1~50 × 任务中全部码名 grep（#42/#20/#22 零命中→死码）；
  - DB CHECK 枚举比对：domain-model §2 字段/CHECK × 任务列名/枚举值；
  - 常量与规则：ops §2/§3/§5/§6/§7、business-flows §7.1/§8/§9.1 冻结值 × 任务常量段；
  - AC 承接：acceptance-criteria AC-001~016 × 任务验收段引用；
  - 状态机矩阵比对：domain-model §4 ✅ 边 × T-004 白名单边数；
  - 第 1 轮复核：validation-report-r1.md B1~B27 逐项对照当前任务文本。
- **口径**：设计包为唯一事实来源；任务与设计冲突一律判任务侧；任务先行发明需回改设计者标注「先回改设计再回填任务」；设计回改标注「待重新签字」是必须在结论明示的流程风险，不计入 B 项计数但影响 🔴 解除前提。
