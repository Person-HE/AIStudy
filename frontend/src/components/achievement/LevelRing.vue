<script setup lang="ts">
// 等级环 + exp 条（T-063 规则 3）：纯 SVG；exp 条宽度过渡 ≤400ms（数字滚动外仅此动效）。
// UX-007（已批准案单）：①「累计」读数并入环下 meta 行（tabular-nums）②「Lv.」与数字同排
// （单 text + tspan，废止上下两行断读）。
// 走时台化：双刻环——外圈 60 格刻度（12 主刻位）+ 内弧真实 progress（dashoffset 0.4s 过渡，
// 环形进度照 GameBar 环形刻度法）；下沿 exp 条=黄铜填充 DIN 条。
import { computed } from "vue";

const props = defineProps<{ level: number; exp: number; progress: number }>();

const R = 40;
const C = 2 * Math.PI * R;

const dashOffset = computed(() => `${C * (1 - Math.min(1, Math.max(0, props.progress)))}`);
const fill = computed(() => Math.round(Math.min(1, Math.max(0, props.progress)) * 100));

// 外圈刻度：60 格细刻、每 5 格主刻（12 点方向起顺时针）；刻度是表底装饰，
// 弧长只认真实 progress（零假：progress 缺位 → 弧停在 0 位）。
const ticks = computed(() => {
  const list: { x1: number; y1: number; x2: number; y2: number; major: boolean }[] = [];
  for (let i = 0; i < 60; i++) {
    const a = (i / 60) * 2 * Math.PI - Math.PI / 2;
    const major = i % 5 === 0;
    const r1 = major ? 42 : 43.5;
    const r2 = 46.5;
    list.push({
      x1: Number((50 + Math.cos(a) * r1).toFixed(2)),
      y1: Number((50 + Math.sin(a) * r1).toFixed(2)),
      x2: Number((50 + Math.cos(a) * r2).toFixed(2)),
      y2: Number((50 + Math.sin(a) * r2).toFixed(2)),
      major,
    });
  }
  return list;
});
</script>

<template>
  <div class="level-ring" data-testid="level-ring">
    <svg viewBox="0 0 100 100" role="img" aria-label="等级进度环">
      <circle cx="50" cy="50" r="47" class="ring-dial" />
      <line
        v-for="(t, i) in ticks"
        :key="i"
        :x1="t.x1"
        :y1="t.y1"
        :x2="t.x2"
        :y2="t.y2"
        :class="t.major ? 'tick major' : 'tick'"
      />
      <circle cx="50" cy="50" :r="R" class="ring-bg" stroke-width="6" fill="none" />
      <circle
        cx="50"
        cy="50"
        :r="R"
        class="ring-fg"
        stroke-width="6"
        fill="none"
        :stroke-dasharray="String(C)"
        :stroke-dashoffset="dashOffset"
        transform="rotate(-90 50 50)"
      />
      <text x="50" y="58" text-anchor="middle" class="ring-combo">Lv.<tspan class="ring-level">{{ level }}</tspan></text>
    </svg>
    <div class="exp-bar" data-testid="exp-bar">
      <div class="exp-fill" :style="{ width: `${fill}%` }" />
    </div>
    <p class="muted mono exp-num" data-testid="exp-number">累计 {{ Math.round(exp) }} exp</p>
  </div>
</template>

<style scoped>
.level-ring {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
}
.level-ring svg {
  width: 120px;
  height: 120px;
}
.ring-dial {
  fill: var(--c-plate);
  stroke: var(--c-hairline);
  stroke-width: 1;
}
.tick {
  stroke: var(--c-hairline);
  stroke-width: 1;
}
.tick.major {
  stroke: var(--c-mark);
}
.ring-bg {
  stroke: var(--c-surface);
}
.ring-fg {
  stroke: var(--c-primary);
  stroke-linecap: butt;
  transition: stroke-dashoffset 0.4s var(--ease-settle); /* 环形进度过渡 ≤400ms（规则 3） */
}
.ring-combo {
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: 13px;
  fill: var(--c-ink-2);
  white-space: nowrap; /* Lv. 与数字同排（UX-007 ③） */
}
.ring-level {
  font-size: 26px;
  font-weight: 700;
  fill: var(--c-ink);
}
.exp-bar {
  width: 160px;
  height: 8px;
  border-radius: var(--radius-pill);
  background: var(--c-plate);
  border: 1px solid var(--c-hairline);
  overflow: hidden;
}
.exp-fill {
  height: 100%;
  background: var(--c-primary);
  transition: width 0.4s var(--ease-settle); /* exp 条宽度过渡 ≤400ms（规则 3） */
}
.exp-num {
  margin: 0;
}
</style>
