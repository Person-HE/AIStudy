# bug-log.md（doc-dd-testing · 测试阶段）

> 铁律：只测不改（→ doc-dd-fix）；每个 BUG 大白话讲根因 + 给方案让用户选。
> 状态图例：🟡 待用户确认方案 ｜ 🔴 阻断交付 ｜ 🟢 已修复（由 doc-dd-fix 登记）

---

## BUG-001：配置了真实 AI key 后，单元测试会偷偷打真网、随机红、花钱

- **发现时间**：2026-10-21 15:xx
- **发现阶段**：S1 基线复跑（全量 pytest）
- **严重程度**：P1（测试确定性被破坏；CI/复生成环境里会随机假红假绿 + 产生真实付费 AI 调用）
- **BUG 描述**：`test_check.py::test_complete_without_transport_ai_unavailable` 预期"无 transport 时 complete 必抛 #21 AI_UNAVAILABLE"。当 `.env` 配了真实 AI（本测试阶段按用户提供的 agnes 端点配置）后，该用例不抛异常反而**真的调通 AI 并完成了判定**（pytest 计 1 次真实外呼）。
- **复现步骤**：
  1. 在 `.env` 填入真实 `AI_API_KEY/AI_BASE_URL/AI_MODEL`
  2. 直接跑 `pytest backend/tests -q`（不带环境覆盖）
  3. `test_check.py::test_complete_without_transport_ai_unavailable` → `DID NOT RAISE AppError`（1 failed, 682 passed）
  4. 与完成判定对比：`.env` AI 留空时同样的跑法全绿 683/683——差异只来自配置，不是代码

### 根因分析（大白话）
`ai_core.set_transport(None)` 的语义是"**把测试注入收回、改用真实 transport**"，并不是"AI 不可达"。而这条测试把"没有注入"当成了"AI 坏了"来断言。以前它一直绿，是因为碰巧 `.env` 里 AI 配置为空 → `_get_transport()` 兜底到 `http://localhost:11434/v1`（本地 11434 沟不通）→ 连接被拒才走 #21。**测试的绿是靠"本机没有 ollama"这个环境巧合撑着的**，配一次真 key 它就变了性质。更糟的是：任何没有显式注入假 transport 的用例（不只这一条）在配置真 key 后都会_topic 外呼真网——单测从"确定性"变成了"运气"。

### 解决方案（给用户选）
**方案 A（建议）**：测试铁律级修复——`_guards` 类 autouse fixture 不再传 None，改为统一注入"必然抛 LLMUnavailable 的假 transport"（UnreachableTransport）；`set_transport(None)` 只允许出现在"真恢复"语义的 teardown 里。
- 优点：单测永远确定性、零外呼、零花钱；改动小（挪 fixture，不动产品代码）
- 缺点：要批量扫一遍所有 `set_transport(None)` 用例归位

**方案 B**：产品代码层修复——`_get_transport()` 在 `CLOUD` 模式且 `ai_base_url` 为空时直接抛"配置错误"，全局禁止兜底 11434。
- 优点：顺带消灭"空配置静默打 localhost"这类隐坑
- 缺点：被动触发面广，token 可能改变现有依赖 11434 兜底的行为预期

**方案 C**：轻量兜底——pytest 在 conftest 强制把 AI 环境指向不可达端点（进程级离线）。
- 优点：一行补丁，立即恢复确定性（本测试阶段基线即用"进程级覆盖离线"跑）
- 缺点：治标不治本，"测试=依赖环境"的本质没变

- **状态**：🟢 已修复（方案 A，2026-10-22 doc-dd-fix 登记；变更记录见上）

