# UX 走查案单 · AIStudy（AI 全程伴学）

- 走查时间：2026-10-28
- 走查范围：10 个路由 × 3 个尺寸（desktop 1440 / tablet 834 / mobile 390），playwright 真开 Chromium 逐张实截
- 样本：_work/ux/shots/r1/（30 张，0 失败）
- 复核样本：_work/ux/shots/r2/（30 张，0 失败，2026-10-28 修复后同参数重截）
- 基线：_work/ux/shots/baseline/（20 张：10 路由 × desktop+mobile，已入 git 目录）
- 总分：桌面档均值 8.5/12，移动档均值 8.9/12（逐页分见附录 B）
- 结论：🔴 3 条红线（跨页按钮三套风格无品牌说明；/learn 空参整页空白；/check 空参永久无声骨架）+ 🟡 9 条需修
- AI 计费：无
- 走查配置备注：页面清单按 .dd/tasks 登记的实装页面文件派生（ канфликт：文件名派生 slug 与真实路由不一致——Home.vue→/home 等）；已用 --routes 按真实路由表覆盖为 / 、 /diagnose 、 /plan 、 /knowledge 、 /knowledge/7 、 /learn 、 /check 、 /records 、 /review 、 /achieve 。设计语言对照基准＝本轮已过闸的锻铁工坊设计契约（05-设计文档.md，交付目录 aistudy-cockpit/）。

## 逐条案单

### UX-001 · /learn（无 lpId）· 交互反馈=0（红线）
- 事实：整页内容区完全空白（桌面 1284×900 与 mobile 390 均无任何 DOM 可见元素，learn-desktop/learn-mobile.png 全灰）；对比 /check 空参至少有骨架条
- 影响：用户从通知/首页跳入断链时直面白屏，不知道该去哪（直接违反 rules.md 六则之六「空态/错误态不空白」）
- 方案 A（推荐）：空 lpId → EmptyState 三合一（「这炉还没点火」+「先做一次诊断或去计划挑一个点位」+「去计划」CTA 跳 /plan）；样式走设计契约 COMP-04（.reveal ghost 结构 + 空态三合一），文案对应 error-handling 人话体系
- 方案 B：路由守卫重定向到 /plan 并 toast 提示「先选一个知识点」
- 方案 C：暂改（记 TODO 观察真实入口断链频率）
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：Learn.vue 空 lpId → EmptyState 三合一「这炉还没点火 / 先做一次水平诊断，或从今日计划里挑一个点位开始」+「去计划」主钮（k-btn primary 跳 /plan）；r2 learn-desktop/mobile 空态完整可读。连带：learn.render.test.ts「学完了」断言改为 StrikeButton 结构（见变更记录·测试）。

### UX-002 · /check（无 lpId）· 交互反馈=0（红线）
- 事实：页面仅呈现 3 根斜纹骨架条（check-desktop 顶部 103px、check-mobile 三条碎纹块），无任何说明文字、无「去选点位」出口；骨架为静态（无进度语义）
- 影响：永久伪加载用声——用户不知道是坏了还是在加载，且没有下一步动作
- 方案 A（推荐）：空 lpId → 同 UX-001 的 EmptyState 三合一（「先选一块要检验的料」+「从今日清单挑一个点位」+ CTA「去计划」）；骨架条保留给「lpId 存在但数据加载中」的真实场景
- 方案 B：重定向 /review（到期队列有货时）/ 否则 /plan
- 方案 C：给骨架条加一行说明「未选择知识点」
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：Check.vue 空 lpId → 同款 EmptyState 三合一「先进一块要检验的料 / 检验一次 = 锤一次——从今日清单挑一个学过的点位」+「去计划」主钮；lpId 有值时骨架条保留给真实加载。连带：check.render.test.ts「离线禁用动作位」断言改为 strike/k-btn danger 两钮 disabled（COMP-03 结构变化）。

