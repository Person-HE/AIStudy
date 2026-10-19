// 全局反馈组件渲染单测（T-012 验收 1/2/空态）：node 环境经 vue/server-renderer 渲染断言，
// 无 jsdom（T-010 口径）；离线/降级显隐由 store 状态驱动（online/offline 事件接线见实机核验）。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia, setActivePinia, type Pinia } from "pinia";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

/** 独立 pinia 渲染目标组件；tune 在渲染前改 store 状态 */
async function renderSfc(
  comp: object,
  tune: (pinia: Pinia) => void = () => {},
  props: Record<string, unknown> = {},
  slots: Record<string, () => unknown> = {},
): Promise<string> {
  const pinia = createPinia();
  setActivePinia(pinia);
  tune(pinia);
  const app = createSSRApp(
    defineComponent({ render: () => h(comp, props, slots) }),
  );
  app.use(pinia);
  return renderToString(app);
}

it("OfflineBanner：offline=false 不渲染；true 出现固定文案（AC-001-2 逐字）", async () => {
  const banner = (await import("./OfflineBanner.vue")).default;
  const { useSessionStore } = await import("../../stores/session");
  const offlineText = "当前离线，AI 功能不可用，本地已学内容仍可查看";
  const hidden = await renderSfc(banner, (p) => {
    useSessionStore(p).offline = false;
  });
  expect(hidden).not.toContain("当前离线");
  const shown = await renderSfc(banner, (p) => {
    useSessionStore(p).offline = true;
  });
  expect(shown).toContain(offlineText);
});

it("ErrorBanner：aiDegraded 置位出现 AI 降级文案，未置位不出现", async () => {
  const banner = (await import("./ErrorBanner.vue")).default;
  const { useSessionStore } = await import("../../stores/session");
  const hidden = await renderSfc(banner, (p) => {
    useSessionStore(p).aiDegraded = false;
  });
  expect(hidden).not.toContain("AI 暂不可用");
  const shown = await renderSfc(banner, (p) => {
    useSessionStore(p).aiDegraded = true;
  });
  expect(shown).toContain("AI 暂不可用，本地已学内容仍可查看");
});

it("EmptyState：插画占位+标题+CTA slot 渲染", async () => {
  const empty = (await import("./EmptyState.vue")).default;
  const html = await renderSfc(
    empty,
    undefined,
    { title: "还没有目标" },
    { default: () => h("button", "去定一个") },
  );
  expect(html).toContain("还没有目标");
  expect(html).toContain("去定一个");
  expect(html).toContain("empty-state");
  expect(html).toContain("class=\"art\""); // 插画占位存在
});
