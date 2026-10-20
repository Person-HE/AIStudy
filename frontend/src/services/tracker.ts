// 行为采集 tracker 全量（T-084；frontend §6 唯一权威、security §3.1、constitution 一.4）。
// 8 类事件接线 + sessionStorage ≤500 条缓冲（刷新不丢）+ 失败指数退避（5s→60s 封顶）+
// pagehide/beforeunload sendBeacon 兜底（同源、带 cookie）+ shared/meta_whitelist.json
// 双端同源引用（T-081 服务端 / 本端预检共用一份，改值走台账路径）。
// 红线：不读输入内容——keydown 仅重置 idle 时间戳（不触碰 EventDetail 内容字段），
// click 只记坐标+标签名；禁键/白名单外键预检失败→本地丢弃+console warn，不出网。
import { ERROR_CODES } from "./errors";
import sharedWhitelist from "shared/meta_whitelist.json"; // alias→repo 根 shared/（vite.config resolve）

/** security §3.1 采集白名单：event_type → 唯一允许进入 meta 的键（shared 双端同源） */
export const META_WHITELIST: Record<string, readonly string[]> = sharedWhitelist.allowed;

/** security §3.2 禁键（大小写不敏感精确匹配；shared 双端同源） */
export const FORBIDDEN_KEYS: readonly string[] = sharedWhitelist.forbidden_keys;

const FLUSH_INTERVAL_MS = 5000; // 5s（frontend §6）
const FLUSH_BATCH_SIZE = 20; // 20 条（frontend §6）
const PAGE_PATH_MAX = 200; // 契约 §/events/batch page_path str(1..200)
const QUEUE_MAX = 500; // sessionStorage 缓冲上限（任务 rule 4）
const PERSIST_KEY = "trackerQueue.v1";
const BACKOFF_INIT_MS = 5000; // 失败重试退避起点（任务 rule 4：5s→60s）
const BACKOFF_MAX_MS = 60_000;
const EVENTS_URL = "/api/v1/events/batch";
const IDLE_TICK_MS = 30_000; // idle_tick 节拍（frontend §6）
const SCROLL_THROTTLE_MS = 1000; // scroll 节流 1s（frontend §6）
const ACTIVITY_EVENTS: readonly string[] = ["pointerdown", "keydown", "scroll"]; // 仅记时间戳（红线）

export class TrackError extends Error {
  constructor(
    public readonly code: string,
    message?: string,
  ) {
    super(message ?? ERROR_CODES[code] ?? code);
    this.name = "TrackError";
  }
}

export interface BehaviorEvent {
  event_type: string;
  page_path: string;
  ts: string;
  meta?: Record<string, unknown>;
}

export interface Tracker {
  /** 本地预检（禁键→EVENT_META_FORBIDDEN、非法类型→EVENT_TYPE_INVALID），通过后入队 */
  track(eventType: string, meta?: Record<string, unknown>): void;
  /** 批量上报；失败退避重试（5s→60s）且保留队列不丢，静默 */
  flush(): Promise<void>;
  /** 队列内待报事件（只读快照，供测试与扩展） */
  pending(): BehaviorEvent[];
  /** pagehide/beforeunload 兜底：sendBeacon（同源、带 cookie）；成功即清批 */
  flushBeacon(): boolean;
  start(): void;
  stop(): void;
}

interface SimpleStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

interface DefaultStorageLike extends Storage {
  // 占位：localStorage/sessionStorage 形状（v1 仅 sessionStorage）
}

/** security §3.2 路径清洗：仅存 path，不存 query；截断 ≤200，空值回落 "/" */
export function cleanPagePath(raw: string): string {
  const path = raw.split("?")[0].split("#")[0];
  const trimmed = path.slice(0, PAGE_PATH_MAX);
  return trimmed.length > 0 ? trimmed : "/";
}

/** meta 白名单预检：非白名单键与禁键一律拒绝（本地生成，不出网） */
export function assertMetaAllowed(eventType: string, meta?: Record<string, unknown>): void {
  if (!(eventType in META_WHITELIST)) throw new TrackError("EVENT_TYPE_INVALID");
  if (!meta) return;
  for (const key of Object.keys(meta)) {
    const lower = key.toLowerCase();
    if (FORBIDDEN_KEYS.includes(lower)) throw new TrackError("EVENT_META_FORBIDDEN");
    if (!META_WHITELIST[eventType].includes(key)) throw new TrackError("EVENT_META_FORBIDDEN");
  }
}

