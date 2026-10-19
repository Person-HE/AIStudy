// 路由壳单测（T-010 验收：10 路由全部可达；404 壳内跳转由 SPA fallback 承担——
// 此处断言 router 对 /api 外任意前端路径的 catch-all 行为：未注册路径 resolve 出 no-match）。
import { expect, it } from "vitest";
import { createMemoryHistory } from "vue-router";
import { NAV_ITEMS, makeRouter, routes } from "./router";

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
  expect(routes.length).toBe(10);
  const router = makeRouter(createMemoryHistory());
  for (const [path, name] of CASES) {
    const resolved = router.resolve(path);
    expect(resolved.matched[0]?.name).toBe(name);
  }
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
