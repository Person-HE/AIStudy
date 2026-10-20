// 失焦检测 watchdog + FocusAgent（T-085；frontend §6、ops §2 D1、interaction-spec §9）。
// - watchdog 核心（T-011 规则 2）：idle 计时（有交互即重置）+ visibilitychange 回调。
// - FocusAgent（本任务）：idle 阈值/hidden → POST /monitoring/focus（AI 决策点⑧响应）；
//   action 分派：none→无 UI；hint→FocusToast（文案=响应 reason，来自后端常量组）；
//   popup|minigame→FocusOverlay（intervention_id 存 overlay 态，B27③ 契约已回改——
//   不自造前端 uuid/首事件建 log）；回执经 §9 events/batch intervention 事件回传服务端。
// - 阈值不写死：idle/strong 读 session store 监测参数（GET /monitoring/status 一次缓存，T-083）。
// - 离线降级（rule 5）：focus 请求失败→本地 hint 文案直接弹（不发事件、不含 intervention_id），
//   回网后 tracker 队列自动补报 focus_loss/idle_tick（T-084 已接线，本层不重复补报）。
// 红线：keydown 仅更新时间戳（不触碰事件内容字段）；分级判定唯一实现在服务端
// （前端只按响应 action 渲染，无第二套阈值判断分支——T-088 扫描口径）。
import { track } from "./tracker";
import { cleanPagePath } from "./tracker";
import type { MonitoringConfig } from "../stores/session";

// 离线本地降级文案（服务端不可达时唯一来源；有网语义文案全由 focus 响应下发）
export const FOCUS_LOCAL_HINT_TEXT = "专注小提示：从这里继续刚刚那一步";

export interface Watchdog {
  /** 注册 idle 阈值回调（秒）；跨过阈值触发一次，交互重置后可再次触发。返回注销函数 */
  onIdle(thresholdSeconds: number, cb: (idleSeconds: number) => void): () => void;
  /** 注册可见性变化回调（切走/回来）。返回注销函数 */
  onVisibility(cb: (hidden: boolean, hiddenSeconds: number) => void): () => void;
  /** 手动记一次交互（重置 idle；供域内自定义活动源扩展） */
  markActivity(): void;
  start(): void;
  stop(): void;
}

// 交互重置监听事件（T-085 rule 1：pointerdown/keydown/scroll——只记时间戳不记内容；
// keydown 红线绑定：handler 仅写 lastActivityAt，不读 key/detail 等内容）；
// visibilitychange 单独挂 document（该事件不冒泡，不作活动源，只驱动可见性回调）
const ACTIVITY_EVENTS: readonly string[] = ["click", "pointerdown", "scroll", "keydown"];
const IDLE_TICK_MS = 1000;

export function createWatchdog(now: () => number = () => Date.now()): Watchdog {
  let lastActivityAt = now();
  let hiddenSince: number | null = null;
  let timer: ReturnType<typeof setInterval> | null = null;
  const idleRules: { thresholdS: number; cb: (idleSeconds: number) => void; fired: boolean }[] = [];
  const visibilityCbs: ((hidden: boolean, hiddenSeconds: number) => void)[] = [];

  function markActivity(): void {
    lastActivityAt = now();
    for (const rule of idleRules) rule.fired = false;
  }

  function onActivity(): void {
    markActivity();
  }

  function onVisibilityChange(): void {
    if (document.hidden) {
      hiddenSince = now();
    } else if (hiddenSince !== null) {
      const seconds = Math.round((now() - hiddenSince) / 1000);
      hiddenSince = null;
      for (const cb of visibilityCbs) cb(false, seconds);
      return;
    }
    for (const cb of visibilityCbs) cb(document.hidden, 0);
  }

  function tick(): void {
    const idleSeconds = Math.round((now() - lastActivityAt) / 1000);
    for (const rule of idleRules) {
      if (!rule.fired && idleSeconds >= rule.thresholdS) {
        rule.fired = true;
        rule.cb(idleSeconds);
      }
    }
  }

  function onIdle(thresholdSeconds: number, cb: (idleSeconds: number) => void): () => void {
    const rule = { thresholdS: thresholdSeconds, cb, fired: false };
    idleRules.push(rule);
    return () => {
      const i = idleRules.indexOf(rule);
      if (i >= 0) idleRules.splice(i, 1);
    };
  }

  function onVisibility(cb: (hidden: boolean, hiddenSeconds: number) => void): () => void {
    visibilityCbs.push(cb);
    return () => {
      const i = visibilityCbs.indexOf(cb);
      if (i >= 0) visibilityCbs.splice(i, 1);
    };
  }

  function start(): void {
    if (timer !== null) return;
    for (const evt of ACTIVITY_EVENTS) window.addEventListener(evt, onActivity, { passive: true });
    document.addEventListener("visibilitychange", onVisibilityChange);
    markActivity();
    timer = setInterval(tick, IDLE_TICK_MS);
  }

  function stop(): void {
    for (const evt of ACTIVITY_EVENTS) window.removeEventListener(evt, onActivity);
    document.removeEventListener("visibilitychange", onVisibilityChange);
    if (timer !== null) {
      clearInterval(timer);
      timer = null;
    }
  }

  return { onIdle, onVisibility, markActivity, start, stop };
}

