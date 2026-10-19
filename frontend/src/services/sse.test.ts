// SSE 客户端单测（T-010 验收：解析 token/done/error 三帧）。
import { beforeAll, expect, it, vi } from "vitest";

const ORIGIN = "http://127.0.0.1:8787";
let fetchImpl: ReturnType<typeof vi.fn>;
let lastRequest: { url: string; init: RequestInit } | null = null;

beforeAll(() => {
  globalThis.window = { location: { origin: ORIGIN } } as never;
  fetchImpl = vi.fn(async (url: string, init: RequestInit) => {
    lastRequest = { url, init };
    return { ok: true, status: 200, body: streamOf(pendingChunks) };
  });
  globalThis.fetch = fetchImpl as never;
});

let pendingChunks: string[] = [];

function streamOf(texts: string[]) {
  const encoder = new TextEncoder();
  let i = 0;
  return {
    getReader: () => ({
      read: async () => {
        if (i >= texts.length) return { done: true, value: undefined };
        return { done: false, value: encoder.encode(texts[i++]) };
      },
    }),
  };
}

async function collect(chunks: string[], opts: { lastEventId?: string } = {}) {
  pendingChunks = chunks;
  const sse = await import("./sse");
  const events: sse.SSEEvent[] = [];
  const handle = sse.openSSE("/api/v1/points/1/qa", {
    body: { content: "为什么" },
    lastEventId: opts.lastEventId,
    onEvent: (e) => events.push(e),
  });
  await new Promise((r) => setTimeout(r, 30)); // 微任务流跑完（fake reader 即时分片）
  handle.close();
  return { events, handle };
}

it("token×N → done：三事件按契约解析，lastEventId 记录", async () => {
  const { events, handle } = await collect([
    'id: 1\nevent: token\ndata: {"t":"你"}\n\n',
    'id: 2\nevent: token\ndata: {"t":"好"}\n\nid: 3\nevent: done\ndata: {"kind":"test_ready"}\n\n',
  ]);
  expect(events).toEqual([
    { type: "token", text: "你" },
    { type: "token", text: "好" },
    { type: "done", data: { kind: "test_ready" } },
  ]);
  expect(handle.lastEventId).toBe("3");
});

it("error 帧复用后端码表体 {code,message}", async () => {
  const { events } = await collect([
    'event: error\ndata: {"code":"AI_TIMEOUT","message":"AI 响应超时，请重试","details":{}}\n\n',
  ]);
  expect(events).toEqual([{ type: "error", code: "AI_TIMEOUT", message: "AI 响应超时，请重试" }]);
});

it("重连：Last-Event-ID 走请求头", async () => {
  await collect(['id: 9\nevent: done\ndata: {"ok":true}\n\n'], { lastEventId: "ev-42" });
  const headers = lastRequest!.init.headers as Record<string, string>;
  expect(headers["Last-Event-ID"]).toBe("ev-42");
});

it("无终止帧的意外断流 → error（不吞错）", async () => {
  const { events } = await collect(['id: 1\nevent: token\ndata: {"t":"半"}\n\n']);
  expect(events[0]).toEqual({ type: "token", text: "半" });
  expect(events[1].type).toBe("error");
});
