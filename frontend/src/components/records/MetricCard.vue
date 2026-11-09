<script setup lang="ts">
// 指标卡（T-063 规则 1）：标签+数值（+可选单位）。纯展示无动效（learn-content 同口径）。
// UX-011（已批准案单）：value=null → 保留卡片位（「—」+「暂无记录」+ 一句教法），不消失。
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
}
.metric-label {
  margin: 0 0 4px;
  color: var(--text-secondary);
  font-size: 12px;
}
.metric-value {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.metric-none {
  color: var(--text-faint);
  font-weight: 400;
}
.metric-teach {
  margin: 4px 0 0;
  color: var(--text-faint);
  font-size: 11px;
  line-height: 1.5;
}
.metric-unit {
  margin-left: 2px;
  font-size: 12px;
  font-weight: 400;
  color: var(--text-secondary);
}
</style>
