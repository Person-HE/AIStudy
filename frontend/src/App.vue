<script setup lang="ts">
// 应用壳（T-010）：左侧导航（8 主入口）+ 通知铃铛位 + <router-view>。
// T-012：全局反馈件挂载——OfflineBanner/ErrorBanner（顶部细条）、EmptyState（各页空态）、
// ToastHost（右上 3s 同码去重）。反馈逻辑在组件/services 内，壳层不再自持。
import { onMounted, ref } from "vue";
import { RouterLink, RouterView } from "vue-router";
import ErrorBanner from "./components/common/ErrorBanner.vue";
import OfflineBanner from "./components/common/OfflineBanner.vue";
import ToastHost from "./components/common/ToastHost.vue";
import FocusToast from "./components/monitoring/FocusToast.vue";
import FocusOverlay from "./components/monitoring/FocusOverlay.vue";
import RecallPanel from "./components/monitoring/RecallPanel.vue";
import { NAV_ITEMS } from "./router";
import { useNoticeStore } from "./stores/notice";
import { useSessionStore } from "./stores/session";
import { reportFocusOverlayDismiss } from "./services/watchdog";

const notice = useNoticeStore();
const session = useSessionStore();

// T-085/T-086：介入 overlay 的「玩个小游戏」→ RecallPanel（消费 focus 响应 game 字段）
const overlayPlaying = ref(false);

onMounted(() => {
  session.loadMe();
  session.ensureMonitoring(); // T-083：status 一次缓存（watchdog 据此注册 idle 阈值）
});

function onOverlayDismiss() {
  // ×/「回到学习」→ §9 intervention 回执（intervention 事件入队→服务端 resolved=1）+清 UI 态
  reportFocusOverlayDismiss(session as never);
  overlayPlaying.value = false;
}

function onOverlayPlay() {
  // 「玩个小游戏」→ 打开 T-086 拉回面板（RecallPanel 内部完成作答回执与自动 dismiss）
  overlayPlaying.value = true;
}

function onRecallDone() {
  overlayPlaying.value = false; // 60s 超局 或 作答反馈后自动收（回执由 reportFocusGameDone 承接）
}

function goNotice() {
  // 通知铃铛占位（T-010 规则 1），站内通知中心由通知域 T-091/T-095 接入（不做路由，B4 已梳理）
  window.dispatchEvent(
    new CustomEvent("app:toast", { detail: { type: "info", message: "通知中心待接入（通知域）" } }),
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

    <!-- T-085：失焦介入全局 UI（monitoring store 驱动、不占路由） -->
    <FocusToast
      v-if="session.focusToastText !== null"
      :text="session.focusToastText"
      @close="session.clearFocusToast()"
    />
    <FocusOverlay
      v-if="session.focusOverlay !== null"
      :overlay="session.focusOverlay"
      :playing="overlayPlaying"
      @dismiss="onOverlayDismiss"
      @play="onOverlayPlay"
    >
      <template #panel>
        <RecallPanel v-if="overlayPlaying" :overlay="session.focusOverlay" @done="onRecallDone" />
      </template>
    </FocusOverlay>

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
