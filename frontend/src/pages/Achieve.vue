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
      <p class="label page-kicker">GUILD RECORDS · 公会档案</p>
      <h1 class="block-title">我的成就</h1>
    </header>

    <div class="achieve-grid">
      <!-- 主块：呢绒角色状态板（COMP-03）：Lv 大读数 + XP 条真实百分比 + 三属性真实数值 -->
      <section class="hud" data-testid="role-card" aria-label="角色状态">
        <p class="hud__name label">冒险者</p>
        <LevelRing :level="state.level" :exp="state.exp" :progress="state.progress" />
        <dl class="hud__attrs" data-testid="stat-radar" aria-label="三属性雷达">
          <div class="attr" :aria-label="`memory ${radar.axes[0].value}`">
            <dt>memory <span class="attr__zh">记性</span></dt>
            <dd class="num">{{ radar.axes[0].value }}</dd>
            <span class="attr__bar" :style="{ '--v': `${radar.axes[0].value}%` }" aria-hidden="true"></span>
          </div>
          <div class="attr" :aria-label="`logic ${radar.axes[1].value}`">
            <dt>logic <span class="attr__zh">推理</span></dt>
            <dd class="num">{{ radar.axes[1].value }}</dd>
            <span class="attr__bar" :style="{ '--v': `${radar.axes[1].value}%` }" aria-hidden="true"></span>
          </div>
          <div class="attr" :aria-label="`focus ${radar.axes[2].value}`">
            <dt>focus <span class="attr__zh">专注</span></dt>
            <dd class="num">{{ radar.axes[2].value }}</dd>
            <span class="attr__bar" :style="{ '--v': `${radar.axes[2].value}%` }" aria-hidden="true"></span>
          </div>
        </dl>
      </section>

      <!-- 次块：蜡封徽章墙（未获得 = is-empty 虚线空章，形状编码；不显示达成进度数字） -->
      <section class="wall-block" aria-label="徽章墙">
        <p class="label wall-kicker">BADGE WALL · 徽章墙</p>
        <BadgeWall :badges="state.badges" />
      </section>
    </div>
  </div>
</template>

<style scoped>
.achieve-page {
  display: flex;
  flex-direction: column;
  gap: var(--s4);
}

.page-head {
  padding-bottom: var(--s3);
  border-bottom: 1px solid var(--hairline);
}

.page-kicker {
  margin: 0 0 var(--s2);
}

/* 非对称 5/7：主块=呢绒状态板（视觉重心），次块=徽章墙；≤900 单列重排 HUD→徽章墙 */
.achieve-grid {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  gap: var(--s4);
  align-items: start;
}

/* 呢绒上的名牌：金（参照 hud__name，mono 小字） */
.hud__name {
  color: var(--accent);
}

/* 三维一排（属性条共用 .attr__bar，--v 传真实 0-100 值，零值=空槽） */
.hud__attrs {
  grid-template-columns: repeat(3, 1fr);
  gap: var(--s3);
}

.attr__zh {
  margin-left: var(--s1);
  letter-spacing: 0.08em;
  opacity: 0.7;
}

.wall-block {
  display: grid;
  gap: var(--s3);
}

.wall-kicker {
  margin: 0;
}

@media (max-width: 900px) {
  .achieve-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 520px) {
  .hud__attrs {
    grid-template-columns: 1fr;
  }
}
</style>