### 变更记录（doc-dd-fix）
- 2026-10-22：确认方案 A（测试 fixture 统一注入 UnreachableTransport）→ 开始修改（改 backend/tests/conftest.py 及相关用例归位 set_transport(None)，跑全量 pytest 验证确定性）
- 2026-10-22：**✅ 已修复，验证通过**。改动：
  - `backend/tests/conftest.py`：新增 `UnreachableTransport`（complete/stream 必抛 LLMUnavailable）+ 共享单例 `UNREACHABLE` + autouse 夹具 `_ai_unreachable_default`（setup/teardown 双端 `set_transport(UNREACHABLE)+reset_circuit()`，顺带消灭熔断跨测试泄漏）
  - 26 个测试文件机械归位：105 处 `set_transport(None)` → `set_transport(UNREACHABLE)`（"恢复真实 transport"语义在测试里已绝迹；需 AI 行为的用例继续显式注入假 transport）。抽样核对 test_check.py/test_t007_ai_core.py 归位后语义逐条一致
- 验证：`backend pytest -q`（不带任何 AI 环境覆盖，即复现触发口径）→ **2 failed, 681 passed, 2 xfailed**；2 个 failed 为 BUG-007（基线复跑证实与本次改动无关）；原 BUG-001 触发用例 `test_check.py::test_complete_without_transport_ai_unavailable` 由"配真 key 才变红"变为**确定绿**（push 类外呼在夹具层已不可能发生）
- 验证结论：方案 A 落位——单测恢复确定性、零外呼、零花钱；产品代码零改动

---

## BUG-007：test_t092_notice_dispatch 两个 push 用例与真实日历耦合，跨日后必红（BUG-001 改动验证时发现）

- **发现时间**：2026-10-22 10:xx
- **发现阶段**：doc-dd-fix BUG-001 方案 A 的全量 pytest 验证（对照基线复跑证实与本次改动无关）
- **严重程度**：P2（测试确定性缺陷非产品缺陷；自 2026-10-22 起两个用例全量跑必红）
- **BUG 描述**：`test_t092_notice_dispatch.py::test_push_leg_sends_and_marks_pushed` 与 `::test_push_dead_endpoint_fails_row_and_swallows_code` 期望"seed 行 + 本 tick 新产督学行"两行都被推送（前者 2 次调用、后者 4 次 2行×2尝试），实际只推了 seed 行——本 tick 内 `notify()` 新产行的 `created_at` 用**真实挂钟**（`notify`/`webpush._utc_now` 均取 `datetime.now`），而 `_freeze` 只冻结了 `ND._now_cst`（派发器时钟）。种子行的 created_at 由冻结点推导（冻结日 2026-10-21 窗口内✅），新行 created_at=真实今天 2026-10-22 → 不落在冻结日窗口 `[10-21 00:00, 10-22 00:00)` → push 辅路当天扫帧查不到新行 → 漏推 → 假红。
- **复现步骤**：
  1. 今天（2026-10-22）直接跑 `pytest tests/test_t092_notice_dispatch.py -q` → 2 failed, 12 passed
  2. `git stash` 后用基线（不含任何本次修改）复跑 → 同样 2 failed——与 BUG-001 修复无关，纯日历翻页
  3. 测试阶段基线（2026-10-21 跑）当日窗口恰好罩住挂钟 → 全绿，是"测试=依赖环境运气"同型问题
- **根因分析（大白话）**：造数/断言依赖"冻结的那一天"，但落库时间是真实今天。昨天跑起来刚好看不出问题，一过午夜就露馅——和 BUG-001 同family：绿不自觉靠环境日子撑着。
- **解决方案（给用户选）**
  **方案 A（建议）**：测试内冻结发件人面之外的"时间源头"——把 `notify()` 的 created_at 与 `webpush._utc_now()` 也挂可 monkeypatch 的 seam（或测试 monkeypatch `ND.notify` 的落行时间为 `_now_cst` 同源），settle 两用例跨日确定性。
  - 优点：根因=多时钟未同步；修一次永久跨日稳
  - 缺点：明补测试基建（webpush/notify 挂 seam 或测试侧 control；改动小）
  **方案 B**：测试侧绕行——seed 后把冻结日改为"真实今天"（把 `_cst(2026,10,21,…)` 参数化成测试运行当天），让窗口含挂钟行。
  - 优点：只改测试文件算式，不动产品 seam
  - 缺点：断言里硬编码的日期字串（payload 预期/窗口表）都要跟着改为动态推导，读起来费劲
  **方案 C**：暂记不修——接受这 2 例在非 2026-10-21 日期为已知红（回归口径加注）。
  - 优点：零改动
  - 缺点：全量回归永远 681/683，"全绿"判定被长期污染
