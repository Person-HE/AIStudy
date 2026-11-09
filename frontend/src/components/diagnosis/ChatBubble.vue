<script setup lang="ts">
// ChatBubble（T-027 规则 1）：对话流气泡——user 右/ai 左，纯展示无业务。
withDefaults(
  defineProps<{ role: "user" | "ai"; text: string; streaming?: boolean }>(),
  { streaming: false },
);
</script>

<template>
  <div class="bubble-row" :class="role === 'user' ? 'is-user' : 'is-ai'">
    <div class="bubble k-card">
      <span class="text">{{ text }}</span>
      <span v-if="streaming" class="cursor" aria-hidden="true">▍</span>
    </div>
  </div>
</template>

<style scoped>
.bubble-row {
  display: flex;
}
.bubble-row.is-user {
  justify-content: flex-end;
}
.bubble {
  max-width: 78%;
  padding: 10px 12px;
  border-radius: var(--radius-worn);
  white-space: pre-wrap;
  word-break: break-word;
}
.is-user .bubble {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border-color: var(--accent-strong);
}
.is-ai .bubble {
  background: var(--surface-paper);
}
.cursor {
  color: var(--anneal);
}
</style>
