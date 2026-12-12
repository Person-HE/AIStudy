// 智能体影子提案服务单测（S2）：load 参数映射、成功回写、错误码清块、标签映射。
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

type AgentMod = {
  proposalLabel: (keyName: string) => string;
  createAgentPanel: (inject?: unknown) => {
    state: { loading: boolean; errorCode: string; proposals: unknown };
    load: (limit?: number) => Promise<void>;
  };
};

async function load(): Promise<AgentMod> {
  return (await import("./agent")) as AgentMod;
}

const BODY = {
  items: [
    {
      id: 2,
      autonomy_level: "auto",
      key_name: "policy:HINT_COOLDOWN_MS",
      old_value: null,
      new_value: "600000",
      reason: "影子提案：会话态易分心…",
      trigger_state: "distracted",
      executed: false,
      created_at: "2026-12-03T02:10:00Z",
    },
    {
      id: 1,
      autonomy_level: "auto",
      key_name: "action:suggest_break",
      old_value: null,
      new_value: null,
      reason: "影子提案：会话态疲劳…",
      trigger_state: "fatigued",
      executed: false,
      created_at: "2026-12-03T02:00:00Z",
    },
  ],
  total: 2,
};

it("proposalLabel：动作类/B 轨登记/工具执行键全译，未知键回原值", async () => {
  const { proposalLabel } = await load();
  expect(proposalLabel("action:suggest_companion")).toBe("陪伴话术");
  expect(proposalLabel("action:suggest_break")).toBe("休息建议");
  expect(proposalLabel("policy:HINT_COOLDOWN_MS")).toBe("提示冷却（B 轨登记）");
  expect(proposalLabel("tool:seed_recheck_pool")).toBe("复检池化");
  expect(proposalLabel("policy:UNKNOWN_KEY")).toBe("policy:UNKNOWN_KEY");
});

it("load：GET /agent/proposals?limit=10 并回写 state", async () => {
  const { createAgentPanel } = await load();
  const calls: { path: string; params?: Record<string, string | number> }[] = [];
  const panel = createAgentPanel({
    get: async (path: string, params?: Record<string, string | number>) => {
      calls.push({ path, params });
      return BODY;
    },
  });
  await panel.load();
  expect(panel.state.loading).toBe(false);
  expect(panel.state.errorCode).toBe("");
  expect(panel.state.proposals).toEqual(BODY);
  expect(calls).toEqual([{ path: "/api/v1/agent/proposals", params: { limit: 10 } }]);
});

it("confirm：POST 确认体显式 confirm_ok=true，成功后定向重拉列表", async () => {
  const { createAgentPanel } = await load();
  const calls: { path: string; body?: unknown }[] = [];
  let loadCount = 0;
  const panel = createAgentPanel({
    get: async () => {
      loadCount += 1;
      return loadCount === 1 ? BODY : { ...BODY, total: 1, items: BODY.items.slice(1) };
    },
    post: async (path: string, body?: unknown) => {
      calls.push({ path, body });
      return { id: 1, executed: true, idempotent: false };
    },
  });
  const out = await panel.confirm(1);
  expect(out).toEqual({ id: 1, executed: true, idempotent: false });
  expect(calls).toEqual([
    { path: "/api/v1/agent/proposals/1/confirm", body: { confirm_ok: true } },
  ]);
  expect(loadCount).toBe(1); // 确认后定向重拉一次（executed 徽标更新）
  expect(panel.state.errorCode).toBe("");
});

it("confirm 失败：置错误码返回 null（不重拉）", async () => {
  const { createAgentPanel } = await load();
  let loadCount = 0;
  const panel = createAgentPanel({
    get: async () => {
      loadCount += 1;
      return BODY;
    },
    post: async () => {
      const err = new Error("x") as { code?: string };
      err.code = "CONFIRM_REQUIRED";
      throw err;
    },
  });
  const out = await panel.confirm(9);
  expect(out).toBeNull();
  expect(panel.state.errorCode).toBe("CONFIRM_REQUIRED");
  expect(loadCount).toBe(0); // 失败不重拉
});

it("load 失败：置错误码并清块（零假数据）", async () => {
  const { createAgentPanel } = await load();
  const panel = createAgentPanel({
    get: async () => {
      const err = new Error("boom") as { code?: string };
      err.code = "RESOURCE_NOT_FOUND";
      throw err;
    },
  });
  await panel.load();
  expect(panel.state.errorCode).toBe("RESOURCE_NOT_FOUND");
  expect(panel.state.proposals).toBeNull();
});

it("load 网络层失败（无 code）：回落 NETWORK_OFFLINE", async () => {
  const { createAgentPanel } = await load();
  const panel = createAgentPanel({
    get: async () => {
      throw new Error("offline");
    },
  });
  await panel.load();
  expect(panel.state.errorCode).toBe("NETWORK_OFFLINE");
});
