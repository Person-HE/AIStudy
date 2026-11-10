<script setup lang="ts">
// 「继续上次学习」卡（T-111 rule 2；AC-002-2）：session.lastLpId（localStorage
// last_lp_id 恢复位，学习页写入）有值 → 顶部 CTA 直跳 /learn/{lpId}；无值隐藏。
// 走时台化：批注链条——surface 冷面横签 + 黄铜批注箭（▸ 铜色），hover 描边实化（非唯一反馈）。
import { computed } from "vue";
import { useSessionStore } from "../../stores/session";

const session = useSessionStore();
const lastId = computed(() => session.lastLpId);
</script>

<template>
  <RouterLink v-if="lastId !== null" class="k-card continue-card" :to="`/learn/${lastId}`" data-testid="continue-card">
    <span class="cont-label">继续上次学习</span>
    <span class="cont-go" aria-hidden="true">▸</span>
  </RouterLink>
</template>

<style scoped>
.continue-card {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  align-self: flex-start;
  padding: var(--space-2) var(--space-4);
  color: var(--c-ink);
  text-decoration: none;
  transition: box-shadow var(--dur-1) var(--ease-soft), border-color var(--dur-1) var(--ease-soft);
}

.continue-card:hover {
  border-color: rgba(149, 112, 31, 0.55);
  box-shadow: var(--shadow-capsule);
  text-decoration: none;
}

.cont-label {
  font-size: var(--text-sm);
}

.cont-go {
  color: var(--c-primary);
  font-family: var(--font-num);
}
</style>
