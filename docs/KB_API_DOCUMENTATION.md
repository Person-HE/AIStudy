# 知识库模块 (Knowledge Base) 后端 API 接口文档

本文档详细描述了知识库模块所需的后端 API 接口。这些接口涵盖了知识库的管理、文档节点的 CRUD 操作、知识图谱数据的获取以及 AI 辅助生成等核心功能。

**基础路径 (Base URL)**: `/api`
**认证方式**: 请求头需携带 `Authorization: Bearer <token>`

---

## 1. 知识库管理 (Knowledge Base Management)

### 1.1 获取知识库列表
获取当前用户拥有的所有知识库。

*   **Endpoint**: `GET /kb`
*   **功能**: 侧边栏初始化时调用，用于展示用户的知识库列表。
*   **请求参数**: 无
*   **返回参数 (200 OK)**:
    ```json
    [
      {
        "id": "kb-12345",
        "userId": "user-001",
        "title": "前端架构体系",
        "description": "记录前端工程化与架构设计的相关知识",
        "createdAt": "2026-04-11T08:00:00Z",
        "updatedAt": "2026-04-11T08:00:00Z"
      }
    ]
    ```

### 1.2 创建知识库
创建一个新的知识库。

*   **Endpoint**: `POST /kb`
*   **功能**: 用户点击“新建知识库”时调用。
*   **请求参数 (Body)**:
    ```json
    {
      "title": "新知识库",
      "description": "" // 可选
    }
    ```
*   **返回参数 (201 Created)**:
    ```json
    {
      "id": "kb-67890", // 后端生成的唯一ID
      "userId": "user-001", // 从 Token 解析
      "title": "新知识库",
      "description": "",
      "createdAt": "2026-04-11T08:10:00Z",
      "updatedAt": "2026-04-11T08:10:00Z"
    }
    ```

### 1.3 更新知识库
修改知识库的标题或描述。

*   **Endpoint**: `PUT /kb/:id`
*   **功能**: 重命名知识库时调用。
*   **请求参数 (Path)**: `id` (知识库ID)
*   **请求参数 (Body)**:
    ```json
    {
      "title": "修改后的标题"
    }
    ```
*   **返回参数 (200 OK)**: 返回更新后的知识库对象。

### 1.4 删除知识库
删除指定的知识库及其包含的所有文档节点。

*   **Endpoint**: `DELETE /kb/:id`
*   **功能**: 删除知识库时调用。
*   **请求参数 (Path)**: `id` (知识库ID)
*   **返回参数 (204 No Content)**: 无返回体。
*   **注意**: 后端必须执行级联删除，清理该 `kbId` 下的所有文档节点和图谱关系。

---

## 2. 文档节点管理 (Document Node Management)

### 2.1 获取知识库文档树 (不包含正文)
获取指定知识库下的所有文档结构。为了性能，此接口**不应返回文档的完整正文 (`content`)**，仅返回元数据用于构建侧边栏树状图。

*   **Endpoint**: `GET /kb/:kbId/nodes/tree`
*   **功能**: 切换知识库时调用，用于渲染侧边栏的文档树。
*   **请求参数 (Path)**: `kbId` (知识库ID)
*   **返回参数 (200 OK)**:
    ```json
    [
      {
        "id": "doc-1",
        "kbId": "kb-12345",
        "parentId": null,
        "title": "网络协议基础",
        "importance": 5,
        "difficulty": 4,
        "status": "learning",
        "tags": ["网络", "基础"],
        "children": [
          {
            "id": "doc-2",
            "kbId": "kb-12345",
            "parentId": "doc-1",
            "title": "TCP/IP 详解",
            "importance": 5,
            "difficulty": 5,
            "status": "new",
            "tags": ["网络", "TCP"],
            "children": []
          }
        ]
      }
    ]
    ```

### 2.2 获取单个文档完整内容
获取指定文档的完整信息，包含 Markdown 正文。

*   **Endpoint**: `GET /kb/nodes/:id`
*   **功能**: 用户在侧边栏点击某个文档时调用，用于在编辑器中展示完整内容。
*   **请求参数 (Path)**: `id` (文档节点ID)
*   **返回参数 (200 OK)**:
    ```json
    {
      "id": "doc-1",
      "kbId": "kb-12345",
      "parentId": null,
      "title": "网络协议基础",
      "content": "# 网络协议基础\n\n这里是完整的 Markdown 正文内容...",
      "importance": 5,
      "difficulty": 4,
      "status": "learning",
      "tags": ["网络", "基础"]
    }
    ```

