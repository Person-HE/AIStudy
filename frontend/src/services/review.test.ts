// 复习页服务单测（T-075 v2 检验式）：DUE_TABS/dueLabel/isOverdue、load 默认 due=today 参数链路、
// 失败保列（离线可看）、upcoming/todayCount 失败不炸、无提交端点契约面（结转由后端钩子）、
// 0 计数守卫。
// api.ts 模块期读 window.location.origin（T-027 起）→ 先桩全局，测试内 import（records.test.ts 同口径）。
import { beforeAll, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

type ReviewMod = typeof import("./review");
type ReviewItem = import("./review").ReviewItem;
type ReviewDeps = import("./review").ReviewDeps;

let mod: ReviewMod;

const ITEM: ReviewItem = {
  review_task_id: 1,
  lp: { lp_id: 11, title: "位运算", kb_id: 3 },
  due_at: "2026-10-20T09:00:00Z",
  baseline_interval: "5m",
  ai_adjust: 1.0,
};

function deps(get: ReviewDeps["get"]): ReviewDeps {
  return { get };
}

beforeAll(async () => {
  mod = await import("./review");
});

it("DUE_TABS 三枚无 status/done 语义（B17）", () => {
  expect(mod.DUE_TABS.map((t) => t.key)).toEqual(["today", "overdue", "all"]);
  expect(mod.DUE_TABS.map((t) => t.label)).toEqual(["今日", "逾期", "全部"]);
});

it("dueLabel=MM/DD HH:mm；isOverdue 过去=True 未来=False", () => {
  expect(mod.dueLabel("2026-10-20T09:05:00Z")).toMatch(/^\d{2}\/\d{2} \d{2}:\d{2}$/);
  expect(mod.isOverdue("2020-01-01T00:00:00Z")).toBe(true);
  expect(mod.isOverdue("2099-01-01T00:00:00Z")).toBe(false);
});

it("load 默认 today 且参数为 due 字面量（契约 §8 query）", async () => {
  const get = vi.fn(async () => ({ items: [ITEM] }));
  const board = mod.createReviewBoard(deps(get));
  await board.load();
  expect(get).toHaveBeenCalledWith("/api/v1/reviews", { due: "today" });
  expect(board.state.items).toEqual([ITEM]);
  expect(board.state.errorCode).toBe("");
});

it("load 传入 overdue 切换 state.due 并透传（空列表零假数据）", async () => {
  const get = vi.fn(async (_p: string, q?: { due: string }) => ({
    items: q?.due === "overdue" ? [] : [ITEM],
  }));
  const board = mod.createReviewBoard(deps(get));
  await board.load("overdue");
  expect(board.state.due).toBe("overdue");
  expect(board.state.items).toEqual([]);
});

it("加载失败保列不清（AC-014 离线可看）：先成功后失败 items 保留 + errorCode", async () => {
  const get = vi
    .fn()
    .mockResolvedValueOnce({ items: [ITEM] })
    .mockRejectedValueOnce(Object.assign(new Error("boom"), { code: "NETWORK_OFFLINE" }));
  const board = mod.createReviewBoard(deps(get));
  await board.load();
  expect(board.state.items).toEqual([ITEM]);
  await board.load();
  expect(board.state.errorCode).toBe("NETWORK_OFFLINE");
  expect(board.state.items).toEqual([ITEM]); // 上次成功数据保留
});

it("loadUpcoming 成功写入 / 失败保持空数组", async () => {
  const board = mod.createReviewBoard(
    deps(
      vi.fn(async (path: string) =>
        path.endsWith("/upcoming")
          ? { items: [{ lp_id: 11, title: "位运算", due_at: "2026-10-21T09:00:00Z" }] }
          : { items: [] },
      ),
    ),
  );
  await board.loadUpcoming();
  expect(board.state.upcoming.length).toBe(1);

  const broken = mod.createReviewBoard(
    deps(
      vi.fn(async () => {
        throw Object.assign(new Error("boom"), { code: "NETWORK_OFFLINE" });
      }),
    ),
  );
  await broken.loadUpcoming();
  expect(broken.state.upcoming).toEqual([]);
});

it("loadTodayCount 计数 / 失败保持 0", async () => {
  const board = mod.createReviewBoard(deps(vi.fn(async () => ({ items: [ITEM] }))));
  await board.loadTodayCount();
  expect(board.state.todayCount).toBe(1);
  const broken = mod.createReviewBoard(
    deps(
      vi.fn(async () => {
        throw new Error("boom");
      }),
    ),
  );
  await broken.loadTodayCount();
  expect(broken.state.todayCount).toBe(0);
});

it("检验式改造：board 不再有 complete 提交面（结转由后端钩子承担）", async () => {
  const board = mod.createReviewBoard(deps(vi.fn(async () => ({ items: [ITEM] }))));
  await board.load();
  expect((board as unknown as Record<string, unknown>).complete).toBeUndefined();
  expect(board.state.items).toEqual([ITEM]); // 列表只读展示
});

it("deps 仅 get（无 post）：契约面不再有复习提交端点", async () => {
  const board = mod.createReviewBoard(deps(vi.fn(async () => ({ items: [] }))));
  await board.load();
  expect(board.state.errorCode).toBe("");
});
