// 学习流程状态机单测（T-046 验收逻辑层）：注入 fake deps，不出网（T-010 口径）。
// 覆盖：enter 恢复位写入+四模式解析、complete 采样聚合+today 下一 LP、
// text/media 重试入队、QA 流（token/done/越界 error/retry 复用同问）、B19 正文不落 localStorage。
import { beforeAll, describe, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  const store = new Map<string, string>();
  const setCalls: string[] = [];
  globalThis.localStorage = {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => {
      store.set(k, String(v));
      setCalls.push(k);
    },
    removeItem: (k: string) => store.delete(k),
    // 供断言：本模块生命周期内全部写入键
    __keys: () => [...new Set(setCalls)],
  } as never;
});

function lessonFixture(textStatus: "pending" | "ready" | "failed") {
  return {
    lp: { lp_id: 7, title: "SELECT 基础", est_minutes: 5, status: "学习中", mastery: "?" },
    original_text: JSON.stringify({
      title: "SELECT 语句精讲",
      overview: "O 一句话",
      points: [
        { heading: "基本形态", body: "B 正文", formula: "SELECT a FROM t", example: "查教室" },
        { heading: "过滤", body: "B2" },
      ],
      summary: "S 小结",
    }),
    text: textStatus === "pending" ? { status: "pending", job_id: 401 } : { status: textStatus, ...(textStatus === "failed" ? { error_code: "TEXT_GENERATION_FAILED" } : {}) },
    video: { status: "ready", media_id: 1, progress: 1.0, file_url: "/api/v1/files/u1/f.webm" },
    animation: { status: "queued" },
  };
}

function makeDeps() {
  const setCalls: string[] = [];
  const get = vi.fn(async (path: string) => {
    if (path === "/api/v1/today") {
      return {
        date: "2026-10-19",
        items: [
          {
            checklist_item_id: 1,
            done: false,
            points: [
              { lp_id: 7, title: "SELECT 基础", est_minutes: 5, status: "待检", kb_id: 2 },
              { lp_id: 9, title: "WHERE 过滤", est_minutes: 5, status: "未学", kb_id: 2 },
            ],
          },
          {
            checklist_item_id: 2,
            done: false,
            points: [{ lp_id: 12, title: "GROUP BY", est_minutes: 5, status: "未学", kb_id: 2 }],
          },
        ],
        goals: [],
      };
    }
    if (path.endsWith("/lesson") || path.endsWith("/qa")) {
      return lessonFixture("ready");
    }
    throw Object.assign(new Error("404"), { code: "RESOURCE_NOT_FOUND", message: "资源不存在或已删除" });
  }) as never;
  const post = vi.fn(async (path: string, body?: unknown) => {
    if (path.endsWith("/complete")) return { lp_id: 7, status: "待检" };
    if (path.endsWith("/lesson/media")) return { job_id: 501 };
    throw Object.assign(new Error("500"), { code: "INTERNAL_ERROR", message: "出错了" });
  }) as never;
  const sseCalls: { path: string; opts: Record<string, unknown> }[] = [];
  const sse = vi.fn((path: string, opts: Record<string, unknown>) => {
    sseCalls.push({ path, opts });
    return { close: () => {}, lastEventId: "ev-3" };
  }) as never;
  const timers: number[] = [];
  const deps = {
    get,
    post,
    sse,
    every: (fn: () => void, ms: number) => {
      void fn;
      void ms;
      const id = timers.length + 1;
      timers.push(id);
      return id;
    },
    stop: (id: number) => void timers.indexOf(id),
    toast: vi.fn(),
  };
  return { deps, get, post, sseCalls, timers, setCalls };
}

async function load() {
  const { createLearnFlow } = await import("./learn");
  return createLearnFlow;
}

