// 学习记录看板状态机（T-063/T-065；frontend-design §3.7、interaction-spec §7）。
// 覆盖：周期 tab（日/周/月/年，无学期）→GET /records?period&value（上海口径值本地生成：
// day ISO 日期 / week ISO 年-w（isocalendar 对齐后端））；四指标卡 + 趋势折线：loadTrend
// 取最近 14 天 day 粒度序列（range 契约缺期补 0行，跨度≤92）→ TrendLine 点集；
// 状态摘要卡（snapshot.recent_mastered 跳 /learn/{lpId}）+ 空期 EmptyState
// （AC-015-2 全 0 不报错）。
// 成就侧：GET /achievement 形（level/exp/attributes/badges 字符串数组/progress）；
// 新徽章/升级 toast=两次 load 差集（apply_exp 服务端发生，前端以后返回差量监听触发）。
// 反焦虑红线：页面/文案不得出现「排名/超越/第一」类 PvP 词汇（T-063 验收 2 文本扫描）。
import { reactive } from "vue";
import { apiGet } from "./api";
import { pushToast } from "./toast";

export type PeriodType = "day" | "week" | "month" | "year";

export interface RecentMastered {
  lp_id: number;
  title: string;
}

export interface RecordSnapshot {
  points_mastered?: number;
  checks_done?: number;
  study_minutes?: number;
  recent_mastered?: RecentMastered[];
}

export interface RecordBody {
  period_type: PeriodType;
  period_value: string;
  points_mastered: number;
  checks_done: number;
  check_pass_rate: number;
  study_minutes: number;
  status_snapshot: RecordSnapshot | null;
  updated_at: string | null;
}

export interface AchievementBody {
  level: number;
  exp: number;
  attributes: { focus: number; memory: number; logic: number };
  badges: string[];
  progress: number;
  updated_at: string | null;
}

export interface RangeTrendPoint {
  period_type: PeriodType;
  period_value: string;
  points_mastered: number;
  checks_done: number;
  check_pass_rate: number;
  study_minutes: number;
  status_snapshot: RecordSnapshot | null;
  updated_at: string | null;
}

export interface RangeBody {
  items: RangeTrendPoint[];
  total: RangeTrendPoint;
}

// 周期口径（对接六-records 后端 _period_value 同义复刻）：
export function periodValue(period: PeriodType, d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  if (period === "day") return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  if (period === "month") return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
  if (period === "year") return String(d.getFullYear());
  // ISO 周（对齐后端 isocalendar：%G-W%V）
  const dt = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const day = dt.getUTCDay() || 7; // 周三=3..周日→7
  dt.setUTCDate(dt.getUTCDate() + 4 - day); // 推到本周四（ISO 周年锚点）
  const isoYear = dt.getUTCFullYear();
  const jan1 = new Date(Date.UTC(isoYear, 0, 1));
  const week = Math.ceil(((dt.getTime() - jan1.getTime()) / 86400000 + 1) / 7);
  return `${isoYear}-W${pad(week)}`;
}

export const PERIOD_TABS: { key: PeriodType; label: string }[] = [
  { key: "day", label: "日" },
  { key: "week", label: "周" },
  { key: "month", label: "月" },
  { key: "year", label: "年" },
];

export interface RecordsDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
}

const defaultDeps: RecordsDeps = {
  get: (path, params) => apiGet(path, params),
};

export interface RecordsState {
  period: PeriodType;
  record: RecordBody | null;
  loading: boolean;
  errorCode: string; // 查询失败码（AC-015-2 空数据走 record=null 由页面 EmptyState 承担）
  trend: { label: string; value: number }[]; // 趋势点集（loadTrend 填充，默认 day 粒度 14 天）
}

