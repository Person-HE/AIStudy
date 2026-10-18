# 核心业务流程（business-flows.md）

> **覆盖清单**：#66 主循环（§1）；#67 状态机（§2）；#10/#46 诊断拆解（§3）；#14 上传扩写（§4）；#18 学流程（§5）；#23/#56/#69/#70 检与判定（§6）；M5 记录写入（§7）；#30/#60/#71 复习（§8）；#34/#64/#72/#94 监测介入（§9）；#54 模式选用（§6.1）；#2 AI 决策点标注（§10）。

## 1. 学习主循环时序（C1、P1）

```
用户            前端              后端               ai_core           SQLite
 │ 打开即用      │ GET /me → 固定本地 user_id            │                │
 │ 说想学什么 ──→│ POST /diagnostics ──────────────────→│ 诊断提问(SSE)   │
 │ 多轮对话+测试 ─┼─→ turns/complete ─────────────────→│ 水平评估 ──────→│ diagnostic_result
 │ 确认目标 ────→│ POST /goals ──────→ job: 拆解 ─────→│ 路线/周/日/小点 ─→│ goal→path→plan→checklist→lp
 │ 进入今日清单 ─→│ GET /today → POST lesson/complete ──→│                │ lp: 学习中→待检
 │ 学小点 ──────→│ GET lesson (视频/动画 job 异步) ───→│ 讲解生成         │ lesson_media
 │ 答疑 ────────→│ GET qa (SSE) ─────────────────────→│ 流式解答 ──────→│ ai_conversation
 │ 学完 ────────→│ POST /checks ─────────────────────→│ 选模式 → 检内容   │ lp: 待检→检中
 │ 作答/游戏 ───→│ turns/answers/complete ───────────→│ 判定+信号 ──────→│ check_session
 │                                    判定 mastered   │                │ lp→已掌握
 │                                    records 聚合 ───┼───────────────→│ learning_record/achievement
 │ 到期        │ review_dispatch job ────────────────→│ AI 微调 due ───→│ review_task
 │ 复习 ───────→│ POST /reviews/{id}/complete ───────→│ kept/decayed ──→│ lp: 需复习⇄已掌握
 └───────────────── 全程监测贯穿（§9）─────────────────────────────────────┘
```

- 关键路径与 PRD §4 逐字一致：诊断 → 拆解(A+) → 学 → 检(AI判定) → 记录 → 复习，监测实时嵌入每一步。
- **贯穿规则**：tracker 持续上报 behavior_event（§9.0）；任何环节 AI 调用失败的降级见 error-handling.md。

## 2. LearningPoint 状态机（R1）

状态集合与合法迁移以 `domain-model.md §4` 为唯一权威（两文档同源，无二义）。触发映射：

| 迁移 | 触发（接口/任务） | 守卫 |
|---|---|---|
| 未学→学习中 | GET /points/{id}/lesson 首次访问（幂等） | — |
| 学习中→待检 | POST /points/{id}/complete | status=学习中 |
| 待检→检中 | POST /points/{id}/checks | 无 running 检（CHECK_ALREADY_RUNNING） |
| 检中→已掌握 | POST /checks/{id}/complete，result=mastered | judge_signals 非空（R2） |
| 检中→未学 | 同上，result=not_mastered（AC-009-2 回流，PRD §5.1 补充规则） | 同上 |
| 检中→待检 | POST /checks/{id}/abort（同事务回退，B3） | 不判定、可重开检（AC-010-2） |
| 已掌握→需复习 | review_dispatch job：due_at 到期 | 遗忘曲线触发（R4） |
| 需复习→已掌握 | POST /reviews/{id}/complete，result=kept | AI 判定保持 |
| 需复习→学习中 | 用户点"重新学"→ GET lesson | 主动重学入口 |
| （自环）需复习→需复习 | result=decayed：状态不变，due_at 提前（更密集，AC-014-2） | ai_adjust<1 且间隔缩短 |

- 状态白名单校验在 data 层 `update_lp_status()`，非法→`INVALID_STATE_TRANSITION`。
- **事务原子性**：检结果落库、状态迁移、learning_record/achievement 更新在同一事务（constitution：写操作必须有事务）。

