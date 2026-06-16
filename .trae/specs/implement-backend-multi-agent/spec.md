# 后端多智能体协作系统 Spec

## Why
当前墨迹学习(MOJI)项目仅有前端，所有数据通过 Mock 服务提供，AI 能力均为模拟实现。需要构建完整的后端多智能体系统，实现 7 步伴学循环的状态机编排、7 个专业智能体的协作、三层记忆架构，以及与前端 API 契约完全对齐的 RESTful API，使系统具备真实的 AI 教学能力。

## What Changes
- 新建 `backend/` Python 后端项目，基于 FastAPI + LangGraph + SQLAlchemy 2.0
- 实现 7 个专业智能体：Parser、Planner、Teacher、Examiner、Healer、Reviewer、Companion
- 实现 Orchestrator 指挥官智能体，通过 LangGraph StateGraph 编排 7 步伴学循环
- 实现三层记忆架构：Working Memory(Redis) + Episodic Memory(PostgreSQL) + Semantic Memory(Qdrant)
- 实现与前端 API 契约完全对齐的 RESTful API（User、KB、LearningPath、Assessment、Companion）
- 实现伴学状态机专用 API（start/state/advance/action/ws）
- 实现 JWT 认证体系
- 实现 Celery 异步任务队列（文档解析、批量生成）
- 实现 WebSocket 实时反馈推送
- 配置 Docker Compose 开发环境（PostgreSQL + Redis + Qdrant + App + Celery）
- 实现数据库迁移（Alembic）
- 实现 Pydantic schemas 严格对齐前端 TypeScript 类型
- 实现 8 个智能体的 System Prompt 模板
- 实现 RAG 向量检索服务
- 实现游戏化系统（积分、等级、连击、成就）

## Impact
- Affected specs: 前端所有 Service 层（BackendService、AIAgentService、KBService、LearningPathService、AssessmentService、FeedbackService、GamificationService、UserService）
- Affected code: 前端需要后续创建统一的 apiClient.ts 替换 Mock 调用（本 spec 不涉及前端改动）
- 新增代码: `backend/` 目录下全部 Python 代码

## ADDED Requirements

### Requirement: FastAPI 项目骨架与配置
系统 SHALL 提供 FastAPI 应用入口，包含 CORS 中间件、路由注册、生命周期管理（启动时初始化 DB 连接池和 Redis 连接）。

#### Scenario: 应用启动
- **WHEN** 运行 `uvicorn app.main:app`
- **THEN** FastAPI 应用在 8000 端口启动，OpenAPI 文档可通过 `/docs` 访问

### Requirement: Pydantic Settings 配置管理
系统 SHALL 使用 Pydantic Settings 管理所有配置项（数据库 URL、Redis URL、LLM API Key 等），支持 `.env` 文件和环境变量覆盖。

#### Scenario: 配置加载
- **WHEN** 应用启动
- **THEN** 从 `.env` 文件加载配置，缺失必要配置时抛出明确错误

### Requirement: SQLAlchemy 2.0 数据库模型
系统 SHALL 实现以下数据库模型，使用异步 SQLAlchemy 2.0 + Alembic 迁移：
- User（用户）
- UserProfile（用户画像，JSONB 存储）
- KnowledgeBase（知识库）
- KBNode（知识节点，支持自引用 parent_id）
- LearningRecord（学习记录）
- AssessmentSession（考察会话）
- Note（笔记）
- NoteReview（笔记审查）
- BehaviorLog（行为日志）
- QAHistory（QA 历史）
- CompanionSession（伴学会话状态）
- GamificationState（游戏化状态）

#### Scenario: 数据库迁移
- **WHEN** 运行 `alembic upgrade head`
- **THEN** 所有表和索引被正确创建

#### Scenario: 知识节点树形结构
- **WHEN** 创建 KBNode 并指定 parent_id
- **THEN** 节点正确挂载到父节点下，删除父节点时级联删除子节点

### Requirement: JWT 认证体系
系统 SHALL 实现 JWT 认证，支持用户注册、登录、Token 刷新。所有 API 端点（除认证端点外）要求携带 `Authorization: Bearer <token>` 请求头。

#### Scenario: 用户登录
- **WHEN** 用户使用正确的凭据调用 `POST /api/auth/login`
- **THEN** 返回 access_token 和 refresh_token

#### Scenario: 未认证访问
- **WHEN** 未携带 Token 访问受保护端点
- **THEN** 返回 401 Unauthorized

