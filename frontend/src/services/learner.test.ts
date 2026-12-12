// 学习者档案服务单测（S1）：三端点并行拉取参数、state 映射、错误码路径（零假数据清块）。
// api.ts 模块期读 window.location.origin → 先桩全局再动态 import（records.test.ts 同口径）。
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

type LearnerMod = {
  SESSION_STATE_LABELS: Record<string, string>;
  VECTOR_LABELS: { key: string; label: string }[];
  METRIC_LABELS: { key: string; label: string }[];
  createLearnerPanel: (inject?: unknown) => {
    state: {
      loading: boolean;
      errorCode: string;
      learnerState: unknown;
      timeline: unknown;
      profile: unknown;
    };
    load: () => Promise<void>;
  };
};

async function load(): Promise<LearnerMod> {
  return (await import("./learner")) as LearnerMod;
}

const STATE_BODY = {
  session_state: "flow",
  prev_state: "normal",
  vector: { focus: 0.8, fatigue: 0.1, engagement: 0.9, frustration: 0.0 },
  snapshot_written: false,
  computed_at: "2026-12-03T00:00:00Z",
};

const TIMELINE_BODY = {
  minutes: 60,
  bucket_seconds: 300,
  buckets: [{ bucket_start: "2026-12-02T23:55:00Z", counts: { click: 3 } }],
  event_total: 3,
};

const PROFILE_BODY = {
  tags: ["平稳参与"],
  metrics: { study_minutes_day: 10, events_24h: 12 },
  basis: { sources: ["records/day"] },
  updated_at: "2026-12-03T00:00:00Z",
  refreshed: false,
};

it("标签表：会话态五值全译 + 向量/指标键面", async () => {
  const mod = await load();
  expect(Object.keys(mod.SESSION_STATE_LABELS).sort()).toEqual(
    ["distracted", "flow", "frustrated", "fatigued", "normal"].sort()
  );
  expect(mod.VECTOR_LABELS.map((v) => v.key)).toEqual(["focus", "engagement", "fatigue", "frustration"]);
  expect(mod.METRIC_LABELS.length).toBeGreaterThan(0);
});

it("load：三端点并行（timeline 携 minutes=60）并回写 state", async () => {
  const { createLearnerPanel } = await load();
  const calls: { path: string; params?: Record<string, string | number> }[] = [];
  const panel = createLearnerPanel({
    get: async (path: string, params?: Record<string, string | number>) => {
      calls.push({ path, params });
      if (path.endsWith("/state")) return STATE_BODY;
      if (path.endsWith("/timeline")) return TIMELINE_BODY;
      return PROFILE_BODY;
    },
  });
  await panel.load();
  expect(panel.state.loading).toBe(false);
  expect(panel.state.errorCode).toBe("");
  expect(panel.state.learnerState).toEqual(STATE_BODY);
  expect(panel.state.timeline).toEqual(TIMELINE_BODY);
  expect(panel.state.profile).toEqual(PROFILE_BODY);
  expect(calls.map((c) => c.path)).toEqual([
    "/api/v1/learner/state",
    "/api/v1/learner/timeline",
    "/api/v1/learner/profile",
  ]);
  expect(calls[1].params).toEqual({ minutes: 60 });
});

it("load 失败：置错误码并清三块（零假数据）", async () => {
  const { createLearnerPanel } = await load();
  const panel = createLearnerPanel({
    get: async (path: string) => {
      if (path.endsWith("/profile")) {
        const err = new Error("boom") as { code?: string };
        err.code = "RESOURCE_NOT_FOUND";
        throw err;
      }
      return STATE_BODY;
    },
  });
  await panel.load();
  expect(panel.state.errorCode).toBe("RESOURCE_NOT_FOUND");
  expect(panel.state.learnerState).toBeNull();
  expect(panel.state.timeline).toBeNull();
  expect(panel.state.profile).toBeNull();
  expect(panel.state.loading).toBe(false);
});

it("load 网络层失败（无 code）：回落 NETWORK_OFFLINE", async () => {
  const { createLearnerPanel } = await load();
  const panel = createLearnerPanel({
    get: async () => {
      throw new Error("offline");
    },
  });
  await panel.load();
  expect(panel.state.errorCode).toBe("NETWORK_OFFLINE");
});