## 3. 诊断 → 拆解（F1、F2、#46）

```
POST /diagnostics {goal_text}
  → ai_core 生成首问（依据: goal_text） ── AI 决策点① 提问策略
  → 循环 turns：AI 对话评估（记录 ai_conversation）
     分支: AI 认为目标模糊（如"我想学点东西"）→ 追问澄清，不生成路线（AC-003-2）
  → kind=test_ready 附少量测试题（≤10 题）
  → complete {test_answers} → ai_core 评分+水平评估 → diagnostic_result
       {level_assess, score, advice}   ── AI 决策点② 水平评估
POST /goals {description, source_text, diagnostic_id}
  → 同步：为目标自动创建专属 KnowledgeBase（name="目标：{description前30字}"，
     仅归属拆解产物，用户可在知识页看到并管理；解决 KP 的 kb_id 归属，域模型 §2 kb_id NOT NULL）
  → job decompose（异步）: ── AI 决策点③ 极致细拆
        Goal → LearningPath(kp_order) → Plan(周) → ChecklistItem(日)
        → KnowledgePoint（挂上述目标 KB）→ LearningPoint（est_minutes 3~10）
  → 拆解完成守卫（#46）：若某 lp est_minutes>10 或 kp 仍可拆 → ai_core 强制继续拆，
     直到全部 est_minutes∈[3,10] 且无子结构 → status=ready
  → GET /goals/{id}.decompose=ready 前，/today 返回生成中状态（前端占位）
用户: "拆更细" → POST /goals/{id}/refine → 同 job 重拆（AC-004-2）
```

## 4. 上传 → AI 扩写（F2/F4、#14）

```
POST /kbs/{id}/docs（PDF/note/link）
  → 校验类型/大小（415/413 即时拒绝，不动知识库 — AC-006-2）
  → job parse_doc: 提取文本 → knowledge_doc(status=ready/failed)
   → job expand_doc（自动接续，调用 knowledge.expand_by_ai）: ── AI 决策点④ 扩写补体系
       产出 KnowledgePoint（含摘要/顺序）→ 每 KP 下 LearningPoint(3-10min)
       守卫: 至少 1 个 KnowledgePoint（AC-006-1），否则 job failed→ EXPAND_NO_POINT
  → 前端轮询 GET /jobs/{id} 呈现进度（F5）
分支: job failed → knowledge_doc.status=failed + error_code，可重试（POST docs 重建 job）
```

## 5. 学（F5、#18）

```
GET /today → 选小点 → GET /lesson
  → 原文同步返回 `original_text = learning_point.content`（已生成直接读本地，AI 不可达也可用）
     · content 为空 → 首次访问自动 enqueue gen_text（幂等，重复访问不重复入队）→ job 落库 content
     · gen_text failed → text.status=failed + error #44 TEXT_GENERATION_FAILED，lesson 页可重试；原文空不阻断视频/动画/答疑（AC-007-2 同语义）
  → video/animation 首次访问若无 media → 自动 enqueue gen_video/gen_animation
  → lesson_media: queued→running→ready（progress 上报）
  → 答疑 GET /qa（SSE）: ai_core 流式回答（上下文=该 lp 所属 kb）
     分支: 问题超 kb 范围 → SSE error OUT_OF_KB_SCOPE + 建议切换库（AC-008-2），不中断页面
     分支: 云端 AI 不可用 → error AI_UNAVAILABLE，原文/动画仍可用（AC-001-2 离线同理）
  → 用户点"学完" → POST /complete → 待检 → 自动/手动进入检（PRD：学完即检）
```

## 6. 检（M4、F7、F8、R2、R3、#23/#54/#56/#69/#70）

### 6.1 模式选用（R3，PRD §5.3 逐字）
| 内容类型（ai_core 判定——AI 决策点⑤） | 默认模式 |
|---|---|
| 概念类 | 费曼 或 苏格拉底 |
| 技能类 | 做题（quiz） |
| 枯燥/低动机 | 游戏（game，角色养成框架） |

- 用户在开检请求传 `mode` → `mode_source=user` 覆盖，AI 不再改判。
- 游戏模式=「知识即游戏元素」：选择题→切水果等，作答计入 transcript（F13/AC-010-1）。

