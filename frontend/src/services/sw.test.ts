// sw.js 单测（T-013 规则 2）：node 环境以 self 桩模拟 ServiceWorkerGlobalScope。
import { beforeEach, expect, it, vi } from "vitest";

type Handler = (event: never) => void;
let handlers: Map<string, Handler>;
let showNotification: ReturnType<typeof vi.fn>;
let skipWaiting: ReturnType<typeof vi.fn>;
let openWindow: ReturnType<typeof vi.fn>;
let claim: ReturnType<typeof vi.fn>;
let matchAll: ReturnType<typeof vi.fn>;
let waitU: ReturnType<typeof vi.fn>;
let cacheDelete: ReturnType<typeof vi.fn>;
let selfStub: Record<string, unknown>;

beforeEach(async () => {
  vi.resetModules();
  handlers = new Map();
  showNotification = vi.fn(async () => {});
  skipWaiting = vi.fn();
  openWindow = vi.fn(async () => {});
  claim = vi.fn(async () => {});
  matchAll = vi.fn(async () => [] as unknown[]);
  waitU = vi.fn(async (p: Promise<unknown>) => p);
  cacheDelete = vi.fn(async () => true);
  selfStub = {
    addEventListener: (type: string, cb: Handler) => handlers.set(type, cb),
    skipWaiting,
    clients: { matchAll, openWindow, claim },
    registration: { showNotification },
  };
  vi.stubGlobal("self", selfStub);
  vi.stubGlobal("caches", {
    keys: async () => ["aistudy-shell-v0", "aistudy-shell-v1", "other"],
    delete: cacheDelete,
  });
  await import("../../public/sw.js");
});

it("install/activate 已注册；activate 清理非当前版本缓存（版本化口径 ops §7）", async () => {
  expect(handlers.has("install")).toBe(true);
  const activate = handlers.get("activate")!;
  const waitUntilArgs: Promise<unknown>[] = [];
  activate({ waitUntil: (p: Promise<unknown>) => waitUntilArgs.push(p) } as never);
  await Promise.all(waitUntilArgs);
  expect(cacheDelete).toHaveBeenCalledWith("aistudy-shell-v0");
  expect(cacheDelete).toHaveBeenCalledWith("other");
  expect(cacheDelete).not.toHaveBeenCalledWith("aistudy-shell-v1");
  expect(claim).toHaveBeenCalled();
});

it("push：title/body/biz_ref 从 payload → showNotification(data.biz_ref)", async () => {
  const push = handlers.get("push")!;
  const p: Promise<unknown>[] = [];
  push({
    data: { json: () => ({ title: "检验完成", body: "3 题待复盘", biz_ref: "/check/7" }) },
    waitUntil: (pr: Promise<unknown>) => p.push(pr),
  } as never);
  await Promise.all(p);
  expect(showNotification).toHaveBeenCalledWith("检验完成", {
    body: "3 题待复盘",
    data: { biz_ref: "/check/7" },
  });
});

it("push：T-093 载荷 url 键优先（遗留 biz_ref 兼容）", async () => {
  const push = handlers.get("push")!;
  const p: Promise<unknown>[] = [];
  push({
    data: { json: () => ({ title: "讲解视频就绪", body: "打开学习页可播放", url: "/learn/33" }) },
    waitUntil: (pr: Promise<unknown>) => p.push(pr),
  } as never);
  await Promise.all(p);
  expect(showNotification).toHaveBeenCalledWith("讲解视频就绪", {
    body: "打开学习页可播放",
    data: { biz_ref: "/learn/33" },
  });
});

it("push：坏 JSON payload 回落 text，标题用默认「AI 全程伴学」", async () => {
  const push = handlers.get("push")!;
  const p: Promise<unknown>[] = [];
  push({
    data: {
      json: () => {
        throw new Error("bad json");
      },
      text: () => "纯文本通知",
    },
    waitUntil: (pr: Promise<unknown>) => p.push(pr),
  } as never);
  await Promise.all(p);
  expect(showNotification).toHaveBeenCalledWith("AI 全程伴学", {
    body: "纯文本通知",
    data: { biz_ref: "/" },
  });
});

it("notificationclick：已有窗口 → focus+navigate 到 biz_ref 路由；无窗口 → openWindow", async () => {
  const click = handlers.get("notificationclick")!;
  const focus = vi.fn(async () => {});
  const navigate = vi.fn(async () => {});
  matchAll.mockResolvedValueOnce([{ focus, navigate, type: "window" }]);
  const p: Promise<unknown>[] = [];
  click({
    notification: { close: vi.fn(), data: { biz_ref: "/records" } },
    waitUntil: (pr: Promise<unknown>) => p.push(pr),
  } as never);
  await Promise.all(p);
  expect(focus).toHaveBeenCalled();
  expect(navigate).toHaveBeenCalledWith("/records");
  expect(openWindow).not.toHaveBeenCalled();

  const p2: Promise<unknown>[] = [];
  click({
    notification: { close: vi.fn(), data: { biz_ref: "/review" } },
    waitUntil: (pr: Promise<unknown>) => p2.push(pr),
  } as never);
  await Promise.all(p2);
  expect(openWindow).toHaveBeenCalledWith("/review");
});