export function createRecordsBoard(inject: RecordsDeps = defaultDeps, base: Date = new Date()) {
  const deps = inject;
  const state = reactive<RecordsState>({
    period: "day",
    record: null,
    loading: false,
    errorCode: "",
    trend: [],
  });

  async function selectPeriod(period: PeriodType, at: Date = base): Promise<void> {
    state.period = period;
    state.loading = true;
    state.errorCode = "";
    try {
      state.record = (await deps.get("/api/v1/records", {
        period,
        value: periodValue(period, at),
      })) as RecordBody;
    } catch (e) {
      const err = e as { code?: string };
      state.errorCode = err.code || "NETWORK_OFFLINE";
      state.record = null; // 零假数据：失败期不留旧期数据
    } finally {
      state.loading = false;
    }
  }

  async function loadRange(period: PeriodType, from: Date, to: Date): Promise<RangeBody> {
    return (await deps.get("/api/v1/records/range", {
      period,
      from: periodValue(period, from),
      to: periodValue(period, to),
    })) as RangeBody;
  }

  /** 趋势=最近 14 天 day 粒度序列（契约 §7 range 体；缺期补 0 行直接入图，零假数据）。 */
  async function loadTrend(at: Date = base): Promise<void> {
    const from = new Date(at.getFullYear(), at.getMonth(), at.getDate() - 13);
    const range = await loadRange("day", from, at);
    state.trend = range.items.map((it) => ({
      label: it.period_value.slice(5).replace("-", "/"), // MM/DD
      value: it.study_minutes,
    }));
  }

  return { state, selectPeriod, loadRange, loadTrend };
}

// --------------------------------------------------------------------------- //
// 成就面板（/achieve）
// --------------------------------------------------------------------------- //

export const BADGE_LABELS: Record<string, string> = {
  first_master: "首战告捷",
  master_10: "小成十点",
  master_50: "卓有成就",
  master_100: "学海无涯",
  streak_7: "七日绵延",
  check_pass_50: "出手不凡",
  review_keep_20: "温故知新",
  goal_done: "功成名就",
};

export interface AchievementDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
}

export interface AchieveState extends AchievementBody {
  loading: boolean;
}

export interface AchievementBoard {
  state: AchieveState;
  load: (opts?: { silent?: boolean }) => Promise<void>;
  trendPair: (from: Date, to: Date) => Promise<RangeBody>;
}

export function createAchievement(inject: RecordsDeps = defaultDeps): AchievementBoard {
  const deps = inject;
  const state = reactive<AchieveState>({
    level: 1,
    exp: 0,
    attributes: { focus: 0, memory: 0, logic: 0 },
    badges: [],
    progress: 0,
    updated_at: null,
    loading: false,
  });
  let prevBadges: string[] | null = null; // 上次快照（差集=新徽章）
  let prevLevel: number | null = null; // 升级监测

  async function load(opts: { silent?: boolean } = {}): Promise<void> {
    state.loading = true;
    try {
      const out = (await deps.get("/api/v1/achievement")) as AchievementBody;
      const freshBadges = Array.isArray(out.badges) ? out.badges.filter((b) => typeof b === "string") : [];
      if (prevBadges !== null) {
        for (const b of freshBadges) {
          if (!prevBadges.includes(b)) {
            pushToast({ type: "info", message: `新徽章解锁：${BADGE_LABELS[b] ?? b}` });
          }
        }
      }
      if (prevLevel !== null && out.level > prevLevel) {
        pushToast({ type: "success", message: `升级！Lv.${out.level}` });
      }
      prevBadges = freshBadges;
      prevLevel = out.level;
      state.level = out.level ?? 1;
      state.exp = out.exp ?? 0;
      state.attributes = out.attributes ?? { focus: 0, memory: 0, logic: 0 };
      state.badges = freshBadges;
      state.progress = out.progress ?? 0;
      state.updated_at = out.updated_at ?? null;
    } finally {
      state.loading = false;
    }
  }

  async function trendPair(from: Date, to: Date): Promise<RangeBody> {
    return (await deps.get("/api/v1/records/range", {
      period: "day",
      from: periodValue("day", from),
      to: periodValue("day", to),
    })) as RangeBody;
  }

  return { state, load, trendPair };
}
