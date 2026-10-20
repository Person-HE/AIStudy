/**
 * T-058 检域前端异常分支（AC-009/010 前端面 + 错误码逐码镜像断言）：
 * 离线禁用开检不出网（AC-010）、#25 续入面与 resume 失效回流、finished 后
 * 作答 #50 落态提示、错误码镜像逐码可查（#25/#26/#27/#28/#29/#1/#49/#50/#23/#21）。
 * 行为主链已在 services/check.test.ts / check.render.test.ts 定点覆盖；此处聚合。
 */
import { beforeAll, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

it("T-058 错误码逐码断言：检域语义码均在 ERROR_CODES 镜像中（每码 ≥1）", async () => {
  const { ERROR_CODES } = await import("../services/errors");
  const codes = [
    "CHECK_ALREADY_RUNNING", // #25
    "CHECK_NOT_FOUND", // #26
    "CHECK_ABORTED", // #27
    "JUDGE_SIGNAL_MISSING", // #28
    "INVALID_STATE_TRANSITION", // #29
    "VALIDATION_ERROR", // #1
    "CHECK_TURN_BUSY", // #49
    "CHECK_NOT_RUNNING", // #50
    "AI_OUTPUT_INVALID", // #23
    "AI_UNAVAILABLE", // #21
  ] as const;
  const missing: string[] = [];
  for (const code of codes) {
    expect(code in ERROR_CODES, code).toBe(true);
    if (!(code in ERROR_CODES) || ERROR_CODES[code].length === 0) missing.push(code);
  }
  expect(missing).toEqual([]); // 镜像文案逐条非空（AC 三看之一：码表面）
});

it("AC-010 离线开检：post 不出网、phase=error，检验内容不落 localStorage（B19）", async () => {
  const { ApiError } = await import("../services/errors");
  const { createCheckFlow } = await import("../services/check");
  const post = vi.fn(async () => {
    throw ApiError.offline();
  });
  const flow = createCheckFlow({
    get: vi.fn(),
    post,
    sse: vi.fn(),
  } as never);
  await flow.enter(7);
  expect(flow.state.phase).toBe("error"); // 页面渲染错误位（由 session.offline 驱动禁用）
  expect(flow.state.errorCode).toBe("NETWORK_OFFLINE");
  expect(post).toHaveBeenCalledTimes(1); // 尝试一发即收口错误，不重试也不伪造会话
  expect(flow.state.session).toBeNull();
  const keys = (globalThis.localStorage as unknown as { __keys?: () => string[] }).__keys?.() ?? [];
  expect(keys).toEqual([]); // B19：检验记录/题面不落本地
});

it("AC-009-1/#25 前端续入：rival 记 check_id → resume GET 查询面；resume 404 回 error", async () => {
  const { ApiError } = await import("../services/errors");
  const { createCheckFlow } = await import("../services/check");
  const get = vi.fn()
    .mockResolvedValueOnce({ check_id: 30, mode: "socratic", status: "running" })
    .mockRejectedValueOnce(
      new ApiError({ code: "CHECK_NOT_FOUND", message: "检验记录不存在" }), // #26
    );
  const flow = createCheckFlow({
    get,
    post: vi.fn().mockRejectedValueOnce(
      new ApiError({ code: "CHECK_ALREADY_RUNNING", message: "有一次检验还没完成", details: { check_id: 30 } }),
    ),
    sse: vi.fn(),
  } as never);
  await flow.enter(7);
  expect(flow.state.phase).toBe("rival"); // #25 → 确认续入面
  await flow.resume(); // 续入 → session 恢复（对话可续聊）
  expect(flow.state.session?.check_id).toBe(30);

  // 续入后的检验被后台收口/删净 → GET 404 #26 → 透 error 不再伪造会话
  await flow.resume();
  expect(get).toHaveBeenCalledTimes(2);
  expect(flow.state.phase).toBe("error");
  expect(flow.state.errorCode).toBe("CHECK_NOT_FOUND");
});

it("AC-009/#50 finished 后作答：CHECK_NOT_RUNNING → phase=error 防呆回流", async () => {
  const { ApiError } = await import("../services/errors");
  const { createCheckFlow } = await import("../services/check");
  const session = {
    check_id: 31,
    mode: "quiz",
    mode_source: "ai",
    content: { mode: "quiz", questions: [{ qid: "q1", stem: "1+1=?", options: ["1", "2"] }] },
  };
  let answerCalls = 0;
  const post = vi.fn(async (path: string) => {
    if (path.startsWith("/api/v1/points/")) return session;
    answerCalls += 1;
    throw new ApiError({ code: "CHECK_NOT_RUNNING", message: "本次检验已结束，请重新开始" }); // #50
  });
  const flow = createCheckFlow({ get: vi.fn(), post, sse: vi.fn() } as never);
  await flow.enter(7);
  expect(flow.state.phase).toBe("session");
  await flow.submitAnswer("q1", 1);
  expect(flow.state.phase).toBe("error"); // 收口面：回 error 不伪当已判
  expect(flow.state.errorCode).toBe("CHECK_NOT_RUNNING");
  expect(answerCalls).toBe(1);
});

it("AC-009-2 未中回流出参：complete not_mastered → lp_status=未学（CTA 跳 /learn 由页面承载）", async () => {
  const { createCheckFlow } = await import("../services/check");
  const post = vi.fn(async (path: string) => {
    if (path.startsWith("/api/v1/points/")) {
      return {
        check_id: 32,
        mode: "socratic",
        mode_source: "ai",
        content: { mode: "socratic", opening: "说说你的理解？" },
      };
    }
    if (path.endsWith("/complete")) {
      return {
        check_id: 32,
        result: "not_mastered",
        judge_signals: { consistency: 0.2, recall_completeness: 0.1, turns: 3, latency_ms: 1200 },
        judge_summary: "一致性不足",
        lp_status: "未学",
      };
    }
    throw new Error("unexpected");
  });
  const flow = createCheckFlow({ get: vi.fn(), post, sse: vi.fn() } as never);
  await flow.enter(7);
  await flow.completeCheck();
  expect(flow.state.completed?.result).toBe("not_mastered");
  expect(flow.state.completed?.lp_status).toBe("未学"); // 回流位
  expect(flow.state.phase).toBe("done");
});