### 2.3 创建文档节点
在指定知识库下创建新文档。

*   **Endpoint**: `POST /kb/:kbId/nodes`
*   **功能**: 点击“新建文档”时调用。
*   **请求参数 (Path)**: `kbId` (知识库ID)
*   **请求参数 (Body)**:
    ```json
    {
      "parentId": "doc-1", // 可选，如果为空则是根节点
      "title": "新文档",
      "content": "# 新文档", // 可选
      "importance": 3,
      "difficulty": 3,
      "status": "new",
      "tags": ["未分类"]
    }
    ```
*   **返回参数 (201 Created)**: 返回新创建的文档节点对象（包含生成的 `id`）。

### 2.4 更新文档节点 (编辑保存)
保存文档的修改，包括正文和元数据。

*   **Endpoint**: `PUT /kb/nodes/:id`
*   **功能**: 在编辑器中点击“保存”按钮时调用。
*   **请求参数 (Path)**: `id` (文档节点ID)
*   **请求参数 (Body)**:
    ```json
    {
      "title": "更新后的标题",
      "content": "更新后的正文内容...",
      "importance": 4,
      "difficulty": 3,
      "status": "mastered",
      "tags": ["前端", "React"]
    }
    ```
*   **返回参数 (200 OK)**: 返回更新后的文档节点对象。

### 2.5 删除文档节点
删除指定的文档节点。

*   **Endpoint**: `DELETE /kb/nodes/:id`
*   **功能**: 点击文档节点旁的删除按钮时调用。
*   **请求参数 (Path)**: `id` (文档节点ID)
*   **返回参数 (204 No Content)**: 无返回体。
*   **注意**: 后端需处理级联删除，即删除该节点及其所有子节点。

---

## 3. 知识图谱 (Knowledge Graph)

### 3.1 获取知识图谱数据
获取当前知识库的图谱节点和连线数据。

*   **Endpoint**: `GET /kb/:kbId/graph`
*   **功能**: 用户点击“知识图谱”视图时调用。
*   **架构师建议**: 虽然前端可以通过遍历文档树自行计算图谱关系（基于共同标签），但当文档数量达到数百上千时，前端计算会导致严重卡顿。因此，**强烈建议由后端预计算并直接返回图谱所需的 Nodes 和 Links 结构**。
*   **请求参数 (Path)**: `kbId` (知识库ID)
*   **返回参数 (200 OK)**:
    ```json
    {
      "nodes": [
        { "id": "doc-1", "name": "网络协议基础", "val": 5 }, // val 对应 importance，用于决定节点大小
        { "id": "doc-2", "name": "TCP/IP 详解", "val": 5 }
      ],
      "links": [
        {
          "source": "doc-1",
          "target": "doc-2",
          "label": "网络" // 关联原因（如共同的标签）
        }
      ]
    }
    ```

---

## 4. AI 辅助生成 (AI Generation)

### 4.1 AI 生成文档结构与内容
根据用户输入的知识点，调用大模型生成一系列相关的文档节点。

*   **Endpoint**: `POST /kb/:kbId/ai/generate`
*   **功能**: 用户在顶部输入框输入知识点并点击“AI 生成”时调用。
*   **请求参数 (Path)**: `kbId` (知识库ID)
*   **请求参数 (Body)**:
    ```json
    {
      "topic": "React Hooks 原理",
      "count": 3 // 期望生成的文档数量（可选）
    }
    ```
*   **返回参数 (200 OK)**:
    返回生成的文档节点数组。后端在调用大模型生成内容后，应**直接将这些节点持久化保存到数据库中**，然后将保存后的完整节点（带有 `id`）返回给前端。
    ```json
    [
      {
        "id": "doc-ai-1",
        "kbId": "kb-12345",
        "parentId": null,
        "title": "useState 深度解析",
        "content": "# useState 深度解析\n\n...",
        "importance": 5,
        "difficulty": 4,
        "status": "new",
        "tags": ["React", "Hooks"]
      },
      // ... 其他生成的文档
    ]
    ```
