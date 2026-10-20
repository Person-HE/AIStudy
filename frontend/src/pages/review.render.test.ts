// 复习页渲染测（T-075 验收）：页头大计数 + upcoming 条、due tab 三枚、列表卡
// （title+逾期红标）、空态 CTA /plan（B4）、离线提交禁用、kept/decayed 页级横幅
// （AC-014-2）、红线文本扫描（零排名/超越类文案）。
import { beforeAll, expect, it, vi } from "vitest";
import { createSSRApp, defineComponent, h, reactive } from "vue";
import { renderToString } from "vue/server-renderer";
import { createRouter, createMemoryHistory } from "vue-router";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

const sessionSpy = reactive({ offline: false });
vi.mock("../stores/session", () => ({
  useSessionStore: () => sessionSpy,
}));

const ITEM = {
  review_task_id: 1,
  lp: { lp_id: 11, title: "二进制的位运算", kb_id: 3 },
  due_at: "2026-10-19T08:00:00Z",
  baseline_interval: "5m",
  ai_adjust: 1.0,
};

const boardSpy = {
  state: reactive({
    due: "today",
    items: [] as typeof ITEM[],
    loading: false,
    errorCode: "",
    upcoming: [] as { lp_id: number; title: string; due_at: string }[],
    todayCount: 0,
    submittingId: null as number | null,
    done: null as null | {
      review_task_id: number;
      result: "kept" | "decayed";
      mastery: number;
      lp_status: string;
      next: { review_task_id: number; due_at: string };
      title: string;
      lp_id: number;
    },
  }),
  load: vi.fn(async () => {}),
  loadUpcoming: vi.fn(async () => {}),
  loadTodayCount: vi.fn(async () => {}),
  complete: vi.fn(async () => {}),
};

vi.mock("../services/review", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/review")>();
  return { ...actual, createReviewBoard: () => boardSpy };
});

async function renderPage(): Promise<string> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/plan", name: "plan", component: { render: () => h("div") } },
      { path: "/learn/:lpId?", name: "learn", component: { render: () => h("div") } },
    ],
  });
  const Review = (await import("./Review.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Review) }));
  app.use(router);
  await router.push("/");
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

it("页头：今日待复习大计数 + upcoming 迷你 7 天条", async () => {
  boardSpy.state.todayCount = 3;
  boardSpy.state.upcoming = [
    { lp_id: 11, title: "二进制的位运算", due_at: "2026-10-21T09:00:00Z" },
    { lp_id: 11, title: "二进制的位运算", due_at: "2026-10-21T18:00:00Z" },
    { lp_id: 12, title: "快速排序", due_at: "2026-10-22T09:00:00Z" },
  ];
  const html = await renderPage();
  expect(html).toContain("今日待复习");
  expect(html).toContain("3");
  expect(html).toContain("未来 7 天");
  expect(html).toContain("10/21");
  expect(html).toContain("10/22");
});

it("due tab 三枚（今日/逾期/全部，B17 无 done/status 语义）", async () => {
  const html = await renderPage();
  expect((html.match(/role="tab"/g) ?? []).length).toBe(3);
  expect(html).toContain("今日");
  expect(html).toContain("逾期");
  expect(html).toContain("全部");
  expect(html).not.toContain("已完成");
});

it("列表卡：title + due chip（逾期红标）+ 重新学链跳 /learn/{lpId}（B18 非 /lesson）", async () => {
  boardSpy.state.items = [ITEM];
  const html = await renderPage();
  expect(html).toContain("二进制的位运算");
  expect(html).toMatch(/due-chip[^"]*"/);
  expect(html).toContain("待复习");
  expect(html).toContain('href="/learn/11"');
  expect(html).toContain("重新学");
  expect(html).not.toContain("/lesson");
});

it("空态：「暂无到期复习，去学点新内容」CTA /plan（B4 非 /plans）", async () => {
  boardSpy.state.items = [];
  const html = await renderPage();
  expect(html).toContain("暂无到期复习");
  expect(html).toContain("去学点新内容");
  expect(html).toContain('href="/plan"');
  expect(html).not.toContain('href="/plans"');
});

it("离线：提交输入/按钮禁用（列表仍在可看）", async () => {
  sessionSpy.offline = true;
  boardSpy.state.items = [ITEM];
  const html = await renderPage();
  expect(html).toContain("disabled");
  expect(html).toContain("二进制的位运算"); // 列表可看
  sessionSpy.offline = false;
});

it("kept 横幅：「记忆保持」+ 下一档时间 + 重新学 CTA（AC-014-2）", async () => {
  boardSpy.state.items = [];
  boardSpy.state.done = {
    review_task_id: 1,
    result: "kept",
    mastery: 0.8,
    lp_status: "已掌握",
    next: { review_task_id: 2, due_at: "2026-10-27T09:00:00Z" },
    title: "二进制的位运算",
    lp_id: 11,
  };
  const html = await renderPage();
  expect(html).toContain("记忆保持");
  expect(html).toContain("下一档复习");
  expect(html).toContain('href="/learn/11"');
});

it("decayed 横幅：「需要加密复习」+ 提前时间（AC-014-2）", async () => {
  boardSpy.state.done = {
    review_task_id: 1,
    result: "decayed",
    mastery: 0.35,
    lp_status: "需复习",
    next: { review_task_id: 2, due_at: "2026-10-21T09:00:00Z" },
    title: "二进制的位运算",
    lp_id: 11,
  };
  const html = await renderPage();
  expect(html).toContain("需要加密复习");
  expect(html).toContain("已提前");
});

it("红线：页面无排名/超越/第一类 PvP 文案（文本扫描）", async () => {
  boardSpy.state.items = [ITEM];
  boardSpy.state.todayCount = 2;
  const html = await renderPage();
  expect(html).not.toMatch(/排名|超越|第一名|冠军|leaderboard/i);
});
