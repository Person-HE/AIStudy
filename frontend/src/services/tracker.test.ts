// tracker 壳单测（T-011 验收：白名单本地预检 / 5s·20 条 flush / 接口失败不丢队列）。
import { afterEach, expect, it, vi } from "vitest";
import { assertMetaAllowed, cleanPagePath, createTracker, TrackError } from "./tracker";

function okResp() {
  return { ok: true, status: 202 } as never;
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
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
    if (!succeed) return { ok: false, status: 404 } as never;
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
