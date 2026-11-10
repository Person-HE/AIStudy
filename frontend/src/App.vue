<script setup lang="ts">
// 应用壳（T-010）：走时台夹板导航（COMP-01，05-设计文档 §8/§12）+ 通知铃铛位 + <router-view>。
// T-012：全局反馈件保持挂载——OfflineBanner/ErrorBanner（顶部细条）、EmptyState（各页自组）、
// ToastHost（右上 3s 同码去重）。反馈逻辑在组件/services 内，壳层不自持。
// COMP-01 定轴（§8 C2/C10）：rail 上 pointermove 按每站中心距离连续给 --spoke-deg
// （max(0, 72*(1-dist/220)))；touch 指针不参与（基线 app.js 同参）；pointerleave/pointercancel
// 全部回轴 0deg（--ease-settle 240ms 收束，≤400ms 达 0deg）。读数常显（C5），失败位「--」（C8 零假）。
// 废止旧实现：去掉挂杆拖窗（drag-to-route）；导航回归原生 click 路由 + 键盘焦点（↑↓ 移焦）。
import { onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { RouterLink, RouterView, useRoute, useRouter } from "vue-router";
import ErrorBanner from "./components/common/ErrorBanner.vue";
import OfflineBanner from "./components/common/OfflineBanner.vue";
import ToastHost from "./components/common/ToastHost.vue";
import BellButton from "./components/notification/BellButton.vue";
import FocusToast from "./components/monitoring/FocusToast.vue";
import FocusOverlay from "./components/monitoring/FocusOverlay.vue";
import RecallPanel from "./components/monitoring/RecallPanel.vue";
import { NAV_ITEMS } from "./router";
import { useSessionStore } from "./stores/session";
import { apiGet } from "./services/api";
import { installGaugeTicker, setGaugeTarget } from "./components/common/gauge";
import type { TodayOut } from "./services/plans";
import { periodValue } from "./services/records";
import { reportFocusOverlayDismiss } from "./services/watchdog";

const session = useSessionStore();
const route = useRoute();
const router = useRouter();

// T-085/T-086：介入 overlay 的「玩个小游戏」→ RecallPanel（消费 focus 响应 game 字段）
const overlayPlaying = ref(false);

// ------------------------------------------------------------------ #
// COMP-01 定轴状态（每站 --spoke-deg 由指针距离派生；状态只落在站点元素上）
// ------------------------------------------------------------------ #
const stationEls = ref<HTMLElement[]>([]);
const railEl = ref<HTMLElement | null>(null);

function setStation(el: unknown, i: number): void {
  if (el) stationEls.value[i] = el as HTMLElement;
}

function spinSpokes(clientY: number | null): void {
  for (const li of stationEls.value) {
    if (!li) continue;
    let deg = 0;
    if (clientY !== null) {
      const box = li.getBoundingClientRect();
      const mid = box.top + box.height / 2;
      const dist = Math.abs(clientY - mid);
      deg = Math.max(0, 72 * (1 - dist / 220)); // 基线 app.js 同参
    }
    li.style.setProperty("--spoke-deg", `${deg.toFixed(1)}deg`);
  }
}

function onRailMove(e: PointerEvent): void {
  if (e.pointerType === "touch") return; // 触摸指针不参与定轴（C1）
  spinSpokes(e.clientY);
}

function onRailLeave(): void {
  spinSpokes(null); // 离开/取消 → 全站回轴 0deg（--ease-settle 收束 ≤400ms，C10）
}

function isActive(name: string): boolean {
  if (route.name === name) return true;
  // 库详情挂在知识库站下（前缀路由的具名等价）
  return name === "knowledge" && route.name === "knowledge-detail";
}

// 键盘：↑↓ 在站点链接间移焦（Enter 默认交由链接提交路由）
function onRailKeydown(e: KeyboardEvent): void {
  const links = stationEls.value.map((li) => li.querySelector("a") as HTMLAnchorElement | null).filter(Boolean);
  if (links.length === 0) return;
  const active = document.activeElement as HTMLAnchorElement | null;
  const idx = links.findIndex((a) => a === active);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const next = e.key === "ArrowDown" ? Math.min(links.length - 1, idx + 1) : Math.max(0, idx <= 0 ? 0 : idx - 1);
    links[next]?.focus();
  }
}