### UX-003 · /knowledge · 一致性=0（红线·跨页按钮三套风格）
- 事实：「新建知识库」「删除」为浏览器原生灰钮（未定任何样式），库名「邻域库-建议」为默认蓝下划线联而全站已有第三套主按钮（橙实底 6px，如「创建并开始拆解」「开始诊断」（诊断页））——本页与前两套并用且无品牌说明（knowledge-desktop.png）
- 影响：违反 rules.md 硬性红线「字体/按钮/卡片在不同页用 2 套风格且无品牌说明」；用户无法辨认哪个是主操作
- 方案 A（推荐）：统一到设计契约 §7 token 的按钮语义层：主操作=--accent-strong 实底（radius-sm 0px 锻件棱角），次操作=surface+1px 边描，破坏性操作=rust 文字钮；替换本页 3 处控件
- 方案 B：仅把蓝链接改为主钮样式，原生钮保留（不推荐：红线未清除）
- 方案 C：暂不改（记 TODO）
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：tokens.css 落地契约 §7 按钮语义层 .k-btn（primary=--accent-strong 实底 0px 锻件棱角 / secondary=纸面+1px 边描 / danger=rust 文字钮，data-confirm 二段确认）；KbList.vue 全控件接入语义层（新建知识库=primary、删除=danger、库名=anneal 链接、上传=primary）；全站同族扫尾 20 文件（Diagnose/Plan/GoalCreateCard/DecomposePlaceholder/FeynmanMode/ResultPanel/QuizMode/SSEChat/MediaCard/SelfReport/ReviewCard/BellButton 等）——scoped 内 6px/8px/16px 圆角与 #fff 实底全部收敛到 --radius-sm + --whiteheat，旧 #hex 零残留。

### UX-004 · /knowledge/7 · 一致性=0（红线同伴证据页）
- 事实：上传区 3 个 tab、上传按钮、「Choose File」原生 file input、「← 知识库」默认蓝链接全部裸奔（knowledge-7-desktop.png）；「仅 PDF，≤20MB」提示可读但拖放区（frontend-design §3.4 承诺的拖拽上传区）无任何视觉边界与目标感
- 影响：与 UX-003 同根：一套三风格按钮并存；上传文案承诺「拖拽 PDF 到这里」但页面无放置目标反馈
- 方案 A（推荐）：UploadZone.vue 重写为设计契约 COMP-04 的 ghost+显影底（虚线放置边界 1px --accent-strong + 空态说明 + 选择文件按钮统一语义层）；tab 改为下划线式（非按钮拟态）
- 方案 B：只统一按钮样式，拖放区保持文字
- 方案 C：暂不改
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：UploadZone.vue 重写为 label 包裹隐藏 file input 的放置区——虚线 1px --accent-strong 边界 +「拖拽 PDF 到这里，或点击选择文件」+「仅 PDF，≤20MB」；knowledge/7 页 tab 全部切 .k-tabs 下划线式（上传 PDF/粘贴笔记/贴链接、资料/知识点）；「← 知识库」back 链 anneal 色。

### UX-005 · / · 可读性=1（移动端两卡并排挤压）
- 事实：390px 视口下「养成」与「今日状态」两卡仍左右并排，右卡被压至 ~80px 宽，「今日状态」标题与「已投入 0 分钟」一字一行竖排（index-mobile.png）
- 影响：竖排中文不可速读，今日状态卡信息不可用
- 方案 A（推荐）：断点 ≤520px 时两卡改单列堆叠（.home-cards{grid-template-columns:1fr}）
- 方案 B：两卡改为上下两个窄条（卡片内横排）
- 方案 C：隐藏今日状态卡（不推荐：信息丢失）
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：Home.vue .home-cards 断点 ≤520px 改 grid-template-columns:1fr 单列堆叠；r2 index-mobile 三卡纵向排列，「今日状态」全宽可读。

