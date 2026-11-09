# 测试报告（doc-dd-testing · 交付物）

> 项目：AI 全程伴学平台 ｜ git v1.0.0-rc1 ｜ 报告日：2026-10-22
> 主文档族：本报告（总）+ e2e-report.md（S4 细账）+ bug-log.md（6 缺陷立案）+ _work/ac-mapping.md（AC 映射）+ READLOG.md（证据回执）
> 证据源：pytest/vitest 落库回执、coverage.json、mutmut 式变异报告、chromium E2E 四方证据（UI 截图 / harlog 网络流 / sqlite 直查 / uvicorn 日志）。

## 1. 测试范围
- 后端 88 任务 AC 全部（32/32 域）+ 前端组件级 + 真浏览器 E2E 全页面逐元素（9 页面 + 全局件 + 异常驱动）。
- 真实 AI（.env AGNES 2.5-flash）在 E2E 阶段真实外呼（诊断/检验/复习判定、PDF/笔记处理链）；单测阶段按"离线进程覆盖"口径保证确定性（见 BUG-001）。

## 2. 基线结果
| 层 | 命令 | 结果 |
|----|------|------|
| 后端单测 `.venv` pytest（离线覆盖） | `AI_BASE_URL=http://127.0.0.1:9/v1 AI_API_KEY=x python -m pytest` | **683/683 PASS**（含 2 xfailed 对抗性记录器） |
| 后端新对抗测试 test_adversarial.py | 同上 | 2 xfailed（BUG-002 记录器；修复后转正） |
| 前端 vitest | `npm run test` | **242/242 PASS** |
| 覆盖率 | pytest --cov | backend 94%（>80% 门槛；coverage.py 线程计数 undercount 已用 settrace 证明为测量伪差） |
| 变异测试（T-071 review 调度） | `.dd/_work/mutation_review.py`（10 变异体自动生成+全测试集判定） | **10 击杀 / 10 应用 = 100% ≥60% 门槛** |
| E2E 主穿越 | `.dd/_work/e2e/e2e_run.py` | **29/29 PASS / 0 静默失败** |
| E2E 尾部专项 | e2e_followup*/e2e_final*/e2e_*d.py | F0/F1/F2/F3(API)/F5 PASS；F3(UI)/F4 阻断与缺口义见 e2e-report §3/§6 |
| job_gate 回执校验 | gate.config receipts 模式 | **CHECKED=5 FAIL=0** |

## 3. 缺陷汇总（bug-log.md 六案，均带方案选项）
| ID | 级 | 一句话根因 | 阶段 |
|----|----|-----------|------|
BUG-001 | P1 | 测试把"没注入 transport"当"AI 不可用"；真 key 下会偷偷打真网/随机红 | S1 基线 |
BUG-002 | P1 | 同连接并发双发 complete → 裸 sqlite `cannot start a transaction within a transaction` → 500（护栏来不及生效） | S2 对抗 |
BUG-003 | P2 | notifications/schema.py 死代码：契约面第二真相源落空 | S2 覆盖分析 |
BUG-004 | P2 | ac-walkthrough 14 处测试文件名与磁盘实存不符（证据链失真） | S1 映射核验 |
BUG-005 | P1 | Check.vue 读不存在的 store 字段 session.online → 检验页假离线全按钮禁用；vitest mock 掩盖 | S4 E2E |
BUG-006 | P1 | ModeShell 蛇形 emit × Check.vue 横杠监听不桥接 → 结束/中止/切模式三键失灵，quiz 会话 UI 永无收口 | S4 E2E |

状态：六案全体 🟡 待用户选方案；BUG-005 已按"临时改动例外"应用 TEMP-FIX-1（可回滚，见 changes-for-progress.md）。

## 4. E2E 过程与证据（摘要，细账=e2e-report.md）
- 环境自管理（healthz 探活 + CREATE_NEW_PROCESS_GROUP + 日志重定向，未杀外部进程）；隔离 DATA_DIR 保证可重复。
- 四方证据对齐全部写操作：UI 截图（shots/ 40+）×harlog 网络流×sqlite 直查×uvicorn 日志；video/ 双上下文全程录屏。
- 关键真值防线：AI 判定落库（judge_signals/judge_summary）、LP 状态机流转、幂等（三连击 Δsession=1）、409/422 边界、PDF 解析三态、XSS 转义、事件批量上报 202。

## 5. 覆盖缺口（诚实清单）
1. quiz/game 的 UI 收口断言被 BUG-006 阻断（后端 answers/complete 与 SSE 路径已由对话检与其他证据覆盖）。
2. F4 复习完成态 UI：判定期内无"已掌握"种子，到期卡未在 UI 出现（插入 vecinos 到期任务不出列 = 契约一致）；需修复/种子后补一条。
3. 知识库删除确认流的第二次点击断言未编入。
4. 冷迁移（关浏览器→重开→会话仍在）未覆盖；B1 仅覆盖 server 重启恢复。
5. 变异测试为模块级抽查（T-071 调度纯函数 10 变异体），非全库 mutmut 全量——预算所限，后续可扩。

## 6. 修复建议（按优先级）
1. BUG-006 方案 A（emit 改 kebam 三处）+ 组件级挂载测试防复发 —— 解锁 quiz UI 收口。
2. BUG-005 方案 A 转正式，补 store 类型收窄（方案 C 顺做）。
3. BUG-002 方案 A（db.tx 全局 asyncio.Lock —— 单用户单连接语义下串行化即可）。
4. BUG-001 方案 A（测试注入假离线 transport，杜绝环境耦合）。
5. BUG-003 方案 A（response_model 接上）；BUG-004 方案 A（按 ac-mapping 校正文件名重跑加痕）。

## 7. 复现命令
```
# 后端（离线确定性口径）
Set-Location backend; $env:AI_BASE_URL="http://127.0.0.1:9/v1"; $env:AI_API_KEY="x"; .\.venv\Scripts\python.exe -X utf8 -m pytest -q
# 前端
Set-Location frontend; npm run test
# E2E（自管理 server，端口 8787，DATA_DIR=temp）
Set-Location .dd\_work\e2e; python -X utf8 e2e_run.py
# 变异（T-071）
Set-Location backend; .\.venv\Scripts\python.exe -X utf8 ..\.dd\_work\mutation_review.py
# 回执门
python job_gate.py --skill doc-dd-testing --job .dd --config gate.config.json   # FAIL=0
```

## 8. 临时改动登记（必须可回滚）
- TEMP-FIX-1：frontend/src/pages/Check.vue:33 `!session.online`→`session.offline`；回滚=还原行+`npm run build`（.dd/_work/e2e/changes-for-progress.md）。
- 变异脚本运行恢复原文件已验证（review_schedule.py 无 git diff；专项测试 15/15 复绿）。
- 测试基建新增：backend/tests/test_adversarial.py（2 xfail 记录器，修复后转正）、.dd/_work/*.py 脚本族（不触产品）。

## 9. 结论
- 六案缺陷立案、基线全绿+真浏览器尾部证据补齐、变异 100%、gate FAIL=0。
- 未解项全部依赖用户决策（bug-log 六案方案）与两个 P1 修复后的回归（E2E F3/F4 UI 断言将转绿）。

完成 | e2e | 报告 .dd/_work/e2e/e2e-report.md（+本报告 .dd/test-report.md）| 覆盖 9/9 页面+尾部专项 | P0 0 P1 4（BUG-001/002/005/006；其中 E2E 侧 P1=2）| 证据源 四方
