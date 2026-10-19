// Web Push 订阅链（T-013 规则 3）：权限 → pushManager.subscribe(VAPID 公钥) → POST /push/subscriptions。
// push_enabled=0 时不注册、不弹权限（验收 3）；未授权/拒绝 → 静默仅站内（AC-012-2，不报错）。
// 订阅端点 T-093 就绪前 404/405 静默（本地订阅仍成立）；发送侧不在本壳（边界）。
import { apiGet, apiPost } from "./api";
import { ApiError } from "./errors";

interface SettingsOut {
  items: { key: string; value: string }[];
}

interface VapidOut {
  public_key: string;
}

export interface SubscribeResult {
  subscribed: boolean;
  reason?: "push_disabled" | "unsupported" | "denied" | "offline_settings";
}

/** base64url（无 padding）→ Uint8Array（applicationServerKey 形态） */
export function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(base64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export async function subscribePush(): Promise<SubscribeResult> {
  // 规则 3：push_enabled=0 直接返回，不请求权限（设置真源在服务端，GET /settings）
  let enabled = false;
  try {
    const settings = await apiGet<SettingsOut>("/api/v1/settings");
    enabled = settings.items.some((i) => i.key === "push_enabled" && i.value === "1");
  } catch {
    return { subscribed: false, reason: "offline_settings" };
  }
  if (!enabled) return { subscribed: false, reason: "push_disabled" };

  if (typeof navigator === "undefined" || !("serviceWorker" in navigator) || typeof Notification === "undefined") {
    return { subscribed: false, reason: "unsupported" };
  }

  const permission = await Notification.requestPermission();
  if (permission !== "granted") return { subscribed: false, reason: "denied" }; // 降级仅站内，不报错（AC-012-2）

  const { public_key } = await apiGet<VapidOut>("/api/v1/push/vapid-public-key");
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(public_key),
  });
  const json = subscription.toJSON();
  try {
    // 契约 §10：{endpoint, keys:{p256dh, auth}} → 204，重复注册幂等
    await apiPost("/api/v1/push/subscriptions", { endpoint: json.endpoint, keys: json.keys });
  } catch (e) {
    // T-093 未就绪：路由不存在=404 RESOURCE_NOT_FOUND；SPA 静态挂载吞 POST=405（VALIDATION_ERROR+path）。
    // 仅此两形态静默（本地订阅已成立）；其余错误照常上抛（不吞错，error-handling §1）
    if (e instanceof ApiError && isNotImplementedYet(e)) return { subscribed: true };
    throw e;
  }
  return { subscribed: true };
}

function isNotImplementedYet(e: ApiError): boolean {
  return (
    e.code === "RESOURCE_NOT_FOUND" ||
    (e.code === "VALIDATION_ERROR" && e.details?.path === "/api/v1/push/subscriptions")
  );
}

/** 规则 4：App 启动只注册 sw（不自动弹订阅） */
export function registerServiceWorker(): void {
  if (typeof navigator !== "undefined" && "serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      // 注册失败静默：本地 http 非安全上下文等环境限制由通知域给出提示
    });
  }
}
