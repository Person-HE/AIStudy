# 墨迹学习 (MOJI) - 后端多智能体架构设计

## 1. 架构总览

### 1.1 设计理念

本系统采用 **"指挥官 + 专家团"** 的多智能体协作模式。一个 Orchestrator（指挥官）智能体负责管理 7 步伴学循环的状态机流转，将任务分派给 7 个专业智能体执行。每个智能体拥有独立的 System Prompt、工具集和记忆上下文，通过 LangGraph 的 StateGraph 实现有向图编排。

核心设计原则：
- **单一职责**：每个智能体只做一件事，做到极致
- **状态驱动**：7 步伴学循环由状态机严格驱动，不依赖前端状态
- **上下文隔离与共享**：智能体内部状态隔离，通过共享记忆池传递必要上下文
- **渐进增强**：支持从单 LLM 到多模型混合部署

### 1.2 系统架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Frontend (React + Vite)                       │
│                    现有前端，API 契约不变                              │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ HTTP / WebSocket
┌──────────────────────────────▼──────────────────────────────────────┐
│                     API Gateway (FastAPI)                            │
│              /api/v1/user | /api/kb | /api/learning-path            │
│              /api/assessment | /api/companion                        │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────────┐
│                  Orchestrator Agent (指挥官)                          │
│                                                                      │
│   ┌─────────────────────────────────────────────────────────────┐   │
│   │           LangGraph StateGraph (7步伴学状态机)               │   │
│   │                                                             │   │
│   │  PLANNING ──► LEARNING ──► ASSESSING ──┬─► GAP_FILLING ─┐  │   │
│   │       ▲                                 │                  │  │   │
│   │       │                                 ▼                  ▼  │   │
│   │       │                           [score<80]          [score≥80]│
│   │       └──────────────────────────────┘        │              │   │
│   │                                               ▼              │   │
│   │            SUMMARY ──► NOTE_CREATION ──► NOTE_REVIEW ──► DONE│   │
│   └─────────────────────────────────────────────────────────────┘   │
│                                                                      │
│   任务路由 ──► 分派给专业智能体 ──► 收集结果 ──► 推进状态            │
└──┬───────┬───────┬───────┬───────┬───────┬───────┬──────────────────┘
   │       │       │       │       │       │       │
   ▼       ▼       ▼       ▼       ▼       ▼       ▼
┌──────┐┌──────┐┌──────┐┌──────┐┌──────┐┌──────┐┌──────┐
│Parser││Planner││Teacher││Examiner││Healer││Reviewer││Companion│
│解析  ││规划师││教学导师││考察官 ││补缺师││审查官 ││伴学伙伴│
│专家  ││      ││      ││      ││      ││      ││      │
└──────┘└──────┘└──────┘└──────┘└──────┘└──────┘└──────┘
   │       │       │       │       │       │       │
   └───────┴───────┴───────┴───────┴───────┴───────┘
                           │
          ┌────────────────▼────────────────┐
          │       Shared Memory Layer        │
          │  ┌──────────┐ ┌──────────────┐  │
          │  │ Working  │ │  Episodic    │  │
          │  │ (Redis)  │ │ (PostgreSQL) │  │
          │  └──────────┘ └──────────────┘  │
          │  ┌──────────────────────────┐   │
          │  │   Semantic (Vector DB)   │   │
          │  └──────────────────────────┘   │
          └─────────────────────────────────┘
