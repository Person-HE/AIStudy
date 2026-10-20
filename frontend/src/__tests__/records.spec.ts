/**
 * T-064 记录域前端异常分支（AC-015/011 前端面 + 错误码逐码镜像断言）：
 * #31 RECORD_PERIOD_INVALID 与 #1 VALIDATION_ERROR 镜像逐码非空（每码 ≥1）；
 * AC-015-2 空数据 200 全 0 → 状态面映射不进错误态（零假数据，EmptyState 承担）；
 * AC-011-2 成就墙无对外比较元素（无进度数字/PvP 文案——组件文本断言聚合）；
 * 服务查询抛 #31（如传入非法 tab 参数被拦）→ 不崩页，state.record 保持 null。
 * 渲染主链已在 records.render.test.ts / achieve.render.test.ts 定点覆盖；此处聚合。
 */
import { beforeAll, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

it("T-064 错误码逐码断言：#31/#1 镜像存在且文案非空（每码 ≥1）", async () => {
  const { ERROR_CODES } = await import("../services/errors");
  const codes = ["RECORD_PERIOD_INVALID", "VALIDATION_ERROR"] as const;
  const missing: string[] = [];
  for (const code of codes) {
    expect(code in ERROR_CODES, code).toBe(true);
    if (!(code in ERROR_CODES) || ERROR_CODES[code].length === 0) missing.push(code);
  }
  expect(missing).toEqual([]); // AC 三看之一：码表面
});

it("AC-015-2 空数据：GET 全 0 体 → state 正常映射（不进 error、零假数据）", async () => {
  const { createRecordsBoard } = await import("../services/records");
  const calls: { path: string; params?: Record<string, string | number> }[] = [];
  const board = createRecordsBoard({
    get: async (path: string, params?: Record<string, string | number>) => {
      calls.push({ path, params });
      return {
        period_type: "day",
        period_value: "2026-10-19",
        points_mastered: 0,
        checks_done: 0,
        check_pass_rate: 0,
        study_minutes: 0,
        status_snapshot: null,
        updated_at: null,
      };
    },
  });
  await board.selectPeriod("day", new Date(2026, 9, 19));
  const record = board.state.record as Record<string, unknown>;
  expect(record.period_value).toBe("2026-10-19");
  expect(record.points_mastered).toBe(0);
  expect(record.status_snapshot).toBeNull(); // 空快照（页面 EmptyState 依据）
});

it("#31 服务面拦截：get 抛 RECORD_PERIOD_INVALID → 不崩、record 保持 null 且错误码上墙", async () => {
  const { ApiError } = await import("../services/errors");
  const { createRecordsBoard } = await import("../services/records");
  const board = createRecordsBoard({
    get: vi.fn(async () => {
      throw new ApiError({ code: "RECORD_PERIOD_INVALID", message: "查询参数不正确" });
    }),
  });
  await board.selectPeriod("day", new Date(2026, 9, 19));
  expect(board.state.record).toBeNull(); // 不伪造数据
  expect(board.state.errorCode).toBe("RECORD_PERIOD_INVALID");
});

it("AC-011-2 成就墙无对外比较元素：徽章墙渲染无进度数字/排名类文案（聚合断言）", async () => {
  const { renderToString } = await import("vue/server-renderer");
  const { createSSRApp, defineComponent, h } = await import("vue");
  const BadgeWall = (await import("../components/achievement/BadgeWall.vue")).default;
  const html = (
    await renderToString(createSSRApp(defineComponent({ render: () => h(BadgeWall, { badges: [] }) })))
  ).replace(/<!--[^>]*-->/g, "");
  expect(html).not.toMatch(/\d\/\d+/); // 无达成进度数字
  expect(html).not.toMatch(/排名|超越|第一名|冠军|leaderboard/i); // 无 PvP 文案
  expect(html).toContain("未解锁");
});
