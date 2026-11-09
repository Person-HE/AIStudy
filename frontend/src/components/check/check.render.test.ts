// 检验页/组件 SSR 渲染测试（T-056 验收：四模式可达+chip 口径+结果页 judge）
// learn.render.test.ts 同口径（window 桩先于动态 import；无点击模拟）。
import { beforeAll, expect, it } from "vitest";
import type { Component } from "vue";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
});

async function render(comp: Component, props: Record<string, unknown> = {}): Promise<string> {
  const html = await renderToString(createSSRApp(defineComponent({ render: () => h(comp, props) })));
  return html.replace(/<!--[^>]*-->/g, "");
}

it("ModeShell：mode_source=user → 「你选择的模式 ▾ 可改」+四模式切换 select（R3 覆盖入口）", async () => {
  const ModeShell = (await import("./ModeShell.vue")).default;
  const html = await render(ModeShell, { mode: "socratic", modeSource: "user" });
  expect(html).toContain("你选择的模式：苏格拉底追问 ▾ 可改");
  expect(html).toContain("费曼复述");
  expect(html).toContain("选择题");
  expect(html).toContain("小游戏");
  expect(html).toContain("结束检验");
  expect(html).toContain("中止检验");
});

it("ModeShell：mode_source=ai → 「AI 为你选择：xxx」不可改；离线禁用动作位", async () => {
  const ModeShell = (await import("./ModeShell.vue")).default;
  const ai = await render(ModeShell, { mode: "quiz", modeSource: "ai" });
  expect(ai).toContain("AI 为你选择：选择题");
  expect(ai).not.toContain("▼ 可改");
  expect(ai).not.toContain("▾ 可改");
  const off = await render(ModeShell, { mode: "quiz", modeSource: "user", offline: true });
  // COMP-03 结构性变化（UX-005）：结束检验=StrikeButton（label 在 strike-label span）；中止=k-btn danger
  expect(off).toMatch(/class="strike[^"]*"[^>]*type="button" disabled/);
  expect(off).toMatch(/class="k-btn danger[^"]*"[^>]*disabled/);
  expect(off).toContain("结束检验");
});

it("四模式视图：quiz 题面来自题集/socratic SSEChat 音带/feynman 复述框+讲完了/game MiniGame 分派", async () => {
  const QuizMode = (await import("./QuizMode.vue")).default;
  const quiz = await render(QuizMode, {
    questions: [{ qid: "q1", stem: "一次函数的定义是？", options: ["kx+b", "x²"] }],
  });
  expect(quiz).toContain("一次函数的定义是？");
  expect(quiz).toContain("kx+b");

  const SocraticMode = (await import("./SocraticMode.vue")).default;
  const socr = await render(SocraticMode, {
    messages: [{ role: "ai", text: "什么是参数？" }],
    streaming: "",
    busy: false,
    onSend: () => {},
  });
  expect(socr).toContain("什么是参数？");
  expect(socr).toContain("谈谈你的理解");

  const FeynmanMode = (await import("./FeynmanMode.vue")).default;
  const fey = await render(FeynmanMode, {
    messages: [],
    streaming: "",
    busy: false,
    onSend: () => {},
  });
  expect(fey).toContain("用自己的话把这个小点讲一遍");
  expect(fey).toContain("讲完了");

  const GameMode = (await import("./GameMode.vue")).default;
  const game = await render(GameMode, {
    gameType: "match",
    questions: [{ qid: "q1", stem: "概念A", options: ["解释A"] }],
  });
  expect(game).toContain("先点左列概念");
  expect(game).toContain("概念A");
});

it("ResultPanel：mastered 徽章+judge_summary/judge_signals 依据小字（R2 可视化）", async () => {
  const ResultPanel = (await import("./ResultPanel.vue")).default;
  const html = await render(ResultPanel, {
    lpId: 7,
    completed: {
      check_id: 31,
      result: "mastered",
      judge_signals: { consistency: 0.85, recall_completeness: 0.8, turns: 3, latency_ms: 42100 },
      judge_summary: "概念还原准确，要点齐全",
      lp_status: "已掌握",
    },
  });
  expect(html).toContain("已掌握");
  expect(html).toContain("概念还原准确，要点齐全"); // 验收 4：结果页展示 judge_summary
  expect(html).toContain("85%"); // 依据小字（consistency 可视化）
});

it("ResultPanel：not_mastered 回流说明+重新学 CTA（验收 3 跳转由页面承接）", async () => {
  const ResultPanel = (await import("./ResultPanel.vue")).default;
  const html = await render(ResultPanel, {
    lpId: 9,
    completed: {
      check_id: 32,
      result: "not_mastered",
      judge_signals: null,
      judge_summary: "把二次项系数讲反了",
      lp_status: "未学",
    },
  });
  expect(html).toContain("还没掌握");
  expect(html).toContain("重新学");
  expect(html).toContain("把二次项系数讲反了");
});
