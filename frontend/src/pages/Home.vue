<script setup lang="ts">
// 首页 /：督学驾驶舱（T-111；frontend-design §3.1）。
// 组装四区块（TodayList/GameBar/StreakCard 复用子组件；ReviewBadge 内联） +
// 「继续上次学习」CTA（ContinueCard，AC-002-2）+ 底部锻造账簿条（UX-012；契约 §13——
// 今日锤击/连续天数/下一炉，records/range 与 reviews/upcoming 真数据，缺省「--」）。
// 各区块独立加载独立降级（rule 3——看板四段独立 errorCode）；30s 批次轮询。
// 消息入口=BellButton 壳层挂载（App.vue sidebar 全局复用，首页不重复挂——B22）。
// 焦虑红线：区块文案零「排名/落后/催」类词。
import { computed, onBeforeUnmount, onMounted } from "vue";
import ContinueCard from "../components/home/ContinueCard.vue";
import GameBar from "../components/home/GameBar.vue";
import StreakCard from "../components/home/StreakCard.vue";
import TodayList from "../components/home/TodayList.vue";
import { createHomeBoard } from "../services/home";

const board = createHomeBoard();
const state = board.state;

// 账簿读数（零假数据：null → 「--」）
const hitsText = computed(() => (state.streak ? `${state.streak.checks_done}` : "--"));
const streakText = computed(() =>
  state.ledger.streakDays === null ? "--" : `${state.ledger.streakDays}`,
);
const dueText = computed(() => state.ledger.nextDue || "--");

onMounted(() => {
  board.loadAll();
  void board.loadLedger();
  board.startPolling();
});
onBeforeUnmount(() => {
  board.stopPolling();
});
</script>

<template>
  <div class="home-page">
    <header class="home-head">
      <h1>今日炉次</h1>
    </header>

    <ContinueCard />

    <div class="home-grid">
      <TodayList :state="state" />
      <GameBar :state="state" />
      <StreakCard :state="state" />
    </div>

    <!-- 区块④：到期复习红点（GET /reviews?due=today 计数；点击进 /review） -->
    <RouterLink
      v-if="!state.reviewErr && state.reviewCount > 0"
      class="k-card review-badge"
      to="/review"
      data-testid="review-badge"
    >
      <span>到期复习</span>
      <span class="badge-dot">{{ state.reviewCount }}</span>
    </RouterLink>

    <!-- 锻造账簿条（UX-012；契约 §13 编排 40ms 行）：页底常驻读数，flex 收口把空腔定住 -->
    <footer class="ledger-bar metal" data-testid="ledger-bar">
      <span class="ledger-item">今日锤击 <b class="ledger-num">{{ hitsText }}</b> 次</span>
      <span class="ledger-sep" aria-hidden="true">·</span>
      <span class="ledger-item">连续 <b class="ledger-num">{{ streakText }}</b> 天</span>
      <span class="ledger-sep" aria-hidden="true">·</span>
      <span class="ledger-item">下一炉 <b class="ledger-num">{{ dueText }}</b></span>
    </footer>
  </div>
</template>

<style scoped>
.home-page {
  max-width: 760px;
  margin: 0 auto;
  padding: 8px 0 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
  /* UX-012 收口：内容短时账簿条钉在视口底（主区 padding 16px → 视口高 -32px） */
  min-height: calc(100vh - 32px);
}
.home-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.home-head h1 {
  margin: 8px 0 0;
  font-size: 20px;
  line-height: var(--leading-head);
}
.home-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.home-grid > .today-block {
  grid-column: 1 / -1;
}
.review-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: inherit;
  text-decoration: none;
  align-self: flex-start;
  border-color: var(--accent-strong);
}
.review-badge:hover {
  text-decoration: none;
  box-shadow: var(--shadow-elev-1), var(--hairline);
}
.badge-dot {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border-radius: var(--radius-full);
  min-width: 20px;
  padding: 2px 8px;
  text-align: center;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
/* 锻造账簿条（契约 §10 编排 40ms：opacity 0→1 + translateY 8px→0） */
.ledger-bar {
  margin-top: auto; /* flex 收口：内容不足时钉住视口底 */
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 16px;
  background: var(--surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  font-size: 14px;
  color: var(--text-primary);
  animation: ledger-in var(--motion-base) var(--ease-snappy) 40ms both;
}
.ledger-item {
  white-space: nowrap;
}
.ledger-num {
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--accent-strong);
}
.ledger-sep {
  color: var(--text-faint);
}
@keyframes ledger-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
/* UX-005：≤520px 两卡单列（右卡不再被压竖排） */
@media (max-width: 520px) {
  .home-grid {
    grid-template-columns: 1fr;
  }
}
</style>
