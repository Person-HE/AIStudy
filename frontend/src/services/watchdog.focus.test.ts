// FocusAgent 单测（T-085）：watchdog 信号→POST focus→响应分派（none/hint/popup|minigame）→
// 隐藏期 pending 到回前台渲染、离线本地降级、overlay 回执。全部依赖注入，无 mock 生产路径。
import { afterEach, beforeAll, beforeEach, expect, it } from "vitest";
import {
  createFocusAgent,
  FOCUS_LOCAL_HINT_TEXT,
  postFocus,
  reportFocusGameDone,
  reportFocusOverlayDismiss,
  type FocusResp,
  type FocusStoreLike,
  type Watchdog,
} from "./watchdog";
import type { FocusOverlayState, MonitoringConfig } from "../stores/session";
import { createPinia, setActivePinia } from "pinia";

let doc: { hidden: boolean };
// api.ts 模块期读 window → session store 在 afterAll 桩后动态导入
let useSessionStore: (typeof import("../stores/session"))["useSessionStore"];

beforeAll(async () => {
  globalThis.window = { location: { origin: "http://localhost:5173", pathname: "/" } } as never;
  ({ useSessionStore } = await import("../stores/session"));
});

beforeEach(() => {
  doc = { hidden: false };
  globalThis.document = doc as never;
  globalThis.window = { location: { origin: "http://localhost:5173", pathname: "/" } } as never;
  globalThis.localStorage = {
    getItem: () => null,
    setItem: () => {},
    removeItem: () => {},
  } as never;
  setActivePinia(createPinia());
});

afterEach(() => {
  // @ts-expect-error 清理测试桩
  delete globalThis.document;
  // @ts-expect-error 清理测试桩
  delete globalThis.window;
  // @ts-expect-error 清理测试桩
  delete globalThis.localStorage;
});

const CONFIG: MonitoringConfig = {
  last_event_at: null,
  thresholds: { idle_ms: 120000, strong_ms: 300000 },
  hint_cooldown_ms: 600000,
  adjustable: false,
};

type HarnessStore = FocusStoreLike & {
  monitoring: MonitoringConfig | null;
  monitoringLoaded: boolean;
  focusToastText: string | null;
  focusOverlay: FocusOverlayState | null;
};

interface Harness {
  store: HarnessStore;
  idleRule: { thresholdS: number; fire: (idleSeconds: number) => unknown } | null;
  visCb: ((hidden: boolean, hiddenSeconds: number) => unknown) | null;
  postCalls: { trigger: string; durationMs: number; pagePath: string }[];
  trackCalls: { eventType: string; meta: Record<string, unknown> }[];
  postNext: FocusResp | null;
}

function makeHarness(): Harness {
  const h: Harness = {
    store: useSessionStore() as unknown as HarnessStore,
    idleRule: null,
    visCb: null,
    postCalls: [],
    trackCalls: [],
    postNext: null,
  };
  return h;
}

function makeAgent(
  h: Harness,
  overrides: Partial<Parameters<typeof createFocusAgent>[0]> = {},
): { start: () => Promise<void>; stop: () => void } {
  return createFocusAgent({
    store: h.store,
    watchdog: {
      onIdle(thresholdSeconds, cb) {
        h.idleRule = { thresholdS: thresholdSeconds, fire: cb };
        return () => {
          h.idleRule = null;
        };
      },
      onVisibility(cb) {
        h.visCb = cb;
        return () => {
          h.visCb = null;
        };
      },
      markActivity() {},
      start() {},
      stop() {},
    },
    postFocus: async (trigger, durationMs, pagePath) => {
      h.postCalls.push({ trigger, durationMs, pagePath });
      return h.postNext;
    },
    trackFn: (eventType, meta) => {
      h.trackCalls.push({ eventType, meta });
    },
    pagePath: () => "/lp/9",
    ...overrides,
  });
}

function armed(h: Harness): void {
  h.store.monitoring = CONFIG;
  h.store.monitoringLoaded = true;
}

it("阈值不写死：idle 规则阈值=store 监测参数（status 接口换算秒）", async () => {
  const h = makeHarness();
  armed(h);
  const agent = makeAgent(h);
  await agent.start();
  expect(h.idleRule!.thresholdS).toBe(120); // thresholds.idle_ms=120000 → 120s
  agent.stop();
});

