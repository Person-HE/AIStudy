# 文档驱动开发 · 全局索引（REGISTRY）

> 所有阶段的单一入口。每份文档的状态、摘要、变更都登记在这里。

## 元信息
- 项目名称：AI 全程伴学平台（暂定，待确认）
- 创建时间：2026-10-15 16:55 (GMT+8)
- 最后更新：2026-10-18
- 当前阶段：实现阶段（按 plan.md ①~⑨ 顺序执行 88 任务；M0 scaffold 进行中）
- 项目档位：深（Q1=C 多租户预留但 v1 单用户单角色）

## 阶段进度

### 需求阶段（requirements）✅ 已签字（2026-10-16 11:16，commit a310676）
| 文档 | 路径 | 状态 | 章节摘要 | 最后更新 |
|---|---|---|---|---|
| 问答记录 | `.dd/requirements/interview-log.md` | ✅ 已签字 | 22 题全答，Open Questions 清零，含映射表 | 2026-10-16 |
| PRD | `.dd/requirements/PRD.md` | ✅ 已签字 | 9 章 + 签字栏已填，§3.1 含交付顺序 | 2026-10-16 |
| 用户故事 | `.dd/requirements/user-stories.md` | ✅ 已签字 | 16 条 INVEST 故事（US-001~016） | 2026-10-16 |
| 验收标准 | `.dd/requirements/acceptance-criteria.md` | ✅ 已签字 | 16 对 Given-When-Then（正常+异常），B1~B5 修复 | 2026-10-16 |
| 术语表 | `.dd/requirements/domain-glossary.md` | ✅ 已签字 | 术语对照 + 17 核心实体 | 2026-10-16 |
| 低保真原型 | `.dd/prototype/index.html` | ✅ 已签字 | 10 页可点击线框 + 监测强介入弹窗演示 | 2026-10-15 |
| 校验报告 | `.dd/requirements/validation-report.md` | 🟢 通过 | 首轮阻断 7 项（B1~B7）已修复，复检 L1+L2 全过 | 2026-10-16 |

### 设计阶段（design）✅ 已签字（2026-10-17 12:15，签字栏见 prd-design-mapping.md §四）
| 文档 | 路径 | 状态 | 章节摘要 | 最后更新 |
|---|---|---|---|---|
| ADR-001 技术选型 | `.dd/design/adr/ADR-001-tech-stack.md` | ✅ 已签字 | 方案 B：Vue3+FastAPI+SQLite；含备选对比与否掉理由 | 2026-10-16 |
| 映射表+签字栏 | `.dd/design/prd-design-mapping.md` | ✅ 已签字 | PRD 条目 → 101 行映射全 ✅，§四签字栏 | 2026-10-17 |
| 架构设计 | `.dd/design/architecture.md` | ✅ 已签字 | 全貌图/模块表/目录/分期/多租户预留/不做清单 | 2026-10-16 |
| 领域模型 | `.dd/design/domain-model.md` | ✅ 已签字 | 17 实体+6 支撑表，字段级，状态机迁移矩阵 | 2026-10-16 |
| 交互契约 | `.dd/design/interaction-spec.md` | ✅ 已签字（含 D1~D7 回改重签） | **54 端点**字段级（含 3 SSE）；D3 GET /goals、D4 focus.intervention_id、D6 GET /admin/health、D7 §6 模式切换例外条款（2026-10-18 回改，已重新签字） | 2026-10-18 |
| 业务流程 | `.dd/design/business-flows.md` | ✅ 已签字（含 D1~D7 回改重签） | 主循环/状态机/8 大流程/AI 决策点①~⑧；D2 §7.1 level_thresholds 表补值（2026-10-18，已重新签字） | 2026-10-18 |
| 错误处理 | `.dd/design/error-handling.md` | ✅ 已签字（含 D1~D7 回改重签） | **错误码 1~50 连续**（D1 扩 45~50 + D7 #20/#22 语义），AI 兜底，AC 异常落位表（2026-10-18 回改，已重新签字） | 2026-10-18 |
| 安全设计 | `.dd/design/security-design.md` | ✅ 已签字 | 回环部署/本地身份 D4/采集边界/软删 30 天 D2 | 2026-10-16 |
| 运维设计 | `.dd/design/ops-design.md` | ✅ 已签字（含 D1~D7 回改重签） | 默认值锁死 D1/D3、worker、备份、监控三件套；D6 §8 health 控制台打印定值（2026-10-18，已重新签字） | 2026-10-18 |
| 前端设计 | `.dd/design/frontend-design.md` | ✅ 已签字（含 D1~D7 回改重签） | 10 路由页面规格/组件库/游戏化视觉/埋点规格；D5 §7 last_lp_id 持久化（2026-10-18，已重新签字） | 2026-10-18 |
| 代码红线 | `.dd/design/constitution.md` | ✅ 已签字 | 18 条不许做 + 12 条必须做 | 2026-10-16 |
| 设计校验报告 | `.dd/design/validation-report.md` | 🟢 通过（第八轮） | 第八轮复检：第七轮唯一阻断 B6（frontend:20 管道符转义）经 doc-dd-repair 定点修复后闭合——现为反引号+`\|` 转义、4 列与表头一致、语义零变更；L1 全绿（12/12 文件、错误码 1~44、映射 1~101、52 端点、模糊词 0 实质命中、表格行内未转义管道 0）；L2 全量无新增（第六/七轮 7 项阻断 B1~B7 全部闭合） | 2026-10-17 |

