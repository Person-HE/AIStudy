// 计划页看板状态机单测（T-028 验收 1~4 的逻辑层）：注入 fake deps/计时器，不出网。
import { beforeAll, describe, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

function clone(x) { return JSON.parse(JSON.stringify(x)); }

async function load() {
  const { createPlanBoard } = await import("./plans");
  return createPlanBoard;
}

interface Timers {
  deps: Record<string, unknown>;
  fns: Map<number, () => void>;
  stops: number[];
}

function makeBoardDeps(impl: {
  get?: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  post?: (path: string, body?: unknown) => Promise<unknown>;
  patch?: (path: string, body?: unknown) => Promise<unknown>;
}) {
  const fns = new Map<number, () => void>();
  const stops: number[] = [];
  const get = vi.fn(impl.get ?? (async () => ({})));
  const post = vi.fn(impl.post ?? (async () => ({})));
  const patch = vi.fn(impl.patch ?? (async () => ({})));
  const toast = vi.fn();
  let nextId = 1;
  const every = vi.fn((fn: () => void) => {
    const id = nextId++;
    fns.set(id, fn);
    return id;
  });
  const stop = vi.fn((id: number) => stops.push(id));
  return {
    deps: { get, post, patch, every, stop, toast } as never,
    get,
    post,
    patch,
    toast,
    fns,
    stops,
  };
}

const GOALS_RESP = {
  items: [
    { goal_id: 1, description: "学会 SQLite", status: "active", kb_id: 1, decompose: { status: "pending" } },
    { goal_id: 2, description: "学 Rust", status: "active", kb_id: 2, decompose: { status: "ready" } },
  ],
};
const TODAY_RESP = {
  date: "2026-10-19",
  items: [
    {
      checklist_item_id: 10,
      done: false,
      points: [{ lp_id: 5, title: "SELECT 基础", est_minutes: 5, status: "未学", kb_id: 2 }],
    },
  ],
  goals: [{ goal_id: 2, decompose: { status: "ready" } }],
};
const PLANS_RESP = { items: [{ plan_id: 3, path_id: 4, week_start: "2026-10-19", checklist_count: 7 }] };

describe("load + 轮询（验收 1：pending 轮询到 ready 后状态即出卡片）", () => {
  it("三拉齐置；仅 pending/running 目标挂轮询", async () => {
    const createPlanBoard = await load();
    const d = makeBoardDeps({
      get: async (path) =>
        path === "/api/v1/goals" ? clone(GOALS_RESP) : path === "/api/v1/today" ? clone(TODAY_RESP) : PLANS_RESP,
    });
    const board = createPlanBoard(d.deps);
    await board.load();
    expect(board.state.goals).toHaveLength(2);
    expect(board.state.today?.items).toHaveLength(1);
    expect(board.state.plans).toHaveLength(1);
    expect(d.fns.size).toBe(1); // 只有 goal 1 pending
    expect(board.state.goals[1].decompose.status).toBe("ready");
  });

  it("tick 到 ready → 停轮询、卡片态出（不整页刷新，状态响应式更新）", async () => {
    const createPlanBoard = await load();
    let polls = 0;
    const d = makeBoardDeps({
      get: async (path) => {
        if (path === "/api/v1/goals") return clone(GOALS_RESP);
        if (path === "/api/v1/today") return clone(TODAY_RESP);
        if (path === "/api/v1/plans") return clone(PLANS_RESP);
        polls += 1;
        return { goal_id: 1, decompose: polls >= 2 ? { status: "ready" } : { status: "running" } };
      },
    });
    const board = createPlanBoard(d.deps);
    await board.load();
    const tick = [...d.fns.values()][0];
    await tick(); // running
    expect(board.state.goals[0].decompose.status).toBe("running");
    expect(d.fns.size).toBe(1); // 仍在轮
    await tick(); // ready
    expect(board.state.goals[0].decompose.status).toBe("ready");
    expect(d.stops).toHaveLength(1); // 停轮询
  });

  it("≤60s 超时：21 次 tick 仍 pending → 前端转 failed 展示并停轮", async () => {
    const createPlanBoard = await load();
    const d = makeBoardDeps({
      get: async (path) => {
        if (path === "/api/v1/goals") return clone(GOALS_RESP);
        if (path === "/api/v1/today") return clone(TODAY_RESP);
        if (path === "/api/v1/plans") return clone(PLANS_RESP);
        return { goal_id: 1, decompose: { status: "pending" } };
      },
    });
    const board = createPlanBoard(d.deps);
    await board.load();
    const tick = [...d.fns.values()][0];
    for (let i = 0; i < 20; i++) await tick(); // 60s 内
    expect(board.state.goals[0].decompose.status).toBe("pending");
    await tick(); // 第 21 次（63s）→ 超时
    expect(board.state.goals[0].decompose.status).toBe("failed");
    expect(d.stops).toHaveLength(1);
    expect(board.state.goals).toHaveLength(2); // 不产生第二个 goal
  });
});

describe("create/refine（验收 2/4）", () => {
  it("空白 description → 表单级拦截不发请求；超长同", async () => {
    const createPlanBoard = await load();
    const d = makeBoardDeps({ post: async () => ({ goal_id: 9, job_id: 1, kb_id: 1 }) });
    const board = createPlanBoard(d.deps);
    expect(await board.create({ description: "  ", source_text: "", diagnostic_id: null })).toBeNull();
    expect(await board.create({ description: "x".repeat(501), source_text: "", diagnostic_id: null })).toBeNull();
    expect(d.post).not.toHaveBeenCalled();
    expect(board.state.formError).toBe("目标描述需 1~500 字");
  });

  it("提交体=契约三字段；201 后入列表并挂轮询（验收 4）", async () => {
    const createPlanBoard = await load();
    const d = makeBoardDeps({ post: async () => ({ goal_id: 9, job_id: 8, kb_id: 7 }) });
    const board = createPlanBoard(d.deps);
    const id = await board.create({ description: "学会游泳", source_text: "自由泳", diagnostic_id: 3 });
    expect(id).toBe(9);
    expect(d.post).toHaveBeenCalledWith("/api/v1/goals", {
      description: "学会游泳",
      source_text: "自由泳",
      diagnostic_id: 3,
    });
    expect(board.state.goals.find((g) => g.goal_id === 9)?.decompose.status).toBe("pending");
    expect(d.fns.size).toBe(1);
  });

  it("GOAL_LIMIT 4xx → 码表文案表单级展示，不入库", async () => {
    const createPlanBoard = await load();
    const { ApiError } = await import("./errors");
    const d = makeBoardDeps({
      post: async () => {
        throw new ApiError({ code: "GOAL_LIMIT", message: "目标数量已达上限，先完成或归档一些目标" });
      },
    });
    const board = createPlanBoard(d.deps);
    expect(await board.create({ description: "再来一个", source_text: "", diagnostic_id: null })).toBeNull();
    expect(board.state.formError).toBe("目标数量已达上限，先完成或归档一些目标");
    expect(board.state.goals).toHaveLength(0);
  });

  it("failed→refine：202 后同 goal 转 pending 重轮，goal 数不变（验收 2）", async () => {
    const createPlanBoard = await load();
    const d = makeBoardDeps({
      get: async (path) =>
        path === "/api/v1/goals" ? clone(GOALS_RESP) : path === "/api/v1/today" ? clone(TODAY_RESP) : PLANS_RESP,
      post: async () => ({ job_id: 11 }),
    });
    const board = createPlanBoard(d.deps);
    await board.load();
    // 先手工把 goal 1 置 failed 并停旧轮询（模拟超时/后端 failed 后的静止态）
    board.state.goals[0].decompose = { status: "failed" };
    board.stop(1);
    d.fns.clear();
    expect(await board.refine(1)).toBe(true);
    expect(d.post).toHaveBeenCalledWith("/api/v1/goals/1/refine", { target_depth: "learning_point" });
    expect(board.state.goals[0].decompose.status).toBe("pending");
    expect(board.state.goals).toHaveLength(2); // 不产生第二个 goal
    expect(d.fns.size).toBe(1); // 重新挂轮询
  });
});

describe("toggle 勾选（验收 3：成功同步本地态、失败回滚并 toast）", () => {
  const makeItem = () => ({
    checklist_item_id: 10,
    done: false,
    points: [{ lp_id: 5, title: "SELECT 基础", est_minutes: 5, status: "未学", kb_id: 2 }],
  });

  it("PATCH 成功 → 本地 done=true", async () => {
    const createPlanBoard = await load();
    const d = makeBoardDeps({ patch: async () => ({ checklist_item_id: 10, done: true }) });
    const board = createPlanBoard(d.deps);
    const item = makeItem();
    await board.toggle(item, true);
    expect(d.patch).toHaveBeenCalledWith("/api/v1/checklist-items/10", { done: true });
    expect(item.done).toBe(true);
    expect(d.toast).not.toHaveBeenCalled();
  });

  it("PATCH 失败 → 回滚 done=false + toast（码表文案）", async () => {
    const createPlanBoard = await load();
    const { ApiError } = await import("./errors");
    const d = makeBoardDeps({
      patch: async () => {
        throw new ApiError({ code: "RESOURCE_NOT_FOUND", message: "资源不存在或已删除" });
      },
    });
    const board = createPlanBoard(d.deps);
    const item = makeItem();
    await board.toggle(item, true);
    expect(item.done).toBe(false);
    expect(d.toast).toHaveBeenCalledWith("资源不存在或已删除", "RESOURCE_NOT_FOUND");
  });
});

describe("currentIsoWeek", () => {
  it("格式 YYYY-Www 且与 GET /plans?week 口径一致", async () => {
    const { currentIsoWeek } = await import("./plans");
    expect(currentIsoWeek(new Date(Date.UTC(2026, 9, 19)))).toBe("2026-W43");
    expect(currentIsoWeek(new Date(Date.UTC(2026, 0, 1)))).toBe("2026-W01");
  });
});
