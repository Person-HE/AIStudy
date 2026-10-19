// 诊断页与组件渲染单测（T-027 验收 3/4/5 的视图层）：SSR 渲染断言（T-010/012 口径，无 jsdom）。
// 页面流逻辑经 vi.mock 注入预置状态，只验渲染接线；状态机行为在 diagnosis.test.ts 覆盖。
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

function baseState(over: Record<string, unknown> = {}) {
  return reactive({
    stage: "idle",
    sessionId: "",
    messages: [],
    streaming: "",
    test: [],
    answers: {},
    result: null,
    formError: "",
    lastErrorCode: "",
    sseError: null,
    busy: false,
    ...over,
  });
}

// 页面使用的 flow 单例桩：状态可控，close/start 等为 spy
const flowSpy = {
  state: baseState(),
  start: vi.fn(async () => true),
  sendTurn: vi.fn(),
  retryTurn: vi.fn(),
  setAnswer: vi.fn(),
  allAnswered: vi.fn(() => false),
  submitTest: vi.fn(async () => true),
  close: vi.fn(),
};

vi.mock("../services/diagnosis", () => ({
  createDiagnosisFlow: () => flowSpy,
}));

async function renderPage(tune?: () => void) {
  tune?.();
  const pinia = createPinia();
  setActivePinia(pinia);
  const { useSessionStore } = await import("../stores/session");
  void useSessionStore(pinia);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", name: "home", component: { render: () => h("div") } },
      { path: "/plan", name: "plan", component: { render: () => h("div") } },
    ],
  });
  const Diagnose = (await import("../pages/Diagnose.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Diagnose) }));
  app.use(pinia);
  app.use(router);
  await router.push("/");
  await router.isReady();
  return renderToString(app);
}

it("idle：右侧目标输入卡+进度三步渲染；无结果面板", async () => {
  const html = await renderPage(() => {
    flowSpy.state.stage = "idle";
  });
  expect(html).toContain("学习目标");
  expect(html).toContain("开始诊断");
  expect(html).toContain("对话评估");
  expect(html).toContain("测试题");
  expect(html).toContain("结果");
  expect(html).not.toContain("生成我的计划");
});

it("离线：发起按钮 disabled（规则 5/AC-001-2）", async () => {
  const pinia = createPinia();
  setActivePinia(pinia);
  const { useSessionStore } = await import("../stores/session");
  useSessionStore(pinia).offline = true;
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/", name: "home", component: { render: () => h("div") } }],
  });
  const Diagnose = (await import("../pages/Diagnose.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Diagnose) }));
  app.use(pinia);
  app.use(router);
  await router.push("/");
  const html = await renderToString(app);
  expect(html).toMatch(/start-btn[^>]*disabled/);
});

it("chatting+SSE error：空态与「重试」按钮出现（验收 4）", async () => {
  const html = await renderPage(() => {
    Object.assign(flowSpy.state, {
      stage: "chatting",
      sessionId: "s-abc",
      messages: [
        { role: "user", text: "学会 SQLite" },
        { role: "ai", text: "你目前是什么基础？" },
      ],
      sseError: { code: "AI_UNAVAILABLE", message: "AI 暂不可用" },
    });
  });
  expect(html).toContain("AI 回复中断");
  expect(html).toContain("重试");
  expect(html).toContain("empty-state");
});

it("test 阶段：QuestionCard 题目列表渲染", async () => {
  const html = await renderPage(() => {
    Object.assign(flowSpy.state, {
      stage: "test",
      test: [{ qid: "t1", stem: "1+1=?", options: ["1", "2", "3"] }],
    });
  });
  expect(html).toContain("1+1=?");
  expect(html).toContain("提交答案");
  expect(html).toContain("value=\"2\"");
});

it("done 阶段：level_assess 大字+score+advice+CTA「生成我的计划」（验收 3/5）", async () => {
  const html = await renderPage(() => {
    Object.assign(flowSpy.state, {
      stage: "done",
      result: { diagnostic_id: 7, level_assess: "入门水平", score: 0.3, advice: "从基础概念开始" },
    });
  });
  expect(html).toContain("入门水平");
  expect(html).toContain("评估分 0.3");
  expect(html).toContain("从基础概念开始");
  expect(html).toContain("生成我的计划");
});