```

---

## 2. 智能体角色定义

### 2.1 Orchestrator Agent（指挥官）

| 属性 | 说明 |
|------|------|
| **职责** | 管理 7 步伴学循环状态机，路由任务到专业智能体，维护会话上下文 |
| **对应状态** | 全局 CompanionState |
| **LLM 需求** | 轻量级模型即可（GPT-4o-mini），主要负责路由决策 |
| **工具** | `route_to_agent`, `update_companion_state`, `get_user_context` |

**核心逻辑**：Orchestrator 不直接生成内容，它是一个"调度器"。当接收到前端请求时：
1. 读取当前 CompanionState
2. 根据状态和请求类型，决定分派给哪个智能体
3. 收集智能体返回结果
4. 根据结果推进状态机（如：考察得分 < 80 → 推进到 GAP_FILLING）
5. 返回结果给前端

### 2.2 Parser Agent（解析专家）

| 属性 | 说明 |
|------|------|
| **职责** | 将原始文档/文本解析为结构化知识树，或根据主题生成知识文档 |
| **对应前端 API** | `AIAgentService.parseDocumentToKBTree`, `AIAgentService.generateKBDocuments`, `AIAgentService.generateKBSummary` |
| **对应后端 API** | `POST /kb/:kbId/ai/generate` |
| **LLM 需求** | 强推理模型（GPT-4o / Claude 3.5 Sonnet），需要理解文档结构 |
| **工具** | `extract_structure`, `assess_importance_difficulty`, `generate_tags` |

**输入/输出**：
```
输入: 原始文档内容 (PDF文本/网页/纯文本) 或 主题关键词
输出: KBNode[] (带层级、重要度、难度评估、标签的结构化知识树)
```

**System Prompt 要点**：
- 你是一位知识架构师，擅长将复杂文档拆解为层次分明的知识树
- 每个节点必须评估 importance (1-5) 和 difficulty (1-5)
- 节点粒度遵循"一个知识点一个节点"原则
- 自动识别知识点间的父子关系和标签关联

### 2.3 Planner Agent（规划师）

| 属性 | 说明 |
|------|------|
| **职责** | 生成整体学习路径、每日学习计划、微粒化目标 |
| **对应前端 API** | `AIAgentService.generateDailyPlan`, `LearningPathService.generateKBPath`, `LearningPathService.generateMicroGoals` |
| **对应后端 API** | `POST /learning-path/generate`, `POST /learning-path/documents/:id/goals` |
| **LLM 需求** | 中等推理模型（GPT-4o-mini），规划任务结构化程度高 |
| **工具** | `get_user_profile`, `get_kb_nodes`, `get_learning_history` |

**输入/输出**：
```
输入: kbId + UserProfile
输出: KBPath (整体路径) / MicroGoal[] (微粒化目标) / DailyPlan (每日计划)
```

**System Prompt 要点**：
- 你是一位学习规划专家，擅长根据用户画像定制个性化学习路径
- 路径排序遵循：基础→进阶→实战 的认知递进规律
- 微粒化目标遵循"15分钟可完成"原则
- 考虑用户的时间安排和学习风格偏好

### 2.4 Teacher Agent（教学导师）

| 属性 | 说明 |
|------|------|
| **职责** | 生成学习卡片内容、交互式动画配置、盲盒钩子文案、智能答疑 |
| **对应前端 API** | `AIAgentService.generateLearningSteps`, `AIAgentService.generateAnimationConfig`, `AIAgentService.generateBlindBoxHook`, `AIAgentService.answerQuestion`, `LearningPathService.getGoalCards`, `LearningPathService.askQuestion` |
| **对应后端 API** | `GET /learning-path/goals/:id/cards`, `POST /learning-path/goals/:id/qa` |
| **LLM 需求** | 强生成模型（GPT-4o），需要生成高质量教学内容和 HTML |
| **工具** | `get_node_content`, `get_user_profile`, `search_knowledge_base` |

**输入/输出**：
```
输入: 知识点内容 + 用户画像 + 上下文
输出: LearningCard[] (4张卡片: 原文/总结/动画/掌握要求) / QA回复 / 盲盒文案
```

**System Prompt 要点**：
- 你是一位善于用大白话解释复杂概念的教学导师
- 总结卡片使用 Bento Grid 布局，核心一句话 + 2-3个要点卡片
- 动画卡片生成可交互的 CSS 动画 HTML，使用 data-css-var 属性绑定滑块
- 掌握要求卡片使用带数字徽章的递进列表
- 盲盒钩子要制造好奇心缺口，但不能标题党
- 答疑时结合当前知识点上下文，用苏格拉底式提问引导思考

### 2.5 Examiner Agent（考察官）

| 属性 | 说明 |
|------|------|
| **职责** | 生成测验题目、评估主观回答、主持费曼/面试对话 |
| **对应前端 API** | `AIAgentService.generateQuiz`, `AIAgentService.evaluateResponse`, `AssessmentService.*` |
| **对应后端 API** | `POST /assessment/quiz/generate`, `POST /assessment/quiz/verify`, `POST /assessment/chat/start`, `POST /assessment/chat/message`, `POST /assessment/chat/end` |
| **LLM 需求** | 强推理模型（GPT-4o / Claude 3.5 Sonnet），需要准确评估和追问 |
| **工具** | `get_node_content`, `get_assessment_history`, `generate_follow_up` |

**输入/输出**：
```
输入: 文档内容 + 难度级别 + 模式(quiz/feynman/interview)
输出: QuizSession / ChatReport / QuizVerifyResponse
```

**System Prompt 要点**：
- 你是一位严谨但鼓励式的考察官
- 选择题要设置有迷惑性的干扰项，填空题考察核心关键词
- 费曼模式：引导用户用自己的话解释，追问底层原理
- 面试模式：模拟真实面试场景，由浅入深追问
- 评估时给出具体得分、优点、弱项和改进建议
- 每道题标注 difficulty / errorProneLevel / importanceLevel

### 2.6 Healer Agent（补缺师）

| 属性 | 说明 |
|------|------|
| **职责** | 分析考察结果，识别知识薄弱点，生成补充学习材料 |
| **对应前端 API** | `AIAgentService.generateGapFillingContent` |
| **对应后端 API** | `POST /kb/:kbId/nodes` (新增补充节点) |
| **LLM 需求** | 中等推理模型（GPT-4o-mini），分析+生成结构化内容 |
| **工具** | `get_assessment_results`, `get_node_content`, `create_kb_node` |

**输入/输出**：
```
输入: AssessmentResult (得分、错题、弱项)
输出: KBNode[] (补充知识点，自动加入知识库)
```

**System Prompt 要点**：
- 你是一位诊断型学习顾问，擅长从错误中精准定位知识盲区
- 补充内容必须针对具体错误，不能泛泛而谈
- 生成的新节点 importance 设为 5（必须掌握），difficulty 比原节点低1级
- 新节点自动打上 "gap-filling" 标签，便于追踪

### 2.7 Reviewer Agent（审查官）

| 属性 | 说明 |
|------|------|
| **职责** | 审查用户笔记、总结学习历程、生成知识库全局摘要 |
| **对应前端 API** | `AIAgentService.reviewUserNote`, `AIAgentService.summarizeLearningJourney`, `AIAgentService.generateKBSummary` |
| **对应后端 API** | `POST /notes/review`, `POST /summaries` |
| **LLM 需求** | 强推理模型（GPT-4o），需要深度理解和评估 |
| **工具** | `get_note_content`, `get_learning_history`, `get_node_content` |

**输入/输出**：
```
输入: 笔记内容 + 学习历史 + AI总结
输出: ReviewResult (isAdequate, feedback) / LearningSummary / KBSummary
```

**System Prompt 要点**：
- 你是一位严格的学术审查员，但也善于发现学生的闪光点
- 笔记审查标准：是否覆盖核心概念、是否有自己的理解、是否有逻辑漏洞
- 学习总结要包含：整体评价、关键成长点、待提升方向、下一步建议
- 如果笔记不达标，给出具体的修改建议而非笼统评价

### 2.8 Companion Agent（伴学伙伴）

| 属性 | 说明 |
|------|------|
| **职责** | 分析用户行为、生成个性化情绪价值反馈、激励和干预 |
| **对应前端 API** | `AIAgentService.generateDynamicFeedback`, `FeedbackService.analyzeBehavior` |
| **对应后端 API** | WebSocket 实时推送 |
| **LLM 需求** | 轻量快速模型（GPT-4o-mini），需要低延迟响应 |
| **工具** | `get_behavior_logs`, `get_user_profile`, `get_combo_state` |

**输入/输出**：
```
输入: BehaviorData[] + UserProfile + 当前状态
输出: FeedbackData (类型、文案、操作按钮、情绪色调)
```

**System Prompt 要点**：
- 你是一位温暖但坚定的学习伙伴，像朋友一样关心用户
- 识别6种行为状态：IDLE(发呆)、STRUGGLING(挣扎)、RUSHING(赶进度)、LOST(迷失)、STREAK(连击)、BORED(无聊)
- 反馈文案要个性化，结合用户痛点和性格
- 干预型反馈提供具体行动选项，而非空洞鼓励
- 连击时放大成就感，挣扎时降低压力感

---

## 3. 7 步伴学循环状态机（LangGraph 实现）

### 3.1 状态定义

```python
from typing import TypedDict, Literal, Optional
from enum import Enum

