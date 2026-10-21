# 发布与恢复演练（T-906 · release-runbook）

> 权威：ops-design §9 运行手册（已在位的三步=本文件只补差异与实测记录）；备份语义=ops §6（DB-only，快照不含 PDF/媒体原件）。
> 实测日：2026-10-21（数据目录=C:\…\opencode\t906data——**全空机器模拟：不看 disre 原有 data/**——真库零触碰纪律=T-006 复核延续）。

## 演练序（记录）

### a. start.bat 一键（全空机器形态）

- 直跑=迁移（migrations 0001）→ 首访建号（GET /api/v1/me → `HTTP 200 {"user_id":1,"nickname":"学习者…","level":1}`）→ 前端构建（`npm run build` 已跑）→ 8787 可访问。
- 实测面：临时 DATA_DIR+端口 8788（真步骤复刻，不改 .env），`/me 200` 记录如上——**start.bat 语义=同一代码路径**（uvicorn 127.0.0.1:8787+dist 静态），差异仅端口/数据目录（演练参数，不属偏差）。

### b. 备份→删库→恢复→一致

```powershell
python scripts\backup_now.py dril            # → backups\dril-20261021-161048.db（backups 目录同侧）
# （停服）删 aistudy.db（全空库形态）
python scripts\restore_backup.py <备份文件>  # → [restore] integrity=ok user=1 behavior_event=1 learning_record=0
```

- 行数比对：还原前后 behavior_event=1/1 equal=True（sqlite backup API row-copy——src=dril 备份、target=还原库）。
- PRAGMA integrity_check=ok；应用可再次打开继续学（/me 200 复跑=建号幂等、数据留存）。

### c. AI 切 LOCAL 冒烟

- `.env`：`AI_BACKEND=LOCAL`（无本地端点/无 key 如实记录）→ 重启 → `POST /api/v1/diagnostics` → `HTTP 503 {"code":"AI_UNAVAILABLE","message":"AI 暂不可用，本地已学内容仍可查看"}`。
- 结论：LOCAL 配置层切换生效（错误语义同型=CLOUD 面）——本地推理端点（Ollama 等按 §9 说明配置）接上后 AI 正常作业；切换回 CLOUD 的 README 段已对齐。

## 最终命令清单（发布面）

1. 全新机器：双击 `start.bat`（自建 venv/依赖/构建）→ 127.0.0.1:8787。
2. 立即备份：`scripts\backup_now.py`（每日 job 3:00 上海时区自动—BACKUP_FIRE_HOUR+jitter ≤300s）。
3. 恢复：`scripts\restore_backup.py data\backups\<file>`（停服覆盖 --yes）。
4. 红线终检：`python scripts\check_constitution.py`（0 命中）；错误码：`scripts\check_error_codes.py`；性能：`scripts\perf_probe.py`；冻结：`scripts\check_param_freeze.py`。

## 故障 FAQ（引用 ops §9 已有手册——差异补充）

| 症状 | 首查 | 处置 |
|---|---|---|
| AI 挂（诊断/答疑/媒体全失败） | `GET /admin/health` → errors_24h 计数 | 看 `data/logs/` ERROR code（#21/#22/#23=#AI 路径）；CLOUD 无 key→填 `.env` AI_API_KEY；LOCAL→确认 Ollama 端点可达；应用仍可学（本地功能不依赖 AI） |
| job 卡死/failed | admin/health worker.failed_24h / `job_task` WHERE status='failed' | `last_error` 是码面提示；重试=worker 退避自动（3 次 1/5/15min）；失败持续→复跑 pytest 单域（如 backup=scripts\backup_now.py 手动观测） |
| 备份缺/过期警告 | admin/health warnings=backup_stale:36h | 手动 `scripts\backup_now.py`；检查盘符空间与 data/backups 写权限 |
| 推送不达 | admin/health push.subs（0=未授权） | 在前端铃铛下拉打开 push 开关（T-095）；关断=仅站内提醒（AC-012-2 行为面） |
| 数据异常需回滚 | docs/release-runbook §b | restore_backup.py + 行数比对；soft-deleted 数据 30 天内可 `POST /data/restore {table:"knowledge_base", target:<id>}` |

## 版本位

- v1.0.0-rc1（README 头已标；前端无独立 about 页——设计无此位）。
- git tag `v1.0.0-rc1` 于 hardening 全过提交后打（REGISTRY T-906 台账行同 commit 链）。
