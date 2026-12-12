<script setup lang="ts">
// 应用壳 · 冒险者公会：顶部带（公会历/时钟/采集声明）+ 地区罗盘（COMP-02）+ <router-view>。
// 设计纲领 §4/§5：导航=地图图例（罗盘 pin，非链接条），当前站插旗；
// 全局反馈件保持挂载——OfflineBanner/ErrorBanner（顶部细条）、ToastHost、
// FocusToast/FocusOverlay/RecallPanel（监测介入 UI，不占路由）。
// 站点读数（C6/C8：readout 由各域真实端点提供，缺省「--」，零假数据）。
// COMP-02 交互：←→ 键在罗盘站点间移焦；focus-visible 金褐描边。
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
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
// COMP-02 地区罗盘：地区徽记（RouterLink pin，当前站插旗）
// ------------------------------------------------------------------ #
const REGION_LABELS: Record<string, string> = {
  diagnose: "定 · 工坊",
  plan: "计划 · 委托板",
  knowledge: "知识 · 图书馆",
  learn: "学 · 讲堂",
  check: "检 · 试炼场",
  records: "记录 · 日志厅",
  review: "复习 · 回访台",
  achieve: "成就 · 徽章墙",
};

function regionLabel(name: string): string {
  return REGION_LABELS[name] ?? name;
}

function isActive(name: string): boolean {
  if (route.name === name) return true;
  // 库详情挂在知识库站下（前缀路由的具名等价）
  return name === "knowledge" && route.name === "knowledge-detail";
}

// 键盘：←→ 在罗盘站点链接间移焦（Enter 默认交由链接提交路由）
const compassEl = ref<HTMLElement | null>(null);

function onCompassKeydown(e: KeyboardEvent): void {
  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
  const links = Array.from(
    compassEl.value?.querySelectorAll("a") ?? [],
  ) as HTMLAnchorElement[];
  if (links.length === 0) return;
  e.preventDefault();
  const active = document.activeElement as HTMLAnchorElement | null;
  const idx = links.findIndex((a) => a === active);
  const next =
    e.key === "ArrowRight"
      ? Math.min(links.length - 1, idx + 1)
      : Math.max(0, idx <= 0 ? 0 : idx - 1);
  links[next]?.focus();
}

// ------------------------------------------------------------------ #
// 顶部带：公会历（真实日期）+ 公会时钟（真实时间，零假数据）
// ------------------------------------------------------------------ #
const now = ref(new Date());
let clockTimer: number | null = null;

const dateRead = computed(() => {
  const d = now.value;
  const week = ["日", "一", "二", "三", "四", "五", "六"][d.getDay()];
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")} 周${week}`;
});

const clockRead = computed(() => {
  const d = now.value;
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
});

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
  // 复习位（today+overdue 合计——逾期积压同样是要处理的待办，只算 today 会误导"无任务"）
  try {
    const [today, overdue] = await Promise.all([
      apiGet("/api/v1/reviews", { due: "today" }) as Promise<{ items?: unknown[] }>,
      apiGet("/api/v1/reviews", { due: "overdue" }) as Promise<{ items?: unknown[] }>,
    ]);
    readouts.review = `到期 ${(today.items ?? []).length + (overdue.items ?? []).length} 条`;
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
  stopGaugeTicker = installGaugeTicker(); // 单 rAF ticker：--gauge-t 写根，App 挂载一次
  void loadReadouts();
  clockTimer = window.setInterval(() => {
    now.value = new Date();
  }, 30_000);
});

onBeforeUnmount(() => {
  stopGaugeTicker?.();
  stopGaugeTicker = null;
  if (clockTimer !== null) window.clearInterval(clockTimer);
  clockTimer = null;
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
    <!-- ═══════════ 顶部带：公会历（running head）═══════════ -->
    <header class="topband" data-block="head">
      <p class="topband__date num">{{ dateRead }}</p>
      <p class="topband__clock num" aria-label="当前时间">{{ clockRead }}</p>
      <p class="topband__rule">监测中 · 仅记录行为事件，不存输入明文</p>
    </header>

    <!-- ═══════════ COMP-02 地区罗盘（导航）═══════════ -->
    <nav
      ref="compassEl"
      class="compass"
      data-block="nav"
      data-comp="compass"
      aria-label="公会地区"
      @keydown="onCompassKeydown"
    >
      <RouterLink
        v-for="item in NAV_ITEMS"
        :key="item.name"
        :to="{ name: item.name } as never"
        class="compass__pin"
        :class="{ 'is-current': isActive(item.name), 'is-offline': session.offline }"
        :aria-current="isActive(item.name) ? 'page' : undefined"
      >
        <span v-if="isActive(item.name)" class="compass__flag" aria-hidden="true"></span>
        {{ regionLabel(item.name) }}
        <span class="compass__read num">{{ readout(item.name) }}</span>
      </RouterLink>
    </nav>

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
  display: flex;
  flex-direction: column;
}

/* ---------- 顶部带 ---------- */
.topband__date {
  font-weight: 500;
}

.topband__clock {
  text-align: center;
  font-weight: 700;
}

.compass__read {
  font-size: var(--fs-label);
  color: var(--muted);
  letter-spacing: 0;
}

.compass__pin.is-current .compass__read {
  color: var(--surface);
  opacity: 0.8;
}

.compass__pin.is-offline .compass__read {
  color: var(--danger);
}

.compass__pin:focus-visible {
  outline: 2px solid var(--accent-deep);
  outline-offset: 2px;
}

/* ---------- 画布（对齐线：clamp 左右主对齐线） ---------- */
.board {
  flex: 1;
  width: 100%;
  max-width: 1280px;
  margin: 0 auto;
  padding: var(--s5) clamp(20px, 5vw, 72px) var(--s7);
  display: grid;
  grid-template-columns: repeat(12, 1fr);
  column-gap: var(--s4);
  row-gap: var(--s4);
  align-content: start;
}

.span-all {
  grid-column: 1 / -1;
}

.span-all :deep(.banner) {
  margin-bottom: 0;
}

/* ---------- ≤900 单列重排（罗盘横滚，非缩放） ---------- */
@media (max-width: 900px) {
  .board {
    padding: var(--s4) var(--s4) var(--s6);
  }
}
</style>