// ------------------------------------------------------------------ #
// 站点读数（C6/C8：readout 由各域真实端点提供，缺省「--」，零假数据）
// ------------------------------------------------------------------ #
const readouts = reactive<Record<string, string>>({});
for (const item of NAV_ITEMS) readouts[item.name] = "--";

function readout(name: string): string {
  return readouts[name] ?? "--";
}

async function loadReadouts(): Promise<void> {
  // 学习位：续学读数来自 learn 流写入的 last_lp_id（本机真实值，不出网）
  const last = localStorage.getItem("last_lp_id");
  if (last && Number.isFinite(Number(last)) && Number(last) > 0) {
    readouts.learn = `续学 #${Number(last)}`;
  }
  // 今日单（计划/检验站共用一次 GET /today）
  try {
    const t = (await apiGet("/api/v1/today")) as TodayOut;
    const todo = (t.items ?? []).length;
    const pending = (t.items ?? []).flatMap((i) => i.points).filter((p) => p.status === "待检").length;
    readouts.plan = `待办 ${todo} 条`;
    if (pending > 0) readouts.check = `待检 ${pending} 点`;
  } catch {
    /* 读数缺省「--」（C8） */
  }
  // 复习位
  try {
    const r = (await apiGet("/api/v1/reviews", { due: "today" })) as { items?: unknown[] };
    readouts.review = `到期 ${(r.items ?? []).length} 条`;
  } catch {
    /* 缺省 */
  }
  // 记录位（今日分钟）
  try {
    const rec = (await apiGet("/api/v1/records", {
      period: "day",
      value: periodValue("day", new Date()),
    })) as { study_minutes?: number };
    readouts.records = `今日 ${rec.study_minutes ?? 0} 分`;
  } catch {
    /* 缺省 */
  }
  // 成就位 + gauge 真实进度同步（setGaugeTarget 只认真实端点，缺位不动针）
  try {
    const a = (await apiGet("/api/v1/achievement")) as { level?: number; progress?: number };
    if (typeof a.level === "number") readouts.achieve = `Lv.${a.level}`;
    if (typeof a.progress === "number" && Number.isFinite(a.progress)) setGaugeTarget(Math.max(0, Math.min(1, a.progress / 100)));
  } catch {
    /* 缺省 */
  }
  // 知识库位
  try {
    const k = (await apiGet("/api/v1/kbs")) as { items?: { doc_count?: number; point_count?: number }[] };
    const items = k.items ?? [];
    const docs = items.reduce((s, it) => s + (it.doc_count ?? 0), 0);
    const pts = items.reduce((s, it) => s + (it.point_count ?? 0), 0);
    readouts.knowledge = `${items.length} 库 ${docs} 件 ${pts} 点`;
  } catch {
    /* 缺省 */
  }
}

let stopGaugeTicker: (() => void) | null = null;

onMounted(() => {
  session.loadMe();
  session.ensureMonitoring(); // T-083：status 一次缓存（watchdog 据此注册 idle 阈值）
  stopGaugeTicker = installGaugeTicker(); // §12.2 单 rAF ticker：--gauge-t 写根，App 挂载一次
  void loadReadouts();
});

onBeforeUnmount(() => {
  onRailLeave();
  stopGaugeTicker?.();
  stopGaugeTicker = null;
});

function onOverlayDismiss() {
  // ×/「回到学习」→ §9 intervention 回执（intervention 事件入队→服务端 resolved=1）+清 UI 态
  reportFocusOverlayDismiss(session as never);
  overlayPlaying.value = false;
}

function onOverlayPlay() {
  // 「玩个小游戏」→ 打开 T-086 拉回面板（RecallPanel 内部完成作答回执与自动 dismiss）
  overlayPlaying.value = true;
}

