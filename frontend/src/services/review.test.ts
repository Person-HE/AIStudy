// 复习页服务单测（T-075）：DUE_TABS/dueLabel/isOverdue、load 默认 due=today 参数链路、
// 失败保列（离线可看）、upcoming/todayCount 失败不炸、complete 全链（提交体 self_report +
// 页级反馈 + 移项 + 重载）、提交失败重抛不移项、0 计数守卫。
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

function deps(
  get: ReviewDeps["get"],
  post: ReviewDeps["post"] = vi.fn(async () => ({
    review_task_id: 1,
    result: "kept",
    mastery: 0.8,
    lp_status: "已掌握",
    next: { review_task_id: 2, due_at: "2026-10-27T09:00:00Z" },
  })),
): ReviewDeps {
  return { get, post };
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

it("complete：POST 体 self_report 原文 + 页级 done 反馈 + 移项 + 计数回退 + 重载", async () => {
  const post = vi.fn(async () => ({
    review_task_id: 1,
    result: "kept" as const,
    mastery: 0.8,
    lp_status: "已掌握",
    next: { review_task_id: 2, due_at: "2026-10-27T09:00:00Z" },
  }));
  const get = vi.fn(async () => ({ items: [] }));
  const board = mod.createReviewBoard(deps(get, post));
  board.state.items = [ITEM];
  board.state.todayCount = 1;
  await board.complete(ITEM, "记得很牢");
  expect(post).toHaveBeenCalledWith("/api/v1/reviews/1/complete", { self_report: "记得很牢" });
  expect(board.state.done?.result).toBe("kept");
  expect(board.state.done?.lp_id).toBe(11);
  expect(board.state.done?.next.due_at).toBe("2026-10-27T09:00:00Z");
  expect(board.state.items).toEqual([]); // 重载后 done 项移出列表（反馈由页级横幅承担）
  expect(board.state.todayCount).toBe(0);
});

it("complete：decayed 反馈链（AC-014-2 提前 + 新 due_at）", async () => {
  const post = vi.fn(async () => ({
    review_task_id: 1,
    result: "decayed" as const,
    mastery: 0.35,
    lp_status: "需复习",
    next: { review_task_id: 2, due_at: "2026-10-21T09:00:00Z" },
  }));
  const board = mod.createReviewBoard(deps(vi.fn(async () => ({ items: [] })), post));
  await board.complete(ITEM, "只记得一半");
  expect(board.state.done?.result).toBe("decayed");
  expect(board.state.done?.next.due_at).toBe("2026-10-21T09:00:00Z");
});

it("complete：提交失败重抛不吞错且任务保留（不移项）", async () => {
  const post = vi.fn(async () => {
    throw Object.assign(new Error("x"), { code: "REVIEW_TASK_ALREADY_DONE" });
  });
  const board = mod.createReviewBoard(deps(vi.fn(async () => ({ items: [ITEM] })), post));
  board.state.items = [ITEM];
  await expect(board.complete(ITEM, "x")).rejects.toMatchObject({
    code: "REVIEW_TASK_ALREADY_DONE",
  });
  expect(board.state.items).toEqual([ITEM]);
  expect(board.state.submittingId).toBeNull(); // 忙碌位复位
});
