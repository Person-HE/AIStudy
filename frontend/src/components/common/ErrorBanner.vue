<script setup lang="ts">
// ErrorBanner（T-012 规则 2；§4 顶部细条）：session store aiDegraded 置位时显示
// （AI_UNAVAILABLE 由各域设置，本组件不做业务判断），展示码表文案。
import { useSessionStore } from "../../stores/session";
import { ERROR_CODES } from "../../services/errors";

const session = useSessionStore();
</script>

<template>
  <div v-if="session.aiDegraded" class="banner error" role="alert">
    {{ ERROR_CODES.AI_UNAVAILABLE }}
  </div>
</template>

<style scoped>
.banner {
  padding: 8px 12px;
  border-radius: var(--radius-lg);
  margin-bottom: 12px;
  font-size: var(--text-xs);
}
.error {
  background: color-mix(in oklch, var(--rust) 8%, var(--surface-paper));
  border: 1px solid color-mix(in oklch, var(--rust) 24%, var(--surface-paper));
  color: var(--rust);
}
</style>
