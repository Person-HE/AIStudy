<script setup lang="ts">
// EmptyState（T-012 规则 3；§4 各页空态统一）：走时台「空摆位」图——夹板上待装配的
// 缺轮空位（虚线孔位 + 中轴销孔，纯静态 SVG），UX-011 三合一口径：图+一句说明+CTA slot。
// 类名 `empty-state`/`art` 是测试锁定锚点，样式随走时台 tokens 重定义（布局中性）。
withDefaults(defineProps<{ title: string; hint?: string }>(), { hint: "" });
</script>

<template>
  <div class="empty-state">
    <div class="art" aria-hidden="true">
      <!-- 空摆位：虚线缺轮孔位 + 中轴销孔（静态、无动画） -->
      <svg viewBox="0 0 96 96" role="presentation">
        <circle cx="48" cy="48" r="30" class="seat-dash" />
        <circle cx="48" cy="48" r="30" class="seat-hole" />
        <circle cx="48" cy="48" r="5" class="seat-pin" />
        <path d="M48 88V78" class="seat-line" />
        <path d="M8 88h80" class="seat-ground" />
      </svg>
    </div>
    <p class="title">{{ title }}</p>
    <p v-if="hint" class="hint">{{ hint }}</p>
    <div class="cta">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-12) var(--space-4);
}

.art {
  /* 空摆位图位：保留旧类名（feedback 测试契约） */
  width: 96px;
  height: 96px;
  border-radius: var(--radius-plate);
  background: var(--c-plate);
  border: 1px solid var(--c-hairline);
  box-shadow: var(--shadow-plate);
  display: flex;
  align-items: center;
  justify-content: center;
}

.art svg {
  width: 76px;
  height: 76px;
}

/* 缺轮孔位：虚线待装配缘 + 实体空腔 */
.seat-dash {
  fill: none;
  stroke: var(--c-mark);
  stroke-width: 1.4;
  stroke-dasharray: 2.5 3.5;
}

.seat-hole {
  fill: var(--c-surface);
  stroke: none;
}

.seat-pin {
  fill: var(--c-plate);
  stroke: var(--c-ink-2);
  stroke-width: 1.2;
}

.seat-line {
  stroke: var(--c-hairline);
  stroke-width: 1.5;
}

.seat-ground {
  stroke: var(--c-hairline);
  stroke-width: 2;
  stroke-linecap: round;
}

.title {
  color: var(--c-ink);
  margin: 0;
  font-size: var(--text-sm);
}

.hint {
  color: var(--c-ink-2);
  font-size: var(--text-xs);
  margin: 0;
  text-align: center;
  max-width: 32em;
}
</style>
