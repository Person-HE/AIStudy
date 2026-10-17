# ADR-001：技术栈选型

## 状态
已确认（2026-10-16，用户拍板）

## 背景
为「AI 全程伴学平台」选择技术栈。考虑因素：个人/团队熟悉度、开发效率、可维护性、未来扩展性。

项目硬约束（来自已签字 PRD）：
- Web 应用，v1 单用户单角色，无高并发（§1.3、§6.1）
- 本地优先存储 + 本地自动备份 + 手动导出 JSON（§5.7、§6.5）
- AI 主用云端大模型 API，可选自托管本地部署（§6.3、§7.1）
- AI 文本/答疑流式输出；视频/动画异步生成不阻塞（§6.2）
- 浏览器 Web Push（Service Worker）+ 站内通知（§7.2）
- 全量行为事件采集（不含输入明文）（§3.2 监测）
- 游戏化激励 UI（进度条/徽章/活泼配色）+ 知识区简洁（§3.3）

## 备选方案

### 方案 A：Next.js 15 (React + TypeScript) + SQLite + better-sqlite3
- 优点：单语言全栈，开发速度快；React 游戏化动效生态最强（framer-motion / Lottie / Rive）；SSE 流式与 Service Worker Web Push 方案成熟；SQLite 单文件天然吻合本地优先与备份导出；单用户零运维。
- 缺点：Next.js 版本迭代快、升级成本高；异步任务需自建轻量队列；用户对本栈未确认熟悉度。

### 方案 B：Vue 3 (Vite + TypeScript) + FastAPI (Python) + SQLite ✅ 已选
- 优点：
  1. **Python AI 生态最强**——云端 LLM SDK、未来自托管本地 LLM（llama-cpp / transformers / ollama HTTP）、本地视频/图像生成，Python 路径最顺（PRD §7.3 自托管为可选项，Python 栈让该选项零成本保留）；
  2. **FastAPI 原生 async + SSE**，直配 AI 流式答疑（§6.2）；pydantic 把接口字段级契约（设计阶段强制）直接变成代码约束；
  3. **SQLite 单文件** = 本地优先存储、一键备份、JSON 导出（§5.7、§6.5）天然吻合；多租户 user_id 字段预留无成本；
  4. 前后端分工清晰：Vue 独立 SPA 通过 HTTP/SSE 调 FastAPI，未来若拆移动 App 或加客户端无需动后端；
  5. FastAPI 自动 OpenAPI 文档 → interaction-spec 的接口契约可校验。
- 缺点：前后端两套语言（TS + Python）；Vue 游戏化动效生态弱于 React（用 GSAP/CSS 动画 + Lottie 补足，v1 够用）；需自行处理 CORS 与静态资源服务。

### 方案 C：React (Vite) + Spring Boot + PostgreSQL
- 优点：企业级生态成熟、长期多人维护性好、招人容易。
- 缺点：对「单用户本地优先 Web 应用」明显过重，违反铁律「禁止过度设计」；PostgreSQL 本地部署违背零运维与本地优先；前后端分离部署复杂度最高。

## 决策
选择**方案 B：Vue 3 (Vite + TypeScript) + FastAPI (Python) + SQLite**。

## 理由
1. 用户确认选择（熟悉度优先——选型三问第一问）。
2. AI 能力是本产品核心（七大模块全部 AI 参与），Python AI 生态让「云端 API 主用 + 本地自托管可选」两条路都最短。
3. SQLite 单文件满足本地优先/备份/导出全部要求，且不过度设计。
4. FastAPI async+SSE+pydantic 精准匹配流式答疑与字段级接口契约要求。

## 否掉的方案
- 方案 A：能力均衡但用户未选；自托管本地 LLM 场景 Python 更顺，且用户熟悉度未确认。
- 方案 C：过度设计，违反铁律；PostgreSQL 违背本地优先零运维。

## 关键组合约定（后续设计文档共同遵守）
- 前端：Vue 3 + Vite + TypeScript + Pinia（状态）+ Vue Router；游戏化动效 GSAP/CSS + Lottie；PWA（Service Worker → Web Push）。
- 后端：FastAPI + Python 3.12+ + pydantic v2 + SQLite（aiomysql 之外的 aiosqlite 异步访问）+ Uvicorn。
- AI 接入层：独立 `ai_core/` 模块封装云端 LLM API（SSE 流式）与可选本地推理后端，业务代码不直接依赖具体厂商。
- 异步任务（视频/动画生成、复习调度）：SQLite 支撑的轻量任务表 + 后台 worker，不引入 Redis/Celery。
- 部署：单机运行（FastAPI 托管 Vue 构建产物 + API），本地优先，无微服务。
