<script setup lang="ts">
// EmptyState（T-012 规则 3；§4 各页空态统一）：插画位（CSS 占位）+标题+CTA slot。
withDefaults(defineProps<{ title: string; hint?: string }>(), { hint: "" });
</script>

<template>
  <div class="empty-state">
    <div class="art" aria-hidden="true"></div>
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
  /* 插画位：CSS 占位（真插画由视觉资源替换，不进逻辑） */
  width: 96px;
  height: 96px;
  border-radius: 50%;
  background: repeating-linear-gradient(45deg, #f5f5f5, #f5f5f5 8px, #efefef 8px, #efefef 16px);
}
.title {
  font-weight: 600;
  color: var(--color-text);
}
.hint {
  color: var(--color-text-secondary, #666);
  font-size: 13px;
}
</style>