- **状态**：🟢 已修复（方案 B，2026-10-22 doc-dd-fix 登记；变更记录见下）

### 变更记录（方案 B 落地，2026-10-22）

- 2026-10-22：`backend/tests/test_t092_notice_dispatch.py` 冻钟参数化「运行当日」（产品 seam 零改动，沿 test_notifications.py `_cst_at` 运行日当日先例）：
  - `_cst(y,mo,d,h,mi)` → `_cst(h, mi=0, *, day=None)`：默认 `datetime.now(_CST).replace(hour=…, minute=…, second/microsecond=0)`；`day` 仅跨日/异日用例显式传入（`datetime.combine(day, min.time())`）
  - 12 处冻结点调用全改运行日当日；硬编码断言日期字串（"2026-10-21"/"2026-10-22"）全改由冻结点/显式 day 变量 strftime 推导（first/second/late/cross_day/ensure_schedule payload 五处）；test_cross_day_resets_windows 改 day1=运行日、day2=运行日+1 天
  - head docstring 时区口径注记追加方案 B 说明（notify 新行落真挂钟、与冻结点恒同日，扫窗恒罩住——/min 跨午夜运行假说同先例）
- 验证：t092 文件 **14/14 passed**（原 2 failed 全转绿）；全量 `pytest -q`（backend）=**685 passed** 110.42s——原 683 面全绿 + adversarial 2 项 xfail 记录器转正参（BUG-002 域收口一并落账）；frontend vitest **242/242**。管线收官：BUG-001~007 全部 🟢，回归全绿

---

## BUG-002：并发双发 complete（或 complete×abort 同发）会崩出"cannot start a transaction within a transaction"→ 500 兜底

- **发现时间**：2026-10-21 16:xx
- **发现阶段**：S2 对抗性测试（新增 test_adversarial.py）
- **严重程度**：P1（用户真实可踩：学习页"学完了"双击即可触发；表现为 500 内部错误而非幂等回放）
- **BUG 描述**：检查完结判定 `complete.py` 设计了并发幂等护栏（UPDATE...WHERE status='running' 的 rowcount!=1 分支 → finished 回放 / aborted → #27），但**真并发**时两个协程都在同一个进程级 aiostory 连接上先后 `BEGIN IMMEDIATE`，先发未收口时后发 BEGIN → 裸 `sqlite3.OperationalError("cannot start a transaction within a transaction")`，脱出设计护栏，走全局 500 #3 兜底。
- **复现步骤**：
  1. LP 待检 → 开检（socratic）
  2. `asyncio.gather(complete(cid), complete(cid))`（同事件循环、共享单连接）
  3. `sqlite3.OperationalError: cannot start a transaction within a transaction` → 预期为 200×2 幂等回放
  4. complete×abort 同发同型
- **测试快照**：`backend/tests/test_adversarial.py`（以 xfail 记录器口径保留可见性；宿主修复后转正参）

### 根因分析（大白话）
一个进程只有一条 SQLite 连接（单用户本地应用，设计如此），两个请求同时进店，都想开自己的"事务小房间"。第一个还没办完手续，第二个抢着开门——门只装了一把锁，开门的人撞上了。代码里的幂等护栏是"店员对账进不了就回放"的逻辑，但撞门这事故发生得更早（BEGIN 阶段），护栏根本来不及起作用。T-008 改了 `isolation_level=None` 让 worker 的顺序活更顺，但没有给"同连接并发事务"加过保险——顺序单发没事，真并发就露馅。

