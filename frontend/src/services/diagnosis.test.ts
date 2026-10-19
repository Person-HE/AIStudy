// 诊断流程状态机单测（T-027 验收 1/2/4 的逻辑层）：注入 fake deps，不出网。
// node 环境显式全局桩（T-010 口径，无 jsdom）。
import { beforeAll, describe, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

type Evt =
  | { type: "token"; text: string }
  | { type: "done"; data?: unknown }
  | { type: "error"; code: string; message: string };

interface Captured {
  path: string;
  body: unknown;
  onEvent: (e: Evt) => void;
}

function makeDeps(postImpl?: (path: string, body?: unknown) => Promise<unknown>) {
  const post = vi.fn(postImpl ?? (async () => ({})));
  const sseCalls: Captured[] = [];
  const sse = vi.fn((path: string, opts: { body: unknown; onEvent: (e: Evt) => void }) => {
    sseCalls.push({ path, body: opts.body, onEvent: opts.onEvent });
    return { close: () => {} };
  });
  return { deps: { post, sse }, post, sseCalls };
}

async function load() {
  const { createDiagnosisFlow } = await import("./diagnosis");
  return createDiagnosisFlow;
}

const START_RESP = { session_id: "s-abc", first_question: "你目前是什么基础？" };

describe("start（验收 1：空输入表单级提示不发请求）", () => {
  it("空白 goal_text → formError=#6 文案，post 0 次调用，stage 仍 idle", async () => {
    const createDiagnosisFlow = await load();
    const { deps, post } = makeDeps();
    const flow = createDiagnosisFlow(deps);
    await expect(flow.start("   ")).resolves.toBe(false);
    expect(post).not.toHaveBeenCalled();
    expect(flow.state.formError).toBe("请先用大白话说说你想学什么");
    expect(flow.state.stage).toBe("idle");
  });

  it("发起失败（5xx）→ 停留 idle、表单级提示=码表文案、lastErrorCode 供页面置 aiDegraded", async () => {
    const createDiagnosisFlow = await load();
    const { deps } = makeDeps(async () => {
      const { ApiError } = await import("./errors");
      throw new ApiError({ code: "AI_UNAVAILABLE", message: "AI 暂不可用，本地已学内容仍可查看" });
    });
    const flow = createDiagnosisFlow(deps);
    await expect(flow.start("学会 SQLite")).resolves.toBe(false);
    expect(flow.state.stage).toBe("idle");
    expect(flow.state.formError).toBe("AI 暂不可用，本地已学内容仍可查看");
    expect(flow.state.lastErrorCode).toBe("AI_UNAVAILABLE");
  });

  it("非空 → 201 后 stage=chatting，first_question 渲染为 AI 气泡", async () => {
    const createDiagnosisFlow = await load();
    const { deps, post } = makeDeps(async () => START_RESP);
    const flow = createDiagnosisFlow(deps);
    await expect(flow.start("学会 SQLite")).resolves.toBe(true);
    expect(post).toHaveBeenCalledWith("/api/v1/diagnostics", { goal_text: "学会 SQLite" });
    expect(flow.state.sessionId).toBe("s-abc");
    expect(flow.state.stage).toBe("chatting");
    expect(flow.state.messages).toEqual([
      { role: "user", text: "学会 SQLite" },
      { role: "ai", text: "你目前是什么基础？" },
    ]);
  });
});

describe("turns（验收 2：模糊目标追问不跳转；test_ready 出题；SSE error 重试同 session_id）", () => {
  it("done kind=question → 停留 chatting 继续对话（AC-003-2），token 流累积入气泡", async () => {
    const createDiagnosisFlow = await load();
    const { deps, sseCalls } = makeDeps(async () => START_RESP);
    const flow = createDiagnosisFlow(deps);
    await flow.start("学点东西");
    flow.sendTurn("就是想学");
    expect(sseCalls[0].path).toBe("/api/v1/diagnostics/s-abc/turns");
    expect(sseCalls[0].body).toEqual({ content: "就是想学" });
    sseCalls[0].onEvent({ type: "token", text: "那你有编程" });
    sseCalls[0].onEvent({ type: "token", text: "经验吗？" });
    expect(flow.state.streaming).toBe("那你有编程经验吗？");
    sseCalls[0].onEvent({ type: "done", data: { kind: "question" } });
    expect(flow.state.stage).toBe("chatting"); // 不跳转
    expect(flow.state.test).toEqual([]);
    expect(flow.state.streaming).toBe("");
    expect(flow.state.messages.at(-1)).toEqual({ role: "ai", text: "那你有编程经验吗？" });
    expect(flow.state.busy).toBe(false);
  });

  it("done kind=test_ready → stage=test 且题目入列", async () => {
    const createDiagnosisFlow = await load();
    const { deps, sseCalls } = makeDeps(async () => START_RESP);
    const flow = createDiagnosisFlow(deps);
    await flow.start("学会 SQLite");
    flow.sendTurn("零基础");
    const test = [{ qid: "t1", stem: "1+1=?", options: ["1", "2"] }];
    sseCalls[0].onEvent({ type: "done", data: { kind: "test_ready", test } });
    expect(flow.state.stage).toBe("test");
    expect(flow.state.test).toEqual(test);
  });

  it("error 帧 → sseError 置位；retryTurn 沿用同一 session_id 与原 content 重开", async () => {
    const createDiagnosisFlow = await load();
    const { deps, sseCalls } = makeDeps(async () => START_RESP);
    const flow = createDiagnosisFlow(deps);
    await flow.start("学会 SQLite");
    flow.sendTurn("零基础");
    sseCalls[0].onEvent({ type: "error", code: "AI_UNAVAILABLE", message: "AI 暂不可用" });
    expect(flow.state.sseError).toEqual({ code: "AI_UNAVAILABLE", message: "AI 暂不可用" });
    expect(flow.state.busy).toBe(false);
    flow.retryTurn();
    expect(sseCalls).toHaveLength(2);
    expect(sseCalls[1].path).toBe(sseCalls[0].path); // 同一 session_id
    expect(sseCalls[1].body).toEqual({ content: "零基础" });
    // 撤回后重发：user 气泡不重复
    expect(flow.state.messages.filter((m) => m.role === "user")).toHaveLength(2);
  });

  it("空轮次输入不发请求；busy 中不连发", async () => {
    const createDiagnosisFlow = await load();
    const { deps, sseCalls } = makeDeps(async () => START_RESP);
    const flow = createDiagnosisFlow(deps);
    await flow.start("学会 SQLite");
    flow.sendTurn("  ");
    expect(sseCalls).toHaveLength(0);
    flow.sendTurn("第一句");
    flow.sendTurn("第二句"); // busy=true 被忽略
    expect(sseCalls).toHaveLength(1);
  });
});

describe("submitTest（验收 3：提交→done 展示三字段）", () => {
  const RESULT = {
    diagnostic_id: 7,
    level_assess: "入门水平",
    score: 0.3,
    advice: "从基础概念开始",
  };

  async function toTestStage(makeDepsImpl?: (p: string, b?: unknown) => Promise<unknown>) {
    const createDiagnosisFlow = await load();
    const { deps, sseCalls, post } = makeDeps(makeDepsImpl);
    const flow = createDiagnosisFlow(deps);
    await flow.start("学会 SQLite");
    flow.sendTurn("零基础");
    sseCalls[0].onEvent({
      type: "done",
      data: {
        kind: "test_ready",
        test: [
          { qid: "t1", stem: "1+1=?", options: ["1", "2"] },
          { qid: "t2", stem: "2*3=?", options: ["5", "6"] },
        ],
      },
    });
    return { flow, post };
  }

  it("未答完 → 不发提交请求", async () => {
    const { flow, post } = await toTestStage();
    const callsBefore = post.mock.calls.length;
    flow.setAnswer("t1", "2");
    await expect(flow.submitTest()).resolves.toBe(false);
    expect(post.mock.calls.length).toBe(callsBefore);
    expect(flow.state.stage).toBe("test");
  });

  it("全部作答 → POST complete 契约体形，stage=done+结果三字段", async () => {
    const { flow, post } = await toTestStage(async (path) =>
      path.endsWith("/complete") ? RESULT : START_RESP,
    );
    flow.setAnswer("t1", "2");
    flow.setAnswer("t2", "6");
    await expect(flow.submitTest()).resolves.toBe(true);
    expect(post).toHaveBeenCalledWith("/api/v1/diagnostics/s-abc/complete", {
      test_answers: [
        { qid: "t1", answer: "2" },
        { qid: "t2", answer: "6" },
      ],
    });
    expect(flow.state.stage).toBe("done");
    expect(flow.state.result).toEqual(RESULT);
  });
});
