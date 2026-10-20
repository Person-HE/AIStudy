// 检验页流程状态机（T-056；frontend-design §2/§3.6、interaction-spec §6、business-flows §6.1）。
// 壳层逻辑进 services 惯例落位（learn.ts/plans.ts 同口径）。
// 职责：开检 POST /points/{lpId}/checks（mode 省略=AI 决策点⑤；传 mode=user 覆盖）→
// 按 mode 渲染；对话检（socratic/feynman）走 turns SSE（每轮 streaming 气泡）；
// 客观题/游戏逐题 POST answers（题集外 qid 前端预拦截——T-057 联测面）；
// 结束检验 POST complete（判定回执=结果页）；abort 确认收口（T-055）；
// CHECK_ALREADY_RUNNING(#25) → 确认续入同一 check_id（GET 查询面，rule 4）。
// 离线禁用由页面经 session.offline 驱动；检验内容不进 localStorage（B19）。
import { reactive } from "vue";
import { apiGet, apiPost } from "./api";
import { openSSE, type SSEHandle } from "./sse";
import { ApiError } from "./errors";

export type CheckMode = "socratic" | "feynman" | "quiz" | "game";

export interface CheckQuestion {
  qid: string;
  stem: string;
  options: string[];
}

export interface CheckContent {
  mode: CheckMode;
  opening?: string;
  game_type?: string;
  questions?: CheckQuestion[];
}

export interface CheckSession {
  check_id: number;
  mode: CheckMode;
  mode_source: "ai" | "user";
  content: CheckContent;
}

export interface JudgeSignals {
  consistency: number;
  recall_completeness: number;
  turns: number;
  latency_ms: number;
}

export interface CompleteResp {
  check_id: number;
  result: "mastered" | "not_mastered";
  judge_signals: JudgeSignals | null;
  judge_summary: string;
  lp_status: string;
}

export interface CheckMsg {
  role: "user" | "ai";
  text: string;
  streaming?: boolean;
}

export interface CheckChatError {
  code: string;
  message: string;
}

export interface AnswerMark {
  index: number;
  correct: boolean;
}

export type CheckPhase = "loading" | "rival" | "session" | "done" | "aborted" | "error";

export interface CheckState {
  lpId: number;
  phase: CheckPhase;
  error: string;
  errorCode: string;
  session: CheckSession | null;
  rivalId: number; // CHECK_ALREADY_RUNNING 详情（rule 4：确认续入）
  resumeInfo: { check_id: number; mode: string; status: string } | null;
  msgs: CheckMsg[]; // 对话检（opening+每轮）
  streaming: string;
  busy: boolean;
  chatError: CheckChatError | null;
  answers: Record<string, AnswerMark>; // 即时反馈（T-053 契约体 correct）
  answeringQid: string;
  lastSignals: { consistency: number; recall_completeness: number } | null;
  completing: boolean;
  completed: CompleteResp | null;
  abortConfirm: boolean;
  aborting: boolean;
}

export interface CheckDeps {
  get: (path: string) => Promise<unknown>;
  post: (path: string, body?: unknown) => Promise<unknown>;
  sse: (
    path: string,
    opts: {
      body?: unknown;
      lastEventId?: string;
      onEvent: (e: CheckSSEEvent) => void;
    },
  ) => SSEHandle;
}

type CheckSSEEvent =
  | { type: "token"; text: string }
  | { type: "done"; data?: unknown }
  | { type: "error"; code: string; message: string; data?: Record<string, unknown> };

const defaultDeps: CheckDeps = {
  get: (path) => apiGet(path),
  post: (path, body) => apiPost(path, body),
  sse: (path, opts) =>
    openSSE(path, { method: "POST", body: opts.body, lastEventId: opts.lastEventId, onEvent: opts.onEvent }),
};

