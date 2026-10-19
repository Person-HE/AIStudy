// 诊断页流程状态机（T-027 规则 2/4；frontend-design §3.2）。
// 逻辑与视图分离：本模块只持状态与动作，Diagnose.vue 接线渲染（与 T-012 toast 同口径）。
// 状态机 idle → chatting(SSE token) → test(题目列表) → done(level_assess/score/advice)。
// 偏差登记：任务件文件清单仅列页面+两组件，此处按项目既有"壳层逻辑进 services/"惯例落位。
import { reactive } from "vue";
import { apiPost } from "./api";
import { openSSE, type SSEHandle } from "./sse";
import { ERROR_CODES } from "./errors";

export type DiagStage = "idle" | "chatting" | "test" | "done";

export interface ChatMsg {
  role: "user" | "ai";
  text: string;
}

export interface TestItem {
  qid: string;
  stem: string;
  options: string[];
}

export interface DiagnosisResult {
  diagnostic_id: number;
  level_assess: string;
  score: number;
  advice: string;
}

export interface DoneData {
  kind: "question" | "test_ready";
  test?: TestItem[];
}

export interface FlowDeps {
  post: (path: string, body?: unknown) => Promise<unknown>;
  sse: (
    path: string,
    opts: { body: unknown; onEvent: (e: SSEEventLike) => void },
  ) => { close(): void };
}

type SSEEventLike =
  | { type: "token"; text: string }
  | { type: "done"; data?: unknown }
  | { type: "error"; code: string; message: string };

const defaultDeps: FlowDeps = {
  post: (path, body) => apiPost(path, body),
  sse: (path, opts) => openSSE(path, { body: opts.body, onEvent: opts.onEvent }),
};

export interface DiagState {
  stage: DiagStage;
  sessionId: string;
  messages: ChatMsg[];
  streaming: string; // SSE 流式中的当前 AI 气泡
  test: TestItem[];
  answers: Record<string, string>;
  result: DiagnosisResult | null;
  formError: string; // 表单级提示（空输入 #6，不发请求）
  lastErrorCode: string; // 最近一次发起失败的码（页面据此置 aiDegraded 等域责任）
  sseError: { code: string; message: string } | null; // SSE error → 空态+重试
  busy: boolean; // 一轮 AI 回复进行中
}

export function createDiagnosisFlow(inject: FlowDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<DiagState>({
    stage: "idle",
    sessionId: "",
    messages: [],
    streaming: "",
    test: [],
    answers: {},
    result: null,
    formError: "",
    lastErrorCode: "",
    sseError: null,
    busy: false,
  });

  let handle: SSEHandle | null = null;
  let lastTurnContent = "";

  /** 规则 2：提交 goal_text → POST /diagnostics；空/纯空白 → 表单级提示不发请求（AC 验收 1）。 */
  async function start(goalText: string): Promise<boolean> {
    state.formError = "";
    state.lastErrorCode = "";
    if (!goalText.trim()) {
      // #6 表单级拦截（契约 §2），不出网
      state.formError = ERROR_CODES.DIAGNOSIS_INPUT_INSUFFICIENT;
      return false;
    }
    let resp: { session_id: string; first_question: string };
    try {
      resp = (await deps.post("/api/v1/diagnostics", { goal_text: goalText })) as {
        session_id: string;
        first_question: string;
      };
    } catch (e) {
      // 4xx 表单级展示（5xx 全局 toast 已由 api.ts 派发，不重复）；会话不建立，停留 idle 可复测
      const err = e as { code?: string; message?: string };
      state.lastErrorCode = err.code ?? "";
      state.formError = (err.code && ERROR_CODES[err.code]) || err.message || "发起诊断失败";
      return false;
    }
    state.sessionId = resp.session_id;
    state.stage = "chatting";
    state.messages.push({ role: "user", text: goalText });
    state.messages.push({ role: "ai", text: resp.first_question });
    return true;
  }

  /** 规则 2：每轮用户输入 → turns（SSE token 流）；done kind=question 继续对话（AC-003-2）。 */
  function sendTurn(content: string): void {
    if (!content.trim() || state.busy) return; // 空输入不发（TurnIn min_length=1）
    lastTurnContent = content;
    state.messages.push({ role: "user", text: content });
    state.streaming = "";
    state.sseError = null;
    state.busy = true;
    handle = deps.sse(`/api/v1/diagnostics/${state.sessionId}/turns`, {
      body: { content },
      onEvent,
    });
  }

  /** 规则 4：SSE error → 空态+「重试」，复测沿用同一 session_id 与原文。 */
  function retryTurn(): void {
    if (!lastTurnContent) return;
    const content = lastTurnContent;
    state.messages.pop(); // 撤回上次未完成的 user 气泡，重发再入流
    sendTurn(content);
  }

  function onEvent(e: SSEEventLike): void {
    if (e.type === "token") {
      state.streaming += e.text;
      return;
    }
    if (e.type === "done") {
      const data = (e.data ?? {}) as DoneData;
      if (state.streaming) {
        state.messages.push({ role: "ai", text: state.streaming });
      }
      state.streaming = "";
      state.busy = false;
      if (data.kind === "test_ready") {
        state.test = data.test ?? []; // ≤10 题（契约 §2）
        state.stage = "test";
      }
      // kind=question：留在 chatting 继续追问澄清（AC-003-2），不跳转
      return;
    }
    // error：线格式码表体（T-006 SSE error 帧），渲染空态+重试
    state.streaming = "";
    state.busy = false;
    state.sseError = { code: e.code, message: e.message };
  }

  function setAnswer(qid: string, choice: string): void {
    state.answers[qid] = choice;
  }

  function allAnswered(): boolean {
    return state.test.length > 0 && state.test.every((t) => state.answers[t.qid] !== undefined);
  }

  /** 规则 2：提交测试题 → POST complete → done 页（规则 3 展示三字段）。 */
  async function submitTest(): Promise<boolean> {
    if (!allAnswered()) return false;
    const testAnswers = state.test.map((t) => ({ qid: t.qid, answer: state.answers[t.qid] }));
    state.result = (await deps.post(`/api/v1/diagnostics/${state.sessionId}/complete`, {
      test_answers: testAnswers,
    })) as DiagnosisResult;
    state.stage = "done";
    return true;
  }

  function close(): void {
    handle?.close();
  }

  return { state, start, sendTurn, retryTurn, setAnswer, allAnswered, submitTest, close };
}
