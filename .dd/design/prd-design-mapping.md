# PRD → 设计文档映射表（设计阶段工作底稿）

> 用法：逐条对照 PRD 写设计，写完一条改 ✅。三个校验问题（漏/对应/加戏）全过才开始写内容。
> 建表时间：2026-10-16 ｜ 依据：已签字 PRD（2026-10-16 版，含 §3.1 交付顺序）

## 一、PRD 条目清单（设计相关，共 49 条）

### §1.4 设计原则
- P1 AI 全程参与每一模块，基于实时状态做决策与输出
- P2 游戏化激励（角色养成）为核心驱动，知识区保持清晰可读
- P3 隐私底线：行为数据本地优先、输入不存明文、用户可一键清除

### §3.1 Must（七大模块 + 交付）
- M1 定：诊断前置 + 极致细拆，产出 Goal/LearningPath/Plan/ChecklistItem/LearningPoint
- M2 知识：多知识库 + 上传（PDF/笔记/链接）+ AI 扩写补体系
- M3 学：按路线学，AI 产出视频/原文/动画图解 + AI 答疑（AIConversation，异步生成）
- M4 检：小点学完即检，四模式 AI 自动选（可覆盖），AI 综合判定 + 可量化信号
- M5 记录：日/周/月/年聚合，LearningRecord + Achievement
- M6 复习：艾宾浩斯基线 + AI 微调，ReviewTask
- M7 监测：全量采集（不含明文）+ 本地优先 + 一键清除 + AI 实时强介入 + 知识化微游戏 + 护栏
- M8 交付顺序：定→知识→学→检→记录→复习→监测（分期不分范围）

### §3.1 Should / Won't
- S1 多角色/多用户/共享（非 v1，仅数据层预留）
- W1~W7 Won't：支付、PvP 排行、多语言、第三方登录、社交好友、内容商城、移动 App

### §3.2 模块细节
- F1 诊断：对话 + 少量测试题 → DiagnosticResult
- F2 拆解层级：Goal→Path→Plan(周)→ChecklistItem(日)→KnowledgePoint→LearningPoint(3-10 分钟)
- F3 多知识库学时任选其一
- F4 上传三类来源 + AI 扩写生成新 Doc/Point
- F5 学交付物异步生成，占位 + 进度，不阻塞
- F6 答疑落 AIConversation；知识库范围外问题提示
- F7 检四模式：苏格拉底/费曼/做题/游戏，用户可覆盖
- F8 学会判定：AI 综合判定，须引用可量化信号，不锁硬百分比
- F9 记录四周期聚合（日/周/月/年）
- F10 复习基线序列：5分/30分/12时/1天/2天/4天/7天/15天/30天 + AI 微调
- F11 采集字段：点击/停留/滚动/页面路径/时间戳 + 元数据（无输入明文）
- F12 强介入：关键失焦→弹窗 + 知识化微游戏；日常小提示；**N 值设计阶段定**
- F13 游戏化 UI：进度条/徽章/活泼配色；掌握度=角色属性成长

### §4 核心流程
- C1 学习主循环：诊断→定→学→检→记录→复习（监测贯穿）

### §5 业务规则
- R1 LearningPoint 状态机 6 态 + 检未通过：检中→未学
- R2 学会判定规则（量化信号兜底）
- R3 检模式选用（AI 自动 + 用户覆盖）
- R4 复习调度（基线 + 掌握度微调）
- R5 监测与介入规则（强介入限关键失焦，日常小提示）
- R6 单角色 + 所有实体带 user_id 多租户预留
- R7 数据删除：软删为主，恢复窗口设计阶段定
- R8 参数锁死：遗忘基线/监测灵敏度/提醒频率不开放调节

### §6 非功能
- N1 单用户本地为主，架构按多租户数据隔离预留
- N2 AI 文本流式输出；视频/动画异步 + 占位进度
- N3 本地优先存储；AI 云端 API 主用 + 自托管本地可选
- N4 隐私合规：不存输入明文、可一键清除
- N5 本地自动备份 + 手动导出 JSON；站内 + Web Push 通知

