<script setup lang="ts">
// EmptyState（T-012 规则 3；§4 各页空态统一）：空炉图（SVG，纯 CSS/SVG 占位——UX-011
// 三合一口径：图+一句说明+CTA slot）+标题+CTA。知识区白底零动效红线不变。
withDefaults(defineProps<{ title: string; hint?: string }>(), { hint: "" });
</script>

<template>
  <div class="empty-state">
    <div class="art" aria-hidden="true">
      <!-- 空炉：冷铁砧座刻线（静态、无动画——知识区红线） -->
      <svg viewBox="0 0 96 96" role="presentation">
        <path d="M18 44h60l-8 12H26z" class="anvil-body" />
        <path d="M30 56h36v10H30z" class="anvil-base" />
        <path d="M44 30h8v14h-8z" class="anvil-neck" />
        <path d="M34 76h28" class="anvil-ground" />
        <path d="M48 18v8" class="anvil-spark" />
        <path d="M40 22l4 6" class="anvil-spark" />
        <path d="M56 22l-4 6" class="anvil-spark" />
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
  gap: 12px;
  padding: 48px 16px;
}
.art {
  /* 空炉图位：保留旧类名（feedback 测试契约） */
  width: 96px;
  height: 96px;
  border-radius: 50%;
  background: var(--bg-base);
  border: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: center;
}
.art svg {
  width: 72px;
  height: 72px;
}
.anvil-body {
  fill: var(--surface);
  stroke: var(--text-faint);
  stroke-width: 1.5;
}
.anvil-base,
.anvil-neck {
  fill: var(--bg-base);
  stroke: var(--text-faint);
  stroke-width: 1.5;
}
.anvil-ground {
  stroke: var(--color-border);
  stroke-width: 2;
  stroke-linecap: round;
}
.anvil-spark {
  stroke: var(--text-faint);
  stroke-width: 1.5;
  stroke-linecap: round;
}
.title {
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
}
.hint {
  color: var(--text-secondary);
  font-size: 13px;
  margin: 0;
  text-align: center;
  max-width: 32em;
}
</style>
