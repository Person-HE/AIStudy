// 计划页看板状态机（T-028；frontend-design §3.3、interaction-spec §3）。
// 逻辑/视图分离（T-012/T-027 同口径，任务件文件清单未列此文件——偏差登记）。
// 覆盖：目标列表+创建（契约三字段）、decompose 3s 轮询 ≤60s 超时转 failed 展示、
// failed→refine 重拆（不产生第二个 goal）、today 勾选乐观更新+失败回滚 toast。
import { reactive } from "vue";
import { apiGet, apiPost, apiPatch } from "./api";
import { ERROR_CODES } from "./errors";

export interface DecomposeState {
  status: "pending" | "running" | "ready" | "failed";
  error_code?: string;
}

export interface GoalItem {
  goal_id: number;
  description: string;
  status: string;
  kb_id?: number;
  decompose: DecomposeState;
}

export interface PointBrief {
  lp_id: number;
  title: string;
  est_minutes: number;
  status: string;
  kb_id: number;
}

export interface TodayItem {
  checklist_item_id: number;
  done: boolean;
  points: PointBrief[];
}

export interface TodayOut {
  date: string;
  items: TodayItem[];
  goals: { goal_id: number; decompose: DecomposeState }[];
}

export interface PlanBrief {
  plan_id: number;
  path_id: number;
  week_start: string;
  checklist_count: number;
}

export interface GoalCreateForm {
  description: string;
  source_text: string;
  diagnostic_id: number | null;
}

export interface PlanDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  post: (path: string, body?: unknown) => Promise<unknown>;
  patch: (path: string, body?: unknown) => Promise<unknown>;
  every: (fn: () => void, ms: number) => number;
  stop: (id: number) => void;
  toast: (message: string, code: string) => void;
}

const POLL_INTERVAL_MS = 3000; // 规则 2：3s 轮询
const POLL_TIMEOUT_MS = 60000; // 规则 2：≤60s 超时转 failed 展示

const defaultDeps: PlanDeps = {
  get: (path, params) => apiGet(path, params),
  post: (path, body) => apiPost(path, body),
  patch: (path, body) => apiPatch(path, body),
  every: (fn, ms) => window.setInterval(fn, ms),
  stop: (id) => window.clearInterval(id),
  toast: (message, code) =>
    window.dispatchEvent(new CustomEvent("app:toast", { detail: { type: "error", message, code } })),
};

export interface PlanBoardState {
  goals: GoalItem[];
  today: TodayOut | null;
  plans: PlanBrief[];
  week: string;
  loading: boolean;
  formError: string;
  creating: boolean;
}

