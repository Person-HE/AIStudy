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
  <!-- 执事对话框选项：续学 CTA（AC-002-2：lastLpId 有值才渲染，跳 /learn/{id}） -->
  <RouterLink
    v-if="lastId !== null"
    class="btn btn-primary continue-card"
    :to="`/learn/${lastId}`"
    data-testid="continue-card"
  >
    <span class="cont-label">继续上次学习</span>
    <span class="cont-go" aria-hidden="true">▸</span>
  </RouterLink>
</template>

<style scoped>
.continue-card {
  align-self: start;
}

.cont-go {
  font-family: var(--mono);
  color: var(--accent);
  transition: transform var(--t-fast) var(--ease-out);
}

/* 铜箭引路：只碰 transform */
.continue-card:hover .cont-go {
  transform: translateX(3px);
}
</style>
