// 行为采集 tracker 壳（T-011 规则 1；frontend §6、security §3、constitution 一.4）。
// 骨架职责：meta 白名单本地预检 + 内存队列 + 5s/20 条批量 flush 到 POST /events/batch。
// 事件语义全量（click 委托/scroll 节流/dwell 分段/idle_tick）在 T-084 接入；
// 接口 404（T-081 未就绪）时静默丢弃响应并保留队列，就绪后自动补报。
// 红线：不注册任何输入内容监听；禁键 value/text/input/keystroke/clipboard/password/content（大小写不敏感）。
import { ERROR_CODES } from "./errors";

/** security §3.1 采集白名单：event_type → 唯一允许进入 meta 的键 */
export const META_WHITELIST: Record<string, readonly string[]> = {
  click: ["x", "y", "target_tag"],
  dwell: ["duration_ms"],
  scroll: ["scroll_ratio"],
  page_view: ["from"],
  focus_loss: ["duration_ms", "trigger"],
  focus_gain: ["duration_ms", "trigger"],
  idle_tick: ["duration_ms", "trigger"],
  intervention: ["intervention_id", "correct", "game_type"],
};

/** security §3.2 禁键（大小写不敏感精确匹配） */
export const FORBIDDEN_KEYS: readonly string[] = [
  "value",
  "text",
  "input",
  "keystroke",
  "clipboard",
  "password",
  "content",
];

const FLUSH_INTERVAL_MS = 5000; // 5s（frontend §6）
const FLUSH_BATCH_SIZE = 20; // 20 条（frontend §6）
const PAGE_PATH_MAX = 200; // 契约 §/events/batch page_path str(1..200)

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
  /** 批量上报；任何失败（含 404/断网）保留队列不丢，静默 */
  flush(): Promise<void>;
  /** 队列内待报事件（只读快照，供测试与扩展） */
  pending(): BehaviorEvent[];
  start(): void;
  stop(): void;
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

export function createTracker(
  getPagePath: () => string = () => cleanPagePath(window.location.pathname),
): Tracker {
  let queue: BehaviorEvent[] = [];
  let timer: ReturnType<typeof setInterval> | null = null;
  let batchSeq = 0;

  function track(eventType: string, meta?: Record<string, unknown>): void {
    assertMetaAllowed(eventType, meta);
    const event: BehaviorEvent = {
      event_type: eventType,
      page_path: getPagePath(),
      ts: new Date().toISOString(),
    };
    if (meta !== undefined) event.meta = meta;
    queue.push(event);
    if (queue.length >= FLUSH_BATCH_SIZE) void flush(); // 满 20 条即时 flush
  }

  async function flush(): Promise<void> {
    if (queue.length === 0) return;
    const batch = queue.splice(0, FLUSH_BATCH_SIZE);
    batchSeq += 1;
    const body = {
      events: batch,
      batch_id: `b${Date.now().toString(36)}-${batchSeq}`,
    };
    try {
      const resp = await fetch("/api/v1/events/batch", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!resp.ok) throw new Error(`batch http ${resp.status}`); // 404=T-081 未就绪：静默保留
    } catch {
      queue.unshift(...batch); // 接口失败不丢内存队列（验收 2）
    }
  }

  function start(): void {
    if (timer !== null) return;
    timer = setInterval(() => void flush(), FLUSH_INTERVAL_MS);
  }

  function stop(): void {
    if (timer !== null) {
      clearInterval(timer);
      timer = null;
    }
  }

  return { track, flush, pending: () => [...queue], start, stop };
}

// —— App 启动挂载的单例（T-011 规则 3）；路由 page_view 钩子由 mountTracker 注入 ——
const defaultTracker = createTracker();

export function track(eventType: string, meta?: Record<string, unknown>): void {
  defaultTracker.track(eventType, meta);
}

export function mountTracker(router?: {
  afterEach: (cb: (to: { path: string }, from: { path: string }) => unknown) => unknown;
}): () => void {
  defaultTracker.start();
  const unhook = router?.afterEach((to, from) => {
    // page_view 仅携带白名单键 from；路径清洗在 track 的 page_path 与 meta.from 双侧生效
    track("page_view", { from: cleanPagePath(from.path) });
  });
  return () => {
    if (typeof unhook === "function") (unhook as () => void)();
    defaultTracker.stop();
  };
}