export function createPlanBoard(inject: PlanDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<PlanBoardState>({
    goals: [],
    today: null,
    plans: [],
    week: currentIsoWeek(),
    loading: false,
    formError: "",
    creating: false,
  });

  // goal_id → 轮询句柄；起算 tick 数用于 60s 超时判定
  const pollers = new Map<number, { handle: number; ticks: number }>();

  function setDecompose(goalId: number, dec: DecomposeState): void {
    const g = state.goals.find((x) => x.goal_id === goalId);
    if (g) g.decompose = dec;
  }

  /** 规则 2：pending/running → 3s 轮询 GET /goals/{id} 至 ready/failed；≤60s 超时转 failed 展示。 */
  function ensurePolling(goalId: number): void {
    if (pollers.has(goalId)) return;
    const poll = { handle: 0, ticks: 0 };
    poll.handle = deps.every(async () => {
      poll.ticks += 1;
      if (poll.ticks * POLL_INTERVAL_MS > POLL_TIMEOUT_MS) {
        stop(goalId);
        // 规则 2：前端超时转 failed 展示（设计未给码，仅状态位；文案走 DECOMPOSE_FAILED 码表）
        setDecompose(goalId, { status: "failed" });
        return;
      }
      let detail: { decompose?: DecomposeState };
      try {
        detail = (await deps.get(`/api/v1/goals/${goalId}`)) as { decompose?: DecomposeState };
      } catch {
        return; // 单次网络失败不停轮（超时兜底仍在计时）
      }
      const dec = detail.decompose;
      if (!dec) return;
      setDecompose(goalId, dec);
      if (dec.status === "ready" || dec.status === "failed") stop(goalId);
    }, POLL_INTERVAL_MS);
    pollers.set(goalId, poll);
  }

  function stop(goalId: number): void {
    const p = pollers.get(goalId);
    if (p) {
      deps.stop(p.handle);
      pollers.delete(goalId);
    }
  }

  function stopAll(): void {
    for (const id of [...pollers.keys()]) stop(id);
  }

  /** 规则 4：ready 目标卡+周视+today 清单三拉；pending/running 目标挂轮询。 */
  async function load(): Promise<void> {
    state.loading = true;
    try {
      const [goals, today, plans] = await Promise.all([
        deps.get("/api/v1/goals") as Promise<{ items: GoalItem[] }>,
        deps.get("/api/v1/today") as Promise<TodayOut>,
        deps.get("/api/v1/plans", { week: state.week }) as Promise<{ items: PlanBrief[] }>,
      ]);
      state.goals = goals.items;
      state.today = today;
      state.plans = plans.items;
      for (const g of state.goals) {
        if (g.decompose.status === "pending" || g.decompose.status === "running") ensurePolling(g.goal_id);
      }
    } finally {
      state.loading = false;
    }
  }

  /** 规则 1：创建表单=契约三字段（description 1..500/source_text/diagnostic_id），无 title/target_minutes。 */
  async function create(form: GoalCreateForm): Promise<number | null> {
    state.formError = "";
    const desc = form.description.trim();
    if (!desc || desc.length > 500) {
      state.formError = "目标描述需 1~500 字";
      return null; // 表单级拦截不发请求
    }
    state.creating = true;
    try {
      const resp = (await deps.post("/api/v1/goals", {
        description: desc,
        source_text: form.source_text,
        diagnostic_id: form.diagnostic_id,
      })) as { goal_id: number };
      state.goals.push({
        goal_id: resp.goal_id,
        description: desc,
        status: "active",
        decompose: { status: "pending" },
      });
      ensurePolling(resp.goal_id);
      return resp.goal_id;
    } catch (e) {
      // #45 GOAL_LIMIT/#8 等按码表文案表单级展示（5xx 已由 api.ts 全局 toast）
      const err = e as { code?: string; message?: string };
      state.formError = (err.code && ERROR_CODES[err.code]) || err.message || "创建目标失败";
      return null;
    } finally {
      state.creating = false;
    }
  }

  /** 规则 3：failed → EmptyState+「重试」CTA → refine 重拆（同 goal，不新建）。 */
  async function refine(goalId: number): Promise<boolean> {
    try {
      await deps.post(`/api/v1/goals/${goalId}/refine`, { target_depth: "learning_point" });
    } catch {
      return false;
    }
    setDecompose(goalId, { status: "pending" });
    ensurePolling(goalId);
    return true;
  }

  /** 规则 4/验收 3：勾选 PATCH 成功同步本地 done；失败回滚+toast。 */
  async function toggle(item: TodayItem, done: boolean): Promise<void> {
    const prev = item.done;
    item.done = done; // 乐观更新
    try {
      await deps.patch(`/api/v1/checklist-items/${item.checklist_item_id}`, { done });
    } catch (e) {
      item.done = prev; // 回滚
      const err = e as { code?: string; message?: string };
      deps.toast(err.message || "勾选失败，已回滚", err.code ?? "INTERNAL_ERROR");
    }
  }

  return { state, load, create, refine, toggle, ensurePolling, stop, stopAll };
}

/** 今日 ISO 周号 'YYYY-Www'（GET /plans?week 口径，与后端 _WEEK_RE + fromisocalendar 一致）。 */
export function currentIsoWeek(date = new Date()): string {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNum = (d.getUTCDay() + 6) % 7; // Monday=0
  d.setUTCDate(d.getUTCDate() - dayNum + 3); // 该 ISO 周的周四
  const isoYear = d.getUTCFullYear();
  const jan1 = new Date(Date.UTC(isoYear, 0, 1));
  const jan1Day = (jan1.getUTCDay() + 6) % 7;
  const firstThu = new Date(Date.UTC(isoYear, 0, 1 + 3 - jan1Day)); // 第 1 周的周四
  const week = Math.round((d.getTime() - firstThu.getTime()) / 604800000) + 1;
  return `${isoYear}-W${String(week).padStart(2, "0")}`;
}
