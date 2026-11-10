<script setup lang="ts">
// 记录页 /records（T-063 规则 1/2；frontend-design §3.7）。
// 周期 tab（日/周/月/年——无学期）→ 四指标卡（掌握点/检次/通过率/分钟）+ 趋势折线
// （range 数据 T-065 接入）+ 状态摘要卡(recent_mastered→跳 /learn/{lpId}——非 lesson)；
// 空期 EmptyState（全 0 结构驱动，AC-015-2 零假数据）。
// 红线：零数值激励；无排名/超越类文案。
import { onMounted } from "vue";
import EmptyState from "../components/common/EmptyState.vue";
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
    <header class="page-head">
      <h1>学习记录</h1>
    </header>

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
        {{ tab.label }}
      </button>
      <p class="muted period-value">{{ state.record?.period_value }}</p>
    </div>

    <div v-if="state.record" class="metric-grid">
      <MetricCard label="掌握点" :value="state.record.points_mastered" />
      <MetricCard label="检次" :value="state.record.checks_done" />
      <MetricCard label="通过率" :value="passRate()" />
      <MetricCard label="分钟" :value="state.record.study_minutes" />
    </div>
    <div v-else-if="!state.loading" class="metric-grid">
      <!-- UX-011：空值保留卡片位（「—」+ 暂无记录 + 教法），不消失 -->
      <MetricCard label="掌握点" :value="null" />
      <MetricCard label="检次" :value="null" />
      <MetricCard label="通过率" :value="null" />
      <MetricCard label="分钟" :value="null" />
    </div>

    <section class="trend-card k-card" data-testid="trend-card">
      <h2>趋势</h2>
      <TrendLine :points="state.trend" />
      <p v-if="state.trend.length === 0" class="trend-hint muted">
        趋势会随学习点亮——学完一个小点，今天就多一格
      </p>
    </section>

    <section
      v-if="state.record && (state.record.points_mastered > 0 || recent().length > 0)"
      class="snapshot-card k-card"
      data-testid="snapshot-card"
    >
      <h2>状态摘要</h2>
      <p class="muted">本周期掌握 {{ state.record.points_mastered }} 点 · 检 {{ state.record.checks_done }} 次 · 学 {{ state.record.study_minutes }} 分</p>
      <ul v-if="recent().length > 0" class="recent-list">
        <li v-for="(item, i) in recent()" :key="`${item.lp_id}-${i}`">
          <RouterLink :to="`/learn/${item.lp_id}`">{{ item.title || `学习点 #${item.lp_id}` }}</RouterLink>
        </li>
      </ul>
    </section>

    <EmptyState
      v-if="empty()"
      title="还没有学习记录"
      hint="今天从一个知识点开始"
    >
      <RouterLink class="k-btn primary" to="/plan">去计划</RouterLink>
    </EmptyState>
  </div>
</template>

<style scoped>
.records-page {
  max-width: 760px;
  margin: 0 auto;
  padding: var(--space-2) 0 var(--space-8);
}
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: var(--space-2) 0 var(--space-3);
}
.page-head h1 {
  margin: 0;
  font-size: var(--text-lg);
  line-height: 1.4;
  letter-spacing: 0.01em;
}
.period-tabs {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  border-bottom: 1px solid var(--c-hairline);
  margin-bottom: var(--space-3);
}
.period-tabs button {
  font-size: var(--text-sm);
  color: var(--c-ink-2);
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  padding: var(--space-2) var(--space-3);
  cursor: pointer;
}
.period-tabs button:hover {
  color: var(--c-ink);
}
.period-tabs button.active {
  color: var(--c-ink);
  border-bottom-color: var(--c-primary);
}
.period-value {
  margin: 0 0 0 auto;
  font-size: var(--text-xs);
  color: var(--c-ink-2);
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-2);
  margin-bottom: var(--space-3);
}
.trend-card,
.snapshot-card {
  margin-bottom: var(--space-3);
  padding: var(--space-4) var(--space-6);
}
.trend-card h2,
.snapshot-card h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-sm);
  letter-spacing: 0.01em;
}
.trend-hint {
  margin: var(--space-2) 0 0;
}
.snapshot-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.recent-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.recent-list a {
  color: var(--c-primary);
  text-decoration: none;
  font-size: var(--text-xs);
}
.recent-list a:hover {
  text-decoration: underline;
}
.muted {
  color: var(--c-ink-2);
  font-size: var(--text-xs);
  margin: 0;
}
/* UX-008：≤520px 指标卡 2 列（4 列挤压不可读） */
@media (max-width: 520px) {
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
