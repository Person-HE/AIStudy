// 知识页状态机单测（T-035 逻辑层）：注入 fake deps/计时器，不出网。
import { beforeAll, describe, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

function clone(x) {
  return JSON.parse(JSON.stringify(x));
}

async function load() {
  const mod = await import("./kbs");
  return mod;
}

const KBS_RESP = {
  items: [{ kb_id: 1, name: "吉他入门", description: null, doc_count: 2, point_count: 3 }],
};
const DOCS_RESP = {
  items: [
    { doc_id: 10, type: "pdf", title: "教程.pdf", status: "parsing" },
    { doc_id: 11, type: "note", title: "粘贴笔记", status: "ready" },
  ],
};
const POINTS_RESP = {
  items: [{ kp_id: 20, title: "和弦体系", summary: "常用和弦", order_index: 1, lp_count: 2 }],
};

function makeDeps(impl: {
  get?: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  post?: (path: string, body?: unknown) => Promise<unknown>;
  postForm?: (path: string, form: FormData) => Promise<unknown>;
  del?: (path: string, body?: unknown) => Promise<unknown>;
  online?: () => boolean;
}) {
  const fns = new Map<number, () => void>();
  const stops: number[] = [];
  const get = vi.fn(impl.get ?? (async () => ({})));
  const post = vi.fn(impl.post ?? (async () => ({})));
  const postForm = vi.fn(impl.postForm ?? (async () => ({})));
  const del = vi.fn(impl.del ?? (async () => ({})));
  const toast = vi.fn();
  let nextId = 1;
  const every = vi.fn((fn: () => void) => {
    const id = nextId++;
    fns.set(id, fn);
    return id;
  });
  const stop = vi.fn((id: number) => stops.push(id));
  const online = impl.online ?? (() => navigator.onLine);
  return {
    deps: { get, post, postForm, del, every, stop, toast, online } as never,
    get,
    post,
    postForm,
    del,
    toast,
    fns,
    stops,
  };
}

describe("createKbList（规则 1：卡片/新建/删除）", () => {
  it("load 双计数出卡片；create 成功刷新；同名校验失败→表单错误文案 #12", async () => {
    const { createKbList } = await load();
    const d = makeDeps({
      get: async (path) => (path === "/api/v1/kbs" ? clone(KBS_RESP) : {}),
      post: async () => {
        throw { code: "KB_NAME_EXISTS", message: "知识库已存在" };
      },
    });
    const board = createKbList(d.deps);
    await board.load();
    expect(board.state.kbs).toHaveLength(1);

    await board.create("", "");
    expect(board.state.formError).toBe("请输入知识库名称"); // 表单级拦截不发请求
    expect(d.post).not.toHaveBeenCalled();

    await board.create("吉他入门", null);
    expect(board.state.formError).toBe("知识库已存在");

    const error = { code: "INTERNAL_ERROR", message: "出错了" };
    const d2 = makeDeps({
      get: async () => clone(KBS_RESP),
      post: async () => {
        throw error;
      },
    });
    const board2 = createKbList(d2.deps);
    await board2.create("新库", "x");
    expect(board2.state.formError).toBe("出错了，请重试；已记录");
  });

  it("remove 两段确认语义由页面承接；service 单次调 DELETE confirm:true 并刷新", async () => {
    const { createKbList } = await load();
    const d = makeDeps({
      get: async () => clone(KBS_RESP),
      del: async () => ({}),
    });
    const board = createKbList(d.deps);
    await board.load();
    const ok = await board.remove(1);
    expect(ok).toBe(true);
    expect(d.del).toHaveBeenCalledWith("/api/v1/kbs/1", { confirm: true });
    expect(board.state.kbs).toHaveLength(0);

    const d2 = makeDeps({
      get: async () => clone(KBS_RESP),
      del: async () => {
        throw { code: "CONFIRM_REQUIRED", message: "请确认操作" };
      },
    });
    const board2 = createKbList(d2.deps);
    await board2.load();
    const failed = await board2.remove(1);
    expect(failed).toBe(false);
    expect(d2.toast).toHaveBeenCalled();
  });
});

describe("createKbDetail（规则 2/3：三源上传+2s job 轮询）", () => {
  it("资料+点位双拉;PDF 文件扩展名预检不发请求（AC-006-2）", async () => {
    const { createKbDetail } = await load();
    const d = makeDeps({
      get: async (path) => {
        if (path.endsWith("/docs")) return clone(DOCS_RESP);
        if (path.endsWith("/points")) return clone(POINTS_RESP);
        return {};
      },
    });
    const board = createKbDetail(1, d.deps);
    await board.load();
    expect(board.state.docs).toHaveLength(2);
    expect(board.state.points).toHaveLength(1);

    await board.upload({ file: new File(["x"], "notes.txt") });
    expect(d.postForm).not.toHaveBeenCalled();
    expect(board.state.expandError).toBe("不支持该格式（仅 PDF/笔记/链接）");

    const big = new File(["x".repeat(21)], "big.pdf");
    Object.defineProperty(big, "size", { value: 21 * 1024 * 1024 });
    await board.upload({ file: big });
    expect(d.postForm).not.toHaveBeenCalled();
    expect(board.state.expandError).toBe("文件过大（≤20MB）");
  });

  it("PDF 合法上传→FormData multipart；job pending→done 停轮刷新", async () => {
    const { createKbDetail } = await load();
    let stage = 0;
    let quiz = 0;
    const d = makeDeps({
      get: async (path) => {
        if (path.endsWith("/docs")) return clone(DOCS_RESP);
        if (path.endsWith("/points")) return clone(POINTS_RESP);
        if (/\/jobs\//.test(path)) return { job_id: 33, status: ++quiz >= 2 ? "done" : "pending" };
        return {};
      },
      postForm: async () => {
        stage += 1;
        return { doc_id: 10, job_id: 33 };
      },
    });
    const board = createKbDetail(1, d.deps);
    const f = new File(["%PDF-1.4"], "lesson.pdf");
    Object.defineProperty(f, "size", { value: 1000 });
    const ok = await board.upload({ file: f });
    expect(ok).toBe(true);
    expect(d.postForm).toHaveBeenCalledTimes(1);
    expect(board.state.uploading).toBe(false);

    const tick = [...d.fns.values()][0];
    await tick(); // pending → 继续轮
    expect(d.stops).toHaveLength(0);
    quiz = 1;
    await tick(); // done → 停轮+刷新
    expect(d.stops).toHaveLength(1);
  });

  it("note 即时 ready：自动接续 expand 并挂轮询；link 走 parse job 轮询", async () => {
    const { createKbDetail } = await load();
    const d = makeDeps({
      get: async (path) => (path.endsWith("/docs") ? clone(DOCS_RESP) : path.endsWith("/points") ? clone(POINTS_RESP) : {}),
      post: async (path) =>
        path.endsWith("/expand") ? { job_id: 77 } : { doc_id: 12, job_id: 0 },
    });
    const board = createKbDetail(1, d.deps);
    await board.upload({ note: "梯度下降三步法" });
    expect(d.post).toHaveBeenCalledWith("/api/v1/kbs/1/docs", { type: "note", content: "梯度下降三步法" });
    // note 即时 ready（无 parse job），但后端自动接续 expand → 前端接管该 job 轮询
    expect(d.post).toHaveBeenCalledWith("/api/v1/kbs/1/expand", { scope: "kb" });
    expect(d.fns.size).toBe(1);
    const d2 = makeDeps({
      get: async (path) => (path.endsWith("/docs") ? clone(DOCS_RESP) : path.endsWith("/points") ? clone(POINTS_RESP) : {}),
      post: async () => ({ doc_id: 13, job_id: 44 }),
    });
    const b2 = createKbDetail(1, d2.deps);
    await b2.upload({ link: "https://e.com/post" });
    expect(d2.fns.size).toBe(1); // link 走 parse job → 轮询
  });

  it("expand：成功挂轮询；409 #47 → 文案 Expand_Failed;expandError 出现在 state", async () => {
    const { createKbDetail } = await load();
    const d = makeDeps({
      get: async (path) => (path.endsWith("/docs") ? clone(DOCS_RESP) : path.endsWith("/points") ? clone(POINTS_RESP) : {}),
      post: async () => ({ job_id: 55 }),
    });
    const board = createKbDetail(1, d.deps);
    await board.load();
    const ok = await board.expand();
    expect(ok).toBe(true);
    expect(d.fns.size).toBe(1); // 扩写 job 挂轮询

    const d2 = makeDeps({
      get: async () => clone(DOCS_RESP),
      post: async () => {
        throw { code: "EXPAND_IN_PROGRESS", message: "该库正在生成内容，请稍后再试" };
      },
    });
    const b2 = createKbDetail(1, d2.deps);
    const bad = await b2.expand();
    expect(bad).toBe(false);
    expect(b2.state.expandError).toBe("该库正在生成内容，请稍后再试");
  });

  it("离线：upload 前置 navigator.onLine（UploadZone 禁用按钮由视图层承接）", async () => {
    const { createKbDetail } = await load();
    const d = makeDeps({
      get: async () => clone(DOCS_RESP),
      post: async () => {
        throw Object.assign(new Error("offline-fetch-fail"), { code: "NETWORK_OFFLINE", message: "当前离线" });
      },
      online: () => false,
    });
    const board = createKbDetail(1, d.deps);
    const bad = await board.upload({ note: "x" });
    expect(bad).toBe(false);
  });
});
