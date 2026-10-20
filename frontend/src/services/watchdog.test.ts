// watchdog 壳单测（T-011 验收：idle 重置/阈值一次触发/可见性回调）。
// T-085 追加：keydown 纳入活动重置（只记时间戳，不触碰内容字段——红线）。
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createWatchdog } from "./watchdog";

let windowEvents: Map<string, EventListener>;
let documentEvents: Map<string, EventListener>;
let clock: { now: number };
let doc: { hidden: boolean };

beforeEach(() => {
  windowEvents = new Map();
  documentEvents = new Map();
  clock = { now: 0 };
  doc = { hidden: false };
  globalThis.window = {
    addEventListener: (t: string, cb: EventListener) => windowEvents.set(t, cb),
    removeEventListener: (t: string) => windowEvents.delete(t),
  } as never;
  globalThis.document = {
    hidden: false,
    addEventListener: (t: string, cb: EventListener) => documentEvents.set(t, cb),
    removeEventListener: (t: string) => documentEvents.delete(t),
  } as never;
});

afterEach(() => {
  vi.useRealTimers();
  // @ts-expect-error 清理测试桩
  delete globalThis.window;
  // @ts-expect-error 清理测试桩
  delete globalThis.document;
});

function advance(seconds: number) {
  clock.now += seconds * 1000;
}

it("注册的活动监听=click/pointerdown/scroll/keydown（键盘仅时间戳重置）", () => {
  const w = createWatchdog(() => clock.now);
  w.start();
  for (const evt of windowEvents.keys()) {
    expect(["click", "pointerdown", "scroll", "keydown"]).toContain(evt);
  }
  expect([...windowEvents.keys()].sort()).toEqual(["click", "keydown", "pointerdown", "scroll"]);
  // keydown 只触发 markActivity（空事件对象可驱动——handler 不读任何内容字段）
  expect(() => windowEvents.get("keydown")!({ type: "keydown" } as Event)).not.toThrow();
  w.stop();
});

it("keydown 与指针交互同样重置 idle（时间戳口径）", () => {
  const w = createWatchdog(() => clock.now);
  vi.useFakeTimers();
  w.start();
  const cb = vi.fn();
  w.onIdle(3, cb);
  advance(4);
  vi.advanceTimersByTime(1000);
  expect(cb).toHaveBeenCalledTimes(1);
  windowEvents.get("keydown")!({ type: "keydown" } as Event);
  advance(1);
  vi.advanceTimersByTime(1000);
  expect(cb).toHaveBeenCalledTimes(1); // keydown 重置后距阈值尚远
  advance(3);
  vi.advanceTimersByTime(1000);
  expect(cb).toHaveBeenCalledTimes(2);
  w.stop();
});

it("idle 达阈值触发一次；交互重置后可再触发", () => {
  const w = createWatchdog(() => clock.now);
  vi.useFakeTimers();
  w.start();
  const cb = vi.fn();
  w.onIdle(3, cb);
  advance(4);
  vi.advanceTimersByTime(1000); // tick 秒级检查
  expect(cb).toHaveBeenCalledTimes(1);
  expect(cb.mock.calls[0][0]).toBe(4);
  vi.advanceTimersByTime(5000);
  expect(cb).toHaveBeenCalledTimes(1); // 未交互不重复触发
  windowEvents.get("click")!({ type: "click" } as Event); // 交互=重置
  advance(4);
  vi.advanceTimersByTime(1000);
  expect(cb).toHaveBeenCalledTimes(2);
  w.stop();
});

it("markActivity 手动重置 idle", () => {
  const w = createWatchdog(() => clock.now);
  vi.useFakeTimers();
  w.start();
  const cb = vi.fn();
  w.onIdle(5, cb);
  advance(3);
  w.markActivity();
  advance(3);
  vi.advanceTimersByTime(1000);
  expect(cb).not.toHaveBeenCalled(); // 距上次 markActivity 仅 3s
  w.stop();
});

it("visibilitychange：切走回调 hidden=true，回来带累计离开秒数", () => {
  const w = createWatchdog(() => clock.now);
  w.start();
  const cb = vi.fn();
  w.onVisibility(cb);
  doc.hidden = true;
  (globalThis.document as { hidden: boolean }).hidden = true;
  documentEvents.get("visibilitychange")!({ type: "visibilitychange" } as Event);
  expect(cb).toHaveBeenLastCalledWith(true, 0);
  advance(30);
  (globalThis.document as { hidden: boolean }).hidden = false;
  documentEvents.get("visibilitychange")!({ type: "visibilitychange" } as Event);
  expect(cb).toHaveBeenLastCalledWith(false, 30);
  w.stop();
});

it("onIdle 注销函数生效", () => {
  const w = createWatchdog(() => clock.now);
  vi.useFakeTimers();
  w.start();
  const cb = vi.fn();
  const off = w.onIdle(2, cb);
  off();
  advance(5);
  vi.advanceTimersByTime(1000);
  expect(cb).not.toHaveBeenCalled();
  w.stop();
});