### 解决方案（给用户选）
**方案 A（建议）**：`db.tx()` 加全局 `asyncio.Lock`（同进程同连接串行化）——撞门不再可能，护栏语义原样生效。
- 优点：最小改动、语义不变；单用户本地应用串行化完全够用
- 缺点：长事务会让并发请求排队（本应用事务都极短，可接受）

**方案 B**：连接池（每请求独立连接，WAL 下并发读+串行写）。
- 优点：正统解法，写路径天然排队
- 缺点：改动大，租户闸/单连接假设（T-004/T-008 关联面）要整体复盘

**方案 C**：`db.tx()` 捕获该 OperationalError 并转 AppError（#29/#3）+ 让客户端重试。
- 优点：止血快
- 缺点：治标——用户仍会看到一次失败后重试成功，体验差

- **状态**：🟢 已修复（方案 A，2026-10-22 doc-dd-fix 登记；变更记录见下）

### 变更记录（方案 A 落地）
- 2026-10-22：`backend/app/core/db.py`——写事务串行化锁 `_tx_lock()`（asyncio.Lock 按**事件循环缓存**，WeakKeyDictionary）：Lock 首次争用会把等待者绑定到当届循环，pytest-asyncio 每用例独立循环 + TestClient portal 会先后存活多个循环，跨循环复用同一把锁会在第二次争用抛 "bound to a different event loop"；而争用只在单循环内有意义（aiosqlite 连接归属打开它的循环），按循环取锁与"全局串行化"语义等价。`tx()` 全程持锁（BEGIN IMMEDIATE → commit/rollback），后来者在锁外排队——裸 "cannot start a transaction within a transaction" 在 BEGIN 阶段即不再可能，rowcount 幂等护栏原样生效
- **嵌套死锁排雷（改锁前）**：全仓 `db.tx()` 30 处调用面 + hooks 注册体约定核查（hooks.py:14「订阅体内禁止再开 db.tx()」、review_schedule.py 复用调用方连接、decompose 增 enqueue_within_tx 事务嵌套禁）——无嵌套 tx 路径，上锁无死锁面
- **test_adversarial.py 转正参（非(expected)-XPASS，直接摘除 xfail 记录器）**：因为 strict=False 下断言失败会静默装 xfail，此轮当场抓出 S2 文件两处失真——① test 2「complete 赢」分支断言写 `CHECK_ABORTED(#27)`，实际合同码=T-055 rule 4 的 `CHECK_NOT_RUNNING(#50)`（abort 输者按"对已收口检再 abort"收口码报错），已按合同修正；② 钩子载荷键笔误 `lp["id"]`→`lp["lp_id"]`（emit_check_mastered 载荷形态，complete.py emit 点）。另加 `_reject_bare()` 哨兵：tx 嵌套崩溃若回潮一律硬红，不再可被静默
- 验证：`pytest tests/test_adversarial.py -q` → 2 passed（双发 complete=两次 200 回放/落库恰一次/钩子恰一次；complete×abort=终局一致无 running 半迁）；全量 `pytest -q` → **683 passed, 2 failed**（仅 BUG-007 已知两例）80.16s——锁零回归、原 500 兜底路径（全局 handler）仍由既有 #3 面用例守护

---

## BUG-003：notifications/schema.py 是死代码（0% 覆盖、无人 import）

- **发现时间**：2026-10-21 16:xx
- **发现阶段**：S2 覆盖率分析（backend coverage 94%，单文件 notifications/schema.py 0%）
- **严重程度**：P2（契约面出现第二真相源风险，实际无运行行为影响）
- **BUG 描述**：`app/modules/notifications/schema.py` 定义了 `NotificationItem/NotificationsOut`（契约 §10 七字段形状），但 service/router 全部**手拼 dict 返回**，schema 从未被任何模块 import。契约字段保护落空=字段名字段序改了也不会红。
- **复现步骤**：`grep NotificationItem backend/app → 仅 schema.py 自己`；覆盖率 0%。