describe("enter（规则 1/3：恢复位+四模式解析）", () => {
  it("enter 写 last_lp_id（唯一 localStorage 键，B19 正文不缓存）并解析四模式", async () => {
    const createLearnFlow = await load();
    const { deps } = makeDeps();
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementationOnce(async () => lessonFixture("ready"));
    const flow = createLearnFlow(deps as never);
    const ok = await flow.enter(7);
    expect(ok).toBe(true);
    expect(localStorage.getItem("last_lp_id")).toBe("7");
    const keys = (globalThis.localStorage as unknown as { __keys: () => string[] }).__keys();
    expect(keys).toEqual(["last_lp_id"]); // 只写恢复位一键（无课件正文缓存）
    expect(flow.state.content).not.toBeNull();
    expect(flow.state.content?.title).toBe("SELECT 语句精讲");
    expect(flow.state.content?.points[0].formula).toBe("SELECT a FROM t");
    expect(flow.state.content?.points[0].example).toBe("查教室");
  });

  it("非四模式 JSON → content=null（纯文本回退）", async () => {
    const createLearnFlow = await load();
    const { deps } = makeDeps();
    const flow = createLearnFlow(deps as never);
    const get = deps.get as ReturnType<typeof vi.fn>;
    const fixture = lessonFixture("ready");
    (fixture as { original_text: string }).original_text = "这是纯文本的历史课件";
    get.mockImplementationOnce(async () => fixture);
    await flow.enter(7);
    expect(flow.state.content).toBeNull();
    expect(flow.state.lesson).not.toBeNull();
  });

  it("load 失败（404）→ lessonError 文案透出，停留空态", async () => {
    const createLearnFlow = await load();
    const { deps } = makeDeps();
    const flow = createLearnFlow(deps as never);
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementationOnce(async () => {
      throw Object.assign(new Error("404"), { code: "RESOURCE_NOT_FOUND", message: "资源不存在或已删除" });
    });
    const ok = await flow.enter(999);
    expect(ok).toBe(false);
    expect(flow.state.lessonError).toBe("资源不存在或已删除");
    expect(flow.state.lessonErrorCode).toBe("RESOURCE_NOT_FOUND");
  });
});

describe("complete（规则 4：采样聚合→待检→今日下一 LP）", () => {
  it("POST complete body 带 study_seconds；lp.status 置待检；next=今日下一个未掌握", async () => {
    const createLearnFlow = await load();
    const { deps, post } = makeDeps();
    const flow = createLearnFlow(deps as never);
    (deps.get as unknown as { mockImplementationOnce: (f: () => unknown) => void });
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementationOnce(async () => lessonFixture("ready"));
    await flow.enter(7);
    flow.addSampledSeconds(30);
    flow.addSampledSeconds(45); // 30+45=75s
    const postFn = post as unknown as ReturnType<typeof vi.fn>;
    const next = await flow.completeAndNext();
    expect(next).toBe(9); // 今日清单 lp 9（未学）为下一站
    expect(flow.state.lesson?.lp.status).toBe("待检"); // chip 即时更新（验收 2）
    const completeBody = postFn.mock.calls.find((c: unknown[]) => String(c[0]).endsWith("/complete"))?.[1];
    expect(completeBody).toEqual({ study_seconds: 75 });
  });

  it("今日无更多未掌握点 → next=null（页面回 /plan）", async () => {
    const createLearnFlow = await load();
    const base = await import("./learn");
    void base;
    const { deps } = makeDeps();
    const flow = createLearnFlow(deps as never);
    // 全部已掌握的 today
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementation(async (path: string) => {
      if (path === "/api/v1/today") {
        return {
          items: [{ checklist_item_id: 1, done: false, points: [{ lp_id: 7, title: "t", est_minutes: 5, status: "已掌握", kb_id: 2 }] }],
          goals: [],
        };
      }
      return lessonFixture("ready");
    });
    get.mockImplementationOnce(async () => lessonFixture("ready"));
    await flow.enter(7);
    const next = await flow.completeAndNext();
    expect(next).toBeNull();
  });
});

