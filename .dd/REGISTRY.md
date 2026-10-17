# 文档驱动开发 · 全局索引（REGISTRY）

> 所有阶段的单一入口。每份文档的状态、摘要、变更都登记在这里。

## 元信息
- 项目名称：AI 全程伴学平台（暂定，待确认）
- 创建时间：2026-10-15 16:55 (GMT+8)
- 最后更新：2026-10-17 12:15 (GMT+8)
- 当前阶段：任务阶段（设计已签字 2026-10-17 12:15，待启动"开始拆任务"）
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
| 交互契约 | `.dd/design/interaction-spec.md` | ✅ 已签字 | 52 端点字段级（含 3 SSE），数据导出/清除 API | 2026-10-16 |
| 业务流程 | `.dd/design/business-flows.md` | ✅ 已签字 | 主循环/状态机/8 大流程/AI 决策点①~⑧ | 2026-10-16 |
| 错误处理 | `.dd/design/error-handling.md` | ✅ 已签字 | 错误码 1~44 连续，AI 兜底，AC 异常落位表 | 2026-10-16 |
| 安全设计 | `.dd/design/security-design.md` | ✅ 已签字 | 回环部署/本地身份 D4/采集边界/软删 30 天 D2 | 2026-10-16 |
| 运维设计 | `.dd/design/ops-design.md` | ✅ 已签字 | 默认值锁死 D1/D3、worker、备份、监控三件套 | 2026-10-16 |
| 前端设计 | `.dd/design/frontend-design.md` | ✅ 已签字 | 10 路由页面规格/组件库/游戏化视觉/埋点规格 | 2026-10-17 |
| 代码红线 | `.dd/design/constitution.md` | ✅ 已签字 | 18 条不许做 + 12 条必须做 | 2026-10-16 |
| 设计校验报告 | `.dd/design/validation-report.md` | 🟢 通过（第八轮） | 第八轮复检：第七轮唯一阻断 B6（frontend:20 管道符转义）经 doc-dd-repair 定点修复后闭合——现为反引号+`\|` 转义、4 列与表头一致、语义零变更；L1 全绿（12/12 文件、错误码 1~44、映射 1~101、52 端点、模糊词 0 实质命中、表格行内未转义管道 0）；L2 全量无新增（第六/七轮 7 项阻断 B1~B7 全部闭合） | 2026-10-17 |

### 任务阶段（tasks）
| 文档 | 路径 | 状态 | 章节摘要 | 最后更新 |
|---|---|---|---|---|
| 任务拆解 | `.dd/tasks/` | 未开始 | — | — |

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
