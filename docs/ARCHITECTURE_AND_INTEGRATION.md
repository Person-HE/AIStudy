# AI 伴学系统 - 架构与集成文档

## 1. 项目概述

本项目是一个基于“行为心理学”和“游戏化”设计的 AI 伴学系统。旨在解决用户在学习过程中的拖延、缺乏动力、注意力不集中等痛点。系统通过“极简启动（盲盒模式）”、“目标微粒化”、“即时情绪价值反馈”以及“星盘技能树”等机制，引导用户进入并保持心流状态。

## 2. 核心数据模型 (Data Models)

在对接后端数据库时，建议参考以下核心数据实体进行表结构设计：

*   **User (用户)**: `id`, `name`, `avatar`, `dailyGoalMinutes`, `identity`, `painPoints`, `learningStyle`, `settings`
*   **KnowledgeBase (知识库)**: `id`, `userId`, `title`, `description`, `sourceType` (file/url/text), `createdAt`
*   **KBNode (知识节点/技能树节点)**: `id`, `kbId`, `title`, `content`, `type` (folder/file), `importance`, `difficulty`, `status` (locked/unlocked/mastered), `tags`, `parentId`
*   **LearningRecord (学习记录)**: `id`, `userId`, `nodeId`, `status`, `timeSpent`, `lastAccessed`
*   **AssessmentRecord (测验记录)**: `id`, `userId`, `nodeId`, `kbId`, `score`, `details` (错题/反馈), `createdAt`
*   **Note (学习笔记)**: `id`, `userId`, `nodeId`, `content`, `aiReviewResult`, `createdAt`, `updatedAt`
*   **BehaviorLog (行为日志)**: `id`, `userId`, `actionType` (e.g., 'combo', 'qa_ask', 'next_card'), `metadata`, `timestamp`
*   **QAHistory (答疑历史)**: `id`, `userId`, `nodeId`, `question`, `answer`, `timestamp`

## 3. 代码目录结构

```text
src/
├── core/                   # 核心定义
│   └── types/index.ts      # 全局 TypeScript 类型定义
├── data/                   # 本地数据/Mock数据
│   └── mockData.ts         # 知识库 Mock 数据 (MOCK_KB)
├── services/               # 服务层 (对接后端与 AI Agent)
│   ├── AIAgentService.ts   # AI 智能体服务 (生成拆解步骤、盲盒文案、动态反馈等)
│   ├── BackendService.ts   # 后端 API 服务 (获取数据、保存进度等)
│   └── SoundService.ts     # 音效服务
├── lib/                    # 核心逻辑库
│   └── BehaviorEngine.ts   # 行为引擎 (记录用户操作，触发反馈)
├── components/             # React 组件
│   ├── shared/             # 公共组件 (HandCard, HandButton)
│   ├── companion/          # 伴学反馈相关组件 (CompanionFeedback, Onboarding)
│   ├── learning/           # 学习主界面 (LearningView, 包含盲盒和星盘)
│   ├── kb/                 # 知识库管理界面
│   └── assessment/         # 测验界面
├── App.tsx                 # 应用主入口，状态管理与路由分发
└── index.css               # 全局样式 (Tailwind)
```

## 4. 完整用户旅程与 API 对接映射 (User Journey & API Mapping)

为了确保功能无遗漏，以下从**架构师和用户操作**的双重视角，梳理用户在系统中的每一步操作及其对应的 Backend API 和 AI Agent API。

### 阶段一：账号初始化与引导 (Onboarding)
**用户操作**：新用户首次登录，填写个人信息、痛点和学习风格。
*   **Backend API**:
    *   `GET /api/v1/user/profile` -> `BackendService.fetchUserProfile(userId)` (检查是否是新用户)
    *   `POST /api/v1/user/profile` -> `BackendService.updateUserProfile(userId, profile)` (保存引导问卷数据)

### 阶段二：知识库管理 (KB Management)
**用户操作**：用户进入主页，查看已有知识库，或上传 PDF/输入文本创建新知识库。用户也可以修改或删除知识库。
*   **Backend API**:
    *   `GET /api/v1/knowledge-bases` -> `BackendService.fetchKnowledgeBases(userId)`
    *   `POST /api/v1/knowledge-bases` -> `BackendService.createKnowledgeBase(userId, sourceData)`
    *   `DELETE /api/v1/knowledge-bases/:kbId` -> `BackendService.deleteKnowledgeBase(userId, kbId)`
    *   `PUT /api/v1/knowledge-bases/:kbId` -> `BackendService.updateKnowledgeBase(userId, kbId, metadata)`
    *   `GET /api/v1/knowledge-bases/:kbId/nodes` -> `BackendService.fetchKBNodes(userId, kbId)` (获取星盘数据)
*   **AI Agent API**:
    *   `POST /api/ai/parse-document` -> `AIAgentService.parseDocumentToKBTree(content)` (将长文档智能拆解为带有层级、重要度、难度评估的树状结构)
    *   `POST /api/ai/generate-kb-summary` -> `AIAgentService.generateKBSummary(content)` (生成整个知识库的全局概述)

