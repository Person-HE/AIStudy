// 学习页流程状态机（T-046；frontend-design §3.5/§7、interaction-spec §5）。
// 壳层逻辑进 services 惯例落位（与 diagnosis.ts/plans.ts 同口径，任务件清单仅列页面+组件）。
// 职责：lesson 五段聚合拉取+四模式 JSON 解析、pending/queued 存在时 2s 轮询（jobs 口径）；
// last_lp_id 恢复位（frontend §7，AC-002-2）；study_seconds 采样聚合（MediaCard 30s 采样喂入）；
// POST complete 后跳今日清单下一未掌握 LP；QA 面板流（GET /points/{id}/qa SSE，T-044 帧）；
// 离线禁用由页面经 session.offline 驱动流转；正文不进 localStorage（B19）。
import { reactive } from "vue";
import { apiGet, apiPost } from "./api";
import { openSSE, type SSEHandle } from "./sse";

export interface LpBrief {
  lp_id: number;
  title: string;
  est_minutes: number;
  status: string;
  mastery: string;
}
// 知识类型驱动改造：学习点内多类型片段并存（payload 按 knowledge_type 结构化；旧数据缺省回退）
export type KnowledgeType =
  | "fact"
  | "concept"
  | "principle"
  | "procedure"
  | "structure"
  | "formula"
  | "comparison"
  | "strategy";

export interface LessonPoint {
  heading: string;
  knowledge_type?: KnowledgeType;
  body: string;
  payload?: Record<string, unknown> | null;
  formula?: string | null;
  example?: string | null;
}
export interface LessonContent {
  title: string;
  overview: string;
  points: LessonPoint[];
  summary: string;
}
export interface TextBlock {
  status: "pending" | "ready" | "failed";
  job_id?: number;
  error_code?: string;
}
export interface MediaBlock {
  media_id?: number;
  status: "queued" | "running" | "ready" | "failed";
  progress?: number;
  file_url?: string;
  error_code?: string;
}
export interface Lesson {
  lp: LpBrief;
  original_text: string;
  text: TextBlock;
  video: MediaBlock;
  animation: MediaBlock;
}

export interface QaMsg {
  role: "user" | "ai";
  text: string;
  streaming?: boolean;
}
export interface QaError {
  code: string;
  message: string;
  suggestions?: { kb_id: number; name: string }[];
}

export type MediaType = "video" | "animation";

export interface TodayItem {
  checklist_item_id: number;
  done: boolean;
  points: { lp_id: number; title: string; est_minutes: number; status: string; kb_id: number }[];
}

export interface LearnDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  post: (path: string, body?: unknown) => Promise<unknown>;
  sse: (
    path: string,
    opts: {
      method?: "GET" | "POST";
      params?: Record<string, string>;
      lastEventId?: string;
      onEvent: (e: QaSSEEvent) => void;
    },
  ) => SSEHandle;
  every: (fn: () => void, ms: number) => number;
  stop: (id: number) => void;
  toast: (message: string, type?: "info" | "error") => void;
}

type QaSSEEvent =
  | { type: "token"; text: string }
  | { type: "done"; data?: unknown }
  | { type: "error"; code: string; message: string; data?: Record<string, unknown> };

const POLL_MS = 2000; // 规则 2：2s 轮询（jobs/lesson）

const defaultDeps: LearnDeps = {
  get: (path, params) => apiGet(path, params),
  post: (path, body) => apiPost(path, body),
  sse: (path, opts) =>
    openSSE(path, {
      method: opts.method ?? "GET",
      params: opts.params,
      lastEventId: opts.lastEventId,
      onEvent: opts.onEvent,
    }),
  every: (fn, ms) => window.setInterval(fn, ms),
  stop: (id) => window.clearInterval(id),
  toast: (message, type = "info") =>
    window.dispatchEvent(new CustomEvent("app:toast", { detail: { type, message } })),
};

export interface LearnState {
  lpId: number;
  loading: boolean;
  lessonError: string;
  lessonErrorCode: string;
  lesson: Lesson | null;
  content: LessonContent | null; // 四模式解析结果（original_text JSON）；null=纯文本回退
  studySeconds: number; // MediaCard 30s 采样聚合（complete body 数据源——T-047 rule 5）
  completing: boolean;
  completeError: string;
  qaOpen: boolean;
  qaMessages: QaMsg[];
  qaStreaming: string;
  qaBusy: boolean;
  qaError: QaError | null;
}