function uuidV4(): string {
  const c = globalThis.crypto as Crypto | undefined;
  if (typeof c?.randomUUID === "function") return c.randomUUID();
  return `b${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export function createTracker(
  getPagePath: () => string = () => cleanPagePath(window.location.pathname),
  opts: { storage?: SimpleStorage } = {},
): Tracker {
  const store = opts.storage ?? pickDefaultStorage();
  let queue: BehaviorEvent[] = [];
  let timer: ReturnType<typeof setInterval> | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let backoffMs = BACKOFF_INIT_MS;
  let stopped = false;

  function pickDefaultStorage(): SimpleStorage | null {
    try {
      const ss = (globalThis as { sessionStorage?: DefaultStorageLike }).sessionStorage;
      return ss ?? null;
    } catch {
      return null; // SSR/无窗环境（node 测试环境显式注入）
    }
  }

  function persist(): void {
    if (store === null) return;
    try {
      store.setItem(PERSIST_KEY, JSON.stringify(queue.slice(-QUEUE_MAX)));
    } catch {
      // 配额溢出：静默（缓冲上限策略以内存为准）
    }
  }

  function restore(): void {
    if (store === null) return;
    try {
      const raw = store.getItem(PERSIST_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as BehaviorEvent[];
      if (!Array.isArray(parsed)) return;
      queue = parsed.filter(
        (ev) =>
          ev &&
          typeof ev.event_type === "string" &&
          typeof ev.page_path === "string" &&
          typeof ev.ts === "string",
      );
      if (queue.length > QUEUE_MAX) queue = queue.slice(-QUEUE_MAX); // 过储截尾保最新
    } catch {
      // 脏数据/配额异常：静默清空恢复
      queue = [];
    }
  }

  function track(eventType: string, meta?: Record<string, unknown>): void {
    assertMetaAllowed(eventType, meta);
    const event: BehaviorEvent = {
      event_type: eventType,
      page_path: getPagePath(),
      ts: new Date().toISOString(),
    };
    if (meta !== undefined) event.meta = meta;
    queue.push(event);
    if (queue.length > QUEUE_MAX) queue.shift(); // ≤500 条（任务 rule 4）
    persist();
    if (queue.length >= FLUSH_BATCH_SIZE) void flush(); // 满 20 条即时 flush
  }

  async function flush(): Promise<void> {
    if (queue.length === 0) return;
    const batch = queue.splice(0, FLUSH_BATCH_SIZE);
    persist(); // 先落栈：上报期间刷新也不丢
    const body = { events: batch, batch_id: uuidV4() }; // batch_id：每次 flush 生成（rule 5）
    try {
      const resp = await fetch(EVENTS_URL, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!resp.ok) throw new Error(`batch http ${resp.status}`); // 4xx/5xx：计入失败路径
    } catch {
      queue.unshift(...batch);
      if (queue.length > QUEUE_MAX) queue = queue.slice(-QUEUE_MAX);
      persist();
      scheduleRetry();
      return;
    }
    backoffMs = BACKOFF_INIT_MS; // 成功：退避复位
    persist();
  }

  function scheduleRetry(): void {
    if (retryTimer !== null || stopped || queue.length === 0) return;
    retryTimer = setTimeout(() => {
      retryTimer = null;
      if (queue.length > 0) void flush();
    }, backoffMs);
    backoffMs = Math.min(backoffMs * 2, BACKOFF_MAX_MS); // 5s→10s→20s→40s→60s 封顶
  }

  /** pagehide/beforeunload 兜底：sendBeacon（同源、自动带 cookie）；被浏览器受理即清批 */
  function flushBeacon(): boolean {
    if (typeof navigator.sendBeacon !== "function") return false;
    if (queue.length === 0) return false;
    const batch = queue.splice(0, FLUSH_BATCH_SIZE);
    const body = { events: batch, batch_id: uuidV4() };
    const accepted = navigator.sendBeacon(
      EVENTS_URL,
      new Blob([JSON.stringify(body)], { type: "application/json" }),
    );
    if (accepted) {
      backoffMs = BACKOFF_INIT_MS;
    } else {
      queue.unshift(...batch);
      if (queue.length > QUEUE_MAX) queue = queue.slice(-QUEUE_MAX);
    }
    persist();
    return accepted;
  }

  function start(): void {
    if (timer !== null) return;
    stopped = false;
    timer = setInterval(() => void flush(), FLUSH_INTERVAL_MS);
    scheduleRetry(); // 恢复存量队列（如启动时 sessionStorage 有未发批）
  }

  function stop(): void {
    if (timer !== null) {
      clearInterval(timer);
      timer = null;
    }
    if (retryTimer !== null) {
      clearTimeout(retryTimer);
      retryTimer = null;
    }
    stopped = true;
  }

  restore();
  return { track, flush, pending: () => [...queue], flushBeacon, start, stop };
}

// —— App 启动挂载的单例（T-011 规则 3）；路由 page_view 钩子由 mountTracker 注入 ——
const defaultTracker = createTracker();

export function track(eventType: string, meta?: Record<string, unknown>): void {
  defaultTracker.track(eventType, meta);
}

/** 8 类事件自动接线源（frontend §6 唯一权威；测试以假 doc/win 注入驱动） */
export interface AutoSource {
  doc: {
    hidden: boolean;
    addEventListener(
      type: string,
      cb: EventListener,
      opts?: AddEventListenerOptions,
    ): void;
    removeEventListener(
      type: string,
      cb: EventListener,
      opts?: AddEventListenerOptions,
    ): void;
  };
  win: {
    addEventListener(type: string, cb: EventListener, opts?: AddEventListenerOptions): void;
    removeEventListener(type: string, cb: EventListener, opts?: AddEventListenerOptions): void;
    scrollY?: number;
    innerHeight?: number;
  };
}

export interface AutoSourceOptions {
  now?: () => number;
  getScrollRatio?: () => number;
  idleTickMs?: number;
}

/** 内置接线统一走 safe 分支：预检失败→console.warn+本地丢弃（不发网络），不打断宿主页面 */
function safeTrack(tracker: Tracker, eventType: string, meta: Record<string, unknown>): void {
  try {
    tracker.track(eventType, meta);
  } catch (e) {
    console.warn(`tracker 预检丢弃（${eventType}）`, e);
  }
}

/**
 * 8 类事件全量接线（T-084 rule 1；frontend §6）：
 * - click：document 委托捕获 {x,y,target_tag}（不记内容）。
 * - scroll：节流 1s {scroll_ratio}。
 * - dwell：visibilitychange 分段（可见段时长）{duration_ms}。
 * - focus_loss/focus_gain：页面切走/回来 {duration_ms,trigger:"page"}——focus_gain 同时重置分段。
 * - idle_tick：每 30s 上报零操作累计 {duration_ms,trigger:"idle"}（交互即重置）。
 * - page_view：路由钩子（mountTracker）。
 * - intervention：回执（T-086 调 track）。
 * - activity（pointerdown/keydown/scroll）只更新时间戳重置 idle——不读任何输入内容（红线）。
 * - pagehide/beforeunload：sendBeacon 兜底 flush（同源带 cookie）。
 */
export function attachAutoEvents(
  tracker: Tracker,
  src: AutoSource,
  opts: AutoSourceOptions = {},
): () => void {
  const now = opts.now ?? (() => Date.now());
  const idleTickMs = opts.idleTickMs ?? IDLE_TICK_MS;

  let visibleSince: number | null = now();
  let focusedSince: number | null = now();
  let awaySince: number | null = null;
  let lastInteraction = now();
  let lastScrollAt = -Infinity; // 首拉即报（标准节流；后续 1s 窗内节流）
  const cleanups: (() => void)[] = [];

  const onDoc = (type: string, cb: EventListener, capture = false): void => {
    const optsCaptured = capture ? { capture: true } : undefined;
    src.doc.addEventListener(type, cb, optsCaptured);
    cleanups.push(() => src.doc.removeEventListener(type, cb, optsCaptured));
  };
  const onWin = (type: string, cb: EventListener): void => {
    src.win.addEventListener(type, cb);
    cleanups.push(() => src.win.removeEventListener(type, cb));
  };

  onDoc(
    "click",
    ((ev: MouseEvent) => {
      const target = (ev as { target?: { tagName?: string } }).target;
      if (target === null || target === undefined) return;
      safeTrack(tracker, "click", {
        x: Math.round(ev.clientX ?? 0),
        y: Math.round(ev.clientY ?? 0),
        target_tag: (target.tagName ?? "unknown").toLowerCase(),
      });
      lastInteraction = now();
    }) as EventListener,
    true,
  );

  onDoc("scroll", () => {
    lastInteraction = now();
    const t = now();
    if (t - lastScrollAt >= SCROLL_THROTTLE_MS) {
      lastScrollAt = t;
      const ratio = (opts.getScrollRatio ?? defaultScrollRatio(src))();
      safeTrack(tracker, "scroll", {
        scroll_ratio: Math.max(0, Math.min(1, Math.round(ratio * 1000) / 1000)),
      });
    }
  });

  onDoc("visibilitychange", () => {
    const t = now();
    if (src.doc.hidden) {
      // dwell 分段收口 + focus_loss（页面切走）
      const dwellMs = visibleSince === null ? 0 : Math.max(0, t - visibleSince);
      const focusMs = focusedSince === null ? 0 : Math.max(0, t - focusedSince);
      safeTrack(tracker, "dwell", { duration_ms: Math.round(dwellMs) });
      safeTrack(tracker, "focus_loss", {
        duration_ms: Math.round(focusMs),
        trigger: "page",
      });
      awaySince = t;
      visibleSince = null;
      focusedSince = null;
    } else {
      // focus_gain（页面回来）+ 分段重启
      const awayMs = awaySince === null ? 0 : Math.max(0, t - awaySince);
      safeTrack(tracker, "focus_gain", { duration_ms: Math.round(awayMs), trigger: "page" });
      awaySince = null;
      visibleSince = t;
      focusedSince = t;
      lastInteraction = t;
    }
  });

  // 交互重置 idle：keydown 只更新时间戳（红线：不读 e.key/e.detail，不记键值内容）
  for (const evt of ACTIVITY_EVENTS) {
    onWin(evt, () => {
      lastInteraction = now();
    });
  }

  const idleTimer = setInterval(() => {
    const t = now();
    const idleMs = t - lastInteraction;
    if (idleMs >= idleTickMs) {
      safeTrack(tracker, "idle_tick", {
        duration_ms: Math.round(idleMs),
        trigger: "idle",
      });
    }
  }, idleTickMs);
  cleanups.push(() => clearInterval(idleTimer));

  const beacon = (): void => {
    tracker.flushBeacon();
  };
  onWin("pagehide", beacon);
  onWin("beforeunload", beacon);

  return () => {
    for (const off of cleanups) off();
    cleanups.length = 0;
  };
}

function defaultScrollRatio(src: AutoSource): () => number {
  return () => {
    const d = src.doc as unknown as { scrollHeight?: number; body?: { scrollHeight?: number } };
    const scrollHeight = d.scrollHeight ?? d.body?.scrollHeight ?? 0;
    const denom = Math.max(1, scrollHeight - (src.win.innerHeight ?? 0));
    return (src.win.scrollY ?? 0) / denom;
  };
}

export function mountTracker(router?: {
  afterEach: (cb: (to: { path: string }, from: { path: string }) => unknown) => unknown;
}): () => void {
  defaultTracker.start();
  const unhook = router?.afterEach((to, from) => {
    // page_view 仅携带白名单键 from；路径清洗在 track 的 page_path 与 meta.from 双侧生效
    track("page_view", { from: cleanPagePath(from.path) });
  });
  const detachAuto: (() => void) | null =
    typeof document !== "undefined" && typeof window !== "undefined"
      ? attachAutoEvents(defaultTracker, { doc: document, win: window })
      : null;
  return () => {
    if (typeof unhook === "function") (unhook as () => void)();
    detachAuto?.();
    defaultTracker.stop();
  };
}
