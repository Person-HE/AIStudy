// api 客户端单测（T-010 验收：拦截器对 400 错误码抛 ApiError 且 message 中文）。
// 环境桩：window/navigator/fetch 显式注入（node 环境，无 jsdom）。
import { beforeAll, expect, it, vi } from "vitest";

const ORIGIN = "http://127.0.0.1:8787";
let online = true;
let toastEvents: { type: string; detail: unknown }[] = [];
let fetchImpl: ReturnType<typeof vi.fn>;

beforeAll(() => {
  globalThis.window = {
    location: { origin: ORIGIN },
    dispatchEvent: (e: unknown) => {
      toastEvents.push(e as { type: string; detail: unknown });
      return true;
    },
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  } as never;
  Object.defineProperty(globalThis, "navigator", { get: () => ({ onLine: online }) });
  if (typeof globalThis.CustomEvent !== "function") {
    globalThis.CustomEvent = class {
      type: string;
      detail: unknown;
      constructor(type: string, init?: { detail?: unknown }) {
        this.type = type;
        this.detail = init?.detail;
      }
    } as never;
  }
  fetchImpl = vi.fn();
  globalThis.fetch = fetchImpl as never;
});

function jsonResponse(status: number, body: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  };
}

async function loadApi() {
  return await import("./api");
}

it("400 业务错误码 → 抛 ApiError，code/message 与设计码表同源（中文）", async () => {
  fetchImpl.mockResolvedValueOnce(
    jsonResponse(400, { code: "SETTING_KEY_LOCKED", message: "该参数不可修改", details: {} }),
  );
  const api = await loadApi();
  await expect(api.apiPost("/api/v1/settings/idle_ms", { value: "1" })).rejects.toMatchObject({
    code: "SETTING_KEY_LOCKED",
    message: "该参数不可修改",
  });
});

it("200 成功返回裸 JSON 数据本体", async () => {
  fetchImpl.mockResolvedValueOnce(jsonResponse(200, { user_id: 1, nickname: "学习者", level: 1, created_at: "t" }));
  const api = await loadApi();
  const got = await api.apiGet<{ user_id: number }>("/api/v1/me");
  expect(got.user_id).toBe(1);
});

it("PUT 走对应动词（T-095 push 开关 settings API）", async () => {
  fetchImpl.mockResolvedValueOnce(jsonResponse(200, { key: "push_enabled", value: "1" }));
  const api = await loadApi();
  const got = await api.apiPut<{ key: string }>("/api/v1/settings/push_enabled", { value: "1" });
  expect(got.key).toBe("push_enabled");
  const calls = fetchImpl.mock.calls;
  const init = calls[calls.length - 1][1] as RequestInit;
  expect(init.method).toBe("PUT");
  expect(init.body).toBe(JSON.stringify({ value: "1" }));
});

it("5xx → 抛 ApiError 且派发全局 toast（极简队列事件）", async () => {
  toastEvents = [];
  fetchImpl.mockResolvedValueOnce(jsonResponse(500, { code: "INTERNAL_ERROR", message: "出错了，请重试；已记录", details: {} }));
  const api = await loadApi();
  await expect(api.apiGet("/api/v1/anything")).rejects.toMatchObject({ code: "INTERNAL_ERROR" });
  expect(toastEvents.length).toBe(1);
  expect((toastEvents[0] as { detail: { message: string } }).detail.message).toBe("出错了，请重试；已记录");
});

it("离线（navigator.onLine=false）→ NETWORK_OFFLINE 不出网", async () => {
  online = false;
  fetchImpl.mockClear();
  const api = await loadApi();
  await expect(api.apiGet("/api/v1/me")).rejects.toMatchObject({ code: "NETWORK_OFFLINE" });
  expect(fetchImpl).not.toHaveBeenCalled();
  online = true;
});

it("网络层异常 → 降级 NETWORK_OFFLINE", async () => {
  fetchImpl.mockRejectedValueOnce(new Error("boom"));
  const api = await loadApi();
  await expect(api.apiGet("/api/v1/me")).rejects.toMatchObject({ code: "NETWORK_OFFLINE" });
});
