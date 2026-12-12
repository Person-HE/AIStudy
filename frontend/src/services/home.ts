// 首页督学驾驶舱看板（T-111；frontend-design §3.1 唯一权威区块）：
// 四区块数据源独立加载、独立失败降级（rule 3：单区块 error→页面占位，不整页白屏）：
// - today：GET /today（T-025 契约 §3 body）——今日清单点位卡片源。
// - streak：GET /records?period=day&value={today}（上海本地日历日值——records service
//   periodValue 同义复刻入用）——今日分钟/已学态。
// - achieve：GET /achievement（养成条 level/exp/progress 源，复用 records service 体结构）。
// - review：GET /reviews?due=today 与 due=overdue 两项 items.length 合计（页头旗标计数，
//   点击跳 /review；含逾期——只算 today 会让逾期积压不可见，误报"无复习任务"）。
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
  /** 锻造账簿（UX-012；契约 §13）：锤击/连续/下一炉——真实数据源，缺省 -- */
  ledger: LedgerState;
}

export interface LedgerState {
  /** 连续有学习记录天数（GET /records/range day 序列，口径=后端 _streak_days）；null=未取得 */
  streakDays: number | null;
  /** 下一炉到期时间（GET /reviews/upcoming 首条 due_at 的 MM/DD HH:mm）；空=暂无 */
  nextDue: string;
}

export interface HomeBoard {
  state: HomeState;
  loadAll: (at?: Date) => Promise<void>;
  loadLedger: () => Promise<void>;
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
    ledger: { streakDays: null, nextDue: "" },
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
    // 待办可见性口径：到期=今日到期+已逾期未完成（B17 三档中 today/overdue 并集；
    // 只算 today 会让逾期积压在页头与侧栏"消失"，误导为无复习任务）。失败任一 → 计数缺省 0+err。
    try {
      const [today, overdue] = await Promise.all([
        deps.get("/api/v1/reviews", { due: "today" }) as Promise<{ items?: ReviewListItem[] }>,
        deps.get("/api/v1/reviews", { due: "overdue" }) as Promise<{ items?: ReviewListItem[] }>,
      ]);
      const t = Array.isArray(today.items) ? today.items.length : 0;
      const o = Array.isArray(overdue.items) ? overdue.items.length : 0;
      state.reviewCount = t + o;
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

  // ------------------------------------------------------------------ #
  // 锻造账簿（UX-012；契约 §13「今日锤击 {n} 次 / 连续 {d} 天 / 下一炉 {t}」）：
  // 连续天数=GET /records/range day 序列，活动日（任一指标>0）按后端
  // _streak_days 同口径从最近活动日向前数相邻链；下一炉=GET /reviews/upcoming
  // 首条 due_at（dueLabel 同款 MM/DD HH:mm）。失败保留 null/空（零假数据）。
  // ------------------------------------------------------------------ #
  function streakDaysOf(items: { period_value: string; checks_done: number; study_minutes: number; points_mastered: number }[]): number {
    const active = items
      .filter((it) => it.checks_done > 0 || it.study_minutes > 0 || it.points_mastered > 0)
      .map((it) => it.period_value)
      .sort();
    if (active.length === 0) return 0;
    let streak = 1;
    let cur = new Date(`${active[active.length - 1]}T00:00:00`);
    for (let i = active.length - 2; i >= 0; i--) {
      const prior = new Date(`${active[i]}T00:00:00`);
      const diff = Math.round((cur.getTime() - prior.getTime()) / 86_400_000);
      if (diff === 1) {
        streak += 1;
        cur = prior;
      } else {
        break;
      }
    }
    return streak;
  }

  async function loadLedger(): Promise<void> {
    const from = periodValue("day", new Date(base.getFullYear(), base.getMonth(), base.getDate() - 91));
    try {
      const out = (await deps.get("/api/v1/records/range", {
        period: "day" as PeriodType,
        from,
        to: periodValue("day", base),
      })) as {
        items?: { period_value: string; checks_done: number; study_minutes: number; points_mastered: number }[];
      };
      state.ledger.streakDays = streakDaysOf(out.items ?? []);
    } catch {
      state.ledger.streakDays = null;
    }
    try {
      const up = (await deps.get("/api/v1/reviews/upcoming")) as { items?: { due_at: string }[] };
      const first = up.items?.[0];
      if (first?.due_at) {
        const d = new Date(first.due_at);
        const pad = (n: number) => String(n).padStart(2, "0");
        state.ledger.nextDue = `${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
      } else {
        state.ledger.nextDue = "";
      }
    } catch {
      state.ledger.nextDue = "";
    }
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

  return { state, loadAll, loadLedger, startPolling, stopPolling };
}
