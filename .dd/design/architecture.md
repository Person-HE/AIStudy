# 系统架构设计（architecture.md）

> **覆盖清单**（对应 PRD 条目 → 本文章节）：
> M8 交付顺序→§6；S1 多租户预留→§5；W1~W7 Won't 边界→§7；N1 多租户隔离→§5；N3 部署形态→§4；I1 AI 后端→§4.2；模块划分总责（映射 #99）→§3；P1 AI 全程参与（#1）→§3 模块表。

## 1. 项目类型
- 类型：**Web 全栈（AI 应用）**——单机本地优先部署的 Web 应用，AI 能力云端 API 主用 + 自托管可选。
- 技术栈依据：`adr/ADR-001-tech-stack.md`（Vue 3 + FastAPI + SQLite）。

## 2. 系统全貌图

```
┌────────────────────────── 浏览器（本地） ──────────────────────────┐
│  Vue 3 SPA                                                        │
│  ├─ 页面层：诊断 / 计划 / 知识 / 学习 / 检 / 记录 / 复习 / 成就      │
│  ├─ Pinia stores（会话、学习进度、养成状态）                         │
│  ├─ tracker（行为采集 → 只发元数据，无输入明文）                     │
│  ├─ watchdog（前端失焦检测：零操作计时 / visibilitychange）          │
│  ├─ GameUI（进度条/徽章/知识化微游戏）                              │
│  └─ Service Worker（Web Push 接收）                                │
└──────────────┬───────────────────────────────▲───────────────────┘
        HTTP/JSON（REST）                 SSE（AI 流式）
        POST /api/events                  GET /api/.../stream
┌──────────────▼───────────────────────────────┴───────────────────┐
│                FastAPI 单进程（单机部署）                          │
│  ┌─────────────── 路由层（接口契约，字段级 pydantic）─────────────┐ │
│  │ diagnosis / plans / knowledge / learning / checking /         │ │
│  │ records / review / monitoring / notifications / users         │ │
│  └──────────────┬────────────────────────────────────────────────┘ │
│  ┌──────────────▼─ 业务模块层（高内聚，互不直接读对方表）──────────┐ │
│  │ 同名业务模块 ×10，仅经 service 接口协作                        │ │
│  ├──────────────┬────────────────────────────────────────────────┤ │
│  │ ai_core（横切）│ jobs（横切：异步任务 + 定时调度）              │ │
│  └──────┬───────┴──────────────┬─────────────────────────────────┘ │
│  ┌──────▼──────────────────────▼─── 数据层 ──────────────────────┐ │
│  │ aiosqlite + 迁移（版本化 schema）+ 全表 user_id 过滤           │ │
│  └──────────────────────┬─────────────────────────────────────────┘ │
└─────────────────────────┼──────────────────────────────────────────┘
                          ▼
              SQLite 单文件（本地优先，随备份导出）
                          │
        ┌─────────────────┼──────────────────┐
        ▼                 ▼                  ▼
 云端 LLM API（主）   自托管本地模型（可选）  系统通知/备份目录
 （SSE/异步生成）    （OpenAI 兼容 HTTP）    （本地文件）
```

## 3. 模块划分

**高内聚**：一个模块只管一个业务域的全部事。**低耦合**：模块间只经 service 函数接口协作，禁止直接读写他模块的表（表归属见 domain-model.md §2，由 data 层按模块隔离）。

### 后端模块表
| 模块 | 一句话职责 | 对外暴露（service/路由） | 归属表 |
|---|---|---|---|
| users | 本地固定身份、设置、会话标识 | get_or_create_local_user | user, user_setting |
| diagnosis | 水平诊断（对话+测试题）产出评估 | start_diagnosis, submit_answer, get_result | diagnostic_result, AIConversation(诊断轮) |
| plans | 定：目标/路线/周计划/日清单/拆解 | create_goal, decompose_to_points, list_today | goal, learning_path, plan, checklist_item |
| knowledge | 多知识库、上传解析、AI 扩写 | create_kb, upload_doc, expand_by_ai | knowledge_base, knowledge_doc, knowledge_point |
| learning | 小点学习交付（视频/原文/动画）+ 答疑 | get_lesson, request_lesson_media, ask | learning_point（content 讲解原文）, lesson_media*, AIConversation(答疑) |
| checking | 检会话：选模式、作答、AI 判定 | start_check, submit_turn, override_mode | check_session |
| records | 日/周/月/年聚合 + 养成成就 | get_records, on_point_mastered | learning_record, achievement |
| review | 遗忘曲线调度 + 复习回流 | schedule_review, review_done | review_task |
| monitoring | 行为上报、失焦检测、强介入决策 | report_events, evaluate_focus | behavior_event, intervention_log* |
| notifications | 站内通知 + Web Push 投递 | create_notice, push_subscribe | notification, push_subscription* |
| **ai_core**（横切） | 统一 AI 接入：模型路由、SSE、prompt 模板、判定信号结构化输出、降级 | call_llm(stream/json), pick_check_mode, judge_mastery | ai_call_log* |
| **jobs**（横切） | 异步任务（视频/动画/解析/扩写/备份）+ 定时调度（复习到期、提醒、软删清理） | enqueue, worker_loop | job_task |

\* 带 `*` 为设计新增支撑表（最小必需，非加戏）：lesson_media（生成物状态）、intervention_log（介入记录，运营必需）、push_subscription（Push 订阅端点）、ai_call_log（AI 调用审计/成本，I1 运营必需）、job_task（F5 异步任务）。字段级定义见 domain-model.md。