### 根因分析（大白话）
写接口的人按"手拼 dict"的旧习惯写了返回体，schema 文件是配套写好的契约书，但没人把它挂到路由上（`response_model=` 也没填）。文件躺在那里,看起来像有契约保护，实际上没人检查它。

### 解决方案（给用户选）
**方案 A（建议）**：`GET /notifications` 接上 `response_model=NotificationsOut`（exclude_none 口径），跑通契约面单测。
- 优点：契约保护真正生效；与 kbs/plans 等域的 response_model 用法对齐
- 缺点：需核对现有响应键序完全一致（若不一致会当场红=提前暴露漂移，正是要的）

**方案 B**：删掉 schema.py（B19 外加戏清理口径）。
- 优点：少一份假文件
- 缺点：契约面继续裸奔（手拼 dict 无校验）

- **状态**：🟢 已修复（方案 A，2026-10-22 doc-dd-fix 登记；变更记录见上）

### 变更记录（方案 A 落地）
- 2026-10-22：`router.py` 的 `GET /notifications` 接上 `response_model=NotificationsOut` + `response_model_exclude_none=True`（与 kbs/plans 域装饰器用法同款）——schema.py 从死代码变契约书（字段形状由 pydantic 兜底），biz_ref=None 行按 exclude_none 省略键（service 手拼 dict 与 NotificationItem 七键当场实核一致，无漂移）
- 契约面证据沉淀在 `test_t091_notifications.py::test_router_contract_surface`：biz_ref=None 行 → 恰六键（可省略键不出现）；带位行 → 恰七键且 `biz_ref={"type":"review","id":3}` 反序列化形态
- 验证：通知域五文件 `pytest` → 51 passed（仅 BUG-007 两例已知红与本案无关）；无需全量复跑（改动面=单路由标注，域面已全绿；终局全量回归统一收口步再跑）

---

## BUG-004：docs/ac-walkthrough.md 的"命令复现"引用了一批不存在的测试文件名（证据链失真）

- **发现时间**：2026-10-21 15:xx
- **发现阶段**：S1 映射表核验（对照磁盘实存）
- **严重程度**：P2（交付证据完整性问题：第三人按报告逐条重跑会跑出一堆 file-not-found）
- **BUG 描述**：walkthrough 至少 14 处引用的 pytest 文件名与仓库实证文件不符，例：`test_t036_points.py`→实存 `test_t034_points.py`、`test_t046_qa_sse.py`→实存 `test_t044_qa.py`、`test_t051_flow.py`→实存 `test_t051_check.py`、`test_t054_judge.py`→实存 `test_judge.py`/`test_t054_complete.py`、`test_t059_games.py`→（游戏桥面在 `test_t053_answers.py`+前端 minigame.test.ts）、`test_t061_records.py`→实存 `test_records.py`、`test_t065_range.py`→（并入 `test_records.py`）、`test_t071_dispatch.py`→实存 `test_t071_review_schedule.py`、`test_t074_due.py`→实存 `test_t074_review_query.py`、`test_t043_media_glitches.py`→实存 `test_t043_retry.py`、`test_t047_failure.py`→实存 `test_lesson.py`、`test_t081_events.py`→实存 `test_t081_events_batch.py`、`test_t086_recall.py`→（前端 RecallPanel 面在 `monitoring-components.test.ts`）、`test_t062_achieve.py`→实存 `test_achievement.py`。
- **复现步骤**：按 walkthrough 表格"复现证据"列逐条执行 `pytest <文件名> -q` → 多数报 "file not found"。

### 根因分析（大白话）
写走查文档时按"任务编号+功能口语"拼了一套测试文件名，没有逐一对照磁盘。测试内容大都在（对应实际文件），但命令写错了=证据不可重跑。文档驱动流程里"可命令复现"是硬通货，这批坏引用等于盖章的章是空心的。