function onRecallDone() {
  overlayPlaying.value = false; // 60s 超局 或 作答反馈后自动收（回执由 reportFocusGameDone 承接）
}

function goHome(): void {
  void router.push({ name: "home" } as never);
}
</script>

<template>
  <div class="app-layout">
    <aside class="comp-01" data-comp="comp-01">
      <RouterLink to="/" class="brand" @click="goHome">
        <span class="brand-name">AI 全程伴学</span>
        <span class="brand-sub">AISTUDY · 走时台</span>
      </RouterLink>

      <nav
        ref="railEl"
        class="stations"
        aria-label="机芯夹板导航"
        @pointermove="onRailMove"
        @pointerleave="onRailLeave"
        @pointercancel="onRailLeave"
        @keydown="onRailKeydown"
      >
        <ul class="station-list">
          <li
            v-for="(item, i) in NAV_ITEMS"
            :key="item.name"
            :ref="(el) => setStation(el, i)"
            class="station"
            :class="{ 'is-active': isActive(item.name), 'is-disabled': session.offline }"
          >
            <RouterLink
              :to="{ name: item.name } as never"
              class="station-link"
              :aria-current="isActive(item.name) ? 'page' : undefined"
              draggable="false"
            >
              <svg class="wheel" viewBox="0 0 28 28" aria-hidden="true">
                <circle cx="14" cy="14" r="12.5" class="wheel-rim" />
                <g class="spokes">
                  <line x1="14" y1="14" x2="14" y2="2.5" />
                  <line x1="14" y1="14" x2="24.8" y2="8.25" />
                  <line x1="14" y1="14" x2="24.8" y2="19.75" />
                  <line x1="14" y1="14" x2="14" y2="25.5" />
                  <line x1="14" y1="14" x2="3.2" y2="19.75" />
                  <line x1="14" y1="14" x2="3.2" y2="8.25" />
                </g>
                <circle cx="14" cy="14" r="1.6" class="wheel-pin" />
              </svg>
              <span class="station-name">{{ item.title }}</span>
              <span class="station-read">{{ readout(item.name) }}</span>
            </RouterLink>
          </li>
        </ul>
      </nav>

      <div class="rail-foot">
        <BellButton />
      </div>
    </aside>

    <main class="board">
      <OfflineBanner class="span-all" />
      <ErrorBanner class="span-all" />
      <RouterView class="span-all" />
    </main>

    <!-- T-085：失焦介入全局 UI（monitoring store 驱动、不占路由） -->
    <FocusToast
      v-if="session.focusToastText !== null"
      :text="session.focusToastText"
      @close="session.clearFocusToast()"
    />
    <FocusOverlay
      v-if="session.focusOverlay !== null"
      :overlay="session.focusOverlay"
      :playing="overlayPlaying"
      @dismiss="onOverlayDismiss"
      @play="onOverlayPlay"
    >
      <template #panel>
        <RecallPanel v-if="overlayPlaying" :overlay="session.focusOverlay" @done="onRecallDone" />
      </template>
    </FocusOverlay>

    <ToastHost />
  </div>
</template>

<style scoped>
.app-layout {
  min-height: 100vh;
}

/* ---------- COMP-01 夹板（基线 app.css §61-203 走时台化） ---------- */
.comp-01 {
  position: fixed;
  top: 0;
  bottom: 0;
  left: 0;
  width: var(--rail-w);
  padding: var(--space-8) var(--space-6) var(--space-4);
  background: var(--c-plate);
  border-right: 1px solid var(--c-hairline);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  z-index: var(--z-mast);
}

.brand {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  text-decoration: none;
  color: var(--c-ink);
}

.brand-name {
  font-size: var(--text-2xl);
  line-height: 1.3;
  letter-spacing: 0.02em;
}

.brand-sub {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
  font-family: var(--font-num);
}

