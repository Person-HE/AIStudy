// 计划子组件渲染单测（T-028）：GoalCreateCard 三字段、ChecklistRow 勾选/chips/灰态、DecomposePlaceholder 双态。
import { beforeAll, expect, it, vi } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";
import { createRouter, createMemoryHistory } from "vue-router";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
});

async function renderWithRouter(comp: object, props: Record<string, unknown>) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/learn/:lpId", name: "learn", component: { render: () => h("div") } }],
  });
  const app = createSSRApp(defineComponent({ render: () => h(comp, props) }));
  app.use(router);
  await router.push("/");
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

it("GoalCreateCard：description(≤500)/source_text 两显式字段+diagnostic_id 隐藏预填", async () => {
  const card = (await import("./GoalCreateCard.vue")).default;
  const html = await renderToString(
    createSSRApp(defineComponent({ render: () => h(card, { diagnosticId: 3 }) })),
  );
  expect(html).toContain('maxlength="500"');
  expect(html).toContain('name="diagnostic_id"');
  expect(html).toContain('value="3"');
  expect(html).toContain("创建并开始拆解");
  // 无 title/target_minutes 字段（契约 §3 三字段封闭）
  expect(html).not.toContain("target_minutes");
});

it("ChecklistRow：done 行灰态、点位 chip 链到 /learn/{lp_id}、估时/状态可见", async () => {
  const row = (await import("./ChecklistRow.vue")).default;
  const item = {
    checklist_item_id: 10,
    done: true,
    points: [{ lp_id: 5, title: "SELECT 基础", est_minutes: 5, status: "已掌握", kb_id: 2 }],
  };
  const html = await renderWithRouter(row, { item });
  expect(html).toContain("checklist-row done");
  expect(html).toContain('href="/learn/5"');
  expect(html).toContain("SELECT 基础");
  expect(html).toContain("5min");
  expect(html).toContain("已掌握");
  expect(html).toMatch(/type="checkbox"[^>]*checked|checked[^>]*type="checkbox"/);
});

it("DecomposePlaceholder：pending→骨架+「AI 拆解中…」；failed→「重试」CTA", async () => {
  const ph = (await import("./DecomposePlaceholder.vue")).default;
  const pending = await renderToString(
    createSSRApp(defineComponent({ render: () => h(ph, { decompose: { status: "pending" } }) })),
  );
  expect(pending).toContain("AI 拆解中…");
  expect(pending).toContain("skeleton");
  const failed = await renderToString(
    createSSRApp(
      defineComponent({
        render: () => h(ph, { decompose: { status: "failed", error_code: "DECOMPOSE_FAILED" } }, { retry: () => h("span") }),
      }),
    ),
  );
  expect(failed).toContain("计划生成失败，可点重试");
  expect(failed).toContain("retry");
});
