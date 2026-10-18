# 06 · 记录与养成域（学习记录 · 成就 · 等级）

> 出口：记录聚合、趋势、成就/等级可查可展示；交付顺序第 5 位（⑤）。

## T-061 记录 upsert 与查询 API

### 业务背景
学习行为聚合为四周期记录（日/周/月/年——**无 term**，B16），主入口 upsert 语义；字段=契约 §7 五指标。

### 业务规则
1. 钩子 `on_check_mastered/on_lp_completed/on_checklist_changed`（core/hooks.py 注册，各域 T-026/054/025 调用）→ 聚合函数 `bump(period_type, period_value, **points_mastered/checks_done/study_minutes** delta)`——**列名按 domain-model §2 learning_record**（learned_count/session_count/review_count/streak 为自造列，删除；B16）。
2. `bump`：tx 内 `INSERT ... ON CONFLICT(user_id,period_type,period_value) DO UPDATE`（部分唯一索引已建）；每次检 complete（flows §7）upsert **day/week/month/year 四行**；check_pass_rate=该周期 checks_done>0 时 mastered 占比重算；status_snapshot=规则聚合 JSON（flows §7，非 AI）。
3. `GET /records?period=day|week|month|year&value=str`（契约 §7）：value 格式 day:'2026-10-16'/week:'2026-W42'（**ISO 周**）/month:'2026-10'/year:'2026'；period/value 非法→**400 `RECORD_PERIOD_INVALID`(#31，唯一码——B13#17/B27④)**；无数据→200 全 0 结构 `{period_type, period_value, points_mastered:0, checks_done:0, check_pass_rate:0, study_minutes:0, status_snapshot:{}, updated_at}`（AC-015-2 不报错，**无 empty:true/zeros 自造结构**）。
4. 时区：UTC 存、Asia/Shanghai 计算 period_value（边界单测跨日 0 点）。

### 技术动作
1. 文件：`modules/records/{router,service}.py`、`core/hooks.py`（填充）。
2. 单测：幂等 upsert、空态全 0、跨日、period 非法 400。

### 关联设计文档
- interaction-spec §7；domain-model §2 learning_record；business-flows §7；AC-015

### 边界
- 成就在 T-062；趋势在 T-065。

### 验收
- [ ] 同字段 bump 幂等累加；并发两 bump 不丢（tx 串行）
- [ ] 全 0 返回契约五字段全 0（200）
- [ ] period=x →400 #31
- [ ] 周一 00:05（上海）归本周（value=本周 ISO 周）而非上周

## T-062 成就、等级与经验成长

### 业务背景
养成体系：exp、等级、属性、徽章里程碑——**严格按 flows §7.1 常量表**（B11 修正）。

### 业务规则
1. 常量（constants，R8 冻结，flows §7.1 唯一权威）：
   - exp 仅两源：**exp_per_point=10**（首次掌握一小点）、**exp_per_keep=2**（复习 kept）——**无 per_check/per_streak_day 三源**（B11）。
   - 等级：level_thresholds[]=[100,250,500,900,1400,2000,2800,3800,5000]（L2~L10 累计 exp，D2 已回改 flows §7.1）；progress=(exp-prev)/(next-prev)，L10 封顶 1。
   - 属性三枚 **memory/logic/focus**（0~100，**无力量/智慧/专注/坚持四属性**——B11），推导公式：memory=min(100, 掌握小点数×2)；logic=min(100, quiz 模式检通过次数×4)；focus=min(100, 连续有学习记录天数×5)（学习档案推导，非随机/累加）。
   - 徽章 8 枚：first_master/master_10/master_50/master_100/streak_7/check_pass_50/review_keep_20/goal_done（**集合与命名按 flows §7.1**，B11）。
2. `apply_exp(source, delta)`：tx 内 achievement upsert（无则建）→ exp+=delta → while exp≥阈值：level+1 → 按公式重算 attributes（推导式非增量）→ 徽章逐枚判定（条件读 records/check/review/goal 计数，去重只增不减）→ 返回 `{level_up?, badges_new:[], attributes:{}}` 供 toast。
3. `GET /achievement`（契约 §7）：`{level:int, exp:float, attributes:{focus,memory,logic}, badges:[str], progress:0..1, updated_at}`——**badges 为 id 字符串数组**（非 {key,unlocked_at} 对象——契约）；响应含 **progress**（B11 漏项）。
4. 钩子接线：mastered=+exp_per_point、复习 kept=+exp_per_keep（在 T-054/T-074 钩子里调用）；exp 失败不回滚学习数据（学习 tx / 成长 tx 分离，exp 失败仅记日志不连坐——constitution 二.2 边界语义）。
5. 属性/徽章评估时机：检 complete / 复习 complete / 目标完成同一事务内（flows §7.1）。

### 技术动作
1. 文件：`modules/achievement/{router,service}.py`；`config/constants.py`（常量段）。
2. 单测：阈值跨越余量、徽章去重、推导公式（固定输入→固定属性）、exp 失败隔离。

### 关联设计文档
- interaction-spec §7；business-flows §7.1；domain-model §2 achievement；AC-011

### 边界
- 不做排名/对战（V2）。

### 验收
- [ ] exp 两源+8 徽章集合+三属性公式与 flows §7.1 逐值一致（比对测试）
- [ ] 跨级余量正确；徽章解锁一次不复发
- [ ] exp 抛错时 mastered 状态已生效（隔离断言）
- [ ] GET /achievement 响应含 progress 且 badges 为字符串数组

## T-063 记录与成就页前端

### 业务背景
`/records`、`/achieve`（非 /achievements——B18 路由表）两页。

### 业务规则
1. 记录页：周期 tab（日/周/月/年——**无学期 tab**）→ 四指标卡（**掌握点/检次/通过率/分钟**，frontend §3.7 命名）+ 趋势折线（range 数据，纯 SVG 无图表库）+ 最近学会列表（跳 **/learn/{lpId}**——非 lesson）。
2. 空态：EmptyState「还没有学习记录，今天从一个知识点开始」（AC-015-2，接口返回全 0 而非 404，前端据此渲染）。
3. 成就页（/achieve）：等级环+exp 条（动效仅数字滚动 ≤400ms）+ progress 显示、**三属性雷达图**（memory/logic/focus——非四属性，frontend §3.7）、徽章墙（badges 字符串数组回读，未解锁灰显锁 icon，不显示达成进度——无焦虑设计）。
4. 单人本地：AC-011-2 天然隔离（无他人数据）；页内不出现「排名/超越」类文案（红线）。
5. 新徽章/升级 toast：gamify store 监听 apply_exp 返回 badges_new 触发。

### 技术动作
1. 文件：`pages/Records.vue`、`pages/Achieve.vue`、`components/records/{MetricCard,TrendLine}.vue`、`components/achievement/{LevelRing,BadgeWall}.vue`。

### 关联设计文档
- frontend-design §2（/records、/achieve 路由）/§3.7；AC-011/AC-015

### 边界
- —。

### 验收
- [ ] 四 tab 数据切换正确；空态出现
- [ ] 页面文本扫描无「排名/第一/超越」
- [ ] 未解锁徽章无数字进度
- [ ] 路由 /records、/achieve 与 frontend 路由表一致

## T-064 记录域异常分支与单测

### 业务背景
AC-015/011 异常面。

### 业务规则
1. AC-015-1：正常累计可见；AC-015-2：无数据 200 全 0 空态。
2. AC-011-1：等级成长可见；AC-011-2：无对外比较元素（组件文本断言）。
3. 错误码（列全）：RECORD_PERIOD_INVALID #31（period/value 非法，**唯一 400 码**——B27④）/ VALIDATION_ERROR #1（range from>to）；range 无数据返回空数组（不报错）；**RECORD_NOT_FOUND/RANGE_TOO_LARGE 已删除**（B13#17#18）。
4. 钩子故障注入：exp 函数抛错→记录/status 不受影响（T-062 已实现，集成断言）。

### 技术动作
1. 文件：`backend/tests/test_records.py`、`test_achievement.py`；前端 `__tests__/records.spec.ts`。

### 关联设计文档
- acceptance-criteria AC-011/015；error-handling §2（#31/#1）

### 边界
- —。

### 验收
- [ ] period=x→400 #31；每码≥1 断言
- [ ] 故障注入测试过

## T-065 趋势查询（range）

### 业务背景
记录页趋势线数据源（并入 T-061 路由，本任务补服务逻辑）。

### 业务规则
1. `GET /records/range?period=&from=&to=`（契约 §7 参数对：**period/from/to，无 metric/granularity**——B16/B19）：period 取 day|week|month|year（趋势图默认 day 粒度序列）；from/to 格式随 period；跨度 >92 点 →422 `VALIDATION_ERROR`(#1，RANGE_TOO_LARGE 复用 B13#18)。
2. 响应 `{items:[同 GET /records 单期结构], total:{…}}`（契约 §7 体）；缺期补 0 行。
3. from>to 或格式非法→422 #1。

### 技术动作
1. 文件：`modules/records/service.py`（range 部分）。

### 关联设计文档
- interaction-spec §7

### 边界
- 导出在 T-101。

### 验收
- [ ] 45 天跨度返回 45 items 含补 0
- [ ] 93 点→422 #1
- [ ] 响应含 items/total 两键

## T-066 记录域红线自检

### 业务背景
记录域交付门禁。

### 业务规则
1. 核查：无货币化/抽奖/扭蛋类代码（grep 关键词+人工规则）；exp 失败隔离有测试；常量表不可 env 覆盖；对战/排名字符串 0 出现于 src。
2. 脚本+测试扩展。

### 技术动作
1. 文件：`scripts/check_constitution.py`（+段）、`test_constitution_records.py`。

### 关联设计文档
- constitution 一.7、二.9（经济系统自检）

### 边界
- 全局 T-902。

### 验收
- [ ] 0 命中（抽奖/货币/排行关键词）