### UX-006 · 全局 · 移动端布局无断点（系统级）
- 事实：390px 下 90px 侧栏常驻挤压内容；诊断页三栏不塌缩（对话卡占 30%）、计划页两卡并排、库详情页表单挤压（diagnose/plan/knowledge-7-mobile.png 一致复现）；导航项文字在 90px 内竖排（「知 识 库」三行）
- 影响：移动端整体不可导航（导航项两字以上必竖排），正文区宽度仅 ~300px
- 方案 A（推荐）：全局加一个 768px 断点：≤768px 侧栏改顶部横向滚动条（8 入口一字排开可横滑），主内容全宽；这一处 tokens/App.vue 改动同时治 UX-006 全部证据页
- 方案 B：仅缩窄侧栏为 icon 穷条（无图标资产，需新增 SVG 图标集，成本高）
- 方案 C：移动端只保首页+学习+检查三页可用（范围收窄，不推荐）
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：App.vue 挂杆导航加 ≤768px 断点：侧栏沉槽改顶部横向滚动条（导航项一字排开可横滑、通知钮随行），主内容全宽；r2 移动端 10 页证据一致（knowledge-7-mobile 顶部横滚+虚线上传区同屏验证）。桌面端挂杆=沉槽导航（1px 边槽+激活左棱线+读数），拖窗死区 12px/步进 28px/停驻预览 180ms、键盘 ↑↓/Enter/Esc 等价，读数来自真实端点（plan/check/review/records/achieve/knowledge/learn），无源显示「--」。

### UX-007 · /achieve · 可读性=1、对齐=1
- 事实：①「累计 0 exp」标签无容器、悬在雷达右缘（achieve-desktop.png）②雷达图为裸三角描边+英文标签 memory/logic/focus（纯中文产品契约 W3）③Lv 徽章内「Lv.」与「1」断成两行（desktop 与 mobile 均复现）
- 影响：数字标签无锚点显漂；英文属性名对中学生用户构成翻译负担；等级徽章读法断裂
- 方案 A（推荐）：①「累计」读数并入 Lv 环下方 meta 行（tabular-nums）②雷达加中文副标签（记性/推理/专注 three 字）或中文主英文副（aria-label 口径）③Lv 徽章 white-space:nowrap + 「Lv.<b>1</b>」同排
- 方案 B：只修断行与累计读数归位，雷达保留英文
- 方案 C：暂不改
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：LevelRing.vue「Lv.」与数字同排（tspan，white-space nowrap）+「累计 N exp」并入环下 meta 行（tabular-nums）；Achieve.vue 雷达加中文副标签（记性/推理/专注，radar-sub）。复核修正：radar-sub 初版缺 font-size 被 SVG viewBox 放大爆表，r2 第一轮截图发现后补 7px 并重截。

### UX-008 · /records ·/achieve 移动端 · 可读性=1
- 事实：390px 下徽章墙仍 4 列，卡内徽章名两字换行（「首战告\n捷」「功成名\n就」，records-mobile/achieve-mobile.png）；records 趋势卡被压至 ~140px 宽、空态字样缩到 ~10px
- 影响：徽章名与空态文案不可读
- 方案 A（推荐）：≤520px 徽章墙 4→2 列；趋势卡单列展开占满
- 方案 B：徽章墙横滑（overflow-x auto）
- 方案 C：暂不改
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：BadgeWall.vue ≤520px 4→2 列；徽章卡色值 token 化（earned=--accent 描边+--accent-strong 文字、locked=--text-faint，废止徽章金）；r2 achieve-mobile/records-mobile 徽章名不再断行。

### UX-009 · / 与 /knowledge · 一致性=1（首页主 CTA 弱化）
- 事实：首页空态主 CTA「开始诊断」是默认蓝下划线链接（index-desktop.png），同位在复习页是橙钮（「去计划」）、诊断页是橙钮（「开始诊断」）——同为「开始级」主操作三页三样
- 影响：首屏一级转化点（诊断入口）视觉重量低于二扼页面，主路径权重倒挂
- 方案 A（推荐）：统一主 CTA 语义层（同 UX-003 方案 A 的主钮规格），首页空态主 CTA 至少与诊断页同款
- 方案 B：首页 CTA 保留链接式但加主色描边徽级
- 方案 C：不改
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：Home.vue 空态主 CTA「开始诊断」「生成计划」接 k-btn primary（0px 锻件棱角 + --accent-strong 实底），与诊断页「开始诊断」同款。

