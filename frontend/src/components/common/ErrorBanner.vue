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
  border-radius: 6px;
  margin-bottom: 12px;
  font-size: 13px;
}
.error {
  background: #fff1f0;
  border: 1px solid #ff4d4f;
  color: #a8071a;
}
</style>
