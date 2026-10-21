<script setup lang="ts">
// 「继续上次学习」卡（T-111 rule 2；AC-002-2）：session.lastLpId（localStorage
// last_lp_id 恢复位，学习页写入）有值 → 顶部 CTA 直跳 /learn/{lpId}；无值隐藏。
import { computed } from "vue";
import { useSessionStore } from "../../stores/session";

const session = useSessionStore();
const lastId = computed(() => session.lastLpId);
</script>

<template>
  <RouterLink v-if="lastId !== null" class="k-card continue-card" :to="`/learn/${lastId}`" data-testid="continue-card">
    <span class="cont-label">继续上次学习</span>
    <span class="cont-go">▸</span>
  </RouterLink>
</template>

<style scoped>
.continue-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: inherit;
  text-decoration: none;
  border-color: var(--color-accent);
}
.cont-label {
  font-weight: 600;
}
.cont-go {
  color: var(--color-accent);
}
</style>
