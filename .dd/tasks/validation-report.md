# 任务阶段校验报告（第 3 轮 · 干净复检）

> 技能：doc-dd-validator · stage=tasks · 第 3 轮全量 L1+L2 独立复检
> 评审对象：`.dd/tasks/`（plan.md + 01~11 + 99-hardening，共 13 文件、88 任务）
> 上游权威：需求四件套 + 设计包（含 D1~D7 任务阶段回改，**待重新签字**）
> 评审时间：2026-10-18
> 前序报告：第 1 轮 `validation-report-r1.md`（🔴 27 项）、第 2 轮 `validation-report-r2.md`（🔴 8 项 B1~B8）

---

## 一、结论

**🟢 通过**（可进入实现阶段，前置：设计包 D1~D7 重新签字——流程风险，非文档缺陷，不计入 B 项）

- 第 2 轮 8 项阻断（B1~B8）经修复后全部闭合，本轮复检 L1+L2 全绿，0 新增 B 项。
- 设计包 D1~D7（错误码扩表、阈值表、GET /goals、focus.intervention_id、last_lp_id、/admin/health、#20/#22 语义与 §6 模式例外）已落盘且与任务一致，但标注「待重新签字」——**进入实现前必须由需求方/架构师完成设计包重新签字**（同设计阶段签字门禁）。

---

## 二、L1 形式校验

| 检查项 | 结果 | 证据 |
|---|---|---|
| 文件存在性 | ✅ | 13 文件全在（plan + 01~11 + 99） |
| 章节完整性 | ✅ | 88 任务六段（业务背景/业务规则/技术动作/关联设计文档/边界/验收）100% 齐全 |
| ID 连续性 | ✅ | T-001~T-906 共 88 个，域内连续无重复（域间跳号为设计编号方案，与 plan.md:14-27 计数表逐行一致） |
| 模糊词扫描 | ✅ | "待定/TBD/若干/适当/合理/大概/友好/等相关" 0 实质命中 |
| 任务粒度 | ✅ | 100~300 行/任务（前轮已核，本轮抽核一致） |
| 表格/ID 格式 | ✅ | 无未转义管道符、无断列 |

---

## 三、L2 语义评审

### 3.1 漏（设计 → 任务承接）

| 检查项 | 结果 | 证据 |
|---|---|---|
| 契约 54 端点全覆盖 | ✅ | 全部 54 端点在任务包中出现；GET /jobs/{job_id} 由 T-008 实现（B1 修复）、GET /checks/{check_id}→T-054、DELETE /push/subscriptions/{id}→T-093、DELETE /data/records→T-107 |
| 错误码 1~50 抛出点 | ✅ | #1~#50 连续无缺号；除 #3 INTERNAL_ERROR（框架级——T-006:145 全局 handler 注册 50 码枚举+catch-all，非业务码，前轮口径一致）外全部有任务级抛出点；#20 LESSON_NOT_GENERATED→T-041/T-046（B6 回填）、#22 AI_TIMEOUT→T-007 分流（B7 回填）、#42 JOB_NOT_FOUND→T-008（B1 回填） |
| DB CHECK 枚举 | ✅ | check_session.status(running/finished/aborted)、review_task.status(pending/done)、learning_point.status(6 态)、behavior_event.event_type(8 类) 与 domain-model §2 表 CHECK 一致（01:68、08:13） |
| 字段级契约 | ✅ | B17 自造字段（target_minutes/over_budget/plan_kp/answers/score_draft/from_status/unread_only/device_fp in events/confirm:"CLEAR"/metric/granularity/empty:true 等）全部已删，残留均为「非 X——B17 修正」合法注释 |
| 业务常量 | ✅ | ops §2（idle_ms=180000/strong_ms=300000/hint_cooldown=600000/strong_cooldown=1800000/单批 200/PDF≤20MB）+ flows §7.1（exp_per_point=10/exp_per_keep=2/level_thresholds=[100,250,500,900,1400,2000,2800,3800,5000]/memory_per_point=2/logic_per_quiz=4/focus_per_day=5/8 徽章）+ 遗忘九档 5m/30m/12h/1d/2d/4d/7d/15d/30d 封顶 30d（01:42、07:13） |
| AI 决策点 ①~⑧ | ✅ | ①(5)②(10)③(3)④(2)⑤(3)⑥(2)⑦(4)+⑦'(4)⑧(4) 全部有承接任务；purpose 8 枚举（diagnose/decompose/expand/lesson/judge/retune/monitor/qa）在 01:171 注册 |
| AC 承接 | ✅ | AC-001~016 全清单行为级承接（AC-001-1→T-005 首访建号、AC-016-1→T-101/T-104 导出备份，plan.md §4 US 映射齐全）；异常 AC 均有显式引用 |
| 事件 8 类 | ✅ | click/dwell/scroll/page_view/focus_loss/focus_gain/idle_tick/intervention 与 domain-model §2 一致（01:68、08:13）；intervention meta 白名单 {intervention_id, correct, game_type} 正确 |