.station-list {
  list-style: none;
  padding: 0;
  margin: var(--space-2) 0 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.station-link {
  display: grid;
  grid-template-columns: 28px 1fr auto;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-plate);
  text-decoration: none;
  color: var(--c-ink-2);
  background-color: transparent;
  transition: background-color var(--dur-1) var(--ease-soft), color var(--dur-1) var(--ease-soft);
}

.station-link:hover {
  background-color: var(--c-surface);
  color: var(--c-ink);
  box-shadow: var(--shadow-plate);
}

.wheel {
  width: 28px;
  height: 28px;
  transform: rotate(var(--spoke-deg));
  transition: transform var(--dur-2) var(--ease-settle);
}

.wheel .spokes {
  transform-origin: 14px 14px;
}

.wheel line {
  stroke: var(--c-primary);
  stroke-width: 1.2;
  opacity: calc(0.35 + var(--spoke-deg) / 72); /* 辐条随定轴张开而实线化 */
}

.wheel-rim {
  fill: none;
  stroke: var(--c-hairline);
  stroke-width: 1;
}

.wheel-pin {
  fill: var(--c-ink-2);
}

.station-name {
  font-size: var(--text-sm);
}

.station-read {
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-xs);
  color: var(--c-mark);
  white-space: nowrap;
}

.station.is-active .station-link,
.station.is-active .station-read,
.station.is-active .station-name {
  color: var(--c-ink);
}

.station.is-active .station-link {
  background-color: var(--c-surface);
  box-shadow: var(--shadow-plate);
  border-left: 3px solid var(--c-primary);
}

.station.is-active .station-link :deep(circle),
.station.is-active .station-link :deep(line) {
  opacity: 1;
}

/* 焦点：机芯件双层描边（黄铜 2px + 纸色间隙 box-shadow），C6 */
.comp-01 a:focus-visible,
.comp-01 button:focus-visible {
  box-shadow: 0 0 0 2px var(--c-bg), 0 0 0 4px var(--c-primary);
}

/* disabled：离线态站点降透明（内容仍可看本地）；锚点不阻断（离线只是禁 AI 面——
   由页面各自消费 session.offline，导航常可达），仅视觉弱化 */
.station.is-disabled .station-read {
  color: var(--c-danger);
}

.rail-foot {
  margin-top: auto;
  border-top: 1px solid var(--c-hairline);
  padding-top: var(--space-3);
}

/* ---------- 画布 12 列 ---------- */
.board {
  margin-left: var(--rail-w);
  padding: var(--space-12) var(--space-16) var(--space-8);
  max-width: 1280px;
  display: grid;
  grid-template-columns: repeat(12, 1fr);
  column-gap: var(--space-6);
  row-gap: var(--space-6);
  align-content: start;
}

.span-all {
  grid-column: 1 / -1;
}

.span-all :deep(.banner) {
  margin-bottom: 0;
}

/* ---------- ≤1024/≤768 两档合流 ---------- */
@media (max-width: 1024px) {
  .board {
    padding: var(--space-8) var(--space-6) var(--space-6);
  }
}

@media (max-width: 768px) {
  .comp-01 {
    position: static;
    width: 100%;
    height: auto;
    padding: var(--space-3) var(--space-4);
    border-right: 0;
    border-bottom: 1px solid var(--c-hairline);
  }

  .station-list {
    flex-direction: row;
    overflow-x: auto;
    margin-top: 0;
    scrollbar-width: none;
  }

  .station-list::-webkit-scrollbar {
    display: none;
  }

  .station-link {
    grid-template-columns: 24px 1fr;
    white-space: nowrap;
  }

  .station-read {
    display: none;
  }

  .rail-foot {
    margin-top: 0;
    border-top: none;
    padding-top: 0;
    flex: none;
  }

  .brand-name {
    font-size: var(--text-md);
  }

  .app-layout {
    display: flex;
    flex-direction: column;
  }

  .board {
    margin-left: 0;
    padding: var(--space-4) var(--space-4) var(--space-8);
  }
}
</style>