### §7 外部集成
- I1 AI 模型后端 8 项用途（诊断/定路线/扩写/学/答疑/检判定/复习微调/监测决策）
- I2 通知双渠道（站内 + Service Worker Push）
- I3 v1 不登录，固定本地 user_id
- I4 无支付集成

### §8 数据实体
- E1 17 实体：User, KnowledgeBase, KnowledgeDoc, KnowledgePoint, LearningPoint, Goal, LearningPath, Plan, ChecklistItem, CheckSession, ReviewTask, BehaviorEvent, LearningRecord, Achievement, DiagnosticResult, AIConversation, Notification

### PRD 移交设计阶段的悬决项（均已定值）
- D1 监测强介入阈值 N（§3.2 监测、§5.5）→ **已定**：idle=3min / strong=5min 或切走（ops §2 + flows §9.1）
- D2 软删恢复窗口周期（§5.7）→ **已定**：30 天（security §5）
- D3 监测灵敏度、提醒频率默认值（§5.8 锁死）→ **已定**：见 ops §2 冻结表（提醒 ≤4 条/日）
- D4 v1 固定 user_id 的生成与识别方式（§2.2、§7.3）→ **已定**：首访自动创建+签名 cookie+device_fp（security §2）

---

## 二、映射表（PRD 条目 → 设计文档.章节）

