/**
 * T-047 离线态（AC-001-2）：离线时 lesson 拉取失败透传 NETWORK_OFFLINE 文案、
 * 不伪造正文（B19 无 localStorage 缓存）、学完按钮禁用；错误码镜像逐码可查。
 * 组件渲染细节已在 components/*.test.ts 与 pages/learn.render.test.ts 定点覆盖；
 * window/navigator 桩先于动态 import（learn.test.ts 同口径）。
 */
import { beforeAll, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return false; } }, // 离线场景
    configurable: true,
  });
  const store = new Map<string, string>();
  const setCalls: string[] = [];
  globalThis.localStorage = {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => {
      store.set(k, String(v));
      setCalls.push(k);
    },
    removeItem: (k: string) => store.delete(k),
    __keys: () => [...new Set(setCalls)],
  } as never;
});

it("离线拉取 lesson → state.lessonError 透传 NETWORK_OFFLINE 文案；lesson 为 null 不伪正文（B19）", async () => {
  const { ApiError, ERROR_CODES } = await import("../services/errors");
  const { createLearnFlow } = await import("../services/learn");

  const toastSpy = vi.fn();
  const flow = createLearnFlow({
    get: async () => {
      throw ApiError.offline(); // navigator.onLine=false 时 apiGet 的真实抛出物
    },
    post: async () => ({}),
    sse: async () => () => {},
    every: (() => 1) as never,
    stop: () => {},
    toast: toastSpy,
  } as never);
  await flow.enter(7);
  expect(flow.state.lessonErrorCode).toBe("NETWORK_OFFLINE");
  expect(flow.state.lessonError).toBe(ERROR_CODES.NETWORK_OFFLINE);
  expect(flow.state.lesson).toBeNull(); // 正文不虚构；恢复联网 refresh 重拉
  expect(globalThis.localStorage.__keys()).toEqual(["last_lp_id"]); // B19：唯一键，正文不落本地
  expect(toastSpy).not.toHaveBeenCalled(); // 流程只记态，face 提示由页面层渲染
});

it("离线态学完按钮：LearnDoneBar offline=true 禁用带文案（渲染面同 learn.render 口径）", async () => {
  const { createSSRApp, defineComponent, h } = await import("vue");
  const { renderToString } = await import("vue/server-renderer");
  const LearnDoneBar = (await import("../components/lesson/LearnDoneBar.vue")).default;

  let html = await renderToString(
    createSSRApp(
      defineComponent({
        render: () =>
          h(LearnDoneBar, {
            lpStatus: "学习中",
            completing: false,
            studySeconds: 0,
            estMinutes: 5,
            offline: true,
          }),
      }),
    ),
  );
  html = html.replace(/<!--[^>]*-->/g, "");
  expect(html).toMatch(/disabled/);
  expect(html).toContain("离线中：标记学完需联网");
});

it("T-047 错误码逐码断言：lesson/QA 语义码均在 ERROR_CODES 镜像中（每码 ≥1）", async () => {
  const { ERROR_CODES } = await import("../services/errors");
  for (const code of [
    "LP_NOT_FOUND", // #30
    "INVALID_STATE_TRANSITION", // #29
    "LESSON_NOT_GENERATED", // #20
    "TEXT_GENERATION_FAILED", // #44
    "VIDEO_GENERATION_FAILED", // #18
    "ANIMATION_GENERATION_FAILED", // #19
    "QA_CONCURRENT", // #48
    "OUT_OF_KB_SCOPE", // #24
    "AI_UNAVAILABLE", // #21
    "AI_TIMEOUT", // #22
  ]) {
    expect(code in ERROR_CODES, code).toBe(true);
    expect(ERROR_CODES[code].length, code).toBeGreaterThan(0);
  }
  expect("NETWORK_OFFLINE" in ERROR_CODES).toBe(true); // AC-001-2 前端本地码
});
