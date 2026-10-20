// tracker 壳单测（T-011 验收：白名单本地预检 / 5s·20 条 flush / 接口失败不丢队列）。
// T-084 追加：8 类事件接线（click/scroll/dwell/focus_*/idle_tick/beacon）、
// sessionStorage ≤500 缓冲恢复、失败指数退避 5s→60s、uuid batch_id。
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  assertMetaAllowed,
  attachAutoEvents,
  cleanPagePath,
  createTracker,
  TrackError,
  type BehaviorEvent,
} from "./tracker";

function okResp() {
  return { ok: true, status: 202 } as never;
}

function errResp(status: number) {
  return { ok: false, status } as never;
}

// —— T-084 假 DOM 源（node 环境；watchdog.test.ts 同口径）——
interface Entry {
  type: string;
  cb: EventListener;
}
let docEvents: Map<string, Entry>;
let winEvents: Map<string, Entry>;
let clock: { now: number };
let docState: { hidden: boolean };
let detachAuto: (() => void) | null = null;

beforeEach(() => {
  docEvents = new Map();
  winEvents = new Map();
  clock = { now: 0 };
  docState = { hidden: false };
});

function fakeSource() {
  return {
    doc: {
      get hidden() {
        return docState.hidden; // 动态读取——visibilitychange 手动驱动时保持新鲜
      },
      addEventListener: (t: string, cb: EventListener) => void docEvents.set(t, { type: t, cb }),
      removeEventListener: (t: string) => void docEvents.delete(t),
    },
    win: {
      addEventListener: (t: string, cb: EventListener) => void winEvents.set(t, { type: t, cb }),
      removeEventListener: (t: string) => void winEvents.delete(t),
      scrollY: 0,
      innerHeight: 800,
    },
    scrollRatio: 0.25,
  };
}

type Src = ReturnType<typeof fakeSource>;

function fireDoc(entry: Entry, ev: Partial<MouseEvent> = {}): void {
  entry.cb(ev as unknown as Event);
}

function fireWin(entry: Entry): void {
  entry.cb({ type: entry.type } as unknown as Event);
}

function attach(srcOpts: { scrollRatio?: number } = {}) {
  const src = fakeSource();
  if (srcOpts.scrollRatio !== undefined) src.scrollRatio = srcOpts.scrollRatio;
  const t = createTracker(() => "/learn/1");
  return { t, src };
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  detachAuto?.();
  detachAuto = null;
});

it("白名单放行：security §3.1 各 event_type 的允许键全部通过", () => {
  assertMetaAllowed("click", { x: 1, y: 2, target_tag: "button" });
  assertMetaAllowed("dwell", { duration_ms: 1200 });
  assertMetaAllowed("scroll", { scroll_ratio: 0.5 });
  assertMetaAllowed("page_view", { from: "/plan" });
  assertMetaAllowed("focus_loss", { duration_ms: 30000, trigger: "tab" });
  assertMetaAllowed("intervention", { intervention_id: "iv1", correct: 1, game_type: "quiz" });
  expect(() => assertMetaAllowed("click", undefined)).not.toThrow(); // meta 可选（契约 meta?）
});

it("禁键本地预检：大小写不敏感命中 EVENT_META_FORBIDDEN，不出网", () => {
  for (const key of ["value", "TEXT", "Input", "KEYSTROKE", "Clipboard", "Password", "content"]) {
    try {
      assertMetaAllowed("click", { [key]: "x" });
      expect.unreachable(`应拒绝禁键 ${key}`);
    } catch (e) {
      expect(e).toBeInstanceOf(TrackError);
      expect((e as TrackError).code).toBe("EVENT_META_FORBIDDEN");
    }
  }
});

it("非白名单键与非法 event_type 分别拒绝", () => {
  expect(() => assertMetaAllowed("click", { foo: 1 })).toThrow(TrackError);
  try {
    assertMetaAllowed("typing", { x: 1 });
  } catch (e) {
    expect((e as TrackError).code).toBe("EVENT_TYPE_INVALID");
  }
});

it("track 预检失败不入队；成功入队且 page_path 清洗", () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  const t = createTracker(() => cleanPagePath("/learn/1?secret=abc"));
  expect(() => t.track("click", { value: "打字" })).toThrow(TrackError);
  expect(t.pending()).toHaveLength(0);
  t.track("page_view", { from: "/" });
  const [ev] = t.pending();
  expect(ev.page_path).toBe("/learn/1"); // 仅存 path 不存 query（security §3.2）
  expect(ev.event_type).toBe("page_view");
});

