// 路由表（T-010 规则 1；frontend-design §2 十条路由逐条对位，含 /diagnose）：
// 先统一渲染占位组件「建设中」，真实页面由各域任务填充。
// 导航 = 8 主入口（诊断/计划/知识库/学习/检验/记录/复习/成就）；
// 首页经品牌位进入、库详情经列表进入，监测为全局 overlay、通知为铃铛位，均不占导航条目。
// 裁定登记：/learn /check 参数设可选（:lpId?）——仅为骨架可预览；各域任务实现空态。
import { createRouter, createWebHistory, type RouteRecordRaw, type RouterHistory } from "vue-router";
import PlaceholderPage from "./pages/PlaceholderPage.vue";
import Home from "./pages/Home.vue"; // T-111：督学驾驶舱接入（frontend-design §3.1，AC-002-1/2）
import Diagnose from "./pages/Diagnose.vue"; // T-027：诊断页接入（§2 路由表 /diagnose）
import Plan from "./pages/Plan.vue"; // T-028：计划页接入（§2 路由表 /plan）
import KbList from "./pages/KbList.vue"; // T-035：知识库列表页接入（§2 路由表 /knowledge）
import KbDetail from "./pages/KbDetail.vue"; // T-035：库详情页接入（§2 路由表 /knowledge/:kbId）
import Learn from "./pages/Learn.vue"; // T-046：学习页接入（§2 路由表 /learn/:lpId，B18 非 /lesson）
import Check from "./pages/Check.vue"; // T-056：检验页接入（§2 路由表 /check/:lpId，business-flows §6.1）
import Records from "./pages/Records.vue"; // T-063：记录页接入（§2 路由表 /records）
import Review from "./pages/Review.vue"; // T-075：复习页接入（§2 路由表 /review）
import Achieve from "./pages/Achieve.vue"; // T-063：成就页接入（B18 /achieve 非 /achievements）

export const routes: RouteRecordRaw[] = [
  { path: "/", name: "home", component: Home, meta: { title: "首页", nav: false } },
  { path: "/diagnose", name: "diagnose", component: Diagnose, meta: { title: "诊断", nav: true } },
  { path: "/plan", name: "plan", component: Plan, meta: { title: "计划", nav: true } },
  { path: "/knowledge", name: "knowledge", component: KbList, meta: { title: "知识库", nav: true } },
  {
    path: "/knowledge/:kbId",
    name: "knowledge-detail",
    component: KbDetail,
    meta: { title: "库详情", nav: false },
  },
  { path: "/learn/:lpId?", name: "learn", component: Learn, meta: { title: "学习", nav: true } },
  { path: "/check/:lpId?", name: "check", component: Check, meta: { title: "检验", nav: true } },
  { path: "/records", name: "records", component: Records, meta: { title: "记录", nav: true } },
  { path: "/review", name: "review", component: Review, meta: { title: "复习", nav: true } },
  { path: "/achieve", name: "achieve", component: Achieve, meta: { title: "成就", nav: true } },
  // 404 壳内跳转（T-010 验收 1）：未匹配路径回壳内首页；不计入 §2 十路由表（无名、无 meta.title）。
  { path: "/:pathMatch(.*)*", redirect: "/" },
];

// 8 主入口（供侧栏导航渲染）；通知铃铛为独立组件位（T-095 接入）。
export const NAV_ITEMS = routes
  .filter((r) => (r.meta?.nav as boolean) === true)
  .map((r) => ({ name: r.name as string, title: r.meta?.title as string }));

export function makeRouter(history?: RouterHistory) {
  return createRouter({ history: history ?? createWebHistory(), routes });
}
