// 首页渲染测（T-111 验收 1~5）：四区块数据源逐一对账（today/achievement/records/reviews）、
// AC-002-2 有/无 last_lp_id CTA 两分支、AC-002-1 清单点击跳 /learn/{lp_id}、
// 区块独立降级（strength：today 失败占位其余正常）、lead 红线文本扫描（无排名/落后/催）。
import { beforeAll, expect, it, vi } from "vitest";
import { createSSRApp, defineComponent, h, reactive } from "vue";
import { renderToString } from "vue/server-renderer";
import { createRouter, createMemoryHistory } from "vue-router";

beforeAll(() => {
  globalThis.window = {
    location: { origin: "http://127.0.0.1:8787" },
    setInterval: () => 1,
    clearInterval: () => {},
    setTimeout: (fn: () => void) => 1,
  } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

const TODAY = {
  date: "2026-10-21",
  items: [
    {
      checklist_item_id: 1,
      done: false,
      points: [{ lp_id: 11, title: "二进制的位运算", est_minutes: 5, status: "学习中", kb_id: 3 }],
    },
  ],
  goals: [],
};

const ACHIEVE = { level: 3, exp: 120.4, attributes: { focus: 1, memory: 2, logic: 3 }, badges: [], progress: 0.25, updated_at: null };
const RECORD = {
  period_type: "day",
  period_value: "2026-10-21",
  points_mastered: 1,
  checks_done: 2,
  check_pass_rate: 0.5,
  study_minutes: 25,
  status_snapshot: null,
  updated_at: null,
};

const boardSpy = {
  state: reactive({
    today: null as typeof TODAY | null,
    todayErr: "",
    streak: null as typeof RECORD | null,
    streakErr: "",
    achieve: null as typeof ACHIEVE | null,
    achieveErr: "",
    reviewCount: 0,
    reviewErr: "",
    loading: false,
    ledger: { streakDays: null as number | null, nextDue: "" },
  }),
  loadAll: vi.fn(async () => {}),
  loadLedger: vi.fn(async () => {}),
  startPolling: vi.fn(() => {}),
  stopPolling: vi.fn(() => {}),
};

vi.mock("../services/home", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/home")>();
  return { ...actual, createHomeBoard: () => boardSpy };
});

const sessionSpy = reactive({ offline: false, lastLpId: null as number | null });
vi.mock("../stores/session", () => ({
  useSessionStore: () => sessionSpy,
}));

async function renderPage(): Promise<string> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/learn/:lpId?", name: "learn", component: { render: () => h("div") } },
      { path: "/review", name: "review", component: { render: () => h("div") } },
      { path: "/diagnose", name: "diagnose", component: { render: () => h("div") } },
      { path: "/plan", name: "plan", component: { render: () => h("div") } },
    ],
  });
  const Home = (await import("./Home.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Home) }));
  app.use(router);
  await router.push("/");
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

it("四区块渲染且数据源逐一对账（today/gamebar/streak/review 徽标）", async () => {
  boardSpy.state.today = TODAY;
  boardSpy.state.achieve = ACHIEVE;
  boardSpy.state.streak = RECORD;
  boardSpy.state.reviewCount = 4;
  const html = await renderPage();
  expect(html).toContain("今日清单");
  expect(html).toContain("二进制的位运算");
  expect(html).toContain("5 分钟");
  expect(html).toContain("学习中");
  expect(html).toContain("Lv.3");
  expect(html).toContain("120 exp");
  expect(html).toContain("25%");
  expect(html).toContain("已投入");
  expect(html).toContain("到期复习");
  expect(html).toContain('href="/review"');
  expect((html.match(/data-testid="review-badge"/g) ?? []).length).toBe(1);
});

it("AC-002-2：session.lastLpId 有值 → CTA 跳 /learn/{id}；无值 → CTA 隐藏", async () => {
  boardSpy.state.achieve = ACHIEVE;
  sessionSpy.lastLpId = 7;
  const withCta = await renderPage();
  expect(withCta).toContain("继续上次学习");
  expect(withCta).toContain('href="/learn/7"');
  sessionSpy.lastLpId = null;
  const withoutCta = await renderPage();
  expect(withoutCta).not.toContain("继续上次学习");
  expect(withoutCta).not.toContain('href="/learn/7"');
});

it("AC-002-1：今日点位卡片点击跳 /learn/{lp_id}", async () => {
  boardSpy.state.today = TODAY;
  const html = await renderPage();
  expect(html).toContain('href="/learn/11"');
  expect(html).not.toContain("/lesson"); // B18：无旧路径
});

it("空态分流：无目标 → 开始诊断（/diagnose）；有目标无点位 → 生成计划（/plan）", async () => {
  boardSpy.state.today = { date: "2026-10-21", items: [], goals: [] };
  const noGoal = await renderPage();
  expect(noGoal).toContain("开始诊断");
  expect(noGoal).toContain('href="/diagnose"');
  boardSpy.state.today = { date: "2026-10-21", items: [], goals: [{ goal_id: 1, decompose: { status: "ready" as const } }] };
  const withGoal = await renderPage();
  expect(withGoal).toContain("生成计划");
  expect(withGoal).toContain('href="/plan"');
});

it("rule 3 独立降级：today 失败占位、其余区块正常", async () => {
  boardSpy.state.today = null;
  boardSpy.state.todayErr = "NETWORK_OFFLINE";
  boardSpy.state.achieve = ACHIEVE;
  boardSpy.state.streak = RECORD;
  boardSpy.state.reviewCount = 2;
  const html = await renderPage();
  expect(html).toContain("今日清单暂不可看"); // 单区块占位
  expect(html).toContain("已投入"); // streak 正常
  expect(html).toContain("到期复习"); // review 正常
  expect(html).toContain("Lv.3"); // gamebar 正常
  boardSpy.state.todayErr = "";
});

it("验收 5：页面文本扫描无排名/落后/催促类焦虑词", async () => {
  boardSpy.state.today = TODAY;
  boardSpy.state.achieve = ACHIEVE;
  boardSpy.state.streak = RECORD;
  boardSpy.state.reviewCount = 4;
  const html = await renderPage();
  expect(html).not.toMatch(/排名|落后|追上|快去|催|打卡|第一名|冠军|leaderboard/i);
});
