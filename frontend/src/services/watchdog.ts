// 失焦检测 watchdog 壳（T-011 规则 2；frontend §6）。
// 骨架职责：idle 计时（有交互即重置）+ visibilitychange 钩子，仅暴露事件回调；
// 介入逻辑（FocusToast/FocusOverlay/POST focus）在 T-085 接入。
// 红线：不注册键盘类监听——交互重置仅监听指针/滚动/可见性事件（security §3.2）。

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

// 交互重置监听事件：仅指针/滚动类，不含键盘输入类事件（边界：不注册键盘内容监听）；
// visibilitychange 单独挂 document（该事件不冒泡，不作活动源，只驱动可见性回调）
const ACTIVITY_EVENTS: readonly string[] = ["click", "pointerdown", "scroll"];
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

// —— App 启动挂载的单例（T-011 规则 3）；本壳不接介入，回调由 T-085 注册 ——
const defaultWatchdog = createWatchdog();

export function mountWatchdog(): () => void {
  defaultWatchdog.start();
  return () => defaultWatchdog.stop();
}

export const watchdog = defaultWatchdog;
