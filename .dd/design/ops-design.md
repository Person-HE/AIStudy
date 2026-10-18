# 部署与运维设计（ops-design.md）

> **覆盖清单**：#37 监测/提醒参数（**D1/D3 定值**）；#50 后台 worker；#61 遗忘基线锁定；#7 P3 存储清除运维；#81 性能指标；#83 部署与 AI 切换；#85 备份导出；#87/#90 Push 运维；#89 AI 监控降级；#100 部署/日志/监控；#94（与 business-flows §9.1 合并闭环）。

## 1. 部署形态（N3）
- 单机单进程：`uvicorn app.main:app --host 127.0.0.1 --port 8787`，同进程托管 `frontend/dist` 静态资源与 `/api`。
- 启动方式：`run.bat`（开发：uvicorn --reload + vite dev 5173）/ `start.bat`（生产：构建后单端口）。
- 配置：`.env`（AI_BACKEND、AI_API_KEY、AI_BASE_URL、VAPID 密钥、数据目录）；业务参数不进 `.env`（见 §2 锁死表）。
- 升级：替换代码 → 跑 `migrations`（版本化 SQL，向前兼容）→ 重启；SQLite WAL 模式，崩溃可恢复。
- 数据目录：`data/`（`aistudy.db`、`files/` 原始上传、`backups/`），独立于代码，升级不丢。

## 2. 参数默认值与锁死（R8、D1、D3、#61、#37、#96）

**全部为服务端常量（config.py 冻结），无任何 API/设置项可改（改了返回 SETTING_KEY_LOCKED #5）；前端只读下发。**

| 参数 | 默认值（定值） | 依据 |
|---|---|---|
| 遗忘曲线基线序列 | 5m → 30m → 12h → 1d → 2d → 4d → 7d → 15d → 30d（封顶循环 30d） | PRD §5.4 原文，锁死 |
| AI 微调系数 ai_adjust | 输出域 [0.5, 2.0]，由 ai_core 决定 | PRD §5.4 |
| 监测弱失焦 idle_ms（D1） | **3 分钟**零操作 → L1 小提示 | PRD §3.2 护栏（N 值设计定） |
| 监测强失焦 strong_ms（D1） | **5 分钟**零操作，或**切走（switch_tab）立即** → L2 强介入 | 同上 |
| L1 提示冷却 hint_cooldown | 10 分钟 | 护栏：不刷屏 |
| L2 强介入冷却 strong_cooldown | 30 分钟，且同一日最多 4 次 | 护栏：防劝退（高频有劝退风险，PRD §3.2） |
| 提醒频率（D3） | 到期复习：即时 1 条；每日督学：仅当"当日学习分钟=0"时 10:00 与 20:00 各 1 条；每日站内+Push 合计 ≤4 条 | Q20 锁死 |
| 单批事件上限 | 200 条/批，前端 5s 或 20 条一发 | 系统安全 |
| 上传限制 | PDF ≤20MB，仅 PDF/笔记/链接 | error #14/#15 |

## 3. 后台 worker 与调度（#50）
- 进程内 worker 循环（并发 2，读 `job_task`，`status=pending & next_run_at<=now`）；无 Redis/Celery（单用户，禁止过度设计）。

| 任务类型 | 触发 | 周期/时机 | 失败策略 |
|---|---|---|---|
| parse_doc / expand_doc | 上传后自动 | 即时排队 | 3 次退避（1/5/15min）→ failed |
| gen_video / gen_animation / gen_text | 首次进 lesson 自动（gen_text：`learning_point.content` 为空时入队） | 即时排队 | 同上 → error #18/#19/#44 |
| decompose（拆解/refine） | POST /goals | 即时排队 | #10/#11 |
| review_dispatch | 定时 | 每 5 分钟扫到期 → lp→需复习 + 通知 | 失败告警站内 |
| notice_dispatch | 定时 | 每分钟：按 §2 频率发站内/Push | PUSH_DELIVERY_FAILED→降级站内 |
| backup | 定时 | 每日 03:00 快照，滚动保留 7 份 | 3 次→#43→站内提醒 |
| purge_soft_deleted | 定时 | 每日 04:00：软删超 30 天（D2）物理清理 | 失败重跑 |
| export_* | 用户触发 | GET /data/export 同步流式生成 | #41 |

