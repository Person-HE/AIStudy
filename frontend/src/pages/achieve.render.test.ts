// 成就页渲染测（T-063 验收 3/4）：等级环/exp 条/Lv 数字、三属性雷达（memory/logic/focus
// 全部可见零值也可渲染）、徽章墙全 8 格（未解锁=灰+锁+未解锁，且不显示达成进度数字——反焦虑）、
// 红线文本扫描（零排名/超越/第一）、升级/新徽章 toast 由服务层负责此处不测。
import { beforeAll, expect, it, vi } from "vitest";
import { createSSRApp, defineComponent, h, reactive } from "vue";
import { renderToString } from "vue/server-renderer";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

type AchState = {
  level: number;
  exp: number;
  attributes: { focus: number; memory: number; logic: number };
  badges: string[];
  progress: number;
  updated_at: string | null;
  loading: boolean;
};

const boardSpy = {
  state: reactive<AchState>({
    level: 1,
    exp: 0,
    attributes: { focus: 0, memory: 0, logic: 0 },
    badges: [],
    progress: 0,
    updated_at: null,
    loading: false,
  }),
  load: vi.fn(async () => {}),
  trendPair: vi.fn(async () => ({ items: [], total: null })),
};

vi.mock("../services/records", () => ({
  createAchievement: () => boardSpy,
}));

function setBody(over: Partial<AchState>): void {
  Object.assign(boardSpy.state, {
    level: 1,
    exp: 0,
    attributes: { focus: 0, memory: 0, logic: 0 },
    badges: [],
    progress: 0,
    updated_at: null,
    loading: false,
    ...over,
  });
}

async function renderPage(): Promise<string> {
  const Achieve = (await import("./Achieve.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(Achieve) }));
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

it("角色面板：Lv 数字 + exp 数值 + 等级环 svg（aria-label）", async () => {
  setBody({ level: 3, exp: 350, progress: 0.4 });
  const html = await renderPage();
  expect(html).toContain("Lv.");
  expect(html).toContain("350 exp");
  expect(html).toContain('aria-label="等级进度环"');
  expect(html).toContain('data-testid="exp-bar"');
});

it("三属性雷达：memory/logic/focus 均渲染（零值也可见）", async () => {
  setBody({});
  const html = await renderPage();
  expect(html).toContain('data-testid="stat-radar"');
  expect(html).toMatch(/memory\s*0/);
  expect(html).toMatch(/logic\s*0/);
  expect(html).toMatch(/focus\s*0/);
});

it("徽章墙：8 格枚举；earned=金边勾、locked=灰+锁+未解锁", async () => {
  setBody({ badges: ["first_master", "streak_7"] });
  const html = await renderPage();
  expect(html).toContain('data-testid="badge-wall"');
  for (const label of ["首战告捷", "小成十点", "卓有成就", "学海无涯", "七日绵延", "出手不凡", "温故知新", "功成名就"]) {
    expect(html).toContain(label);
  }
  expect((html.match(/badge locked/g) ?? []).length).toBe(6);
  expect(html).toContain("未解锁");
});

it("反焦虑红线：未解锁徽章不显示达成进度数字", async () => {
  setBody({ badges: [] });
  const html = await renderPage();
  expect(html).not.toMatch(/\d\/\d+/); // 如 3/10 类进度数字不得出现
});

it("红线：页面无排名/超越/第一类 PvP 文案（文本扫描）", async () => {
  setBody({ badges: ["master_10"] });
  const html = await renderPage();
  expect(html).not.toMatch(/排名|超越|第一名|冠军|leaderboard/i);
});
