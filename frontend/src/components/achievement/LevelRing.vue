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
    <div class="lv-row">
      <svg class="ring" viewBox="0 0 100 100" role="img" aria-label="等级进度环">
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
      </svg>
      <p class="hud__level">
        <span class="hud__lv num">Lv.{{ level }}</span>
      </p>
    </div>
    <div class="hud__xp" data-testid="exp-bar" role="img" :aria-label="`升级进度 ${fill}%`">
      <span class="hud__xp-fill" :style="{ '--xp': `${fill}%` }" />
    </div>
    <p class="exp-num num" data-testid="exp-number">累计 {{ Math.round(exp) }} exp</p>
  </div>
</template>

<style scoped>
.level-ring {
  display: grid;
  gap: var(--s3);
}

.lv-row {
  display: flex;
  align-items: center;
  gap: var(--s4);
}

/* 成长刻度盘：呢绒上的深槽底盘 + 反白刻度 + 金弧（弧长只认真实 progress） */
.ring {
  width: 88px;
  height: 88px;
  flex: 0 0 auto;
}

.ring-dial {
  fill: var(--guild-deep);
  stroke: var(--guild-line);
  stroke-width: 1;
}

.tick {
  stroke: var(--surface);
  stroke-opacity: 0.26;
  stroke-width: 1;
}

.tick.major {
  stroke: var(--surface);
  stroke-opacity: 0.55;
}

.ring-bg {
  stroke: rgba(0, 0, 0, 0.3);
}

.ring-fg {
  stroke: var(--accent);
  stroke-linecap: butt;
  transition: stroke-dashoffset var(--t-view) var(--ease-out);
}

.hud__level {
  min-width: 0;
}

.exp-num {
  font-size: var(--fs-label);
  letter-spacing: 0.08em;
  opacity: 0.78;
}
</style>