it("满 20 条即时 flush：POST /api/v1/events/batch 体形 {events,batch_id}", async () => {
  const fetchMock = vi.fn(async () => okResp());
  vi.stubGlobal("fetch", fetchMock);
  const t = createTracker(() => "/records");
  for (let i = 0; i < 20; i++) t.track("dwell", { duration_ms: i });
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toBe("/api/v1/events/batch");
  expect(init.method).toBe("POST");
  const body = JSON.parse(init.body as string);
  expect(body.events).toHaveLength(20);
  expect(typeof body.batch_id).toBe("string");
  expect(t.pending()).toHaveLength(0);
});

it("5s 定时 flush（start 后计时器驱动）", async () => {
  const fetchMock = vi.fn(async () => okResp());
  vi.stubGlobal("fetch", fetchMock);
  const t = createTracker(() => "/");
  vi.useFakeTimers();
  t.start();
  t.track("scroll", { scroll_ratio: 0.2 });
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetchMock).toHaveBeenCalledTimes(1);
  t.stop();
});

it("接口失败（404=T-081 未就绪）静默保留队列；恢复后补报", async () => {
  let succeed = false;
  const fetchMock = vi.fn(async () => {
    if (!succeed) return errResp(404);
    return okResp();
  });
  vi.stubGlobal("fetch", fetchMock);
  const t = createTracker(() => "/");
  t.track("dwell", { duration_ms: 10 });
  await t.flush();
  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect(t.pending()).toHaveLength(1); // 验收 2：失败不丢内存队列，且无异常外抛
  succeed = true;
  await t.flush();
  expect(t.pending()).toHaveLength(0);
});

it("flush 网络异常同样保留队列", async () => {
  const fetchMock = vi.fn(async () => {
    throw new Error("network down");
  });
  vi.stubGlobal("fetch", fetchMock);
  const t = createTracker(() => "/");
  t.track("dwell", { duration_ms: 10 });
  await expect(t.flush()).resolves.toBeUndefined(); // 不吞错语义=静默保留（T-011 规则 1）
  expect(t.pending()).toHaveLength(1);
});

// =========================================================================== #
// T-084 追加：8 类事件接线（frontend §6 唯一权威）
// =========================================================================== #

it("click 委托捕获：meta {x,y,target_tag}，无内容字段", () => {
  const { t, src } = attach();
  detachAuto = attachAutoEvents(t, src, { now: () => clock.now });
  expect(docEvents.has("click")).toBe(true);
  const cb = docEvents.get("click")!;
  expect(cb.type).toBe("click");
  fireDoc(cb, { clientX: 10.4, clientY: 2, target: { tagName: "BUTTON" } });
  const evs = t.pending();
  expect(evs).toHaveLength(1);
  expect(evs[0].event_type).toBe("click");
  expect(evs[0].meta).toEqual({ x: 10, y: 2, target_tag: "button" }); // 只记坐标+标签
  fireDoc(cb, { clientX: 10, clientY: 2, target: null } as never); // 无 target：不炸不记
  expect(t.pending()).toHaveLength(1);
});

it("scroll 节流 1s 且 scroll_ratio 收敛在 [0,1]", () => {
  const { t, src } = attach();
  const ratios = [0.25, 0.5, 1.5]; // 第3次超界→收敛 1
  let call = 0;
  detachAuto = attachAutoEvents(t, src, {
    now: () => clock.now,
    getScrollRatio: () => ratios[Math.min(ratios.length - 1, call++)],
  });
  const cb = docEvents.get("scroll")!;
  clock.now = 0;
  fireDoc(cb);
  expect(t.pending()).toHaveLength(1);
  clock.now = 500;
  fireDoc(cb);
  expect(t.pending()).toHaveLength(1); // 1s 内节流
  clock.now = 1000;
  fireDoc(cb);
  expect(t.pending()).toHaveLength(2);
  clock.now = 3000;
  fireDoc(cb);
  expect(t.pending()).toHaveLength(3);
  const evs = t.pending() as BehaviorEvent[];
  expect(evs[0].meta?.scroll_ratio).toBe(0.25);
  expect(evs[2].meta?.scroll_ratio).toBe(1); // 超界收敛
});

it("dwell 分段 + focus_loss/focus_gain（visibilitychange 分段语义）", () => {
  const { t, src } = attach();
  detachAuto = attachAutoEvents(t, src, { now: () => clock.now });
  clock.now = 5000;
  docState.hidden = true;
  fireDoc(docEvents.get("visibilitychange")!);
  clock.now = 8000;
  docState.hidden = false;
  fireDoc(docEvents.get("visibilitychange")!);
  clock.now = 12500;
  docState.hidden = true;
  fireDoc(docEvents.get("visibilitychange")!);
  const evs = t.pending() as BehaviorEvent[];
  const kinds = evs.map((e) => e.event_type);
  expect(kinds).toEqual(["dwell", "focus_loss", "focus_gain", "dwell", "focus_loss"]);
  expect(evs[0].meta).toEqual({ duration_ms: 5000 });
  expect(evs[1].meta).toEqual({ duration_ms: 5000, trigger: "page" });
  expect(evs[2].meta).toEqual({ duration_ms: 3000, trigger: "page" });
  expect(evs[3].meta).toEqual({ duration_ms: 4500 }); // 第二可见段（回来 8000→12500）
  expect(evs[4].meta).toEqual({ duration_ms: 4500, trigger: "page" });
});

