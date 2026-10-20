<script setup lang="ts">
// 等级环 + exp 条（T-063 规则 3）：纯 SVG；exp 条宽度过渡 ≤400ms（数字滚动外仅此动效）。
import { computed } from "vue";

const props = defineProps<{ level: number; exp: number; progress: number }>();

const R = 40;
const C = 2 * Math.PI * R;

const dashOffset = computed(() => `${C * (1 - Math.min(1, Math.max(0, props.progress)))}`);
</script>

<template>
  <div class="level-ring" data-testid="level-ring">
    <svg viewBox="0 0 100 100" role="img" aria-label="等级进度环">
      <circle cx="50" cy="50" :r="R" class="ring-bg" stroke-width="6" fill="none" />
      <circle
        cx="50"
        cy="50"
        :r="R"
        class="ring-fg"
        stroke-width="6"
        fill="none"
        stroke-linecap="round"
        :stroke-dasharray="String(C)"
        :stroke-dashoffset="dashOffset"
        transform="rotate(-90 50 50)"
      />
      <text x="50" y="44" text-anchor="middle" class="ring-label">Lv.</text>
      <text x="50" y="66" text-anchor="middle" class="ring-level">{{ level }}</text>
    </svg>
    <div class="exp-bar" data-testid="exp-bar">
      <div class="exp-fill" :style="{ width: `${Math.round(Math.min(1, Math.max(0, progress)) * 100)}%` }" />
    </div>
    <p class="muted exp-num" data-testid="exp-number">{{ Math.round(exp) }} exp</p>
  </div>
</template>

<style scoped>
.level-ring {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.level-ring svg {
  width: 120px;
  height: 120px;
}
.ring-bg {
  stroke: var(--color-border);
}
.ring-fg {
  stroke: var(--color-badge);
  transition: stroke-dashoffset 0.4s ease; /* 环形进度过渡 ≤400ms（规则 3） */
}
.ring-label {
  font-size: 12px;
  fill: #8c8c8c;
}
.ring-level {
  font-size: 26px;
  font-weight: 700;
  fill: var(--color-text);
}
.exp-bar {
  width: 160px;
  height: 8px;
  border-radius: 4px;
  background: var(--color-neutral);
  overflow: hidden;
}
.exp-fill {
  height: 100%;
  background: var(--color-badge);
  transition: width 0.4s ease; /* exp 条宽度过渡 ≤400ms（规则 3） */
}
.exp-num {
  margin: 0;
  font-size: 12px;
}
.muted {
  color: #8c8c8c;
}
</style>