### 解决方案（给用户选）
**方案 A（建议）**：walkthrough 按本测试阶段给出的真实文件映射表（.dd/_work/ac-mapping.md）逐条校正文件名与命令，重跑全部命令加跑痕。
- 优点：证据链恢复可信；工作量小（14 处替换）
- 缺点：无

**方案 B**：walkthrough 文件标注"文件名部分存疑"并指向本份测试报告的映射表。
- 优点：不改历史文件
- 缺点：证据仍需两跳对照，读者负担增加

- **状态**：🟢 已修复（方案 A，2026-10-22 doc-dd-fix 登记；变更记录见下）

### 变更记录（方案 A 落地）
- 2026-10-22：`docs/ac-walkthrough.md` 证据列按 `.dd/_work/ac-mapping.md` 逐条校正（16 处替换，涉及 14 个坏引用名）——`test_t036_points.py`→`test_t034_points.py`、`test_t043_media_glitches.py`→`test_t043_retry.py`、`test_t047_failure.py`→`test_lesson.py`、`test_t046_qa_sse.py`→`test_qa.py`+`test_t044_qa.py`、`test_t051_flow.py`→`test_t051_check.py`（+`test_t052_turns.py`）、`test_t054_judge.py`→`test_t054_complete.py`+`test_judge.py`（AC-009-2 加 `test_check.py`）、`test_t059_games.py`→`test_t053_answers.py`+`test_judge.py`（前端 minigame.test.ts 同面）/AC-010-2→`test_t055_abort.py`+`test_check.py`、`test_t062_achieve.py`→`test_achievement.py`、`test_t086_recall.py`→`test_t087_monitoring_redline.py`（RecallPanel 闭环=前端 monitoring-components.test.ts）、`test_t081_events.py`→`test_t081_events_batch.py`、`test_t071_dispatch.py`→`test_t071_review_schedule.py`（+`test_t072_review_dispatch.py`）、`test_t074_due.py`→`test_t074_review_query.py`、`test_t073_complete.py`→`test_t073_review_complete.py`（+`test_review.py`）、`test_t061_records.py`/`test_t065_range.py`→`test_records.py`（并入）；行内注释与关联任务列同步（T-036→T-034、T-053 等），head 加勘误注记一行
- 复跑（更正后命令等价集合，backend 36 文件一次批跑）：**384 passed, 2 failed**（仅 BUG-007 两例已知红）52.95s——证据列全部可重跑，无 file-not-found
- 同步修复撰写时引入的引号笔误一处（USB 事件体示例 JSON 键引号）

---

## BUG-005：检验页开场就"假离线"，所有按钮永远点不动（用户会以为应用坏了）

- **发现时间**：2026-10-22 09:0x
- **发现阶段**：S4 真浏览器 E2E（主穿越 run）——B5 检验续入用例卡死在按钮全禁用
- **严重程度**：P1（主路径功能不可用：整个检验页开场即死；单测 242/242 全绿也拦不住，属 mock 掩盖）
- **BUG 描述**：`frontend/src/pages/Check.vue:33` 原文 `const offline = computed(() => !session.online);` 但会话 store（stores/session.ts）导出的是 `offline`、`aiDegraded` 等，根本没有 `online` 字段。`session.online` 恒为 `undefined` → `!undefined` 恒 true → `offline` 永远为真 → 检验页所有受 offline 驱动的按钮（结束检验/中止检验/重试/继续检验/输入框等）全部 `:disabled` 死锁。
- **复现步骤**：
  1. 构建产物跑后端（dist 模式），登录取一个待检 LP → /check/:lpId
  2. 页面按钮全部禁用态、永远不解除（真浏览器截图/UI DOM disabled 证实）
  3. 对照：`npm run test`（vitest）全绿——单元里 store 被 mock，掩盖了该字段不存在

