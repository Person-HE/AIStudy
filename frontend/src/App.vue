<script setup lang="ts">
// 应用壳（T-010）：锻铁工坊挂杆导航（COMP-01，05-设计文档 §8）+ 通知铃铛位 + <router-view>。
// T-012：全局反馈件挂载——OfflineBanner/ErrorBanner（顶部细条）、EmptyState（各页空态）、
// ToastHost（右上 3s 同码去重）。反馈逻辑在组件/services 内，壳层不再自持。
// COMP-01 动作路径（UX 阶段批准落地）：pointerdown 挂杆 → Δy≥12px 进 dragging →
// 跨杆中心 28px 换窗 → 停驻 180ms 出预览卡 → pointerup 落点非原窗=提交路由，
// 落回原窗/pointercancel/Esc=回弹不跳；键盘 ↑↓ 移焦、Enter 提交（锚点默认）、Esc 回弹。
// ≤768px（UX-006）：侧栏改顶部横向滚动导航，拖窗逻辑让位于原生点击。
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
import type { TodayOut } from "./services/plans";
import { periodValue } from "./services/records";
import { reportFocusOverlayDismiss } from "./services/watchdog";

const session = useSessionStore();
const route = useRoute();
const router = useRouter();

// T-085/T-086：介入 overlay 的「玩个小游戏」→ RecallPanel（消费 focus 响应 game 字段）
const overlayPlaying = ref(false);

// ------------------------------------------------------------------ #
// COMP-01 挂杆状态（契约 C11 骨架；死区/步进/延迟只读 -- 阈值 token 对应常量）
// ------------------------------------------------------------------ #
const ROD_H = 44; // 杆高 44px（C5）
const DEADZONE = 12; // 死区 12px
const LANE_STEP = 28; // 相邻杆中心换窗步进 28px
const PEEK_DELAY = 180; // 预览卡延迟 180ms

const rodEls = ref<HTMLElement[]>([]);
let dragOrigin = -1; // 起手杆
let dragLane = -1; // 当前悬停窗
let dragging = false;
let startY = 0;
let peekTimer = 0;
let suppressClick = false;

const peek = reactive({ visible: false, text: "" });
const peekTop = ref(0);

function setRod(el: unknown, i: number): void {
  if (el) rodEls.value[i] = el as HTMLElement;
}

function isActive(name: string): boolean {
  if (route.name === name) return true;
  // 库详情挂在知识库杆下（前缀路由的具名等价）
  return name === "knowledge" && route.name === "knowledge-detail";
}

function isSunk(name: string): boolean {
  return isActive(name);
}

function laneOf(clientY: number): number {
  // 28px 步进换窗：越过当前窗杆中心 ±28px 才换到相邻杆（C5）
  const el = rodEls.value[dragLane];
  if (!el) return dragLane;
  const r = el.getBoundingClientRect();
  const center = r.top + r.height / 2;
  const delta = clientY - center;
  if (Math.abs(delta) < LANE_STEP + ROD_H / 2) return dragLane;
  const next = dragLane + (delta > 0 ? 1 : -1);
  return Math.min(NAV_ITEMS.length - 1, Math.max(0, next));
}

function showPeek(i: number): void {
  const item = NAV_ITEMS[i];
  if (!item) return;
  const text = readouts[item.name] && readouts[item.name] !== "--"
    ? `${item.title} · ${readouts[item.name]}`
    : item.title;
  peekTimer = window.setTimeout(() => {
    const rod = rodEls.value[i];
    const rack = rod?.closest(".rack") as HTMLElement | null;
    if (rod && rack) {
      peekTop.value = rod.getBoundingClientRect().top - rack.getBoundingClientRect().top;
    }
    peek.text = text;
    peek.visible = true;
  }, PEEK_DELAY);
}

function clearPeek(): void {
  if (peekTimer) window.clearTimeout(peekTimer);
  peekTimer = 0;
  peek.visible = false;
}

