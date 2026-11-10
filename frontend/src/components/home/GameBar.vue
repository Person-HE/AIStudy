<script setup lang="ts">
// 养成条 GameBar（T-111 区块②；frontend-design §3.1/§4）：GET /achievement →
// level/exp/progress；exp 变化时数字跳动（600ms bump，SSR 静态呈现，实机核验交互动）。
// 走时台化：等级环——SVG 双刻环（外环刻度 + 内弧真实进度），Lv 读数居中；
// exp 起 600ms 单摆一次；进度只认真实 progress（C8 零假：无数据停 0）。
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

// 等级环弧位（真实进度；零假：achieve 缺位 → 弧停 0）
const ARC_C = 2 * Math.PI * 44; // r=44 的周长
const arcDash = computed(() => `${((pct.value / 100) * ARC_C).toFixed(2)} ${ARC_C.toFixed(2)}`);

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
      <div class="ring-row">
        <svg class="level-ring" viewBox="0 0 100 100" role="img" aria-label="等级环">
          <circle cx="50" cy="50" r="46" class="ring-kerf" />
          <circle cx="50" cy="50" r="44" class="ring-track" />
          <circle cx="50" cy="50" r="44" class="ring-arc" :stroke-dasharray="arcDash" />
          <circle cx="50" cy="50" r="4" class="ring-pin" />
          <text x="50" y="55" class="ring-lv" text-anchor="middle">Lv.{{ state.achieve.level }}</text>
        </svg>
        <p class="bar-line">
          <span class="exp" :class="{ bump }" data-testid="gamebar-exp">{{ Math.round(state.achieve.exp) }} exp</span>
        </p>
      </div>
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
  gap: var(--space-2);
}

.block-head h2 {
  margin: 0;
  font-size: var(--text-md);
}

.ring-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.level-ring {
  width: 72px;
  height: 72px;
  flex: none;
}

.ring-kerf {
  fill: var(--c-plate);
  stroke: var(--c-hairline);
  stroke-width: 1;
}

.ring-track {
  fill: none;
  stroke: var(--c-surface);
  stroke-width: 5;
}

.ring-arc {
  fill: none;
  stroke: var(--c-primary);
  stroke-width: 5;
  stroke-linecap: butt;
  transform: rotate(-90deg);
  transform-origin: 50px 50px;
}

.ring-pin {
  fill: var(--c-ink-2);
}

.ring-lv {
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: 14px;
  fill: var(--c-ink);
}

.bar-line {
  margin: 0;
}

.exp {
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-md);
  color: var(--c-ink);
}

.bump {
  animation: bump-once 0.6s var(--ease-snap);
}

@keyframes bump-once {
  0% { transform: scale(1); }
  40% { transform: scale(1.14); }
  100% { transform: scale(1); }
}

.bar-track {
  height: 6px;
  border-radius: var(--radius-pill);
  background: var(--c-plate);
  border: 1px solid var(--c-hairline);
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  background: var(--c-primary);
  transition: width var(--dur-3) var(--ease-settle);
}

.bar-pct {
  margin: 0;
}
</style>