| # | PRD 条目 | 设计文档 | 章节 | 状态 |
|---|---|---|---|---|
| 1 | P1 AI 全程参与 | architecture.md | §3 模块表（ai-core 横切）+ §4.2 | ✅ |
| 2 | P1 AI 全程参与 | business-flows.md | §10 AI 决策点标注（①~⑧） | ✅ |
| 3 | P1 AI 全程参与 | constitution.md | 二.1/二.3 必须做（超时/兜底/结构校验） | ✅ |
| 4 | P2 游戏化激励 | frontend-design.md | §1/§5 游戏化视觉体系 | ✅ |
| 5 | P2 游戏化激励 | constitution.md | 一.10 不许做（知识区不得过度装饰） | ✅ |
| 6 | P3 隐私底线 | security-design.md | §3 行为数据隐私（白名单/禁键） | ✅ |
| 7 | P3 隐私底线 | ops-design.md | §6 本地存储与清除运维 | ✅ |
| 8 | M1 定 | interaction-spec.md | §3 诊断/拆解 API 组 | ✅ |
| 9 | M1 定 | domain-model.md | §2 Goal/Path/Plan/ChecklistItem/LearningPoint 表 | ✅ |
| 10 | M1 定 | business-flows.md | §3 诊断→拆解流程 | ✅ |
| 11 | M1 定 | frontend-design.md | §3.2 诊断页 / §3.3 计划页 | ✅ |
| 12 | M2 知识 | interaction-spec.md | §4 知识库/资料 API 组 | ✅ |
| 13 | M2 知识 | domain-model.md | §2 KnowledgeBase/KnowledgeDoc/KnowledgePoint 表 | ✅ |
| 14 | M2 知识 | business-flows.md | §4 上传→扩写流程 | ✅ |
| 15 | M2 知识 | frontend-design.md | §3.4 知识库页 | ✅ |
| 16 | M3 学 | interaction-spec.md | §5 学习内容/答疑 API（SSE） | ✅ |
| 17 | M3 学 | domain-model.md | §2 AIConversation 表 + lesson_media | ✅ |
| 18 | M3 学 | business-flows.md | §5 学流程 + 异步生成 | ✅ |
| 19 | M3 学 | error-handling.md | §2 VIDEO_GENERATION_FAILED(#18) 等 | ✅ |
| 20 | M3 学 | frontend-design.md | §3.5 学习页（含答疑面板） | ✅ |
| 21 | M4 检 | interaction-spec.md | §6 检会话 API 组 | ✅ |
| 22 | M4 检 | domain-model.md | §2 CheckSession 表（含 judge_signals） | ✅ |
| 23 | M4 检 | business-flows.md | §6 检流程 + 判定信号 | ✅ |
| 24 | M4 检 | frontend-design.md | §3.6 检页（四模式） | ✅ |
| 25 | M5 记录 | interaction-spec.md | §7 记录/成就查询 API | ✅ |
| 26 | M5 记录 | domain-model.md | §2 LearningRecord/Achievement 表 | ✅ |
| 27 | M5 记录 | frontend-design.md | §3.7 记录页 / 成就页 | ✅ |
| 28 | M6 复习 | interaction-spec.md | §8 复习任务 API | ✅ |
| 29 | M6 复习 | domain-model.md | §2 ReviewTask 表 | ✅ |
| 30 | M6 复习 | business-flows.md | §8 复习调度与回流 | ✅ |
| 31 | M6 复习 | frontend-design.md | §3.8 复习页 | ✅ |
| 32 | M7 监测 | interaction-spec.md | §9 行为上报 / 介入 API | ✅ |
| 33 | M7 监测 | domain-model.md | §2 BehaviorEvent 表 + intervention_log | ✅ |
| 34 | M7 监测 | business-flows.md | §9 失焦检测→强介入流程（含护栏） | ✅ |
| 35 | M7 监测 | frontend-design.md | §6 监测埋点 + §4 Focus 组件/微游戏 | ✅ |
| 36 | M7 监测 | security-design.md | §3 采集边界（无明文）+ §5 一键清除 | ✅ |
| 37 | M7 监测 | ops-design.md | §2 N 值/灵敏度配置项（D1=3min/5min，D3 提醒频率） | ✅ |
| 38 | M8 交付顺序 | architecture.md | §6 分期交付说明 | ✅ |
| 39 | S1 预留 | architecture.md | §5 多租户预留设计 | ✅ |
| 40 | S1 预留 | domain-model.md | §5 全表 user_id 字段 | ✅ |
| 41 | W1~W7 Won't | constitution.md | 一.8 不许做（红线清单） | ✅ |
| 42 | W1~W7 Won't | architecture.md | §7 边界说明（不做清单） | ✅ |
| 43 | F1 诊断 | interaction-spec.md | §2 POST 诊断会话 API | ✅ |
| 44 | F1 诊断 | domain-model.md | §2 DiagnosticResult 表 | ✅ |
| 45 | F2 拆解层级 | domain-model.md | §1/§3 层级关系与外键 | ✅ |
| 46 | F2 拆解层级 | business-flows.md | §3 拆解到不可再分校验 | ✅ |
| 47 | F3 多库任选 | interaction-spec.md | §4 知识库切换参数（路径 kb_id） | ✅ |
| 48 | F4 上传+扩写 | business-flows.md | §4 解析→扩写异步任务 | ✅ |
| 49 | F4 上传+扩写 | error-handling.md | §2 UNSUPPORTED_FILE_TYPE(#14) 等 | ✅ |
| 50 | F5 异步生成 | ops-design.md | §3 后台任务 worker 设计 | ✅ |
| 51 | F5 异步生成 | frontend-design.md | §4 AsyncPlaceholder 占位与进度 | ✅ |
| 52 | F6 答疑范围 | interaction-spec.md | §5 答疑 SSE API | ✅ |
| 53 | F6 答疑范围 | error-handling.md | §2 OUT_OF_KB_SCOPE(#24) | ✅ |
| 54 | F7 四模式 | business-flows.md | §6.1 模式选用规则 | ✅ |
| 55 | F7 四模式 | interaction-spec.md | §6 模式覆盖参数（mode/mode_source） | ✅ |
| 56 | F8 判定信号 | business-flows.md | §6.2 判定信号清单 | ✅ |
| 57 | F8 判定信号 | constitution.md | 一.11 + 二.3 必须做（判定须带依据） | ✅ |
| 58 | F9 四周期 | domain-model.md | §2 LearningRecord 周期字段 | ✅ |
| 59 | F9 四周期 | interaction-spec.md | §7 周期查询参数 | ✅ |
| 60 | F10 复习基线 | business-flows.md | §8 基线序列 + 微调算法位 | ✅ |
| 61 | F10 复习基线 | ops-design.md | §2 基线参数锁定 | ✅ |
| 62 | F11 采集字段 | domain-model.md | §2 BehaviorEvent 字段 | ✅ |
| 63 | F11 采集字段 | security-design.md | §3 元数据白名单/禁键边界 | ✅ |
| 64 | F12 强介入 | business-flows.md | §9 介入时序 + 护栏分级 | ✅ |
| 65 | F13 游戏化 UI | frontend-design.md | §5 养成体系视觉 | ✅ |
| 66 | C1 主循环 | business-flows.md | §1 主循环时序图 | ✅ |
| 67 | R1 状态机 | business-flows.md | §2 LearningPoint 状态机（含回流未学） | ✅ |
| 68 | R1 状态机 | domain-model.md | §4 状态字段 + 合法迁移约束 | ✅ |
| 69 | R2 学会判定 | business-flows.md | §6.2 判定分支 | ✅ |
| 70 | R3 模式选用 | business-flows.md | §6.1 自动选 + 覆盖分支 | ✅ |
| 71 | R4 复习调度 | business-flows.md | §8 调度状态流 | ✅ |
| 72 | R5 监测介入 | business-flows.md | §9 强介入/小提示分级 | ✅ |
| 73 | R6 数据隔离 | security-design.md | §4 user_id 隔离策略 | ✅ |
| 74 | R6 数据隔离 | domain-model.md | §5 全表 user_id + 索引 | ✅ |
| 75 | R7 软删 | security-design.md | §5 删除与恢复窗口（D2=30 天） | ✅ |
| 76 | R7 软删 | domain-model.md | §2 deleted_at 字段（全业务表） | ✅ |
| 77 | R8 参数锁死 | constitution.md | 一.9 不许做（不许开放调节接口） | ✅ |
| 78 | R8 参数锁死 | ops-design.md | §2 默认值表（D1/D3 定值） | ✅ |
| 79 | N1 多租户预留 | architecture.md | §5 数据隔离架构 | ✅ |
| 80 | N2 流式/异步 | interaction-spec.md | §5 SSE 契约 | ✅ |
| 81 | N2 流式/异步 | ops-design.md | §5 首字延迟/媒体进度指标（超时矩阵见 error-handling §4） | ✅ |
| 82 | N3 部署位置 | architecture.md | §4.1 部署形态（单机本地优先） | ✅ |
| 83 | N3 部署位置 | ops-design.md | §1 部署 + §4 AI 后端切换配置 | ✅ |
| 84 | N4 隐私合规 | security-design.md | §7 合规清单 | ✅ |
| 85 | N5 备份导出 | ops-design.md | §6 自动备份 + JSON 导出 | ✅ |
| 86 | N5 通知 | interaction-spec.md | §10 通知 API + Push 订阅 | ✅ |
| 87 | N5 通知 | ops-design.md | §7 SW/Push 运维 | ✅ |
| 88 | I1 AI 后端 8 用途 | architecture.md | §4.2 AI 接入层设计 | ✅ |
| 89 | I1 AI 后端 8 用途 | ops-design.md | §4 模型切换/降级/监控 | ✅ |
| 90 | I2 通知双渠道 | ops-design.md | §7 推送通道配置（VAPID/降级链） | ✅ |
| 91 | I3 不登录 | security-design.md | §2 本地会话与固定 user_id（D4 定值：签名 cookie+device_fp） | ✅ |
| 92 | I4 无支付 | constitution.md | 一.8 不许做（含支付） | ✅ |
| 93 | E1 17 实体 | domain-model.md | §1~§2 全部表结构（17+6） | ✅ |
| 94 | D1 N 值 | ops-design.md §2 + business-flows.md §9.1 | idle=3min / strong=5min 或切走，冷却 10/30min | ✅ |
| 95 | D2 软删窗口 | security-design.md | §5 恢复周期=30 天（定值） | ✅ |
| 96 | D3 默认值 | ops-design.md | §2 灵敏度/提醒频率默认值（≤4 条/日） | ✅ |
| 97 | D4 user_id 生成 | security-design.md §2 + domain-model.md §2 | 首访自动创建+签名 cookie+device_fp | ✅ |
| 98 | 错误场景总表 | error-handling.md | §2 错误码总表 1~50 连续 + §3 AI 兜底（2026-10-18 扩表 45~50，已重新签字） | ✅ |
| 99 | 模块划分 | architecture.md | §3 模块表 + §8 目录结构 | ✅ |
| 100 | 部署观察 | ops-design.md | §1 部署 + §8 日志/监控 | ✅ |
| 101 | R7/N5 数据删除与导出（PRD §5.7/§6.5） | interaction-spec.md | §11 数据与隐私 API | ✅ |

## 三、映射表校验（写内容之前）

- ✅ **漏**：PRD §1.4/§3/§4/§5/§6/§7/§8 全部 49 条条目在表中（P×3、M×8、S/W×2、F×13、C×1、R×8、N×5、I×4、E×1、D×4，对应映射行 #1~#97）；**计数口径（唯一声明处）**：条目 49 条 + 兜底行 #98~100（3 行）+ R7/N5 的 API 落位补录行 #101（不另计条目）= 映射表 **101 行**；PRD §2 角色、§9 验收属测试阶段承接，本表不映射（非加戏理由：验收由 doc-dd-testing 承接）。
- ✅ **对应**：每行均有明确设计文档 + 章节，无"待定"占位。
- ✅ **加戏**：表中无 PRD 未要求的功能项；#98~100 为 8 通用问题框架必需（error-handling/architecture/ops 的整体章节），非功能加戏；#101 为 PRD §5.7/§6.5 已有条目的 API 落位补录（R7/N5），非新增功能。

**校验结论：通过，可开始逐条写设计内容。**

---

## 四、设计包签字栏
- 设计确认人：已确认 by 用户 · 2026-10-17 12:15
- 确认时间：2026-10-17 12:15
- 确认方式：doc-dd-validator（stage=design，干净对话）校验 🟢 通过 + 关键决策摘要 6 条逐条确认
- 覆盖文档：ADR-001 + architecture / domain-model / interaction-spec / business-flows / error-handling / security-design / ops-design / frontend-design / constitution（共 9 份设计文档 + 映射表）
- 签字范围：以上文档整体作为任务阶段（doc-dd-tasks）与实现阶段的唯一设计依据；修订须走 doc-dd-fix 并重校验。

### 任务阶段回改重新签字（D1~D7）
- 重新签字人：已确认 by 用户 · 2026-10-18
- 确认时间：2026-10-18
- 确认方式：doc-dd-validator（stage=tasks）第 3 轮复检 🟢 通过（L1+L2 全绿、B1~B8 全闭合）+ 用户指令「签字」
- 回改清单：
  - **D1** error-handling.md §2：错误码 1~44 扩至 1~50（新增 45~50 配额/并发保护类，#45 GOAL_LIMIT / #46 KB_LIMIT / #47 EXPAND_IN_PROGRESS / #48 QA_CONCURRENT / #49 CHECK_TURN_BUSY / #50 CHECK_NOT_RUNNING）
  - **D2** business-flows.md §7.1：level_thresholds 表补值 [100,250,500,900,1400,2000,2800,3800,5000]（L2~L10）
  - **D3** interaction-spec.md §3：新增 GET /goals 列表端点（计划页/首页所需，B19 判定设计遗漏）
  - **D4** interaction-spec.md §9：focus 响应补 intervention_id（B27③，消除任务自造机制）
  - **D5** frontend-design.md §7：last_lp_id 持久化（继续学习入口）
  - **D6** interaction-spec.md §12 + ops-design.md §8：新增 GET /admin/health 端点 + health 控制台打印定值（每 10 分钟）
  - **D7** error-handling.md #20/#22 + interaction-spec.md §6：#20 改 LESSON_NOT_GENERATED 独立语义（text.status=pending，消除与 #30 重复）；#22/#21 超时分流（单轮超时→#22、不可达/熔断→#21）；§6 补模式切换例外条款（带 mode 且不同→200 幂等更新同一 check_id；不带或相同→409 #25）
- 签字范围：D1~D7 回改内容并入已签字设计包，作为任务阶段与实现阶段的唯一设计依据；基线更新——端点 54、错误码 1~50、任务 88。