describe("text/media 重试（规则 1/2）", () => {
  it("retryText：POST media {media_type:'text'} → text 置 pending+job_id 轮询", async () => {
    const createLearnFlow = await load();
    const { deps } = makeDeps();
    const flow = createLearnFlow(deps as never);
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementationOnce(async () => lessonFixture("failed"));
    await flow.enter(7);
    expect(flow.state.lesson?.text.status).toBe("failed");
    await flow.retryText();
    expect(flow.state.lesson?.text.status).toBe("pending");
    expect(flow.state.lesson?.text.job_id).toBe(501);
  });

  it("startMedia：POST media 后该卡 queued（progress 轮询起步）", async () => {
    const createLearnFlow = await load();
    const { deps } = makeDeps();
    const flow = createLearnFlow(deps as never);
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementationOnce(async () => lessonFixture("ready"));
    await flow.enter(7);
    await flow.startMedia("animation");
    expect(flow.state.lesson?.animation.status).toBe("queued");
    expect(flow.state.lesson?.animation.error_code).toBeUndefined();
  });
});

describe("QA 流（规则 4：SSEChat 组装，T-044 帧口径）", () => {
  it("ask：user 气泡入列 + GET 疑答 SSE；token 累积 → done 收尾 ai 气泡", async () => {
    const createLearnFlow = await load();
    const { deps, sseCalls } = makeDeps();
    const flow = createLearnFlow(deps as never);
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementationOnce(async () => lessonFixture("ready"));
    await flow.enter(7);
    flow.ask("什么是 SELECT");
    expect(sseCalls.length).toBe(1);
    expect(sseCalls[0].path).toBe("/api/v1/points/7/qa");
    expect(sseCalls[0].opts.method).toBe("GET");
    expect((sseCalls[0].opts.params as Record<string, string>).q).toBe("什么是 SELECT");
    const onEvent = sseCalls[0].opts.onEvent as (e: unknown) => void;
    onEvent({ type: "token", text: "SELECT 是" });
    onEvent({ type: "token", text: "查询语句" });
    onEvent({ type: "done", data: { conversation_id: 88 } });
    expect(flow.state.qaMessages).toEqual([
      { role: "user", text: "什么是 SELECT" },
      { role: "ai", text: "SELECT 是查询语句", streaming: false },
    ]);
    expect(flow.state.qaBusy).toBe(false);
    expect(flow.state.qaError).toBeNull();
  });

  it("越界 error：不落 ai 气泡；suggestions 透出；历史保留；重试复用同问不重复入列", async () => {
    const createLearnFlow = await load();
    const { deps, sseCalls } = makeDeps();
    const flow = createLearnFlow(deps as never);
    const get = deps.get as ReturnType<typeof vi.fn>;
    get.mockImplementationOnce(async () => lessonFixture("ready"));
    await flow.enter(7);
    flow.ask("法国大革命的影响");
    const onEvent = sseCalls[0].opts.onEvent as (e: unknown) => void;
    onEvent({
      type: "error",
      code: "OUT_OF_KB_SCOPE",
      message: "超出当前知识库范围，可建议切换/新建知识库",
      data: { suggestions: [{ kb_id: 2, name: "邻域库" }] },
    });
    expect(flow.state.qaBusy).toBe(false);
    expect(flow.state.qaMessages.length).toBe(1); // 仅 user 问句，无 assistant 越界内容
    expect(flow.state.qaError?.code).toBe("OUT_OF_KB_SCOPE");
    expect(flow.state.qaError?.suggestions).toEqual([{ kb_id: 2, name: "邻域库" }]);
    flow.retryQA();
    expect(sseCalls.length).toBe(2); // 复开同问（Last-Event-ID 续传位）
    expect((sseCalls[1].opts.params as Record<string, string>).q).toBe("法国大革命的影响");
    expect(sseCalls[1].opts.lastEventId).toBe("ev-3");
    expect(flow.state.qaMessages.length).toBe(1); // 不重复 push user 气泡
  });
});
