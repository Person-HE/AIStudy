// 诊断子组件渲染单测（T-027）：ChatBubble 角色形态、QuestionCard 题干+选中态。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
});

async function render(comp: object, props: Record<string, unknown>, slots: Record<string, () => unknown> = {}) {
  const app = createSSRApp(defineComponent({ render: () => h(comp, props, slots) }));
  return renderToString(app);
}

it("ChatBubble：user 右气泡 is-user、ai 左气泡；streaming 时带光标位", async () => {
  const bubble = (await import("./ChatBubble.vue")).default;
  const user = await render(bubble, { role: "user", text: "零基础" });
  expect(user).toContain("is-user");
  expect(user).toContain("零基础");
  const ai = await render(bubble, { role: "ai", text: "有编程经验吗？", streaming: true });
  expect(ai).toContain("is-ai");
  expect(ai).toContain("▍");
  const idle = await render(bubble, { role: "ai", text: "稳了" });
  expect(idle).not.toContain("▍");
});

it("QuestionCard：题干+每选项一个 radio；answer 命中的选项 checked", async () => {
  const card = (await import("./QuestionCard.vue")).default;
  const item = { qid: "t1", stem: "2*3=?", options: ["5", "6", "7"] };
  const html = await render(card, { item, answer: "6" });
  expect(html).toContain("2*3=?");
  expect(html).toContain('name="t1"');
  expect(html).toContain('value="5"');
  expect(html).toContain('value="7"');
  expect(html).toMatch(/value="6"[^>]*checked|checked[^>]*value="6"/);
});
