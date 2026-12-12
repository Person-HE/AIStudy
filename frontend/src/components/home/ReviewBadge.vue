<script setup lang="ts">
// ReviewBadge（T-111 区块④；走时台 flowline「到期签条」）：
// 计数由父级传入（home.ts：today+overdue 合计），点击进 /review；0 或失败不渲染（父级控制）。
// data-testid="review-badge" 与「到期复习」为首页渲染测试锁定锚点。
defineProps<{ count: number }>();
</script>

<template>
  <!-- 地图上的到期委托旗标（真实计数，点击进 /review；0 或失败由父级不渲染） -->
  <RouterLink class="review-badge" to="/review" data-testid="review-badge">
    <span class="review-word label">到期复习</span>
    <span class="badge-dot num">{{ count }}</span>
  </RouterLink>
</template>

<style scoped>
/* 到期委托旗标：蜡封朱红小旗（形状+文字双编码），反馈只碰 transform */
.review-badge {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: var(--s2);
  padding: 7px 12px 7px 18px;
  background: var(--seal);
  color: var(--surface);
  border-radius: var(--r-control);
  box-shadow: var(--bevel), 0 2px 0 rgba(34, 26, 14, 0.28);
  text-decoration: none;
  transition: transform var(--t-fast) var(--ease-out);
}

/* 旗尖折角 */
.review-badge::before {
  content: "";
  position: absolute;
  left: 0;
  top: 50%;
  translate: 0 -50%;
  border-top: 6px solid transparent;
  border-bottom: 6px solid transparent;
  border-right: 7px solid rgba(0, 0, 0, 0.25);
}

.review-badge:hover {
  transform: translateX(3px);
}

.review-word {
  color: var(--surface);
}

.badge-dot {
  min-width: 20px;
  padding: 1px 7px;
  text-align: center;
  background: var(--surface);
  color: var(--seal);
  border-radius: var(--r-chip);
  font-weight: 700;
  font-size: var(--fs-label);
}
</style>
