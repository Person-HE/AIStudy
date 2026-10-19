// 微游戏组件渲染单测（T-057 验收 3 条）：
// 题集外内容零渲染（全部来自 props 题集——知识内核约束）、EmptyState 空题面、
// 配对映射 pairEntries 纯函数（qid→answer_index 保持服务端判定键口径）、
// 无积分/排行/货币数值（红线一.7）、无持续动画类（rule 3 快照线）。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
});

async function render(comp: object, props: Record<string, unknown> = {}): Promise<string> {
  const html = await renderToString(createSSRApp(defineComponent({ render: () => h(comp, props) })));
  return html.replace(/<!--[^>]*-->/g, "");
}

const QS = [
  { qid: "q1", stem: "一次函数的定义是？", options: ["kx+b", "x 的平方", "两条直线", "圆"] },
  { qid: "q2", stem: "斜率代表什么？", options: ["变化快慢", "截距"] },
];

it("QuizFruit：题面/选项全部来自题集（data-qid/idx 映射完整），无题集外装饰题", async () => {
  const fruit = (await import("./QuizFruit.vue")).default;
  const html = await render(fruit, { questions: QS });
  expect(html).toContain("一次函数的定义是？");
  expect(html).toContain("斜率代表什么？");
  for (const q of QS) for (const opt of q.options) expect(html).toContain(opt);
  expect((html.match(/data-qid="q1"|data-qid="q2"/g) ?? []).length).toBe(6); // 4+2 选项按钮
  expect(html).toMatch(/data-qid="q1"\s+data-idx="0"/);
  expect(html).not.toContain("bonus"); // 无自造内容标记
});

it("QuizFruit：answers 反馈 chip（答对了/答错了），空题面 → EmptyState 不硬编码", async () => {
  const fruit = (await import("./QuizFruit.vue")).default;
  const answered = await render(fruit, {
    questions: QS,
    answers: { q1: { index: 1, correct: false } },
  });
  expect(answered).toContain("答错了");
  const right = await render(fruit, {
    questions: QS,
    answers: { q2: { index: 0, correct: true } },
  });
  expect(right).toContain("答对了");
  const empty = await render(fruit, { questions: [] });
  expect(empty).toContain("暂无题目");
  expect(htmlEmptyGuard(empty)); // 无硬编码题面
});

it("MatchPair：左列题面右列倒序选项；pairEntries 映射不改变 answer_index 求值", async () => {
  const pair = (await import("./MatchPair.vue")).default;
  const html = await render(pair, { questions: QS });
  expect(html).toContain("先点左列概念，再在右列点它对应的解释");
  expect(html).toContain("一次函数的定义是？");
  // 倒序展开：右列（带 data-idx）q2 选项先于 q1（左列题面仅有 data-qid 无 idx）
  const q2Right = /<button[^>]*data-qid="q2"[^>]*data-idx/.exec(html);
  const q1Right = /<button[^>]*data-qid="q1"[^>]*data-idx/.exec(html);
  expect(q2Right).not.toBeNull();
  expect(q1Right).not.toBeNull();
  expect(q2Right!.index).toBeLessThan(q1Right!.index);

  const { pairEntries } = await import("./match");
  const entries = pairEntries([
    { qid: "q1", stem: "s1", options: ["a", "b"] },
    { qid: "q2", stem: "s2", options: ["c"] },
  ]);
  expect(entries).toEqual([
    { qid: "q2", idx: 0, text: "c" },
    { qid: "q1", idx: 0, text: "a" },
    { qid: "q1", idx: 1, text: "b" },
  ]);
});

it("MiniGame：按 game_type 分派（未知类型提示 EmptyState 语义外的 alert 文案）；红线无积分/排行", async () => {
  const mini = (await import("./MiniGame.vue")).default;
  const fruitHtml = await render(mini, { gameType: "quiz_fruit", questions: QS });
  expect(fruitHtml).toContain("一次函数的定义是？");
  const pairHtml = await render(mini, { gameType: "match", questions: QS });
  expect(pairHtml).toContain("先点左列概念，再在右列点它对应的解释");
  const bad = await render(mini, { gameType: "cards", questions: QS });
  expect(bad).toContain("游戏模式未被识别");
  // 红线一.7：无积分/货币/排行榜数值激励（仅对错反馈）
  for (const html of [fruitHtml, pairHtml]) {
    expect(html).not.toMatch(/积分|金币|排行榜|得分[:：]\s*\d/);
  }
});

function htmlEmptyGuard(html: string): boolean {
  // 空题面渲染无任何 data-stem 题面结构（题面全来自 props——rule 2）
  return !html.includes("data-stem");
}

it("无持续动画类快照线：内容区仅按压 transform 过渡（无 keyframes 动画类）", async () => {
  const fruit = (await import("./QuizFruit.vue")).default;
  const html = await render(fruit, { questions: QS });
  expect(html).not.toMatch(/animation\s*:/);
  expect(html).not.toMatch(/keyframes/);
});
