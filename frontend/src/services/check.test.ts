// 检验流程状态机单测（T-056 验收逻辑层）：注入 fake deps，不出网（learn.test.ts 口径）。
// 覆盖：enter 开检/#25 续入确认/switchMode 覆盖重开/sendTurn SSE 流 token/done signals/
// error 帧不落 assistant + 保留 user 轮可重试/submitAnswer 题集外预拦截正确落牌/
// complete 收口结果、abort 收口，检验内容不落 localStorage（B19）。
import { beforeAll, describe, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  const store = new Map<string, string>();
  const setCalls: string[] = [];
  globalThis.localStorage = {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => {
      store.set(k, String(v));
      setCalls.push(k);
    },
    removeItem: (k: string) => store.delete(k),
    __keys: () => [...new Set(setCalls)],
  } as never;
});

const QUIZ_SESSION = {
  check_id: 31,
  mode: "quiz",
  mode_source: "ai",
  content: {
    mode: "quiz",
    questions: [
      { qid: "q1", stem: "一次函数的定义是？", options: ["kx+b", "x²"] },
      { qid: "q2", stem: "斜率代表？", options: ["变化快慢"] },
    ],
  },
};

const CHAT_SESSION = {
  check_id: 32,
  mode: "socratic",
  mode_source: "ai",
  content: { mode: "socratic", opening: "什么是参数？" },
};

function makeDeps() {
  const sseCalls: { path: string; opts: Record<string, unknown> }[] = [];
  const get = vi.fn(async (path: string) => {
    if (path.startsWith("/api/v1/checks/")) {
      return { check_id: 30, mode: "socratic", status: "running" };
    }
    throw Object.assign(new Error("404"), { code: "RESOURCE_NOT_FOUND", message: "资源不存在" });
  }) as never;
  const post = vi.fn(async (path: string, body?: unknown) => {
    if (path.endsWith("/checks") && path.startsWith("/api/v1/points/")) {
      if (body && (body as { mode?: string }).mode) {
        return { ...QUIZ_SESSION, mode: "game", mode_source: "user", content: { ...QUIZ_SESSION.content, mode: "game", game_type: "quiz_fruit" } };
      }
      return QUIZ_SESSION;
    }
    if (path.endsWith("/answers")) {
      return { qid: (body as { qid: string }).qid, correct: (body as { answer_index: number }).answer_index === 0, turn_index: 2 };
    }
    if (path.endsWith("/complete")) {
      return {
        check_id: 31,
        result: "mastered",
        judge_signals: { consistency: 0.86, recall_completeness: 0.8, turns: 3, latency_ms: 42100 },
        judge_summary: "概念还原准确，要点齐全",
        lp_status: "已掌握",
      };
    }
    if (path.endsWith("/abort")) return { check_id: 31 };
    throw Object.assign(new Error("500"), { code: "INTERNAL_ERROR", message: "出错了" });
  }) as never;
  const handlers: { onEvent: (e: unknown) => void }[] = [];
  const sse = vi.fn((path: string, opts: Record<string, unknown>) => {
    sseCalls.push({ path, opts });
    handlers.push({ onEvent: opts.onEvent as (e: unknown) => void });
    return { close: () => {}, lastEventId: "ev-3" };
  }) as never;
  const deps = { get, post, sse };
  return { deps, get, post, sseCalls, handlers };
}

async function load() {
  const { createCheckFlow } = await import("./check");
  return createCheckFlow;
}

describe("enter / resume（rule 1/4）", () => {
  it("开检 AI 决策（body 无 mode）→ 渲染 quiz；#25 → rival 面记录 rivalId；resume=GET 续入", async () => {
    const createCheckFlow = await load();
    const { deps, post, get } = makeDeps();
    const { ApiError } = await import("./errors");
    (post as ReturnType<typeof vi.fn>).mockImplementationOnce(async () => {
      throw new ApiError({
        code: "CHECK_ALREADY_RUNNING",
        message: "有一次检验还没完成",
        details: { check_id: 30 },
      });
    });
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    expect(flow.state.phase).toBe("rival");
    expect(flow.state.rivalId).toBe(30); // 同一 check_id 续入
    await flow.resume();
    expect(get).toHaveBeenCalledWith("/api/v1/checks/30");
    expect(flow.state.phase).toBe("session");
    expect(flow.state.session?.check_id).toBe(30); // 续入不重下发 content（GET 无该字段）
  });

  it("开检成功：session 入场、opening 首气泡；无 mode 字段的 body 省略（AI 决策）", async () => {
    const createCheckFlow = await load();
    const { deps, post } = makeDeps();
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    expect(flow.state.phase).toBe("session");
    expect(flow.state.session?.mode).toBe("quiz");
    expect(flow.state.msgs).toEqual([]); // opening 仅对话检
    expect((post as ReturnType<typeof vi.fn>).mock.calls[0]).toEqual(["/api/v1/points/7/checks", {}]);
  });

  it("对话检 opening 落首气泡（rule 2/判据）", async () => {
    const createCheckFlow = await load();
    const { deps, post } = makeDeps();
    (post as ReturnType<typeof vi.fn>).mockResolvedValueOnce(CHAT_SESSION);
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    expect(flow.state.session?.mode).toBe("socratic");
    expect(flow.state.msgs).toEqual([{ role: "ai", text: "什么是参数？" }]);
  });
});