class CompanionStatus(str, Enum):
    PLANNING = "PLANNING"
    LEARNING = "LEARNING"
    ASSESSING = "ASSESSING"
    GAP_FILLING = "GAP_FILLING"
    SUMMARY = "SUMMARY"
    NOTE_CREATION = "NOTE_CREATION"
    NOTE_REVIEW = "NOTE_REVIEW"
    DONE = "DONE"

class CompanionState(TypedDict):
    user_id: str
    kb_id: str
    current_node_id: Optional[str]
    status: CompanionStatus
    discipline_score: int
    last_feedback: str
    current_focus: str

    # 规划阶段产出
    daily_plan: Optional[dict]
    learning_path: Optional[dict]
    micro_goals: Optional[list]

    # 学习阶段产出
    learning_cards: Optional[list]
    qa_history: Optional[list]

    # 考察阶段产出
    assessment_score: Optional[float]
    assessment_details: Optional[dict]
    assessment_session_id: Optional[str]

    # 补缺阶段产出
    gap_nodes: Optional[list]

    # 总结阶段产出
    learning_summary: Optional[str]

    # 笔记阶段产出
    user_note: Optional[str]
    note_review: Optional[dict]

    # 行为数据
    behavior_logs: Optional[list]
    combo_count: int
```

### 3.2 StateGraph 定义

```python
from langgraph.graph import StateGraph, END

def build_companion_graph():
    graph = StateGraph(CompanionState)

    # 添加节点（每个节点对应一个智能体调用）
    graph.add_node("planning", planning_node)
    graph.add_node("learning", learning_node)
    graph.add_node("assessing", assessing_node)
    graph.add_node("gap_filling", gap_filling_node)
    graph.add_node("summary", summary_node)
    graph.add_node("note_creation", note_creation_node)
    graph.add_node("note_review", note_review_node)
    graph.add_node("done", done_node)

    # 设置入口
    graph.set_entry_point("planning")

    # 添加边（状态流转）
    graph.add_edge("planning", "learning")
    graph.add_edge("learning", "assessing")

    # 条件边：考察后根据得分决定走向
    graph.add_conditional_edges(
        "assessing",
        route_after_assessment,
        {
            "gap_filling": "gap_filling",
            "summary": "summary",
        }
    )

    # 补缺后回到学习阶段
    graph.add_edge("gap_filling", "learning")
    graph.add_edge("summary", "note_creation")
    graph.add_edge("note_creation", "note_review")

    # 条件边：笔记审查后决定是否通过
    graph.add_conditional_edges(
        "note_review",
        route_after_review,
        {
            "note_creation": "note_creation",  # 审查不通过，重写笔记
            "done": "done",
        }
    )

    graph.add_edge("done", END)

    return graph.compile()

