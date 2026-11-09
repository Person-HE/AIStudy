<script setup lang="ts">
// OfflineBanner（T-012 规则 1；§4 顶部细条）：navigator.onLine + online/offline 事件驱动；
// 离线文案固定（AC-001-2），一字不改。
import { onMounted, onUnmounted } from "vue";
import { useSessionStore } from "../../stores/session";

const session = useSessionStore();

function onOnline() {
  session.offline = false;
}
function onOffline() {
  session.offline = true;
}

onMounted(() => {
  session.offline = !navigator.onLine; // 挂载即同步一次当前网络状态
  window.addEventListener("online", onOnline);
  window.addEventListener("offline", onOffline);
});
onUnmounted(() => {
  window.removeEventListener("online", onOnline);
  window.removeEventListener("offline", onOffline);
});
</script>

<template>
  <div v-if="session.offline" class="banner offline" role="status">
    当前离线，AI 功能不可用，本地已学内容仍可查看
  </div>
</template>

<style scoped>
.banner {
  padding: 8px 12px;
  border-radius: var(--radius-lg);
  margin-bottom: 12px;
  font-size: var(--text-xs);
}
.offline {
  background: color-mix(in oklch, var(--accent) 8%, var(--surface-paper));
  border: 1px solid var(--accent);
  color: var(--ember-deep);
}
</style>
