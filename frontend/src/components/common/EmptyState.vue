<script setup lang="ts">
// EmptyState（T-012 规则 3；§4 各页空态统一）：走时台「空摆位」图——夹板上待装配的
// 缺轮空位（虚线孔位 + 中轴销孔，纯静态 SVG），UX-011 三合一口径：图+一句说明+CTA slot。
// 类名 `empty-state`/`art` 是测试锁定锚点，样式随走时台 tokens 重定义（布局中性）。
withDefaults(defineProps<{ title: string; hint?: string }>(), { hint: "" });
</script>

<template>
  <div class="empty-state drawer-empty">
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
/* 虚线抽屉语言：框/内距/底色来自全局 .drawer-empty，这里只定排布与字刻面 */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--s2);
}

.art {
  /* 空摆位图位：虚线孔位（empty-state/art 为测试锁定锚点，保留类名） */
  width: 96px;
  height: 96px;
  border-radius: var(--r-chip);
  background: var(--surface-2);
  border: 1px dashed var(--line);
  display: flex;
  align-items: center;
  justify-content: center;
}

.art svg {
  width: 76px;
  height: 76px;
}

/* 缺轮孔位：虚线待装配缘 + 实体空腔（公会图钉形状语言） */
.seat-dash {
  fill: none;
  stroke: var(--ink);
  stroke-width: 1.8;
  stroke-dasharray: 2.5 3.5;
}

.seat-hole {
  fill: var(--surface);
  stroke: none;
}

.seat-pin {
  fill: var(--surface-2);
  stroke: var(--muted);
  stroke-width: 1.2;
}

.seat-line {
  stroke: var(--hairline);
  stroke-width: 1.5;
}

.seat-ground {
  stroke: var(--hairline);
  stroke-width: 2;
  stroke-linecap: round;
}

/* mono 刻度头 */
.title {
  margin: 0;
  font: 700 var(--fs-small) / 1.5 var(--mono);
  letter-spacing: 0.1em;
  color: var(--ink);
}

/* 宋体说明 */
.hint {
  margin: 0;
  max-width: 32em;
  text-align: center;
  font-family: var(--body);
  font-size: var(--fs-small);
  color: var(--muted);
}
</style>