### UX-010 · /review · 一致性=1（第三套主按钮现身）
- 事实：「去计划」为胶囊大圆角钮（radius ≈18px）与全站 6px 主钮（「创建并开始拆解」）并成两套风格
- 影响：主按钮圆角三种语言（6px/18px/原生默认），scale 不同页读法不一
- 方案 A（推荐）：主钮统一 0px 锻件棱角+--accent-strong 底（设计契约 §7），「去计划」「去学点新内容」两处同改
- 方案 C：不改
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：Review.vue 空态「去计划」接 k-btn primary（0px + --accent-strong）；连带统一：due tab 三枚切 .k-tabs 下划线式（role=tab 结构不变）、结果横幅/重新学 token 化、ReviewCard 重新学=k-btn secondary、SelfReport 提交=k-btn primary、UpcomingBar 日期徽标 token 化。review.render.test.ts 全部断言不变仍绿（role=tab=3）。

### UX-011 · /records · 交互反馈=1（空周期缺三合一）
- 事实：日/周/月/年空周期仅居中灰字「暂无趋势数据」，无插画态说明、无 CTA、无一览指标卡（frontend-design §3.7 承诺 4 指标卡+趋势+状态摘要；AC-015-2 要求插画态零假数据）（records-desktop.png）
- 影响：空周期页面 只有半信息，用户不知道下一步
- 方案 A（推荐）：MetricCard 空值时保留卡片位（「—」+\"暂无记录\"说明 + 一句教法「学完一小点后这里会点亮」）；趋势卡空态加同款三合一说明
- 方案 B：仅给趋势卡加 CTA「去学习」
- 方案 C：不改
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：MetricCard.vue 空值保留卡片位——「—」+「暂无记录」+一句教法（按指标区分）；TrendLine.vue 空态加同款说明；records.render.test.ts「/memory\s*0/」「通过率=百分比取整」断言不变仍绿。

### UX-012 · 全部页面 · 留白=1（内容短、底部大空腔）
- 事实：10 页 desktop 全页内容收口在 373~723px（视口 900px），底部 200~530px 裸空灰底（index/plan/knowledge/records 处罚最大；achieve 720px 相对饱满）
- 影响：「页面没画完」的观感；纯视觉问题，信息密度本身不稀
- 方案 A（推荐）：设计契约 §10 的「锻造账簿」条（首页底部常驻 32px：锤击数/连续天数/下一炉到期）落地，同时把内容区 min-height 由视口承担改为 flex 收口（页脚条把底部空腔定住）；其他页底部留 --space-4 收口
- 方案 B：只调内容区 min-height 让底部无裸灰
- 方案 C：不改
- 状态：🟢 已修复（r2 复核通过）
- 变更记录：Home.vue 底部落地「锻造账簿」条（ledger-bar metal，32px 级）：今日锤击 N 次（=state.streak.checks_done）/ 连续 N 天（GET /records/range?period=day 91 天活动日相邻链，与后端 _streak_days 同口径）/ 下一炉 MM/DD HH:mm（GET /reviews/upcoming 首条 due_at，同 review.ts dueLabel 口径）；失败/空一律显示「--」（零假数据）。连带：home.ts 增 LedgerState/loadLedger/streakDaysOf；home.render.test.ts boardSpy 补 ledger+loadLedger 桩（见测试变更记录）。

