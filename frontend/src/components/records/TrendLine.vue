<script setup lang="ts">
// 趋势折线（T-063 规则 1）：纯 SVG 折线（无图表库）；空数据静默渲染（range 断点由 T-065 接入）。
// 走时台化：走时曲线（320×120 表盘）——hairline 横基准线两道 + --c-primary 细折线一笔，
// 线型经 class 取 var（presentation attribute 不吃 var()）；首尾刻度标签 mono 口径不变。
export interface TrendPoint {
  label: string;
  value: number;
}
const props = defineProps<{ points: TrendPoint[] }>();

const W = 320;
const H = 120;
const PAD = 8;

function coords(): string {
  const pts = props.points ?? [];
  if (pts.length === 0) return "";
  const max = Math.max(1, ...pts.map((p) => p.value));
  const stepX = pts.length === 1 ? 0 : (W - PAD * 2) / (pts.length - 1);
  return pts
    .map((p, i) => {
      const x = pts.length === 1 ? W / 2 : PAD + i * stepX;
      const y = H - PAD - (p.value / max) * (H - PAD * 2);
      return `${Math.round(x)},${Math.round(y)}`;
    })
    .join(" ");
}
</script>

<template>
  <div class="trend-line">
    <svg :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="学习记录趋势">
      <line x1="0" y1="60" x2="320" y2="60" class="grid-line" />
      <line x1="0" y1="112" x2="320" y2="112" class="grid-line" />
      <polyline v-if="points && points.length > 0" :points="coords()" class="trend-poly" fill="none" />
      <text v-else x="50%" y="50%" text-anchor="middle" class="trend-empty">暂无趋势数据</text>
    </svg>
    <p v-if="points && points.length > 0" class="trend-labels muted">
      <span>{{ points[0]?.label }}</span>
      <span v-if="points.length > 1" aria-hidden="true"> … </span>
      <span>{{ points[points.length - 1]?.label }}</span>
    </p>
  </div>
</template>

<style scoped>
.trend-line svg {
  width: 100%;
  height: auto;
  display: block;
  background: var(--c-surface);
  border: 1px solid var(--c-hairline);
  border-radius: var(--radius-plate);
}
.grid-line {
  stroke: var(--c-hairline);
  stroke-width: 1;
  stroke-dasharray: 2 6;
}
.trend-poly {
  stroke: var(--c-primary);
  stroke-width: 2;
  stroke-linejoin: round;
  stroke-linecap: round;
}
.trend-empty {
  fill: var(--c-mark);
  font-family: var(--font-num);
  font-size: 12px;
}
.trend-labels {
  display: flex;
  justify-content: space-between;
  margin: var(--space-1) 0 0;
}
</style>
