<script setup lang="ts">
// 首页 /：走时台工作台（T-111；设计文档 §4 页面级三块映射 02 信息架构）。
// 块序（§12）：mast 状态现场（身份/离线/AI 引擎三读数一行，缺位「--」）
// → workbench 今日轮系（ContinueCard + TodayList 工位卡列）
// → flowline 轮系现场（ReviewBadge 到期签条 + LedgerBar 账簿铭条 + 诊断问入口）
// → pocket 排期口袋（GameBar 等级环 + StreakCard 工时牌）。
// 七日签/日差纸带无真实端点不落位（C8 零假：不放假数据读数）。
// 各区块独立加载独立降级（rule 3）；30s 批次轮询。
// 消息入口=BellButton 壳层挂载（App.vue rail-foot 全局复用，首页不重复挂——B22）。
import { computed, onBeforeUnmount, onMounted } from "vue";
import { useSessionStore } from "../stores/session";
import ContinueCard from "../components/home/ContinueCard.vue";
import GameBar from "../components/home/GameBar.vue";
import StreakCard from "../components/home/StreakCard.vue";
import TodayList from "../components/home/TodayList.vue";
import ReviewBadge from "../components/home/ReviewBadge.vue";
import LedgerBar from "../components/home/LedgerBar.vue";
import { createHomeBoard } from "../services/home";

const session = useSessionStore();
const board = createHomeBoard();
const state = board.state;

// mast 三读数（零假数据：缺位「--」，不放假值）
const identity = computed(() =>
  session.me ? `${session.me.nickname} · Lv.${session.me.level}` : "--",
);
const offlineRead = computed(() => (session.offline ? "是" : "否"));
const engineRead = computed(() => (session.aiDegraded ? "检修中" : "正常"));

// 账簿读数（零假数据：null → 「--」）
const hitsText = computed(() => (state.streak ? `${state.streak.checks_done}` : "--"));
const streakText = computed(() =>
  state.ledger.streakDays === null ? "--" : `${state.ledger.streakDays}`,
);
const dueText = computed(() => state.ledger.nextDue || "--");

onMounted(() => {
  board.loadAll();
  void board.loadLedger();
  board.startPolling();
});
onBeforeUnmount(() => {
  board.stopPolling();
});
</script>

<template>
  <div class="home-page">
    <!-- mast 状态现场：顶部带下一行 mono 读数条（身份/离线/AI 引擎；缺位「--」零假） -->
    <header class="home-mast" aria-label="状态现场">
      <span class="mast-dial">
        <span class="label">身份</span>
        <b class="mast-read">{{ identity }}</b>
      </span>
      <span class="mast-dial">
        <span class="label">离线</span>
        <b class="mast-read">{{ offlineRead }}</b>
      </span>
      <span class="mast-dial">
        <span class="label">AI 引擎</span>
        <b class="mast-read">{{ engineRead }}</b>
      </span>
    </header>

    <!-- 大厅=空间任务地图（设计纲领草图 A）：主块羊皮纸地图 ≥52vh（全宽）→
         次块 呢绒 HUD（2fr）+ 执事对话框（1fr，向上叠压 -24px）；≤900 单列重排 地图→HUD→执事 -->
    <div class="hall">
      <!-- 主块：羊皮纸委托地图（radial 光源左上 + 1px line 边框 + r-media 圆角）；
           今日点位=地图节点（TodayList），ReviewBadge=到期委托旗标 -->
      <section class="map" aria-label="今日委托地图">
        <svg class="map__roads" viewBox="0 0 1200 620" preserveAspectRatio="none" aria-hidden="true">
          <path class="map__coast" d="M 0 90 C 180 40, 320 110, 470 70 S 780 20, 950 90 S 1120 60, 1200 100" />
          <path class="map__coast" d="M 0 580 C 240 620, 480 560, 760 600 S 1050 570, 1200 610" />
          <path
            class="map__trail"
            d="M 96 484 C 150 452, 190 400, 228 360 S 330 440, 372 409 S 462 300, 516 260 S 610 340, 672 310 S 762 210, 816 174 S 906 255, 960 223 S 1042 150, 1080 112 S 1012 56, 960 74 S 830 130, 768 99 S 622 34, 552 62 S 422 130, 336 99"
          />
        </svg>
        <ReviewBadge
          v-if="!state.reviewErr && state.reviewCount > 0"
          :count="state.reviewCount"
          class="map__flag"
        />
        <TodayList :state="state" />
        <!-- 图例：节点状态靠形状（实心=已掌握／金环=当前位置／虚线=未学） -->
        <p class="map__legend label" aria-hidden="true">
          <span class="lg lg--seal">已掌握</span>
          <span class="lg lg--gold">当前位置</span>
          <span class="lg lg--hollow">未学</span>
        </p>
      </section>

      <!-- 次块：呢绒 HUD（.hud）——等级/经验/进度/三维（全来自 board.state.achieve）+ 今日投入 -->
      <aside class="hud" aria-label="角色状态">
        <GameBar :state="state" />
        <StreakCard :state="state" />
      </aside>

      <!-- 执事对话框（.steward）：蜡封「执」章 + 全量台词 + 续学 CTA/问一句 + 账簿读数 -->
      <aside class="steward" aria-label="执事（AI 老师）发言">
        <span class="steward__seal" aria-hidden="true">执</span>
        <p class="steward__text">冒险者，今日委托已钉上地图。走完一格，就回来盖一枚章。</p>
        <div class="steward__opts" role="group" aria-label="回应执事">
          <ContinueCard />
          <RouterLink class="btn ask-entry" to="/diagnose">问一句</RouterLink>
        </div>
        <LedgerBar :hits-text="hitsText" :streak-text="streakText" :due-text="dueText" />
      </aside>
    </div>
  </div>