### 根因分析（大白话）
写页面时记忆里 store 是 `online`/`offline` 都有，顺手写了 `!session.online`。可 store 实际只提供 `offline`。因为 `!undefined` 恰好也是"真"，代码不报错、类型也拦不住（在线状态读成了离线），一上线就是"页面永远离线中"。单测把 store mock 成假对象，mock 里少个字段不会红——这类"字段拼错 + 缺省值恰好装得像真话"的组合，只在真浏览器 E2E 里露馅。

### 解决方案（给用户选）
**方案 A（建议，已按"临时改动例外"应用为 TEMP-FIX-1）**：改为 `computed(() => session.offline)`（读 store 真字段），dist 重建。
- 优点：一行修复，行为立刻恢复正常；E2E 主 run 已用此口径跑通 29/29
- 缺点：需回归确认其它页面没有同型 `session.online` 引用（已查：无其它引用）

**方案 B**：store 导出补 `online` 计算属性（= !offline），页面回退原写法。
- 优点：页面语义读得顺
- 缺点：改 store 面，需排查全站引用

**方案 C**：store 类型收窄为显式字段（禁 index 签名），让 `session.online` 直接编译报错。
- 优点：根治"拼字段名靠记忆"
- 缺点：store 类型小手术，改动面略大

- **状态**：🟢 已修复（方案 A=TEMP-FIX-1 正式化，2026-10-22 doc-dd-fix 登记；变更记录见下）

### 变更记录（方案 A 落地）
- 2026-10-22：`frontend/src/pages/Check.vue:33` 定版为 `const offline = computed(() => session.offline);`——TEMP-FIX-1 内容即本方案正式形态（零新代码差异，直接定版入库）；`session.offline` 为 store 真字段（stores/session.ts:102 导出、OfflineBanner online/offline 事件驱动）
- 残留核查：全站 `session.online` 引用=0 处（Check.vue 系唯一消费者，已改）；前端其余 `.online` 命中均为 `navigator.onLine`/props.offline/UploadZone online 等合法异维
- 验证：vitest 242/242（39 files）；真浏览器证据沿用 E2E 主 run（跑 TEMP-FIX-1=与本入库代码完全同口径）：`e2e-report.md §1/§4`——检验页按钮 enabled/交互可达（A16/A17 现场帧、F2 真会话 turns、B2b_offline_recovered.png）、29/29 PASS 现地可查 (.dd/_work/e2e/)

---

## BUG-006：检验页顶部"结束检验/中止检验/切换模式"三个按钮全都没反应（事件名对不上，quiz 会话永远收不了口）

- **发现时间**：2026-10-22 09:2x
- **发现阶段**：S4 真浏览器 E2E 跟进 run（F2/F3）——对真会话点按钮、采集 harlog 网络流证实
- **严重程度**：P1（核心交互三键失灵；客观题（quiz）/小游戏（game）会话在产品里**没有任何可用收口入口**——结束没反应、中止没反应，刷新后仍只有这对死按钮，会话永远停在 running）
- **BUG 描述**：ModeShell.vue 用蛇形命名 emit（`mode_change`/`abort_request`/`end_request`），EventBus 名与 Check.vue 的连字符监听（`@mode-change`/`@abort-request`/`@end-request`，Check.vue:94-96）不匹配。Vue 3 只自动桥接连字符↔驼峰，不做蛇形↔驼峰桥接：`abort_request` 需要父级 `onAbort_request`，而 `@abort-request` 编译产物是 `onAbortRequest` —— 永远不匹配，三个事件一个都到不了页面，确认中止卡片（v-if state.abortConfirm）永不出现，中止/结束的 POST 永远不发。
- **复现步骤**（真浏览器证据已采）：
  1. LP 待检 → 开检（任意模式）进入真会话（顶栏 `button.cta.abort` 存在且 enabled）
  2. JS 派发原生点击：`document.querySelector('button.cta.abort').dispatchEvent(new MouseEvent('click',{bubbles:true}))`
  3. 观察：`.abort-confirm` 恒 false；harlog 无 `/abort`、无 `/complete`；`GET /checks/{id}` 仍 `running`（evidence2.jsonl：`F3_ab_btn`、`F3_confirm_visible:false`、`bug006_final`；另 dbg 输出留档）
  4. 对照组：JS 点击 Check.vue 自家按钮 `.cta.end-turn`（就到这里出结果，不经 ModeShell）→ `POST /checks/{id}/complete` 正常发出、会话 finished —— 证明不是监听器整体失效，而是 ModeShell 三个事件失联
  5. 顶栏「结束检验」同法无响应（`bug006_probe` end_posts=[]）；LP256 连开 5 次 quiz 会话全部只能靠 API abort 收场（harlog tag N）
