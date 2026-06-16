# 用户模块 API 文档 (USER_API_DOCUMENTATION)

本文档定义了用户模块所需的后端 API 接口。用户模块主要用于收集和管理用户的多维度详细信息，包括基本信息、学习状态、学习痛点、时间安排等。这些信息将被用于其他模块（如智能学习路径规划、AI 答疑等）以提供个性化的服务。

---

## 1. 获取用户资料

**描述**: 获取当前登录用户的详细资料信息。

- **URL**: `/api/user/profile`
- **Method**: `GET`
- **Auth Required**: Yes

**Response (200 OK)**:
```json
{
  "id": "string",
  "username": "string",
  "email": "string",
  "avatar": "string",
  "learningStatus": {
    "role": "string", // 身份角色 (如: 学生、在职人员、自由职业者)
    "currentLevel": "string", // 当前水平 (如: 零基础、入门、进阶、精通)
    "primaryGoal": "string" // 主要学习目标 (如: 升职加薪、兴趣爱好、考试考证)
  },
  "painPoints": [
    "string" // 学习痛点 (如: "时间碎片化", "难以坚持", "理论难懂", "缺乏实战")
  ],
  "schedule": {
    "availableDays": ["string"], // 可用学习日 (如: ["Monday", "Wednesday", "Weekend"])
    "dailyHours": "number", // 每日预计学习时长 (小时)
    "preferredTime": "string" // 偏好学习时段 (如: "Morning", "Evening", "Night")
  },
  "preferences": {
    "learningStyle": "string", // 学习风格 (如: "视觉型", "听觉型", "实践型")
    "difficultyPreference": "string" // 难度偏好 (如: "循序渐进", "挑战自我")
  }
}
```

---

## 2. 更新用户资料

**描述**: 更新当前登录用户的详细资料信息。支持部分更新 (PATCH)。

- **URL**: `/api/user/profile`
- **Method**: `PATCH`
- **Auth Required**: Yes

**Request Body**:
```json
{
  "username": "string",
  "learningStatus": {
    "role": "string",
    "currentLevel": "string",
    "primaryGoal": "string"
  },
  "painPoints": ["string"],
  "schedule": {
    "availableDays": ["string"],
    "dailyHours": "number",
    "preferredTime": "string"
  },
  "preferences": {
    "learningStyle": "string",
    "difficultyPreference": "string"
  }
}
```

**Response (200 OK)**:
```json
{
  "success": true,
  "profile": {
    // 更新后的完整用户资料对象
  }
}
```