// --------------------------------------------------------------------------- //
// FocusAgent（T-085 核心接线）
// --------------------------------------------------------------------------- //

/** 契约 §9 POST /monitoring/focus 响应体（本层消费 action/reason/intervention_id/game） */
export interface FocusResp {
  action: "none" | "hint" | "popup" | "minigame";
  reason: string;
  cooldown_remaining_ms: number;
  intervention_id?: number;
  game?: { game_type: "quiz_fruit" | "match"; payload: unknown };
}

export type FocusStoreLike = {
  monitoring: MonitoringConfig | null;
  focusToastText: string | null;
  focusOverlay: {
    kind: "popup" | "minigame";
    text: string;
    interventionId: number;
    game: FocusResp["game"];
  } | null;
  showFocusToast(text: string): void;
  clearFocusToast(): void;
  showFocusOverlay(payload: {
    kind: "popup" | "minigame";
    text: string;
    interventionId: number;
    game: FocusResp["game"];
  }): void;
  clearFocusOverlay(): void;
  ensureMonitoring(): Promise<MonitoringConfig | null>;
};

export interface FocusAgentDeps {
  store: FocusStoreLike;
  watchdog: Watchdog;
  /** focus 请求（可注入替身）；null=离线/失败 → 本地降级 */
  postFocus?: (trigger: "idle" | "switch_tab", durationMs: number, pagePath: string) => Promise<FocusResp | null>;
  /** §9 intervention 回执 track（可注入替身） */
  trackFn?: (eventType: string, meta: Record<string, unknown>) => void;
  pagePath?: () => string;
}

/** focus 请求（契约 §9 body {trigger, duration_ms, page_path}；失败静默→null 触发本地降级） */
export async function postFocus(
  trigger: "idle" | "switch_tab",
  durationMs: number,
  pagePath: string,
): Promise<FocusResp | null> {
  try {
    const resp = await fetch("/api/v1/monitoring/focus", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ trigger, duration_ms: durationMs, page_path: pagePath }),
    });
    if (!resp.ok) return null;
    return (await resp.json()) as FocusResp;
  } catch {
    return null;
  }
}