### 3.2 加戏（任务 → 设计溯源）

| 检查项 | 结果 | 证据 |
|---|---|---|
| 契约外端点 | ✅ | 0（9 个加戏端点前轮已删，本轮 0 残留） |
| 契约外页面 | ✅ | 0（/notifications 全页、/settings 页已删；09:124「无 pages/Notifications.vue」为合法注释；铃铛下拉内 tab 过滤+push 开关为非路由组件，对齐 T-111） |
| 契约外字段 | ✅ | 0（B17 残留均为「非 X——B17 修正」注释，非实际使用） |
| 自造状态/事件/常量 | ✅ | 0（事件 8 类、状态枚举、常量均对齐设计） |
| 页面路由笔误 | ✅ | 0（/plans→/plan 两处已修：09:118、07:125；剩余 /plans 命中均为 API 路径 GET /plans、模块目录 modules/plans、或合法注释） |

### 3.3 曲解（上游原话 ↔ 任务表述）

| 检查项 | 结果 | 证据 |
|---|---|---|
| 状态机边数 | ✅ | T-004 两处「9 边」（01:95/:109，含 abort 检中→待检边，B5 修复）；domain §4 9 ✅ 边+abort 增补一致 |
| #20 语义 | ✅ | LESSON_NOT_GENERATED 独立语义（text.status=pending，B6 D7 回改），非 LESSON_NOT_FOUND；04:18/:146/:176 三处抛出点 |
| #22 分流 | ✅ | 单轮超时→#22、不可达/熔断→#21（B7 D7 回改）；error-handling:40/:74 与 01:172 T-007 分流一致 |
| 模式切换例外 | ✅ | 契约 §6 例外条款（B8 D7 回改）：带 mode 且不同→200 幂等更新同一 check_id；不带或相同→409 #25；interaction-spec:68 与 05:15 一致 |
| 幂等语义 | ✅ | T-073 统一 409 #33（B2 修复，07:72）；T-026 status≠学习中一律 409 #29（B3 修复，02:158） |
| GET /jobs 实现方 | ✅ | T-008 唯一实现方（B1 修复，01:204-219）；plan.md:156 映射已改指 T-008 |

### 3.4 矛盾（文档内/文档间）

| 检查项 | 结果 | 证据 |
|---|---|---|
| T-073 三方一致 | ✅ | rule 5=409 #33、验收=409 #33、码表=#33 409——无 200 幂等句 |
| T-026 契约一致 | ✅ | 409 #29 与契约 §5「非法迁移→409」、constitution 一.16 隐式迁移清单一致 |
| 设计↔任务 D7 一致 | ✅ | #20/#22/§6 例外三处设计回改与任务回填双向一致，无打架 |
| 状态机↔任务一致 | ✅ | 9 边、decayed 自环保持需复习、abort 边——设计/flows/任务三方一致 |
| 事件↔契约一致 | ✅ | 8 类事件、meta 白名单、page_path 必填——domain/contract/security/tasks 五方一致 |
| 错误码↔任务一致 | ✅ | 1~50 码表与任务引用双向一致；B13 复用注释（如「CHECK_STATUS_INVALID 复用 B13#12」）为合法映射记录，非实际抛出 |

---

## 四、第 2 轮 B1~B8 复核（附录 A 清单）

