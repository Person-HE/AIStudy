# 11 · 首页（督学驾驶舱）

> 出口：首页聚合可用，AC-002 两条可验；交付顺序第 10 位（⑩，依赖 02/06/07 就绪）。

## T-111 首页督学驾驶舱

### 业务背景
frontend §3.1 首页 `/` 为督学驾驶舱（今日清单+养成条+连续状态卡+到期复习红点+消息入口），原 86 任务零承接（B15），本任务补建；AC-002-1/2 落点。

### 业务规则
1. 区块与数据源（frontend §3.1 唯一权威）：
   - ① 今日清单：GET /today（T-025）items 点位卡片（标题/估时/状态徽标），点击→跳 /learn/{lp_id}（AC-002-1 按计划推进）。
   - ② 养成条 GameBar：GET /achievement → level/exp/progress（涨经验跳动动效，frontend §4）。
   - ③ 连续状态卡：GET /records?period=day&value={today} → 今日 study_minutes/是否已学。
   - ④ 到期复习红点：GET /reviews?due=today → unread 计数徽标（点击→/review）。
   - ⑤ 消息入口：铃铛（T-095 组件复用，非独立路由——B22 消息为首页入口）。
2. **「继续上次学习」**（AC-002-2）：读 localStorage 单键 `last_lp_id`（frontend §7/T-046 写入位，D5 已回改设计）→ 有值显示 CTA 直跳 /learn/{last_lp_id}；无值隐藏。
3. 组合行为：各区块独立加载、独立失败降级（单区块 error→EmptyState/占位，不整页白屏）；离线横幅全局。
4. 首访（GET /me 建号后）：四区块全空态文案=各组件默认 EmptyState（不硬编码催促文案——无焦虑红线）。

### 技术动作
1. 文件：`pages/Home.vue`、`components/home/{TodayList,ContinueCard,StreakCard}.vue`（复用 GameBar/NoticeItem/EmptyState）。
2. 单测：AC-002-1（清单点击跳 learn）、AC-002-2（有/无 last_lp_id 两分支）、区块独立降级。

### 关联设计文档
- frontend-design §2/§3.1/§4/§7；interaction-spec §3（GET /today）/§7/§8；AC-002-1/2

### 边界
- 各区块后端实现在对应域任务（本任务只组装）；无新端点。

### 验收
- [ ] 四区块+消息入口渲染且数据源逐一对账（today/achievement/records/reviews/bell）
- [ ] last_lp_id 存在→CTA 可点且跳 /learn/{id}；不存在→CTA 隐藏（AC-002-2）
- [ ] 清单卡片点击跳 /learn/{lp_id}（AC-002-1）
- [ ] 任一接口失败→该区块占位、其余区块正常（断言）
- [ ] 页面文本扫描无「排名/落后/催」类焦虑词
