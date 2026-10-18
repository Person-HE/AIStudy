# 99 · 硬化验收（hardening）

> 出口：全部 AC 走查通过、红线终检 0 命中、错误码/性能/参数/发布就绪——实现阶段完工门禁。
> 本阶段任务只做核对与修补协调，不新增功能（发现缺口→回对应域任务补，不在此加戏）。

## T-901 AC 全量走查

### 业务背景
acceptance-criteria 16 对 Given-When-Then（正常+异常 32 条）逐条实机走查。

### 业务规则
1. 建 `docs/ac-walkthrough.md`：32 条逐行抄 AC 编号+场景，右列填：✅/❌ + 复现证据（命令/截图位）+ 关联任务 ID。
2. 走查序按交付顺序 M0→M10（先跑对应域的单测再实机）。
3. 每条必须**实机可复现**（含异常分支：断网、AI 挂、非法输入、冷却超限等）——单测绿不替代实机。
4. ❌ 条目：登记为缺陷（对应任务文件追加「回补」小节或新开补丁任务），修复后重走该条，全绿前不许进 T-902。
5. AC-001~016 全清单以 requirements/acceptance-criteria.md 已签字版为准（B1~B7 修复后版本），**不得改 AC 本身迁就实现**。

### 技术动作
1. 文件：`docs/ac-walkthrough.md`（产出）。

### 关联设计文档
- requirements/acceptance-criteria.md（签字版）；prd-design-mapping.md（AC↔设计映射）

### 边界
- 不改 AC；不写新功能。

### 验收
- [ ] 32/32 行有证据且全 ✅
- [ ] 每条标注复现步骤可被第三人重跑

## T-902 红线终检（constitution）

### 业务背景
18 条不许做+12 条必须做整体终审。

### 业务规则
1. 跑全量 `scripts/check_constitution.py`（各域段合计）→ 0 命中。
2. 人工清单（脚本测不到的）逐条勾：
   - R 系红线：R1 小点 3-10min、R2 判定有依据、R3 事件白名单、R4 本地存储、R5 密钥前端零暴露、R6 事务完整性、R7 AI 可断路、R8 参数冻结、R9 单实例、R10 单端口、R11 单人重开、R12 无推荐流、R13 本地推断、R14 无单点依赖、R15 无同义字段、R16 无多路提示；
   - 禁过度设计：Redis/Celery/微服务/消息队列外部件 0 引入（依赖清单核对 requirements.txt/package.json）；
   - 禁 `ERROR_001` 命名：错误码枚举名与表序号名一致性脚本复跑。
3. 发现违例 → 回补该域任务重验（不许在 hardening 里就地大改掩盖）。

### 技术动作
1. 文件：`docs/constitution-checklist.md`（产出，含脚本输出粘贴+人工勾项）。

### 关联设计文档
- design/constitution.md（签字版全量）

### 边界
- 只检不改（改动回域）。

### 验收
- [ ] 脚本 0 命中；人工清单 30 项（18+12）全勾
- [ ] 依赖清单无禁用件

## T-903 错误码覆盖核对

### 业务背景
**1~50 共 50 码**（D1 扩至 50，B27⑤ 基线）全部真实可达、命名与表一致、无死码无超编。

### 业务规则
1. 脚本 `scripts/check_error_codes.py`：
   a. 枚举 **1~50** 连续、名称=error-handling §2 名称；
   b. 每码 grep 有**至少一处抛出点**（throw/raise）或 SSE error 下发点——无 → 死码报告；
   c. 代码无表外新码（扫描自定义 code 字符串比对表）。
2. 死码处理：确认设计要求存在但漏接线 → 回对应域任务补接线；设计已删 → 走 doc-dd-fix 修订表（不许留僵尸）。
3. 产出：`docs/error-code-coverage.md` **50 行**矩阵（码→抛出点文件:行→HTTP/SSE→已走查 AC）。

### 技术动作
1. 文件：`scripts/check_error_codes.py`、产出文档。

### 关联设计文档
- design/error-handling.md §2（1~50 签字版+D1 回改）；constitution 一.12

