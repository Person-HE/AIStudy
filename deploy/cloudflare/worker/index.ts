// AIStudy Cloudflare Worker 入口：
// - 非 /api 路径 → 静态资源（frontend/dist，SPA fallback 由 assets 配置承接）
// - /api/*    → 服务端反代到魔搭实例（UPSTREAM 环境变量，如 http://1.2.3.4:10000）
//   - /api/v1/admin/* 一律 403：本机运维接口依赖回环部署假设，公网不可达（保留安全红线语义）
// - 定时任务（cron）→ 定期 ping 上游，降低魔搭实例"空闲 1 小时自动关机"概率
// 浏览器全程只同源访问 Worker：签名 cookie、SSE、multipart 无跨域改动。

export interface Env {
  UPSTREAM: string; // 如 http://ip:port，实例重启后更新此变量
  ASSETS: Fetcher;
}

const BLOCKED_PREFIX = "/api/v1/admin";

function upstreamBase(env: Env): string {
  return (env.UPSTREAM || "").trim().replace(/\/+$/, "");
}

function proxyUrl(url: URL, base: string): string {
  return base + url.pathname + url.search;
}

function copyHeaders(src: Headers): Headers {
  const h = new Headers();
  for (const [k, v] of src.entries()) {
    if (k.toLowerCase() === "transfer-encoding") continue;
    h.set(k, v);
  }
  // set-cookie 在 Workers 中需逐条回填
  for (const c of src.getSetCookie()) h.append("set-cookie", c);
  return h;
}

async function proxy(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
  const base = upstreamBase(env);
  const url = new URL(request.url);

  if (url.pathname.startsWith(BLOCKED_PREFIX)) {
    return Response.json({ code: "FORBIDDEN_PUBLIC", message: "运维接口不对公网开放" }, { status: 403 });
  }
  if (!base) {
    return Response.json(
      { code: "BACKEND_OFFLINE", message: "学习后端实例未开机：请到魔搭 Notebook 启动实例后稍候 1 分钟再试" },
      { status: 503 }
    );
  }

  const upstream = new Request(proxyUrl(url, base), request);
  upstream.headers.delete("host");
  upstream.headers.delete("cf-connecting-ip");
  upstream.headers.delete("cf-ipcountry");
  upstream.headers.delete("cf-ray");
  upstream.headers.delete("cf-visitor");
  upstream.headers.delete("x-forwarded-proto");
  upstream.headers.set("x-forwarded-host", url.hostname);

  let resp: Response;
  try {
    resp = await fetch(upstream);
  } catch {
    return Response.json(
      { code: "BACKEND_UNREACHABLE", message: "学习后端不可达：实例可能已关机，请到魔搭重新启动后更新 Worker 的 UPSTREAM 变量" },
      { status: 502 }
    );
  }

  const out = new Response(resp.body, {
    status: resp.status,
    statusText: resp.statusText,
    headers: copyHeaders(resp.headers),
  });
  return out;
}

async function pingUpstream(env: Env): Promise<void> {
  const base = upstreamBase(env);
  if (!base) return;
  try {
    // 两条请求都只是为了给后端进程"保温"，状态码无所谓
    await fetch(base + "/", { cf: { cacheTtl: 0 } }).catch(() => undefined);
    await fetch(base + "/api/v1/monitoring/status", { cf: { cacheTtl: 0 } }).catch(() => undefined);
  } catch {
    /* ignore */
  }
}

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/api" || url.pathname.startsWith("/api/")) {
      return proxy(request, env, ctx);
    }
    try {
      return await env.ASSETS.fetch(request);
    } catch {
      return new Response("Not Found", { status: 404 });
    }
  },

  async scheduled(_event: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    ctx.waitUntil(pingUpstream(env));
  },
};