| 编号 | 复核项 | 结果 | 证据 |
|---|---|---|---|
| A1 | GET /jobs/{job_id} 有实现任务且 #42 有抛出点；plan §5 映射指实现任务 | ✅ | 01:204-219 T-008 路由+404 #42；plan:156 改指 T-008 |
| A2 | T-073 rule 5=409 #33，与验收/码表一致，无 200 幂等句 | ✅ | 07:72 统一 409 #33 |
| A3 | T-026 status≠学习中→409 #29，无两跳迁移无 200 幂等 | ✅ | 02:158 一律 409 #29 |
| A4 | 无 /notifications 全页、无设置页；铃铛下拉含 tab 过滤与 push toggle；/plans→/plan 两处 | ✅ | 09:119/:121/:124；09:118、07:125 两处已修 |
| A5 | T-004 两处「9 边」（含 abort 边） | ✅ | 01:95/:109「9 边」 |
| A6 | #20 有独立语义+抛出点 | ✅ | error-handling:38 LESSON_NOT_GENERATED；04:18/:146/:176 抛出点 |
| A7 | #22 超时分流有抛出点；T-007 rule 2 分流 #22/#21 | ✅ | error-handling:40/:74；01:172 分流；04:176 单测 |
| A8 | 契约 §6 含模式切换例外条款；T-051 rule 5 标注依赖回改 | ✅ | interaction-spec:68；05:15 标注「D7 回改背书」 |
| A9 | D1~D6（+D7）全部重新签字 | ⚠️ 流程 | 设计文档标注「待重新签字」——非文档缺陷，进入实现前须完成签字 |
| A10 | T-903 基线与最终码表一致，0 死码 0 表外码 | ✅ | T-903「1~50 共 50 码」；表外码 0；#3 框架级口径不变 |

---

## 五、结论与下一步

1. **结论：🟢 通过**——第 3 轮全量 L1+L2 复检 0 阻断项，第 2 轮 B1~B8 全部闭合，无新增问题。
2. **流程风险（非 B 项）**：设计包 D1~D7 标注「待重新签字」（error-handling.md:5、interaction-spec.md:5、business-flows.md:135、ops-design.md:76 等变更记录行）。**进入实现阶段前必须完成 D1~D7 重新签字**——同设计阶段签字门禁，签字后 git commit、任务阶段结束。
3. **下一步**：
   - 需求方/架构师对 D1~D7 设计回改完成重新签字（或拒绝并回滚对应回改）；
   - 签字完成后将 `REGISTRY.md` 任务阶段置 🟢，进入实现阶段（按 plan.md 交付顺序 ①~⑨ 执行 88 任务）；
   - 实现期执行 T-901~T-906 硬化验收（含 T-903 错误码 50 行覆盖矩阵实测）。

---

## 六、附录：方法口径

- **双层校验**：L1 形式（文件/章节/ID/模糊词/粒度/格式）+ L2 语义（漏/加戏/曲解/矛盾），缺一不可。
- **基线权威**：端点 54（interaction-spec）、错误码 1~50 连续（error-handling §2）、任务 88（plan.md）、DB CHECK（domain-model §2）、常量（ops §2 + flows §7.1/§8）、状态机 9 边（domain-model §4）、AI 决策点 ①~⑧（architecture §4.2 / business-flows）、事件 8 类（domain-model §2）、AC（acceptance-criteria.md）。
- **#3 INTERNAL_ERROR 口径**：框架级 catch-all（T-006:145 全局 handler 注册 50 码枚举，未捕获异常→#3），无业务级抛出点为预期行为，非死码（前 3 轮口径一致）。
- **B13 复用注释口径**：任务中「旧码名 复用 B13#n」为删除记录注释（映射到表内码），旧码名本身非实际抛出点，不判死码。
- **D1~D7 签字口径**：设计回改已落盘且与任务一致，「待重新签字」为流程门禁状态标注，不构成文档内容缺陷，不计入 B 项；但 🔴→🟢 转换后仍须在结论明示签字前置（同设计阶段第 8 轮先例）。
- **报告历史**：第 1 轮 `validation-report-r1.md`（441 行）、第 2 轮 `validation-report-r2.md`（195 行）归档保留，历史报告不改。
