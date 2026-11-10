<script setup lang="ts">
// OfflineBanner（T-012 规则 1；§4 顶部细条）：navigator.onLine + online/offline 事件驱动；
// 离线文案固定（AC-001-2），一字不改。
// 走时台化：停摆细条（banner.is-offline）——机芯停了，本地盘面读数仍在。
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
  <div v-if="session.offline" class="banner is-offline" role="status">
    当前离线，AI 功能不可用，本地已学内容仍可查看
  </div>
</template>

<style scoped>
.banner {
  font-size: var(--text-xs);
}
</style>
