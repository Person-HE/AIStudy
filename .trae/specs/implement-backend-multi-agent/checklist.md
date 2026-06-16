# Checklist

## Phase 1: 项目骨架与基础设施
- [x] FastAPI 应用可通过 `uvicorn app.main:app` 正常启动
- [x] OpenAPI 文档可通过 `/docs` 访问
- [x] Pydantic Settings 正确从 .env 加载配置
- [x] 所有数据库模型创建成功（alembic upgrade head 无报错）
- [x] KBNode 支持 parent_id 自引用和级联删除
- [x] UserProfile 使用 JSONB 存储 learningStatus/painPoints/schedule/preferences
- [x] JWT 认证正常工作（注册、登录、Token 刷新）
- [x] 未认证访问受保护端点返回 401
- [x] Pydantic Schemas 字段与前端 TypeScript 类型完全对齐
- [x] Docker Compose 一键启动所有服务

## Phase 2: 基础 CRUD API
- [x] `GET /api/user/profile` 返回完整用户画像
- [x] `PATCH /api/user/profile` 支持部分更新
- [x] `POST /api/auth/register` 创建新用户
- [x] `POST /api/auth/login` 返回 JWT token
- [x] `GET /api/kb` 返回当前用户的知识库列表
- [x] `POST /api/kb` 创建知识库
- [x] `PUT /api/kb/:id` 更新知识库
- [x] `DELETE /api/kb/:id` 级联删除知识库及所有节点
- [x] `GET /api/kb/:kbId/nodes/tree` 返回不含正文的文档树
- [x] `GET /api/kb/nodes/:id` 返回完整文档内容
- [x] `POST /api/kb/:kbId/nodes` 创建文档节点（支持指定 parentId）
- [x] `PUT /api/kb/nodes/:id` 更新文档节点
- [x] `DELETE /api/kb/nodes/:id` 级联删除节点及子节点
- [x] `GET /api/kb/:kbId/graph` 返回知识图谱数据（nodes + links）
- [x] `POST /api/learning-path/goals/:id/complete` 标记目标完成
- [x] `POST /api/learning-path/goals/:id/notes` 保存学习笔记
- [x] `POST /api/behavior/log` 记录行为日志

## Phase 3: 智能体系统
- [x] BaseAgent 抽象基类可被继承，_load_prompt 正确加载 .md 文件
- [x] Context Builder 自动从三层记忆组装上下文
- [x] LLM 提供者支持 primary + fallback 模型切换
- [x] 8 个智能体 System Prompt 模板文件存在且内容完整
- [x] Parser Agent 根据主题生成 KBNode[] 并持久化
- [x] Planner Agent 生成个性化学习路径和微粒化目标
- [x] Teacher Agent 生成 4 张学习卡片（含 Tailwind HTML）
- [x] Teacher Agent 智能答疑返回上下文相关的回答
- [x] Examiner Agent 生成测验题目（不含正确答案）
- [x] Examiner Agent 验证答案并返回解析
- [x] Examiner Agent 费曼/面试对话模式正常工作
- [x] Healer Agent 根据错题生成补充知识点（importance=5, gap-filling 标签）
- [x] Reviewer Agent 笔记审查返回 isAdequate + feedback
- [x] Reviewer Agent 学习总结包含整体评价和改进建议
- [x] Companion Agent 识别 6 种行为状态并生成个性化反馈
- [x] RAG 向量检索从 Qdrant 返回相关文档片段

## Phase 4: 状态机编排
- [x] LangGraph StateGraph 正确构建（8 节点 + 条件边）
- [x] PLANNING→LEARNING 状态流转正常
- [x] LEARNING→ASSESSING 状态流转正常
- [x] ASSESSING→GAP_FILLING（得分<80）条件分支正常
- [x] ASSESSING→SUMMARY（得分≥80）条件分支正常
- [x] GAP_FILLING→LEARNING 回环正常
- [x] SUMMARY→NOTE_CREATION→NOTE_REVIEW 流转正常
- [x] NOTE_REVIEW→NOTE_CREATION（审查不通过）回环正常
- [x] NOTE_REVIEW→DONE（审查通过）正常
- [x] CompanionSession 持久化到 PostgreSQL 和 Redis
- [x] `POST /api/companion/start` 创建伴学会话
- [x] `GET /api/companion/state` 返回当前状态
- [x] `POST /api/companion/advance` 推进状态机
- [x] `POST /api/companion/action` 执行当前步骤动作
- [x] WebSocket `/api/companion/ws` 实时推送反馈

## Phase 5: 异步任务与辅助
- [x] Celery Worker 正常启动并连接 Redis
- [x] 异步文档解析任务可提交和查询状态
- [x] 异步 AI 批量生成任务可提交和查询状态
- [x] `GET /api/tasks/:task_id` 返回任务状态
- [x] 数据库初始化脚本可运行
- [x] 用户模块 API 测试通过
- [x] 知识库模块 API 测试通过
- [x] 智能体基类和上下文构建测试通过
