// SSE 客户端（T-010 规则 3）：EventSource 替代品，支持 POST（SSE 流需带 body）+ fetch+ReadableStream。
// 解析 token/done/error 三事件；支持 Last-Event-ID 重连（调用方在 error 后带 lastEventId 重开）。
// 仅在对应页面存活，路由离开由调用方调用 close() 关流。

export type SSEEvent =
  | { type: "token"; text: string }
  | { type: "done"; data?: unknown }
  // data=完整解析后的帧负载（T-044：OUT_OF_KB_SCOPE 帧顶层 suggestions 由内嵌卡片读取）
  | { type: "error"; code: string; message: string; data?: Record<string, unknown> };

export interface SSEOptions {
  method?: "GET" | "POST";
  params?: Record<string, string | number | boolean>;
  body?: unknown;
  lastEventId?: string;
  onEvent: (e: SSEEvent) => void;
  signal?: AbortSignal;
}

export interface SSEHandle {
  close(): void;
  /** 最近一次收到的事件 id，供 Last-Event-ID 重连时回传。 */
  readonly lastEventId: string;
}

const ORIGIN = window.location.origin;

function buildUrl(path: string, params?: SSEOptions["params"]): string {
  const url = new URL(path, ORIGIN);
  if (params) {
    for (const [k, v] of Object.entries(params)) url.searchParams.set(k, String(v));
  }
  return url.toString();
}

interface ParsedFrame {
  id?: string;
  event: SSEEvent;
}

// 帧解析（契约 SSE 口径）：event: token/done/error + data: JSON；id: 行供 Last-Event-ID。
function parseFrame(frame: string): ParsedFrame | null {
  let eventName = "message";
  let eventId = "";
  const dataLines: string[] = [];
  for (const line of frame.split("\n")) {
    if (!line || line.startsWith(":")) continue; // 注释/心跳
    const idx = line.indexOf(":");
    const field = idx === -1 ? line : line.slice(0, idx);
    let value = idx === -1 ? "" : line.slice(idx + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") eventName = value;
    else if (field === "id") eventId = value;
    else if (field === "data") dataLines.push(value);
  }
  if (dataLines.length === 0 && eventName === "message") return null;
  const dataText = dataLines.join("\n");
  let payload: Record<string, unknown> = {};
  try {
    payload = dataText ? (JSON.parse(dataText) as Record<string, unknown>) : {};
  } catch {
    payload = { raw: dataText };
  }
  if (eventName === "token") {
    return { id: eventId || undefined, event: { type: "token", text: (payload.t as string) ?? (payload.raw as string) ?? "" } };
  }
  if (eventName === "done") {
    return { id: eventId || undefined, event: { type: "done", data: payload } };
  }
  if (eventName === "error") {
    // 复用后端码表体 {code,message,...}（error-handling §1 规则 4/T-006 to_sse_event；
    // T-044 帧顶层 suggestions 等原样留在 data 供内嵌卡片）
    return {
      id: eventId || undefined,
      event: {
        type: "error",
        code: (payload.code as string) ?? "INTERNAL_ERROR",
        message: (payload.message as string) ?? "AI 回复异常",
        data: payload,
      },
    };
  }
  return null;
}

export function openSSE(path: string, opts: SSEOptions): SSEHandle {
  const controller = new AbortController();
  if (opts.signal) {
    if (opts.signal.aborted) controller.abort();
    else opts.signal.addEventListener("abort", () => controller.abort(), { once: true });
  }

  let lastEventId = opts.lastEventId ?? "";
  const method = opts.method ?? "POST"; // 默认 POST（诊断 turns 既有口径）；T-044 答疑为 GET

  (async () => {
    try {
      const resp = await fetch(buildUrl(path, opts.params), {
        method,
        headers: {
          Accept: "text/event-stream",
          // SSE 续传标准口径：Last-Event-ID 走请求头（error §3 客户端续传）
          ...(lastEventId ? { "Last-Event-ID": lastEventId } : {}),
          ...(method === "POST" ? { "Content-Type": "application/json" } : {}),
        },
        credentials: "same-origin",
        ...(method === "POST" ? { body: JSON.stringify(opts.body ?? {}) } : {}),
        signal: controller.signal,
      });

      if (!resp.ok || !resp.body) {
        if (resp.body) {
          // 定域（preflight）4xx JSON 码表面：透出真实码，不压成 INTERNAL_ERROR
          const body = (await resp.json().catch(() => null)) as
            | { code?: string; message?: string }
            | null;
          opts.onEvent({
            type: "error",
            code: body?.code ?? "INTERNAL_ERROR",
            message: body?.message ?? `SSE 连接失败（${resp.status}）`,
          });
        } else {
          opts.onEvent({
            type: "error",
            code: "INTERNAL_ERROR",
            message: `SSE 连接失败（${resp.status}）`,
          });
        }
        return;
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let sawTerminal = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let sep: number;
        while ((sep = buffer.indexOf("\n\n")) !== -1) {
          const frame = buffer.slice(0, sep);
          buffer = buffer.slice(sep + 2);
          const parsed = parseFrame(frame);
          if (parsed) {
            if (parsed.id) lastEventId = parsed.id;
            opts.onEvent(parsed.event);
            if (parsed.event.type === "done" || parsed.event.type === "error") {
              sawTerminal = true;
              controller.abort(); // 终止帧后结束流
              break;
            }
          }
        }
        if (sawTerminal) return;
      }
      // 无终止帧的连接关闭 = 服务端异常断流，按错误处理（不吞错，error §1 原则 1）
      opts.onEvent({ type: "error", code: "INTERNAL_ERROR", message: "流式连接意外结束" });
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      opts.onEvent({ type: "error", code: "INTERNAL_ERROR", message: (e as Error).message });
    }
  })();

  return {
    close: () => controller.abort(),
    get lastEventId() {
      return lastEventId;
    },
  };
}
