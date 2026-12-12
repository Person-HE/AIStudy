<script setup lang="ts">
// 记录页 /records（T-063 规则 1/2；frontend-design §3.7）。
// 周期 tab（日/周/月/年——无学期）→ 四指标卡（掌握点/检次/通过率/分钟）+ 趋势折线
// （range 数据 T-065 接入）+ 状态摘要卡(recent_mastered→跳 /learn/{lpId}——非 lesson)；
// 空期 EmptyState（全 0 结构驱动，AC-015-2 零假数据）。
// 红线：零数值激励；无排名/超越类文案。
import { onMounted } from "vue";
import EmptyState from "../components/common/EmptyState.vue";
import LearnerBlock from "../components/learner/LearnerBlock.vue";
import ShadowProposals from "../components/learner/ShadowProposals.vue";
import MetricCard from "../components/records/MetricCard.vue";
import TrendLine from "../components/records/TrendLine.vue";
import { PERIOD_TABS, createRecordsBoard, type PeriodType, type RecentMastered } from "../services/records";

const board = createRecordsBoard();
const state = board.state;

function recent(): RecentMastered[] {
  const snap = state.record?.status_snapshot;
  if (!snap) return [];
  return Array.isArray(snap.recent_mastered) ? snap.recent_mastered : [];
}

function empty(): boolean {
  const r = state.record;
  if (!r) return false;
  return (
    r.points_mastered === 0 &&
    r.checks_done === 0 &&
    r.study_minutes === 0 &&
    recent().length === 0
  );
}

function passRate(): string {
  const rate = state.record?.check_pass_rate ?? 0;
  return `${Math.round(Math.min(1, Math.max(0, rate)) * 100)}%`;
}

onMounted(() => {
  board.selectPeriod(state.period);
  board.loadTrend(); // 趋势=最近 14 天 day 粒度序列（T-065 range 契约，缺口补 0 行）
});

function onTab(key: PeriodType): void {
  board.selectPeriod(key);
}
</script>

<template>
  <div class="records-page">
    <!-- 视图题：记录 · 日志厅（罗盘站名同源） -->
    <header class="page-head">
      <p class="head-kicker label">记录 · 日志厅</p>
      <h1 class="page-title">学习记录</h1>
      <p class="page-sub block-hint">日 / 周 / 月 / 年档案 · 读数与学习轨迹</p>
    </header>

    <!-- 换挡杆：mono 挡位 chip + hairline 刻线轨，当前挡呢绒底反白 + 金旗 -->
    <div class="shift">
      <div class="period-tabs k-tabs" role="tablist" aria-label="记录周期">
        <button
          v-for="tab in PERIOD_TABS"
          :key="tab.key"
          type="button"
          role="tab"
          :aria-selected="state.period === tab.key"
          :class="state.period === tab.key ? 'active' : ''"
          @click="onTab(tab.key)"
        >
          <span class="lever-flag" aria-hidden="true"></span>{{ tab.label }}
        </button>
      </div>
      <p class="muted period-value num">{{ state.record?.period_value }}</p>
    </div>

    <!-- 读数铭牌条：一行刻线读数（非等大卡） -->
    <div v-if="state.record" class="readout">
      <MetricCard label="掌握点" :value="state.record.points_mastered" />
      <MetricCard label="检次" :value="state.record.checks_done" />
      <MetricCard label="通过率" :value="passRate()" />
      <MetricCard label="分钟" :value="state.record.study_minutes" />
    </div>
    <div v-else-if="!state.loading" class="readout">
      <!-- UX-011：空值保留读数位（「—」+ 暂无记录 + 教法），不消失 -->
      <MetricCard label="掌握点" :value="null" />
      <MetricCard label="检次" :value="null" />
      <MetricCard label="通过率" :value="null" />
      <MetricCard label="分钟" :value="null" />
    </div>

    <!-- 主块：轨迹图（羊皮纸面板，7fr） -->
    <section class="trend-block panel" data-testid="trend-card">
      <h2 class="col-title">趋势</h2>
      <TrendLine :points="state.trend" />
      <p v-if="state.trend.length === 0" class="trend-hint muted">
        趋势会随学习点亮——学完一个小点，今天就多一格
      </p>
    </section>

    <!-- 次块：状态摘要编年史（5fr） -->
    <section
      v-if="state.record && (state.record.points_mastered > 0 || recent().length > 0)"
      class="snapshot-block"
      data-testid="snapshot-card"
    >
      <h2 class="col-title">状态摘要</h2>
      <p class="muted snapshot-line">本周期掌握 {{ state.record.points_mastered }} 点 · 检 {{ state.record.checks_done }} 次 · 学 {{ state.record.study_minutes }} 分</p>
      <ul v-if="recent().length > 0" class="recent-list">
        <li v-for="(item, i) in recent()" :key="`${item.lp_id}-${i}`">
          <span class="recent-no num" aria-hidden="true">{{ String(i + 1).padStart(2, "0") }}</span>
          <RouterLink :to="`/learn/${item.lp_id}`">{{ item.title || `学习点 #${item.lp_id}` }}</RouterLink>
        </li>
      </ul>
    </section>

    <!-- S1 内嵌区块：学习者档案（只读预览——实时状态/画像，智能体中枢可视化核对面） -->
    <LearnerBlock />

    <!-- S2 内嵌区块：智能体影子提案（只记录不执行——一.19 影子先行核对面） -->
    <ShadowProposals />

    <EmptyState
      v-if="empty()"
      class="empty-band"
      title="还没有学习记录"
      hint="今天从一个知识点开始"
    >
      <RouterLink class="k-btn primary" to="/plan">去计划</RouterLink>
    </EmptyState>
  </div>
