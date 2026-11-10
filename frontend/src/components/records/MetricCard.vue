<script setup lang="ts">
// 指标卡（T-063 规则 1）：标签+数值（+可选单位）。纯展示无动效（learn-content 同口径）。
// UX-011（已批准案单）：value=null → 保留卡片位（「—」+「暂无记录」+ 一句教法），不消失。
// 走时台化：日差读数牌——标签小字 + 大号 mono 读数（tabular-nums），空档「—」降显；
// 卡面 k-card，色板全走 tokens。
withDefaults(defineProps<{ label: string; value: string | number | null; unit?: string }>(), {
  unit: "",
});
</script>

<template>
  <div class="metric-card k-card" :data-label="label">
    <p class="metric-label">{{ label }}</p>
    <p v-if="value === null" class="metric-value metric-none" data-testid="metric-none">—</p>
    <p v-else class="metric-value">{{ value }}<span v-if="unit" class="metric-unit">{{ unit }}</span></p>
    <p v-if="value === null" class="metric-teach">暂无记录 · 学完一小点后这里会点亮</p>
  </div>
</template>

<style scoped>
.metric-card {
  min-width: 96px;
  padding: var(--space-3) var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.metric-label {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--text-xs);
  letter-spacing: 0.04em;
}
.metric-value {
  margin: 0;
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-xl);
  font-weight: 700;
  line-height: 1.2;
  color: var(--c-ink);
}
.metric-none {
  color: var(--c-mark);
  font-weight: 400;
}
.metric-teach {
  margin: var(--space-1) 0 0;
  color: var(--c-ink-2);
  font-size: var(--text-xs);
  line-height: 1.5;
}
.metric-unit {
  margin-left: 2px;
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-xs);
  font-weight: 400;
  color: var(--c-ink-2);
}
</style>
