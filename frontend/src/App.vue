<script setup lang="ts">
// 应用壳（T-010）：左侧导航（8 主入口）+ 通知铃铛位 + 全局 toast 容器 + <router-view>。
import { onMounted, onUnmounted, ref } from "vue";
import { RouterLink, RouterView } from "vue-router";
import { NAV_ITEMS } from "./router";
import { useNoticeStore } from "./stores/notice";
import { useSessionStore } from "./stores/session";

const notice = useNoticeStore();
const session = useSessionStore();

// 极简版全局 toast（T-010 规则 2：5xx 由 api 层经 window 事件派发，此处消费）
interface Toast {
  id: number;
  type: "error" | "info";
  message: string;
}
const toasts = ref<Toast[]>([]);
let toastSeq = 0;

function onToast(e: Event) {
  const detail = (e as CustomEvent).detail as { type: "error" | "info"; message: string };
  const id = ++toastSeq;
  toasts.value.push({ id, type: detail.type, message: detail.message });
  setTimeout(() => {
    toasts.value = toasts.value.filter((t) => t.id !== id);
  }, 4000);
}

function onOnline() {
  session.offline = false;
}
function onOffline() {
  session.offline = true;
}

onMounted(() => {
  window.addEventListener("app:toast", onToast as EventListener);
  window.addEventListener("online", onOnline);
  window.addEventListener("offline", onOffline);
  session.loadMe();
});
onUnmounted(() => {
  window.removeEventListener("app:toast", onToast as EventListener);
  window.removeEventListener("online", onOnline);
  window.removeEventListener("offline", onOffline);
});

function goNotice() {
  // 通知铃铛位（T-010 规则 1）：站内通知流由通知域 T-091/T-095 接入（非独立路由，B4 口径）。
  window.dispatchEvent(
    new CustomEvent("app:toast", { detail: { type: "info", message: "通知功能待通知域接入" } }),
  );
}
</script>

<template>
  <div class="app-layout">
    <aside class="sidebar">
      <RouterLink to="/" class="brand">AI 全程伴学</RouterLink>
      <nav class="nav">
        <RouterLink
          v-for="item in NAV_ITEMS"
          :key="item.name"
          :to="{ name: item.name }"
          class="nav-item"
          active-class="active"
        >
          {{ item.title }}
        </RouterLink>
      </nav>
      <button class="notice-bell" @click="goNotice" title="通知">
        通知<span v-if="notice.unreadCount > 0" class="badge">{{ notice.unreadCount }}</span>
      </button>
    </aside>

    <main class="content">
      <div v-if="session.offline" class="offline-bar">当前离线，AI 功能不可用，本地已学内容仍可查看</div>
      <RouterView />
    </main>

    <div class="toast-wrap">
      <div v-for="t in toasts" :key="t.id" :class="['toast', t.type]">{{ t.message }}</div>
    </div>
  </div>
</template>

<style scoped>
.app-layout {
  display: flex;
  min-height: 100vh;
}
.sidebar {
  width: 200px;
  background: #fff;
  border-right: 1px solid #f0f0f0;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.brand {
  font-weight: 700;
  color: var(--color-primary);
  text-decoration: none;
}
.nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.nav-item {
  padding: 8px 10px;
  border-radius: 6px;
  color: var(--color-text);
  text-decoration: none;
}
.nav-item.active {
  background: var(--color-primary);
  color: #fff;
}
.notice-bell {
  margin-top: auto;
  position: relative;
  border: 1px solid var(--color-accent);
  background: #fff;
  color: var(--color-accent);
  border-radius: 6px;
  padding: 8px;
  cursor: pointer;
}
.badge {
  position: absolute;
  top: -6px;
  right: -6px;
  background: var(--color-badge);
  color: #fff;
  border-radius: 10px;
  padding: 0 6px;
  font-size: 12px;
}
.content {
  flex: 1;
  padding: 16px;
}
.offline-bar {
  background: #fff7e6;
  border: 1px solid var(--color-badge);
  color: #874d00;
  padding: 8px 12px;
  border-radius: 6px;
  margin-bottom: 12px;
}
.toast-wrap {
  position: fixed;
  top: 16px;
  right: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.toast {
  padding: 10px 14px;
  border-radius: 6px;
  color: #fff;
}
.toast.error {
  background: #ff4d4f;
}
.toast.info {
  background: var(--color-accent);
}
</style>
