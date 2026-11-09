<script setup lang="ts">
// ToastHost（T-012 规则 4；§4）：右上队列渲染，逻辑在 services/toast.ts（3s、同码去重）。
// 事件源：api 拦截器 5xx 派发 + 任意代码 pushToast/CustomEvent("app:toast")。
import { onMounted, onUnmounted } from "vue";
import { globalToasts, pushToast, type ToastDetail } from "../../services/toast";

function onToast(e: Event) {
  const detail = (e as CustomEvent).detail as ToastDetail;
  pushToast(detail);
}

onMounted(() => {
  window.addEventListener("app:toast", onToast as EventListener);
});
onUnmounted(() => {
  window.removeEventListener("app:toast", onToast as EventListener);
});
</script>

<template>
  <div class="toast-wrap">
    <div v-for="t in globalToasts" :key="t.id" :class="['toast', t.type]">{{ t.message }}</div>
  </div>
</template>

<style scoped>
.toast-wrap {
  position: fixed;
  top: 16px;
  right: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  z-index: 100;
}
.toast {
  padding: 10px 14px;
  border-radius: var(--radius-lg);
  color: var(--whiteheat);
}
.toast.error {
  background: var(--rust);
}
.toast.info {
  background: var(--anneal);
}
.toast.success {
  background: var(--accent-strong);
}
</style>