### 6.2 判定分支（R2、F8）
```
POST /checks → 循环 turns（苏格拉底/费曼 SSE 实时返回 signals）/ POST answers（quiz/game 逐题入 transcript，返回 correct）
POST /checks/{id}/complete → ai_core 判定（AI 决策点⑥）:
  输入: transcript + signals{consistency, recall_completeness, turns, latency_ms}
  输出: result + judge_signals + judge_summary（依据说明，禁止无依据放行）
  ├─ mastered → lp 已掌握 → 事务: records 聚合 + achievement 成长 + review_dispatch 排期
  ├─ not_mastered → lp 回流 未学（AC-009-2），不入复习队列
  └─ 中途退出 → abort → status=aborted，同事务 lp 检中→待检，不判定可重进（AC-010-2）
```

## 7. 记录与成就写入（M5）

- 写入时机：每次检 complete（事务内）累加 `day/week/month/year` 四行 `learning_record`（upsert）；同时更新 `achievement`（同事务，constitution 一.15）。
- `status_snapshot`：**规则聚合**生成（本周期掌握点/检次/分钟 + 状态摘要），**非 AI 决策点、不落 ai_call_log**（ai_call_log purpose=8 项用途见 architecture §4.2 / constitution 二.4）。
- 无数据周期返回全 0（AC-015-2 不报错）。
- 行为数据与成就隔离：achievement 只由学习档案（learning_point/check_session/review_task/learning_record）驱动，清除 behavior_event 不影响（AC-011-2）。

### 7.1 养成常量表（F13、AC-011-1；字段落 achievement，domain-model §2）

> 全部常量在 `config` 只读（与 R8 同口径，不进任何设置接口）。等级/经验/属性/徽章的授予与推导规则以此表为唯一权威，实现期不得自行发明。

| 项 | 规则 | 常量（config 锁死） |
|---|---|---|
| exp | 每掌握 1 个小点 +10；复习 kept +2；decayed 不扣（防挫败） | `exp_per_point=10`、`exp_per_keep=2` |
| level | 按 exp 累计查阈值表升级；`progress` = 距下一级的完成度 0~1 | 阈值表 `level_thresholds[]`（下表，v1 只读；2026-10-18 任务阶段修复回改补值，已重新签字） |

**level_thresholds[]（L2~L10 累计 exp，升至该级所需总 exp）**

| 等级 | L2 | L3 | L4 | L5 | L6 | L7 | L8 | L9 | L10 |
|---|---|---|---|---|---|---|---|---|---|
| 累计 exp | 100 | 250 | 500 | 900 | 1400 | 2000 | 2800 | 3800 | 5000 |

> 定值依据：exp_per_point=10（首次掌握一小点 +10）→ L2≈首掌握 10 点；逐级间隔递增（150/250/400/500/600/800/1000/1200），与"掌握越多越难升"的养成节奏匹配；config 锁死不可调（R8 同口径）。`progress = (exp - prev_threshold) / (next_threshold - prev_threshold)`，L10 封顶 progress=1。
| attributes（0~100，**仅由学习档案推导**） | `memory = min(100, 掌握小点数 × 2)`；`logic = min(100, quiz 模式检通过次数 × 4)`；`focus = min(100, 连续有学习记录的天数 × 5)`（连续天数取自 learning_record，行为数据清除不受影响，AC-011-2） | `memory_per_point=2`、`logic_per_quiz=4`、`focus_per_day=5` |
| badges 里程碑 | **授予时机**：检 complete / 复习 complete / 目标完成的同一事务内评估，命中即写 `achievement.badges`（去重，只增不减） | 见下表 |

| badge_id | 触发条件 |
|---|---|
| first_master | 首次掌握 1 个小点 |
| master_10 / master_50 / master_100 | 累计掌握 10 / 50 / 100 个小点 |
| streak_7 | 连续 7 天有学习记录（learning_record day 口径） |
| check_pass_50 | 累计检通过 50 次 |
| review_keep_20 | 复习 kept 累计 20 次 |
| goal_done | 首个目标 status=done |

## 8. 复习调度（M6、R4、F10、#60/#71）

