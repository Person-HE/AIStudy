// 复习域组件渲染测（T-075）：ReviewCard due chip 逾期红标/未来 ontime、SelfReport
// maxlength=500+计数+空禁用+离线禁用、UpcomingBar 按日聚合徽标/空态「暂无排期」。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";
import { createRouter, createMemoryHistory } from "vue-router";
import type { ReviewItem, UpcomingItem } from "../../services/review";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
});

async function render(node: () => ReturnType<typeof h>): Promise<string> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/learn/:lpId?", name: "learn", component: { render: () => h("div") } },
      { path: "/plan", name: "plan", component: { render: () => h("div") } },
    ],
  });
  const app = createSSRApp(defineComponent({ render: node }));
  app.use(router);
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

const BASE: ReviewItem = {
  review_task_id: 1,
  lp: { lp_id: 11, title: "位运算", kb_id: 3 },
  due_at: "2099-01-01T09:00:00Z",
  baseline_interval: "5m",
  ai_adjust: 1.0,
};

it("ReviewCard：未来 due → 今日 chip + 重新学链 + 档位标签", async () => {
  const Card = (await import("./ReviewCard.vue")).default;
  const html = await render(() => h(Card, { item: BASE }));
  expect(html).toContain("位运算");
  expect(html).toContain("今日");
  expect(html).not.toContain("due-chip late");
  expect(html).toContain('href="/learn/11"');
  expect(html).toContain("重新学");
  expect(html).toContain("5m");
});

it("ReviewCard：过期 due → 待复习红标 chip（late 类，非焦虑词）", async () => {
  const Card = (await import("./ReviewCard.vue")).default;
  const html = await render(() =>
    h(Card, { item: { ...BASE, due_at: "2020-01-01T09:00:00Z" } }),
  );
  // SSR 合并静态/动态 class 顺序不保证（late due-chip / due-chip late 均可）
  expect(html).toMatch(/class="(late due-chip|due-chip late)"/);
  expect(html).toContain("待复习");
  expect(html).not.toMatch(/落后|超期|落后于/);
});

it("SelfReport：maxlength=500 + 计数 0/500 + 空文本禁用提交", async () => {
  const SelfReport = (await import("./SelfReport.vue")).default;
  const html = await render(() => h(SelfReport));
  expect(html).toContain('maxlength="500"');
  expect(html).toContain("0/500");
  expect(html).toMatch(/submit[^>]*disabled/);
});

it("SelfReport：offline/ busy 双禁用 + 占位文案", async () => {
  const SelfReport = (await import("./SelfReport.vue")).default;
  const html = await render(() => h(SelfReport, { disabled: true, busy: false }));
  expect(html).toContain("disabled");
  expect(html).toContain("说说这次复习你记住了多少");
});

it("UpcomingBar：按日聚合计数（同日两项归一枚标）+ 空态暂无排期", async () => {
  const Bar = (await import("./UpcomingBar.vue")).default;
  const items: UpcomingItem[] = [
    { lp_id: 11, title: "位运算", due_at: "2026-10-21T09:00:00Z" }, // 本地 17:00
    { lp_id: 12, title: "快排", due_at: "2026-10-21T11:00:00Z" }, // 本地 19:00（同日）
    { lp_id: 13, title: "哈希", due_at: "2026-10-22T09:00:00Z" },
  ];
  const html = await render(() => h(Bar, { items }));
  expect(html).toContain("未来 7 天");
  expect((html.match(/class="dot[^"]*"/g) ?? []).length).toBe(2); // 聚合后两天两枚
  expect(html).toContain("10/21");
  expect(html).toContain("10/22");
  expect(html).toMatch(/10\/21<b[^>]*>2<\/b>/); // 同日聚合计数
  expect(html).toMatch(/10\/22<b[^>]*>1<\/b>/);

  const empty = await render(() => h(Bar, { items: [] }));
  expect(empty).toContain("暂无排期");
});
