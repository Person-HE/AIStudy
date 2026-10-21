# AI 全程伴学平台

单机本地应用（FastAPI + Vue3 + SQLite），数据全在本机目录内，无账号体系——首次打开自动建本地身份。

**版本 v1.0.0-rc1**（hardening 完成：AC 32/32 走查=docs/ac-walkthrough.md、红线 0 命中=docs/constitution-checklist.md、错误码 50/50=docs/error-code-coverage.md、性能达标=docs/perf-report.md、参数冻结=docs/param-freeze-check.md、发布演练=docs/release-runbook.md）。

## 三步跑起来

1. 双击 `start.bat`（首次自动建 Python venv、装依赖、`npm install` 并构建前端）。
2. 浏览器打开 <http://127.0.0.1:8787>。
3. 直接用。开发模式改双击 `run.bat`（后端 8787 热重载 + 前端 5173 代理）。

服务只监听 `127.0.0.1`，不对局域网开放。停止=关闭窗口；SQLite 走 WAL，数据不受强杀影响。

## 数据在哪

- `data/aistudy.db` —— 全部业务数据（23 张表，user_id 租户维度内建）。
- `data/` —— 上传资料、生成媒体、日志（`data/logs/`，保留 14 天）、备份快照（`data/backups/`：每日 `aistudy-YYYYMMDD.db` 滚动 7 份 + 清前快照 `preclear-*.db` 单独 7 份）。
- **备份=纯数据库快照（DB-only）**：不含 `data/files/` 的 PDF/媒体原件（文件按 uuid 存储可重传）；跨机迁移用「整目录拷贝 `data/`」（原文档+库一起带走），详见 ops-design §9 运行手册。
- 迁移/换机：整目录拷贝 `data/` + 代码即可；备份恢复检查以 `device_fp` 为凭。
- 密钥全在 `.env`（首次运行自动生成，含 `COOKIE_SECRET` 与 VAPID 密钥对；VAPID 重启不换，换了订阅会全失效）。

## 切换本地模型

1. 编辑 `.env`：`AI_BACKEND=LOCAL`，`AI_BASE_URL` 指向本机 OpenAI 兼容端点（如 Ollama 的 `http://127.0.0.1:11434/v1`），`AI_MODEL` 填模型名（如 `qwen2.5:7b`）；`AI_API_KEY` 留空即可。
2. 重启（关窗口再 `start.bat`）。
3. 用应用内 AI 统计页验证成功率（ops §9：ai-stats）。

改回云端：`AI_BACKEND=CLOUD` + 填 `AI_API_KEY`，重启。

## 自检

```bat
backend\.venv\Scripts\python.exe -m pytest backend\tests        :: 后端全量+冒烟
cd frontend && npm run test                                      :: 前端 vitest
python scripts\check_constitution.py                             :: 红线扫描（绑定/密钥/日志泄密）
```

更多约束见 `.dd/design/constitution.md`（红线）与 `.dd/REGISTRY.md`（任务台账）。

## 备份与恢复（CLI）

```bat
backend\.venv\Scripts\python.exe scripts\backup_now.py          :: 立即备份（tag=daily）
backend\.venv\Scripts\python.exe scripts\backup_now.py dril     :: 演练期 tag 备份（dril-*.db 单独池）
backend\.venv\Scripts\python.exe scripts\restore_backup.py data\backups\aistudy-YYYYMMDD.db
```

恢复语义=把备份整库 row-copy 回 `data/aistudy.db`（SQLite backup API + PRAGMA integrity_check），恢复前全空机器形态（或 --yes 覆盖、必须停服）。演练记录见 docs/release-runbook.md。
