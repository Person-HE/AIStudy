// 复习页状态机（T-075；frontend-design §3.8、interaction-spec §8）。
// 顶部：今日待复习大计数 + UpcomingBar 迷你 7 天条（GET /reviews/upcoming.items）；
// 列表（due 语义 tab 今日/逾期/全部，默认 today）→ ReviewCard（title+due chip 逾期红标）；
// 提交面：SelfReport（≤500）→ POST /reviews/{id}/complete：
// kept→「记忆保持」+ next.due_at；decayed→「需要加密复习」+ 新 due_at（AC-014-2）；
// CTA 重新学跳 /learn/{lpId}。离线：列表可看（state 保留上次成功数据=零假数据不
// 清列），提交禁用（session.offline，页面消费）。
// 反焦虑红线：不得出现排名/超越类 PvP 文案；逾期仅「待复习」色标无落后词。
import { reactive } from "vue";
import { apiGet, apiPost } from "./api";

export type DueFilter = "today" | "overdue" | "all";

export interface ReviewItem {
  review_task_id: number;
  lp: { lp_id: number; title: string; kb_id: number };
  due_at: string;
  baseline_interval: string;
  ai_adjust: number;
}

export interface UpcomingItem {
  lp_id: number;
  title: string;
  due_at: string;
}

export interface CompleteBody {
  review_task_id: number;
  result: "kept" | "decayed";
  mastery: number;
  lp_status: string;
  next: { review_task_id: number; due_at: string };
}

export const DUE_TABS: { key: DueFilter; label: string }[] = [
  { key: "today", label: "今日" },
  { key: "overdue", label: "逾期" },
  { key: "all", label: "全部" },
];

/** due_at 本地读写（MM/DD HH:mm；逾期判定用原始比较）。 */
export function dueLabel(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function isOverdue(iso: string, at: Date = new Date()): boolean {
  return new Date(iso).getTime() < at.getTime();
}

export interface ReviewDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  post: (path: string, body?: unknown) => Promise<unknown>;
}

const defaultDeps: ReviewDeps = {
  get: (path, params) => apiGet(path, params),
  post: (path, body) => apiPost(path, body),
};

export interface ReviewState {
  due: DueFilter;
  items: ReviewItem[]; // 上次成功数据保留（离线/失败不再清列，AC-014 列表可看）
  loading: boolean;
  errorCode: string;
  upcoming: UpcomingItem[];
  todayCount: number; // 今日待复习大计数（页头复用）
  submittingId: number | null;
  done: (CompleteBody & { title: string; lp_id: number }) | null; // 最近一次 kept/decayed 反馈（页级横幅逐一）
}

export function createReviewBoard(inject: ReviewDeps = defaultDeps): {
  state: ReviewState;
  load: (due?: DueFilter) => Promise<void>;
  loadUpcoming: () => Promise<void>;
  loadTodayCount: () => Promise<void>;
  complete: (item: ReviewItem, selfReport: string) => Promise<void>;
} {
  const deps = inject;
  const state = reactive<ReviewState>({
    due: "today",
    items: [],
    loading: false,
    errorCode: "",
    upcoming: [],
    todayCount: 0,
    submittingId: null,
    done: null,
  });

  async function load(due: DueFilter = "today"): Promise<void> {
    state.due = due;
    state.loading = true;
    try {
      const out = (await deps.get("/api/v1/reviews", { due })) as { items?: ReviewItem[] };
      state.items = Array.isArray(out.items) ? out.items : [];
      state.errorCode = "";
    } catch (e) {
      state.errorCode = (e as { code?: string }).code || "NETWORK_OFFLINE";
      // 失败期保留上次列表（离线可看）
    } finally {
      state.loading = false;
    }
  }

  async function loadUpcoming(): Promise<void> {
    try {
      const out = (await deps.get("/api/v1/reviews/upcoming")) as { items?: UpcomingItem[] };
      state.upcoming = Array.isArray(out.items) ? out.items : [];
    } catch {
      // 徽标条缺失不阻塞主列表（空数组零假数据）
    }
  }

  async function loadTodayCount(): Promise<void> {
    try {
      const out = (await deps.get("/api/v1/reviews", { due: "today" })) as { items?: ReviewItem[] };
      state.todayCount = Array.isArray(out.items) ? out.items.length : 0;
    } catch {
      // 计数失败保持 0（不阻塞）
    }
  }

  async function complete(item: ReviewItem, selfReport: string): Promise<void> {
    state.submittingId = item.review_task_id;
    try {
      const body = (await deps.post(`/api/v1/reviews/${item.review_task_id}/complete`, {
        self_report: selfReport,
      })) as CompleteBody;
      state.done = {
        review_task_id: body.review_task_id,
        result: body.result,
        mastery: body.mastery,
        lp_status: body.lp_status,
        next: body.next,
        title: item.lp.title,
        lp_id: item.lp.lp_id,
      };
      state.items = state.items.filter((it) => it.review_task_id !== item.review_task_id);
      state.todayCount = Math.max(0, state.todayCount - 1);
    } finally {
      state.submittingId = null;
    }
    await Promise.all([load(state.due), loadTodayCount()]);
  }

  return { state, load, loadUpcoming, loadTodayCount, complete };
}
