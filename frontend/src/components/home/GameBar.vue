<script setup lang="ts">
// 养成条 GameBar（T-111 区块②；frontend-design §3.1/§4）：GET /achievement →
// level/exp/progress 横条；exp 变化时数字跳动动效（SSR 下静态呈现，实机核验交互动）。
// 失败 → EmptyState 占位（rule 3 独立降级）。
import { computed, ref, watch } from "vue";
import EmptyState from "../common/EmptyState.vue";
import type { HomeState } from "../../services/home";

const props = defineProps<{ state: HomeState }>();

const bump = ref(false); // 「涨经验跳动」节拍（@keyframes bump-once）
const lastExp = ref<number | null>(null);

const pct = computed(() => {
  const p = props.state.achieve?.progress ?? 0;
  return Math.min(100, Math.max(0, Math.round(p * 100)));
});

watch(
  () => props.state.achieve?.exp,
  (next) => {
    if (lastExp.value !== null && next !== null && next > lastExp.value) {
      bump.value = true;
      window.setTimeout(() => (bump.value = false), 600);
    }
    lastExp.value = next ?? null;
  },
);
</script>

<template>
  <section class="k-card gamebar-block" data-testid="gamebar-block">
    <header class="block-head">
      <h2>养成</h2>
    </header>
    <EmptyState v-if="state.achieveErr" title="养成数据暂不可看" hint="稍后会自动重试" />
    <template v-else-if="state.achieve">
      <p class="bar-line">
        <span class="lv">Lv.{{ state.achieve.level }}</span>
        <span class="exp" :class="{ bump }" data-testid="gamebar-exp">{{ Math.round(state.achieve.exp) }} exp</span>
      </p>
      <div class="bar-track" role="progressbar" aria-label="经验进度" :aria-valuenow="pct" aria-valuemin="0" aria-valuemax="100">
        <div class="bar-fill" :style="{ width: `${pct}%` }"></div>
      </div>
      <p class="bar-pct muted">{{ pct }}%</p>
    </template>
    <EmptyState v-else title="正在载入养成数据…" />
  </section>
</template>

<style scoped>
.gamebar-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.block-head h2 {
  margin: 0;
  font-size: 16px;
}
.bar-line {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0;
}
.lv {
  font-weight: 700;
  color: var(--accent-strong);
}
.bump {
  animation: bump-once 0.6s var(--ease-spring-ios);
}
@keyframes bump-once {
  0% { transform: scale(1); }
  40% { transform: scale(1.18); }
  100% { transform: scale(1); }
}
.bar-track {
  height: 8px;
  border-radius: var(--radius-worn);
  background: var(--bg-base);
  overflow: hidden;
}
.bar-fill {
  height: 100%;
  background: var(--accent);
  border-radius: var(--radius-worn);
  transition: width 0.3s var(--ease-standard);
}
.muted {
  margin: 0;
  color: var(--text-secondary);
  font-size: 12px;
}
</style>