```
基线序列（R8 锁死）: 5min → 30min → 12h → 1d → 2d → 4d → 7d → 15d → 30d → (30d 封顶)
生成: 检 mastered 时按基线第 1 档建 review_task(due_at)
微调（AI 决策点⑦）: 每次检/复习完成 → ai_core 依 mastery/信号输出 ai_adjust(0.5~2.0)
  → due_at = 上次 due_at + 基线间隔 × ai_adjust；命中基线档位后移
到期: review_dispatch job 每 5 分钟扫 (status=pending, due_at<=now)
  → lp 已掌握→需复习 + 站内通知（+Web Push 若订阅）
复习: POST /reviews/{id}/complete → ai_core 判（AI 决策点⑦'）
  ├─ kept: lp 需复习→已掌握；exp 增长；生成下一档任务
  └─ decayed: 状态保持需复习，due_at 提前（更密集），mastery 下调（AC-014-2）
```

## 9. 监测与介入（M7、F12、R5、#64/#72/#94）

### 9.0 采集（全程）
- 前端 tracker 按 5s/20 条批量 POST /events/batch；仅元数据白名单（AC-013-2）；本地优先落 SQLite。

### 9.1 失焦分级（R5 护栏，PRD §3.2/§5.5）
| 级别 | 触发 | 动作 | 参数（D1/D3，ops-design 锁定默认值） |
|---|---|---|---|
| L0 正常 | 有持续交互 | 无 | — |
| L1 小提示 | 零操作 ≥ idle_ms（默认 3min） | 页内轻提示（toast），**不打断** | hint_cooldown_ms=10min |
| L2 强介入 | 零操作 ≥ strong_ms（默认 5min）或 switch_tab | 弹窗 + 知识化微游戏拉回 | 同目标冷却 30min 内不重复强介入 |
| AI 决策点⑧ | 每次 focus 上报 | ai_core 结合实时状态（当前 lp、当日进度、历史 intervention_log）输出 none/hint/popup/minigame + reason | 高频打断劝退风险由冷却+L1 优先兜底 |

```
watchdog 检测（前端本地, 低延迟）→ POST /monitoring/focus {trigger, duration_ms}
  → 冷却窗口内 → action=none（护栏）
  → 否则 ai_core 决策 → intervention_log 落痕
  → minigame: 返回游戏 payload（quiz_fruit 等，题库=当前 lp 相关知识点，F13 知识内核）
  → 用户完成游戏作答 → POST /events/batch（event_type=intervention，meta={intervention_id, correct, game_type}，白名单见 security §3.1）回执 → intervention_log.resolved=1，作答元数据同批落 behavior_event
```

- 护栏红线（防劝退）：强介入仅限关键失焦事件；L1 永不升级为弹窗；冷却参数 R8 锁死不可调（用户侧）。

## 10. AI 决策点汇总（P1：AI 全程参与每模块）

| # | 决策点 | 所属模块 | 输入（实时状态） | 输出 |
|---|---|---|---|---|
| ① | 诊断提问策略 | 定 | goal_text、对话史 | 追问/出题 |
| ② | 水平评估 | 定 | 对话+测试作答 | level_assess/score/advice |
| ③ | 极致细拆 | 定 | 诊断结果、kb 结构 | path/plan/checklist/lp 树 |
| ④ | 扩写补体系 | 知识 | 资料原文 | KDoc/KP/LP 生成 |
| ⑤ | 检模式选择 | 检 | lp 内容类型、历史动机信号 | mode |
| ⑥ | 学会判定 | 检 | transcript+signals | result+依据 |
| ⑦/⑦' | 复习微调与保持判定 | 复习 | mastery、历次信号 | ai_adjust、kept/decayed |
| ⑧ | 介入动作 | 监测 | 失焦事件、当日进度、介入史 | none/hint/popup/minigame |
| — | 答疑/讲解 | 学 | 上下文 kb、lp | 流式回答、媒体脚本 |

（逐行对应 architecture §4.2 / PRD §7.1 的 **8 项用途**，合计落在诊断、定路线、知识扩写、学、答疑、检判定、复习微调、监测实时决策之内；每点调用落 ai_call_log，purpose 枚举恰 8 项，禁止增列——constitution 二.4。`status_snapshot` 由 §7 规则聚合生成，非 AI 决策点，不在本表。）
