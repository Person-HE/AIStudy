<script setup lang="ts">
// 趋势折线（T-063 规则 1）：纯 SVG 折线（无图表库）；空数据静默渲染（range 断点由 T-065 接入）。
// 公会化：轨迹图——hairline 网格/坐标轴 + --accent-deep 一笔折线 + 数据点空心/实心圆
// （形状编码：有值=实心金，零值=空心墨环），点位直接取 coords() 输出，不虚构数据；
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
      <line x1="0" y1="112" x2="320" y2="112" class="axis-line" />
      <g v-if="points && points.length > 0" aria-hidden="true">
        <circle
          v-for="(xy, i) in coords().split(' ')"
          :key="i"
          :cx="xy.split(',')[0]"
          :cy="xy.split(',')[1]"
          r="3"
          :class="(points[i]?.value ?? 0) > 0 ? 'dot is-hit' : 'dot is-zero'"
        />
      </g>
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
/* 轨迹图纸面由外层 .panel 提供，SVG 本体无框 */
.trend-line svg {
  width: 100%;
  height: auto;
  display: block;
}
.grid-line {
  stroke: var(--hairline);
  stroke-width: 1;
  stroke-dasharray: 2 6;
}
.axis-line {
  stroke: var(--line);
  stroke-width: 1;
}
.trend-poly {
  stroke: var(--accent-deep);
  stroke-width: 2;
  stroke-linejoin: round;
  stroke-linecap: round;
}
/* 形状编码：有值=实心金点；零值=空心墨环（空心填充纸面以断开折线） */
.dot {
  fill: var(--surface);
  stroke: var(--ink);
  stroke-width: 1.5;
}
.dot.is-hit {
  fill: var(--accent-deep);
  stroke: var(--accent-deep);
}
.trend-empty {
  fill: var(--muted);
  font-family: var(--mono);
  font-size: 12px;
}
.trend-labels {
  display: flex;
  justify-content: space-between;
  margin: var(--s1) 0 0;
}
</style>