def route_after_assessment(state: CompanionState) -> str:
    if state["assessment_score"] is not None and state["assessment_score"] < 80:
        return "gap_filling"
    return "summary"

def route_after_review(state: CompanionState) -> str:
    if state["note_review"] and not state["note_review"].get("isAdequate", True):
        return "note_creation"
    return "done"
```

### 3.3 节点实现模式

每个节点遵循统一的执行模式：

```python
async def planning_node(state: CompanionState) -> CompanionState:
    # 1. 构建智能体上下文
    context = await build_agent_context(state)

    # 2. 调用专业智能体
    planner = PlannerAgent(llm=get_llm("planner"))
    result = await planner.plan(
        kb_id=state["kb_id"],
        user_profile=context.user_profile,
        kb_nodes=context.kb_nodes,
    )

    # 3. 更新状态
    state["daily_plan"] = result.daily_plan
    state["learning_path"] = result.learning_path
    state["micro_goals"] = result.micro_goals
    state["status"] = CompanionStatus.LEARNING
    state["current_focus"] = result.current_focus

    # 4. 持久化
    await save_state(state)
    await BackendService.save_daily_plan(state["user_id"], result.daily_plan)

    return state
```

---

## 4. 技术栈选型

### 4.1 核心技术栈

| 层级 | 技术 | 选型理由 |
|------|------|----------|
| **API 层** | FastAPI | 高性能异步框架，原生支持 WebSocket，自动生成 OpenAPI 文档 |
| **Agent 框架** | LangGraph | 原生支持状态机编排、条件边、并行执行，与 LangChain 生态无缝集成 |
| **LLM 调用** | LangChain + litellm | 统一接口调用多模型（OpenAI/Anthropic/Ollama），支持 fallback |
| **关系数据库** | PostgreSQL | 成熟稳定，JSONB 支持灵活数据，全文搜索 |
| **缓存/会话** | Redis | 会话状态、行为日志缓冲、发布订阅 |
| **向量数据库** | Qdrant | 高性能向量检索，支持过滤，用于 RAG 和语义搜索 |
| **ORM** | SQLAlchemy 2.0 | 异步支持，类型安全，与 Alembic 配合做迁移 |
| **任务队列** | Celery + Redis | 异步任务（文档解析、批量生成），避免阻塞 API |
| **认证** | JWT (python-jose) | 无状态认证，前后端分离友好 |

### 4.2 LLM 模型分配策略

| 智能体 | 推荐模型 | 理由 |
|--------|----------|------|
| Orchestrator | GPT-4o-mini | 路由决策，不需要强推理 |
| Parser | GPT-4o / Claude 3.5 Sonnet | 文档结构理解需要强推理 |
| Planner | GPT-4o-mini | 规划任务结构化程度高 |
| Teacher | GPT-4o | 教学内容生成需要高质量输出 |
| Examiner | GPT-4o / Claude 3.5 Sonnet | 评估和追问需要强推理 |
| Healer | GPT-4o-mini | 分析+生成结构化内容 |
| Reviewer | GPT-4o | 深度理解和评估需要强推理 |
| Companion | GPT-4o-mini | 低延迟优先，快速响应 |

**Fallback 策略**：每个智能体配置 primary + fallback 模型，如 GPT-4o → Claude 3.5 Sonnet → GPT-4o-mini

### 4.3 Python 版本与依赖

```
Python 3.11+
langgraph >= 0.2
langchain >= 0.3
langchain-openai >= 0.1
langchain-anthropic >= 0.1
litellm >= 1.40
fastapi >= 0.111
uvicorn >= 0.30
sqlalchemy >= 2.0
alembic >= 1.13
asyncpg >= 0.29
redis >= 5.0
qdrant-client >= 1.9
celery >= 5.4
python-jose >= 3.3
pydantic >= 2.7
```

---

## 5. 项目目录结构

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                          # FastAPI 应用入口
│   ├── config.py                        # 配置管理 (Pydantic Settings)
│   │
│   ├── api/                             # API 路由层 (严格对齐前端契约)
│   │   ├── __init__.py
│   │   ├── deps.py                      # 依赖注入 (DB session, current user)
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py                # 总路由注册
│   │       ├── user.py                  # /api/user/*
│   │       ├── kb.py                    # /api/kb/*
│   │       ├── learning_path.py         # /api/learning-path/*
│   │       ├── assessment.py            # /api/assessment/*
│   │       └── companion.py             # /api/companion/* (伴学状态机)
│   │
│   ├── agents/                          # 多智能体系统
│   │   ├── __init__.py
│   │   ├── orchestrator.py              # 指挥官：状态机编排 + 任务路由
│   │   ├── parser.py                    # 解析专家：文档→知识树
│   │   ├── planner.py                   # 规划师：学习路径 + 每日计划
│   │   ├── teacher.py                   # 教学导师：卡片 + 答疑 + 盲盒
│   │   ├── examiner.py                  # 考察官：测验 + 费曼 + 面试
│   │   ├── healer.py                    # 补缺师：查漏补缺
│   │   ├── reviewer.py                  # 审查官：笔记审查 + 学习总结
│   │   ├── companion.py                 # 伴学伙伴：情绪反馈 + 行为分析
│   │   ├── base.py                      # 智能体基类
│   │   └── shared/
│   │       ├── __init__.py
│   │       ├── state.py                 # CompanionState 定义
│   │       ├── context.py               # 上下文构建器
│   │       ├── memory.py                # 三层记忆管理
│   │       └── prompts/                 # Prompt 模板目录
│   │           ├── orchestrator.md
│   │           ├── parser.md
│   │           ├── planner.md
│   │           ├── teacher.md
│   │           ├── examiner.md
│   │           ├── healer.md
│   │           ├── reviewer.md
│   │           └── companion.md
│   │
│   ├── models/                          # SQLAlchemy 数据模型
│   │   ├── __init__.py
│   │   ├── base.py                      # Base, engine, session
│   │   ├── user.py                      # User, UserProfile
│   │   ├── kb.py                        # KnowledgeBase, KBNode
│   │   ├── learning.py                  # LearningPlan, LearningRecord, MicroGoal
│   │   ├── assessment.py                # AssessmentSession, QuizQuestion, AssessmentResult
│   │   ├── note.py                      # Note, NoteReview
│   │   └── behavior.py                  # BehaviorLog, GamificationState
│   │
│   ├── schemas/                         # Pydantic 请求/响应模型
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── kb.py
│   │   ├── learning_path.py
│   │   ├── assessment.py
│   │   └── companion.py
│   │
│   ├── services/                        # 业务逻辑层
│   │   ├── __init__.py
│   │   ├── user_service.py
│   │   ├── kb_service.py
│   │   ├── learning_service.py
│   │   ├── assessment_service.py
│   │   ├── gamification_service.py
│   │   └── embedding_service.py         # 向量化与 RAG
│   │
│   ├── core/                            # 核心工具
│   │   ├── __init__.py
│   │   ├── llm.py                       # LLM 提供者抽象 (litellm 封装)
│   │   ├── auth.py                      # JWT 认证
│   │   ├── security.py                  # 密码哈希等
│   │   └── exceptions.py                # 自定义异常
│   │
│   └── tasks/                           # Celery 异步任务
│       ├── __init__.py
│       ├── document_parse.py            # 文档解析 (耗时任务)
│       └── kb_generate.py               # AI 批量生成文档
│
├── alembic/                             # 数据库迁移
│   ├── env.py
│   └── versions/
│
├── tests/                               # 测试
│   ├── conftest.py
│   ├── test_api/
│   ├── test_agents/
│   └── test_services/
│
├── scripts/                             # 运维脚本
│   ├── seed_db.py                       # 初始化数据
│   └── run_dev.py                       # 开发启动脚本
│
├── pyproject.toml                       # 项目配置
├── Dockerfile
├── docker-compose.yml                   # PostgreSQL + Redis + Qdrant + App
├── .env.example
└── README.md
```

