<script setup lang="ts">
// 首页 /：督学驾驶舱（T-111；frontend-design §3.1）。
// 组装四区块（TodayList/GameBar/StreakCard 复用子组件；ReviewBadge 内联） +
// 「继续上次学习」CTA（ContinueCard，AC-002-2）。
// 各区块独立加载独立降级（rule 3——看板四段独立 errorCode）；30s 批次轮询。
// 消息入口=BellButton 壳层挂载（App.vue sidebar 全局复用，首页不重复挂——B22）。
// 焦虑红线：区块文案零「排名/落后/催」类词。
import { onBeforeUnmount, onMounted } from "vue";
import ContinueCard from "../components/home/ContinueCard.vue";
import GameBar from "../components/home/GameBar.vue";
import StreakCard from "../components/home/StreakCard.vue";
import TodayList from "../components/home/TodayList.vue";
import { createHomeBoard } from "../services/home";

const board = createHomeBoard();
const state = board.state;

onMounted(() => {
  board.loadAll();
  board.startPolling();
});
onBeforeUnmount(() => {
  board.stopPolling();
});
</script>

<template>
  <div class="home-page">
    <header class="home-head">
      <h1>我的学习台</h1>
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
  </div>
</template>

<style scoped>
.home-page {
  max-width: 760px;
  margin: 0 auto;
  padding: 8px 0 40px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.home-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.home-head h1 {
  margin: 8px 0 0;
  font-size: 20px;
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
  border-color: var(--color-accent);
}
.badge-dot {
  background: var(--color-accent);
  color: #fff;
  border-radius: 999px;
  min-width: 20px;
  padding: 2px 8px;
  text-align: center;
  font-size: 12px;
}
</style>
