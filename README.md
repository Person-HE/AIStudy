<div align="center">
<img width="1200" height="475" alt="AIStudy Banner" src="https://ai.google.dev/static/site-assets/images/share-ais-513315318.png" />
</div>

# AIStudy - AI智能学习平台

一个基于多Agent架构的智能学习系统，融合AI辅助教学、知识管理、自适应测评等功能，为用户提供个性化学习体验。

## 功能特性

- **多Agent协作系统** - 包含教师、导师、考官、治疗师、规划师、复习师等智能代理
- **知识图谱管理** - 可视化知识节点关系，支持知识库创建与管理
- **自适应学习路径** - 根据用户水平智能推荐学习内容
- **间隔重复系统(SRS)** - 科学的记忆曲线算法优化复习计划
- **学习进度追踪** - 连续学习天数、掌握度评估、学习数据统计
- **AI评估与反馈** - 智能测评、错题分析、个性化改进建议
- **沉浸式学习界面** - Markdown编辑器、知识卡片、互动问答

## 技术栈

### 前端
| 技术 | 用途 |
|------|------|
| React 19 | UI框架 |
| TypeScript | 类型安全 |
| Vite | 构建工具 |
| Tailwind CSS | 样式系统 |
| Lucide React | 图标库 |
| Motion | 动画库 |

### 后端
| 技术 | 用途 |
|------|------|
| FastAPI | Web框架 |
| SQLAlchemy + AsyncPG | 异步ORM |
| Alembic | 数据库迁移 |
| LangGraph/LangChain | Agent编排 |
| Redis | 缓存/消息队列 |
| Qdrant | 向量数据库 |
| Celery | 异步任务 |

### 基础设施
- PostgreSQL 16 - 主数据库
- Redis 7 - 缓存
- Qdrant - 向量存储
- Docker + Docker Compose - 容器化部署

## 快速开始

### 环境要求

- Node.js >= 18
- Python >= 3.11
- Docker & Docker Compose (可选)

### 方式一：Docker部署 (推荐)

```bash
# 1. 克隆项目
git clone https://gitee.com/hhx-git/AIStudy.git
cd AIStudy

# 2. 配置环境变量
cp .env.example .env.local
cp backend/.env.example backend/.env.docker

# 3. 编辑配置文件，填入你的API密钥

# 4. 启动所有服务
docker-compose up -d

# 5. 访问应用
# 前端: http://localhost:3000
# 后端API: http://localhost:8000
# API文档: http://localhost:8000/docs
```

### 方式二：本地开发

#### 前端

```bash
# 安装依赖
npm install

# 配置环境变量
cp .env.example .env.local
# 编辑 .env.local，设置 GEMINI_API_KEY

# 启动开发服务器
npm run dev
```

#### 后端

```bash
cd backend

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 安装依赖
pip install -e ".[dev]"

# 配置环境变量
cp .env.example .env
# 编辑 .env，配置数据库和LLM连接信息

# 启动数据库 (需要先启动PostgreSQL/Redis/Qdrant)
# 运行迁移
alembic upgrade head

# 启动后端服务
uvicorn app.main:app --reload --port 8000
```

## 项目结构

```
AIStudy/
├── src/                          # 前端源码
│   ├── components/               # React组件
│   │   ├── assessment/           # 评估模块
│   │   ├── feedback/             # 反馈系统
│   │   ├── Guide/                # 学习引导
│   │   ├── kb/                   # 知识库管理
│   │   ├── learning/             # 学习模块
│   │   └── user/                 # 用户中心
│   ├── services/                 # API服务层
│   ├── contexts/                 # React Context
│   └── types/                    # TypeScript类型
├── backend/                      # 后端源码
│   ├── app/
│   │   ├── agents/               # 多Agent系统
│   │   │   ├── teacher.py        # 教师Agent
│   │   │   ├── examiner.py       # 考官Agent
│   │   │   ├── healer.py         # 治疗师Agent
│   │   │   ├── planner.py        # 规划师Agent
│   │   │   └── orchestrator.py   # 编排器
│   │   ├── api/                  # API路由
│   │   ├── models/               # 数据模型
│   │   ├── schemas/              # Pydantic Schema
│   │   └── services/             # 业务逻辑
│   └── alembic/                  # 数据库迁移
├── docker-compose.yml            # Docker编排
└── Dockerfile                    # 前端容器
```

## 环境变量

### 前端 (.env.local)

| 变量 | 说明 |
|------|------|
| `GEMINI_API_KEY` | Gemini AI API密钥 |
| `APP_URL` | 应用访问地址 |

### 后端 (.env)

| 变量 | 说明 |
|------|------|
| `DATABASE_URL` | PostgreSQL连接字符串 |
| `REDIS_URL` | Redis连接地址 |
| `QDRANT_URL` | Qdrant向量库地址 |
| `LLM_API_KEY` | LLM API密钥 |
| `LLM_BASE_URL` | LLM API地址 |
| `JWT_SECRET_KEY` | JWT签名密钥 |

## API文档

启动后端服务后访问：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## License

MIT