export function createLearnFlow(inject: LearnDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<LearnState>({
    lpId: 0,
    loading: false,
    lessonError: "",
    lessonErrorCode: "",
    lesson: null,
    content: null,
    studySeconds: 0,
    completing: false,
    completeError: "",
    qaOpen: false,
    qaMessages: [],
    qaStreaming: "",
    qaBusy: false,
    qaError: null,
  });

  let lessonPoller: number | null = null; // media/text 状态精轮询共用（GET lesson 2s）
  let jobPoller: number | null = null; // text pending 的 job 直查（GET /jobs/{id} 2s）
  let qaHandle: SSEHandle | null = null;
  let qaLastQ = "";
  let qaLastEventId = "";

  function clearPollers(): void {
    if (lessonPoller !== null) {
      deps.stop(lessonPoller);
      lessonPoller = null;
    }
    if (jobPoller !== null) {
      deps.stop(jobPoller);
      jobPoller = null;
    }
  }

  function parseContent(raw: string): LessonContent | null {
    const t = raw.trim();
    if (!t.startsWith("{")) return null; // 非四模式 JSON → 纯文本回退
    try {
      const obj = JSON.parse(t) as LessonContent;
      return obj && obj.title && Array.isArray(obj.points) ? obj : null;
    } catch {
      return null;
    }
  }

  function applyLesson(lesson: Lesson): void {
    state.lesson = lesson;
    state.content = parseContent(lesson.original_text ?? "");
    clearPollers();
    // 规则 2：存在进行中媒体 → GET lesson 2s 精轮询（进度/状态翻转）
    const mediaBusy =
      lesson.video.status === "queued" ||
      lesson.video.status === "running" ||
      lesson.animation.status === "queued" ||
      lesson.animation.status === "running";
    if (mediaBusy) lessonPoller = deps.every(() => void refresh(), POLL_MS);
    // 规则 1：text pending 有 job_id → GET /jobs/{id} 2s 直查，终止态回拉 lesson
    if (lesson.text.status === "pending" && lesson.text.job_id) {
      const jobId = lesson.text.job_id;
      jobPoller = deps.every(() => void pollTextJob(jobId), POLL_MS);
    }
  }

  async function refresh(): Promise<void> {
    try {
      const lesson = (await deps.get(`/api/v1/points/${state.lpId}/lesson`)) as Lesson;
      applyLesson(lesson);
    } catch {
      /* 轮询期瞬时失败静默（下一 tick 重试）；enter 首拉失败才入 lessonError */
    }
  }

  async function pollTextJob(jobId: number): Promise<void> {
    try {
      const job = (await deps.get(`/api/v1/jobs/${jobId}`)) as { status: string };
      if (job.status === "done" || job.status === "failed") {
        if (jobPoller !== null) {
          deps.stop(jobPoller);
          jobPoller = null;
        }
        await refresh();
      }
    } catch {
      /* 静默重试 */
    }
  }

  /** 规则 1/3：进入页面（GET lesson 幂等副作用承接首访）+ last_lp_id 恢复位。 */
  async function enter(lpId: number): Promise<boolean> {
    clearPollers();
    state.lpId = lpId;
    state.loading = true;
    state.lessonError = "";
    state.lessonErrorCode = "";
    state.lesson = null;
    state.content = null;
    state.studySeconds = 0;
    closeQA();
    // 规则 3：localStorage 单键 last_lp_id（仅 learn 页写入；正文不缓存——B19）
    localStorage.setItem("last_lp_id", String(lpId));
    try {
      const lesson = (await deps.get(`/api/v1/points/${lpId}/lesson`)) as Lesson;
      state.loading = false;
      applyLesson(lesson);
      return true;
    } catch (e) {
      state.loading = false;
      const err = e as { code?: string; message?: string };
      state.lessonErrorCode = err.code ?? "";
      state.lessonError = err.message || "课件加载失败";
      return false;
    }
  }

  /** 规则 1：text failed → 重试（POST media {media_type:"text"}，#44 语义）。 */
  async function retryText(): Promise<void> {
    if (!state.lesson) return;
    try {
      const resp = (await deps.post(`/api/v1/points/${state.lpId}/lesson/media`, {
        media_type: "text",
      })) as { job_id?: number };
      const text = state.lesson.text;
      text.status = "pending";
      if (resp.job_id) text.job_id = resp.job_id;
      if (jobPoller !== null) deps.stop(jobPoller);
      if (text.job_id) {
        const jobId = text.job_id;
        jobPoller = deps.every(() => void pollTextJob(jobId), POLL_MS);
      }
    } catch {
      /* 表单级失败静默（#44 文案仍由 failed 态呈现，重试按钮可再点） */
    }
  }

  /** 规则 2：媒体「生成/重试」入口（POST media 202；queued/running 走精轮询）。 */
  async function startMedia(mediaType: MediaType): Promise<void> {
    if (!state.lesson) return;
    try {
      const block = state.lesson[mediaType];
      await deps.post(`/api/v1/points/${state.lpId}/lesson/media`, { media_type: mediaType });
      block.status = "queued";
      block.error_code = undefined;
      if (lessonPoller === null) lessonPoller = deps.every(() => void refresh(), POLL_MS);
    } catch {
      /* 失败保留现态（failed 态按钮可再点） */
    }
  }

  /** T-047 rule 5：video timeupdate 30s 采样 → 聚合 study_seconds（complete body 喂入）。 */
  function addSampledSeconds(seconds: number): void {
    if (seconds > 0) state.studySeconds += seconds;
  }

  /** 规则 4：
   * 「学完了」→ POST complete {study_seconds}（T-026；缺省交给后端 est×60）→
   * toast + 返回今日清单下一未掌握 lp（无 → 由页面回 /plan）。 */
  async function completeAndNext(): Promise<number | null> {
    if (!state.lesson || state.completing) return null;
    state.completing = true;
    state.completeError = "";
    try {
      await deps.post(`/api/v1/points/${state.lpId}/complete`, {
        ...(state.studySeconds > 0 ? { study_seconds: state.studySeconds } : {}),
      });
      state.completing = false;
      const lp = state.lesson.lp;
      lp.status = "待检"; // chip 即时更新（验收 2）
      deps.toast("已标记学完");
      const today = (await deps.get("/api/v1/today")) as { items: TodayItem[] };
      const all = today.items.flatMap((it) => it.points);
      const idx = all.findIndex((p) => p.lp_id === state.lpId);
      if (idx >= 0) {
        for (const p of [...all.slice(idx + 1), ...all.slice(0, idx)]) {
          if (["未学", "学习中", "需复习"].includes(p.status)) return p.lp_id;
        }
      }
      return null;
    } catch (e) {
      state.completing = false;
      const err = e as { message?: string };
      state.completeError = err.message || "标记学完失败，请重试";
      return null;
    }
  }

  /** 规则 4：「有疑问」→ QA 面板（SSEChat 组装；GET /points/{id}/qa，T-044 帧口径）。 */
  function toggleQA(open?: boolean): void {
    const next = open ?? !state.qaOpen;
    if (next === state.qaOpen) return;
    state.qaOpen = next;
    if (!next) closeQA();
  }

  function closeQA(): void {
    qaHandle?.close();
    qaHandle = null;
    state.qaBusy = false;
  }

  function ask(q: string): void {
    const text = q.trim();
    if (!text || state.qaBusy || !state.lesson) return; // 发送中/空输入不发（T-045 规则 1 联动）
    qaLastQ = text; // 重连复用同一问（Last-Event-ID 续传由 sse.ts 请求头承载）
    qaLastEventId = "";
    state.qaMessages.push({ role: "user", text });
    state.qaStreaming = "";
    state.qaError = null;
    state.qaBusy = true;
    openStream(text);
  }

  function openStream(q: string): void {
    qaHandle = deps.sse(`/api/v1/points/${state.lpId}/qa`, {
      method: "GET",
      params: { q },
      lastEventId: qaLastEventId,
      onEvent,
    });
  }

  function onEvent(e: QaSSEEvent): void {
    if (e.type === "token") {
      state.qaStreaming += e.text;
      return;
    }
    if (e.type === "done") {
      if (state.qaStreaming.trim()) {
        state.qaMessages.push({ role: "ai", text: state.qaStreaming, streaming: false });
      }
      state.qaStreaming = "";
      state.qaBusy = false;
      return;
    }
    // error：不落 assistant（越界/并发/失败）；保留 user 问句与历史（error 不截断历史）
    if (qaHandle) qaLastEventId = qaHandle.lastEventId;
    state.qaStreaming = "";
    state.qaBusy = false;
    const suggestions = (e.data?.suggestions as QaError["suggestions"]) ?? undefined;
    state.qaError = { code: e.code, message: e.message, suggestions };
  }

  /** InlineError 重试：复用同问重开（409 并发/网络断流语义）；越界重试由用户换问。 */
  function retryQA(): void {
    if (!qaLastQ || state.qaBusy) return;
    state.qaError = null;
    state.qaBusy = true;
    openStream(qaLastQ);
  }

  function clearStudySeconds(): void {
    state.studySeconds = 0;
  }

  return {
    state,
    enter,
    refresh,
    retryText,
    startMedia,
    addSampledSeconds,
    clearStudySeconds,
    completeAndNext,
    toggleQA,
    ask,
    retryQA,
    closeQA,
  };
}
