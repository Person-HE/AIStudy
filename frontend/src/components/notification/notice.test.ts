// 通知组件渲染单测（T-095 验收 1）：node 环境经 vue/server-renderer 渲染断言（无 jsdom）。
// 断言面：NoticeItem title/body/time/未读点+已读灰化；BellButton 角标随 store.unreadCount
// （0 无角标、120 → 99+、3 → 原数）与收起态无下拉面板（badgeLabel 分支在 store 单测已断言）。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h, type VNode } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia, setActivePinia, type Pinia } from "pinia";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { onLine: true },
    configurable: true,
  });
  Object.defineProperty(globalThis, "localStorage", {
    value: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    configurable: true,
  });
});

async function renderSfc(
  comp: object,
  tune: (pinia: Pinia) => void = () => {},
  props: Record<string, unknown> = {},
): Promise<string> {
  const pinia = createPinia();
  setActivePinia(pinia);
  tune(pinia);
  const app = createSSRApp(defineComponent({ render: () => h(comp as never, props) as VNode }));
  app.use(pinia);
  return renderToString(app);
}

it("NoticeItem：title/body 渲染；未读显示提醒点", async () => {
  const item = (await import("./NoticeItem.vue")).default;
  const base = {
    notification_id: 5,
    channel: "inapp" as const,
    title: "到复习时间了",
    body: "《位运算》到复习时间了",
    status: "unread" as const,
    biz_ref: { type: "review", id: 33 },
    created_at: "2026-10-21T02:05:00Z",
  };
  const html = await renderSfc(item, () => {}, { item: base } as never);
  expect(html).toContain("到复习时间了");
  expect(html).toContain("《位运算》到复习时间了");
  expect(html).toContain("dot"); // 未读提醒点
  const read = await renderSfc(
    item,
    () => {},
    { item: { ...base, status: "read" } } as never,
  );
  expect(read).toContain("muted"); // 已读灰化
});

it("BellButton：0 无角标、120 显 99+、3 显原数；收起态无下拉面板", async () => {
  const bell = (await import("./BellButton.vue")).default;
  const { useNoticeStore } = await import("../../stores/notice");
  const none = await renderSfc(bell, (pinia) => {
    useNoticeStore(pinia).unreadCount = 0;
  });
  expect(none).toContain("通知");
  expect(none).not.toContain('class="badge"');
  expect(none).not.toContain("Web Push"); // 收起：无面板内 push 开关入口
  const plus = await renderSfc(bell, (pinia) => {
    useNoticeStore(pinia).unreadCount = 120;
  });
  expect(plus).toContain("99+");
  expect(plus).not.toContain(">120<");
  const three = await renderSfc(bell, (pinia) => {
    useNoticeStore(pinia).unreadCount = 3;
  });
  expect(three).toContain(">3</span>");
});
