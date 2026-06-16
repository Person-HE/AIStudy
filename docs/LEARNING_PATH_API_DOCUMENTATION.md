# 智能学习路径模块 API 文档 (LEARNING_PATH_API_DOCUMENTATION)

本文档定义了智能学习路径模块所需的后端 API 接口。该模块的核心逻辑是：
1. 用户选择一个知识库。
2. AI 根据知识库中的所有文档，生成一个**整体学习路径 (KBPath)**，其中每个节点对应一个文档。
3. 当用户选中某个文档时，AI 针对该文档的内容，生成多个**微小目标 (MicroGoals)**。
4. 每个微小目标包含 4 张学习卡片（原文、总结、动画、掌握要求）。

---

## 1. 生成知识库整体学习路径 (知识星盘)

**描述**: 根据用户选择的知识库，生成整体的学习路径。路径中的每个节点对应知识库中的一个文档。

- **URL**: `/api/learning-path/generate`
- **Method**: `POST`
- **Auth Required**: Yes

**Request Body**:
```json
{
  "kbId": "string" // 知识库 ID
}
```

**Response (200 OK)**:
```json
{
  "pathId": "string",
  "kbId": "string",
  "title": "string", // 学习路径的整体标题
  "documents": [
    {
      "id": "string", // 文档 ID
      "title": "string", // 文档标题
      "isCompleted": "boolean" // 该文档是否已学完
    }
  ]
}
```

---

## 2. 生成文档的微小目标

**描述**: 当用户在星盘中选中某个文档时，调用此接口。AI 会根据该文档的具体内容，将其拆解为多个细化的微小目标。

- **URL**: `/api/learning-path/documents/:documentId/goals`
- **Method**: `POST`
- **Auth Required**: Yes

**URL Parameters**:
- `documentId`: 文档 ID

**Response (200 OK)**:
```json
[
  {
    "id": "string", // 微小目标 ID
    "documentId": "string", // 所属文档 ID
    "title": "string", // 微小目标标题 (例如："什么是事件冒泡？")
    "isCompleted": "boolean"
  }
]
```

---

## 3. 获取微小目标的学习卡片内容

**描述**: 获取某个微小目标的详细学习内容。返回的数据必须是 4 张卡片，且 `html` 字段包含完整的、带有 Tailwind CSS 类的 HTML 字符串。

- **URL**: `/api/learning-path/goals/:goalId/cards`
- **Method**: `GET`
- **Auth Required**: Yes

**URL Parameters**:
- `goalId`: 微小目标 ID

**Response (200 OK)**:
```json
{
  "cards": [
    {
      "type": "content",
      "title": "原文内容",
      "html": "<div class=\"prose\">...</div>"
    },
    {
      "type": "summary",
      "title": "概括总结",
      "html": "<div class=\"grid\">...</div>" // 建议使用 Bento Grid 布局
    },
    {
      "type": "animation",
      "title": "动画演示",
      "html": "<div><input data-css-var=\"--speed\" />...</div>" // 包含可交互的 input 和 CSS 动画
    },
    {
      "type": "mastery",
      "title": "掌握要求",
      "html": "<div class=\"flex flex-col\">...</div>" // 建议使用带数字徽章的列表
    }
  ]
}
```

---

## 4. 标记微小目标完成

**描述**: 用户在看完最后一张卡片后，点击“完成学习”时调用。

- **URL**: `/api/learning-path/goals/:goalId/complete`
- **Method**: `POST`
- **Auth Required**: Yes

**URL Parameters**:
- `goalId`: 微小目标 ID

**Response (200 OK)**:
```json
{
  "success": true,
  "documentCompleted": "boolean" // 如果这是该文档的最后一个微小目标，返回 true
}
```

---

## 5. 针对微小目标的 AI 答疑 (对话考官)

**描述**: 用户在学习某个微小目标时，向 AI 提问。

- **URL**: `/api/learning-path/goals/:goalId/qa`
- **Method**: `POST`
- **Auth Required**: Yes

**Request Body**:
```json
{
  "message": "string", // 用户提问的内容
  "history": [ // 历史对话记录 (可选)
    { "role": "user" | "assistant", "content": "string" }
  ]
}
```

**Response (200 OK)**:
```json
{
  "reply": "string" // AI 的回答
}
```

---

## 6. 保存学习笔记

**描述**: 用户在学习某个微小目标时，记录的笔记保存到知识库中。

- **URL**: `/api/learning-path/goals/:goalId/notes`
- **Method**: `POST`
- **Auth Required**: Yes

**Request Body**:
```json
{
  "content": "string" // 笔记内容 (Markdown 格式)
}
```

**Response (200 OK)**:
```json
{
  "success": true,
  "noteNodeId": "string", // 在知识库中新创建的笔记节点 ID
  "message": "string" // 提示信息
}
```
