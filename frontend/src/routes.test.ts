// 路由壳单测（T-010 验收：10 路由全部可达 + 404 壳内跳转=应用内 catch-all 回首页壳，
// 服务端 SPAStaticFiles 另兜直访首屏）。
import { expect, it } from "vitest";
import { createMemoryHistory } from "vue-router";

// T-027 起 router.ts 即时导入 Diagnose 页→api/store 链在模块期读 window/navigator/localStorage；
// node 环境先显式桩全局再动态 import（与 T-010 各测试同口径）。
globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
Object.defineProperty(globalThis, "navigator", {
  value: { get onLine() { return true; } },
  configurable: true,
});
globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
const { NAV_ITEMS, makeRouter, routes } = await import("./router");

const CASES: [string, string][] = [
  ["/", "home"],
  ["/diagnose", "diagnose"],
  ["/plan", "plan"],
  ["/knowledge", "knowledge"],
  ["/knowledge/7", "knowledge-detail"],
  ["/learn/3", "learn"],
  ["/check/5", "check"],
  ["/records", "records"],
  ["/review", "review"],
  ["/achieve", "achieve"],
];

it("路由表=frontend §2 十条，逐条可解析", () => {
  // §2 十路由按 name 计数；另有一条 404 catch-all（无名 redirect，不计入表）
  expect(routes.filter((r) => "name" in r && r.name).length).toBe(10);
  const router = makeRouter(createMemoryHistory());
  for (const [path, name] of CASES) {
    const resolved = router.resolve(path);
    expect(resolved.matched[0]?.name).toBe(name);
  }
});

it("404 壳内跳转：未注册路径导航落回首页壳（redirect 由 push 跟随，resolve 不跟随）", async () => {
  const router = makeRouter(createMemoryHistory());
  await router.push("/no-such-page");
  expect(router.currentRoute.value.path).toBe("/");
  expect(router.currentRoute.value.matched[0]?.name).toBe("home");
});

it("导航=8 主入口（首页走品牌位、库详情走列表、监测/通知不占路由）", () => {
  expect(NAV_ITEMS.length).toBe(8);
  expect(NAV_ITEMS.map((n) => n.name)).toEqual([
    "diagnose",
    "plan",
    "knowledge",
    "learn",
    "check",
    "records",
    "review",
    "achieve",
  ]);
});

it("可选参数骨架可预览：/learn、/check 不带 lpId 也可达（域任务实现空态）", () => {
  const router = makeRouter(createMemoryHistory());
  expect(router.resolve("/learn").matched[0]?.name).toBe("learn");
  expect(router.resolve("/check").matched[0]?.name).toBe("check");
});
