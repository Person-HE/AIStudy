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

async function collect(
  chunks: string[],
  opts: { lastEventId?: string; method?: "GET"; params?: Record<string, string> } = {},
) {
  pendingChunks = chunks;
  const sse = await import("./sse");
  const events: sse.SSEEvent[] = [];
  const handle = sse.openSSE("/api/v1/points/1/qa", {
    method: opts.method,
    params: opts.params,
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

it("error 帧复用后端码表体 {code,message}，完整负载随 data 透出", async () => {
  const { events } = await collect([
    'event: error\ndata: {"code":"AI_TIMEOUT","message":"AI 响应超时，请重试","details":{}}\n\n',
  ]);
  expect(events).toEqual([
    {
      type: "error",
      code: "AI_TIMEOUT",
      message: "AI 响应超时，请重试",
      data: { code: "AI_TIMEOUT", message: "AI 响应超时，请重试", details: {} },
    },
  ]);
});

it("T-044 答疑：GET 方法携带 query、无 body；OUT_OF_KB_SCOPE 帧顶层 suggestions 可读", async () => {
  const { events } = await collect(
    [
      'event: error\ndata: {"code":"OUT_OF_KB_SCOPE","message":"超出当前知识库范围，可建议切换/新建知识库","suggestions":[{"kb_id":2,"name":"邻域库-建议"}]}\n\n',
    ],
    { method: "GET", params: { q: "无关话题" } },
  );
  expect(lastRequest!.url).toContain("/api/v1/points/1/qa?q=");
  expect(decodeURIComponent(lastRequest!.url)).toContain("q=无关话题");
  const init = lastRequest!.init as RequestInit & { headers: Record<string, string> };
  expect(init.method).toBe("GET");
  expect(init.body).toBeUndefined();
  expect(init.headers["Content-Type"]).toBeUndefined();
  expect(events[0]).toMatchObject({ type: "error", code: "OUT_OF_KB_SCOPE" });
  const data = (events[0] as { data?: Record<string, unknown> }).data;
  expect(data?.suggestions).toEqual([{ kb_id: 2, name: "邻域库-建议" }]);
});

it("T-044 preflight 非 ok JSON 面（409 QA_CONCURRENT）透出真实码", async () => {
  const saved = fetchImpl;
  fetchImpl = vi.fn(async () => ({
    ok: false,
    status: 409,
    body: {
      getReader: () => ({ read: async () => ({ done: true, value: undefined }) }),
    },
    json: async () => ({ code: "QA_CONCURRENT", message: "该小点答疑进行中，请等待或刷新" }),
  })) as never;
  globalThis.fetch = fetchImpl as never;
  try {
    const { events } = await collect([], { method: "GET", params: { q: "讲讲" } });
    expect(events).toEqual([
      { type: "error", code: "QA_CONCURRENT", message: "该小点答疑进行中，请等待或刷新" },
    ]);
  } finally {
    fetchImpl = saved; // 恢复公共流 mock，避免污染后续用例
    globalThis.fetch = fetchImpl as never;
  }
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