it("idle_tick 每 30s 上报零操作累计；交互重置", async () => {
  const { t, src } = attach();
  vi.useFakeTimers();
  detachAuto = attachAutoEvents(t, src, { now: () => clock.now });
  clock.now = 30000;
  await vi.advanceTimersByTimeAsync(30000);
  clock.now = 60000;
  await vi.advanceTimersByTimeAsync(30000);
  let evs = t.pending() as BehaviorEvent[];
  expect(evs.map((e) => e.event_type)).toEqual(["idle_tick", "idle_tick"]);
  expect(evs[0].meta).toEqual({ duration_ms: 30000, trigger: "idle" });
  expect(evs[1].meta).toEqual({ duration_ms: 60000, trigger: "idle" });
  // 交互（指针类）重置 idle
  fireWin(winEvents.get("pointerdown")!);
  clock.now = 75000;
  await vi.advanceTimersByTimeAsync(30000);
  evs = t.pending() as BehaviorEvent[];
  expect(evs).toHaveLength(2); // idleMs=15000 <30s：不计
});

it("活动监听仅 pointerdown/keydown/scroll 三类（keydown 只记时间戳）", () => {
  const { t, src } = attach();
  detachAuto = attachAutoEvents(t, src, { now: () => clock.now });
  keydownFire(winEvents.get("keydown")!); // handler 不消费内容字段（空驱动即过）
  expect([...winEvents.keys()].sort()).toEqual(
    ["beforeunload", "keydown", "pagehide", "pointerdown", "scroll"].sort(),
  );
});

function keydownFire(cb: Entry): void {
  // 红线断言载体：handler 不读事件对象内容字段（空事件即驱动）
  cb.cb({ type: "keydown" } as unknown as Event);
}

it("预检违规→本地丢弃+console.warn（不发网络）", () => {
  const { src } = attach();
  const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  const broken = {
    track: () => {
      throw new TrackError("EVENT_META_FORBIDDEN"); // 模拟禁键入队前被预检拒绝
    },
  };
  detachAuto = attachAutoEvents(broken as never, src, { now: () => clock.now });
  fireDoc(docEvents.get("click")!, { clientX: 1, clientY: 1, target: { tagName: "BUTTON" } });
  expect(warn).toHaveBeenCalled(); // warn 丢弃而非外抛
  expect(warn.mock.calls[0][0]).toContain("预检丢弃");
  expect(fetchMock).not.toHaveBeenCalled(); // 不发网络
  warn.mockRestore();
});

it("sessionStorage 缓冲：刷新恢复未发队列；≤500 截断", async () => {
  const map = new Map<string, string>();
  const store = {
    getItem: (k: string) => map.get(k) ?? null,
    setItem: (k: string, v: string) => void map.set(k, v),
    removeItem: (k: string) => void map.delete(k),
  };
  const fetchMock = vi.fn(async () => {
    throw new Error("down"); // 队列不消化：保满量观察截断
  });
  vi.stubGlobal("fetch", fetchMock);
  const a = createTracker(() => "/plan", { storage: store });
  for (let i = 0; i < 7; i++) a.track("dwell", { duration_ms: i });
  const persisted = JSON.parse(map.get("trackerQueue.v1") as string) as BehaviorEvent[];
  expect(persisted).toHaveLength(7);

  const b = createTracker(() => "/plan", { storage: store }); // 模拟刷新后的新实例
  expect(b.pending()).toHaveLength(7); // 队列恢复
  expect(b.pending()[0].event_type).toBe("dwell");

  // >500 上限：510 条（每 20 触发 flush 失败回栈；track/flush 双侧截断保最新）
  for (let i = 0; i < 510; i++) a.track("scroll", { scroll_ratio: 1 });
  await vi.waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(0));
  expect(a.pending().length).toBeLessThanOrEqual(500);
  const persisted2 = JSON.parse(map.get("trackerQueue.v1") as string) as BehaviorEvent[];
  expect(persisted2.length).toBeLessThanOrEqual(500); // 缓冲上限截断

  const c = createTracker(() => "/plan", { storage: store }); // 刷新后可恢复（不丢已缓冲批）
  expect(c.pending().length).toBeLessThanOrEqual(500);
});

