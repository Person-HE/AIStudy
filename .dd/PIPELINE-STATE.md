# PIPELINE-STATE · AIStudy（AI 全程伴学）

- 更新时间：2026-10-28
- 当前技能：doc-dd-ux（UI/UX 走查→案单→人审→修复→复核 全流程）
- 前置技能：creative-frontend-design-system（锻铁工坊设计契约，已 6 阶段过闸冻结）

## 一、已过闸产物（hash 锁定，不可改）
- 交付目录：`E:\Users\LENOVO\Documents\05-内容产出\内容输出\04-视觉与原型\creative-frontend-design-system\aistudy-cockpit\`
  - `05-设计文档.md` = 实现契约最高权威（§7 token 唯一出处；COMP-01~04 C1~C11；废止清单）
  - 其余 5 份设计系统产物同步锁定
- 本仓库权威引用：`.dd/design/`（设计阶段回执）、`.dd/REGISTRY.md`

## 二、本轮（doc-dd-ux UI/UX 阶段）状态
1. 走查：r1 截图 30 张（10 路由 × 1440/834/390），0 失败 → `.dd/_work/ux/shots/r1/`
2. 案单：12 条（UX-001~012，🔴3 + 🟡9）落盘 `.dd/ux-audit.md`
3. 人审：用户批准全部 12 条（含 UX-001 click/拖回口径与 UX-012 账簿条数据源口径）
4. 修复：已执行完毕，23+ 文件（组件+页面+token 全量重写），详见 ux-audit.md 各条「变更记录」
5. 复核：r2 截图 30 张同参数重截，0 失败 → `.dd/_work/ux/shots/r2/`；附录 C 对照表已回填；复核中发现 2 处回归（radar-sub 爆字 / records tab 拟态）当场修正后重截

## 三、验收信号
- `npm run test`（frontend/vitest，SSR 渲染测）：**39 文件 / 242 测试全绿**
- `npm run build`：通过（仅存量 chunking 提示，非本轮引入）
- 结构性测试变更 3 处已登记（ux-audit.md「变更记录·测试」）：learn.render / check.render（COMP-03 锤击件）、home.render（账簿条桩）
- 零假数据：挂杆读数与账簿条无源时显示「--」；AI 计费：无

## 四、设计契约落地（肉眼可见清单）
- 铁温度谱（OKLCH 热面 accent-strong 主钮 / anneal 回炉蓝链接 / rust 错误 / whiteheat 白热）
- 主钮 0px 锻件棱角全站唯一语言（.k-btn 语义层：primary/secondary/danger）
- 挂杆沉槽导航（桌面=左沉槽+激活左棱线+真实读数；≤768px=顶部横滚）
- 首页「今日炉次」标题 + 底部锻造账簿条（今日锤击/连续/下一炉）
- 空炉 SVG 空态（学习/检验/清单三合一）+ 显影骨架（色温三段 hot-1/2/3 + 呼吸节拍）
- 「学完了」「结束检验」= StrikeButton 蓄力落锤件（按住 ≥300ms 提交，误触物理切断）
- tab 全站下划线式（.k-tabs）；UploadZone 虚线放置边界

## 五、红线守护（复核确认）
- 知识区白底高对比零装饰动效（.k-card 纸面 + B19 无动画类断言仍在）
- tracker/store 数据流未动；无外部字体/UI 库；纯中文；三档可用；零假数据

## 六、未决事项
- `.dd/ux-audit.md` 末行「用户签字行」待用户签认（业务/审美最终把关）
- 后台服务：vite 5173、uvicorn 8787 仍在运行（HMR 已热更至最新）

## 七、产物索引
- `.dd/ux-audit.md`（案单+复核记录+测试变更登记）
- `.dd/_work/READLOG.md`（S0/S1/S2 回执，job_gate 输入）
- `.dd/_work/ux/run_snapshot.py`（playwright shim 截图入口）
- `.dd/_work/ux/shots/{r1,r2}/`（各 30 张）