</template>

<style scoped>
/* 大厅映射（设计纲领草图 A）：首页不是仪表盘，是空间任务地图。
   主块=羊皮纸地图（≥52vh 全宽）；次块=呢绒 HUD（2fr）+ 执事对话框（1fr）非对称。 */
.home-page {
  display: flex;
  flex-direction: column;
  gap: var(--s4);
}

/* mast：顶部带下一行 mono 读数条 */
.home-mast {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--s2) var(--s6);
  padding: var(--s1) 0 var(--s3);
  border-bottom: 1px solid var(--hairline);
  font: 500 var(--fs-small)/1.4 var(--mono);
  letter-spacing: 0.04em;
}

.mast-dial {
  display: inline-flex;
  align-items: baseline;
  gap: var(--s2);
  white-space: nowrap;
}

.mast-read {
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
}

/* 大厅网格：主块全宽跨两列，次块 2fr/1fr 非对称 */
.hall {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(300px, 1fr);
  gap: var(--s4);
  align-items: start;
}

/* 主块：羊皮纸地图（唯一光源左上 + 1px line 边框 + r-media 圆角） */
.map {
  grid-column: 1 / -1;
  grid-row: 1;
  position: relative;
  min-height: max(440px, 52vh);
  display: grid;
  background:
    radial-gradient(120% 90% at 12% 0%, rgba(255, 250, 236, 0.55), transparent 58%),
    radial-gradient(80% 70% at 100% 100%, rgba(120, 95, 55, 0.1), transparent 60%),
    var(--bg);
  border: 1px solid var(--line);
  border-radius: var(--r-media);
  box-shadow: var(--shadow-1);
  overflow: hidden;
}

/* 地面装饰：委托虚线路径 + 海岸线（与 TodayList 节点 --x/--y 同一 1200×620 坐标系） */
.map__roads {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.map__coast {
  fill: none;
  stroke: var(--ink);
  stroke-opacity: 0.16;
  stroke-width: 1.5;
}

.map__trail {
  fill: none;
  stroke: var(--ink);
  stroke-opacity: 0.38;
  stroke-width: 2.5;
  stroke-dasharray: 9 7;
}

/* 到期委托旗标（ReviewBadge）：地图右上 */
.map > .map__flag {
  position: absolute;
  top: var(--s4);
  right: var(--s4);
  z-index: 3;
}

/* 图例：节点状态靠形状区分（去掉颜色结构仍成立） */
.map__legend {
  position: absolute;
  left: 50%;
  bottom: var(--s4);
  translate: -50% 0;
  z-index: 2;
  display: flex;
  gap: var(--s4);
  white-space: nowrap;
}

.lg {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.lg::before {
  content: "";
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 2px solid var(--ink);
  background: transparent;
}

.lg--seal::before {
  background: var(--seal);
  border-color: var(--seal);
}

.lg--gold::before {
  width: 9px;
  height: 9px;
  border: 3px solid var(--accent);
}

.lg--hollow::before {
  border-style: dashed;
}

/* 次块：呢绒 HUD（左）+ 执事对话框（右，向上叠压 -24px，方向统一） */
.hud {
  grid-column: 1;
  grid-row: 2;
}

.steward {
  grid-column: 2;
  grid-row: 2;
  margin-top: calc(var(--s4) * -1);
  z-index: 2;
}

.ask-entry {
  flex: none;
}

/* 呢绒上的空态反白：EmptyState 结构不动，只翻色保可读 */
.hud :deep(.empty-state) {
  padding: var(--s3) var(--s2);
}

.hud :deep(.empty-state .title),
.hud :deep(.empty-state .hint) {
  color: var(--surface);
}

.hud :deep(.empty-state .hint) {
  opacity: 0.75;
}

.hud :deep(.empty-state .art) {
  background: rgba(0, 0, 0, 0.25);
  border-color: var(--guild-line);
  box-shadow: none;
}

.hud :deep(.empty-state .seat-dash),
.hud :deep(.empty-state .seat-line),
.hud :deep(.empty-state .seat-ground) {
  stroke: var(--guild-line);
}

.hud :deep(.empty-state .seat-hole) {
  fill: transparent;
}

.hud :deep(.empty-state .seat-pin) {
  fill: rgba(0, 0, 0, 0.25);
  stroke: var(--guild-line);
}

/* ≤900 单列重排：地图→HUD→执事（非缩放） */
@media (max-width: 900px) {
  .hall {
    grid-template-columns: 1fr;
  }

  .map {
    grid-column: 1;
    grid-row: 1;
    min-height: 430px;
  }

  .hud {
    grid-column: 1;
    grid-row: 2;
  }

  .steward {
    grid-column: 1;
    grid-row: 3;
    margin-top: calc(var(--s2) * -1);
  }

  .map__legend {
    gap: var(--s3);
  }
}
</style>
