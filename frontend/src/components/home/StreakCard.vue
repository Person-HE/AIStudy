<script setup lang="ts">
// 连续状态卡（T-111 区块③）：GET /records?period=day&value={today} →
// 今日 study_minutes/是否已学（中性描述文案——无催促词，无焦虑红线）。
// 接口失败/空数据 → EmptyState 占位（rule 3 独立降级；零假数据）。
import EmptyState from "../common/EmptyState.vue";
import type { HomeState } from "../../services/home";

defineProps<{ state: HomeState }>();
</script>

<template>
  <section class="k-card streak-block" data-testid="streak-block">
    <header class="block-head">
      <h2>今日状态</h2>
    </header>
    <EmptyState v-if="state.streakErr" title="今日记录暂不可看" hint="稍后会自动重试" />
    <template v-else-if="state.streak">
      <p class="streak-min">
        已投入 <span class="num">{{ state.streak.study_minutes }}</span> 分钟
      </p>
      <p class="streak-state">
        {{ state.streak.study_minutes >= 30 ? "今天已经学了一会儿" : "今天还没开始" }}
      </p>
    </template>
    <EmptyState v-else title="正在载入今日记录…" />
  </section>
</template>

<style scoped>
.streak-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.block-head h2 {
  margin: 0;
  font-size: 16px;
}
.streak-min,
.streak-state {
  margin: 0;
}
.num {
  font-size: 22px;
  font-weight: 700;
}
.streak-state {
  color: var(--color-text-secondary, #666);
  font-size: 13px;
}
</style>