---

## 6. 共享记忆与上下文传递

### 6.1 三层记忆架构

```
┌─────────────────────────────────────────────────┐
│  Layer 1: Working Memory (Redis)                │
│  ─────────────────────────────────────────────  │
│  • 当前 CompanionState (实时状态机)              │
│  • 活跃对话历史 (最近 20 轮)                     │
│  • 行为日志缓冲 (最近 100 条)                    │
│  • 连击计数 / 积分快照                           │
│  TTL: 会话级别，用户离线后 30 分钟过期            │
└─────────────────────────────────────────────────┘
          │
          ▼
┌─────────────────────────────────────────────────┐
│  Layer 2: Episodic Memory (PostgreSQL)          │
│  ─────────────────────────────────────────────  │
│  • 学习记录 (LearningRecord)                     │
│  • 考察记录 (AssessmentResult)                   │
│  • QA 历史 (QAHistory)                           │
│  • 笔记与审查结果 (Note, NoteReview)             │
│  • 行为日志归档 (BehaviorLog)                    │
│  持久化，支持按用户/知识库/时间范围查询           │
└─────────────────────────────────────────────────┘
          │
          ▼
┌─────────────────────────────────────────────────┐
│  Layer 3: Semantic Memory (Qdrant Vector DB)    │
│  ─────────────────────────────────────────────  │
│  • 知识库文档向量 (用于 RAG 检索)                │
│  • 用户画像向量 (用于个性化匹配)                  │
│  • 错题模式向量 (用于相似弱项推荐)                │
│  支持相似度搜索 + 元数据过滤                     │
└─────────────────────────────────────────────────┘
```

### 6.2 上下文构建器

每次智能体调用前，Context Builder 自动组装上下文：

