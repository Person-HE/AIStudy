// 记录/成就服务单测（T-063）：周期值口径（日/周/月/年与 ISO 周边界）、selectPeriod 查询参数、
// range 钩参数（数据接线 T-065）、成就 load 快照映射 + 新徽章/升级 toast 差集监听。
// api.ts 模块期读 window.location.origin（T-027 起）→ 先桩全局，测试内 import（kbs.test.ts 同口径）。
import { beforeAll, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

vi.mock("./toast", () => ({ pushToast: vi.fn() }));

type RecordsMod = {
  periodValue: (period: string, d: Date) => string;
  PERIOD_TABS: { key: string; label: string }[];
  createRecordsBoard: (inject?: unknown, base?: Date) => {
    state: { period: string; record: unknown; loading: boolean; errorCode: string; trend: unknown[] };
    selectPeriod: (period: string, at?: Date) => Promise<void>;
    loadRange: (period: string, from: Date, to: Date) => Promise<unknown>;
    loadTrend: (at?: Date) => Promise<void>;
  };
  createAchievement: (inject?: unknown) => {
    state: {
      level: number;
      exp: number;
      attributes: { focus: number; memory: number; logic: number };
      badges: string[];
      progress: number;
      updated_at: string | null;
      loading: boolean;
    };
    load: (opts?: { silent?: boolean }) => Promise<void>;
    trendPair: (from: Date, to: Date) => Promise<unknown>;
  };
  BADGE_LABELS: Record<string, string>;
};

async function load(): Promise<RecordsMod> {
  return (await import("./records")) as RecordsMod;
}

it("periodValue：日/月/年=本地 ISO 字符串", async () => {
  const { periodValue } = await load();
  const d = new Date(2026, 9, 19); // 2026-10-19（本地）
  expect(periodValue("day", d)).toBe("2026-10-19");
  expect(periodValue("day", new Date(2026, 0, 5))).toBe("2026-01-05"); // 个位数补零
  expect(periodValue("month", d)).toBe("2026-10");
  expect(periodValue("year", d)).toBe("2026");
});

it("periodValue：周=ISO %G-W%V 对齐后端（含跨年边界）", async () => {
  const { periodValue } = await load();
  expect(periodValue("week", new Date(2026, 9, 19))).toBe("2026-W43"); // 周一 → W43
  expect(periodValue("week", new Date(2027, 0, 1))).toBe("2026-W53"); // 周五 → 2026 第53周
  expect(periodValue("week", new Date(2021, 0, 1))).toBe("2020-W53"); // 周五跨年
  expect(periodValue("week", new Date(2016, 0, 3))).toBe("2015-W53"); // 周日跨年
});

it("周期 tab=四枚（日/周/月/年，B18 无学期）", async () => {
  const { PERIOD_TABS } = await load();
  expect(PERIOD_TABS.map((t) => t.key)).toEqual(["day", "week", "month", "year"]);
});

it("selectPeriod：GET /records?period&value（上海口径值前端生成）并回写 state", async () => {
  const { createRecordsBoard } = await load();
  const calls: { path: string; params?: Record<string, string | number> }[] = [];
  const board = createRecordsBoard({
    get: async (path: string, params?: Record<string, string | number>) => {
      calls.push({ path, params });
      return {
        period_type: "day",
        period_value: "2026-10-19",
        points_mastered: 3,
        checks_done: 2,
        check_pass_rate: 0.5,
        study_minutes: 25,
        status_snapshot: null,
        updated_at: null,
      };
    },
  });
  await board.selectPeriod("day", new Date(2026, 9, 19));
  expect(calls[0]?.path).toBe("/api/v1/records");
  expect(calls[0]?.params).toEqual({ period: "day", value: "2026-10-19" });
  expect((board.state.record as { points_mastered: number }).points_mastered).toBe(3);
  expect(board.state.period).toBe("day");
  expect(board.state.loading).toBe(false);
});

it("tab 切换：周=base 2026-10-19 → value=2026-W43", async () => {
  const { createRecordsBoard } = await load();
  const calls: { params?: Record<string, string | number> }[] = [];
  const board = createRecordsBoard({
    get: async (_path: string, params?: Record<string, string | number>) => {
      calls.push({ params });
      return null;
    },
  });
  await board.selectPeriod("week", new Date(2026, 9, 19));
  expect(calls[0]?.params).toEqual({ period: "week", value: "2026-W43" });
});

it("loadRange：GET /records/range?period&from&to（T-065 契约）", async () => {
  const { createRecordsBoard } = await load();
  const calls: { path: string; params?: Record<string, string | number> }[] = [];
  const board = createRecordsBoard({
    get: async (path: string, params?: Record<string, string | number>) => {
      calls.push({ path, params });
      return { items: [], total: null };
    },
  });
  await board.loadRange("day", new Date(2026, 8, 19), new Date(2026, 9, 19));
  expect(calls[0]?.path).toBe("/api/v1/records/range");
  expect(calls[0]?.params).toEqual({ period: "day", from: "2026-09-19", to: "2026-10-19" });
});

it("loadTrend：最近 14 天 day 粒度序列（月跨补零行，缺期=0）", async () => {
  const { createRecordsBoard } = await load();
  const calls: { path: string; params?: Record<string, string | number> }[] = [];
  const board = createRecordsBoard(
    {
      get: async (path: string, params?: Record<string, string | number>) => {
        calls.push({ path, params });
        const from = String(params?.from ?? "");
        const to = String(params?.to ?? "");
        // 从 from..to 逐日生成 items（仅端点带数据，其余 0——后端合同为缺期补 0）
        return {
          items: [{ period_value: from, study_minutes: 12 }, { period_value: to, study_minutes: 25 }],
          total: { points_mastered: 0 },
        };
      },
    },
    new Date(2026, 9, 19),
  );
  await board.loadTrend();
  expect(calls[0]?.params).toEqual({ period: "day", from: "2026-10-06", to: "2026-10-19" });
  expect(board.state.trend).toEqual([{ label: "10/06", value: 12 }, { label: "10/19", value: 25 }]);
});

it("achievement load：字段全映射（level/exp/attributes/badges/progress）", async () => {
  const { createAchievement } = await load();
  const board = createAchievement({
    get: async () => ({
      level: 3,
      exp: 350,
      attributes: { focus: 20, memory: 46, logic: 34 },
      badges: ["first_master", "streak_7"],
      progress: 0.4,
      updated_at: "2026-10-19T10:00:00+08:00",
    }),
  });
  await board.load();
  expect(board.state.level).toBe(3);
  expect(board.state.exp).toBe(350);
  expect(board.state.attributes).toEqual({ focus: 20, memory: 46, logic: 34 });
  expect(board.state.badges).toEqual(["first_master", "streak_7"]);
  expect(board.state.progress).toBe(0.4);
});

it("achievement 缺省字段容错：空体→Lv1/0exp/零属性/无徽章", async () => {
  const { createAchievement } = await load();
  const board = createAchievement({ get: async () => ({}) });
  await board.load();
  expect(board.state.level).toBe(1);
  expect(board.state.exp).toBe(0);
  expect(board.state.attributes).toEqual({ focus: 0, memory: 0, logic: 0 });
  expect(board.state.badges).toEqual([]);
  expect(board.state.progress).toBe(0);
});

it("新徽章/升级 toast=两次 load 差集（gamify 监听面：首次 load 不报，第二次新增才报）", async () => {
  const { createAchievement } = await load();
  const { pushToast } = await import("./toast");
  const mocked = vi.mocked(pushToast);
  mocked.mockClear();
  let payload: Record<string, unknown> = {
    level: 1,
    exp: 0,
    attributes: { focus: 0, memory: 0, logic: 0 },
    badges: [],
    progress: 0,
    updated_at: null,
  };
  const board = createAchievement({ get: async () => payload });
  await board.load();
  expect(mocked).not.toHaveBeenCalled(); // 首次载入不是「新」
  payload = {
    level: 2,
    exp: 130,
    attributes: { focus: 5, memory: 2, logic: 8 },
    badges: [], // 徽章无变化，仅升级
    progress: 0.3,
    updated_at: null,
  };
  await board.load();
  expect(mocked).toHaveBeenCalledTimes(1); // 升级 toast
  expect(mocked.mock.calls[0]?.[0]).toMatchObject({ type: "success" });
  payload = {
    level: 2,
    exp: 140,
    attributes: { focus: 5, memory: 2, logic: 8 },
    badges: ["first_master", "streak_7"], // 新增 2 枚徽章
    progress: 0.3,
    updated_at: null,
  };
  await board.load();
  expect(mocked).toHaveBeenCalledTimes(3); // 每枚新徽章各一报
  expect(mocked.mock.calls[1]?.[0]).toMatchObject({ type: "info" });
  expect(String(mocked.mock.calls[1]?.[0]?.message)).toContain("新徽章解锁");
  expect(String(mocked.mock.calls[2]?.[0]?.message)).toContain("新徽章解锁");
});
