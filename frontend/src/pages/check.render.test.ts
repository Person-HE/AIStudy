// 检验页渲染单测（T-056 验收 1/2/3/4 视图层）：SSR + mock 流（plan.render.test.ts 口径），
// 验四模式可达、mode chip 口径、abort 确认、#25 续入面、结果页 judge 展示与 CTA。
import { beforeAll, expect, it, vi } from "vitest";
import { createSSRApp, defineComponent, h, reactive } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia, setActivePinia } from "pinia";
import { createRouter, createMemoryHistory } from "vue-router";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

const { flowSpy } = vi.hoisted(() => ({ flowSpy: vi.fn() }));

vi.mock("../services/check", () => ({
  createCheckFlow: () => flowSpy(),
}));

function mockFlowState(over: Record<string, unknown>) {
  const state = reactive({
    lpId: 7,
    phase: "session",
    error: "",
    errorCode: "",
    session: null,
    rivalId: 0,
    resumeInfo: null,
    msgs: [],
    streaming: "",
    busy: false,
    chatError: null,
    answers: {},
    answeringQid: "",
    lastSignals: null,
    completing: false,
    completed: null,
    abortConfirm: false,
    aborting: false,
    ...over,
  });
  flowSpy.mockReset();
  flowSpy.mockImplementation(() => ({
    state,
    enter: vi.fn(),
    resume: vi.fn(),
    switchMode: vi.fn(),
    sendTurn: vi.fn(),
    retryTurn: vi.fn(),
    submitAnswer: vi.fn(),
    completeCheck: vi.fn(),
    abort: vi.fn(),
    requestAbortConfirm: vi.fn(),
    close: vi.fn(),
  }));
}

async function renderPage(url = "/check/7") {
  const pinia = createPinia();
  setActivePinia(pinia);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/check/:lpId?", name: "check", component: { render: () => h("div") } },
      { path: "/plan", name: "plan", component: { render: () => h("div") } },
      { path: "/learn/:lpId", name: "learn", component: { render: () => h("div") } },
    ],
  });
  const Check = (await import("./Check.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Check) }));
  app.use(pinia);
  app.use(router);
  await router.push(url);
  await router.isReady();
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

it("quiz 会话：题面/选项来自题集；user chip 可改（R3 覆盖入口）", async () => {
  mockFlowState({
    session: {
      check_id: 31,
      mode: "quiz",
      mode_source: "user",
      content: {
        mode: "quiz",
        questions: [{ qid: "q1", stem: "一次函数的定义是？", options: ["kx+b", "x²"] }],
      },
    },
  });
  const html = await renderPage();
  expect(html).toContain("你选择的模式：选择题 ▾ 可改");
  expect(html).toContain("一次函数的定义是？");
  expect(html).toContain("结束检验");
  expect(html).toContain("中止检验");
});

it("abort 确认面：确认弹层文案（T-055 收口前置确认）", async () => {
  mockFlowState({
    session: {
      check_id: 31,
      mode: "quiz",
      mode_source: "user",
      content: { mode: "quiz", questions: [] },
    },
    abortConfirm: true,
  });
  const html = await renderPage();
  expect(html).toContain("中止后本次检验作废，小点回到待检。");
  expect(html).toContain("确认中止");
});

it("#25 续入面与 done 结果页（rule 4 / 验收 3/4）", async () => {
  mockFlowState({ phase: "rival", session: null, rivalId: 30 });
  const rivalHtml = await renderPage();
  expect(rivalHtml).toContain("有一次检验还没完成");
  expect(rivalHtml).toContain("#30");

  mockFlowState({
    lpId: 9,
    phase: "done",
    completed: {
      check_id: 32,
      result: "not_mastered",
      judge_signals: { consistency: 0.4, recall_completeness: 0.3, turns: 4, latency_ms: 55200 },
      judge_summary: "把二次项系数讲反了",
      lp_status: "未学",
    },
  });
  const doneHtml = await renderPage();
  expect(doneHtml).toContain("还没掌握");
  expect(doneHtml).toContain("把二次项系数讲反了"); // 验收 4：结果页 judge_summary
  expect(doneHtml).toContain("重新学"); // 验收 3：CTA 由页面 onRelearn 承接跳 learn
});
