<script setup lang="ts">
// ToastHost（T-012 规则 4；§4）：右上队列渲染，逻辑在 services/toast.ts（3s、同码去重）。
// 事件源：api 拦截器 5xx 派发 + 任意代码 pushToast/CustomEvent("app:toast")。
// 走时台化：信号牌叠牌——surface 冷面小牌 + 类型色左缘刻条（3s 自收，无动画类）。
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
    <div v-for="t in globalToasts" :key="t.id" :class="['toast', 'k-card', t.type]">{{ t.message }}</div>
  </div>
</template>

<style scoped>
.toast-wrap {
  position: fixed;
  top: var(--space-4);
  right: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  z-index: 90;
}

.toast {
  padding: var(--space-3) var(--space-4);
  font-size: var(--text-xs);
  color: var(--c-ink);
  border-left: 3px solid var(--c-hairline);
}

.toast.error {
  border-left-color: var(--c-danger);
}

.toast.info {
  border-left-color: var(--c-primary);
}

.toast.success {
  border-left-color: var(--c-ok);
}
</style>