/** FocusAgent：watchdog 信号 → focus 决策 → 分派 UI 态/回执（分级逻辑唯一在服务端） */
export function createFocusAgent(deps: FocusAgentDeps) {
  const {
    store,
    watchdog,
    postFocus: post = postFocus,
    trackFn: report = track,
    pagePath = () => cleanPagePath(window.location.pathname),
  } = deps;

  const offs: (() => void)[] = [];
  let pendingFocusResp: FocusResp | null = null; // 隐藏中收到的 UI 动作→回前台再渲染
  let stopIdleHook: (() => void) | null = null;

  /** 响应分派：none 无 UI；hint→toast；popup|minigame→overlay（隐藏中先挂待返场） */
  function dispatchFocus(resp: FocusResp | null, isOfflineFallback = false): void {
    if (resp === null || resp.action === "none") {
      if (isOfflineFallback) {
        store.showFocusToast(FOCUS_LOCAL_HINT_TEXT); // rule 5 本地降级（不发事件）
      }
      return;
    }
    if (resp.action === "hint") {
      store.showFocusToast(resp.reason); // 文案来自后端常量组（响应 reason）
      return;
    }
    if (typeof resp.intervention_id !== "number") return; // 防御：缺 id 不建 UI（契约 B27③）
    const payload = {
      kind: resp.action as "popup" | "minigame",
      text: resp.reason,
      interventionId: resp.intervention_id,
      game: resp.game ?? undefined,
    };
    if (document.hidden) {
      pendingFocusResp = resp; // 回前台再渲染（§9 该轮响应不丢）
      return;
    }
    store.showFocusOverlay(payload);
  }

  async function onIdleFired(idleSeconds: number): Promise<void> {
    const resp = await post("idle", Math.round(idleSeconds * 1000), pagePath());
    dispatchFocus(resp, resp === null); // null=离线 → 本地 hint 文案降级
  }

  async function onHiddenFired(): Promise<void> {
    const resp = await post("switch_tab", 0, pagePath()); // switch_tab 立即强介入分支
    dispatchFocus(resp);
  }

  function onVisibleFired(): void {
    // 回前台：重置 idle；渲染隐藏期间 pending 的 UI；focus_gain 事件由 tracker 接线（T-084）
    if (pendingFocusResp !== null) {
      const resp = pendingFocusResp;
      pendingFocusResp = null;
      dispatchFocus(resp);
    }
  }

  async function start(): Promise<void> {
    // 阈值不写死：来自 status 接口一次缓存（T-083 rule 2），就绪后再挂 idle 规则
    const config = await store.ensureMonitoring();
    if (config !== null && typeof config.thresholds.idle_ms === "number") {
      stopIdleHook = watchdog.onIdle(Math.round(config.thresholds.idle_ms / 1000), (idleSeconds) =>
        onIdleFired(idleSeconds),
      );
    }
    offs.push(
      watchdog.onVisibility((hidden) => (hidden ? onHiddenFired() : (onVisibleFired(), undefined))),
    );
    watchdog.start();
  }

  function stop(): void {
    if (stopIdleHook !== null) {
      stopIdleHook();
      stopIdleHook = null;
    }
    for (const off of offs) off();
    offs.length = 0;
    watchdog.stop();
  }

  return { start, stop };
}

/** overlay 回执（×/「回到学习」公共路径；game 完成态回执带 correct/game_type 由 T-086 走 GS 子路径） */
export function reportFocusOverlayDismiss(
  store: FocusStoreLike,
  report: (eventType: string, meta: Record<string, unknown>) => void = track,
): void {
  const overlay = store.focusOverlay;
  if (overlay === null) return;
  report("intervention", { intervention_id: overlay.interventionId }); // §9 回执（meta 白名单键）
  store.clearFocusOverlay();
}

/** 游戏完成态回执（T-086 rule 2/3）：intervention 事件 {intervention_id, correct, game_type}
 * → 服务端 resolved=1；correct=null（60s 超局）时缺省 correct 键；不加经验/徽章。
 * store 态仍锁定同一 intervention 时才回传（幂等——×/CTA 抢先 dismiss 后不再重复报）。 */
export function reportFocusGameDone(
  store: FocusStoreLike,
  overlay: { interventionId: number; game?: { game_type: "quiz_fruit" | "match"; payload: unknown } },
  correct: boolean | null,
  report: (eventType: string, meta: Record<string, unknown>) => void = track,
): void {
  const current = store.focusOverlay;
  if (current === null || current.interventionId !== overlay.interventionId) return; // 幂等守卫
  const meta: Record<string, unknown> = { intervention_id: overlay.interventionId };
  if (correct !== null) meta.correct = correct;
  if (overlay.game !== undefined) meta.game_type = overlay.game.game_type;
  report("intervention", meta); // §9 回执（meta 白名单键 correct/game_type）→ 服务端 resolved=1
  store.clearFocusOverlay();
}

// —— App 启动挂载的单例（T-011 规则 3）；agent 挂载于 mountWatchdog ——
// session store 经动态导入（api.ts 模块期读 window；本文件要求可在无窗环境纯逻辑可测）
const defaultWatchdog = createWatchdog();

export async function mountWatchdog(): Promise<() => void> {
  const { useSessionStore } = await import("../stores/session");
  const store = useSessionStore() as unknown as FocusStoreLike;
  const agent = createFocusAgent({ store, watchdog: defaultWatchdog });
  await agent.start(); // ensureMonitoring 一次拉取阈值（T-083）；main.ts 不 await，异步完成即挂上
  return () => agent.stop();
}

export const watchdog = defaultWatchdog;
