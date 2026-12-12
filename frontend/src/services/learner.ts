// 学习者档案面板（S1 只读预览）：GET /learner/state|timeline|profile 三端点接线。
// 产出：认知向量四维 + 会话态 + 画像标签/指标 + 行为时间线分桶计数（5 分钟粒度）。
// 只读展示面：本面板零写操作（端点副作用=服务端显式文档化，前端不感知重试差异）。
// 反焦虑红线：文案不出现排名/超越/压力类词汇；标签只陈述现状不给评级。
import { reactive } from "vue";
import { apiGet } from "./api";

export interface CognitiveVector {
  focus: number;
  fatigue: number;
  engagement: number;
  frustration: number;
}

export interface LearnerStateBody {
  session_state: "flow" | "normal" | "distracted" | "fatigued" | "frustrated";
  prev_state: string | null;
  vector: CognitiveVector;
  snapshot_written: boolean;
  computed_at: string;
}

export interface TimelineBucket {
  bucket_start: string;
  counts: Record<string, number>;
}

export interface TimelineBody {
  minutes: number;
  bucket_seconds: number;
  buckets: TimelineBucket[];
  event_total: number;
}

export interface ProfileBody {
  tags: string[];
  metrics: Record<string, number>;
  basis: Record<string, unknown>;
  updated_at: string | null;
  refreshed: boolean;
}

export const SESSION_STATE_LABELS: Record<string, string> = {
  flow: "专注流",
  normal: "平稳",
  distracted: "易分心",
  fatigued: "疲劳",
  frustrated: "受挫",
};

export const VECTOR_LABELS: { key: keyof CognitiveVector; label: string }[] = [
  { key: "focus", label: "专注" },
  { key: "engagement", label: "投入" },
  { key: "fatigue", label: "疲劳" },
  { key: "frustration", label: "受挫" },
];

export const METRIC_LABELS: { key: string; label: string }[] = [
  { key: "study_minutes_day", label: "今日学习" },
  { key: "points_mastered_week", label: "周掌握点" },
  { key: "checks_done_week", label: "周检次" },
  { key: "events_24h", label: "24h 行为" },
];

export interface LearnerDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
}

const defaultDeps: LearnerDeps = {
  get: (path, params) => apiGet(path, params),
};

export interface LearnerPanelState {
  loading: boolean;
  errorCode: string;
  learnerState: LearnerStateBody | null;
  timeline: TimelineBody | null;
  profile: ProfileBody | null;
}

export function createLearnerPanel(inject: LearnerDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<LearnerPanelState>({
    loading: false,
    errorCode: "",
    learnerState: null,
    timeline: null,
    profile: null,
  });

  /** 三端点并行拉取；任一失败置 errorCode 并清对应块（零假数据）。 */
  async function load(): Promise<void> {
    state.loading = true;
    state.errorCode = "";
    try {
      const [st, tl, pf] = await Promise.all([
        deps.get("/api/v1/learner/state") as Promise<LearnerStateBody>,
        deps.get("/api/v1/learner/timeline", { minutes: 60 }) as Promise<TimelineBody>,
        deps.get("/api/v1/learner/profile") as Promise<ProfileBody>,
      ]);
      state.learnerState = st;
      state.timeline = tl;
      state.profile = pf;
    } catch (e) {
      const err = e as { code?: string };
      state.errorCode = err.code || "NETWORK_OFFLINE";
      state.learnerState = null;
      state.timeline = null;
      state.profile = null;
    } finally {
      state.loading = false;
    }
  }

  return { state, load };
}