### Requirement: 用户模块 API
系统 SHALL 实现与前端 `USER_API_DOCUMENTATION.md` 完全对齐的用户 API：
- `GET /api/user/profile` - 获取用户资料
- `PATCH /api/user/profile` - 更新用户资料（支持部分更新）

#### Scenario: 获取用户资料
- **WHEN** 已认证用户调用 `GET /api/user/profile`
- **THEN** 返回包含 learningStatus、painPoints、schedule、preferences 的完整用户画像

#### Scenario: 部分更新用户资料
- **WHEN** 已认证用户调用 `PATCH /api/user/profile` 仅传入 painPoints
- **THEN** 仅更新 painPoints，其他字段保持不变

### Requirement: 知识库模块 API
系统 SHALL 实现与前端 `KB_API_DOCUMENTATION.md` 完全对齐的知识库 API：
- `GET /api/kb` - 获取知识库列表
- `POST /api/kb` - 创建知识库
- `PUT /api/kb/:id` - 更新知识库
- `DELETE /api/kb/:id` - 删除知识库（级联删除节点）
- `GET /api/kb/:kbId/nodes/tree` - 获取文档树（不含正文）
- `GET /api/kb/nodes/:id` - 获取单个文档完整内容
- `POST /api/kb/:kbId/nodes` - 创建文档节点
- `PUT /api/kb/nodes/:id` - 更新文档节点
- `DELETE /api/kb/nodes/:id` - 删除文档节点（级联删除子节点）
- `GET /api/kb/:kbId/graph` - 获取知识图谱数据
- `POST /api/kb/:kbId/ai/generate` - AI 生成文档（Parser Agent）

#### Scenario: 获取文档树不含正文
- **WHEN** 调用 `GET /api/kb/:kbId/nodes/tree`
- **THEN** 返回的节点不包含 content 字段，包含 children 递归结构

#### Scenario: 级联删除
- **WHEN** 调用 `DELETE /api/kb/:id`
- **THEN** 该知识库下所有节点和图谱关系被删除

### Requirement: 学习路径模块 API
系统 SHALL 实现与前端 `LEARNING_PATH_API_DOCUMENTATION.md` 完全对齐的学习路径 API：
- `POST /api/learning-path/generate` - 生成整体学习路径（Planner Agent）
- `POST /api/learning-path/documents/:id/goals` - 生成微小目标（Planner Agent）
- `GET /api/learning-path/goals/:id/cards` - 获取学习卡片（Teacher Agent）
- `POST /api/learning-path/goals/:id/complete` - 标记目标完成
- `POST /api/learning-path/goals/:id/qa` - AI 答疑（Teacher Agent）
- `POST /api/learning-path/goals/:id/notes` - 保存学习笔记

#### Scenario: 生成学习卡片
- **WHEN** 调用 `GET /api/learning-path/goals/:id/cards`
- **THEN** 返回 4 张卡片（content/summary/animation/mastery），每张包含 Tailwind CSS 的 HTML

#### Scenario: AI 答疑
- **WHEN** 调用 `POST /api/learning-path/goals/:id/qa` 传入 message 和 history
- **THEN** Teacher Agent 基于当前知识点上下文返回个性化解答

### Requirement: 考察模块 API
系统 SHALL 实现与前端 `ASSESSMENT_API_DOCUMENTATION.md` 完全对齐的考察 API：
- `POST /api/assessment/quiz/generate` - 生成测验题目（Examiner Agent）
- `POST /api/assessment/quiz/verify` - 验证答案（Examiner Agent）
- `POST /api/assessment/quiz/submit` - 提交最终结果（Examiner Agent）
- `POST /api/assessment/chat/start` - 初始化对话会话（Examiner Agent）
- `POST /api/assessment/chat/message` - 发送对话消息（Examiner Agent）
- `POST /api/assessment/chat/end` - 结束对话获取报告（Examiner Agent）

#### Scenario: 生成测验题目不含正确答案
- **WHEN** 调用 `POST /api/assessment/quiz/generate`
- **THEN** 返回的题目不包含正确答案和解析

#### Scenario: 费曼对话模式
- **WHEN** 调用 `POST /api/assessment/chat/start` 传入 mode="feynman"
- **THEN** Examiner Agent 以费曼学习法风格初始化对话，返回 initialMessage 和 timeLimitPerTurn

### Requirement: 伴学状态机 API
系统 SHALL 实现伴学状态机专用 API：
- `POST /api/companion/start` - 启动伴学会话
- `GET /api/companion/state` - 获取当前伴学状态
- `POST /api/companion/advance` - 推进到下一步
- `POST /api/companion/action` - 执行当前步骤动作
- `WS /api/companion/ws` - WebSocket 实时反馈推送

