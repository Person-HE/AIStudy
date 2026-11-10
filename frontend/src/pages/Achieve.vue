<script setup lang="ts">
// 成就页 /achieve（T-063 规则 3/4；frontend-design §3.7）。
// 角色面板（等级环/版本 exp 条/progress）+ 三属性雷达（memory/logic/focus，纯 SVG）
// + 徽章墙（badges 字符串数组回读，未解锁灰显锁 icon；无达成进度数字——反焦虑）。
// 单人本地：无他人数据；页内零「排名/超越/第一」类文案（红线）。
import { computed, onMounted } from "vue";
import BadgeWall from "../components/achievement/BadgeWall.vue";
import LevelRing from "../components/achievement/LevelRing.vue";
import { createAchievement } from "../services/records";

const board = createAchievement();
const state = board.state;

const radar = computed(() => {
  const attrs = state.attributes ?? { focus: 0, memory: 0, logic: 0 };
  const axes = [
    { label: "memory", value: Math.min(100, Math.max(0, attrs.memory ?? 0)) },
    { label: "logic", value: Math.min(100, Math.max(0, attrs.logic ?? 0)) },
    { label: "focus", value: Math.min(100, Math.max(0, attrs.focus ?? 0)) },
  ];
  // 三角雷达：顶点 12 点方向顺时针（memory/logic/focus）
  const pts = axes.map((a, i) => {
    const angle = (-Math.PI / 2 + (i * 2 * Math.PI) / 3);
    const r = (a.value / 100) * 34;
    const cx = 50 + Math.cos(angle) * r;
    const cy = 52 + Math.sin(angle) * r;
    return `${Math.round(cx * 10) / 10},${Math.round(cy * 10) / 10}`;
  });
  return { points: pts.join(" "), axes };
});

const expText = computed(() => Math.round(state.exp));

onMounted(() => {
  board.load();
});
</script>

<template>
  <div class="achieve-page">
    <header class="page-head">
      <h1>我的成就</h1>
    </header>

    <section class="role-card k-card" data-testid="role-card">
      <LevelRing :level="state.level" :exp="state.exp" :progress="state.progress" />
      <div class="radar" data-testid="stat-radar">
        <svg viewBox="0 0 100 104" role="img" aria-label="三属性雷达">
          <circle cx="50" cy="52" r="1" fill="none" />
          <polygon points="50,18 79.6,69 20.4,69" class="radar-grid" />
          <polygon :points="radar.points" class="radar-fill" />
          <text x="50" y="14" text-anchor="middle" class="radar-label">memory {{ radar.axes[0].value }}</text>
          <text x="50" y="24" text-anchor="middle" class="radar-sub">记性</text>
          <text x="84" y="80" text-anchor="middle" class="radar-label">logic {{ radar.axes[1].value }}</text>
          <text x="84" y="90" text-anchor="middle" class="radar-sub">推理</text>
          <text x="16" y="80" text-anchor="middle" class="radar-label">focus {{ radar.axes[2].value }}</text>
          <text x="16" y="90" text-anchor="middle" class="radar-sub">专注</text>
        </svg>
      </div>
    </section>

    <BadgeWall :badges="state.badges" />
  </div>
</template>

<style scoped>
.achieve-page {
  max-width: 760px;
  margin: 0 auto;
  padding: var(--space-2) 0 var(--space-8);
}
.page-head {
  margin: var(--space-2) 0 var(--space-3);
}
.page-head h1 {
  margin: 0;
  font-size: var(--text-lg);
  line-height: 1.4;
  letter-spacing: 0.01em;
}
.role-card {
  display: flex;
  align-items: center;
  gap: var(--space-4);
  margin-bottom: var(--space-3);
  padding: var(--space-4) var(--space-6);
}
.radar {
  flex: 1;
  max-width: 260px;
}
.radar svg {
  width: 100%;
  height: auto;
  display: block;
}
.radar-grid {
  fill: none;
  stroke: var(--c-hairline);
}
.radar-fill {
  fill: rgba(149, 112, 31, 0.25);
  stroke: var(--c-primary);
}
.radar-label {
  fill: var(--c-mark);
  font-size: 8px;
}
.radar-sub {
  fill: var(--c-ink-2);
  font-size: 7px;
}
</style>
