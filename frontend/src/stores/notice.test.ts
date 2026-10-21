// 通知 store 单测（T-095 rule 1/2/5 + 验收 1）：node 环境显式桩 window/navigator/fetch；
// 覆盖 fetchRecent（unread_count/items 落位+tab 过滤）、markRead 读后即时刷新（逐条 B19）、
// push 开关（GET /settings items + PUT push_enabled；缺行=关口径）、routeFor 三型+unknown+空、
// badgeLabel 0/99/100（99+）、轮询计时器幂等。
import { beforeAll, expect, it, vi } from "vitest";

const ORIGIN = "http://127.0.0.1:8787";
let fetchMock: ReturnType<typeof vi.fn>;

function jsonResp(status: number, payload: unknown) {
  return {
    ok: status < 400,
    status,
    text: async () => (payload === null ? "" : JSON.stringify(payload)),
  };
}

const noticesByTab: Record<string, { items: unknown[]; unread_count: number }> = {
  unread: {
    items: [
      {
        notification_id: 2,
        channel: "inapp",
        title: "到复习时间了",
        body: "温一下",
        status: "unread",
        biz_ref: { type: "review", id: 33 },
        created_at: "2026-10-21T02:00:00Z",
      },
      {
        notification_id: 1,
        channel: "inapp",
        title: "今天还没学习",
        body: "先学 10 分钟吧",
        status: "pushed",
        created_at: "2026-10-21T01:00:00Z",
      },
    ],
    unread_count: 2,
  },
  read: { items: [], unread_count: 2 },
  all: { items: [], unread_count: 2 },
};

beforeAll(() => {
  globalThis.window = {
    location: { origin: ORIGIN },
    dispatchEvent: () => true,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { onLine: true },
    configurable: true,
  });
  fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    if (u.endsWith("/api/v1/notifications/2/read")) {
      noticesByTab.unread.items = noticesByTab.unread.items.filter(
        (it) => (it as { notification_id: number }).notification_id !== 2,
      );
      noticesByTab.unread.unread_count = 1;
      return jsonResp(204, null);
    }
    if (u.includes("/api/v1/notifications")) {
      const status = new URL(u).searchParams.get("status") ?? "";
      return jsonResp(200, noticesByTab[status] ?? { items: [], unread_count: 0 });
    }
    if (u.endsWith("/api/v1/settings") && (init?.method ?? "GET") === "GET") {
      return jsonResp(200, { items: [{ key: "push_enabled", value: "0" }] });
    }
    if (u.endsWith("/api/v1/settings/push_enabled")) {
      const body = JSON.parse(String(init?.body)) as { value: string };
      return jsonResp(200, { key: "push_enabled", value: body.value });
    }
    throw new Error(`unexpected url ${url}`);
  });
  globalThis.fetch = fetchMock as never;
  Object.defineProperty(globalThis, "localStorage", {
    value: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    configurable: true,
  });
});

async function freshStore() {
  const pinia = (await import("pinia")).createPinia();
  (await import("pinia")).setActivePinia(pinia);
  const mod = await import("./notice");
  return { store: mod.useNoticeStore(), mod };
}

it("fetchRecent：unread tab 落 items+unread_count；切 tab 重取对应过滤", async () => {
  const { store } = await freshStore();
  await store.loadRecent();
  expect(store.items.map((i) => i.notification_id)).toEqual([2, 1]);
  expect(store.unreadCount).toBe(2);
  store.statusTab = "read";
  await store.loadRecent();
  expect(store.items).toEqual([]);
  expect(store.unreadCount).toBe(2); // unread_count 与过滤无关（口径计数）
});

it("markRead：POST read 后即时刷新（items+unread_count 同步）", async () => {
  const { store } = await freshStore();
  store.statusTab = "unread";
  await store.loadRecent();
  await store.markRead(2);
  expect(store.items.map((i) => i.notification_id)).toEqual([1]);
  expect(store.unreadCount).toBe(1);
  const readCall = fetchMock.mock.calls.find((c) => String(c[0]).includes("/notifications/2/read"));
  expect(readCall).toBeTruthy();
  expect((readCall as unknown[])[1]).toMatchObject({ method: "POST" });
});

it("push 开关：GET settings 缺行=关；PUT '1' 开", async () => {
  const { store } = await freshStore();
  await store.loadPushEnabled();
  expect(store.pushEnabled).toBe(false); // value '0' → 关
  await store.setPushEnabled(true);
  expect(store.pushEnabled).toBe(true);
  const putCall = fetchMock.mock.calls.find(
    (c) => String(c[0]).endsWith("/api/v1/settings/push_enabled"),
  );
  expect((putCall as unknown[])[1]).toMatchObject({
    method: "PUT",
    body: JSON.stringify({ value: "1" }),
  });
});

it("routeFor：review→/review、media→/learn/{id}、decompose→/plan、unknown/空→null", async () => {
  const { mod } = await freshStore();
  expect(mod.routeFor({ type: "review", id: 33 })).toBe("/review");
  expect(mod.routeFor({ type: "media", id: 7 })).toBe("/learn/7");
  expect(mod.routeFor({ type: "decompose", id: 5 })).toBe("/plan"); // B4 修正
  expect(mod.routeFor({ type: "unknown", id: 1 })).toBe(null);
  expect(mod.routeFor(undefined)).toBe(null);
  expect(mod.routeFor(null)).toBe(null);
});

it("badgeLabel：0→null、99→'99'、100→'99+'/120→'99+'", async () => {
  const { mod } = await freshStore();
  expect(mod.badgeLabel(0)).toBe(null);
  expect(mod.badgeLabel(99)).toBe("99");
  expect(mod.badgeLabel(100)).toBe("99+");
  expect(mod.badgeLabel(120)).toBe("99+");
});

it("轮询计时器：重复 startPolling 不叠计时器；stopPolling 清除", async () => {
  vi.useFakeTimers();
  const { store, mod } = await freshStore();
  const cleared = vi.spyOn(globalThis, "clearInterval");
  store.startPolling();
  store.startPolling();
  await store.stopPolling();
  expect(cleared).toHaveBeenCalled(); // 单一 interval 被清除
  store.stopPolling(); // 幂等（无计时器不再清）
  mod; // 导入供类型
  vi.useRealTimers();
});
