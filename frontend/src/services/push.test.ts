// push 订阅链单测（T-013 验收 3）：push_enabled=0 不弹权限；订阅体形契约 §10；T-093 端点就绪 204 真注册。
import { beforeAll, expect, it, vi } from "vitest";

const ORIGIN = "http://127.0.0.1:8787";
let fetchMock: ReturnType<typeof vi.fn>;
let requestPermission: ReturnType<typeof vi.fn>;
let subscribe: ReturnType<typeof vi.fn>;
let settingsValue = "0";
let subPostStatus = 204; // 默认 204；注册失败用例临时改 422 验证上抛（4xx 不涉全局 toast 分支）

function jsonResp(status: number, payload: unknown) {
  return {
    ok: status < 400,
    status,
    // 204 空体：text 返回空串（JSON.stringify(null) 会被解析成 null 而非 {}）
    text: async () => (payload === null ? "" : JSON.stringify(payload)),
  };
}

beforeAll(() => {
  globalThis.window = {
    location: { origin: ORIGIN },
    dispatchEvent: () => true,
    addEventListener: () => {},
  } as never;
  requestPermission = vi.fn(async () => "granted");
  globalThis.Notification = { requestPermission } as never;
  subscribe = vi.fn(async () => ({
    toJSON: () => ({ endpoint: "https://push.example/e", keys: { p256dh: "PUB", auth: "AUTH" } }),
  }));
  Object.defineProperty(globalThis, "navigator", {
    value: {
      onLine: true,
      serviceWorker: { ready: Promise.resolve({ pushManager: { subscribe } }) },
      register: vi.fn(),
    },
    configurable: true,
  });
  fetchMock = vi.fn(async (url: string) => {
    const u = String(url);
    if (u.endsWith("/api/v1/settings")) {
      return jsonResp(200, { items: [{ key: "push_enabled", value: settingsValue }] });
    }
    if (u.endsWith("/api/v1/push/vapid-public-key")) {
      return jsonResp(200, { public_key: "BAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8gISIjJCUmJygpKissLS4vMDEyMzQ1Njc4OTo7PD0-P0A" });
    }
    if (u.endsWith("/api/v1/push/subscriptions")) {
      if (subPostStatus >= 400) {
        return jsonResp(subPostStatus, { code: "VALIDATION_ERROR", message: "糟糕，订阅体坏了", details: null });
      }
      return jsonResp(204, null);
    }
    throw new Error(`unexpected url ${url}`);
  });
  globalThis.fetch = fetchMock as never;
});

async function importPush() {
  return import("./push");
}

it("push_enabled=0：直接返回不弹权限、不碰 sw（验收 3）", async () => {
  settingsValue = "0";
  const push = await importPush();
  const result = await push.subscribePush();
  expect(result).toEqual({ subscribed: false, reason: "push_disabled" });
  expect(requestPermission).not.toHaveBeenCalled();
  expect(subscribe).not.toHaveBeenCalled();
});

it("push_enabled=1 且授权：subscribe 带 65B 公钥，POST 契约体形，204 注册成功", async () => {
  settingsValue = "1";
  requestPermission.mockResolvedValueOnce("granted");
  const push = await importPush();
  const result = await push.subscribePush();
  expect(result).toEqual({ subscribed: true });
  expect(requestPermission).toHaveBeenCalled();
  const [opts] = subscribe.mock.calls[subscribe.mock.calls.length - 1];
  expect(opts.userVisibleOnly).toBe(true);
  expect(opts.applicationServerKey).toBeInstanceOf(Uint8Array);
  expect(opts.applicationServerKey.length).toBe(65);
  expect(opts.applicationServerKey[0]).toBe(0x04);
  const postCall = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/api/v1/push/subscriptions"));
  expect(postCall).toBeTruthy();
  const body = JSON.parse((postCall![1] as RequestInit).body as string);
  expect(body).toEqual({ endpoint: "https://push.example/e", keys: { p256dh: "PUB", auth: "AUTH" } });
});

it("注册请求失败（服务端校验）：错误上抛不吞（error-handling §1）", async () => {
  settingsValue = "1";
  requestPermission.mockResolvedValueOnce("granted");
  subPostStatus = 422;
  const push = await importPush();
  await expect(push.subscribePush()).rejects.toMatchObject({ code: "VALIDATION_ERROR" });
  subPostStatus = 204;
});

it("权限拒绝：subscribed=false reason=denied，不发订阅请求", async () => {
  requestPermission.mockResolvedValueOnce("denied");
  const push = await importPush();
  const before = fetchMock.mock.calls.length;
  const result = await push.subscribePush();
  expect(result).toEqual({ subscribed: false, reason: "denied" });
  const sawSubscribePost = fetchMock.mock.calls
    .slice(before)
    .some(([u]) => String(u).endsWith("/api/v1/push/subscriptions"));
  expect(sawSubscribePost).toBe(false);
});

it("urlBase64ToUint8Array：与后端 b64url 编码口径一致（padding 无关）", async () => {
  const push = await importPush();
  const bytes = push.urlBase64ToUint8Array("AQID"); // 无 padding 的 3 字节
  expect(Array.from(bytes)).toEqual([1, 2, 3]);
});
