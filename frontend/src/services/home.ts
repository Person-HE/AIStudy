// 首页督学驾驶舱看板（T-111；frontend-design §3.1 唯一权威区块）：
// 四区块数据源独立加载、独立失败降级（rule 3：单区块 error→页面占位，不整页白屏）：
// - today：GET /today（T-025 契约 §3 body）——今日清单点位卡片源。
// - streak：GET /records?period=day&value={today}（上海本地日历日值——records service
//   periodValue 同义复刻入用）——今日分钟/已学态。
// - achieve：GET /achievement（养成条 level/exp/progress 源，复用 records service 体结构）。
// - review：GET /reviews?due=today → items.length 计数（页头红点，点击跳 /review）。
// 30s 批次轮询（frontend §3.1「批次刷新」）：startPolling/stopPolling 幂等不叠计时器。
// BellButton=壳层挂载（App.vue header，T-095 复用组件；首页不重复挂——B22 消息为壳内入口）。
// 焦虑红线：看板不产出排名/落后/催促类文案。
import { reactive } from "vue";
import { apiGet } from "./api";
import { periodValue, type PeriodType, type RecordBody, type AchievementBody, type RecordSnapshot } from "./records";
import type { TodayOut } from "./plans";

export interface ReviewListItem {
  review_task_id: number;
  lp: { lp_id: number; title: string; kb_id: number };
  due_at: string;
}

export interface HomeDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  every: (fn: () => void, ms: number) => number;
  stop: (id: number) => void;
}

const defaultDeps: HomeDeps = {
  get: (path, params) => apiGet(path, params),
  every: (fn, ms) => window.setInterval(fn, ms),
  stop: (id) => window.clearInterval(id),
};

export const POLL_INTERVAL_MS = 30_000; // frontend §3.1 批次刷新 30s

export interface HomeState {
  today: TodayOut | null;
  todayErr: string;
  streak: RecordBody | null;
  streakErr: string;
  achieve: AchievementBody | null;
  achieveErr: string;
  reviewCount: number;
  reviewErr: string;
  loading: boolean;
}

export interface HomeBoard {
  state: HomeState;
  loadAll: (at?: Date) => Promise<void>;
  startPolling: () => void;
  stopPolling: () => void;
}

export function createHomeBoard(inject: Partial<HomeDeps> = {}, base: Date = new Date()): HomeBoard {
  const deps = { ...defaultDeps, ...inject } as HomeDeps;
  const state = reactive<HomeState>({
    today: null,
    todayErr: "",
    streak: null,
    streakErr: "",
    achieve: null,
    achieveErr: "",
    reviewCount: 0,
    reviewErr: "",
    loading: false,
  });

  async function loadToday(): Promise<void> {
    try {
      state.today = (await deps.get("/api/v1/today")) as TodayOut;
      state.todayErr = "";
    } catch (e) {
      const err = e as { code?: string };
      state.todayErr = err.code || "NETWORK_OFFLINE";
      state.today = null;
    }
  }

  async function loadStreak(): Promise<void> {
    try {
      state.streak = (await deps.get("/api/v1/records", {
        period: "day" as PeriodType,
        value: periodValue("day", base),
      })) as RecordBody;
      state.streakErr = "";
    } catch (e) {
      const err = e as { code?: string };
      state.streakErr = err.code || "NETWORK_OFFLINE";
      state.streak = null;
    }
  }

  async function loadAchieve(): Promise<void> {
    try {
      state.achieve = (await deps.get("/api/v1/achievement")) as AchievementBody;
      state.achieveErr = "";
    } catch (e) {
      const err = e as { code?: string };
      state.achieveErr = err.code || "NETWORK_OFFLINE";
      state.achieve = null;
    }
  }

  async function loadReview(): Promise<void> {
    try {
      const out = (await deps.get("/api/v1/reviews", { due: "today" })) as { items?: ReviewListItem[] };
      state.reviewCount = Array.isArray(out.items) ? out.items.length : 0;
      state.reviewErr = "";
    } catch (e) {
      const err = e as { code?: string };
      state.reviewErr = err.code || "NETWORK_OFFLINE";
      state.reviewCount = 0;
    }
  }

  async function loadAll(): Promise<void> {
    state.loading = true;
    await Promise.all([loadToday(), loadStreak(), loadAchieve(), loadReview()]);
    state.loading = false;
  }

  let timer = 0;
  function startPolling(): void {
    if (timer) return; // 幂等不叠计时器
    timer = deps.every(() => void loadAll(), POLL_INTERVAL_MS);
  }

  function stopPolling(): void {
    if (!timer) return;
    deps.stop(timer);
    timer = 0;
  }

  return { state, loadAll, startPolling, stopPolling };
}