以及伴学辅助 API：
- `POST /api/companion/plan` - 生成每日计划（Planner Agent）
- `POST /api/companion/gap-fill` - 查漏补缺（Healer Agent）
- `POST /api/companion/summarize` - 总结学习历程（Reviewer Agent）
- `POST /api/companion/review-note` - 审查笔记（Reviewer Agent）

#### Scenario: 启动伴学会话
- **WHEN** 调用 `POST /api/companion/start` 传入 kbId
- **THEN** 创建 CompanionSession，状态为 PLANNING，Orchestrator 自动调度 Planner Agent 生成学习计划

#### Scenario: 考察得分低于阈值自动补缺
- **WHEN** 伴学状态为 ASSESSING 且考察得分 < 80
- **THEN** 状态机自动推进到 GAP_FILLING，Healer Agent 生成补充知识点

#### Scenario: 笔记审查不通过
- **WHEN** 伴学状态为 NOTE_REVIEW 且 Reviewer Agent 判定笔记不达标
- **THEN** 状态机回到 NOTE_CREATION，附带修改建议

### Requirement: 行为日志 API
系统 SHALL 实现行为日志 API：
- `POST /api/behavior/log` - 记录用户行为日志

#### Scenario: 记录行为日志
- **WHEN** 调用 `POST /api/behavior/log` 传入 actionType 和 metadata
- **THEN** 行为日志被记录到数据库，同时触发 Companion Agent 行为分析

### Requirement: 智能体基类与上下文构建器
系统 SHALL 实现 BaseAgent 抽象基类，所有智能体继承该基类。每个智能体拥有独立的 name、description、llm、tools 和 execute 方法。智能体调用前由 Context Builder 自动组装上下文（用户画像、知识库节点、学习历史、考察历史、QA 历史、行为摘要、RAG 检索结果）。

#### Scenario: 上下文构建
- **WHEN** 任意智能体被调用
- **THEN** Context Builder 自动从三层记忆中检索并组装完整上下文

### Requirement: Parser Agent（解析专家）
系统 SHALL 实现 Parser Agent，负责将原始文档/文本解析为结构化知识树，或根据主题生成知识文档。输出 KBNode[]（带层级、importance、difficulty、tags）。

#### Scenario: 根据主题生成知识文档
- **WHEN** 调用 `POST /api/kb/:kbId/ai/generate` 传入 topic
- **THEN** Parser Agent 生成多个 KBNode 并持久化到数据库，返回带 id 的完整节点

### Requirement: Planner Agent（规划师）
系统 SHALL 实现 Planner Agent，负责生成整体学习路径、每日学习计划和微粒化目标。输出 KBPath / MicroGoal[] / DailyPlan。

#### Scenario: 生成学习路径
- **WHEN** 调用 `POST /api/learning-path/generate` 传入 kbId
- **THEN** Planner Agent 根据用户画像和知识库节点生成个性化学习路径

### Requirement: Teacher Agent（教学导师）
系统 SHALL 实现 Teacher Agent，负责生成学习卡片内容（4 张卡片含 Tailwind HTML）、交互式动画配置、盲盒钩子文案、智能答疑。

#### Scenario: 生成学习卡片
- **WHEN** 调用 `GET /api/learning-path/goals/:id/cards`
- **THEN** Teacher Agent 生成 content/summary/animation/mastery 四张卡片，HTML 使用 Tailwind CSS

### Requirement: Examiner Agent（考察官）
系统 SHALL 实现 Examiner Agent，负责生成测验题目（单选/多选/填空）、评估主观回答、主持费曼/面试对话。每道题标注 difficulty/errorProneLevel/importanceLevel。

#### Scenario: 生成测验题目
- **WHEN** 调用 `POST /api/assessment/quiz/generate` 传入 documentIds 和 difficultyLevel
- **THEN** Examiner Agent 生成对应难度的题目，不返回正确答案

### Requirement: Healer Agent（补缺师）
系统 SHALL 实现 Healer Agent，负责分析考察结果、识别知识薄弱点、生成补充学习材料。新节点 importance=5，difficulty 比原节点低 1 级，标签包含 "gap-filling"。

#### Scenario: 查漏补缺
- **WHEN** 考察得分 < 80 触发 Healer Agent
- **THEN** 根据错题和弱项生成针对性补充知识点，自动加入知识库

