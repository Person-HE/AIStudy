# Tasks

## Phase 1: 项目骨架与基础设施

- [x] Task 1: 创建 FastAPI 项目骨架与配置管理
  - [x] SubTask 1.1: 创建 `backend/` 目录结构，包含 `app/`、`alembic/`、`tests/`、`scripts/`
  - [x] SubTask 1.2: 创建 `pyproject.toml`，声明所有依赖
  - [x] SubTask 1.3: 创建 `app/config.py`，使用 Pydantic Settings 管理配置
  - [x] SubTask 1.4: 创建 `app/main.py`，FastAPI 应用入口
  - [x] SubTask 1.5: 创建 `.env.example`
  - [x] SubTask 1.6: 创建 `app/core/exceptions.py`

- [x] Task 2: 实现数据库模型与迁移
  - [x] SubTask 2.1: 创建 `app/models/base.py`
  - [x] SubTask 2.2: 创建 `app/models/user.py`
  - [x] SubTask 2.3: 创建 `app/models/kb.py`
  - [x] SubTask 2.4: 创建 `app/models/learning.py`
  - [x] SubTask 2.5: 创建 `app/models/assessment.py`
  - [x] SubTask 2.6: 创建 `app/models/note.py`
  - [x] SubTask 2.7: 创建 `app/models/behavior.py`
  - [x] SubTask 2.8: 创建 `app/models/__init__.py`
  - [x] SubTask 2.9: 配置 Alembic

- [x] Task 3: 实现 JWT 认证体系
  - [x] SubTask 3.1: 创建 `app/core/auth.py`
  - [x] SubTask 3.2: 创建 `app/core/security.py`
  - [x] SubTask 3.3: 创建 `app/api/deps.py`

- [x] Task 4: 实现 Pydantic Schemas
  - [x] SubTask 4.1: 创建 `app/schemas/user.py`
  - [x] SubTask 4.2: 创建 `app/schemas/kb.py`
  - [x] SubTask 4.3: 创建 `app/schemas/learning_path.py`
  - [x] SubTask 4.4: 创建 `app/schemas/assessment.py`
  - [x] SubTask 4.5: 创建 `app/schemas/companion.py`

- [x] Task 5: 实现 Docker Compose 开发环境
  - [x] SubTask 5.1: 创建 `docker-compose.yml`
  - [x] SubTask 5.2: 创建 `Dockerfile`

## Phase 2: 基础 CRUD API 与 Service 层

- [x] Task 6: 实现用户模块 Service 与 API
  - [x] SubTask 6.1: 创建 `app/services/user_service.py`
  - [x] SubTask 6.2: 创建 `app/api/v1/user.py`
  - [x] SubTask 6.3: 创建 `app/api/v1/auth.py`

- [x] Task 7: 实现知识库模块 Service 与 API
  - [x] SubTask 7.1: 创建 `app/services/kb_service.py`
  - [x] SubTask 7.2: 创建 `app/api/v1/kb.py`

- [x] Task 8: 实现学习路径模块 Service 与 API（CRUD 部分）
  - [x] SubTask 8.1: 创建 `app/services/learning_service.py`
  - [x] SubTask 8.2: 创建 `app/api/v1/learning_path.py`

- [x] Task 9: 实现行为日志与游戏化 Service
  - [x] SubTask 9.1: 创建 `app/services/gamification_service.py`
  - [x] SubTask 9.2: 创建 `app/api/v1/behavior.py`

- [x] Task 10: 注册所有路由
  - [x] SubTask 10.1: 创建 `app/api/v1/router.py`
  - [x] SubTask 10.2: 在 `app/main.py` 中挂载路由

## Phase 3: 智能体系统

- [x] Task 11: 实现智能体基础设施
  - [x] SubTask 11.1: 创建 `app/agents/base.py`
  - [x] SubTask 11.2: 创建 `app/agents/shared/state.py`
  - [x] SubTask 11.3: 创建 `app/agents/shared/context.py`
  - [x] SubTask 11.4: 创建 `app/agents/shared/memory.py`
  - [x] SubTask 11.5: 创建 `app/core/llm.py`
  - [x] SubTask 11.6: 创建 `app/services/embedding_service.py`

- [x] Task 12: 编写所有智能体 System Prompt 模板
  - [x] SubTask 12.1-12.8: 创建 8 个 Prompt 模板文件

- [x] Task 13: 实现 Parser Agent
  - [x] SubTask 13.1-13.4: 完整实现

- [x] Task 14: 实现 Planner Agent
  - [x] SubTask 14.1-14.5: 完整实现

- [x] Task 15: 实现 Teacher Agent
  - [x] SubTask 15.1-15.4: 完整实现

- [x] Task 16: 实现 Examiner Agent
  - [x] SubTask 16.1-16.4: 完整实现

- [x] Task 17: 实现 Healer Agent
  - [x] SubTask 17.1-17.3: 完整实现

- [x] Task 18: 实现 Reviewer Agent
  - [x] SubTask 18.1-18.4: 完整实现

- [x] Task 19: 实现 Companion Agent
  - [x] SubTask 19.1-19.3: 完整实现

## Phase 4: 状态机编排与伴学 API

- [x] Task 20: 实现 LangGraph 状态机
  - [x] SubTask 20.1-20.10: 完整实现

- [x] Task 21: 实现 Orchestrator Agent
  - [x] SubTask 21.1-21.3: 完整实现

- [x] Task 22: 实现伴学状态机 API
  - [x] SubTask 22.1-22.6: 完整实现

## Phase 5: 异步任务与辅助功能

- [x] Task 23: 实现 Celery 异步任务
  - [x] SubTask 23.1-23.4: 完整实现

- [x] Task 24: 实现数据库初始化脚本
  - [x] SubTask 24.1-24.2: 完整实现

- [x] Task 25: 创建测试基础设施与核心测试
  - [x] SubTask 25.1-25.4: 完整实现
