<script setup lang="ts">
// 指标卡（T-063 规则 1）：标签+数值（+可选单位）。纯展示无动效（learn-content 同口径）。
// UX-011（已批准案单）：value=null → 保留卡片位（「—」+「暂无记录」+ 一句教法），不消失。
// 公会化：读数铭牌——label 刻度头（金针 hairline 引出）+ 大号 mono 读数（tabular-nums）；
// 无框刻线行排布（在 Records 读数条内，分隔线画在兄弟铭牌左缘），空档「—」降显；色板全走 tokens。
withDefaults(defineProps<{ label: string; value: string | number | null; unit?: string }>(), {
  unit: "",
});
</script>

<template>
  <div class="metric-card" :data-label="label">
    <p class="metric-label label">{{ label }}</p>
    <p v-if="value === null" class="metric-value metric-none" data-testid="metric-none">—</p>
    <p v-else class="metric-value num">{{ value }}<span v-if="unit" class="metric-unit num">{{ unit }}</span></p>
    <p v-if="value === null" class="metric-teach">暂无记录 · 学完一小点后这里会点亮</p>
  </div>
</template>

<style scoped>
/* 铭牌：无框（纸面透明），整行是一根刻线读数条的一段 */
.metric-card {
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--s1);
  padding-right: var(--s5);
}
.metric-card + .metric-card {
  border-left: 1px solid var(--hairline);
  padding-left: var(--s5);
}
/* label 刻度头：金针 hairline 引出 */
.metric-label::before {
  content: "";
  display: inline-block;
  width: 12px;
  height: 1px;
  margin-right: var(--s2);
  background: var(--accent-deep);
  vertical-align: 4px;
}
.metric-value {
  margin: 0;
  font-weight: 700;
  font-size: clamp(24px, 2.6vw, 32px);
  line-height: 1.15;
  color: var(--ink);
}
.metric-none {
  color: var(--muted);
  font-weight: 400;
}
.metric-teach {
  margin: 0;
  max-width: 20em;
  font-size: var(--fs-label);
  line-height: 1.5;
  color: var(--muted);
}
.metric-unit {
  margin-left: 2px;
  font-size: var(--fs-label);
  font-weight: 400;
  color: var(--muted);
}
</style>