### Requirement: Reviewer Agent（审查官）
系统 SHALL 实现 Reviewer Agent，负责审查用户笔记（判定 isAdequate + feedback）、总结学习历程、生成知识库全局摘要。

#### Scenario: 笔记审查通过
- **WHEN** 用户笔记覆盖核心概念且有自己理解
- **THEN** isAdequate=true，节点标记为 mastered

#### Scenario: 笔记审查不通过
- **WHEN** 用户笔记存在逻辑漏洞或未覆盖核心概念
- **THEN** isAdequate=false，附带具体修改建议

### Requirement: Companion Agent（伴学伙伴）
系统 SHALL 实现 Companion Agent，负责分析用户行为、生成个性化情绪价值反馈。识别 6 种行为状态（IDLE/STRUGGLING/RUSHING/LOST/STREAK/BORED），通过 WebSocket 实时推送反馈。

#### Scenario: 用户发呆触发干预
- **WHEN** 用户 5 分钟无操作
- **THEN** Companion Agent 通过 WebSocket 推送干预型反馈，提供具体行动选项

### Requirement: Orchestrator Agent（指挥官）
系统 SHALL 实现 Orchestrator Agent，通过 LangGraph StateGraph 编排 7 步伴学循环状态机。Orchestrator 不直接生成内容，负责读取状态、路由任务、收集结果、推进状态。

#### Scenario: 完整伴学循环
- **WHEN** 启动伴学会话
- **THEN** 状态机按 PLANNING→LEARNING→ASSESSING→[条件分支]→SUMMARY→NOTE_CREATION→NOTE_REVIEW→DONE 流转

### Requirement: 三层记忆架构
系统 SHALL 实现三层记忆：
- Working Memory（Redis）：当前 CompanionState、活跃对话历史、行为日志缓冲、连击计数，TTL 30 分钟
- Episodic Memory（PostgreSQL）：学习记录、考察记录、QA 历史、笔记与审查结果、行为日志归档
- Semantic Memory（Qdrant）：知识库文档向量（RAG 检索）、用户画像向量

#### Scenario: RAG 检索
- **WHEN** 智能体需要相关知识上下文
- **THEN** 从 Qdrant 检索最相关的 5 个文档片段作为 RAG context

### Requirement: LLM 提供者抽象
系统 SHALL 使用 litellm 封装 LLM 调用，支持多模型统一接口（OpenAI/Anthropic/Ollama）。每个智能体配置 primary + fallback 模型。

#### Scenario: 模型 fallback
- **WHEN** primary 模型调用失败
- **THEN** 自动切换到 fallback 模型

### Requirement: Celery 异步任务
系统 SHALL 实现 Celery 异步任务队列，用于耗时操作（文档解析、批量生成）。

#### Scenario: 异步文档解析
- **WHEN** 调用 `POST /api/kb/:kbId/ai/parse`
- **THEN** 返回 task_id，文档解析在后台执行，前端可通过 task_id 查询进度

### Requirement: 游戏化系统
系统 SHALL 实现游戏化系统，包含积分、等级、连击、成就。积分规则与前端 `GamificationService.getPointValue` 对齐。

#### Scenario: 完成目标获得积分
- **WHEN** 用户完成一个微小目标
- **THEN** 获得 50 积分，10% 概率获得随机奖励

### Requirement: Docker Compose 开发环境
系统 SHALL 提供 Docker Compose 配置，一键启动 PostgreSQL + Redis + Qdrant + FastAPI App + Celery Worker。

#### Scenario: 一键启动
- **WHEN** 运行 `docker-compose up`
- **THEN** 所有服务正常启动，API 可通过 localhost:8000 访问

### Requirement: 智能体 System Prompt 模板
系统 SHALL 为 8 个智能体（含 Orchestrator）各提供独立的 Markdown 格式 System Prompt 模板，存储在 `agents/shared/prompts/` 目录。

#### Scenario: Prompt 加载
- **WHEN** 智能体初始化
- **THEN** 从对应 .md 文件加载 System Prompt

### Requirement: Pydantic Schemas 对齐前端类型
系统 SHALL 实现 Pydantic 请求/响应模型，严格对齐前端 TypeScript 类型定义（UserProfile、KnowledgeBase、KBNode、LearningPlan、CompanionState 等）。

#### Scenario: KBNode 响应格式
- **WHEN** API 返回 KBNode 数据
- **THEN** 包含 id、kbId、parentId、title、content、importance、difficulty、status、tags、children 字段，与前端 TypeScript 类型完全一致