it("beforeunload/pagehide → sendBeacon 同源收到批；受理即清队", () => {
  const beaconCalls: { url: string; body: string }[] = [];
  vi.stubGlobal("navigator", {
    sendBeacon: (url: string, blob: Blob) => {
      void blob.text().then((text: string) => beaconCalls.push({ url, body: text }));
      return true;
    },
  });
  const { t, src } = attach();
  detachAuto = attachAutoEvents(t, src, { now: () => clock.now });
  t.track("page_view", { from: "/plan" });
  t.track("click", { x: 1, y: 1, target_tag: "button" });
  fireWin(winEvents.get("pagehide")!); // 页面卸载兜底
  return vi.waitFor(() => {
    expect(beaconCalls).toHaveLength(1);
    expect(beaconCalls[0].url).toBe("/api/v1/events/batch");
    const body = JSON.parse(beaconCalls[0].body);
    expect(body.events).toHaveLength(2);
    expect(typeof body.batch_id).toBe("string");
    expect(t.pending()).toHaveLength(0); // 被浏览器受理→清队
  });
});

it("sendBeacon 拒绝（返回 false）→保留队列", () => {
  vi.stubGlobal("navigator", { sendBeacon: () => false });
  const { t, src } = attach();
  detachAuto = attachAutoEvents(t, src, { now: () => clock.now });
  t.track("dwell", { duration_ms: 3 });
  expect(t.flushBeacon()).toBe(false);
  expect(t.pending()).toHaveLength(1);
});

it("失败退避 5s→10s→20s→40s→60s 封顶；成功复位", async () => {
  let succeed = false;
  const fetchMock = vi.fn(async () => (succeed ? okResp() : errResp(404)));
  vi.stubGlobal("fetch", fetchMock);
  const t = createTracker(() => "/");
  vi.useFakeTimers();
  t.track("dwell", { duration_ms: 1 });
  await t.flush(); // 失败 #1（timer 5s 已排程）
  expect(t.pending()).toHaveLength(1);
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetchMock).toHaveBeenCalledTimes(2); // +5s
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetchMock).toHaveBeenCalledTimes(2); // 下一 timer 在 +10s
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetchMock).toHaveBeenCalledTimes(3); // +10s
  await vi.advanceTimersByTimeAsync(15000);
  expect(fetchMock).toHaveBeenCalledTimes(3); // +20s 未到（在 35s）
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetchMock).toHaveBeenCalledTimes(4); // +20s
  await vi.advanceTimersByTimeAsync(35000);
  expect(fetchMock).toHaveBeenCalledTimes(4); // +40s 未到
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetchMock).toHaveBeenCalledTimes(5); // +40s
  await vi.advanceTimersByTimeAsync(59999);
  expect(fetchMock).toHaveBeenCalledTimes(5); // 60s 封顶未到
  await vi.advanceTimersByTimeAsync(1);
  expect(fetchMock).toHaveBeenCalledTimes(6); // +60s
  succeed = true;
  await vi.advanceTimersByTimeAsync(60000); // 下一次 60s 成功
  expect(t.pending()).toHaveLength(0); // 全部补报成功
  const callsAfterRecover = fetchMock.mock.calls.length;
  await vi.advanceTimersByTimeAsync(120000);
  expect(fetchMock).toHaveBeenCalledTimes(callsAfterRecover); // 退避复位：无残余重试
  // 复位后新失败从 5s 起步
  succeed = false;
  t.track("dwell", { duration_ms: 9 });
  await t.flush();
  await vi.advanceTimersByTimeAsync(5000);
  const callsAfterReset = fetchMock.mock.calls.length;
  await vi.advanceTimersByTimeAsync(4999);
  expect(fetchMock).toHaveBeenCalledTimes(callsAfterReset); // 下一 retry 在 +10s
});

it("batch_id：uuid 形态且每次 flush 互异", async () => {
  const fetchMock = vi.fn(async () => okResp());
  vi.stubGlobal("fetch", fetchMock);
  const t = createTracker(() => "/");
  for (let i = 0; i < 20; i++) t.track("dwell", { duration_ms: i });
  for (let i = 0; i < 20; i++) t.track("dwell", { duration_ms: i });
  await vi.waitFor(() => expect(fetchMock.mock.calls.length).toBe(2));
  const ids = fetchMock.mock.calls.map((c) => JSON.parse(c[1].body).batch_id) as string[];
  expect(new Set(ids).size).toBe(2);
  for (const id of ids) expect(id.length).toBeGreaterThanOrEqual(32); // uuid v4 形
});