### 边界
- —。

### 验收
- [ ] 脚本：连续/一致/0 死码/0 表外码
- [ ] 覆盖矩阵 50 行全填

## T-904 性能达标实测

### 业务背景
ops §5 指标实测，达标才发布。

### 业务规则
1. 实测项（本机，写 `docs/perf-report.md`）：
   a. AI 首字延迟：P50/P95 各 purpose≥2 次采样（云端网络波动如实记录，LOCAL 同测）；
   b. 本地接口 P95：<150ms（health/records/points 列表 10 连发取 P95）；
   c. 事件上报 batch：200 条写入 <300ms；
   d. 采集上报延迟：pagehide→服务端落库 <5s；
   e. 首页可交互（vite build+8787 静态）：<2s（冷缓存）。
2. 不达标 → 定位（慢查询/阻塞 loop）→ 回域修 → 复测，报告留前后对比。
3. AI 类指标仅记录+对照 error §4 超时矩阵（首字 5s/总 30s 内=达标线），超标即算 AI_UNAVAILABLE 路径可达性验证的一部分。

### 技术动作
1. 文件：`scripts/perf_probe.py`（10 连发计时脚本）、`docs/perf-report.md`。

### 关联设计文档
- ops §5；error §4

### 边界
- —。

### 验收
- [ ] b/c/d/e 四项达标线内（数值入报告）
- [ ] a 项数值记录且超时矩阵行为已验（T-007 单测已有，此处复核）

## T-905 参数锁死核查

### 业务背景
R8/D1/D3：业务参数无任何运行时调节通路。

### 业务规则
1. 核查矩阵（`docs/param-freeze-check.md`）：constants 每个业务键 ×（env 无读取点/settings 无 key/无 PUT 端点/前端无设置 UI）四列全 ✅。
2. 扫描：`grep -r "os.environ\|import.meta.env"` 出现业务键名 → 违例（仅 AI_BACKEND/AI_API_KEY/AI_BASE_URL/DATA_DIR/PORT/VAPID* 允许）。
3. `/monitoring/status` 端点只读断言复跑（T-083——契约 §9，非 focus/config）。
4. 违例 → 回 T-002 修。

### 技术动作
1. 文件：`scripts/check_param_freeze.py`、产出文档。

### 关联设计文档
- ops §2；constitution 一.9

### 边界
- —。

### 验收
- [ ] 矩阵全 ✅；扫描 0 违例（允许清单外无命中）

## T-906 发布与恢复演练

### 业务背景
按 ops §9 运行手册实机演练三步走+备份恢复。

### 业务规则
1. 演练序（全空机器模拟：删 data/ 目录）：
   a. `start.bat` 一键：迁移→建号→前端构建→8787 可访问（README 步骤逐步勾）；
   b. 造数据 → `python scripts/backup_now.py`（T-104 CLI 封装）→ 删 db → 恢复脚本还原 → 数据一致（行数比对）；
   c. AI 切 LOCAL：改 .env → 重启 → 冒烟（AI 任务走本地 base_url，mock 或真机如实记录）。
2. 产出 `docs/release-runbook.md`：最终命令清单+恢复步骤+故障FAQ（AI 挂→看 health；job 挂→看 failed 队列；等——引用 ops §9 已有手册，只补差异）。
3. git 打 tag `v1.0.0-rc1`（此为文档驱动全部完成候选点）；版本号写 frontend about 位（如有）与 README。

### 技术动作
1. 文件：`scripts/backup_now.py`、`docs/release-runbook.md`、tag。

### 关联设计文档
- ops §9；§6

### 边界
- 不做容器化（V1 禁）。

### 验收
- [ ] 三步演练全过且记录耗时
- [ ] 恢复后行数一致、应用可登录继续学
- [ ] README 三步=实机无偏差

---

## 硬化出口声明
- T-901 32/32 ✅ + T-902 0 命中 + T-903 0 死码 + T-904 达标 + T-905 全冻结 + T-906 演练过 → 实现阶段完成，可交付试用。
- 任一不过 → 缺口回对应域文件（不新增域），修后重跑本项。
