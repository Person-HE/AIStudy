# 前端设计（frontend-design.md）

> **覆盖清单**：#4 游戏化视觉体系；#11 诊断/计划页；#15 知识库页；#20 学习页；#24 检页；#27 记录/成就页；#31 复习页；#35 监测埋点+介入弹窗+微游戏；#51 异步占位进度组件；#65 养成视觉。
> 约束：中文（W3 仅中文）；P2=游戏化激励但**知识区保持清晰可读**；仅 Web（响应式，桌面/移动浏览器）；对照原型 `.dd/prototype/index.html` 10 页。

## 1. 设计原则（P2、Q15）
- 双区视觉：**知识区**（正文/原文/题目）白底高对比、无装饰动效；**激励区**（进度/徽章/角色）活泼配色、轻动效。
- 配色：主色活力橙 `#FF7A45` + 辅助青 `#13C2C2`，中性灰底；徽章金 `#FAAD14`。文字区 `#262626`/白底。
- 字体：系统中文字体栈（PingFang/微软雅黑），无外部字体依赖（离线可读）。
- 全局反馈：所有异步有占位、所有错误有中文提示（对接 error-handling `message`）。

## 2. 路由与页面地图（8+2 页，对应原型 10 页）

| 路由 | 页面 | 主端点 | 原型页 |
|---|---|---|---|
| / | 首页（今日清单+督学状态+养成条） | GET /today, /achievement, /monitoring/status | 1 |
| /diagnose | 诊断（对话+测试题） | /diagnostics* (SSE) | 2 |
| /plan | 计划（目标/路线/周/日，拆解进度） | /goals/*, /plans | 3 |
| /knowledge | 知识库列表+上传 | /kbs*, /jobs/{id} | 4 |
| /knowledge/:kbId | 库详情（资料/知识点） | `/kbs/{id}/{docs\|points}` | 5 |
| /learn/:lpId | 学习页（视频/原文/动画+**答疑面板**） | /points/{id}/*, /qa (SSE), /jobs | 6 |
| /check/:lpId | 检页（四模式） | /points/{id}/checks, /checks/* | 7 |
| /records | 记录（日/周/月/年图表+趋势） | /records, /records/range | 8 |
| /review | 复习（到期队列+进行中） | /reviews* | 9 |
| /achieve | 成就（角色养成面板） | /achievement | 10 |

- 监测不占路由：埋点全局挂载；**强介入为全屏 overlay**（L2 弹窗 + 知识化微游戏，#35）。
- 全局态：离线横幅（#4 NETWORK_OFFLINE）；拆解生成中占位（flows §3）；AI 降级态顶部细条。

## 3. 页面规格

### 3.1 首页 /（督学驾驶舱）
- 区块：① 今日清单（点位卡片：标题/估时/状态徽标，点击进学习）② 养成条（level/exp/progress，来自 /achievement）③ 连续状态卡（今日分钟/是否已学，来自 /records?period=day）④ 到期复习红点（/reviews?due=today）。
- 空状态：未诊断 → 主 CTA「开始诊断」跳 /diagnose；无今日清单 →「生成计划」。
- 交互：点位完成态实时反映 status；批次刷新 30s 轮询。
- 恢复（AC-002-2）：session store 记 `last_lp_id`（进入学习页时写入）；重开若存在 → 首页顶部「继续上次学习」CTA 直达 `/learn/:lpId`；进度以 SQLite 为准，不丢失。

### 3.2 诊断页 /diagnose
- 布局：左=对话流（SSE 流式气泡），右=目标输入卡+进度（阶段：对话评估→测试题→结果）。
- 流程状态机（前端）：`idle → chatting(SSE token) → test(题目列表) → done(展示 level_assess/score/advice → CTA 生成目标)`。
- 异常：DIAGNOSIS_INPUT_INSUFFICIENT 表单级提示；SSE error → 重试按钮；离线禁用发起。

### 3.3 计划页 /plan
- 三栏：目标卡（描述+状态）｜路线（kp_order 时间线）｜周/日历（Plan→Checklist，点位 chips）。
- 拆解进行中：`/goals/{id}.decompose != ready` → 骨架屏 + 「AI 拆解中…」进度（jobs 轮询），失败显示 DECOMPOSE_FAILED 重试（#11）。
- 「拆更细」按钮 → /refine → 复用同一占位（AC-004-2）。

### 3.4 知识页 /knowledge、/knowledge/:kbId（#15）
- 列表页：知识库卡片（名称/资料数/知识点数）+ 新建弹窗（同名错误 KB_NAME_EXISTS 表单提示）+ 上传区（拖拽，accept=.pdf/粘贴笔记/贴链接；415/413 即时提示——AC-006-2）。
- 详情页：Tab1 资料（status 徽标 parsing/ready/failed + 重试）；Tab2 知识点列表（摘要+小点数）→ 展开小点进学习。
- 上传后每资料显示 jobs 进度条（#51 组件）。

### 3.5 学习页 /learn/:lpId（#20）
- 布局：主区（视频播放器/动画 canvas/原文阅读 Tab，默认展示已就绪的最强形态）｜右侧栏=**AI 答疑面板**（SSE 流式对话，历史来自 ai_conversation）｜顶部=小点标题+估时+养成条。
- 异步占位（#51）：`AsyncPlaceholder`：status=queued/running → 进度条+「生成中，不阻塞学习」；failed → 重试按钮+`{VIDEO/ANIMATION}_GENERATION_FAILED` 文案（AC-007-2：原文/动画/答疑仍可用）。
- 原文 Tab：以 `text.status` 驱动——`pending` → AsyncPlaceholder「原文生成中」（轮询 GET lesson 或 `text.job_id` → GET /jobs/{id}）；`failed` → 重试按钮（POST /points/{id}/lesson/media `{media_type:"text"}`）+ `TEXT_GENERATION_FAILED`(#44) 文案（视频/动画/答疑不受影响）；`ready` → 渲染 `original_text`（知识区白底无装饰动效，§1）。
- 答疑超范围：SSE error OUT_OF_KB_SCOPE → 气泡展示建议库列表（AC-008-2）。
- 「学完，去检验」CTA → POST /complete → 跳 /check/:lpId。

### 3.6 检页 /check/:lpId（#24）
- 四模式同一壳，切换内容组件：
  - 苏格拉底/费曼：对话流（SSE），底部作答框；
  - 做题：题卡+选项，单题提交；
  - 游戏：**知识化微游戏**组件（见 §4 MiniGame：quiz_fruit=选择题切水果、match=概念配对），作答经 `POST /checks/{id}/answers` 逐题提交，与对话 turns 同入 transcript。
- 模式来源徽标：`mode_source=user` 显示「你选择的模式 ▾ 可改」（R3 覆盖入口）；否则「AI 为你选择：{mode}」。
- 结束页：mastered → 庆祝动效+属性成长浮层（exp+）；not_mastered → 鼓励文案+「回去重学」（AC-009-2，回流未学）；abort（关页/退出游戏）→ 再进可重开（AC-010-2）。

### 3.7 记录页 /records、成就页 /achieve（#27）
- 记录：周期切换 Tab（日/周/月/年→ /records?period&value）；4 指标卡（掌握点/检次/通过率/分钟）+ 趋势折线（/records/range）+ 状态摘要卡（status_snapshot）。空周期 → 「本周无学习」插画态（AC-015-2，零假数据）。
- 成就：角色面板（level 大字、exp 条、属性雷达图 attributes、徽章墙 badges）+ 升级动画。行为数据清空后：成就不变，行为统计卡显示「已清零」（AC-011-2）。

### 3.8 复习页 /review（#31）
- 到期列表（due_at 排序，逾期红标）→ 进入=该 lp 快速重学+检混合流（复用 learn/check 组件）→ POST /reviews/{id}/complete → 结果反馈：kept →「记忆保持」+下一档时间；decayed →「需要加密复习」+ 新 due_at（AC-014-2）。
- 空状态：无到期 → 「无待复习」+ upcoming 7 天小日历（/reviews/upcoming）。

## 4. 组件库（关键件）

| 组件 | 用途 | 规格 |
|---|---|---|
| AsyncPlaceholder | 视频/动画/解析/拆解的占位进度（#51） | 进度条(progress)+阶段文案+失败重试 |
| SSEChat | 诊断/答疑/检对话共用 | token 增量渲染、断线重连（Last-Event-ID）、error 事件内嵌卡片 |
| GameBar | 养成条（level/exp/progress） | 首页/学习/检页复用，涨经验时跳动动效 |
| BadgeWall / StatRadar | 徽章墙 / 属性雷达 | 成就页 |
| MiniGame.quiz_fruit | 选择题=切水果（F13 知识内核） | 题干横幅、选项=水果，答对果切+分（读 answers 响应 correct）；作答回调走 /checks/{id}/answers |
| MiniGame.match | 概念-解释配对 | 同上 |
| FocusToast（L1） | 小提示（不打断） | 页内右下 toast，10min 冷却（前端与服务端双记） |
| FocusOverlay（L2） | 强介入弹窗+微游戏 | 全屏 overlay，由 /monitoring/focus 响应驱动（30min 冷却） |
| ErrorBanner / OfflineBanner | AI 降级 / 离线 | 顶部细条，展示 error message |
| EmptyState | 各页空态统一 | 插画+CTA |

## 5. 游戏化视觉体系（#4、#65）
- 进度条：今日完成率（清单 done/total）→ 首页顶部主进度；徽章：按 business-flows §7.1 里程碑常量表（first_master/master_10~100/streak_7/check_pass_50/review_keep_20/goal_done）自动授予，成就接口 `badges` 回读。
- 养成映射（PRD §3.3）：掌握小点 → exp+属性（memory/logic/focus）→ level 阈值表（config 锁死）→ 角色形象随 level 换装（资源按 level 目录预留）。
- 打怪升级隐喻落位：检通过=「击败」该点位守卫（结算页表现），不做 PvP/排行（W2）。
- 知识区不受游戏化污染（P2 红线）：原文/题目卡片无背景动效、无弹跳；庆祝动效仅结算层。

## 6. 监测埋点规格（#35、F11）
- tracker 全局：page_view（路由钩子）、click（委托捕获，x/y/tag）、scroll（节流 1s，scroll_ratio）、dwell（visibilitychange 分段）、focus_loss/focus_gain（页面切走/回来）、idle_tick（每 30s 上报零操作累计）。
- 上报：5s 或 20 条批量 POST /events/batch；**不注册任何输入内容监听**（仅允许白名单 meta，security §3）。
- watchdog（本地判定低延迟）：idle≥3min 触发 FocusToast（同时 POST focus 拿 AI 决策校正）；idle≥5min 或切走 → POST focus → action=minigame/popup 渲染 FocusOverlay。
- 介入完成回执：游戏作答完成 → POST /events/batch（`event_type=intervention`，meta={intervention_id, correct, game_type}，键在 security §3.1 白名单内）→ 服务端回写 `intervention_log.resolved`（契约 §9 回执约定）。

## 7. 状态管理与数据流
- Pinia stores：`session`（/me、设置、离线态、last_lp_id 恢复位）、`plan`（today/goals）、`kb`、`learn`（lesson/qa 流）、`check`、`record`、`gamify`（achievement）、`notice`（通知铃铛）。
- `last_lp_id` 持久化（AC-002-2 恢复位）：进入 `/learn/:lpId` 时写入 **localStorage 单键 `last_lp_id`**（仅此一个恢复值），应用启动时读回注入 session store；**不缓存任何课件正文/接口响应**（正文缓存仅 SW 静态资源，见 T-013），进度以 SQLite 为准。
- 约定：写操作后按需失效对应 store（非全局重拉）；jobs/媒体进度统一 2s 轮询至终态；SSE 仅在对应页面存活（路由离开即关流）。
- 错误处理：api 拦截器统一映射 `code→message` toast；4xx 进表单级；NETWORK_OFFLINE 全局横幅（AC-001-2 文案）。