function onRodDown(e: PointerEvent, i: number): void {
  if (!rackMode()) return; // ≤768px：顶部横滚导航，click 直走（C7 ②）
  if (e.pointerType === "mouse" && e.button !== 0) return;
  dragOrigin = i;
  dragLane = i;
  dragging = false;
  startY = e.clientY;
  (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
}

function onRodMove(e: PointerEvent): void {
  if (dragOrigin < 0) return;
  if (!dragging && Math.abs(e.clientY - startY) >= DEADZONE) dragging = true;
  if (!dragging) return;
  const lane = laneOf(e.clientY);
  if (lane !== dragLane) {
    dragLane = lane;
    clearPeek();
    showPeek(lane);
  }
}

function onRodUp(e: PointerEvent): void {
  if (dragOrigin < 0) return;
  const origin = dragOrigin;
  const wasDragging = dragging;
  dragOrigin = -1;
  dragging = false;
  clearPeek();
  if (!wasDragging) return; // 死区内：click（未进 dragging，Δ<12px）= 提交（UX-001 口径）
  suppressClick = true; // 拖后点按事件被 pointer capture 重定向回原杆，必须拦掉
  const lane = laneOf(e.clientY);
  if (lane !== origin) {
    commit(lane); // 落点非原窗 → 提交路由 + 卡槽下沉
  }
  // 落回原窗 → 回弹不跳（cancelled）
  dragLane = -1;
}

function onRodCancel(): void {
  dragOrigin = -1;
  dragging = false;
  dragLane = -1;
  clearPeek();
}

function onRackClickCapture(e: MouseEvent): void {
  if (!suppressClick) return;
  e.preventDefault(); // vue-router 检查 defaultPrevented——拦截拖后残余点击
  e.stopPropagation();
  suppressClick = false;
}

function commit(lane: number): void {
  const item = NAV_ITEMS[lane];
  if (!item) return;
  if (route.name === item.name) return;
  void router.push({ name: item.name } as never);
}

function onRackKeydown(e: KeyboardEvent): void {
  const rods = rodEls.value.filter(Boolean);
  const idx = rods.findIndex((el) => el.contains(document.activeElement) || el === document.activeElement);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (rods.length === 0) return;
    const next = e.key === "ArrowDown"
      ? Math.min(rods.length - 1, idx + 1)
      : Math.max(0, idx <= 0 ? 0 : idx - 1);
    (rods[next]?.querySelector("a") as HTMLElement | null)?.focus();
  } else if (e.key === "Escape") {
    // Esc：拖窗回弹 / 收预览卡（键盘与指针等价 cancelled）
    dragging = false;
    dragOrigin = -1;
    dragLane = -1;
    clearPeek();
  }
}

function rackMode(): boolean {
  return window.matchMedia?.("(min-width: 769px)")?.matches ?? true;
}

