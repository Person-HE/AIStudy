// sw.js（T-013 规则 2/4；ops §7）：Web Push 接收 + 通知点击路由 + 版本化缓存常量。
// 升级口径：bump CACHE_VERSION → activate 清旧缓存；订阅失效重订由 push.ts 在下次进入时完成。
// 发送/订阅注册端点（POST /push/subscriptions）由通知域 T-093 实现，本壳不触网。

const CACHE_VERSION = "aistudy-shell-v1";
const DEFAULT_TITLE = "AI 全程伴学";

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(keys.filter((k) => k !== CACHE_VERSION).map((k) => caches.delete(k)));
      await self.clients.claim();
    })(),
  );
});

// push 事件 → notification：title/body 从 payload（契约 §10 通知体），biz_ref 挂 data 供点击导航
self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch {
    payload = { title: DEFAULT_TITLE, body: event.data ? event.data.text() : "" };
  }
  const { title = DEFAULT_TITLE, body = "", biz_ref = "/" } = payload;
  event.waitUntil(
    self.registration.showNotification(title, { body, data: { biz_ref } }),
  );
});

// notificationclick → focus 打开对应 biz_ref 路由：已有窗口先 focus 再 navigate，否则开新窗
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.biz_ref) || "/";
  event.waitUntil(
    (async () => {
      const all = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      for (const client of all) {
        await client.focus();
        if (client.navigate) return client.navigate(target);
        return client;
      }
      return self.clients.openWindow(target);
    })(),
  );
});
