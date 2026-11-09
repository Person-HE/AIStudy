# READLOG · doc-dd-fix（修改阶段）

（testing 阶段回执已归档至 _work/READLOG-testing.md）

- [S0] references/flow.md:4 | 摘录：测试阶段出 bug-log.md
- [S0] references/flow.md:7 | 摘录：逐个 BUG → 用户确认方案 → 改 bug-log.md → 改代码 → 跑测试验证 → commit
- [S0] references/flow.md:9 | 摘录：所有 BUG 修完 → 全量回归测试
- [S0] references/rules.md:4 | 摘录：1. **先改文档，再改代码**
- [S0] references/rules.md:5 | 摘录：2. **每个 BUG 一个一个处理**
- [S0] references/rules.md:6 | 摘录：3. **改完必须跑测试验证**
- [S0] references/rules.md:7 | 摘录：4. **不许改 BUG 范围外的文件**——不许加戏。
- [S0] references/fix.md:3 | 摘录：## 逐个 BUG 处理
- [S0] references/fix.md:6 | 摘录：1. 读 bug-log.md，看每个 BUG 的根因和解决方案
- [S0] references/fix.md:7 | 摘录：2. 用户确认用哪个方案
- [S0] references/fix.md:9 | 摘录：4. 改代码
- [S0] references/fix.md:10 | 摘录：5. 跑测试验证 BUG 修好了
- [S0] references/fix.md:12 | 摘录：7. git commit + 更新 REGISTRY.md
- [S0] references/fix.md:17 | 摘录：- **先文档后代码
- [S0] references/fix.md:19 | 摘录：- **改完必须跑测试**
- [S0] references/fix.md:20 | 摘录：- **不许改出新 BUG**
- [S1] references/optimize.md:3 | 摘录：## 核心问题：AI 性能测试是假的
- [S1] references/optimize.md:9 | 摘录：## 流程
- [S1] references/optimize.md:11 | 摘录：### 1. 部署到 staging
- [S1] references/optimize.md:18 | 摘录：- 模拟真实并发用户数（PRD 里写的）
- [S1] references/optimize.md:19 | 摘录：- 用真实数据量（不是 10 条测试数据）
- [S1] references/optimize.md:23 | 摘录：### 3. 大白话分析瓶颈