describe("turns 流（对话检）", () => {
  it("sendTurn：user 轮+token 增量+done signals 落 lastSignals；AI 气泡收尾", async () => {
    const createCheckFlow = await load();
    const { deps, sseCalls, handlers } = makeDeps();
    (deps.post as ReturnType<typeof vi.fn>).mockResolvedValueOnce(CHAT_SESSION);
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    flow.sendTurn("我看到 k 乘 x 加 b");
    expect(sseCalls[0].path).toBe("/api/v1/checks/32/turns");
   handlers[0].onEvent({ type: "token", text: "你难" });
    handlers[0].onEvent({ type: "token", text: "先回想定义" });
    handlers[0].onEvent({
      type: "done",
      data: { turn_index: 1, signals: { consistency: 0.5, recall_completeness: 0.4 } },
    });
    await Promise.resolve();
    expect(flow.state.busy).toBe(false);
    expect(flow.state.lastSignals).toEqual({ consistency: 0.5, recall_completeness: 0.4 });
    expect(flow.state.msgs.map((m) => m.role)).toEqual(["ai", "user", "ai"]);
    expect(flow.state.msgs[2].text).toBe("你难先回想定义");
    expect(typeof flow.state.msgs[2].text).toBe("string");
  });

  it("error 帧：不落 assistant、user 轮保留可重试（retryHTTP 同问）", async () => {
    const createCheckFlow = await load();
    const { deps, sseCalls, handlers } = makeDeps();
    (deps.post as ReturnType<typeof vi.fn>).mockResolvedValueOnce(CHAT_SESSION);
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    flow.sendTurn("卡住了");
    handlers[0].onEvent({ type: "error", code: "AI_TIMEOUT", message: "AI 响应超时" });
    await Promise.resolve();
    expect(flow.state.busy).toBe(false);
    expect(flow.state.msgs.map((m) => m.role)).toEqual(["ai", "user"]); // AI 失败会话保持可续
    expect(flow.state.chatError?.code).toBe("AI_TIMEOUT");
    // 重试同问（发出第二次 turns SSE）
    flow.retryTurn();
    expect(sseCalls.length).toBe(2);
    expect(sseCalls[1].path).toBe("/api/v1/checks/32/turns");
  });
});

describe("submitAnswer / completeCheck / abort", () => {
  it("作答落牌 correct 反馈；题集外 qid 前端预拦截（不出网）", async () => {
    const createCheckFlow = await load();
    const { deps, post } = makeDeps();
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    await flow.submitAnswer("q1", 0);
    expect(flow.state.answers["q1"]).toEqual({ index: 0, correct: true });
    await flow.submitAnswer("q999", 1); // 题集外
    expect(flow.state.chatError?.code).toBe("VALIDATION_ERROR");
    expect((post as ReturnType<typeof vi.fn>).mock.calls.filter((c) => String(c[0]).endsWith("/answers")).length).toBe(1);
  });

  it("complete 收口 done 面；abort 走确认收口回待检；检验内容不落 localStorage（B19）", async () => {
    const createCheckFlow = await load();
    const { deps } = makeDeps();
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    await flow.completeCheck();
    expect(flow.state.phase).toBe("done");
    expect(flow.state.completed?.result).toBe("mastered");
    expect(flow.state.completed?.judge_summary).toContain("要点齐全");
    const keys = (globalThis.localStorage as unknown as { __keys: () => string[] }).__keys();
    expect(keys).toEqual([]); // B19：检验记录/题面不落本地
    await flow.enter(7);
    void deps;
    expect(await flow.abort()).toBe(true);
    expect(flow.state.phase).toBe("aborted");
  });

  it("switchMode（R3 覆盖入口）：POST 同口径带 mode（T-051 rule 5 更新）", async () => {
    const createCheckFlow = await load();
    const { deps, post } = makeDeps();
    const flow = createCheckFlow(deps as never);
    await flow.enter(7);
    await flow.switchMode("game");
    const calls = (post as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls[calls.length - 1]).toEqual(["/api/v1/points/7/checks", { mode: "game" }]);
    expect(flow.state.session?.mode).toBe("game");
    expect(flow.state.session?.mode_source).toBe("user"); // user 覆盖态（R3）
  });
});