```python
class AgentContext:
    user_profile: UserProfile
    kb_nodes: list[KBNode]
    current_node: Optional[KBNode]
    learning_history: list[LearningRecord]
    assessment_history: list[AssessmentResult]
    qa_history: list[QARecord]
    behavior_summary: BehaviorSummary
    rag_context: list[str]          # 从向量库检索的相关文档片段
    companion_state: CompanionState

async def build_agent_context(state: CompanionState) -> AgentContext:
    user_profile = await fetch_user_profile(state["user_id"])
    kb_nodes = await fetch_kb_nodes(state["kb_id"])
    current_node = await fetch_node(state["current_node_id"])
    learning_history = await fetch_recent_learning(state["user_id"], limit=20)
    assessment_history = await fetch_assessment_results(state["user_id"], state["kb_id"])
    qa_history = await fetch_qa_history(state["user_id"], state["current_node_id"])
    behavior_summary = await get_behavior_summary(state["user_id"])

    # RAG: 根据当前焦点检索相关文档
    rag_context = await vector_search(
        query=state["current_focus"],
        kb_id=state["kb_id"],
        limit=5
    )

    return AgentContext(
        user_profile=user_profile,
        kb_nodes=kb_nodes,
        current_node=current_node,
        learning_history=learning_history,
        assessment_history=assessment_history,
        qa_history=qa_history,
        behavior_summary=behavior_summary,
        rag_context=rag_context,
        companion_state=state,
    )
```

### 6.3 智能体间通信模式

| 模式 | 场景 | 实现 |
|------|------|------|
| **顺序链** | 7步循环：Planner→Teacher→Examiner | LangGraph StateGraph 边 |
| **并行执行** | 学习时同时生成卡片+反馈 | LangGraph 并行节点 |
| **事件驱动** | 用户行为触发 Companion 反馈 | Redis Pub/Sub → WebSocket |
| **异步任务** | 文档解析、批量生成 | Celery 任务队列 |

---

## 7. API 层设计（对齐前端契约）

### 7.1 路由映射表

后端 API 严格对齐前端已有的 API 文档和 Service 层契约：

| 前端 Service 方法 | 后端 API Endpoint | 处理智能体 |
|---|---|---|
| `UserService.getUserProfile` | `GET /api/user/profile` | (直接查库) |
| `UserService.updateUserProfile` | `PATCH /api/user/profile` | (直接查库) |
| `KBService.getKnowledgeBases` | `GET /api/kb` | (直接查库) |
| `KBService.createKnowledgeBase` | `POST /api/kb` | (直接查库) |
| `KBService.updateKnowledgeBase` | `PUT /api/kb/:id` | (直接查库) |
| `KBService.deleteKnowledgeBase` | `DELETE /api/kb/:id` | (直接查库) |
| `KBService.getKBNodesTree` | `GET /api/kb/:kbId/nodes/tree` | (直接查库) |
| `KBService.getKBNode` | `GET /api/kb/nodes/:id` | (直接查库) |
| `KBService.createKBNode` | `POST /api/kb/:kbId/nodes` | (直接查库) |
| `KBService.updateKBNode` | `PUT /api/kb/nodes/:id` | (直接查库) |
| `KBService.deleteKBNode` | `DELETE /api/kb/nodes/:id` | (直接查库) |
| `KBService.getKBGraph` | `GET /api/kb/:kbId/graph` | (直接查库) |
| `KBService.generateAIdocs` | `POST /api/kb/:kbId/ai/generate` | **Parser Agent** |
| `LearningPathService.generateKBPath` | `POST /api/learning-path/generate` | **Planner Agent** |
| `LearningPathService.generateMicroGoals` | `POST /api/learning-path/documents/:id/goals` | **Planner Agent** |
| `LearningPathService.getGoalCards` | `GET /api/learning-path/goals/:id/cards` | **Teacher Agent** |
| `LearningPathService.completeGoal` | `POST /api/learning-path/goals/:id/complete` | (直接查库) |
| `LearningPathService.askQuestion` | `POST /api/learning-path/goals/:id/qa` | **Teacher Agent** |
| `LearningPathService.saveNote` | `POST /api/learning-path/goals/:id/notes` | (直接查库) |
| `AssessmentService.generateQuiz` | `POST /api/assessment/quiz/generate` | **Examiner Agent** |
| `AssessmentService.verifyQuizAnswer` | `POST /api/assessment/quiz/verify` | **Examiner Agent** |
| `AssessmentService.submitQuiz` | `POST /api/assessment/quiz/submit` | **Examiner Agent** |
| `AssessmentService.startChat` | `POST /api/assessment/chat/start` | **Examiner Agent** |
| `AssessmentService.sendChatMessage` | `POST /api/assessment/chat/message` | **Examiner Agent** |
| `AssessmentService.endChatAndGetReport` | `POST /api/assessment/chat/end` | **Examiner Agent** |
| `AIAgentService.parseDocumentToKBTree` | `POST /api/kb/:kbId/ai/parse` | **Parser Agent** |
| `AIAgentService.generateDailyPlan` | `POST /api/companion/plan` | **Planner Agent** |
| `AIAgentService.generateGapFillingContent` | `POST /api/companion/gap-fill` | **Healer Agent** |
| `AIAgentService.summarizeLearningJourney` | `POST /api/companion/summarize` | **Reviewer Agent** |
| `AIAgentService.reviewUserNote` | `POST /api/companion/review-note` | **Reviewer Agent** |
| `AIAgentService.generateDynamicFeedback` | `WS /api/companion/feedback` | **Companion Agent** |
| `BackendService.logBehaviorAction` | `POST /api/behavior/log` | **Companion Agent** |