export function createCheckFlow(inject: CheckDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<CheckState>({
    lpId: 0,
    phase: "loading",
    error: "",
    errorCode: "",
    session: null,
    rivalId: 0,
    resumeInfo: null,
    msgs: [],
    streaming: "",
    busy: false,
    chatError: null,
    answers: {},
    answeringQid: "",
    lastSignals: null,
    completing: false,
    completed: null,
    abortConfirm: false,
    aborting: false,
  });

  let turnHandle: SSEHandle | null = null;
  let turnLastEventId = "";

  /** rule 1：POST /points/{lpId}/checks（mode 省略=AI 选用）；#25 → 确认续入面。 */
  async function enter(lpId: number, mode?: CheckMode): Promise<void> {
    closeTurn();
    state.lpId = lpId;
    state.phase = "loading";
    state.error = "";
    state.errorCode = "";
    state.session = null;
    state.rivalId = 0;
    state.resumeInfo = null;
    state.msgs = [];
    state.streaming = "";
    state.busy = false;
    state.chatError = null;
    state.answers = {};
    state.answeringQid = "";
    state.lastSignals = null;
    state.completed = null;
    state.abortConfirm = false;
    state.aborting = false;
    try {
      const resp = (await deps.post(`/api/v1/points/${lpId}/checks`, mode ? { mode } : {})) as CheckSession;
      state.session = resp;
      state.phase = "session";
      if (resp.content.opening) {
        state.msgs.push({ role: "ai", text: resp.content.opening });
      }
    } catch (e) {
      if (e instanceof ApiError && (e as ApiError).code === "CHECK_ALREADY_RUNNING") {
        state.rivalId = Number((e as ApiError).details?.check_id ?? 0);
        state.phase = "rival";
        return;
      }
      const err = e as { code?: string; message?: string };
      state.phase = "error";
      state.errorCode = err.code ?? "";
      state.error = err.message || "开检失败，请重试";
    }
  }

  /** rule 4：CHECK_ALREADY_RUNNING 确认续入（同一 check_id；GET 查询面）。 */
  async function resume(): Promise<void> {
    if (!state.rivalId) return;
    try {
      const info = (await deps.get(`/api/v1/checks/${state.rivalId}`)) as {
        check_id: number;
        mode: CheckMode;
        status: string;
      };
      state.resumeInfo = info;
      // 续入面不重下发 content（契约 GET 无该字段）：对话检可续聊，客观题直接收口；
      // 需要题面时切模式重开（T-051 rule 5：user 覆盖=同一 check_id 重出 content）。
      state.session = {
        check_id: info.check_id,
        mode: info.mode,
        mode_source: "user",
        content: { mode: info.mode },
      };
      state.phase = "session";
    } catch (e) {
      const err = e as { code?: string; message?: string };
      state.phase = "error";
      state.errorCode = err.code ?? "";
      state.error = err.message || "进行中的检验已失效";
    }
  }

  /** rule 2：mode chip 切换（user 覆盖入口；T-051 rule 5 同 check_id 200 更新）。 */
  async function switchMode(mode: CheckMode): Promise<void> {
    await enter(state.lpId, mode);
  }

  /** 对话检每轮：POST /checks/{id}/turns（SSE；token→done{turn_index,signals}）。 */
  function sendTurn(content: string): void {
    if (!state.session || state.busy) return;
    const text = content.trim();
    if (!text || state.completed) return;
    state.chatError = null;
    state.msgs.push({ role: "user", text });
    state.streaming = "";
    state.busy = true;
    turnLastEventId = "";
    openTurn(text);
  }

  function openTurn(content: string): void {
    turnHandle = deps.sse(`/api/v1/checks/${state.session!.check_id}/turns`, {
      body: { content },
      lastEventId: turnLastEventId,
      onEvent,
    });
  }

  function onEvent(e: CheckSSEEvent): void {
    if (e.type === "token") {
      state.streaming += e.text;
      return;
    }
    if (e.type === "done") {
      const data = (e.data ?? {}) as { turn_index?: number; signals?: { consistency: number; recall_completeness: number } };
      if (state.streaming.trim()) {
        state.msgs.push({ role: "ai", text: state.streaming, streaming: false });
      }
      state.streaming = "";
      state.busy = false;
      if (data.signals) state.lastSignals = data.signals;
      return;
    }
    // error 帧：不落 assistant；user 轮保留可重试（AI 失败 session 保持 running 可续）
    if (turnHandle) turnLastEventId = turnHandle.lastEventId;
    state.streaming = "";
    state.busy = false;
    state.chatError = { code: e.code, message: e.message };
  }

  function retryTurn(): void {
    const lastUser = [...state.msgs].reverse().find((m) => m.role === "user");
    if (!lastUser || state.busy || state.completed) return;
    state.chatError = null;
    state.busy = true;
    state.streaming = "";
    turnLastEventId = "";
    openTurn(lastUser.text);
  }

  /** 客观题/游戏逐题：POST /answers {qid, answer_index}；题集外 qid 前端预拦截。 */
  async function submitAnswer(qid: string, answerIndex: number): Promise<void> {
    if (!state.session || state.completed || state.answeringQid) return;
    const qs = state.session.content.questions ?? [];
    if (!qs.some((q) => q.qid === qid)) {
      // 前端预拦截（T-057 rule 4 联测面）：题集外 qid 不出网
      state.chatError = { code: "VALIDATION_ERROR", message: "题目编号不在本次检验题集内" };
      return;
    }
    state.answeringQid = qid;
    try {
      const resp = (await deps.post(`/api/v1/checks/${state.session.check_id}/answers`, {
        qid,
        answer_index: answerIndex,
      })) as { qid: string; correct: boolean; turn_index: number };
      state.answers[qid] = { index: answerIndex, correct: !!resp.correct };
      state.answeringQid = "";
      state.chatError = null;
    } catch (e) {
      state.answeringQid = "";
      const err = e as { code?: string; message?: string };
      if (err.code === "CHECK_NOT_RUNNING") {
        state.completed = null;
        state.phase = "error";
        state.errorCode = err.code ?? "";
        state.error = err.message || "本次检验已结束，请重新开始";
        return;
      }
      state.chatError = { code: err.code ?? "INTERNAL_ERROR", message: err.message ?? "作答失败，请重试" };
    }
  }

  /** 结束检验：POST /complete {final_answer?}（对话类终局补充；T-054 判定收口）。 */
  async function completeCheck(finalAnswer?: string): Promise<void> {
    if (!state.session || state.completing || state.completed) return;
    state.completing = true;
    try {
      closeTurn();
      const body = finalAnswer && finalAnswer.trim() ? { final_answer: finalAnswer.trim() } : {};
      const resp = (await deps.post(`/api/v1/checks/${state.session.check_id}/complete`, body)) as CompleteResp;
      state.completed = resp;
      state.phase = "done";
      state.completing = false;
    } catch (e) {
      state.completing = false;
      const err = e as { code?: string; message?: string };
      state.chatError = { code: err.code ?? "INTERNAL_ERROR", message: err.message ?? "判定失败，可重试" };
    }
  }

  /** abort 确认收口（T-055）：页面在确认后才调用；AP 后 LP 回待检并退出。 */
  async function abort(): Promise<boolean> {
    if (!state.session || state.aborting) return false;
    state.aborting = true;
    try {
      closeTurn();
      await deps.post(`/api/v1/checks/${state.session.check_id}/abort`, {});
      state.phase = "aborted";
      state.aborting = false;
      return true;
    } catch {
      state.aborting = false;
      return false;
    }
  }

  function requestAbortConfirm(open: boolean): void {
    state.abortConfirm = open;
  }

  function closeTurn(): void {
    turnHandle?.close();
    turnHandle = null;
    state.busy = false;
  }

  function close(): void {
    closeTurn();
  }

  return {
    state,
    enter,
    resume,
    switchMode,
    sendTurn,
    retryTurn,
    submitAnswer,
    completeCheck,
    abort,
    requestAbortConfirm,
    close,
  };
}
