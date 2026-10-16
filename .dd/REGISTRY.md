# 文档驱动开发 · 全局索引（REGISTRY）

> 所有阶段的单一入口。每份文档的状态、摘要、变更都登记在这里。

## 元信息
- 项目名称：AI 全程伴学平台（暂定，待确认）
- 创建时间：2026-10-15 16:55 (GMT+8)
- 最后更新：2026-10-16 (GMT+8)
- 当前阶段：需求阶段（校验 🟢 通过，待人审签字）
- 项目档位：深（Q1=C 多租户预留但 v1 单用户单角色）

## 阶段进度

### 需求阶段（requirements）
| 文档 | 路径 | 状态 | 章节摘要 | 最后更新 |
|---|---|---|---|---|
| 问答记录 | `.dd/requirements/interview-log.md` | 已完成 | 22 题全答，Open Questions 清零，含映射表 | 2026-10-15 18:22 |
| PRD | `.dd/requirements/PRD.md` | 已完成（待校验） | 9 章：背景/用户角色/功能范围/主流程/业务规则/非功能/集成/实体/验收 | 2026-10-15 18:25 |
| 用户故事 | `.dd/requirements/user-stories.md` | 已完成（待校验） | 16 条 INVEST 故事（US-001~016） | 2026-10-15 18:25 |
| 验收标准 | `.dd/requirements/acceptance-criteria.md` | 已完成（待校验） | 16 对 Given-When-Then（正常+异常） | 2026-10-15 18:25 |
| 术语表 | `.dd/requirements/domain-glossary.md` | 已完成（待校验） | 术语对照 + 17 核心实体 | 2026-10-15 18:25 |
| 低保真原型 | `.dd/prototype/index.html` | 已完成（待校验） | 10 页可点击线框 + 监测强介入弹窗演示 | 2026-10-15 18:25 |
| 校验报告 | `.dd/requirements/validation-report.md` | 🟢 通过 | 首轮阻断 7 项（B1~B7）已修复，复检 L1+L2 全过 | 2026-10-16 |

### 设计阶段（design）
| 文档 | 路径 | 状态 | 章节摘要 | 最后更新 |
|---|---|---|---|---|
| 架构设计 | `.dd/design/architecture.md` | 未开始 | — | — |
| 领域模型 | `.dd/design/domain-model.md` | 未开始 | — | — |
| 交互契约 | `.dd/design/interaction-spec.md` | 未开始 | — | — |
| 业务流程 | `.dd/design/business-flows.md` | 未开始 | — | — |
| 错误处理 | `.dd/design/error-handling.md` | 未开始 | — | — |
| 安全设计 | `.dd/design/security-design.md` | 未开始 | — | — |
| 运维设计 | `.dd/design/ops-design.md` | 未开始 | — | — |
| 代码红线 | `.dd/design/constitution.md` | 未开始 | — | — |
| 前端设计 | `.dd/design/frontend-design.md` | 未开始 | 用户已确认纳入清单（9 份） | — |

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