### 7.2 伴学状态机 API

新增一组伴学状态机专用 API，前端通过这组 API 驱动整个 7 步循环：

| Endpoint | 说明 |
|---|---|
| `POST /api/companion/start` | 启动伴学会话，初始化状态机 |
| `GET /api/companion/state` | 获取当前伴学状态 |
| `POST /api/companion/advance` | 推进到下一步（由前端触发或自动触发） |
| `POST /api/companion/action` | 执行当前步骤的某个动作（如提交答案、保存笔记） |
| `WS /api/companion/ws` | WebSocket 连接，接收实时反馈推送 |

---

## 8. 数据库模型设计

### 8.1 核心表结构

```sql
-- 用户
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE,
    avatar VARCHAR(500),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 用户画像 (JSONB 灵活存储)
CREATE TABLE user_profiles (
    user_id UUID PRIMARY KEY REFERENCES users(id),
    learning_status JSONB NOT NULL DEFAULT '{}',
    pain_points JSONB NOT NULL DEFAULT '[]',
    schedule JSONB NOT NULL DEFAULT '{}',
    preferences JSONB NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 知识库
CREATE TABLE knowledge_bases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    title VARCHAR(255) NOT NULL,
    description TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 知识节点
CREATE TABLE kb_nodes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    kb_id UUID NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    parent_id UUID REFERENCES kb_nodes(id) ON DELETE CASCADE,
    title VARCHAR(500) NOT NULL,
    content TEXT DEFAULT '',
    importance SMALLINT DEFAULT 3 CHECK (importance BETWEEN 1 AND 5),
    difficulty SMALLINT DEFAULT 3 CHECK (difficulty BETWEEN 1 AND 5),
    status VARCHAR(20) DEFAULT 'new' CHECK (status IN ('new', 'learning', 'mastered')),
    tags JSONB NOT NULL DEFAULT '[]',
    sort_order INT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_kb_nodes_kb_id ON kb_nodes(kb_id);
CREATE INDEX idx_kb_nodes_parent_id ON kb_nodes(parent_id);

-- 学习记录
CREATE TABLE learning_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    node_id UUID NOT NULL REFERENCES kb_nodes(id),
    status VARCHAR(20) DEFAULT 'new',
    time_spent INT DEFAULT 0,
    last_accessed TIMESTAMPTZ DEFAULT NOW()
);

-- 考察会话
CREATE TABLE assessment_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    kb_id UUID NOT NULL REFERENCES knowledge_bases(id),
    mode VARCHAR(20) NOT NULL CHECK (mode IN ('quiz', 'feynman', 'interview')),
    difficulty VARCHAR(10) DEFAULT 'medium',
    score FLOAT,
    details JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    ended_at TIMESTAMPTZ
);

-- 笔记
CREATE TABLE notes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    node_id UUID NOT NULL REFERENCES kb_nodes(id),
    content TEXT NOT NULL DEFAULT '',
    ai_review JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 行为日志
CREATE TABLE behavior_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    action_type VARCHAR(50) NOT NULL,
    metadata JSONB DEFAULT '{}',
    timestamp TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_behavior_logs_user_time ON behavior_logs(user_id, timestamp DESC);

-- QA 历史
CREATE TABLE qa_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    node_id UUID NOT NULL REFERENCES kb_nodes(id),
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT NOW()
);

-- 伴学会话状态
CREATE TABLE companion_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    kb_id UUID NOT NULL REFERENCES knowledge_bases(id),
    status VARCHAR(30) NOT NULL DEFAULT 'PLANNING',
    state_data JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 游戏化状态
CREATE TABLE gamification_states (
    user_id UUID PRIMARY KEY REFERENCES users(id),
    points INT DEFAULT 0,
    level INT DEFAULT 1,
    combo_count INT DEFAULT 0,
    achievements JSONB NOT NULL DEFAULT '[]',
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

### 8.2 向量存储 (Qdrant)

```python
# Collection: kb_documents
# 用途: 知识库文档的向量索引，用于 RAG 检索
{
    "vectors": {"size": 1536, "distance": "Cosine"},
    "payload_schema": {
        "node_id": "keyword",
        "kb_id": "keyword",
        "title": "text",
        "tags": "keyword[]",
    }
}

# Collection: user_profiles
# 用途: 用户画像向量，用于相似用户推荐
{
    "vectors": {"size": 1536, "distance": "Cosine"},
    "payload_schema": {
        "user_id": "keyword",
    }
}
```

---

## 9. 智能体基类设计

```python
from abc import ABC, abstractmethod
from langchain_core.language_models import BaseChatModel

class BaseAgent(ABC):
    name: str
    description: str
    llm: BaseChatModel
    tools: list

    def __init__(self, llm: BaseChatModel):
        self.llm = llm
        self.tools = self._init_tools()

    @abstractmethod
    def _init_tools(self) -> list:
        pass

    @abstractmethod
    async def execute(self, context: AgentContext, **kwargs) -> dict:
        pass

    def _load_prompt(self) -> str:
        prompt_path = Path(__file__).parent / "shared" / "prompts" / f"{self.name}.md"
        return prompt_path.read_text(encoding="utf-8")
