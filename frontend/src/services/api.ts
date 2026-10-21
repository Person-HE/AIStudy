// API 客户端（T-010 规则 2）：fetch 封装、同源 cookie、统一解析 {code,message,details}。
// 成功返回裸 data（后端成功体即数据本身）；失败抛 ApiError（4xx→组件级处理，5xx→全局 toast）。
// 离线（navigator.onLine=false）直接抛 NETWORK_OFFLINE，不出网（AC-001-2）。
import { ApiError, type ApiErrorBody } from "./errors";

const ORIGIN = window.location.origin;

export interface RequestOptions {
  params?: Record<string, string | number | boolean>;
  body?: unknown;
  // 自定义请求头（如 SSE 流不需要，但保留扩展位）
  headers?: Record<string, string>;
  // T-035：multipart 上传体（设置 form 时禁用 JSON 化，浏览器自带 boundary）
  form?: FormData;
}

function buildUrl(path: string, params?: RequestOptions["params"]): string {
  const url = new URL(path, ORIGIN);
  if (params) {
    for (const [k, v] of Object.entries(params)) url.searchParams.set(k, String(v));
  }
  return url.toString();
}

async function request<T>(method: string, path: string, opts: RequestOptions = {}): Promise<T> {
  if (!navigator.onLine) throw ApiError.offline();

  const init: RequestInit = {
    method,
    credentials: "same-origin", // 同源 cookie（签名身份）
    headers: { "Content-Type": "application/json", ...(opts.headers ?? {}) },
  };
  if (opts.form) {
    init.body = opts.form;
    delete (init.headers as Record<string, string>)["Content-Type"];
  } else if (opts.body !== undefined) {
    init.body = JSON.stringify(opts.body);
  }

  let resp: Response;
  try {
    resp = await fetch(buildUrl(path, opts.params), init);
  } catch (e) {
    // 网络层失败（含 CORS/断网）：降级为离线
    throw ApiError.offline();
  }

  const text = await resp.text();
  const json = text ? safeJson(text) : {};

  if (!resp.ok) {
    const body: ApiErrorBody = {
      code: json.code ?? "INTERNAL_ERROR",
      message: json.message ?? "请求失败",
      details: json.details,
    };
    const err = new ApiError(body);
    // 5xx 触发全局 toast（T-012：携带 code 供 ToastHost 同码去重）
    if (resp.status >= 500) {
      window.dispatchEvent(
        new CustomEvent("app:toast", { detail: { type: "error", message: body.message, code: body.code } }),
      );
    }
    throw err;
  }

  // 成功：后端成功体即数据本身（错误才有 {code,message}）；如有 data 字段则优先取
  return (json.data ?? json) as T;
}

function safeJson(text: string): Record<string, unknown> {
  try {
    return JSON.parse(text) as Record<string, unknown>;
  } catch {
    return {};
  }
}

export function apiGet<T>(path: string, params?: RequestOptions["params"]): Promise<T> {
  return request<T>("GET", path, { params });
}

export function apiPost<T>(path: string, body?: unknown, params?: RequestOptions["params"]): Promise<T> {
  return request<T>("POST", path, { body, params });
}

export function apiPut<T>(path: string, body?: unknown, params?: RequestOptions["params"]): Promise<T> {
  return request<T>("PUT", path, { body, params });
}

export function apiPatch<T>(path: string, body?: unknown, params?: RequestOptions["params"]): Promise<T> {
  return request<T>("PATCH", path, { body, params });
}

export function apiDelete<T>(path: string, body?: unknown, params?: RequestOptions["params"]): Promise<T> {
  return request<T>("DELETE", path, { body, params });
}

export function apiPostForm<T>(path: string, form: FormData): Promise<T> {
  // multipart 上传（T-032 三源 docs 契约）：Content-Type 由浏览器携带 boundary。
  return request<T>("POST", path, { form });
}
