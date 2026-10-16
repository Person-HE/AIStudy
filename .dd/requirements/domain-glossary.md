# 业务术语表与核心实体（Domain Glossary）

## 术语对照
| 业务词 | 精确含义 | 别名词 |
|---|---|---|
| 学习者 | 使用本产品的唯一角色（v1） | 用户、学员 |
| 小点 (LearningPoint) | 不可再分的最小学习单元，3-10 分钟，是"检"的触发对象 | 知识点碎片、微目标 |
| 知识点 (KnowledgePoint) | 由资料/AI 拆出的概念单元，可含多个小点 | 节、主题 |
| 检 (Check) | 小点学完后的检验动作，四种模式之一 | 测验、考核 |
| 诊断 (Diagnostic) | 定目标前 AI 评估用户当前水平 | 摸底、测评 |
| 养成 | 学习进度映射为角色属性成长（游戏化） | 打怪升级、RPG |
| 监测事件 (BehaviorEvent) | 用户一次交互行为（点击/停留/滚动/页面/时间戳） | 行为日志 |
| 复习任务 (ReviewTask) | 按遗忘曲线调度生成的待复习项 | 复习提醒 |

---

## 核心实体（共 17，均带 user_id 多租户位）

### User（学习者）
- 属性：id(user_id), 昵称, 创建时间, 当前角色等级, 设置(默认)
- 关系：1 对 N 几乎所有实体
- 规则：v1 单用户固定 id；预留多租户隔离

### KnowledgeBase（知识库）
- 属性：id, user_id, 名称, 创建时间, 描述
- 关系：属于 1 个 User，含 N 个 KnowledgeDoc / KnowledgePoint
- 规则：多库隔离，学时任选其一

### KnowledgeDoc（资料源）
- 属性：id, kb_id, 类型(上传PDF/笔记/链接/AI生成), 原文, 创建时间
- 关系：属于 1 个 KnowledgeBase
- 规则：上传为主，AI 扩写生成新 Doc/Point

### KnowledgePoint（知识点）
- 属性：id, kb_id, 标题, 摘要, 顺序, 包含的小点列表
- 关系：属于 1 个 KnowledgeBase，含 N 个 LearningPoint
- 规则：由文档/AI 拆出

### LearningPoint（不可再分小点）★检的触发对象
- 属性：id, kp_id, 标题, 预估时长(3-10分), 状态(未学/学习中/待检/检中/已掌握/需复习)
- 关系：属于 1 个 KnowledgePoint，触发 N 个 CheckSession，关联 ReviewTask
- 规则：拆解到不可再分；状态机见 PRD §5.1

### Goal（目标）
- 属性：id, user_id, 描述, 来源(用户原话), 创建时间, 状态
- 关系：属于 1 个 User，下挂 1 个 LearningPath
- 规则：由诊断后 AI 生成

### LearningPath（路线）
- 属性：id, goal_id, 知识点顺序, 创建时间
- 关系：属于 1 个 Goal，下挂 N 个 Plan
- 规则：AI 基于诊断生成

### Plan（周计划）
- 属性：id, path_id, 周期(周), 包含清单
- 关系：属于 1 个 LearningPath，含 N 个 ChecklistItem

### ChecklistItem（日清单）
- 属性：id, plan_id, 日期, 小点列表, 完成状态
- 关系：属于 1 个 Plan，关联 N 个 LearningPoint

### CheckSession（一次检的记录）
- 属性：id, lp_id, 模式(苏格拉底/费曼/做题/游戏), 内容, 结果(AI判定), 时间
- 关系：属于 1 个 LearningPoint
- 规则：AI 综合判定；AI 自动选模式，用户可覆盖

### ReviewTask（复习任务）
- 属性：id, lp_id, 计划时间, 基线间隔, AI微调系数, 状态
- 关系：属于 1 个 LearningPoint
- 规则：艾宾浩斯基线 + AI 微调

### BehaviorEvent（行为事件）
- 属性：id, user_id, 类型(点击/停留/滚动/页面/时间戳), 页面路径, 时间戳, 元数据(不含输入明文)
- 关系：属于 1 个 User
- 规则：全量采集、本地优先、可一键清除；输入不存明文

### LearningRecord（学习记录聚合）
- 属性：id, user_id, 周期类型(日/周/月/年), 周期值, 聚合指标
- 关系：属于 1 个 User
- 规则：由 LearningPoint/CheckSession 聚合

### Achievement（成就/养成）
- 属性：id, user_id, 等级, 属性集, 徽章列表, 进度
- 关系：属于 1 个 User
- 规则：掌握度驱动成长（游戏化）

### DiagnosticResult（诊断结果）
- 属性：id, user_id, 领域, 水平评估, 时间, 建议
- 关系：属于 1 个 User，作为 Goal 生成输入
- 规则：对话+测试题评估

### AIConversation（AI 对话/答疑记录）
- 属性：id, user_id, 关联(lp_id/kb_id), 轮次, 内容, 时间
- 关系：属于 1 个 User / LearningPoint / KnowledgeBase
- 规则：答疑与诊断对话留存（Q21=B 新增）

### Notification（通知记录）
- 属性：id, user_id, 渠道(站内/WebPush), 内容, 状态(已读/未读/已推送), 时间
- 关系：属于 1 个 User
- 规则：提醒触达记录（Q21=B 新增）