it("status 缓存为空不出手：不注册 idle 规则（无阈值不猜）", async () => {
  const h = makeHarness();
  h.store.monitoring = null;
  h.store.monitoringLoaded = true;
  const agent = makeAgent(h);
  await agent.start();
  expect(h.idleRule).toBeNull();
  agent.stop();
});

it("idle 触发→POST focus{trigger:idle,duration_ms=秒*1000}；响应 hint→toast 文案=响应 reason", async () => {
  const h = makeHarness();
  armed(h);
  h.postNext = { action: "hint", reason: "回来啦，从这行继续", cooldown_remaining_ms: 0 };
  const agent = makeAgent(h);
  await agent.start();
  await h.idleRule!.fire(3);
  expect(h.postCalls).toEqual([{ trigger: "idle", durationMs: 3000, pagePath: "/lp/9" }]);
  expect(h.store.focusToastText).toBe("回来啦，从这行继续");
  expect(h.store.focusOverlay).toBeNull(); // hint 不建 overlay、无 intervention UI
  agent.stop();
});

it("响应 popup+intervention_id→store.overlay（game 字段一并落入；无 toast）", async () => {
  const h = makeHarness();
  armed(h);
  const game = { game_type: "quiz_fruit" as const, payload: { q: 1 } };
  h.postNext = {
    action: "popup",
    reason: "你已经走神 5 分钟了",
    cooldown_remaining_ms: 0,
    intervention_id: 7,
    game,
  };
  const agent = makeAgent(h);
  await agent.start();
  await h.idleRule!.fire(300);
  expect(h.store.focusOverlay).toEqual({
    kind: "popup",
    text: "你已经走神 5 分钟了",
    interventionId: 7,
    game,
  });
  expect(h.store.focusToastText).toBeNull();
  agent.stop();
});

it("响应 none→无任何 UI（零打扰）", async () => {
  const h = makeHarness();
  armed(h);
  h.postNext = { action: "none", reason: "", cooldown_remaining_ms: 300000 };
  const agent = makeAgent(h);
  await agent.start();
  await h.idleRule!.fire(600);
  expect(h.postCalls).toHaveLength(1);
  expect(h.store.focusToastText).toBeNull();
  expect(h.store.focusOverlay).toBeNull();
  agent.stop();
});

it("隐藏中收到的 UI 动作挂 pending，回前台再渲染（不丢轮）", async () => {
  const h = makeHarness();
  armed(h);
  doc.hidden = true; // 用户当前不在页面上
  h.postNext = {
    action: "minigame",
    reason: "切走 1 分钟就回来玩一局？",
    cooldown_remaining_ms: 0,
    intervention_id: 11,
  };
  const agent = makeAgent(h);
  await agent.start();
  await h.visCb!(true, 0); // 切走→POST switch_tab
  expect(h.postCalls).toHaveLength(1);
  expect(h.postCalls[0].trigger).toBe("switch_tab");
  expect(h.postCalls[0].durationMs).toBe(0); // switch_tab 立即强介入分支
  expect(h.store.focusOverlay).toBeNull(); // 隐藏期先不渲
  doc.hidden = false; // 回到前台
  h.visCb!(false, 60); // 回前台（同步渲染 pending）
  expect(h.store.focusOverlay).toEqual({
    kind: "minigame",
    text: "切走 1 分钟就回来玩一局？",
    interventionId: 11,
    game: undefined,
  });
  agent.stop();
});

it("focus 请求失败（离线）→本地降级 hint 文案弹 toast，无任何事件回传", async () => {
  const h = makeHarness();
  armed(h);
  const agent = makeAgent(h, { postFocus: async () => null });
  await agent.start();
  await h.idleRule!.fire(200);
  expect(h.store.focusToastText).toBe(FOCUS_LOCAL_HINT_TEXT);
  expect(h.store.focusOverlay).toBeNull();
  expect(h.trackCalls).toHaveLength(0); // 离线降级不发事件（rule 5）
  agent.stop();
});

it("popup 响应缺 intervention_id→不建 UI（防契约违例，B27③）", async () => {
  const h = makeHarness();
  armed(h);
  h.postNext = { action: "popup", reason: "x", cooldown_remaining_ms: 0 } as FocusResp;
  const agent = makeAgent(h);
  await agent.start();
  await h.idleRule!.fire(300);
  expect(h.postCalls).toHaveLength(1);
  expect(h.store.focusOverlay).toBeNull();
  agent.stop();
});

