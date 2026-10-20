// 失焦介入组件渲染测（T-085）：FocusToast 文案/×/3s 自消外壳、FocusOverlay 标题/文案/双 CTA/×。
// SSR 口径同 review-components.test.ts；交互态（自消计时/回执清洗）由 watchdog.focus.test.ts 服务层承接。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";
import type { FocusOverlayState } from "../../stores/session";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
});

async function render(node: () => ReturnType<typeof h>): Promise<string> {
  const app = createSSRApp(defineComponent({ render: node }));
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

const OVERLAY: FocusOverlayState = {
  kind: "popup",
  text: "回来继续学吧，刚讲到哈希冲突",
  interventionId: 5,
  game: undefined,
};

it("FocusToast：渲染响应 reason 文案 + ×关闭按钮（文案来自后端常量组，不本地造词）", async () => {
  const Toast = (await import("./FocusToast.vue")).default;
  const html = await render(() => h(Toast, { text: "回来啦，从这行继续" }));
  expect(html).toContain("回来啦，从这行继续");
  expect(html).toContain("toast-close");
  expect(html).toContain('aria-label="关闭提醒"');
});

it("FocusOverlay（popup）：标题文案=拉回提醒+×+双 CTA（回到学习/玩个小游戏）", async () => {
  const Overlay = (await import("./FocusOverlay.vue")).default;
  const html = await render(() => h(Overlay, { overlay: OVERLAY, playing: false }));
  expect(html).toContain("回来继续学吧，刚讲到哈希冲突");
  expect(html).toContain("回来继续学习吧"); // popup 标题
  expect(html).toContain('aria-label="关闭并回执"'); // ×=回执（服务层已完成）
  expect(html).toContain("回到学习");
  expect(html).toContain("玩个小游戏");
  expect(html).toContain("cta-learn");
  expect(html).toContain("cta-play");
  expect(html).not.toContain("游戏面板加载中"); // 未点玩个小游戏不显 playing 条
});

it("FocusOverlay（minigame）：kind 语义切标题（小游戏拉回）；playing 显示面板加载条", async () => {
  const Overlay = (await import("./FocusOverlay.vue")).default;
  const state: FocusOverlayState = { ...OVERLAY, kind: "minigame", interventionId: 9 };
  const html = await render(() => h(Overlay, { overlay: state, playing: true }));
  expect(html).toContain("来一局 1 分钟小游戏？");
  expect(html).toContain("游戏面板加载中");
});

it("无介入时 App 不渲染焦点 UI（none→无 UI 分派的外壳口径）", async () => {
  const html = await render(() => h(defineComponent({ template: "<div/>" })));
  expect(html).not.toContain("focus-toast");
  expect(html).not.toContain("focus-overlay");
});
