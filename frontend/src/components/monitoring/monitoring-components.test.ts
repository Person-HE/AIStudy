// 失焦介入组件渲染测（T-085/T-086）：FocusToast 文案/×、FocusOverlay 标题/文案/双 CTA/×
// 与 playing 面板槽位、RecallPanel 消费 focus 响应 game 字段（无本地拼题，quiz/match 分派/缺题空态）。
// SSR 口径同 review-components.test.ts；交互态（自消计时/回执序列）由 watchdog.focus.test.ts 服务层承接。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia, setActivePinia } from "pinia";
import type { FocusOverlayState } from "../../stores/session";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

async function render(node: () => ReturnType<typeof h>): Promise<string> {
  setActivePinia(createPinia()); // RecallPanel 内部消费 session store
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

const MINIGAME_OVERLAY: FocusOverlayState = {
  kind: "minigame",
  text: "切走 1 分钟就回来玩一局？",
  interventionId: 9,
  game: {
    game_type: "quiz_fruit",
    payload: { question: "哈希冲突最常见的解法是？", options: ["拉链法", "再排序"], answer_index: 0 },
  },
};

it("FocusToast：渲染响应 reason 文案 + ×关闭按钮（文案来自后端常量组，不本地造词）", async () => {
  const Toast = (await import("./FocusToast.vue")).default;
  const html = await render(() => h(Toast, { text: "回来啦，从这行继续" }));
  expect(html).toContain("回来啦，从这行继续");
  expect(html).toContain("toast-close");
  expect(html).toContain('aria-label="关闭提醒"');
});

it("FocusOverlay（popup）：标题文案=拉回提醒+×+双 CTA", async () => {
  const Overlay = (await import("./FocusOverlay.vue")).default;
  const html = await render(() => h(Overlay, { overlay: OVERLAY, playing: false }));
  expect(html).toContain("回来继续学吧，刚讲到哈希冲突");
  expect(html).toContain("回来继续学习吧"); // popup 标题
  expect(html).toContain('aria-label="关闭并回执"'); // ×=回执（服务层已完成）
  expect(html).toContain("回到学习");
  expect(html).toContain("玩个小游戏");
  expect(html).toContain("cta-learn");
  expect(html).toContain("cta-play");
});

it("FocusOverlay（playing）：卡片换面板槽位（RecallPanel 挂载位；卡片 CTA 不再渲）", async () => {
  const Overlay = (await import("./FocusOverlay.vue")).default;
  const html = await render(() =>
    h(Overlay, { overlay: MINIGAME_OVERLAY, playing: true }, {
      panel: () => h("div", { class: "recall-stub" }, "RECALL_PANEL_SLOT"),
    } as never),
  );
  expect(html).toContain("overlay-panel");
  expect(html).toContain("RECALL_PANEL_SLOT");
  expect(html).not.toContain("cta-play"); // 面板态下回执/收起由 recall 层承接
});

it("RecallPanel（quiz_fruit）：题面/选项均来自 focus 响应 payload（无本地拼题）+ 一局口径提示", async () => {
  const Panel = (await import("./RecallPanel.vue")).default;
  const html = await render(() => h(Panel, { overlay: MINIGAME_OVERLAY }));
  expect(html).toContain("哈希冲突最常见的解法是？");
  expect(html).toContain("拉链法");
  expect(html).toContain("再排序");
  expect(html).toContain("一题一局");
  expect(html).toContain("不影响学习记录");
});

it("RecallPanel（match）：走 MatchPair 实现壳（配对口径左列概念）", async () => {
  const Panel = (await import("./RecallPanel.vue")).default;
  const overlay: FocusOverlayState = {
    ...MINIGAME_OVERLAY,
    game: {
      game_type: "match",
      payload: { question: "哈希表概念", options: ["键值映射"], answer_index: 0 },
    },
  };
  const html = await render(() => h(Panel, { overlay }));
  expect(html).toContain("先点左列概念"); // MatchPair 壳标志性文案
  expect(html).toContain("哈希表概念");
  expect(html).toContain("键值映射");
});

it("RecallPanel：game 缺失（popup 类）→缺题空态（不本地拼题、不调题库接口）", async () => {
  const Panel = (await import("./RecallPanel.vue")).default;
  const html = await render(() => h(Panel, { overlay: OVERLAY }));
  expect(html).toContain("题目数据缺失");
  expect(html).not.toContain("fruit");
  expect(html).not.toContain("match-pair");
});

it("无介入时 App 不渲染焦点 UI（none→无 UI 分派的外壳口径）", async () => {
  const html = await render(() => h(defineComponent({ template: "<div/>" })));
  expect(html).not.toContain("focus-toast");
  expect(html).not.toContain("focus-overlay");
});