- **最痛场景**：quiz 会话 → 点「结束检验」没反应 → 「就到这里，出结果」只在对话检渲染 → 客观题做完无法得到判定，连中止退出都做不到；刷新后"已回到进行中的检验"依旧只有这对死按钮。

### 根因分析（大白话）
子组件把事件名写成"下划线风"，父页面把监听写成"横杠风"。Vue 的规矩：横杠会自动转驼峰配对，蛇形的下划线不参与转换——两种风格对不上号，事件像写错收件人的信，永远投递不出去。以前没发现是因为流程测试都直接调 services 层函数，没有一条"真挂载父听子发"的组件级用例。

### 解决方案（给用户选）
**方案 A（建议）**：统一事件命名横杠风——ModeShell 改 emit（`mode-change`/`abort-request`/`end-request`），Check.vue 监听保持现样。
- 优点：两文件内完成，行为即时恢复，顺带救活模式切换；与全站监听写法一致
- 缺点：无（纯重命名）

**方案 B**：Check.vue 监听改蛇形（3 处），ModeShell 不动。
- 优点：同样恢复
- 缺点：与 Vue 主流命名相悖，易再踩

**方案 C**：补组件级挂载测试（真监听断言 handler 被调），A/B 修复后永久防复发。
- 优点：与 A/B 叠加防回归
- 缺点：需一次测试基建小改动

- **状态**：🟢 已修复（方案 A，2026-10-22 doc-dd-fix 登记；变更记录见下）

### 变更记录（方案 A 落地，2026-10-22）

- **改动面**：`frontend/src/components/check/ModeShell.vue`——defineEmits 与 3 处 `emit()` 调用点（模式切 select、结束检验钮、中止检验钮）蛇形改横杠风（`mode-change`/`abort-request`/`end-request`）；Check.vue 连字符监听保持现样（本就正确）；全仓 grep 确认无其它蛇形 emit 消费面（唯一命中即本文件）。
- **验证**：
  - 静态：`npm run build` 通过（dist 203.72kB）；vitest **242/242**（39 文件）。
  - 真浏览器三键取证（`.dd/_work/e2e/verify_bug006.py`，playwright chromium + dist 真渲染；网络账本 `harlog6.jsonl` + 证单 `bug006-fix-verify.json` + 截图 G1~G4 现地 `.dd/_work/e2e/`）：预置 user-quiz 会话 cid=15 → rival 续入 → ModeShell「你选择的模式：选择题 ▾ 可改」三钮 enabled（A1/A2 ✅）→
    - **切换模式**：select 选费曼 → `POST /points/1/checks {"mode":"feynman"}` 200 → chip 变「费曼复述 ▾ 可改」＋DB `feynman/user/running`（mode-change 事件实锤送达，B1/B2 ✅）；
    - **中止检验**：确认卡出现（abort-request 实锤，C1 ✅）→ 确认 → `POST /checks/15/abort` 200 → DB `aborted` + LP 回待检（C2 ✅）；
    - **结束检验**（重开 cid=16）：`POST /checks/16/complete` 200 → AI judge → DB `finished` + judge_summary（"无作答记录与交互轮次……"）+ LP 置未学（end-request 实锤，D1 ✅）。
  - 计 **7/7 PASS**；真实 AI 同源仓库 .env 恰 4 次调用（quiz 内容×2、feynman 换模式、终局判定），与测试阶段 E2E 口径一致。
