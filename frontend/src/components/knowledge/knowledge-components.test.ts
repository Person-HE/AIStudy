// 知识子组件渲染单测（T-035）：UploadZone 三源/预检、DocRow 三状态、PointTree 展开/expand。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";
import { createRouter, createMemoryHistory } from "vue-router";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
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

it("UploadZone： accepts=application/pdf + 20MB 提示 + 离线禁用", async () => {
  const zone = (await import("./UploadZone.vue")).default;
  const html = await renderWithRouter(zone, { online: true, uploading: false });
  expect(html).toContain('accept="application/pdf"');
  expect(html).toContain("仅 PDF，≤20MB");
  expect(html).toContain("粘贴笔记");
  expect(html).toContain("贴链接");

  const offline = await renderWithRouter(zone, { online: false, uploading: false });
  expect(offline).toMatch(/disabled/);
});

it("DocRow：parsing 骨架；failed → 码文案+重试按钮；ready 状态 chip", async () => {
  const row = (await import("./DocRow.vue")).default;
  const parsing = await renderWithRouter(row, {
    doc: { doc_id: 1, type: "pdf", title: "教程.pdf", status: "parsing" },
    online: true,
  });
  expect(parsing).toContain("skeleton");
  expect(parsing).toContain("解析中");

  const failed = await renderWithRouter(row, {
    doc: {
      doc_id: 2,
      type: "link",
      title: "example.com",
      status: "failed",
      error_code: "DOC_PARSE_FAILED",
    },
    online: true,
  });
  expect(failed).toContain("资料解析失败，可重试或改传笔记");
  expect(failed).toContain("retry");

  const ready = await renderWithRouter(row, {
    doc: { doc_id: 3, type: "note", title: "粘贴笔记", status: "ready" },
    online: true,
  });
  expect(ready).toContain("就绪");
});

it("PointTree：kp 卡行（summary/lp_count）+ expand 按钮 + lp chips 链 /learn/{lpId}", async () => {
  const tree = (await import("./PointTree.vue")).default;
  const html = await renderWithRouter(tree, {
    points: [{ kp_id: 20, title: "和弦体系", summary: "常用和弦", order_index: 1, lp_count: 2 }],
    expandedKp: 20,
    kpDetail: {
      kp_id: 20,
      title: "和弦体系",
      summary: "常用和弦",
      points: [{ lp_id: 5, title: "大和弦", est_minutes: 5, status: "未学", mastery: 0 }],
    },
    expandError: "",
    expandBusy: false,
    online: true,
  });
  expect(html).toContain("和弦体系");
  expect(html).toContain("2 小点");
  expect(html).toContain("AI 扩写补体系");
  expect(html).toContain('href="/learn/5"');
  expect(html).toContain("未学");
});
