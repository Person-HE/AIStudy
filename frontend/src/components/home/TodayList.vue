<script setup lang="ts">
// 今日清单区块（T-111 区块①；frontend-design §3.1）：GET /today 点位卡片
// （标题/估时/状态chip），锚点原生 click 进 /learn/{lp_id}（COMP-02 工位卡，AC-002-1）。
// 走时台化：工位牌列——surface 牌面 + 状态签条字面量 armed；today 清单不放光程
// （ plans 契约体无 mastery 读数，ForgedCard sweep 停 0 不编数字，C8 零假）。
// 空态分流（§3.1）：无任何目标 → 主 CTA「开始诊断」跳 /diagnose；
// 有目标但今日无点位 → 「生成计划」跳 /plan；加载/接口失败 → EmptyState 占位（不白屏）。
import { onBeforeUnmount, onMounted, ref, watch, nextTick } from "vue";
import { useRouter } from "vue-router";
import EmptyState from "../common/EmptyState.vue";
import ForgedCard from "../common/ForgedCard.vue";
import type { HomeState } from "../../services/home";

const props = defineProps<{ state: HomeState }>();

const router = useRouter();

function openPoint(to: string): void {
  void router.push(to);
}

/* ---- 地图节点内容驱动布局（非写死坐标）----
   卡片高度随标题行数（1~4 行）与状态签条变化，固定 nth-child 百分比坐标会互相挤压
   重叠（实测 6 对相交）。改为：路径锚点作初置 → 实测各节点自然尺寸 → 贪心推开到
   互不相交且不出容器。触发：数据变化 / 窗口缩放 / 容器尺寸变化 / 字体加载完成。 */
const mapEl = ref<HTMLOListElement | null>(null);

/** 路径锚点（自左下向右上推进，与地图 .map__trail 走向一致；仅作初值，最终以实测避让为准） */
const ANCHORS: ReadonlyArray<readonly [number, number]> = [
  [0.08, 0.78], [0.19, 0.58], [0.31, 0.66], [0.43, 0.42],
  [0.56, 0.5], [0.68, 0.28], [0.8, 0.36], [0.9, 0.18],
  [0.8, 0.12], [0.64, 0.16], [0.46, 0.1], [0.28, 0.16],
];

const NODE_PAD = 14; // 节点间最小呼吸间隙（px，含"贴脸"余量）
const STEP_X = 24; // 碰撞推开步长
const STEP_Y = 20;
const MAX_STEP = 24; // 最多搜索步数（超出则保持锚点，宁可紧凑不裁切内容）

function layoutNodes(): void {
  const ol = mapEl.value;
  if (!ol) return;
  const items = Array.from(ol.querySelectorAll<HTMLElement>(".map-node"));
  if (items.length === 0) return;
  const W = ol.clientWidth;
  const H = ol.clientHeight;
  if (!W || !H) return;

  // 1. 实测自然尺寸（max-width 约束下由标题行数决定）
  const sizes = items.map((el) => ({ w: el.offsetWidth, h: el.offsetHeight }));

  const clamp = (v: number, half: number, span: number): number =>
    Math.min(Math.max(v, half + 6), span - half - 6);

  const placed: Array<{ x: number; y: number; w: number; h: number }> = [];

  items.forEach((el, i) => {
    const [ax, ay] = ANCHORS[i % ANCHORS.length];
    const s = sizes[i];
    let cx = clamp(ax * W, s.w / 2, W);
    let cy = clamp(ay * H, s.h / 2, H);

    const hits = (x: number, y: number): boolean =>
      placed.some(
        (p) =>
          Math.abs(x - p.x) < (s.w + p.w) / 2 + NODE_PAD &&
          Math.abs(y - p.y) < (s.h + p.h) / 2 + NODE_PAD,
      );

    if (hits(cx, cy)) {
      // 优先纵向推开（保持路径横向推进感），再对角、最后横向
      const dirs: ReadonlyArray<readonly [number, number]> = [
        [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1], [1, 0], [-1, 0],
      ];
      search: for (let step = 1; step <= MAX_STEP; step++) {
        for (const [dx, dy] of dirs) {
          const nx = clamp(cx + dx * step * STEP_X, s.w / 2, W);
          const ny = clamp(cy + dy * step * STEP_Y, s.h / 2, H);
          if (!hits(nx, ny)) {
            cx = nx;
            cy = ny;
            break search;
          }
        }
      }
    }

    placed.push({ x: cx, y: cy, w: s.w, h: s.h });
    el.style.left = `${Math.round(cx)}px`;
    el.style.top = `${Math.round(cy)}px`;
  });
}

