<script setup lang="ts">
// 趋势折线（T-063 规则 1）：纯 SVG 折线（无图表库）；空数据静默渲染（range 断点由 T-065 接入）。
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
      <polyline v-if="points && points.length > 0" :points="coords()" fill="none" stroke="var(--accent-strong)" stroke-width="2" />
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
}
.trend-empty {
  fill: var(--text-faint);
  font-size: 10px;
}
.trend-labels {
  display: flex;
  justify-content: space-between;
  margin: 2px 0 0;
  font-size: 12px;
}
.muted {
  color: var(--text-secondary);
}
</style>