### 阶段三：7步 AI 伴学循环 (The 7-Step AI Companion Loop)

系统设计了严格的 7 步状态机循环，实现“AI 全程指导和监督用户学习”。

#### 步骤 1：规划阶段 (PLANNING)
**用户操作**：用户在星盘中点击一个节点，或由 AI 自动推荐今日学习内容。
*   **AI Agent API**: `POST /api/ai/generate-daily-plan` -> `AIAgentService.generateDailyPlan(kbId, profile)`
*   **Backend API**: `POST /api/v1/plans/daily` -> `BackendService.saveDailyPlan(userId, plan)`

#### 步骤 2：学习与监督 (LEARNING)
**用户操作**：用户进入学习界面，阅读微粒化卡片，查看交互动画，在右侧提问，点击“下一卡片”。
*   **AI Agent API**:
    *   `POST /api/ai/generate-hook` -> `AIAgentService.generateBlindBoxHook(title)` (生成盲盒文案)
    *   `POST /api/ai/generate-steps` -> `AIAgentService.generateLearningSteps(content, title)` (拆解微粒化卡片)
    *   `POST /api/ai/generate-animation` -> `AIAgentService.generateAnimationConfig(content)` (生成交互式动画的配置参数)
    *   `POST /api/ai/chat` -> `AIAgentService.answerQuestion(question, context)` (智能答疑)
    *   `POST /api/ai/generate-feedback` -> `AIAgentService.generateDynamicFeedback(actionType, combo)` (实时情绪价值反馈)
*   **Backend API**:
    *   `POST /api/v1/behavior/log` -> `BackendService.logBehaviorAction(userId, action, metadata)` (记录翻页、连击等行为)
    *   `POST /api/v1/qa/history` -> `BackendService.saveQAHistory(userId, nodeId, question, answer)` (保存答疑记录)
    *   `GET /api/v1/qa/history/:nodeId` -> `BackendService.fetchQAHistory(userId, nodeId)` (加载历史答疑)

#### 步骤 3：考察与评估 (ASSESSING)
**用户操作**：学习完所有卡片后，自动进入测验模块，进行选择题或费曼讲解。
*   **AI Agent API**:
    *   `POST /api/ai/generate-quiz` -> `AIAgentService.generateQuiz(content)` (动态生成客观题)
    *   `POST /api/ai/evaluate-response` -> `AIAgentService.evaluateResponse(mode, question, answer)` (评估主观回答，指出漏洞)
*   **Backend API**:
    *   `POST /api/v1/assessment/result` -> `BackendService.saveAssessmentResult(userId, kbId, score, details)`

#### 步骤 4：查漏补缺 (GAP_FILLING)
**系统操作**：如果用户得分低于设定阈值（如 80 分），系统自动触发。
*   **AI Agent API**: `POST /api/ai/generate-gap-content` -> `AIAgentService.generateGapFillingContent(assessmentResults)` (根据错题生成补充知识点)
*   **Backend API**: `POST /api/v1/knowledge-bases/:kbId/nodes` -> `BackendService.addKBNode(userId, kbId, node)` (将新生成的补充节点加入知识库，随后自动跳回步骤 2)

#### 步骤 5：总结学习历程 (SUMMARY)
**系统操作**：用户测验达标后，AI 对本次学习进行全局总结。
*   **AI Agent API**: `POST /api/ai/summarize-journey` -> `AIAgentService.summarizeLearningJourney(history)`
*   **Backend API**: `POST /api/v1/summaries` -> `BackendService.saveLearningSummary(userId, summary)`

#### 步骤 6：创建学习笔记 (NOTE_CREATION)
**用户操作**：用户在右侧笔记区，根据 AI 的总结撰写自己的笔记，点击“保存并提交审查”。
*   **Backend API**:
    *   `GET /api/v1/notes/:nodeId` -> `BackendService.fetchNotes(userId, nodeId)`
    *   `POST /api/v1/notes` -> `BackendService.saveNote(userId, nodeId, content)`

#### 步骤 7：笔记审查 (NOTE_REVIEW)
**系统操作**：AI 审查用户的笔记，判断是否真正掌握。
*   **AI Agent API**: `POST /api/ai/review-note` -> `AIAgentService.reviewUserNote(noteContent, history)`
*   **Backend API**:
    *   `POST /api/v1/notes/review` -> `BackendService.saveNoteReview(userId, nodeId, review)`
    *   `POST /api/v1/progress/update` -> `BackendService.updateNodeProgress(userId, nodeId, 'mastered')` (审查通过后，正式将节点标记为已掌握，状态机回到步骤 1)

### 阶段四：全局设置 (Settings)
**用户操作**：用户在设置面板调整音效、主题等偏好。
*   **Backend API**: `PUT /api/v1/user/settings` -> `BackendService.updateUserSettings(userId, settings)`

## 5. 总结

本文档从数据模型、用户旅程和 API 映射三个维度，全面梳理了 AI 伴学系统所需的所有后端与 AI 接口。开发人员在进行真实后端对接时，请严格按照 `BackendService.ts` 和 `AIAgentService.ts` 中定义的 `TODO` 注释逐一实现，确保没有任何功能遗漏。