```

每个智能体实现示例（以 Planner Agent 为例）：

```python
class PlannerAgent(BaseAgent):
    name = "planner"
    description = "学习规划师：生成学习路径、每日计划和微粒化目标"

    def _init_tools(self) -> list:
        return [
            get_user_profile_tool,
            get_kb_nodes_tool,
            get_learning_history_tool,
        ]

    async def execute(self, context: AgentContext, **kwargs) -> dict:
        prompt = self._load_prompt()
        chain = self.llm.bind_tools(self.tools) | PydanticOutputParser(pydantic_object=PlanResult)

        result = await chain.ainvoke({
            "system": prompt,
            "context": context_to_text(context),
            "task": kwargs.get("task", "generate_plan"),
        })

        return result.model_dump()
```

---

## 10. 部署架构

### 10.1 Docker Compose 开发环境

```yaml
version: "3.9"

services:
  app:
    build: .
    ports:
      - "8000:8000"
    env_file: .env
    depends_on:
      - postgres
      - redis
      - qdrant
    volumes:
      - ./app:/app/app

  celery-worker:
    build: .
    command: celery -A app.tasks worker -l info
    env_file: .env
    depends_on:
      - redis

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: moji_study
      POSTGRES_USER: moji
      POSTGRES_PASSWORD: moji_dev_2026
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  qdrant:
    image: qdrant/qdrant:latest
    ports:
      - "6333:6333"
    volumes:
      - qdrant_data:/qdrant/storage

volumes:
  pgdata:
  qdrant_data:
```

### 10.2 生产部署建议

```
                    ┌─────────────┐
                    │   Nginx     │
                    │  (反向代理)  │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
        ┌─────▼─────┐┌────▼────┐┌─────▼─────┐
        │ FastAPI    ││ FastAPI ││ FastAPI    │
        │ Worker 1   ││ Worker 2││ Worker N   │
        └─────┬──────┘└────┬────┘└─────┬─────┘
              │            │            │
    ┌─────────▼───────────▼───────────▼─────────┐
    │           PostgreSQL (RDS)                 │
    │           Redis (ElastiCache)              │
    │           Qdrant (Managed)                 │
    └───────────────────────────────────────────┘
```

---

## 11. 前后端对接策略

### 11.1 渐进式对接

分 3 个阶段逐步替换前端 Mock 服务：

**阶段 1：基础 CRUD 对接**
- 替换 `KBService` 中的知识库和节点 CRUD
- 替换 `UserService` 中的用户管理
- 替换 `BackendService` 中的进度保存和笔记保存
- 此阶段不涉及 AI 智能体，仅打通数据层

**阶段 2：AI 智能体对接**
- 替换 `AIAgentService` 中的所有 AI 生成方法
- 替换 `LearningPathService` 中的路径生成和卡片生成
- 替换 `AssessmentService` 中的题目生成和评估
- 替换 `FeedbackService` 中的行为分析

**阶段 3：伴学状态机对接**
- 启用 `CompanionState` 状态机
- 前端通过 `/api/companion/*` 驱动 7 步循环
- 启用 WebSocket 实时反馈推送
- 启用游戏化系统

### 11.2 前端改造点

对接后端时，前端需要做以下调整：

1. **统一 API 客户端**：创建 `apiClient.ts`，统一管理 baseURL、认证头、错误处理
2. **替换 Mock 服务**：将各 Service 中的 Mock 实现替换为真实 API 调用
3. **WebSocket 集成**：添加 WebSocket 连接管理，接收实时反馈
4. **状态同步**：伴学状态由后端状态机驱动，前端仅做展示

---

## 12. 开发路线图

### Phase 1：基础设施（1-2 周）
- [ ] 搭建 FastAPI 项目骨架
- [ ] 配置 PostgreSQL + Redis + Qdrant
- [ ] 实现数据库模型和迁移
- [ ] 实现 JWT 认证
- [ ] 实现基础 CRUD API（User, KB, Node）

### Phase 2：智能体核心（2-3 周）
- [ ] 实现 BaseAgent 基类和上下文构建器
- [ ] 实现 Parser Agent（文档解析）
- [ ] 实现 Planner Agent（学习规划）
- [ ] 实现 Teacher Agent（教学内容生成）
- [ ] 实现 Examiner Agent（考察评估）
- [ ] 实现 Healer Agent（查漏补缺）
- [ ] 实现 Reviewer Agent（笔记审查）
- [ ] 实现 Companion Agent（情绪反馈）

### Phase 3：状态机编排（1-2 周）
- [ ] 实现 LangGraph StateGraph
- [ ] 实现 Orchestrator Agent
- [ ] 实现伴学状态机 API
- [ ] 实现 WebSocket 实时推送

### Phase 4：前后端联调（1-2 周）
- [ ] 前端 API 客户端改造
- [ ] 逐模块替换 Mock 服务
- [ ] 端到端测试
- [ ] 性能优化和 Bug 修复
