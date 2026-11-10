<script setup lang="ts">
// ReviewBadge（T-111 区块④；走时台 flowline「到期签条」）：
// GET /reviews?due=today 计数徽点（真实计数），点击进 /review；0 或失败不渲染（父级控制）。
// data-testid="review-badge" 与「到期复习」为首页渲染测试锁定锚点。
defineProps<{ count: number }>();
</script>

<template>
  <RouterLink class="k-card review-badge" to="/review" data-testid="review-badge">
    <span>到期复习</span>
    <span class="badge-dot">{{ count }}</span>
  </RouterLink>
</template>

<style scoped>
.review-badge {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  align-self: flex-start;
  padding: var(--space-2) var(--space-3);
  color: var(--c-ink);
  text-decoration: none;
  transition: box-shadow var(--dur-1) var(--ease-soft), border-color var(--dur-1) var(--ease-soft);
}

.review-badge:hover {
  border-color: rgba(149, 112, 31, 0.55);
  box-shadow: var(--shadow-capsule);
  text-decoration: none;
}

.badge-dot {
  background: var(--c-primary);
  color: var(--c-surface);
  border-radius: var(--radius-pill);
  min-width: 20px;
  padding: 1px 8px;
  text-align: center;
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
}
</style>
