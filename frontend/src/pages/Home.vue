<script setup lang="ts">
// 首页 /：走时台工作台（T-111；设计文档 §4 页面级三块映射 02 信息架构）。
// 块序（§12）：mast 状态现场（身份/离线/AI 引擎三读数一行，缺位「--」）
// → workbench 今日轮系（ContinueCard + TodayList 工位卡列）
// → flowline 轮系现场（ReviewBadge 到期签条 + LedgerBar 账簿铭条 + 诊断问入口）
// → pocket 排期口袋（GameBar 等级环 + StreakCard 工时牌）。
// 七日签/日差纸带无真实端点不落位（C8 零假：不放假数据读数）。
// 各区块独立加载独立降级（rule 3）；30s 批次轮询。
// 消息入口=BellButton 壳层挂载（App.vue rail-foot 全局复用，首页不重复挂——B22）。
import { computed, onBeforeUnmount, onMounted } from "vue";
import { useSessionStore } from "../stores/session";
import ContinueCard from "../components/home/ContinueCard.vue";
import GameBar from "../components/home/GameBar.vue";
import StreakCard from "../components/home/StreakCard.vue";
import TodayList from "../components/home/TodayList.vue";
import ReviewBadge from "../components/home/ReviewBadge.vue";
import LedgerBar from "../components/home/LedgerBar.vue";
import { createHomeBoard } from "../services/home";

const session = useSessionStore();
const board = createHomeBoard();
const state = board.state;

// mast 三读数（零假数据：缺位「--」，不放假值）
const identity = computed(() =>
  session.me ? `${session.me.nickname} · Lv.${session.me.level}` : "--",
);
const offlineRead = computed(() => (session.offline ? "是" : "否"));
const engineRead = computed(() => (session.aiDegraded ? "检修中" : "正常"));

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
    <!-- mast 状态现场：身份、离线、AI 引擎三条读数一行（§4；缺位「--」） -->
    <section class="mast panel" aria-label="状态现场">
      <ul class="mast-row">
        <li class="mast-dial">
          <span class="mast-label">身份</span>
          <b class="mast-read mono">{{ identity }}</b>
        </li>
        <li class="mast-dial">
          <span class="mast-label">离线</span>
          <b class="mast-read mono">{{ offlineRead }}</b>
        </li>
        <li class="mast-dial">
          <span class="mast-label">AI 引擎</span>
          <b class="mast-read mono">{{ engineRead }}</b>
        </li>
      </ul>
    </section>

    <!-- workbench 今日轮系：续学批注条 + 今日清单工位卡列 -->
    <ContinueCard />

    <div class="workbench span-full">
      <TodayList :state="state" />
    </div>

    <!-- flowline 轮系现场：到期签条 + 账簿铭条 + 问一句（诊断问入口） -->
    <div class="flowline">
      <ReviewBadge v-if="!state.reviewErr && state.reviewCount > 0" :count="state.reviewCount" />
      <LedgerBar :hits-text="hitsText" :streak-text="streakText" :due-text="dueText" />
      <RouterLink class="btn ask-entry" to="/diagnose">问一句</RouterLink>
    </div>

    <!-- pocket 排期口袋：等级环 + 工时牌 -->
    <div class="pocket">
      <GameBar :state="state" />
      <StreakCard :state="state" />
    </div>
  </div>
</template>

<style scoped>
.home-page {
  max-width: 860px;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  /* pocket 收口：内容短时口袋区不被拉伸 */
  min-height: calc(100vh - 32px);
}

/* mast 状态现场：三读数一行（铭牌层） */
.mast {
  padding: var(--space-3) var(--space-4);
}

.mast-row {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-6);
}

.mast-dial {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
}

.mast-label {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}

.mast-read {
  font-size: var(--text-sm);
  color: var(--c-ink);
  font-weight: 700;
}

.workbench {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

/* flowline：轮系现场一行（到期签条 / 铭条 / 问一入口） */
.flowline {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.ledger-bar {
  flex: 1;
}

.ask-entry {
  flex: none;
}

/* pocket：排期口袋（≤768 单列由壳层断点控制） */
.pocket {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-3);
  align-content: start;
}

/* UX-005：≤520px 两卡单列 */
@media (max-width: 520px) {
  .pocket {
    grid-template-columns: 1fr;
  }
}
</style>