// ------------------------------------------------------------------ #
// 挂杆读数（C6：readout 由各域真实端点提供，缺省「--」，零假数据）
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
  // 今日单（计划/检验位共用一次 GET /today）
  try {
    const t = (await apiGet("/api/v1/today")) as TodayOut;
    const todo = (t.items ?? []).length;
    const pending = (t.items ?? []).flatMap((i) => i.points).filter((p) => p.status === "待检").length;
    readouts.plan = `待办 ${todo} 条`;
    if (pending > 0) readouts.check = `待检 ${pending} 点`;
  } catch {
    /* 读数缺省「--」（C6） */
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
  // 成就位
  try {
    const a = (await apiGet("/api/v1/achievement")) as { level?: number };
    if (typeof a.level === "number") readouts.achieve = `Lv.${a.level}`;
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

onMounted(() => {
  session.loadMe();
  session.ensureMonitoring(); // T-083：status 一次缓存（watchdog 据此注册 idle 阈值）
  void loadReadouts();
});

onBeforeUnmount(() => {
  clearPeek();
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
</script>

<template>
  <div class="app-layout">
    <aside class="sidebar metal">
      <RouterLink to="/" class="brand">AI 全程伴学</RouterLink>
      <nav
        class="rack"
        aria-label="工序导航"
        @keydown="onRackKeydown"
        @click.capture="onRackClickCapture"
      >
        <ul class="rack-rods">
          <li
            v-for="(item, i) in NAV_ITEMS"
            :key="item.name"
            :ref="(el) => setRod(el, i)"
            class="rack-rod"
            role="none"
          >
            <RouterLink
              :to="{ name: item.name } as never"
              class="rack-hanger"
              :class="{
                sunk: isSunk(item.name) || (dragging && dragLane === i),
                hovering: dragging && dragLane === i,
              }"
              role="menuitemradio"
              :aria-checked="isActive(item.name)"
              draggable="false"
              @pointerdown="onRodDown($event, i)"
              @pointermove="onRodMove"
              @pointerup="onRodUp"
              @pointercancel="onRodCancel"
            >
              <span class="rack-label">{{ item.title }}</span>
              <span class="rack-readout" :class="{ on: isSunk(item.name) }">{{ readout(item.name) }}</span>
            </RouterLink>
          </li>
        </ul>
        <!-- 拖窗预览卡（仅视觉弹层，aria-hidden——契约 C3） -->
        <div
          v-if="peek.visible"
          class="rack-peek"
          role="tooltip"
          aria-hidden="true"
          :style="{ top: `${peekTop}px` }"
        >{{ peek.text }}</div>
      </nav>
      <BellButton />
    </aside>

    <main class="content">
      <OfflineBanner />
      <ErrorBanner />
      <RouterView />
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
  display: flex;
  min-height: 100vh;
}
.sidebar {
  width: 200px;
  background: var(--surface);
  border-right: 1px solid var(--color-border);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  position: sticky;
  top: 0;
  align-self: flex-start;
  height: 100vh;
}
.brand {
  font-weight: 700;
  color: var(--accent-strong);
  text-decoration: none;
  font-size: var(--text-md);
  line-height: var(--leading-head);
  letter-spacing: 0.02em;
}
.brand:hover {
  text-decoration: none;
}

/* ---- COMP-01 挂杆（杆高 44px；激活=沉槽+刻度读数；hover 抬层） ---- */
.rack {
  position: relative;
}
.rack-rods {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.rack-hanger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  height: 44px;
  padding: 0 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-lg);
  color: var(--text-primary);
  text-decoration: none;
  user-select: none;
  touch-action: pan-y; /* 页面竖滚不被横杆吞掉（C10.4） */
  transition: box-shadow var(--motion-fast) var(--ease-standard),
    background-color var(--motion-fast) var(--ease-standard);
}
.rack-hanger:hover {
  background: var(--surface-paper);
  box-shadow: var(--shadow-elev-2), var(--hairline);
  text-decoration: none;
}
.rack-hanger:active {
  box-shadow: var(--pressed-inset);
}
.rack-hanger.sunk {
  /* 当前工序沉卡槽：收窄 + 沉槽 + 左刻度条，无实底彩块（废止旧橙底白字） */
  background: var(--bg-base);
  box-shadow: var(--pressed-inset);
  border-left: 2px solid var(--accent-strong);
  padding-left: 8px;
  font-weight: 600;
}
.rack-label {
  font-size: var(--text-sm);
  line-height: var(--leading-head);
  white-space: nowrap;
}
.rack-readout {
  font-size: var(--text-xs);
  color: var(--text-faint);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  opacity: 0;
  transition: opacity var(--motion-fast) var(--ease-standard);
}
.rack-hanger:hover .rack-readout,
.rack-readout.on {
  opacity: 1;
  color: var(--accent-strong);
}
.rack-peek {
  position: absolute;
  left: 100%;
  top: 0;
  margin-left: 8px;
  padding: 6px 10px;
  background: var(--surface-paper);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  box-shadow: var(--shadow-elev-2);
  font-size: var(--text-xs);
  color: var(--text-primary);
  white-space: nowrap;
  z-index: 30;
}

/* ---- ≤768px（UX-006）：顶部横向滚动导航 ---- */
@media (max-width: 768px) {
  .app-layout {
    flex-direction: column;
  }
  .sidebar {
    width: 100%;
    height: auto;
    position: sticky;
    top: 0;
    z-index: 40;
    flex-direction: row;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-2) var(--space-3);
    border-right: none;
    border-bottom: 1px solid var(--color-border);
  }
  .brand {
    font-size: var(--text-sm);
    white-space: nowrap;
  }
  .rack {
    flex: 1;
    min-width: 0;
  }
  .rack-rods {
    flex-direction: row;
    overflow-x: auto;
    gap: var(--space-1);
    scrollbar-width: none;
  }
  .rack-rods::-webkit-scrollbar {
    display: none;
  }
  .rack-rod {
    flex: none;
  }
  .rack-hanger {
    height: 40px;
    min-width: 64px;
    justify-content: center;
  }
  .rack-readout,
  .rack-peek {
    display: none; /* 横滚条上读数让位标题（UX-006 方案 A） */
  }
  .rack-hanger.sunk {
    border-left: none;
    border-bottom: 2px solid var(--accent-strong);
    padding-left: 10px;
    box-shadow: none;
  }
  .content {
    padding: var(--space-2) var(--space-3);
  }
}

.content {
  flex: 1;
  padding: var(--space-3);
  min-width: 0;
}
</style>
