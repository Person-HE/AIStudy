<script setup lang="ts">
// 连续状态卡（T-111 区块③）：GET /records?period=day&value={today} →
// 今日 study_minutes/是否已学（中性描述文案——无催促词，无焦虑红线）。
// 走时台化：工时牌——大字分钟读数（font-num tabular），30min 阈值档切换中性状态签。
// 接口失败/空数据 → EmptyState 占位（rule 3 独立降级；零假数据）。
import EmptyState from "../common/EmptyState.vue";
import type { HomeState } from "../../services/home";

defineProps<{ state: HomeState }>();
</script>

<template>
  <!-- 呢绒 HUD 属性区：今日投入分钟（真实 records 读数；状态行中性无催促词） -->
  <section class="streak-block" data-testid="streak-block">
    <h2 class="streak-name label">今日状态</h2>
    <EmptyState v-if="state.streakErr" title="今日记录暂不可看" hint="稍后会自动重试" />
    <template v-else-if="state.streak">
      <p class="streak-min">
        已投入 <span class="min-read num">{{ state.streak.study_minutes }}</span> 分钟
      </p>
      <p class="streak-state">
        {{ state.streak.study_minutes >= 30 ? "今天已经学了一会儿" : "今天还没开始" }}
      </p>
    </template>
    <EmptyState v-else title="正在载入今日记录…" />
  </section>
</template>

<style scoped>
/* 呢绒 HUD 属性行（velvet 面料与空态反白由 Home .hud 统一处理） */
.streak-block {
  display: grid;
  gap: var(--s2);
  min-width: 0;
  border-top: 1px solid var(--guild-line);
  padding-top: var(--s3);
}

.streak-name {
  color: var(--accent);
}

.streak-min {
  margin: 0;
  font-size: var(--fs-small);
  line-height: 1.6;
  color: var(--surface);
  opacity: 0.92;
}

.min-read {
  font-weight: 700;
  font-size: 22px;
  padding: 0 var(--s1);
  color: var(--surface);
}

.streak-state {
  margin: 0;
  font: 500 var(--fs-label)/1.5 var(--mono);
  letter-spacing: 0.06em;
  color: var(--surface);
  opacity: 0.7;
}
</style>
