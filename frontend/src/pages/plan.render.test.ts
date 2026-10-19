// 计划页渲染单测（T-028 验收 1~4 的视图层）：SSR+mock 看板，验渲染接线与 diagnostic_id 预填。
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

const boardSpy = {
  state: reactive({
    goals: [],
    today: null,
    plans: [],
    week: "2026-W43",
    loading: false,
    formError: "",
    creating: false,
  }),
  load: vi.fn(async () => {}),
  create: vi.fn(async () => null),
  refine: vi.fn(async () => true),
  toggle: vi.fn(async () => {}),
  ensurePolling: vi.fn(),
  stop: vi.fn(),
  stopAll: vi.fn(),
};

vi.mock("../services/plans", () => ({
  createPlanBoard: () => boardSpy,
  currentIsoWeek: () => "2026-W43",
}));

function resetState(over: Record<string, unknown> = {}) {
  Object.assign(boardSpy.state, {
    goals: [],
    today: null,
    plans: [],
    week: "2026-W43",
    loading: false,
    formError: "",
    creating: false,
    ...over,
  });
}

async function renderPage(url = "/plan") {
  const pinia = createPinia();
  setActivePinia(pinia);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/plan", name: "plan", component: { render: () => h("div") } }],
  });
  const Plan = (await import("../pages/Plan.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Plan) }));
  app.use(pinia);
  app.use(router);
  await router.push(url);
  await router.isReady();
  const html = await renderToString(app);
  // SSR 水合分隔注释不影响断言语义，统一剥离（如「今日 · <!-- -->2026-10-19」）
  return html.replace(/<!--[^>]*-->/g, "");
}

it("无 goal → 创建表单出；无 today → 空态", async () => {
  resetState();
  const html = await renderPage();
  expect(html).toContain("创建并开始拆解");
  expect(html).toContain("目标描述");
  expect(html).toContain("今日暂无清单");
  expect(html).toContain("本周（2026-W43）");
});

it("CTA 预填：/plan?diagnostic_id=7 → 隐藏 diagnostic_id 字段带值（验收 4 三字段之一）", async () => {
  resetState();
  const html = await renderPage("/plan?diagnostic_id=7");
  expect(html).toContain('name="diagnostic_id"');
  expect(html).toContain("已关联诊断结果 #7");
});

it("pending 目标 → 骨架屏+「AI 拆解中…」", async () => {
  resetState({
    goals: [{ goal_id: 1, description: "学会 SQLite", status: "active", decompose: { status: "pending" } }],
  });
  const html = await renderPage();
  expect(html).toContain("AI 拆解中…");
  expect(html).toContain("学会 SQLite");
});

it("failed 目标 → EmptyState+「重试」CTA（验收 2 视图面）", async () => {
  resetState({
    goals: [
      { goal_id: 1, description: "学会 SQLite", status: "active", decompose: { status: "failed" } },
    ],
  });
  const html = await renderPage();
  expect(html).toContain("计划生成失败，可点重试");
  expect(html).toContain("重试");
});

it("ready+today：勾选行 done 灰、LP chip 跳 /learn/{lpId}（验收 1/3 视图面）", async () => {
  resetState({
    goals: [{ goal_id: 2, description: "学 Rust", status: "active", decompose: { status: "ready" } }],
    today: {
      date: "2026-10-19",
      items: [
        {
          checklist_item_id: 10,
          done: false,
          points: [{ lp_id: 5, title: "SELECT 基础", est_minutes: 5, status: "未学", kb_id: 2 }],
        },
        { checklist_item_id: 11, done: true, points: [] },
      ],
      goals: [],
    },
    plans: [{ plan_id: 3, path_id: 4, week_start: "2026-10-19", checklist_count: 7 }],
  });
  const html = await renderPage();
  expect(html).toContain("今日 · 2026-10-19");
  expect(html).toContain("SELECT 基础");
  expect(html).toContain('href="/learn/5"');
  expect(html).toContain("checklist-row done"); // 已完成勾灰
  expect(html).toContain("2026-10-19 · 7 项");
});

it("formError 表单级展示（#45 等码表文案由 service 置入）", async () => {
  resetState({ formError: "目标数量已达上限，先完成或归档一些目标" });
  const html = await renderPage();
  expect(html).toContain("目标数量已达上限");
});