</template>

<style scoped>
/* 页面骨架：非对称 7fr/5fr（轨迹主块 + 摘要次块）；≤900 单列重排（非缩放） */
.records-page {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(280px, 5fr);
  gap: var(--s5) var(--s6);
  align-items: start;
}

/* 视图题 */
.page-head {
  grid-column: 1 / -1;
  display: grid;
  gap: var(--s2);
}
.head-kicker {
  color: var(--accent-deep);
}
.page-title {
  font: 900 var(--fs-h2) / 1.15 var(--display);
  letter-spacing: -0.02em;
}

/* 换挡杆：挡位 chip 骑在 hairline 轨上，垂针刻线落在轨面 */
.shift {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: var(--s4);
  padding-bottom: var(--s3);
  border-bottom: 1px solid var(--hairline);
}
.period-tabs {
  display: flex;
  gap: var(--s2);
}
.period-tabs button {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  padding: 9px 16px;
  font: 600 var(--fs-label) / 1 var(--mono);
  letter-spacing: 0.12em;
  color: var(--muted);
  background: var(--surface-2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  transition:
    background-color var(--t-fast) var(--ease-soft),
    color var(--t-fast) var(--ease-soft),
    border-color var(--t-fast) var(--ease-soft);
}
.period-tabs button::after {
  content: "";
  position: absolute;
  left: 50%;
  bottom: calc(-1 * var(--s3));
  width: 1px;
  height: var(--s3);
  background: var(--hairline);
}
.period-tabs button:hover {
  background: var(--line);
  color: var(--ink);
}
/* 当前挡：呢绒底反白 + 金旗 */
.period-tabs button.active {
  background: var(--guild-deep);
  color: var(--surface);
  border-color: var(--guild-deep);
}
.lever-flag {
  display: none;
}
.period-tabs button.active .lever-flag {
  display: inline-block;
  width: 0;
  height: 0;
  border-left: 6px solid var(--accent);
  border-bottom: 6px solid transparent;
}
.period-value {
  margin: 0 0 0 auto;
}

/* 读数条：一行无框刻线读数，跨全宽 */
.readout {
  grid-column: 1 / -1;
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  row-gap: var(--s3);
}

/* 分区轴线（趋势 / 状态摘要）：mono 刻度 + 墨轴 */
.col-title {
  font: 700 var(--fs-small) / 1.4 var(--mono);
  letter-spacing: 0.08em;
  color: var(--ink);
  padding-bottom: var(--s2);
  border-bottom: 2px solid var(--ink);
}

/* 主块：轨迹图（纸面板） */
.trend-block {
  grid-column: 1;
  display: grid;
  gap: var(--s3);
  align-content: start;
}
.trend-hint {
  margin: 0;
}

/* 次块：状态摘要编年史（刻线行） */
.snapshot-block {
  grid-column: 2;
  display: grid;
  gap: var(--s3);
  align-content: start;
}
.snapshot-line {
  margin: 0;
}
.recent-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
}
.recent-list li {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: var(--s3);
  align-items: baseline;
  padding: var(--s3) 0;
  border-bottom: 1px solid var(--hairline);
}
.recent-list li:last-child {
  border-bottom: 0;
}
.recent-no {
  font-size: var(--fs-label);
  letter-spacing: 0.08em;
  color: var(--accent-deep);
}
.recent-list a {
  font: 700 var(--fs-body) / 1.4 var(--display);
  color: var(--ink);
  text-decoration: none;
}
.recent-list a:hover {
  text-decoration: underline;
  text-decoration-color: var(--accent-deep);
  text-underline-offset: 3px;
}

/* 空态：虚线抽屉横贯全宽 */
.empty-band {
  grid-column: 1 / -1;
}

/* ≤900：单列重排（视图题→换挡杆→读数条→轨迹→摘要） */
@media (max-width: 900px) {
  .records-page {
    grid-template-columns: minmax(0, 1fr);
  }
  .page-head,
  .shift,
  .readout,
  .trend-block,
  .snapshot-block,
  .empty-band {
    grid-column: 1;
  }
}
</style>