function scheduleLayout(): void {
  void nextTick(() => requestAnimationFrame(layoutNodes));
}

let ro: ResizeObserver | null = null;

onMounted(() => {
  scheduleLayout();
  window.addEventListener("resize", scheduleLayout);
  if (typeof ResizeObserver !== "undefined") {
    ro = new ResizeObserver(scheduleLayout);
    if (mapEl.value) ro.observe(mapEl.value);
  }
  // 字体加载完成后卡片尺寸可能变化，补一次布局
  if (typeof document !== "undefined" && "fonts" in document) {
    void document.fonts.ready.then(scheduleLayout);
  }
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", scheduleLayout);
  ro?.disconnect();
});

// 数据变化（点位增删/状态签条换行变化）→ 重排
watch(
  () => props.state.today,
  () => scheduleLayout(),
  { deep: true },
);
</script>

<template>
  <!-- 地图内容层：铺满羊皮纸地图（Home .map 的唯一流内子项），今日点位=地图节点 -->
  <section class="today-block" data-testid="today-block">
    <header class="today-head">
      <span class="today-kicker label">TODAY'S QUEST BOARD · 今日委托</span>
      <h2 class="today-title">今日清单</h2>
    </header>

    <!-- 失败降级（rule 3）：单区块占位 -->
    <EmptyState v-if="state.todayErr" title="今日清单暂不可看" hint="稍后会自动重试" />

    <template v-else-if="state.today">
      <template v-if="state.today.items.length > 0">
        <!-- 地图节点：状态形状=已掌握实心 seal／当前金环 accent／未学虚线空心；点击进 /learn/{lp_id} -->
        <ol ref="mapEl" class="map-nodes" aria-label="今日点位链">
          <template v-for="item in state.today.items" :key="item.checklist_item_id">
            <li
              v-for="p in item.points"
              :key="p.lp_id"
              class="map-node"
              :class="
                p.status === '已掌握'
                  ? 'node-done'
                  : p.status === '学习中' || p.status === '待检' || p.status === '检中'
                    ? 'node-now'
                    : p.status === '需复习'
                      ? 'node-review'
                      : 'node-todo'
              "
            >
              <ForgedCard
                :to="`/learn/${p.lp_id}`"
                :title="p.title"
                :est-minutes="p.est_minutes"
                :status="p.status"
                testid="today-point"
                @open="openPoint"
              />
            </li>
          </template>
        </ol>
      </template>
      <EmptyState v-else-if="state.today.goals.length === 0" title="还没有学习目标">
        <RouterLink class="k-btn primary" to="/diagnose">开始诊断</RouterLink>
      </EmptyState>
      <EmptyState v-else title="今日暂无点位">
        <RouterLink class="k-btn primary" to="/plan">生成计划</RouterLink>
      </EmptyState>
    </template>

    <EmptyState v-else title="正在载入今日清单…" />
  </section>
</template>

<style scoped>
/* 地图内容层：纵向排题头，节点层绝对定位成地图点位（坐标与 Home .map__trail 对齐） */
.today-block {
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  padding: var(--s5) var(--s6) var(--s6);
  min-width: 0;
}

.today-head {
  display: grid;
  gap: var(--s2);
  max-width: 60%;
}

.today-kicker {
  color: var(--accent-deep);
}

.today-title {
  font: 900 clamp(20px, 2.2vw, 30px) / 1.25 var(--display);
  letter-spacing: -0.01em;
}