## 4. AI 后端运维（#89、#83）
- 切换：`.env` 中 `AI_BACKEND=CLOUD|LOCAL`；`AI_BASE_URL` 指云端或自托管（OpenAI 兼容，如本地 ollama `127.0.0.1:11434`）；重启生效。
- 监控数据：`ai_call_log`（purpose、latency_ms、tokens、ok、error_code）→ 本地查询视图 `/api/v1/admin/ai-stats`（v1 仅本机；字段级契约见 interaction-spec §12）：近 7 日成功率、P95 延迟、tokens 合计。
- 降级链（与 error-handling §3 一致）：1 次重试 → 60s 熔断 → AI_UNAVAILABLE；熔断恢复自动半开探测。
- 密钥：`.env` 权限 0600；日志/前端零明文。

## 5. 性能指标（#81）

| 指标 | 目标（P95） | 观测手段 |
|---|---|---|
| SSE 首字延迟（答疑/诊断/检） | ≤2s（云端正常时） | ai_call_log 首 token 计时 |
| 普通 GET 接口 | ≤200ms | 结构化日志 duration |
| 行为批量上报 | ≤200ms（本地） | 日志 |
| 事件从发生到落库 | ≤10s | batch 周期 5s + 请求耗时 |
| 媒体任务可见进度 | 入队后 ≤5s 出现进度条 | lesson_media.progress 轮询 2s |
| 备份完成 | 每日 03:10 前 | backup 日志 |

## 6. 备份与数据安全（#85、#7）
- 自动备份：每日快照 `data/backups/aistudy-YYYYMMDD.db.gz`，滚动 7 份；备份内容=SQLite 主库（含学习档案；PDF 原件不入备份/导出——导出仅含解析文本 `knowledge_doc.content`，跨机迁移用整目录拷贝 `data/`，见 §9 运行手册）。
- 手动导出/一键清除：以 interaction-spec §11 契约为准；运维侧只保证任务与目录可用（权限 0600/0700）；clear-events 的清前快照复用本备份规则（写 `data/backups/`）。
- 保留策略：快照 7 份、日志 14 天、ai_call_log 180 天后聚合归档为每日汇总行。

## 7. 通知通道运维（#87、#90）
- VAPID 密钥：安装时自动生成存 `.env`，重启不变；前端 `sw.js` 版本化缓存，升级时旧订阅自动失效重订。
- 通道降级：未授权/拒绝 → 仅站内（AC-012-2，不报错）；Push 投递失败 → `PUSH_DELIVERY_FAILED` 重试 1 次 → 记 failed → 走站内。
- 端点失效清理：连续 2 次投递失败置 `disabled_at`，不再发送。

## 8. 日志与监控（#100）
- 结构化 JSON 日志（`logs/app-YYYYMMDD.log`，按天滚动，14 天）：time/level/code/trace_id/duration_ms/msg（**不含用户输入正文与密钥**）。
- 本地监控三件套（无外部 APM——单机禁止过度设计）：
  1. `ai-stats`（§4）：AI 成功率/延迟/成本；
  2. `job 队列`：pending/failed 计数超阈值（failed>0 即触发站内自警）；
  3. 错误码计数：按日聚合 error code top 榜（进 ai 同款本地查询）。
- 告警出口只有站内通知 + 日志（Web Push 不用于系统告警，避免打扰）。
- **health 控制台打印定值（B27⑥，2026-10-18 回改补，已重新签字）**：`start.bat` 生产启动后，后台任务每 **10 分钟**向控制台打印一行 health 摘要（数据源=契约 §12 `GET /admin/health` 同款聚合读），格式固定：
  `[health] uptime_s={int} db_ok={true|false} pending={int} running={int} failed_24h={int} warnings=[{逗号分隔，空则空串}]`
  例：`[health] uptime_s=3600 db_ok=true pending=2 running=0 failed_24h=0 warnings=[]`。打印失败只记日志不中断服务。

## 9. 运行手册（最小 SOP）
| 操作 | 步骤 |
|---|---|
| 首次运行 | `install`（生成 .env/VAPID、跑迁移、建默认 user）→ 浏览器开 `http://127.0.0.1:8787` |
| 启动/停止 | `start.bat` / 关闭窗口；数据落盘不受强杀影响（WAL） |
| 切换本地模型 | 改 `.env` AI_BACKEND=LOCAL → 重启 → 用 ai-stats 验证成功率 |
| 恢复数据 | 放回最近快照为 `aistudy.db` → 启动（自动向前迁移） |
| 迁移到新机 | 整目录拷贝 `data/` + 代码 → 启动（device_fp 校验同机备份语义，跨机照常可用） |