it("回执：×/回到学习→intervention 事件 track({intervention_id}) + 清 overlay 态", () => {
  const h = makeHarness();
  h.store.showFocusOverlay({ kind: "popup", text: "t", interventionId: 42 });
  reportFocusOverlayDismiss(h.store, (eventType, meta) => {
    h.trackCalls.push({ eventType, meta });
  });
  expect(h.trackCalls).toEqual([{ eventType: "intervention", meta: { intervention_id: 42 } }]);
  expect(h.store.focusOverlay).toBeNull();
});

it("overlay 为空时回执为无操作（不产空回执事件）", () => {
  const h = makeHarness();
  reportFocusOverlayDismiss(h.store, (eventType, meta) => {
    h.trackCalls.push({ eventType, meta });
  });
  expect(h.trackCalls).toHaveLength(0);
});

it("postFocus（生产实现）：ok 原样返回；!ok 与网络失败均返回 null（触发本地降级）", async () => {
  const orig = globalThis.fetch;
  try {
    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ action: "hint", reason: "r", cooldown_remaining_ms: 1 }), {
        status: 200,
      })) as never;
    expect(await postFocus("idle", 1000, "/p")).toEqual({
      action: "hint",
      reason: "r",
      cooldown_remaining_ms: 1,
    });

    globalThis.fetch = (async () => new Response("{}", { status: 503 })) as never;
    expect(await postFocus("idle", 1000, "/p")).toBeNull();

    globalThis.fetch = (async () => {
      throw new Error("offline");
    }) as never;
    expect(await postFocus("idle", 1000, "/p")).toBeNull();
  } finally {
    globalThis.fetch = orig as never;
  }
});

// —— T-086 游戏完成态回执 ——
it("game done：作答正确→intervention 回执 {intervention_id, correct, game_type} + 清 overlay 态", () => {
  const h = makeHarness();
  h.store.showFocusOverlay({
    kind: "minigame",
    text: "t",
    interventionId: 5,
    game: {
      game_type: "quiz_fruit",
      payload: { question: "q", options: ["a", "b"], answer_index: 1 },
    },
  });
  reportFocusGameDone(h.store, h.store.focusOverlay!, true, (eventType, meta) => {
    h.trackCalls.push({ eventType, meta });
  });
  expect(h.trackCalls).toEqual([
    {
      eventType: "intervention",
      meta: { intervention_id: 5, correct: true, game_type: "quiz_fruit" },
    },
  ]);
  expect(h.store.focusOverlay).toBeNull(); // 玩完自动 dismiss（回执即 intervention 事件）
});

it("game done：correct=null（60s 超局）→回执缺省 correct 键（服务端仍 resolved=1）", () => {
  const h = makeHarness();
  h.store.showFocusOverlay({
    kind: "match",
    text: "t",
    interventionId: 6,
    game: { game_type: "match", payload: { question: "q", options: ["a"], answer_index: 0 } },
  });
  reportFocusGameDone(h.store, h.store.focusOverlay!, null, (eventType, meta) => {
    h.trackCalls.push({ eventType, meta });
  });
  expect(h.trackCalls).toEqual([
    { eventType: "intervention", meta: { intervention_id: 6, game_type: "match" } },
  ]);
  expect(h.store.focusOverlay).toBeNull();
});

it("game done：popup 无 game→无 game_type 键；overlay 已清/错位→不重复回执（幂等）", () => {
  const h = makeHarness();
  h.store.showFocusOverlay({ kind: "popup", text: "t", interventionId: 7 });
  reportFocusGameDone(h.store, h.store.focusOverlay!, false, (eventType, meta) => {
    h.trackCalls.push({ eventType, meta });
  });
  expect(h.trackCalls).toEqual([
    { eventType: "intervention", meta: { intervention_id: 7, correct: false } },
  ]);
  expect(h.store.focusOverlay).toBeNull();
  // 幂等守卫：第二次（overlay 已清）不产事件
  reportFocusGameDone(h.store, { interventionId: 7 }, false, (eventType, meta) => {
    h.trackCalls.push({ eventType, meta });
  });
  expect(h.trackCalls).toHaveLength(1);
});