/* 空态/加载态：在地图留白中居中（既有 EmptyState 占位） */
.today-block > .empty-state {
  flex: 1;
  justify-content: center;
}

/* ---- 地图节点（委托单入口）---- */
.map-nodes {
  position: absolute;
  inset: 0;
  z-index: 2;
  list-style: none;
  margin: 0;
  padding: 0;
}

.map-node {
  position: absolute;
  left: var(--x, 50%);
  top: var(--y, 50%);
  transform: translate(-50%, -50%);
  display: grid;
  justify-items: center;
  gap: var(--s1);
  padding: 6px;
  max-width: 150px;
}

/* 节点状态形状：已掌握实心 seal／当前金环 accent／未学虚线空心／需复习虚线 warn */
.map-node::before {
  content: "";
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid var(--ink);
  background: transparent;
  transition: transform var(--t-fast) var(--ease-out);
}

.node-done::before {
  background: var(--seal);
  border-color: var(--seal);
  box-shadow: 0 0 0 3px rgba(168, 51, 31, 0.18);
}

.node-now::before {
  width: 20px;
  height: 20px;
  border: 3px solid var(--accent);
  box-shadow: 0 0 0 4px rgba(192, 143, 46, 0.28);
}

.node-todo::before {
  border-style: dashed;
}

.node-review::before {
  border-style: dashed;
  border-color: var(--warn);
}

.map-node:hover::before {
  transform: scale(1.25);
}

/* 点位坐标（沿委托路径自左下向右上推进；px 坐标 = pct × (12, 6.2)） */
.map-node:nth-child(1) { --x: 8%; --y: 78%; }
.map-node:nth-child(2) { --x: 19%; --y: 58%; }
.map-node:nth-child(3) { --x: 31%; --y: 66%; }
.map-node:nth-child(4) { --x: 43%; --y: 42%; }
.map-node:nth-child(5) { --x: 56%; --y: 50%; }
.map-node:nth-child(6) { --x: 68%; --y: 28%; }
.map-node:nth-child(7) { --x: 80%; --y: 36%; }
.map-node:nth-child(8) { --x: 90%; --y: 18%; }
.map-node:nth-child(9) { --x: 80%; --y: 12%; }
.map-node:nth-child(10) { --x: 64%; --y: 16%; }
.map-node:nth-child(11) { --x: 46%; --y: 10%; }
.map-node:nth-child(12) { --x: 28%; --y: 16%; }
.map-node:nth-child(n + 13) { --x: 50%; --y: 50%; }

/* ForgedCard → 节点路牌：去卡框（锚点击/焦点行为不动） */
.map-nodes :deep(.forged-card) {
  display: grid;
  justify-items: center;
  gap: var(--s1);
  padding: 0;
  text-align: center;
}

.map-nodes :deep(.forged-card:hover) {
  transform: none;
  box-shadow: none;
}

.map-nodes :deep(.card-title) {
  font: 700 12px/1.4 var(--display);
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  padding: 4px 10px;
  box-shadow: 0 1px 0 rgba(34, 26, 14, 0.1);
}

.node-now :deep(.card-title) {
  border-color: var(--accent-deep);
  box-shadow: 0 0 0 1px var(--accent-deep), 0 2px 6px rgba(34, 26, 14, 0.12);
}

.map-nodes :deep(.plate-meta) {
  justify-content: center;
  flex-wrap: wrap;
  gap: var(--s1) var(--s2);
}

.map-nodes :deep(.card-est) {
  padding: 0;
  border: 0;
  background: transparent;
  line-height: 1.6;
}

.map-nodes :deep(.estado-chip) {
  font-size: var(--fs-label);
  line-height: 1.6;
  padding: 0 var(--s1);
  border-radius: var(--r-control);
}

@media (max-width: 900px) {
  .today-block {
    padding: var(--s4);
  }

  .today-head {
    max-width: 100%;
  }
}

@media (max-width: 640px) {
  .map-node {
    max-width: 112px;
  }

  .map-nodes :deep(.card-title) {
    font-size: 10px;
    padding: 3px 8px;
  }
}
</style>
