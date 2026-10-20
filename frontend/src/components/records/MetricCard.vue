<script setup lang="ts">
// 指标卡（T-063 规则 1）：标签+数值（+可选单位）。纯展示无动效（learn-content 同口径）。
defineProps<{ label: string; value: string | number; unit?: string }>();
</script>

<template>
  <div class="metric-card k-card" :data-label="label">
    <p class="metric-label">{{ label }}</p>
    <p class="metric-value">{{ value }}<span v-if="unit" class="metric-unit">{{ unit }}</span></p>
  </div>
</template>

<style scoped>
.metric-card {
  min-width: 96px;
}
.metric-label {
  margin: 0 0 4px;
  color: #8c8c8c;
  font-size: 12px;
}
.metric-value {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
}
.metric-unit {
  margin-left: 2px;
  font-size: 12px;
  font-weight: 400;
  color: #8c8c8c;
}
</style>
