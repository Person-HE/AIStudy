# 08 · 监测与介入域（行为采集 · 失焦分级 · 拉回）

> 出口：埋点上报可用、失焦分级介入与微游戏拉回闭环、参数只读；交付顺序第 7 位（⑦）。

## T-081 事件上报 API 与校验

### 业务背景
前端 tracker 上报的 **8 类**事件落 behavior_event，白名单/禁键服务端硬校验。

### 业务规则
1. `POST /events/batch`（契约 §9）：body `{events:[{event_type, page_path:str(1..200), ts, meta?:json}], batch_id:str}`——**每事件带 page_path（非放 meta）；device_fp 无契约依据（B19）删除**；响应 **202 `{accepted:int, dropped:[{index, reason}]}`**（逐条丢弃明细）；单批 ≤200（ops §2），超→413 `EVENT_BATCH_TOO_LARGE`(#36)。
2. 服务端校验（不信任前端）：
   a. event_type ∈ CHECK **8 类：click/dwell/scroll/page_view/focus_loss/focus_gain/idle_tick/intervention**（domain §2 表 CHECK 为唯一权威——B5 修正，无 lesson_read/answer_response/media_dislike/focus/idle）；非法→400 `EVENT_TYPE_INVALID`(#35)。
   b. meta 键白名单按 event_type 分键（security §3.1 唯一权威）：click={x,y,target_tag}、dwell={duration_ms}、scroll={scroll_ratio}、page_view={from}、focus_*/idle_tick={duration_ms,trigger}、**intervention 仅 {intervention_id, correct, game_type}**；出现禁键（value/text/key/keystroke/clipboard/content/password）→ 整批 400 `EVENT_META_FORBIDDEN`(#34，不部分采纳、不落任何行)。
   c. ts 超出 now±1h → 该条丢弃并计入 dropped（不报错）。
   d. meta 值长度 ≤500 字符，超长截断计 dropped。
3. **介入回执约定**（契约 §9）：event_type=intervention 的事件按 meta.intervention_id 回写 `intervention_log.resolved=1`；intervention_id 无效→仅记日志忽略（不影响同批其余事件）。
4. 落库：批量 tx 插入；写失败重试 1 次→500；batch_id 幂等去重（契约 §13：同 batch_id 重复上报返回 accepted=0，24h 窗口）。

### 技术动作
1. 文件：`modules/events/{router,service,schema}.py`；白名单双端共享 `shared/meta_whitelist.json`。

### 关联设计文档
- interaction-spec §9；security-design §3.1；domain-model §2 behavior_event；ops-design §2；error-handling #34/#35/#36

### 边界
- 分级决策 T-082；tracker 前端 T-084。

### 验收
- [ ] 含 `value` 键的批 →整批 400 #34 且 DB 无行；正常批 202 `{accepted}`
- [ ] 201 条 →413 #36；event_type=focus →400 #35（8 类外）
- [ ] intervention 回执 meta →resolved=1；无效 id 仅日志不报错
- [ ] 服务端绕过前端预检直接注入禁键也 400（负向测试）

## T-082 失焦决策 API（分级 + 冷却）

### 业务背景
idle/切走触发的分级介入决策（决策点⑧，flows §9.1/契约 §9）。

### 业务规则
1. `POST /monitoring/focus`（契约 §9，**非 /focus/check**——B19）：body `{trigger:"idle"|"switch_tab", duration_ms:int, page_path:str}`——**非 state/observed_ms（B17）**。
2. 决策（决策点⑧）：ai_core purpose=monitor，输入=trigger/duration_ms+当日进度+历史 intervention_log → schema `{action:"none"|"hint"|"popup"|"minigame", reason:str}`；本地护栏优先：冷却内/日上限外→直接 action=none（不调 AI）。
3. 分级与护栏（ops §2 冻结值）：
   a. idle≥3min(<5min) → action=hint（文案组来自常量表）；hint 冷却 600s，同冷却内→none+cooldown_remaining_ms。
   b. idle≥5min 或 trigger=switch_tab → action=popup/minigame（AI 二选一）；strong 冷却 **30min**、当日 **≤4 次**→超出→none。
4. 响应契约 §9：`{action, reason, cooldown_remaining_ms:int, intervention_id?:int, game?:{game_type:"quiz_fruit"|"match", payload:{question, options:[str], answer_index:int}}}`；**action=popup/minigame 时服务端建 intervention_log 并返回 intervention_id**（B27③ 已回改契约，任务直接消费——不再自造前端 uuid/首事件建 log）；none/hint 不建 log 省略该字段。
5. **answer_index 允许下发**（契约 §9 单列规则：介入游戏非检会话、不写 check_session）；正确性由前端比对后经 §9 intervention 回执 meta.correct 上报。
6. 回执闭环：intervention 事件（meta:{intervention_id, correct, game_type}）→ resolved=1（T-081）；intervention_log 字段=trigger/threshold_applied(=duration_ms)/action/ai_decision JSON/resolved（domain §2）。
7. 全接口无学习数据读写（红线：监测不读 lesson 正文）。

### 技术动作
1. 文件：`modules/monitoring/{router,service}.py`（evaluate_focus）、`config/constants.py`（介入文案组/冷却常量）。
2. 单测：分级边界（179s/181s/299s/301s）、冷却、日上限、popup 建 log 带 id、none/hint 不建。

### 关联设计文档
- interaction-spec §9；ops-design §2 D1/D3；business-flows §9.1；security-design §3.1；error-handling

### 边界
- 微游戏拉回 T-086；tracker T-084。

### 验收
- [ ] 分级边界 4 断言全对；switch_tab 立即走强介入分支
- [ ] strong 第 5 次当日至 →action=none 且 cooldown_remaining_ms>0
- [ ] popup 响应含 intervention_id 且 log 行已建；hint 响应无该字段且无 log 行
- [ ] game payload 含 question/options/answer_index 三键

## T-083 监测参数只读下发

### 业务背景
前端 watchdog 需要 idle/strong 阈值，但参数冻结不可调（R8）。

### 业务规则
1. `GET /monitoring/status`（契约 §9——**非自造 GET /focus/config**，B19）：响应 `{last_event_at, thresholds:{idle_ms:180000, strong_ms:300000}, hint_cooldown_ms:600000, adjustable:false}`——**值全部读自常量表**，无 DB、无 PUT（契约无写方法；尝试 PUT→405/404；前端不得实现设置 UI）。
2. 缓存：前端 App 启动取一次存 pinia（session store），不轮询。
3. ops §2 冻结核查（T-905）断言本端点无写方法。

### 技术动作
1. 文件：`modules/monitoring/router.py`（GET status）。

### 关联设计文档
- interaction-spec §9；ops-design §2；constitution 一.9

### 边界
- —。

### 验收
- [ ] 返回值与常量表逐键相等（thresholds 两值+hint_cooldown_ms+adjustable=false）
- [ ] 无 PUT/POST 路由（路由表断言）
- [ ] settings 表不出现监测类 key（白名单仅 nickname/push_enabled，T-001/T-005 已锁）

## T-084 tracker 全量埋点实现

### 业务背景
8 类事件全量接线（frontend §6 规格），白名单预检，与 watchdog 联动。

### 业务规则
1. 事件与时机（frontend §6 唯一权威——B5 修正，无 lesson_read/answer_response/media_dislike）：
   - page_view：路由切换（meta:{from}）。
   - click：委托捕获（meta:{x,y,target_tag}，**不记内容**）。
   - scroll：节流 1s（meta:{scroll_ratio}）。
   - dwell：visibilitychange 分段（meta:{duration_ms}）。
   - focus_loss / focus_gain：页面切走/回来（meta:{duration_ms,trigger}）。
   - idle_tick：每 30s 上报零操作累计（meta:{duration_ms,trigger}）。
   - intervention：介入回执（meta:{intervention_id,correct,game_type}，T-086）。
2. 预检：入队前 meta 键过 shared/meta_whitelist.json；违规→本地丢弃+console warn（不发网络）。
3. flush：5s 或 20 条或 pagehide/beforeunload（sendBeacon 兜底、同源、带 cookie）。
4. 队列持久化：sessionStorage 缓冲 ≤500 条（刷新不丢），网络错保留重试（指数退避 5s→60s）。
5. batch_id：uuid 每次 flush 生成。

### 技术动作
1. 文件：`services/tracker.ts` 扩展（T-011 壳→全量）、`shared/meta_whitelist.json` 双端引用、`__tests__/tracker.spec.ts`。

### 关联设计文档
- frontend-design §6；security-design §3.1；interaction-spec §9

### 边界
- 服务端 T-081。

### 验收
- [ ] 8 类事件均能触发且 payload 过白名单
- [ ] 刷新页面 sessionStorage 恢复未发队列
- [ ] beforeunload 后服务器收到批（集成断言）
- [ ] 代码扫描：无 keydown/value/clipboard 监听

## T-085 watchdog 与介入 UI

### 业务背景
3min/5min/切走 检测→POST /monitoring/focus→按 action 渲染 hint 或 popup/minigame overlay。

### 业务规则
1. watchdog 服务（扩展 T-011 壳）：
   - 交互事件（pointerdown/keydown/scroll——只记时间戳不记内容）重置 idle 计时；
   - ≥3min 无操作 → POST focus `{trigger:"idle", duration_ms}`；
   - visibility=hidden → POST focus `{trigger:"switch_tab", duration_ms}`（立即强介入分支）；
   - 回到前台 → focus_gain 事件+重置。
2. UI 分派（按响应 action）：hint→右下 FocusToast（3s 自动消失、可关、文案来自常量组）；popup 或 minigame→FocusOverlay 全屏浅遮罩（标题+文案+两 CTA「回到学习」「玩个小游戏」+右上×=回执）；none→无 UI。
3. **intervention_id 消费**（B27③ 已回改契约）：popup/minigame 响应带 intervention_id——前端存入 overlay 状态，dismiss/游戏完成时随 §9 intervention 事件 meta 回传（`{intervention_id, correct?, game_type?}`）→服务端 resolved=1；**不再自造前端 uuid/首事件建 log 机制**。
4. CTA「回到学习」→ dismiss（回执）+回 focus；「玩个小游戏」→ 打开 T-086 拉回面板（消费响应 game 字段）。
5. 离线：focus 失败→本地降级（直接弹 hint 文案，不发事件，回前台补报 focus_loss/idle_tick）。

### 技术动作
1. 文件：`services/watchdog.ts` 扩展、`components/monitoring/{FocusToast,FocusOverlay}.vue`。

### 关联设计文档
- frontend-design §6；interaction-spec §9；ops-design §2 D1；business-flows §9.1

### 边界
- 游戏面板 T-086。

### 验收
- [ ] 模拟 3min 无交互→hint toast 出现且文案来自常量组
- [ ] switch_tab→overlay（popup/minigame）；× →intervention 回执事件入队（intervention_id=响应值）
- [ ] 断网→本地降级弹层不报错、回网补报成功
- [ ] 阈值不写死在组件（引用 config store / status 接口）

## T-086 知识化微游戏拉回

### 业务背景
popup/minigame 介入的「玩个小游戏」复用 MiniGame 检回注意力，题目由 /monitoring/focus 响应下发（契约 §9 game 字段——B19 修正：无自造 recall_bank/题源服务）。

### 业务规则
1. Overlay CTA → 拉起 `MiniGame`：game_type/payload **直接消费 focus 响应的 game 字段** `{game_type:"quiz_fruit"|"match", payload:{question, options, answer_index}}`——**服务端 AI 已选好题**（决策点⑧一并产出），前端不自拼题、不调题库接口。
2. 完成作答：前端比对 answer_index 得 correct → POST /events/batch `event_type:"intervention", meta:{intervention_id, correct, game_type}`（security §3.1 白名单键）→ 服务端回写 `intervention_log.resolved=1`——**不加经验/徽章**（exp 来源仅 exp_per_point/exp_per_keep 两源，T-062，防加戏）。
3. 玩完自动 dismiss overlay（回执 game_done 即 intervention 事件）。
4. 时长 ≤60s 一局——**不写学习状态**（拉回非检核，不碰 check_session/lp status；answer_index 不落 behavior_event，正确性经 meta.correct 上报——契约 §9 单列规则）。

### 技术动作
1. 文件：`components/monitoring/RecallPanel.vue`（组装 MiniGame，数据源=focus 响应）。

### 关联设计文档
- interaction-spec §9；frontend-design §4/§6；business-flows §9.1

### 边界
- 不碰 check_session（无 session 场景）。

### 验收
- [ ] game 数据来自 focus 响应（无本地拼题逻辑）
- [ ] intervention 回执事件落库→resolved=1；exp/记录零变动
- [ ] 无状态迁移副作用（lp status 断言不变）；answer_index 不入 behavior_event

## T-087 监测域异常分支与单测

### 业务背景
AC-013 异常面。

### 业务规则
1. AC-013-1：正常采集落库（batch accepted>0）；AC-013-2：阈值触发介入可见（hint/popup 分级）。
2. 敏感不落库：写入后全表扫描断言无禁键值（负向：尝试上报 meta.value——键白名单拒，断言 400 #34 且 DB 无行）。
3. 错误码（列全）：EVENT_META_FORBIDDEN #34 / EVENT_TYPE_INVALID #35 / EVENT_BATCH_TOO_LARGE #36 / VALIDATION_ERROR #1（focus trigger 枚举外/字段缺）——**EVENT_STORE_FAILED 非表内码（B13），写失败走 500 通用路径**。
4. 日 strong 上限/冷却的常量一致性（与 ops §2 逐值比对）。

### 技术动作
1. 文件：`backend/tests/test_events.py`、`test_focus.py`；前端 `__tests__/watchdog.spec.ts`。

### 关联设计文档
- acceptance-criteria AC-013；error-handling #34/#35/#36；interaction-spec §9

### 边界
- —。

### 验收
- [ ] 每码断言；敏感键 400+DB 干净
- [ ] 常量比对测试过

## T-088 监测域红线自检

### 业务背景
监测域交付门禁。

### 业务规则
1. 核查项：
   - 采集边界：全 src 无 keydown 内容、无 clipboard、无 value、无 content 类 meta（脚本 grep meta 写法+人工规则）；
   - 参数冻结：/monitoring/status 只读、常量表未被 settings/env 旁路；
   - 分级逻辑唯一实现点在 monitoring service（前端只按响应 action 渲染，无第二套阈值判断分支——watchdog 只传 trigger/duration_ms 不自行判 action）；
   - 无贬义介入文案（词表过常量）；
   - 无积分货币与额外成长源（intervention 回执不调 apply_exp，exp 仅 exp_per_point/exp_per_keep 两源）。
2. 脚本+测试扩展。

### 技术动作
1. 文件：`scripts/check_constitution.py`（+段）、`test_constitution_monitoring.py`。

### 关联设计文档
- constitution 一.4/一.7/一.9、采集红线

### 边界
- 全局 T-902。

### 验收
- [ ] 0 命中；watchdog 无 action 判断分支（代码审查断言写入测试注释级）