### 任务阶段（tasks）
| 文档 | 路径 | 状态 | 章节摘要 | 最后更新 |
|---|---|---|---|---|
| 任务计划 | `.dd/tasks/plan.md` | ✅ 第 3 轮复检通过 | 88 任务/13 文件；GET /jobs 映射已指 T-008；粒度 100~300 行；D1~D7 已重签 | 2026-10-18 |
| 任务拆解 01~11 | `.dd/tasks/01-scaffold.md` … `11-home-domain.md` | ✅ 第 3 轮复检通过 | B1~B8 全部闭合：T-008 路由、T-073/T-026 幂等、T-095 删加戏页、T-004 9 边、T-041/046/T-007/T-051 D7 回填 | 2026-10-18 |
| 硬化验收 | `.dd/tasks/99-hardening.md` | ✅ 第 3 轮复检通过 | T-903 基线 50 码；#42/#20/#22 抛出点已补 | 2026-10-18 |
| 任务校验报告 | `.dd/tasks/validation-report.md` | 🟢 通过（第 3 轮） | 第 3 轮全量 L1+L2 复检 0 阻断项，B1~B8 全闭合；进入实现前须 D1~D7 重新签字 | 2026-10-18 |
| 第 2 轮报告（历史） | `.dd/tasks/validation-report-r2.md` | 📄 历史归档 | 第 2 轮 🔴 阻断 8 项 B1~B8（历史报告不改，仅改名保留） | 2026-10-18 |
| 第 1 轮报告（历史） | `.dd/tasks/validation-report-r1.md` | 📄 历史归档 | 第 1 轮 🔴 阻断 27 项 B1~B27（历史报告不改，仅改名保留） | 2026-10-17 |

### 实现阶段（implement）🔨 进行中
| 里程碑 | 域 | 任务 | 状态 | 验收证据 |
|---|---|---|---|---|
| M0 | scaffold | T-001 工程骨架+运行脚本 | ✅ | pytest 6/6（backend/tests/test_t001_scaffold.py)；实起 8787：root:200 spa:200 api404:404；netstat 仅 127.0.0.1:8787；data/ 三子目录生成；L1 扫描 0 命中。遗留复验：/api 404 统一错误格式随 T-006 全局 handler 落地后复验 |
| M0 | scaffold | T-002 配置层 | ✅ | pytest 18/18（test_t002_config.py 12 用例：ops §2 逐值+flows §7.1 逐值+.env 重建+业务常量无覆盖入口）；实删 .env→自动重建含 COOKIE_SECRET(64hex)。形态偏差登记：任务写 config.py+config/constants.py 同名冲突→落地为包 app/config/（import 名唯一） |
| M0 | scaffold | T-003 全量迁移 | ✅ | pytest 32/32（test_t003_migration.py 13 用例：23 表清单断言、CHECK 逐条触发〔est 3..10/六态中文/8 类事件/result/purpose/backend/plan 周一〕、部分唯一〔kb 软删复建/record/achievement/user_setting/plan 同周〕、§5 六索引、WAL、FK 生效、二次幂等）；实启动 data/aistudy.db=26 表（23+关联+迁移表+sqlite_sequence）。裁定登记：lp 六态枚举按设计逐字中文（任务件 update_lp_status(lp,'已掌握') 佐证），未发明英文 token；"23 表"口径=17 实体+6 支撑，checklist_item_lp 为 §2 内联关联表另建 |
| M0 | scaffold | T-004 data 层 | ⏳ | 依赖 #29 已就绪（T-006 已合入），下一步执行 |
| M0 | scaffold | T-005 本地身份 | ⏳ | — |
| M0 | scaffold | T-006 错误框架+50 码 | ✅ | pytest 43/43（test_t006_errors.py 11 用例：脚本解析设计 §2 表 50 行逐行对码名/HTTP/文案前缀、前端 errors.ts 镜像 50 码比对、{code,message,details} 格式、422/404/500 路径、5xx 无 traceback、SSE error 帧复用码表、私加码 KeyError 防线）；实机 curl /api 404 → RESOURCE_NOT_FOUND 统一 JSON（**T-001 遗留复验闭合**）。执行序偏差登记：T-006 先于 T-004 合入（#29 INVALID_STATE_TRANSITION 为 T-004 依赖） |
| M0 | scaffold | T-007~T-014 | ⏳ | — |
| M1~M11 | 业务域+硬化 | T-021~T-906 | ⏳ | — |

