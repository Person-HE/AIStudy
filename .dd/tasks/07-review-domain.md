# 07 · 复习域（记忆调度 · 派发 · 回流）

> 出口：掌握后自动排复习、到期派发、完成回流；交付顺序第 6 位（⑥）。

## T-071 复习任务生成

### 业务背景
LP 判定 mastered 时按基线序列建首档复习任务（flows §8 调度）。

### 业务规则
1. 钩子 `on_check_mastered(lp_id)`（T-054 调用）→ `schedule_first_review(lp_id)`：
   a. 若该 lp 已有 status=pending 任务 → no-op（幂等）。
   b. 基线序列（R8 锁死，flows §8/ops §2 唯一权威）：**`5min → 30min → 12h → 1d → 2d → 4d → 7d → 15d → 30d`（封顶循环 30d）**——**非 [1,3,7,15,30]（B9 修正）**。
   c. 建 review_task：status=pending、due_at=now+5min、baseline_interval='5m'、ai_adjust=1.0——**无 sequence_index/interval_days/next_due_at 列（B4：列集=domain-model §2）**。
2. `on_review_complete(lp, result, ai_adjust)`（T-073 调用）：
   - **kept=true** → 当前任务 result=kept、status=done、completed_at=now；新建下一档任务：baseline_interval=序列命中档后移一位（末档封顶 30d）、due_at=now+档位间隔×ai_adjust；lp **需复习→已掌握**（flows §2 kept 边，同事务）。
   - **kept=false（decayed）** → 当前任务 result=decayed、status=done；**lp 保持「需复习」不变**（矩阵对角自环——flows §2「需复习→需复习」；非再置未学）；新建任务**更密集**：baseline_interval=上一命中档位的前一档（最少 '5m'）、due_at=now+该档×ai_adjust（ai_adjust<1 时提前）；mastery 下调（T-073 写）。
3. 时间精度：due_at ISO UTC；到期判定在 dispatch job（T-072）。

### 技术动作
1. 文件：`jobs/tasks/review_schedule.py`（纯函数+钩子注册）、`core/hooks.py` 接线、`config/constants.py`（基线序列常量段）。
2. 单测：幂等、首档 5min、序列推进至 30d 封顶、decayed 回前一档。

### 关联设计文档
- business-flows §8/§2；domain-model §2 review_task/§4；ops-design §2；error-handling

### 边界
- 派发通知在 T-072；作答在 T-073。

### 验收
- [ ] 同 mastered 重复触发只 1 条 pending 任务
- [ ] 基线常量与 flows §8 序列逐值一致（比对测试）
- [ ] kept 推进到 30d 后不再增长（封顶循环）
- [ ] decayed → lp 仍需复习 + 新任务档位更密集（前一档）

## T-072 到期派发 job（review_dispatch）

### 业务背景
5 分钟扫描到期复习任务，回流 lp 并联动提醒（ops §3 review_dispatch）。

### 业务规则
1. schedule：`enqueue('review_dispatch', next_run_at=now+5min)` 自续（执行完再排自己）。
2. 任务体：`SELECT ... WHERE status='pending' AND due_at<=now`（**status=pending/due 两列无 pending_review——B4**）→ 逐条同事务：`update_lp_status(lp,'需复习')`（flows §2 已掌握→需复习唯一边）+ 调 `on_review_due(lp)` 钩子（T-091 接站内通知；占位=日志）——**无 bump review_count/自造状态（B16）**。
3. 频率控制交 notice_dispatch 侧（D3 规则 T-092），本任务只产生事件。
4. 连续失败 3 次 job failed 告警（ops §4 队列自警 T-106）。

### 技术动作
1. 文件：`jobs/tasks/review_dispatch.py`；queue 自续便捷函数。

### 关联设计文档
- ops-design §3 review_dispatch；business-flows §2/§8

### 边界
- 通知规则 T-092。

### 验收
- [ ] 到期任务 5min 内 lp 转需复习且只此一次（幂等：lp 已需复习再扫不重复迁移）
- [ ] 自续：每 5min 有下一次 run 记录
- [ ] mock 钩子收到 on_review_due(lp) 调用
- [ ] 未到期任务不被扫到

## T-073 复习完成与微调（retune）

### 业务背景
复习作答→AI 判 kept/decayed + ai_adjust 微调（决策点⑦'）；mastery 影响后续调度输入。

