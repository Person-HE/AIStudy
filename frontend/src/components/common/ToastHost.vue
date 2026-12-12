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
/* 右上纸面签条堆叠：k-card 纸面材质 + 类型左缘 3px 形状编码（3s 去重逻辑在 services/toast.ts） */
.toast-wrap {
  position: fixed;
  top: var(--s4);
  right: var(--s4);
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  z-index: 90;
}

.toast {
  padding: var(--s2) var(--s3);
  border-radius: var(--r-slip);
  border-left: 3px solid var(--hairline);
  font: 600 var(--fs-small) / 1.5 var(--body);
  color: var(--ink);
}

.toast.error {
  border-left-color: var(--seal);
}

.toast.info {
  border-left-color: var(--accent);
}

.toast.success {
  border-left-color: var(--ok);
}
</style>