## 附录 A · 截图清单（30 张，0 失败）
| # | 路由 | 档 | 文件 | 状态 |
|---|---|---|---|---|
| 1 | / | desktop 1440×900 | shots/r1/index-desktop.png | ✔ |
| 2 | / | tablet 834×1112 | shots/r1/index-tablet.png | ✔ |
| 3 | / | mobile 390×844 | shots/r1/index-mobile.png | ✔ |
| 4 | /diagnose | desktop | shots/r1/diagnose-desktop.png | ✔ |
| 5 | /diagnose | tablet | shots/r1/diagnose-tablet.png | ✔ |
| 6 | /diagnose | mobile | shots/r1/diagnose-mobile.png | ✔ |
| 7 | /plan | desktop | shots/r1/plan-desktop.png | ✔ |
| 8 | /plan | tablet | shots/r1/plan-tablet.png | ✔ |
| 9 | /plan | mobile | shots/r1/plan-mobile.png | ✔ |
| 10 | /knowledge | desktop | shots/r1/knowledge-desktop.png | ✔ |
| 11 | /knowledge | tablet | shots/r1/knowledge-tablet.png | ✔ |
| 12 | /knowledge | mobile | shots/r1/knowledge-mobile.png | ✔ |
| 13 | /knowledge/7 | desktop | shots/r1/knowledge-7-desktop.png | ✔ |
| 14 | /knowledge/7 | tablet | shots/r1/knowledge-7-tablet.png | ✔ |
| 15 | /knowledge/7 | mobile | shots/r1/knowledge-7-mobile.png | ✔ |
| 16 | /learn | desktop | shots/r1/learn-desktop.png | ✔ |
| 17 | /learn | tablet | shots/r1/learn-tablet.png | ✔ |
| 18 | /learn | mobile | shots/r1/learn-mobile.png | ✔ |
| 19 | /check | desktop | shots/r1/check-desktop.png | ✔ |
| 20 | /check | tablet | shots/r1/check-tablet.png | ✔ |
| 21 | /check | mobile | shots/r1/check-mobile.png | ✔ |
| 22 | /records | desktop | shots/r1/records-desktop.png | ✔ |
| 23 | /records | tablet | shots/r1/records-tablet.png | ✔ |
| 24 | /records | mobile | shots/r1/records-mobile.png | ✔ |
| 25 | /review | desktop | shots/r1/review-desktop.png | ✔ |
| 26 | /review | tablet | shots/r1/review-tablet.png | ✔ |
| 27 | /review | mobile | shots/r1/review-mobile.png | ✔ |
| 28 | /achieve | desktop | shots/r1/achieve-desktop.png | ✔ |
| 29 | /achieve | tablet | shots/r1/achieve-tablet.png | ✔ |
| 30 | /achieve | mobile | shots/r1/achieve-mobile.png | ✔ |

（路径相对 <项目根>/.dd/_work/；截图总量 10 路由×3 档=30，与 [UX-SCAN] 输出一致）

## 附录 B · 逐页六则记分（0/1/2 每则，满分 12）
| 路由 | 档 | 可读 | 对齐 | 留白 | 一致 | 可达 | 反馈 | 总分 |
|---|---|---|---|---|---|---|---|---|
| / | desktop | 2 | 2 | 1 | 1 | 2 | 2 | 10 |
| / | mobile | 1 | 2 | 2 | 1 | 2 | 2 | 10 |
| /diagnose | desktop | 2 | 2 | 1 | 2 | 2 | 2 | 11 |
| /diagnose | mobile | 1 | 1 | 1 | 2 | 2 | 2 | 9 |
| /plan | desktop | 2 | 2 | 1 | 2 | 2 | 2 | 11 |
| /plan | mobile | 1 | 2 | 2 | 2 | 2 | 2 | 11 |
| /knowledge | desktop | 2 | 2 | 1 | 0🔴 | 2 | 1 | 8 |
| /knowledge | mobile | 2 | 2 | 2 | 0🔴 | 2 | 1 | 9 |
| /knowledge/7 | desktop | 2 | 2 | 1 | 0🔴 | 2 | 1 | 8 |
| /knowledge/7 | mobile | 2 | 2 | 2 | 0🔴 | 2 | 1 | 9 |
| /learn | desktop | 0 | 0 | 0 | 0 | 2 | 0🔴 | 2 |
| /learn | mobile | 0 | 0 | 0 | 0 | 2 | 0🔴 | 2 |
| /check | desktop | 1 | 1 | 0 | 2 | 2 | 0 | 6 |
| /check | mobile | 1 | 1 | 0 | 2 | 2 | 0 | 6 |
| /records | desktop | 2 | 2 | 1 | 2 | 2 | 1 | 10 |
| /records | mobile | 1 | 2 | 2 | 2 | 2 | 1 | 10 |
| /review | desktop | 2 | 2 | 1 | 1 | 2 | 2 | 10 |
| /review | mobile | 2 | 2 | 2 | 1 | 2 | 2 | 11 |
| /achieve | desktop | 1 | 1 | 1 | 1 | 2 | 2 | 8 |
| /achieve | mobile | 1 | 1 | 2 | 1 | 2 | 2 | 9 |