### 前端模块表
| 模块 | 一句话职责 | 对外暴露 |
|---|---|---|
| pages/* | 8 大页面路由（诊断/计划/知识/学习/检/记录/复习/成就） | 路由表 |
| stores/ | Pinia：session、plan、knowledge、check、record、gamify | useXxxStore |
| services/api | REST 客户端（拦截器：错误码→提示） | api.* |
| services/sse | SSE 客户端（答疑/判定流） | sse.open() |
| services/tracker | 行为采集与批量上报（元数据白名单） | track(event) |
| services/watchdog | 失焦检测（零操作计时、页面切走） | start/stop |
| components/game | 进度条、徽章、角色养成、知识化微游戏 | 组件库 |
| sw/ | Service Worker：Push 接收 + 离线壳 | — |

## 4. 关键架构决策

### 4.1 部署形态（N3）
- 单机进程：`uvicorn` 起 FastAPI，同时托管 Vue 构建产物（`/` 静态 + `/api` 路由）。
- 数据本地优先：SQLite 单文件位于用户数据目录；云端仅 AI API 流量。
- 无微服务、无容器编排、无 Redis/消息队列（单用户规模，铁律：禁止过度设计）。

### 4.2 AI 接入层（I1，P1）
- `ai_core` 是唯一允许发起模型调用的模块；业务模块通过 `call_llm()` 使用，携带超时与一次重试。
- 8 项用途统一走 `ai_core`：诊断、定路线、知识扩写、学（视频/动画/原文）、答疑、检判定、复习微调、监测实时决策。
- 双后端可切：`AI_BACKEND=CLOUD|LOCAL`，本地走 OpenAI 兼容 HTTP（自托管可选项，PRD §7.3）。
- 所有判定类输出（检学会、监测介入决策）强制结构化 JSON（pydantic 校验），含"依据字段"，供 R2 可量化信号留痕。

### 4.3 异步与调度（F5、F10、N5）
- `jobs` 模块：SQLite 任务表 `job_task` + 进程内 worker 循环（并发 1~2），任务类型以 ops-design §3 任务表为准（11 种：`parse_doc / expand_doc / decompose / gen_video / gen_animation / gen_text / backup / review_dispatch / notice_dispatch / purge_soft_deleted / export_*`）。
- 前端查询任务状态呈现占位进度（§6.2 不阻塞）。

### 4.4 实时通道（N2）
- AI 文本：SSE（`text/event-stream`），首字优先。
- 行为上报：HTTP 批量（≥5s 或 ≥20 条一发）。
- 介入指令：watchdog 前端本地判定为主（低延迟），后端 `evaluate_focus` 提供规则复核与 AI 决策（P1：AI 基于实时状态输出）。

## 5. 多租户预留（S1、N1、R6）
- 17+ 支撑表全部带 `user_id`（NOT NULL，索引前缀）。
- v1：`users` 表仅 1 行固定本地用户，登录接口不存在；所有查询经 `data` 层强制注入 `user_id = LOCAL_USER_ID`。
- 扩展位：user 表预留 `tenant_id` 可空列与 `status` 列，未来加账号体系时不改表结构。

## 6. 分期交付说明（M8，分期不分范围）
实现顺序（范围均为 v1）：**① 定 → ② 知识 → ③ 学 → ④ 检 → ⑤ 记录 → ⑥ 复习 → ⑦ 监测**，其中横切件（ai_core、data、users、jobs 骨架）先行。任务拆解阶段（doc-dd-tasks）按此顺序排任务。

## 7. 不做清单（边界，W1~W7）
架构不含：支付/交易、PvP 排行榜、多语言（仅中文 i18n 键位留空不做）、第三方登录、社交/好友、内容商城、移动 App（仅浏览器 Web）。红线固化见 constitution.md。

## 8. 目录结构

```
AIStudy/
├─ .dd/                          # 文档驱动开发产物（不入代码包）
├─ backend/
│  ├─ app/
│  │  ├─ main.py                 # FastAPI 入口、静态托管、路由挂载
│  │  ├─ config.py               # 配置（AI_BACKEND、N 值、默认值锁定）
│  │  ├─ core/                   # data(aiosqlite/迁移/租户注入), deps, errors
│  │  ├─ modules/
│  │  │  ├─ users/            # router.py + service.py + schema.py
│  │  │  ├─ diagnosis/
│  │  │  ├─ plans/
│  │  │  ├─ knowledge/
│  │  │  ├─ learning/
│  │  │  ├─ checking/
│  │  │  ├─ records/
│  │  │  ├─ review/
│  │  │  ├─ monitoring/
│  │  │  └─ notifications/
│  │  ├─ ai_core/                # llm_client, prompts/, schemas(结构化判定)
│  │  └─ jobs/                   # queue.py, worker.py, tasks/
│  ├─ migrations/                # 版本化 SQL 迁移
│  └─ tests/
├─ frontend/
│  ├─ src/
│  │  ├─ pages/{Diagnose,Plan,Knowledge,Learn,Check,Records,Review,Achieve}/
│  │  ├─ stores/  services/{api,sse,tracker,watchdog}/
│  │  ├─ components/{game,charts,common}/
│  │  └─ sw/                     # Service Worker（Push）
│  └─ vite.config.ts
├─ data/                         # SQLite 文件 + 备份目录（本地优先，gitignore）
└─ README.md
```