## 变更日志
| 时间 | 文档 | 改了什么 | 为什么改 |
|---|---|---|---|
| 2026-10-15 16:55 | REGISTRY.md | 初始化全局索引 | 启动文档驱动开发流程 |
| 2026-10-15 16:55 | interview-log.md | 创建问答记录模板 | 需求阶段初始化 |
| 2026-10-16 | validation-report.md | 完成需求阶段 L1+L2 校验，结论 🔴 阻断（7 项） | 用户要求先校验签字需求再进入设计阶段 |
| 2026-10-16 | REGISTRY.md | 设计阶段清单增至 9 份（补 frontend-design.md） | 用户确认（PRD 含 10 页原型与页面交互） |
| 2026-10-16 | PRD.md / AC / interview-log | 修复校验阻断 B1~B7（经用户访谈确认 5 项决策） | 需求校验复检通过 🟢 |
| 2026-10-16 11:16 | PRD.md / interview-log | 需求签字：签字栏已填、状态置已完成；git commit a310676 | 用户对关键决策摘要回复"对" |
| 2026-10-16 | ADR-001-tech-stack.md | 技术选型定稿：方案 B（Vue3+FastAPI+SQLite） | 设计阶段步骤 1，用户拍板 |
| 2026-10-16 | .dd/design/* | 映射表（52 条目→101 行全 ✅）+ 9 份设计文档全部写完 | 设计阶段步骤 2，逐条对照 PRD |
| 2026-10-16 | validation-report.md | 完成设计阶段 L1+L2 校验，结论 🔴 阻断（13 项 B1~B13） | 用户要求 doc-dd-validator stage=design |
| 2026-10-16 | .dd/design/*（契约/域模型/流程/错误处理/前端/架构/ADR/ops） | 修复设计校验阻断 B1~B13：content 四模式字段级、quiz/game 作答通道（新增 /answers）、abort 回待检、AC 落位 16/16、AC-002-2 恢复 CTA、#6 映射纠偏、goal.diagnostic_id、删 sound、删库 confirm、admin/ai-stats 收编契约（端点 50→52）、lesson 侧效应补记、job 清单与 ai_core 命名统一 | 用户指令「修复」，待复检 |
| 2026-10-16 | validation-report.md / business-flows / interaction-spec / domain-model / constitution | 复检第二轮：前轮 B1~B13 复核通过；新发现 3 项阻断并当场修复——B1 decompose 自动创建目标专属 KB（flows §3 + 契约 POST /goals 补 kb_id + goal 表增 kb_id 列）、B2 meta 白名单统一引用 security §3.1、B3 红线一.16 改为 GET lesson 双侧效应 | 用户指令「落盘并修复」，待复检 |
| 2026-10-16 | validation-report.md / domain-model | 复检第三轮：前轮 B1~B3 复核通过；新发现 1 项阻断并当场修复——B1 支撑表生命周期字段与 constitution 二.8/domain-model §0 不一致（lesson_media/intervention_log/ai_call_log/job_task/push_subscription 补 deleted_at，user_setting 补 created_at+deleted_at，与红线三处对齐） | 用户指令 doc-dd-validator stage=design 复检，待复检 |
| 2026-10-17 | validation-report.md | 完成设计阶段复检第四轮（干净对话独立评审），结论 🔴 阻断（新发现 9 项：B1 原文无落位、B2 介入回执无合法载体、B3 记录解读超 8 用途、B4 红线一.16 过宽、B5 kept 迁移冲突、B9 养成规则缺失 + B6/B7/B8 轻量不一致；前轮修复复核全过） | 用户指令 doc-dd-validator stage=design |
| 2026-10-17 | .dd/design/*（domain-model、architecture、business-flows、interaction-spec、error-handling、security-design、ops-design、frontend-design、constitution、prd-design-mapping）+ validation-report + REGISTRY | 修复第四轮阻断 B1~B9 全 9 项：learning_point.content 字段级落位+gen_text 任务+#44（错误码 1~44）、介入回执方案①（security §3.1 白名单+event_type CHECK+契约 §9 回写+介入游戏 payload 单列规则）、删「记录解读」改 status_snapshot 规则聚合、**红线一.16 改写**（唯一隐式状态迁移限定+其他幂等副作用显式文档化）、契约 §8 kept=需复习→已掌握+lp_status、flows §4 expand_doc、device_fp→security §2、映射 49 条/101 行唯一计数口径、flows §7.1 养成常量表（exp/属性/徽章里程碑）；L1 复跑全绿（44 码/101 行/52 端点/表格式 0 错） | 用户指令「修复」（红线一.16 修订依 constitution 三以本日志记录签字），待第六轮复检 |
| 2026-10-17 | validation-report.md | 完成设计阶段第六轮复检（干净对话独立评审），结论 🔴 阻断（新发现 7 项：B1 七张实体表缺 created_at/deleted_at（§0/二.8/#76 断言落空，security §5 级联软删+契约 §11 恢复窗口无法落地）；B2 清前备份快照承诺无落位（契约 §11/ops 架空）；B3 一.16「唯一权威清单」不含 GET /me 建号；B4 导出包原件 ops §6 ↔ 契约 §11 打架；B5 映射 #81 指错章节；B6 frontend:20 未转义管道符表格错位；B7 AI_BACKEND=cLOUD 大小写矛盾；前轮 B1~B9 修复复核 9/9 通过） | 用户指令 doc-dd-validator stage=design；待 doc-dd-repair 修复后复检 |
| 2026-10-17 | domain-model.md（7 表：check_session/review_task/learning_record/achievement/diagnostic_result/ai_conversation/notification）+ security-design.md（§5 级联范围） | **doc-dd-repair 定点修复第六轮 B1~B7**：B1 七张实体表补 `deleted_at`（learning_record/achievement 唯一索引改为 `UNIQUE(...) WHERE deleted_at IS NULL`），security §5 级联范围补全 7 表，使 §0 软删约定/#76/#76 断言/契约 §11 恢复窗口全部落得了地；B2 契约 §11 POST /data/clear-events 补「清前同步落本地备份快照」+ ops §6 clear-events 清前快照复用备份规则；B3 契约 §5 幂等副作用清单补 ④ GET /me 首访建号（对齐 constitution 一.16 唯一权威清单）；B4 ops §6 导出口径改为「PDF 原件不入备份/导出，仅含解析文本 content」，与契约 §11 导出契约对齐消除打架；B5 映射 #81 引用纠偏为「§5 首字延迟/媒体进度指标（超时矩阵见 error-handling §4）」；B6 frontend §20 路由表 `/kbs/{id}/{docs\|points}` 转义管道符防串列；B7 architecture §3/§5 `AI_BACKEND=CLOUD\|LOCAL` 统一大写两处一致。全部修复经 grep 还原核验：7 表 deleted_at 落地、跨文档级联/快照/导出口径一致、前端转义、枚举大小写一致 | 用户指令「用 doc-dd-repair 对第六轮报告 B1~B7 实际跑一遍」；修复权威 = 需求四件套（constitution 软删约定+一.16/二.8 + interaction-spec 契约 + prd-design-mapping 实际落点），定点改+全局传播+全标尺自核验，不重生成、不漏改对接文档；待 doc-dd-validator 复检闭合循环 |
| 2026-10-17 | validation-report.md + REGISTRY | **doc-dd-validator 第七轮干净复检（全新上下文独立评审，全量 L1+L2）**：第六轮 B1~B7 修复复核 6/7 通过——B1 七表 deleted_at+security 级联、B2 清前快照、B3 GET /me 建号、B4 导出原件口径、B5 #81 引用、B7 AI_BACKEND 大小写 共 6 项全过且跨文档一致；**B6 仍未闭合**：frontend-design.md:20 `/kbs/{id}/{docs\|points}` 管道符仍裸（未转义、未包反引号），表格错位未消——根因为上一轮 repair 自核验只查"文本存在"未查"转义是否正确"，漏检；本轮以全量 `grep -E '\{[^}\\]*\|[^}]*\}'` 跨 11 份文档抓出唯一裸管道。结论 🔴 阻断（1 项 B6）。另：constitution「一.16/二.8」简写记法语义指向正确（非矛盾）；L1 其余全绿（44 码/101 行/52 端点/模糊词 0 实质命中） | 用户指令「触发 doc-dd-validator stage=design 跑一次干净复检」；待 doc-dd-repair 修 B6 后重跑 validator 闭合循环 |
| 2026-10-17 | frontend-design.md:20 | **doc-dd-repair 定点修复第七轮 B6**：路由表「主端点」单元格 `/kbs/{id}/{docs|points}`（前：裸管道符，虽已包反引号但 GFM 表格内 `|` 不因反引号豁免，且 L1 正则仍命中）→ 后：`` `/kbs/{id}/{docs\|points}` ``（反引号+`\|` 显式转义）。权威 = GFM 表格规范 + validator 报告改法②（改法①"仅包反引号"已被文件现状证明无法闭合 L1 扫描）。全局传播检索：`docs|points` 写法仅此 1 处表格行违规；interaction-spec.md:76 为 blockquote 非表格行 JSON schema 不构成错位（第七轮同判）；契约 §4 两独立端点无需跟改。自核验全 ✅：L1（表格行内未转义管道符 0 命中、行 20 未转义管道 5 个=4 列与表头一致、错误码/映射/端点计数不变、无模糊词引入）+ L2（语义零变更、与契约一致、无漏/加戏/矛盾） | 用户指令「严格按照 doc-dd-design 开始」→ 主执行流定位步骤 3 闭环，执行 repair B6；待 validator 复检 |
| 2026-10-17 | validation-report.md + REGISTRY | **doc-dd-validator 第八轮复检：🟢 通过**。第七轮唯一阻断 B6 复核闭合（frontend-design.md:20 现为反引号+`\|` 转义、4 列与表头一致、语义零变更、与契约 §4 两独立端点一致）；L1 全量全绿（12/12 文件、章节完整、错误码 1~44 连续、映射 #1~#101 连续、52 端点自洽、模糊词 0 实质命中、表格行内未转义管道符 0——interaction-spec:76 blockquote 非表格行维持非违规判定）；L2 全量无新增（漏/加戏/曲解/矛盾/设计原则/粒度全 ✅，改动零语义变更未触及第七轮基线）。至此设计校验阻断 B1~B7 共 7 项全部闭合 | 用户指令「严格按照 doc-dd-design 开始」；设计包进入步骤 4 人审签字，签字后 git commit、设计阶段结束 |
| 2026-10-17 12:15 | prd-design-mapping.md §四 + REGISTRY | 设计签字：签字栏已填、9 份设计文档+ADR+映射表整体置 ✅ 已签字；git commit（docs(design): 设计确认签字） | 用户对关键决策摘要 6 条回复"确认" |
| 2026-10-18 | .dd/tasks/*（plan+01~11+99 共 14 份）+ .dd/design/*（D1~D6 六份回改）+ REGISTRY | **doc-dd-repair 执行任务阶段修复 B1~B27**：设计回改 D1 错误码扩 1~50、D2 level_thresholds 表、D3 GET /goals、D4 focus.intervention_id、D5 last_lp_id 持久化、D6 health 控制台打印定值（均标注待重签）；任务文档定点修复——契约路径/方法/请求体全对齐（诊断对话式/decompose 守卫/goals 无 DELETE/today 端点/check 单 lp+judge_signals 四字段/review 九档基线+AI 判 kept/monitoring/focus+status/events 8 类/notification channel+DELETE push/data 三件套+DELETE /data/records 等）、列集/枚举对齐 domain CHECK（check_session running、review_task pending、learning_record 五字段、behavior_event 8 类）、错误码列全 1~50、AC 标注按原文、删 9 契约外端点+2 加戏页面、exp 两源三属性 8 徽章、多 LP session/逾期 7 天阈值/自造扫尾 job 等加戏清除；新增 11-home-domain.md（T-111 首页，B15）与 T-107（DELETE /data/records，B19）；plan 重写（88 任务/54 端点/50 码/粒度 100~300/§5 修复后回填）；本 REGISTRY B24 任务阶段登记+L32/L34 等设计行标注待重签 | 用户指令按 validation-report.md B1~B27 逐条修复；待 doc-dd-validator stage=tasks 复检 + 设计包 D1~D6 重新签字 |
| 2026-10-18 | validation-report.md（第 1 轮改名 validation-report-r1.md）+ REGISTRY | **doc-dd-validator 第 2 轮干净复检（全新上下文独立评审，全量 L1+L2）**：第 1 轮 B1~B27 复核 23/27 闭合——L1 全绿（13 文件、88 任务 6 段完整、ID 连续、模糊词 0 实质命中、粒度 100~300）；L2 大项全过（契约路径/DB CHECK/字段集/事件 8 类/meta 白名单/失焦 §9/阈值/决策点②⑧/九档基线/AI 判 kept/养成常量/judge_signals/45~50 抛出点/上传三源/首页 T-111/记录五字段/字段级 13 类/D3/push/admin-stats/AC 编号/ops 参数/粒度/开放语句）；**残留 4 项+新发现 4 项 = 本轮 8 项阻断 B1~B8**：B1 GET /jobs/{job_id} 无实现归属（T-032/042 仅消费方、T-008 无路由、#42 零抛出点、plan §5 假阳性）；B2 T-073 rule 5 幂等 200 与验收 409 #33 及码表三方矛盾；B3 T-026 complete 未学两跳+四态 200 幂等超契约 §5（非法迁移应 409 #29）；B4 T-095 /notifications 全页+设置页残留+/plans 笔误 2 处；B5 T-004 状态机 8 边≠domain §4 实际 9 边（漏计 abort 检中→待检）；B6 #20 与 #30 场景重复致 #20 死码（设计侧）；B7 #22 被 §3 超时归 AI_UNAVAILABLE 吞码致死码（设计侧）；B8 T-051 模式可切 200 无契约 §6 例外背书（需 D7 回改）。结论 🔴 阻断 8 项；流程风险：D1~D6 待重签，B6/B7/B8 方案 (b) 将新增 D7 | 用户指令「再复检」→ doc-dd-validator stage=tasks 第 2 轮干净评审；待 doc-dd-repair 修复 8 项 + D1~D6（+D7）重新签字后第 3 轮复检 |
| 2026-10-18 | .dd/tasks/*（01/02/04/05/07/09/plan）+ .dd/design/*（error-handling/interaction-spec）+ REGISTRY | **doc-dd-repair 执行第 2 轮任务阶段修复 B1~B8**：B1 T-008 补 GET /jobs/{job_id} 路由实现（唯一实现方，读 job_task 契约五字段，#42 抛出点）+ plan §5 映射改指 T-008（原指消费方 T-032/042 为假阳性）；B2 T-073 rule 5 删 200 幂等句统一 409 #33（与验收/码表三方一致）；B3 T-026 删未学两跳隐式迁移与四态 200 幂等，status≠学习中一律 409 #29（契约 §5「非法迁移→409」，constitution 一.16 清单仅 GET lesson 条目）；B4 T-095 删 /notifications 全页与设置页（铃铛下拉内 tab 过滤+push 开关，对齐 T-111「非独立路由」）+ 09:118 与 07:125 两处 /plans→/plan；B5 T-004 两处「8 边」→「9 边」（补检中→待检 abort 边，AC-010-2）；B6 设计回改（D7）error-handling #20 LESSON_NOT_FOUND→LESSON_NOT_GENERATED 独立语义（text.status=pending 场景，消除与 #30 重复）+ 任务回填 T-041/T-046 抛出点与单测；B7 设计回改（D7）error-handling §2:40 与 §3:74 分流——单轮超时→#22、不可达/熔断→#21（消除 §3 吞码）+ T-007 rule 2 回填分流与验收；B8 设计回改（D7）interaction-spec §6:68 补模式切换例外条款（带新 mode 且不同→200 幂等更新同一 check_id；不带或相同→409 #25）+ T-051 rule 5 标注「契约 §6 例外条款=D7 回改背书」。plan.md:160 计数口径更新「D7 微调 #20/#22 语义」、结论改「待 D1~D7 重新签字」。全局传播核验：LESSON_NOT_FOUND 仅剩 D7 回改标注（合法）、/plans 仅剩 API 路径与组件目录（合法）、GET /jobs 实现方唯一 T-008、AI_TIMEOUT 五处引用全分流对齐。L1 自核验：模糊词 0 实质命中、六段 88 全齐、ID 连续、错误码 1~50 基线不变 | 用户指令「使用执行 doc-dd-repair 修复第二轮」；权威 = 设计文档全集（tasks stage）+ 需求四件套裁定点；B1~B5 任务侧直接改，B6/B7/B8 按报告建议选方案 (b) 先回改设计（D7）再回填任务，均标注「第 2 轮 Bn 修正/回改 D7」留痕；待 doc-dd-validator 第 3 轮复检 + 设计包 D1~D7 全部重新签字 |
| 2026-10-18 | validation-report.md（第 2 轮改名 validation-report-r2.md）+ REGISTRY | **doc-dd-validator 第 3 轮干净复检（全新上下文独立评审，全量 L1+L2）：🟢 通过，0 阻断项**。第 2 轮 B1~B8 复核 A1~A10 全部闭合（A9 D1~D7 签字为流程门禁非文档缺陷）：B1 GET /jobs/{job_id} 由 T-008 实现+plan:156 映射改指+42 抛出点；B2 T-073 统一 409 #33 三方一致；B3 T-026 一律 409 #29 对齐契约 §5；B4 /notifications 全页/设置页删除+/plans→/plan 两处已修；B5 T-004 两处「9 边」；B6 #20 LESSON_NOT_GENERATED 独立语义+T-041/046 抛出点；B7 #22/#21 超时分流+T-007 分流；B8 契约 §6 模式例外条款+T-051 标注。L1 全绿（13 文件、88 任务六段 100% 齐全、ID 连续、模糊词 0 实质命中、粒度 100~300、表格 0 错）；L2 四维全绿——漏（54 端点全覆盖、错误码 1~50 抛出点齐、DB CHECK/常量/决策点①~⑧/事件 8 类/AC 全承接）、加戏（B17 残留均为合法删除注释、0 契约外端点/页面/字段）、曲解（状态机 9 边/#20/#22/§6 例外/幂等语义/GET /jobs 实现方 6 项全对齐）、矛盾（T-073 三方、T-026 契约、设计↔任务 D7、状态机↔任务、事件↔契约、错误码↔任务 六组全一致）；#3 INTERNAL_ERROR 为框架级 catch-all（T-006 全局 handler）非死码，B13 复用注释为合法映射记录。结论 🟢 通过；流程风险：D1~D7 设计回改「待重新签字」，进入实现前须完成签字（同设计阶段签字门禁） | 用户指令「进行第三轮复检」→ doc-dd-validator stage=tasks 第 3 轮干净评审（skill 目录直读，报告模板/flow/rules/l1/l2 标尺全加载）；下一步：D1~D7 重新签字后 REGISTRY 任务阶段置 🟢、进入实现阶段（按 plan.md ①~⑨ 交付顺序执行 88 任务） |
| 2026-10-18 | .dd/design/*（interaction-spec/error-handling/business-flows/ops-design/prd-design-mapping）+ .dd/tasks/plan.md + REGISTRY | **设计包 D1~D7 重新签字完成**：用户指令「签字」。5 份设计文档「待重新签字」标注改「已重新签字」（error-handling:5 扩表+D7 语义、interaction-spec:5 D3/D4/D6/D7、business-flows:135 D2 阈值表、ops-design:76 D6 health 定值、prd-design-mapping:180 #98 扩表）；prd-design-mapping §四新增「任务阶段回改重新签字（D1~D7）」签字条目（签字人/时间/确认方式/回改清单 D1~D7 逐项/签字范围）；REGISTRY 设计阶段 5 行 ⚠️→✅（含 D1~D7 回改重签）、当前阶段更新、plan.md 两处标注同步。基线定稿：端点 54、错误码 1~50、任务 88。任务阶段 🟢 通过+设计包已重签，**进入实现阶段**（按 plan.md ①~⑨ 交付顺序：脚手架→定→知识→学→检→记录→养成→复习→监测→通知→数据运维→首页→硬化验收） | 用户指令「签字」→ doc-dd-design 步骤 4 人审签字（任务阶段回改版）；后续按 plan.md 执行 88 任务实现 |
| 2026-10-18 | backend/、frontend/、run.bat、start.bat、.gitignore、plan.md、REGISTRY | **T-001 工程骨架**：architecture §8 目录树全建（backend app/core/modules/ai_core/jobs+migrations+tests，frontend src 五目录）；main.py FastAPI（/api/v1 空挂载、SPAStaticFiles 托管 dist 且 /api 前缀不回退壳页、lifespan 建 data/{files,backups,logs}、固定 127.0.0.1:8787）；run.bat 并行双起（uvicorn --reload + vite 5173 proxy /api→8787，自动建 venv+npm i）；start.bat 先 build 后单端口；.gitignore 六项；测试 test_t001_scaffold.py 6 用例。实测：8787 root:200/spa:200/api404:404，netstat 仅回环。发现并当场修复 Windows 路径分隔符坑（StaticFiles 反斜杠致 /api 吞回退） | 实现阶段 M0 第一任务，按 01-scaffold.md T-001 六条规则逐条实现 |
| 2026-10-18 | backend/app/config/、.env.example、main.py | **T-002 配置层**：`config/__init__.py`（pydantic-settings 仅 8 环境字段；`ensure_env_file()` 首运行复制 example+追加 `COOKIE_SECRET=token_hex(32)`，0600/Windows 跳过；DATA_DIR 空串回落 `<repo>/data`）；`config/constants.py` 冻结 ops §2 全表（九档遗忘基线 300…2592000s、idle 180000/strong 300000/hint 600000/strong_cd 1800000/日≤4、D3 提醒 10:00+20:00 条件=0 分钟合计≤4、批 200、PDF 20MB、ai_adjust 0.5~2.0）+ flows §7.1 全表（exp 10/2、阈值 [100,250,500,900,1400,2000,2800,3800,5000]、memory2/logic4/focus5、8 徽章 MappingProxyType）+ `level_progress()` 按公式；main.py 接 settings；`.env.example` 七行。**形态偏差**：任务件 `config.py`+`config/constants.py` 为同名冲突→包 `app/config/`（import 名 app.config 唯一）。修复过程坑：REPO_ROOT parents[2]→[3]、Literal 大小写严格（B7 口径） | 实现阶段 M0 第二任务，按 T-002 四条规则逐条实现；测试 12 用例全过 |
| 2026-10-18 | backend/migrations/0001_init.sql、core/migrate.py、main.py | **T-003 全量迁移**：23 表（17 实体+6 支撑）+checklist_item_lp 关联表逐字段按 domain-model §2；CHECK 全落（est 3..10、lp 六态中文枚举、check_session result、review_task pending/done+kept/decayed、behavior_event 8 类、goal/plan/kb 等）；§5 六索引+5 部分唯一/唯一索引；plan.week_start CHECK 周一(strftime %w='1')；migrate.py 版本化按名执行+schema_migrations 记录+幂等，WAL+foreign_keys；main lifespan 启动自动迁移。两处测试 bug 当场修正（WAL 测漏跑迁移、plan 唯一测误写次周）；删除中途的前向引用 hack，goal 表移至 diagnostic_result 后单一定义 | 实现阶段 M0 第三任务；32/32 测试过+实启动 26 表核验 |
| 2026-10-18 | core/errors.py、core/error_codes.py、frontend/src/services/errors.ts、main.py | **T-006 错误框架**（先于 T-004 执行，因 #29 是其依赖）：ErrorCode 枚举 50 码逐字对照 §2（seq/http/message 三元组，#4/#24 http=None 标前端本地/SSE 通道）、`by_name` 私加码防线（一.12）、`check_registry_continuous` 1~50 校验；AppError+register_handlers：先日志（code/trace_id/duration_ms）后响应、RequestValidationError→#1 details.field、/api 裸 404→#2 统一格式（复验 T-001 遗留）、兜底 #3 不泄堆栈、SSE `event: error` 帧复用码表；前端镜像 50 码。边界裁定登记：/api 405 无设计专码，映射 #1+details（不私加新码）。测试 11 用例含**设计表脚本逐行比对**与前端镜像比对，43/43 全过；实机 curl 404 返回统一 JSON | 实现阶段 M0（执行序 T-006→T-004 偏差已登记）；测试通过即 commit |