### 业务规则
1. `POST /reviews/{review_task_id}/complete`（契约 §8）：body `{self_report?:str(0..500)}`——**非 answers 数组（B17：契约体即 self_report 文本自评）**；200 `{result:"kept"|"decayed", mastery:0..1, lp_status:enum, next:{review_task_id, due_at}|null}`。
2. 判定（**AI 判**，决策点⑦'——flows §8「POST /reviews/{id}/complete → ai_core 判」；非本地规则）：ai_core purpose=retune，输入=mastery+历史信号+self_report → schema `{result, ai_adjust:0.5..2.0, mastery:0..1}`；**AI 只输出系数不越域**（clamp 0.5~2.0，flows §8 决策点行）；AI 失败→AI_UNAVAILABLE(#21) 且任务不 complete（可重试——**无降级本地判定**；契约响应必含 result，无 result 无法返回）。
3. 事务（tx）：落 **review_task.result=kept/decayed + ai_adjust + status=done + completed_at**（**复用既有列，无独立 review_record 表——B4**）+ lp.mastery 更新 + 调 on_review_complete（T-071 建下一档/回密集）+ kept 时 exp+=exp_per_keep=2 钩子（T-062）+ 徽章 review_keep_20 判定。
4. lp 迁移：**kept → 需复习→已掌握**（flows §2 kept 边，同事务）；**decayed → 保持需复习**（矩阵对角 —）+ mastery 下调 + 新任务 due_at 提前。
5. 重复提交：task 已 done→409 `REVIEW_TASK_ALREADY_DONE`(#33)（error-handling §2 表——第 2 轮 B2 修正：删 200 幂等句，统一 409）。
6. 错误：任务不存在→404 `REVIEW_TASK_NOT_FOUND`(#32)；self_report>500→422 #1。

### 技术动作
1. 文件：`modules/review/complete.py`、`ai_core/prompts/retune.txt`。

### 关联设计文档
- interaction-spec §8；business-flows §8/§2；architecture §4.2 决策点⑦'；error-handling #21/#32/#33；AC-014-2

### 边界
- —。

### 验收
- [ ] kept→result=kept、lp→已掌握、next 新任务档位后移
- [ ] decayed→result=decayed、lp 仍需复习、next 更密集（due_at 提前）
- [ ] ai_adjust=3 被 clamp 到 2.0；=0.3 被 clamp 到 0.5
- [ ] AI 挂→#21 且任务保持 pending 可重试
- [ ] 重复 complete→409 #33；不存在→404 #32

## T-074 复习查询 API

### 业务背景
复习页列表与首页 upcoming。

### 业务规则
1. `GET /reviews?due=today|overdue|all`（契约 §8）：响应 `{items:[{review_task_id, lp:{lp_id, title, kb_id}, due_at, baseline_interval, ai_adjust}]}`——**query 按 due 语义过滤（today=今日 due、overdue=已过 due 未完成、all=全部 pending），无 status=done 语义（B17）**；默认 due=today。
2. `GET /reviews/upcoming`（契约 §8）：未来 7 天 `{items:[{lp_id, title, due_at}]}`——**响应体含 items 键（非裸数组——B17）**；首页徽标复用。
3. 详情含 lp 摘要（title/brief）供答题不进 lesson。
4. 无数据 → items 空数组（非 404）。

### 技术动作
1. 文件：`modules/review/{router,service}.py`。

### 关联设计文档
- interaction-spec §8

### 边界
- —。

### 验收
- [ ] due=today/overdue/all 过滤正确；upcoming 恰 7 天窗口
- [ ] 响应结构与契约逐字段一致（items/due 列表/嵌套 lp）
- [ ] 软删 lp 的任务不返回

## T-075 复习页前端

### 业务背景
`/review` 页面（frontend §3.8）。

### 业务规则
1. 顶部：今日待复习大计数 + upcoming 迷你 7 天条（GET /reviews/upcoming.items）。
2. 列表卡：LP title+due chip（逾期红标 due=overdue）；点入→快速重学+检混合流（复用 learn/check 组件，frontend §3.8）→ 自评输入框 self_report(≤500) → POST /reviews/{id}/complete——**契约体 self_report 文本，前端只提交原始自评，判定在后端 AI**。
3. complete→结果反馈：kept→「记忆保持」+下一档时间（next.due_at）；decayed→「需要加密复习」+ 新 due_at（AC-014-2）；CTA=重新学跳 **/learn/{lpId}**。
4. 空态：「暂无到期复习，去学点新内容」CTA /plan（frontend §2 页面路由；第 2 轮 B4 修正 /plans→/plan）。
5. 离线：列表可看（缓存）、提交禁用。

### 技术动作
1. 文件：`pages/Review.vue`、`components/review/{ReviewCard,SelfReport,UpcomingBar}.vue`。

### 关联设计文档
- frontend-design §2/§3.8；interaction-spec §8；AC-014

### 边界
- —。

### 验收
- [ ] self_report 提交与后端 kept/decayed 判定联测一致
- [ ] 空态 CTA 正确；离线禁用；逾期红标出现

## T-076 复习域异常分支与红线自检

### 业务背景
AC-014 异常面+域门禁。

### 业务规则
1. AC-014-1：到期可复习并推进序列；AC-014-2：未保住回流+可继续（decayed=due_at 提前更密集，矩阵自环；逾期=due=overdue 仍可 complete，不惩罚性删除）。
2. 错误码（列全）：REVIEW_TASK_NOT_FOUND #32 / REVIEW_TASK_ALREADY_DONE #33 / VALIDATION_ERROR #1（self_report>500）/ AI_UNAVAILABLE #21（AI 挂不可降级）。
3. 红线核查：ai_adjust clamp [0.5,2.0] 测试；逾期无焦虑文案（无「落后」词扫描）；迁移边合法（全部经 §4 矩阵：dispatch 已掌握→需复习、kept 需复习→已掌握、decayed 自环）。
4. 脚本+测试扩展。

### 技术动作
1. 文件：`backend/tests/test_review.py`、`scripts/check_constitution.py`（+段）。

### 关联设计文档
- acceptance-criteria AC-014；constitution 一.15/一.17；error-handling #21/#32/#33

### 边界
- 全局 T-902。

### 验收
- [ ] 每码断言；逾期任务仍完成成功
- [ ] 0 焦虑文案命中；clamp 单测过
- [ ] 迁移边与矩阵比对 0 差异
