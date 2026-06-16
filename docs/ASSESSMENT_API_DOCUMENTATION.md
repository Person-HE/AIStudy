# 考察模块 (Assessment) 后端 API 接口文档

本文档详细描述了考察模块所需的后端 API 接口。这些接口涵盖了题目生成、答题验证、费曼学习法/对话考官的 AI 对话以及最终评估报告的生成。

**基础路径 (Base URL)**: `/api`
**认证方式**: 请求头需携带 `Authorization: Bearer <token>`

---

## 1. 题目闯关模式 (Quiz Mode)

### 1.1 生成闯关题目
根据用户选择的文档节点和难度，调用 AI 智能体生成相关的题目（单选、多选、填空）。
**注意：为了防止作弊，此接口不返回正确答案和解析。**

*   **Endpoint**: `POST /assessment/quiz/generate`
*   **功能**: 用户在“题目闯关”模式下选择文档、难度并点击“开始”时调用。
*   **请求参数 (Body)**:
    ```json
    {
      "documentIds": ["doc-1", "doc-2"], // 用户选择要考察的文档节点ID
      "difficultyLevel": "medium", // 整体难度偏好 (easy, medium, hard)
      "questionCount": 5 // 期望生成的题目数量
    }
    ```
*   **返回参数 (200 OK)**:
    ```json
    {
      "sessionId": "quiz-session-123",
      "totalTimeLimit": 120, // 总答题时间限制（秒），根据整体难度计算
      "questions": [
        {
          "id": "q-001",
          "type": "single_choice", // single_choice, multiple_choice, fill_in_blank
          "content": "TCP协议在建立连接时需要进行几次握手？",
          "options": ["2次", "3次", "4次", "5次"], // 填空题可为空
          "difficulty": 2, // 难度系数 1-5
          "errorProneLevel": 4, // 易错程度 1-5
          "importanceLevel": 5, // 考察重点程度 1-5
          "timeLimit": 15 // 该题目的建议答题时间（秒），不宜过长
        }
        // ... 其他题目
      ]
    }
    ```

### 1.2 验证单道题目答案并获取解析
用户提交单道题目的答案后，调用此接口验证对错并获取大白话解析。

*   **Endpoint**: `POST /assessment/quiz/verify`
*   **功能**: 用户在单道题目点击“提交答案”或倒计时结束时调用。
*   **请求参数 (Body)**:
    ```json
    {
      "sessionId": "quiz-session-123",
      "questionId": "q-001",
      "userAnswer": ["3次"]
    }
    ```
*   **返回参数 (200 OK)**:
    ```json
    {
      "isCorrect": true,
      "correctAnswer": ["3次"],
      "explanation": "TCP建立连接需要三次握手：第一次客户端发送SYN，第二次服务端回复SYN+ACK，第三次客户端回复ACK。这样能确保双方收发能力正常。"
    }
    ```

### 1.3 提交最终答题结果
将用户的整体答题结果提交到后端进行记录和分析，生成最终报告。

*   **Endpoint**: `POST /assessment/quiz/submit`
*   **功能**: 用户完成所有题目后调用，用于记录学习数据并生成报告。
*   **请求参数 (Body)**:
    ```json
    {
      "sessionId": "quiz-session-123",
      "answers": [
        {
          "questionId": "q-001",
          "userAnswer": ["3次"],
          "isCorrect": true,
          "timeSpent": 10 // 耗时（秒）
        }
      ]
    }
    ```
*   **返回参数 (200 OK)**:
    ```json
    {
      "score": 100,
      "summary": "表现完美！基础知识掌握得很扎实。",
      "correctCount": 5,
      "totalCount": 5
    }
    ```

---

## 2. 费曼学习法 & 对话考官模式 (Feynman & Interview Modes)

### 2.1 初始化对话会话
选择文档和难度后，初始化与 AI 智能体的对话会话。

*   **Endpoint**: `POST /assessment/chat/start`
*   **功能**: 用户选择文档、难度并进入费曼或考官模式时调用。
*   **请求参数 (Body)**:
    ```json
    {
      "mode": "feynman", // "feynman" (费曼学习法) 或 "interview" (对话考官)
      "documentIds": ["doc-1"], // 关联的文档节点ID
      "difficultyLevel": "hard" // 考察难度 (easy, medium, hard)
    }
    ```
*   **返回参数 (200 OK)**:
    ```json
    {
      "sessionId": "chat-session-456",
      "initialMessage": "你好！我是你的费曼学习助手。请用你自己的话，向我解释一下什么是 TCP/IP 协议？",
      "timeLimitPerTurn": 60 // 每轮对话的限制时间（秒），根据难度动态设定
    }
    ```

### 2.2 发送对话消息
与 AI 智能体进行多轮对话。

*   **Endpoint**: `POST /assessment/chat/message`
*   **功能**: 用户在聊天框发送消息或倒计时结束时调用。
*   **请求参数 (Body)**:
    ```json
    {
      "sessionId": "chat-session-456",
      "message": "TCP/IP 就是一种网络通信的规则...",
      "isTimeout": false // 是否是因为倒计时结束而自动发送的
    }
    ```
*   **返回参数 (200 OK)**:
    ```json
    {
      "reply": "你解释得很好！不过你提到了‘规则’，能具体说说它包含哪些层级吗？",
      "suggestEnd": false // AI 智能体是否认为考察已经充分，建议结束对话
    }
    ```

### 2.3 结束对话并获取全面解析
用户主动结束，或 AI 建议结束后，调用此接口获取全面的评估报告。

*   **Endpoint**: `POST /assessment/chat/end`
*   **功能**: 点击“结束考察”按钮时调用。
*   **注意**: 这是一个独立的 API，专门用于生成最终的全面解析，而不是普通的对话 API。
*   **请求参数 (Body)**:
    ```json
    {
      "sessionId": "chat-session-456"
    }
    ```
*   **返回参数 (200 OK)**:
    ```json
    {
      "score": 85,
      "summary": "你对 TCP/IP 的整体概念理解得不错，能够用通俗的语言表达出来。",
      "strengths": ["核心概念清晰", "表达流畅"],
      "weaknesses": ["对四层模型的具体职责划分不够明确"],
      "detailedAnalysis": "在对话中，你准确指出了... 但是在被问到...时，显得有些犹豫。建议复习文档中的‘网络层与传输层的区别’部分。",
      "suggestedReviewNodes": ["doc-2"] // 建议复习的文档节点ID
    }
    ```
