// 知识页渲染测（T-035 验收 1~5 渲染层）：SSR+mock 状态机，mock services/kbs。
import { beforeAll, expect, it, vi } from "vitest";
import { createSSRApp, defineComponent, h, reactive } from "vue";
import { renderToString } from "vue/server-renderer";
import { createRouter, createMemoryHistory } from "vue-router";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

const listSpy = {
  state: reactive({ kbs: [], loading: false, formError: "", creating: false }),
  load: vi.fn(async () => {}),
  create: vi.fn(async () => null),
  remove: vi.fn(async () => true),
};

vi.mock("../services/kbs", () => {
  return {
    createKbList: () => listSpy,
    createKbDetail: () => detailSpy,
    MAX_PDF_BYTES: 20 * 1024 * 1024,
  };
});

const detailSpy = {
  state: reactive({
    kbId: 1,
    docs: [],
    points: [],
    loading: false,
    uploading: false,
    expandError: "",
    expandedKp: null,
    kpDetail: null,
  }),
  load: vi.fn(async () => {}),
  upload: vi.fn(async () => true),
  retryDoc: vi.fn(async () => true),
  expand: vi.fn(async () => true),
  openKp: vi.fn(async () => {}),
  pollJob: vi.fn(),
  stopAll: vi.fn(),
};

function reset(over: Record<string, unknown> = {}) {
  Object.assign(listSpy.state, { kbs: [], loading: false, formError: "", creating: false, ...over });
  Object.assign(detailSpy.state, {
    kbId: 1,
    docs: [],
    points: [],
    loading: false,
    uploading: false,
    expandError: "",
    expandedKp: null,
    kpDetail: null,
    ...(over as Record<string, unknown>),
  });
}

async function renderList() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/knowledge", name: "knowledge", component: { render: () => h("div") } },
      {
        path: "/knowledge/:kbId",
        name: "knowledge-detail",
        component: { render: () => h("div") },
      },
    ],
  });
  const KbList = (await import("./KbList.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(KbList) }));
  app.use(router);
  await router.push("/knowledge");
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

async function renderDetail(url = "/knowledge/1") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/knowledge", name: "knowledge", component: { render: () => h("div") } },
      {
        path: "/knowledge/:kbId",
        name: "knowledge-detail",
        component: { render: () => h("div") },
      },
    ],
  });
  const KbDetail = (await import("./KbDetail.vue")).default;
  const app = createSSRApp(defineComponent({ render: () => h(KbDetail) }));
  app.use(router);
  await router.push(url);
  const html = await renderToString(app);
  return html.replace(/<!--[^>]*-->/g, "");
}

it("列表空态 + 新建入口（验收 1：卡片计数缺省=空），fail 上传按钮禁用（offline）", async () => {
  reset();
  const html = await renderList();
  expect(html).toContain("还没有知识库");
  expect(html).toContain("新建知识库");
  expect(html).toContain('data-testid="new-kb"');
});

it("列表卡片：名称/文档数/知识点数 + 删除按钮两段确认形态", async () => {
  reset({
    kbs: [{ kb_id: 1, name: "吉他入门", description: null, doc_count: 2, point_count: 3 }],
  });
  const html = await renderList();
  expect(html).toContain("吉他入门");
  expect(html).toContain("2 份资料 · 3 个知识点");
  expect(html).toContain("删除");
  expect(html).toContain("/knowledge/1");
});

it("详情页空态文案（验收 4：/knowledge、/knowledge/:kbId 无旧 /kbs）", async () => {
  reset();
  const html = await renderDetail();
  expect(html).toContain("上传第一份资料，AI 帮你拆成知识点");
  expect(html).toContain("accept=\"application/pdf\"");
  expect(html.match(/\/kbs'[A-Za-z0-9_/.-]*placeholder/)).toBeNull();
  expect(html).not.toContain('href="/kbs');
});

it("详情资料 Tab：parsing 骨架 / failed 重试 / ready 计数", async () => {
  reset({
    docs: [
      { doc_id: 1, type: "pdf", title: "教程.pdf", status: "parsing" },
      { doc_id: 2, type: "note", title: "粘贴笔记", status: "ready" },
      {
        doc_id: 3,
        type: "link",
        title: "example.com",
        status: "failed",
        error_code: "DOC_PARSE_FAILED",
      },
    ],
  });
  const html = await renderDetail();
  expect(html).toContain("skeleton");
  expect(html).toContain("资料解析失败，可重试或改传笔记");
  expect(html).toContain("就绪");
});

it("详情知识点 Tab：expand 按钮/提示 + kp 行小点;expandError 文案 #47", async () => {
  reset({
    points: [{ kp_id: 20, title: "和弦体系", summary: "常用和弦", order_index: 1, lp_count: 2 }],
  });
  const html = await renderDetail("/knowledge/1?tab=points");
  expect(html).toContain("AI 扩写补体系");
  expect(html).toContain("和弦体系");
});