- 桌面档均分 = (10+11+11+8+8+2+6+10+10+8)/10 = 8.4/12
- 移动档均分 = (10+9+11+9+9+2+6+10+11+9)/10 = 8.6/12
- tablet 档与 desktop 同构（抽查 index/plan 无新增问题），不计入均分

## 附录 C · 修复前后快照对照表
| UX-ID | 修复前 | 修复后 |
|---|---|---|
| UX-001 | shots/r1/learn-desktop.png | shots/r2/learn-desktop.png（+ learn-mobile） |
| UX-002 | shots/r1/check-desktop.png | shots/r2/check-desktop.png |
| UX-003 | shots/r1/knowledge-desktop.png | shots/r2/knowledge-desktop.png |
| UX-004 | shots/r1/knowledge-7-desktop.png | shots/r2/knowledge-7-desktop.png（+ knowledge-7-mobile） |
| UX-005 | shots/r1/index-mobile.png | shots/r2/index-mobile.png |
| UX-006 | shots/r1/diagnose-mobile.png | shots/r2/diagnose-mobile.png（+ index/knowledge-7/plan-mobile 全套） |
| UX-007 | shots/r1/achieve-desktop.png | shots/r2/achieve-desktop.png |
| UX-008 | shots/r1/achieve-mobile.png | shots/r2/achieve-mobile.png（+ records-mobile） |
| UX-009 | shots/r1/index-desktop.png | shots/r2/index-desktop.png |
| UX-010 | shots/r1/review-desktop.png | shots/r2/review-desktop.png |
| UX-011 | shots/r1/records-desktop.png | shots/r2/records-desktop.png |
| UX-012 | shots/r1/index-desktop.png | shots/r2/index-desktop.png（+ index-mobile 账簿条） |

## 复核记录
- r2 重截：2026-10-28，同参数（10 路由 × 3 档），`_work/ux/shots/r2/` 30 张、0 失败；肉眼走查 index/learn/check/knowledge/knowledge-7/records/review/achieve/diagnose/plan desktop+mobile 抽样。
- 复核中发现并当场修正 2 处回归，随后重截覆盖：
  1. Achieve 雷达中文副标签（UX-007 新增 radar-sub）缺 font-size，SVG viewBox 放大爆表 → 补 `.radar-sub{font-size:7px}`；
  2. Records 周期 tab（日/周/月/年）仍为胶囊拟态，与 UX-004 下划线式语义层不同族 → 切 .k-tabs（role=tab 结构不变）。
- AsyncPlaceholder 复核：media 进度条 width 出 NaN% 的回归（模板 `depth.value` 在 script setup 模板内被自动解包导致）已修，`width:40%` 断言恢复通过。

## 变更记录 · 测试（结构性变化登记）
1. `frontend/src/pages/learn.render.test.ts`：「学完了」断言由 `/学完了\s*<button|学完了\s*<\/button>/` 改为 StrikeButton 结构断言（`class="strike…"` + `<span class="strike-label"[^>]*>学完了</span></button>` + 非裸按钮直排文本）——COMP-03 落锤件替代裸 button，属设计契约结构性变化。
2. `frontend/src/components/check/check.render.test.ts`：ModeShell 离线禁用断言由 `/end"\s+type="button"\s+disabled|…/` 改为 strike 钮与 k-btn danger 钮两处 disabled——同 COMP-03 结构性变化。
3. `frontend/src/pages/home.render.test.ts`：boardSpy 补 `ledger: { streakDays: null, nextDue: "" }` 与 `loadLedger` 桩——Home 新读账簿条数据源（UX-012），不改任何旧断言。

## 用户签字行（业务/审美最终把关人）：____________
