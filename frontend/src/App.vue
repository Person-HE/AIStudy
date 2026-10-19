<script setup lang="ts">
// 应用壳（T-010）：左侧导航（8 主入口）+ 通知铃铛位 + <router-view>。
// T-012：全局反馈件挂载——OfflineBanner/ErrorBanner（顶部细条）、EmptyState（各页空态）、
// ToastHost（右上 3s 同码去重）。反馈逻辑在组件/services 内，壳层不再自持。
import { onMounted } from "vue";
import { RouterLink, RouterView } from "vue-router";
import ErrorBanner from "./components/common/ErrorBanner.vue";
import OfflineBanner from "./components/common/OfflineBanner.vue";
import ToastHost from "./components/common/ToastHost.vue";
import { NAV_ITEMS } from "./router";
import { useNoticeStore } from "./stores/notice";
import { useSessionStore } from "./stores/session";

const notice = useNoticeStore();
const session = useSessionStore();

onMounted(() => {
  session.loadMe();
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
      <OfflineBanner />
      <ErrorBanner />
      <RouterView />
    </main>

    <ToastHost />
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
</style>
