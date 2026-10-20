// 记录页渲染测（T-063 验收 1/2）：tab 四枚无学期、四指标卡、快照卡 recent 跳 /learn/{lpId}
// （B18 非 /lesson）、空期 EmptyState 不报错、红线文本扫描（零排名/超越类文案）。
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

const boardSpy = {
  state: reactive({
    period: "day",
    record: null as Record<string, unknown> | null,
    loading: false,
    errorCode: "",
    trend: [] as { label: string; value: number }[],
  }),
  selectPeriod: vi.fn(async () => {}),
  loadRange: vi.fn(async () => ({ items: [], total: null })),
  loadTrend: vi.fn(async () => {}),
};

vi.mock("../services/records", () => {
  return {
    createRecordsBoard: () => boardSpy,
    PERIOD_TABS: [
      { key: "day", label: "日" },
      { key: "week", label: "周" },
      { key: "month", label: "月" },
      { key: "year", label: "年" },
    ],
  };
});

interface RecordRow {
  period_type: string;
  period_value: string;
  points_mastered: number;
  checks_done: number;
  check_pass_rate: number;
  study_minutes: number;
  status_snapshot: Record<string, unknown> | null;
  updated_at: string | null;
}

function setRecord(row: RecordRow): void {
  boardSpy.state.record = row;
}

const EMPTY: RecordRow = {
  period_type: "day",
  period_value: "2026-10-19",
  points_mastered: 0,
  checks_done: 0,
  check_pass_rate: 0,
  study_minutes: 0,
  status_snapshot: null,
  updated_at: null,
};

const FULL: RecordRow = {
  period_type: "day",
  period_value: "2026-10-19",
  points_mastered: 3,
  checks_done: 4,
  check_pass_rate: 0.75,
  study_minutes: 35,
  status_snapshot: { recent_mastered: [{ lp_id: 11, title: "二进制的位运算" }] },
  updated_at: "2026-10-19T10:00:00+08:00",
};

async function renderPage(): Promise<string> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/records", name: "records", component: { render: () => h("div") } },
      { path: "/learn/:lpId?", name: "learn", component: { render: () => h("div") } },
    ],
  });
  const Records = (await import("./Records.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Records) }));
  app.use(router);
  await router.push("/records");
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

it("指标四卡：掌握点/检次/通过率/分钟（通过率=百分比取整）", async () => {
  setRecord(FULL);
  const html = await renderPage();
  expect(html).toContain("掌握点");
  expect(html).toContain("检次");
  expect(html).toContain("通过率");
  expect(html).toContain("分钟");
  expect(html).toContain("75%");
  expect(html).toContain("35");
});

it("tab 四枚（日/周/月/年，B18 无学期）+ 当前周期值展示", async () => {
  setRecord(FULL);
  const html = await renderPage();
  expect((html.match(/role="tab"/g) ?? []).length).toBe(4);
  expect(html).toContain("2026-10-19");
  expect(html).not.toContain("学期"); // 学期入口不得出现（B18）
});

it("快照卡：recent_mastered 链接跳 /learn/{lpId}（B18 非 /lesson）", async () => {
  setRecord(FULL);
  const html = await renderPage();
  expect(html).toContain('href="/learn/11"');
  expect(html).toContain("二进制的位运算");
});

it("空期：全 0 + 无 recent → EmptyState「还没有学习记录 / 今天从一个知识点开始」（AC-015-2）", async () => {
  setRecord(EMPTY);
  const html = await renderPage();
  expect(html).toContain("还没有学习记录");
  expect(html).toContain("今天从一个知识点开始");
});

it("趋势卡：loadTrend 点集渲染（study_minutes 序列，T-065 接线）", async () => {
  setRecord(FULL);
  boardSpy.state.trend = [
    { label: "10/15", value: 12 },
    { label: "10/16", value: 0 },
    { label: "10/17", value: 25 },
  ];
  const html = await renderPage();
  expect(html).toContain("10/15");
  expect(html).toContain("10/17");
  expect((html.match(/<polyline/g) ?? []).length).toBe(1); // 纯 SVG 折线一笔
});

it("趋势空态：无点集显示「暂无趋势数据」（零假数据）", async () => {
  setRecord(FULL);
  boardSpy.state.trend = [];
  const html = await renderPage();
  expect(html).toContain("暂无趋势数据");
});

it("红线：页面无排名/超越/第一类 PvP 文案（文本扫描）", async () => {
  setRecord(FULL);
  const html = await renderPage();
  expect(html).not.toMatch(/排名|超越|第一名|冠军|leaderboard/i);
});
